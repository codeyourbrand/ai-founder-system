---
name: offer
description: Oferta, ceny i koszyk, metodami Oskara Lipińskiego: Opisy produktów, które sprzedają; Audyt oferty na 100 punktów; Klient mówi „za drogo”? Plan podniesienia wartości bez rabatu; FAQ, które usuwa obiekcje przed zakupem; Pełny koszt na sztukę i cena startowa produktu; Plan podwyżek cen; Ranking rentowności produktów; Role produktów i przegląd asortymentu; Zaprojektuj zestaw z produktów, które klienci i tak kupują razem; Mapa cross-sell i upsell; Próg darmowej dostawy lub gratisu policzony z Twoich koszyków; Plan podniesienia wartości koszyka bez dokładania ruchu (7 mechanik). Use when the founder runs /founder:offer or asks (in Polish) for any of these.
argument-hint: "[czego potrzebujesz]"
---

# /founder:offer: Oferta, ceny i koszyk

Speak Polish. This command covers the skill category `offer-pricing` on the AI Founder System knowledge
server. The skills and their playbooks live on the server, not in this plugin, so the list is always current.

1. Call `mcp__plugin_founder_aif__list_skills` with `category: "offer-pricing"`.
   If the tool is missing or asks for authentication, tell the founder „wpisz /mcp i zaloguj się”
   (choose `plugin:founder:aif`) and stop.
2. No task in `$ARGUMENTS` or in the message: show the ready skills as a short numbered list
   (title, one line on what they get, „Spróbuj: „<prompt>””), then one line with how many are coming
   soon. Ask which one to run.
3. With a task: pick the matching skill, ready ones first. If it is `soon`, say so honestly and offer the
   closest ready skill. If nothing in this category fits, search with
   `mcp__plugin_founder_aif__search_knowledge` (`type: "playbook"`) or suggest `/founder:find`.
4. Fetch the skill's playbook with `mcp__plugin_founder_aif__get_document` (`slug` = its `playbook`)
   and follow it step by step. If the document is locked, the account has no active access: say it in
   one sentence and give https://aifs.app/account.
5. Before asking the founder anything, read Pamięć firmy (the company memory). Call `mcp__plugin_founder_aif__company_base_guide` for the rules. If the founder keeps it on Google Drive, read and write there as the guide says. Otherwise use the existing company folder (the current one with `.founder`, else the one in `~/AI Founder/`), whatever folder name the guide mentions. If there is no such folder and the guide says no place is chosen, do not assume one: tell the founder „Jeśli Pamięć firmy masz na Google Drive, napisz mi to. Jeśli jeszcze jej nie masz, uruchom /founder:start.” and wait. If they say it is on Google Drive, follow the guide for Drive.
   Start with `00 Zacznij tutaj` if it exists, then read at least `firma/profil.md`, `firma/oferta.md`,
   `firma/klienci.md`, `firma/liczby.md`, `strategia/priorytety.md`. Take data from connected sources;
   when a source is missing, use the playbook's fallback (CSV export or questions) and mention
   `/founder:connect`.
6. Save the result in Pamięć firmy where the playbook says, following the guide's saving rules, and tell the founder the path and the main conclusions.
   Never change anything in the shop, ads or e-mail tool without the founder's explicit „TAK”.
7. End with one line naming Oskar's source the playbook cites.
