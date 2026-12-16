---
name: find
description: Find the right AI Founder System skill for what the founder needs, across all categories of Oskar's methods (strategy, offer, shop, ads, content, e-mail, promotions, analytics, finance, team, founder time). Use when the founder runs /founder:find, asks „jaki skill do…”, „co mogę zrobić z…”, or describes a problem without naming a command.
argument-hint: "[czego szukasz]"
---

# /founder:find: find a skill

Speak Polish.

1. No query: call `mcp__plugin_founder_aif__list_skills` without a category and show the categories as a
   list: name, the command (e.g. `/founder:finance`), how many skills are ready. Ask what the founder
   wants to improve.
2. With a query: call `mcp__plugin_founder_aif__search_knowledge` with the query and `type: "playbook"`.
   Playbook slugs end with `-playbook`; the skill has the same slug without it. Call
   `mcp__plugin_founder_aif__list_skills` once without a category, then once for each category that
   could hold the matches, and show up to 5 skills: title, one line on what they get,
   „Spróbuj: „<prompt>””, and the category command.
3. If the tool is missing or asks for authentication, tell the founder „wpisz /mcp i zaloguj się”
   (choose `plugin:founder:aif`).
4. When the founder picks one, fetch its playbook with `mcp__plugin_founder_aif__get_document` and follow
   it, exactly as the category commands do: read the company folder first, use connected data or the
   playbook's fallback, save the result where the playbook says, and change nothing in the shop or ads
   without an explicit „TAK”.
5. Nothing fits: say so, and suggest the closest category command.
