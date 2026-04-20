# vault-viewer

Lightweight read-the-docs viewer for `mind-vault`. Renders markdown docs from
`~/mind-vault/_docs/` in a main panel; clicking a `[[wikilink]]` opens the raw
referenced vault note in a right-side drawer.

## Install

```bash
uv pip install -e . --python /path/to/.venv/bin/python
```

## Run

```bash
vault-viewer
# → http://0.0.0.0:8686
```

Env vars:
- `MIND_VAULT_DIR` (default `~/mind-vault`)
- `VAULT_VIEWER_HOST` (default `0.0.0.0`)
- `VAULT_VIEWER_PORT` (default `8686`)

## Write a new doc

Drop any markdown file into `~/mind-vault/_docs/<name>.md`, then open
`http://<host>:8686/?doc=<name>`. Use `[[Note Title]]` for references — they'll
resolve by title, alias, or filename slug against notes in the vault.
