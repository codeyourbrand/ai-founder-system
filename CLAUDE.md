# AI Founder System: repository guide for maintainers

This repo IS the product buyers install. It is visible to every buyer, so keep it clean: no
secrets, no client data, no half-finished experiments on `main`, Polish for everything a founder
reads, English for structure and code.

## Layout

```
.claude-plugin/marketplace.json     marketplace "ai-founder-system" → plugin "founder"
plugins/founder/
  .claude-plugin/plugin.json        version: bump on EVERY release (users only update on a new version)
  skills/<name>/SKILL.md            /founder:<name>; instructions in English, founder-facing text in Polish
  hooks/hooks.json                  SessionStart → scripts/session_start.py
  scripts/                          hook scripts (stdlib Python, run via `uv run --no-project`)
  .mcp.json                         knowledge server "aif" (https://aifs.app/mcp): Oskar's knowledge and playbooks
  cli/                              the `aifs` Python package (stdlib only), installed with `uv tool install`
    src/aifs/connectors/            shop and ad connectors (Shoper ported from Founder360)
    src/aifs/templates/company/     the Polish company folder created by `aifs company init`
.claude/skills/                     maintainer-only skills, never shipped to buyers
tests/                              pytest; run on macOS, Windows and Linux in CI
```

## Principles (DECISIONS in the back office, points 18–45)

- Own connectors are CLI commands (`aifs <source> ...`), not local MCP servers. Official remote
  connectors (Shopify, Meta Ads, Klaviyo) are connected in the Claude app.
- Three levels of approval: reading is free; writing in the company folder is free; changing an
  external system goes through the gated write (`write` → preview → `write --confirm`, which the
  company folder's `.claude/settings.json` puts under `ask`) and is logged in `historia-zmian.md`.
- Default to aggregated numbers, not customers' personal data.
- Updates never overwrite anything in the founder's company folder; `/founder:update` only adds what is missing.
- Stdlib only in `aifs` and hooks: nothing to break on a founder's machine.
- No knowledge content in this repo. Playbooks and knowledge notes live in the private knowledge
  repo (ai-founder-knowledge) and reach Claude through the MCP server `aif`, behind the buyer's
  login. Skills call `search_knowledge` → `get_document`, announce the document and cite `source`.

## Working here

- Tests: `uv run --with pytest --no-project python -m pytest -q tests`
- Try the CLI from source: `uv tool install --force --reinstall plugins/founder/cli`
- Validate: `claude plugin validate .`
- Try the plugin without installing: `claude --plugin-dir plugins/founder`

## Release checklist

1. Tests green on all three systems (CI).
2. Bump `version` in `plugins/founder/.claude-plugin/plugin.json` and `__version__` in
   `cli/src/aifs/__init__.py` + `cli/pyproject.toml` (same number).
3. Add a `CHANGELOG.md` entry in Polish, written as benefits for the founder.
4. Merge to `main` via PR.
