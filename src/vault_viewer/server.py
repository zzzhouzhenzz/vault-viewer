"""Vault viewer server.

Renders markdown docs from ~/mind-vault/_docs/ with [[wikilinks]] transformed
into clickable spans. Clicking opens a right-side drawer that loads the raw
referenced note via /api/note/{title}.

Endpoints:
    GET /                     -> viewer HTML (defaults to ?doc=redler-options-intro)
    GET /api/doc/{name}       -> raw markdown for _docs/{name}.md
    GET /api/note/{title}     -> raw markdown for a vault note by title/alias/slug
    GET /api/list             -> list available docs in _docs/
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

VAULT_DIR = Path(os.environ.get("MIND_VAULT_DIR", str(Path.home() / "mind-vault"))).expanduser()
DOCS_DIR = VAULT_DIR / "_docs"

app = FastAPI(title="Vault Viewer", docs_url=None, redoc_url=None)


def _slugify(title: str) -> str:
    """Mimic mind-vault's note filename slug rule."""
    s = title.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Extract YAML frontmatter from a note. Returns ({}, text) if none."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    raw = text[3:end].strip()
    body = text[end + 4:].lstrip("\n")
    fm = {}
    # Lightweight YAML for title/aliases only — avoid adding a yaml dep.
    for line in raw.splitlines():
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        k = k.strip()
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            fm[k] = [x.strip().strip('"').strip("'") for x in v[1:-1].split(",") if x.strip()]
        else:
            fm[k] = v.strip('"').strip("'")
    return fm, body


@lru_cache(maxsize=1)
def _index_notes() -> dict[str, Path]:
    """Build lookup: slug/title/alias (lowercase) -> Path. Cached; call _index_notes.cache_clear() to refresh."""
    index: dict[str, Path] = {}
    if not VAULT_DIR.exists():
        return index
    for p in VAULT_DIR.rglob("*.md"):
        # skip _docs itself — those aren't vault notes
        if "_docs" in p.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fm, _ = _parse_frontmatter(text)
        keys = {p.stem.lower()}
        if "title" in fm:
            keys.add(str(fm["title"]).lower())
            keys.add(_slugify(str(fm["title"])))
        for a in fm.get("aliases") or []:
            keys.add(str(a).lower())
            keys.add(_slugify(str(a)))
        for k in keys:
            # don't overwrite an existing entry (first-wins)
            index.setdefault(k, p)
    return index


def _find_note(title: str) -> Path | None:
    idx = _index_notes()
    for candidate in (title, title.lower(), _slugify(title)):
        if candidate in idx:
            return idx[candidate]
    return None


@app.get("/api/note/{title:path}")
def api_note(title: str):
    p = _find_note(title)
    if not p:
        raise HTTPException(404, f"Note not found: {title}")
    text = p.read_text(encoding="utf-8", errors="replace")
    return {
        "title": title,
        "path": str(p.relative_to(VAULT_DIR)),
        "content": text,
    }


@app.get("/api/doc/{name}")
def api_doc(name: str):
    p = DOCS_DIR / f"{name}.md"
    if not p.is_file():
        raise HTTPException(404, f"Doc not found: {name}")
    return {
        "name": name,
        "path": str(p.relative_to(VAULT_DIR)),
        "content": p.read_text(encoding="utf-8", errors="replace"),
    }


@app.get("/api/list")
def api_list():
    docs = []
    if DOCS_DIR.exists():
        for p in sorted(DOCS_DIR.glob("*.md")):
            docs.append(p.stem)
    return {"docs": docs, "vault_dir": str(VAULT_DIR)}


@app.post("/api/reindex")
def api_reindex():
    _index_notes.cache_clear()
    idx = _index_notes()
    return {"indexed": len(idx)}


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(INDEX_HTML)


INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vault Viewer</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<style>
  :root {
    --bg: #fbfaf7;
    --panel: #ffffff;
    --text: #1f2328;
    --muted: #6a737d;
    --border: #e3e1d9;
    --accent: #d97706;
    --ref-bg: #fff3b0;
    --ref-bg-hover: #ffd900;
    --code-bg: #f4f2ea;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    display: flex;
    min-height: 100vh;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    font-size: 16px;
    line-height: 1.65;
  }
  #main {
    flex: 1;
    min-width: 0;
    padding: 56px 72px 120px;
    max-width: 860px;
    margin: 0 auto;
    overflow-y: auto;
    height: 100vh;
  }
  #main h1 { font-size: 2rem; margin-top: 0; border-bottom: 1px solid var(--border); padding-bottom: 0.4rem; }
  #main h2 { font-size: 1.45rem; margin-top: 2rem; border-bottom: 1px solid var(--border); padding-bottom: 0.3rem; }
  #main h3 { font-size: 1.15rem; margin-top: 1.5rem; }
  #main hr { border: 0; border-top: 1px solid var(--border); margin: 2rem 0; }
  #main blockquote { border-left: 3px solid var(--accent); margin: 1rem 0; padding: 0.2rem 1rem; color: #4a4a4a; background: #fefaf0; }
  #main code { background: var(--code-bg); padding: 2px 5px; border-radius: 3px; font-size: 0.92em; }
  #main pre { background: var(--code-bg); padding: 14px 16px; border-radius: 6px; overflow-x: auto; }
  #main pre code { background: transparent; padding: 0; }
  #main table { border-collapse: collapse; margin: 1rem 0; width: 100%; }
  #main th, #main td { border: 1px solid var(--border); padding: 8px 12px; text-align: left; vertical-align: top; }
  #main th { background: #f7f5ee; }
  #main a { color: var(--accent); }

  .ref {
    background: var(--ref-bg);
    cursor: pointer;
    padding: 1px 5px;
    border-radius: 3px;
    color: inherit;
    text-decoration: none;
    border-bottom: 1px dashed #b98200;
    transition: background 0.1s;
    white-space: nowrap;
  }
  .ref:hover { background: var(--ref-bg-hover); }
  .ref.active { background: #ffc64d; }

  /* Right drawer */
  #drawer {
    position: fixed;
    top: 0;
    right: 0;
    height: 100vh;
    width: 0;
    background: var(--panel);
    border-left: 1px solid var(--border);
    box-shadow: -4px 0 16px rgba(0,0,0,0.04);
    transition: width 0.22s ease;
    overflow: hidden;
    z-index: 10;
  }
  #drawer.open { width: min(560px, 48vw); }
  #drawer-header {
    position: sticky;
    top: 0;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    z-index: 2;
  }
  #drawer-header .path {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.78rem;
    color: var(--muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .close-btn {
    background: none;
    border: none;
    font-size: 22px;
    cursor: pointer;
    color: var(--muted);
    padding: 4px 8px;
    line-height: 1;
    border-radius: 4px;
  }
  .close-btn:hover { background: var(--code-bg); color: var(--text); }

  #drawer-content {
    padding: 18px 22px 60px;
    height: calc(100vh - 50px);
    overflow-y: auto;
    font-size: 0.95rem;
  }
  #drawer-content h1 { font-size: 1.35rem; margin-top: 0; }
  #drawer-content h2 { font-size: 1.1rem; }
  #drawer-content a { color: var(--accent); }
  #drawer-content .frontmatter {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.78rem;
    background: var(--code-bg);
    padding: 10px 12px;
    border-radius: 4px;
    white-space: pre-wrap;
    color: var(--muted);
    margin-bottom: 1rem;
  }
  #drawer-content pre.raw {
    white-space: pre-wrap;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.82rem;
    background: var(--code-bg);
    padding: 12px;
    border-radius: 4px;
  }
  .toggle-raw {
    font-size: 0.75rem;
    color: var(--muted);
    cursor: pointer;
    background: none;
    border: 1px solid var(--border);
    padding: 3px 8px;
    border-radius: 4px;
  }
  .toggle-raw:hover { background: var(--code-bg); }

  .doc-picker {
    position: fixed;
    top: 10px;
    right: 16px;
    z-index: 20;
  }
  .doc-picker select {
    padding: 4px 8px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--panel);
    font-size: 0.85rem;
  }
  @media (max-width: 800px) {
    #main { padding: 24px 16px 80px; }
    #drawer.open { width: 100vw; }
  }
</style>
</head>
<body>
<div class="doc-picker">
  <select id="doc-select" onchange="location.search='?doc='+this.value"></select>
</div>
<div id="main">Loading…</div>
<aside id="drawer" aria-hidden="true">
  <div id="drawer-header">
    <div class="path" id="drawer-path"></div>
    <button class="close-btn" onclick="closeDrawer()" aria-label="Close">✕</button>
  </div>
  <div id="drawer-content"></div>
</aside>

<script>
const main = document.getElementById('main');
const drawer = document.getElementById('drawer');
const drawerContent = document.getElementById('drawer-content');
const drawerPath = document.getElementById('drawer-path');
let activeRef = null;

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

// Transform [[Title]] and [[Title|Alt]] into <a class="ref" data-title="Title">Alt|Title</a>
// Run BEFORE marked so the anchors are authored HTML that marked passes through.
function rewriteWikilinks(md) {
  return md.replace(/\[\[([^\]|\n]+?)(?:\|([^\]\n]+))?\]\]/g, (_, title, alt) => {
    const display = (alt ?? title).trim();
    return `<a class="ref" href="#" data-title="${esc(title.trim())}">${esc(display)}</a>`;
  });
}

function renderMarkdown(md) {
  const pre = rewriteWikilinks(md);
  // marked options: GFM, line breaks, allow HTML (our rewritten anchors)
  marked.setOptions({ gfm: true, breaks: false });
  return marked.parse(pre);
}

async function loadDoc(name) {
  const r = await fetch(`/api/doc/${encodeURIComponent(name)}`);
  if (!r.ok) {
    main.innerHTML = `<p>Doc not found: <code>${esc(name)}</code></p>`;
    return;
  }
  const j = await r.json();
  // Strip frontmatter from doc body if present
  let body = j.content;
  if (body.startsWith('---')) {
    const end = body.indexOf('\n---', 3);
    if (end > 0) body = body.slice(end + 4).replace(/^\n+/, '');
  }
  main.innerHTML = renderMarkdown(body);
  document.title = `Vault — ${name}`;
}

async function loadDocList(current) {
  try {
    const r = await fetch('/api/list');
    const j = await r.json();
    const sel = document.getElementById('doc-select');
    sel.innerHTML = '';
    j.docs.forEach(d => {
      const o = document.createElement('option');
      o.value = d; o.textContent = d;
      if (d === current) o.selected = true;
      sel.appendChild(o);
    });
  } catch (e) { /* ignore */ }
}

async function openDrawer(title, refEl) {
  if (activeRef) activeRef.classList.remove('active');
  if (refEl) { refEl.classList.add('active'); activeRef = refEl; }

  drawer.classList.add('open');
  drawer.setAttribute('aria-hidden', 'false');
  drawerPath.textContent = '';
  drawerContent.innerHTML = `<p style="color:var(--muted)">Loading <strong>${esc(title)}</strong>…</p>`;

  try {
    const r = await fetch(`/api/note/${encodeURIComponent(title)}`);
    if (!r.ok) {
      drawerContent.innerHTML = `<h2>${esc(title)}</h2>
        <p style="color:var(--muted)">No matching note in vault.</p>`;
      return;
    }
    const j = await r.json();
    drawerPath.textContent = j.path;

    // Split frontmatter + body for nicer display
    let fm = '';
    let body = j.content;
    if (body.startsWith('---')) {
      const end = body.indexOf('\n---', 3);
      if (end > 0) {
        fm = body.slice(3, end).trim();
        body = body.slice(end + 4).replace(/^\n+/, '');
      }
    }
    drawerContent.innerHTML = `
      ${fm ? `<div class="frontmatter">${esc(fm)}</div>` : ''}
      <div id="drawer-rendered">${renderMarkdown(body)}</div>
      <div style="margin-top:1.5rem;">
        <button class="toggle-raw" onclick="toggleRaw()">Toggle raw markdown</button>
      </div>
      <pre class="raw" id="drawer-raw" style="display:none">${esc(j.content)}</pre>
    `;
  } catch (err) {
    drawerContent.innerHTML = `<p style="color:#b91c1c">Error: ${esc(err.message)}</p>`;
  }
}

function toggleRaw() {
  const raw = document.getElementById('drawer-raw');
  const rendered = document.getElementById('drawer-rendered');
  const showingRaw = raw.style.display !== 'none';
  raw.style.display = showingRaw ? 'none' : 'block';
  rendered.style.display = showingRaw ? 'block' : 'none';
}

function closeDrawer() {
  drawer.classList.remove('open');
  drawer.setAttribute('aria-hidden', 'true');
  if (activeRef) { activeRef.classList.remove('active'); activeRef = null; }
}

document.addEventListener('click', e => {
  const ref = e.target.closest('.ref');
  if (ref) {
    e.preventDefault();
    openDrawer(ref.dataset.title, ref);
  }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeDrawer();
});

// Boot
const params = new URLSearchParams(location.search);
const docName = params.get('doc') || 'redler-options-intro';
loadDocList(docName);
loadDoc(docName);
</script>
</body>
</html>
"""


def main():
    import uvicorn
    host = os.environ.get("VAULT_VIEWER_HOST", "0.0.0.0")
    port = int(os.environ.get("VAULT_VIEWER_PORT", "8686"))
    uvicorn.run("vault_viewer.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
