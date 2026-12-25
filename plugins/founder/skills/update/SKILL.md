---
name: update
description: Check for and install a new version of AI Founder System, then tell the founder what is new. Use when the founder runs /founder:update, asks about updates or new features, or the session start note says a new version is available.
---

# /founder:update: new version of the system

Speak Polish. An update never overwrites anything in Pamięć firmy (the company memory); it only adds
what is missing (step 5).

1. Current version: read `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`.
2. Update the marketplace and the plugin. Try in Bash:
   `claude plugin marketplace update ai-founder-system` and then
   `claude plugin update founder@ai-founder-system`.
   If the `claude` command is not available in this environment, ask the founder to type `/plugin`,
   open **Marketplaces → ai-founder-system → Update**, then **Installed → founder → Update now**.
3. If git reports an authentication error, the GitHub login expired or the subscription ended: run
   `gh auth status`. Logged out → `gh auth login --web --git-protocol https` and `gh auth setup-git`,
   then retry. Logged in but no access to the repository → tell the founder kindly that access to
   updates ends with the subscription, that everything they have keeps working, and where to renew.
4. Ask the founder to start a new conversation (or run `/reload-plugins`) so the new version loads.
   The session start hook reinstalls the `aifs` command automatically.
5. Add what is missing in Pamięć firmy, also when there was nothing to update. Never change an
   existing file.
   - Company folders: only folders that contain `.founder` (the current one, else those in
     `~/AI Founder/`). In each, run the add-only init of the new version, with the values from its
     `.founder`; it creates missing files and folders and never overwrites one:
     `cd "<folder>" && uv tool run --from "$HOME/.claude/plugins/marketplaces/ai-founder-system/plugins/founder/cli" aifs company init --here --name "<name>" --url "<shop_url>" --platform "<platform>"`
     `created` in its output lists what was added. If it lists `00 Zacznij tutaj.md` and the folder
     has `raporty/`, add one line to that new file: „Starsze przeglądy i dashboardy są w `raporty/`.”
     Never add it to a file that already existed. Old files in `raporty/` stay valid: leave them
     there and keep reading them; new results go to `analityka/`.
   - On Google Drive: call `mcp__plugin_founder_aif__company_base_guide` and add „00 Zacznij tutaj”
     and `dziennik/` the way it says, only if missing.
   - Tell the founder in one sentence what you added; say nothing if nothing was missing.
6. Tell them what is new: read `CHANGELOG.md` from the marketplace copy
   (`~/.claude/plugins/marketplaces/ai-founder-system/CHANGELOG.md`) and summarise the entries newer
   than their previous version in 2–4 bullets, in terms of what they can now do.
