---
name: help
description: Diagnose and fix AI Founder System problems: installation, the aifs command, connections to the shop and ads, the company folder and approvals. Use when the founder runs /founder:help, says something does not work, or a command fails with an error you cannot resolve from its hint.
---

# /founder:help: diagnose, fix, or prepare a report

Speak Polish, calm and concrete. Fix what you safely can, explain the rest in plain words.

## 1. Collect the facts

Run `aifs doctor`. If `aifs` is not found, the CLI is missing: run
`uv tool install --force --reinstall "${CLAUDE_PLUGIN_ROOT}/cli"` and run `aifs doctor` again.
If `uv` is missing too, install it:
- macOS: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

then tell the founder to restart the Claude app, and continue after the restart.

Also check the plugin version in `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`.

Then check the connection to the knowledge server („połączenie z serwerem wiedzy”): call the
`mcp__plugin_founder_aif__whoami` tool.
- It returns the email and `has_access: true`: the connection works.
- `has_access: false`: the account is paused or expired. Tell the founder in one sentence and give
  the link https://aifs.app/account.
- The tool is missing and `mcp__plugin_founder_aif__authenticate` exists: call it and give the
  founder the link, with „Kliknij ten link, zaloguj się mailem, którym kupiłeś dostęp, i kliknij
  »Zezwól«”. After they confirm, call `whoami` again.
- Neither tool exists: tell the founder „wpisz /mcp i zaloguj się” (choose `plugin:founder:aif`,
  then log in with the email they bought with). After logging in, call `whoami` again.

## 2. Fix the common problems

| Symptom in `aifs doctor` | Fix |
|---|---|
| `tools.git` false | macOS: `xcode-select --install`; Windows: `winget install Git.Git`. Then restart the app. |
| `connectors.<x>` false | Run `/founder:connect <x>`. |
| `company_folder` says not in a company folder | Ask the founder to open the conversation in `AI Founder/<firma>` (Claude Desktop → Code → wybierz folder). If they have no folder yet: `/founder:start`. |
| `company_folder.missing` lists files | Run `aifs company init` with the name and URL from `.founder`; it only adds missing files. |
| `approvals_armed` false | The folder's `.claude/settings.json` lost the approval rule. Re-create it with `aifs company init` (it restores a missing file) or restore the `ask` rule `Bash(aifs *--confirm*)` after showing the founder the change. |
| `knowledge_server.reachable` false | No internet or the server is down. Check the connection; if other sites work, it is on our side: prepare the report below. |
| `credentials_file.mode` not `0o600` (macOS) | `chmod 600 ~/.ai-founder-system/credentials.json` |

Never print, read or ask for the contents of `credentials.json`. Doctor shows only whether fields are
filled.

For a failing connector command, run its check (`aifs shoper check`) and read the `hint`.

## 3. If it still does not work: a report for the community

Prepare a short report the founder can paste on the help channel. Include: plugin version, `aifs`
version, system, what the founder tried to do, the exact error and hint, the `aifs doctor` output
WITHOUT the home path's username if they prefer. Never include tokens, keys, shop customer data or
order details. Put the report in one code block and tell the founder where to paste it.
