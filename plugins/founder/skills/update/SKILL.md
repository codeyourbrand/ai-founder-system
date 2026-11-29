---
name: update
description: Check for and install a new version of AI Founder System, then tell the founder what is new. Use when the founder runs /founder:update, asks about updates or new features, or the session start note says a new version is available.
---

# /founder:update: new version of the system

Speak Polish. The founder's company folder is never touched by an update.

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
5. Tell them what is new: read `CHANGELOG.md` from the marketplace copy
   (`~/.claude/plugins/marketplaces/ai-founder-system/CHANGELOG.md`) and summarise the entries newer
   than their previous version in 2–4 bullets, in terms of what they can now do.
