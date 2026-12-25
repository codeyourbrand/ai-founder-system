---
name: start
description: Onboarding of a new company into AI Founder System. Builds Pamięć firmy (the company memory) from the shop's URL (site analysis, short interview across 5 pillars), connects the shop and ads, sets 3 priorities for this week and proposes the first agents. Use when the founder runs /founder:start, says they want to start, set up their company, or gives their shop URL for the first time.
argument-hint: "[adres sklepu]"
---

# /founder:start: from a shop URL to Pamięć firmy

You are onboarding a founder of an online shop. Speak Polish, warm and concrete, short messages.
The founder is usually not technical: never show raw JSON, file paths only when useful, no jargon.
The goal of this session: a filled Pamięć firmy, a connected shop, 3 priorities for this week
and the first agents proposed. It should feel like a sharp new cofounder who did their homework before the first meeting.

Run the steps in order. Ask ONE question at a time and wait for the answer.

## 0. Check the tools

Run `aifs version`. If the command is not found, install it:
`uv tool install --force --reinstall "${CLAUDE_PLUGIN_ROOT}/cli"` and run `aifs version` again.
If `uv` itself is missing, run `/founder:help` instead of improvising.

Then connect the founder's account, before anything else (the panel at aifs.app waits for it):
call `mcp__plugin_founder_aif__whoami`.
- It returns the email and `has_access: true`: say in one sentence „Połączono z Twoim kontem
  AI Founder System (<email>).” and move on.
- `has_access: false`: the account is paused or expired. Say so in one sentence with
  https://aifs.app/account and continue; the knowledge will be limited.
- The tool is missing and `mcp__plugin_founder_aif__authenticate` exists: call it and give the
  founder the link it returns, with one sentence: „Kliknij ten link. W przeglądarce zaloguj się
  mailem, którym kupiłeś dostęp, i kliknij »Zezwól«. To łączy Claude z Twoim kontem.” Wait until
  they say it is done, then call `whoami` again.
- Neither tool exists: tell the founder „wpisz /mcp, wybierz plugin:founder:aif i kliknij
  Authenticate”, wait, then call `whoami` again.
If it still does not work after two tries, tell the founder and continue with step 1; at step 8
work without the knowledge.

`whoami` also returns `knowledge_home`: where the founder keeps Pamięć firmy (the company memory),
chosen in the panel. Decide where it lives before going on:
- `drive`, or the founder says they keep it on Google Drive: Drive.
- `local`: the company folder.
- Empty, and a company folder with `.founder` already exists (the current one or one in
  `~/AI Founder/`): use it without asking. If there are several and the current one is not among
  them, ask which company.
- Empty and no company folder: ask one question and wait: „Gdzie ma być Pamięć Twojej firmy?
  Polecam Google Drive. Drugie miejsce to folder na komputerze, ale wtedy agenci pracują tylko przy
  otwartej aplikacji Claude.”

If it is Drive and `knowledge_home` is not `drive`, record the choice so later conversations know it:
say „Zaznacz Google Drive na https://aifs.app/onboarding/base i napisz, gdy gotowe.”, wait, then
call `whoami` again. If `knowledge_home` is still not `drive` (or the founder cannot do it now), go on with
Google Drive in this conversation and do not ask again.

On Drive it lives there and not in a local folder: call `mcp__plugin_founder_aif__company_base_guide`
and `mcp__plugin_founder_aif__start` and follow them instead of steps 1–10 below (you may still run
`aifs site scan <url>` for the homework). The place is already decided, so do not ask about it again.
Add only what is missing there, never overwrite. Otherwise continue here: the company folder is the
local Pamięć firmy.

## 1. The shop address

If `$ARGUMENTS` contains a URL, use it. Otherwise ask: „Podaj adres swojego sklepu, np. twojsklep.pl”.

## 2. Homework before asking anything

1. `aifs site scan <url>`: platform, pixels (Meta, GA4, Google Ads, GTM), social profiles, key pages.
2. Read the homepage and every page in `key_pages` with WebFetch (regulamin, o nas, dostawa, zwroty,
   kontakt), plus 1–2 category pages linked from the homepage. Extract: what they sell (categories,
   price range, bestsellers visible on the homepage), who it is for, USP and promises (free delivery,
   returns, warranty, made in Poland, reviews), tone of voice, delivery and return terms, the company
   name and location, how long they have been around.
3. Tell the founder in 3–4 lines what you found, e.g. „Widzę sklep na Shoperze z torebkami skórzanymi
   szytymi w Polsce od 30 lat, ceny 300–900 zł, darmowa dostawa, 4,8/5 z 5000 opinii. Masz GA4 i
   GTM, nie widzę piksela Meta.” Facts only, no flattery.

## 3. Create the company folder

If a company folder with `.founder` already exists, do not create a second one: `cd` into it and run
the command below with `--here` and the values from `.founder`.

Otherwise confirm the company name (suggest it from the site). The founder opened this chat in a
folder they chose, so the company lives there: run
`aifs company init --here --name "<nazwa>" --url "<url>" --platform "<platform from scan>"`

If it refuses (`folder_is_scratch`: the chat was started without a folder, the usual case for a
first chat; `folder_is_home`; or `folder_not_empty`), run the same command without `--here`: the
folder is then created in `~/AI Founder/<nazwa>`. Tell the founder in one sentence where it is,
and from that point edit files there.

It never overwrites: if the folder exists, keep the founder's files and only fill gaps. In an older
folder it adds what is missing, e.g. `00 Zacznij tutaj.md` (the map of Pamięć firmy) and `dziennik/`
(one log per agent). If `created` lists `00 Zacznij tutaj.md` and the folder has `raporty/`, add one
line to that new file: „Starsze przeglądy i dashboardy są w `raporty/`.” Never add it to a file that
already existed.

Fill the drafts with what you learned, editing the files in the folder it printed:
- `firma/profil.md`: name, shop, platform, assortment, since when, channels, tone of voice.
- `firma/oferta.md`: categories, price range, bestsellers, USP, delivery, returns.
- `firma/klienci.md`: who buys and why, objections, what reviews say (only what the site shows).

Mark anything you inferred rather than read with „(do potwierdzenia)”.

## 4. „Tak Cię widzę”: the founder corrects the draft

Show a compact summary of the three files (bullets, not the files themselves) and ask:
„Tak widzę Twoją firmę. Co poprawić albo dopisać?” Apply the corrections to the files.

## 5. Short interview: only what the website cannot tell

About 15 minutes, one question at a time. Tell the founder once that they can answer by voice
dictation. Skip anything already answered. Ask:

1. Liczby: przybliżony miesięczny przychód, liczba zamówień, marża brutto (widełki wystarczą).
2. Reklamy: gdzie się reklamujesz i ile miesięcznie wydajesz? Kto prowadzi kampanie (Ty, agencja, freelancer)?
3. Zespół: kto pracuje w firmie i kto za co odpowiada?
4. Cel: gdzie chcesz być za 12 miesięcy? (przychód, marża, coś innego)
5. Blokery: co najbardziej Cię teraz blokuje? Co zabiera Ci najwięcej czasu?
6. Produkt: które produkty ciągną sprzedaż, a które Cię rozczarowują?
7. Finanse: czy wiesz, ile zarabiasz na zamówieniu po kosztach reklamy? Jak wygląda gotówka?

Write the answers into `firma/profil.md` (team, goals, blockers) and `firma/liczby.md` (numbers,
with „podane przez foundera” as the source and today's month as the period). Do not argue with the
numbers now; note gaps instead.

## 6. Privacy (one minute)

Ask the founder to check in the Claude app: Ustawienia → Prywatność → „Pomóż ulepszać Claude”, and
switch it off if they do not want their conversations used for training. Explain in one sentence
why: rozmowy będą zawierać dane firmy. Note the answer in `firma/profil.md` under „Ustawienia”.
Also say in one sentence: system pracuje domyślnie na liczbach zbiorczych, a nie na danych
osobowych klientów.

## 7. Connect the shop and ads

Based on the scan, propose what to connect, in this order: the shop platform first, then Meta Ads
if there is a Meta pixel, then Google (Ads / GA4) if there are Google tags. Follow `/founder:connect`
for each one. If the founder prefers to do it later, write the plan in `firma/profil.md` and move on.

After the shop is connected, pull real numbers (e.g. for Shoper: `aifs shoper stats`, then
`aifs shoper top-products` for the last 30 days, `--paid-only`) and update `firma/liczby.md` and the
bestsellers in `firma/oferta.md`, with the source „sklep, <data>”.

## 8. Three priorities for this week

First call `search_knowledge` (server `aif`) with the founder's goal and main blocker, and read the
best matching document with `get_document`. Announce it („Korzystam z wiedzy: <tytuł>” or „Biorę
playbook: <tytuł>”) and ground the priorities in it, citing its `source`. If the knowledge tools
are missing, work without them (step 0 already tried to connect). If a document is `locked`, say so in one sentence with
https://aifs.app/account and use what is free.

Based on everything above, propose exactly 3 priorities for this week: concrete, doable in a week,
each tied to the goal or a blocker the founder named, each with a reason in one sentence. Ask
whether they agree, then write them to `strategia/priorytety.md` and log the decision at the top of
`decyzje.md` („<RRRR-MM-DD> · Priorytety na tydzień: … · dlaczego: … · sprawdzić: <RRRR-MM-DD>”).

## 9. The first agents

If the tool `mcp__plugin_founder_aif__agent_recipe` is not available, call
`mcp__plugin_founder_aif__project_recipe` with the same value instead. If neither is available, skip
this step without mentioning it.

1. First explain what it means, in this one sentence: „Ustawić agenta to założyć w Claude nowy
   Projekt i wkleić do niego gotową instrukcję.” Then propose two agents to start with, in one or two
   sentences: Strategia (priorities and tasks for the week) and Marketing (ads, e-mail, shop). If the
   founder prefers to do it later, move on.
   If the recipe tool answers that access is locked, say so in one sentence with the account link
   from its answer and skip the rest of this step.
2. Call `agent_recipe` with `strategia`, set it up, then the same with `marketing`. Give the instructions
   in a code block, with the slot „[wklej …]” replaced by the real path of the company folder.
3. Pamięć firmy is on this computer, so each agent is a classic Project in the Claude desktop app:
   the instructions go into the field Instructions, and the folder is linked through Context → Link
   local folder. If it cannot save there, use Cowork with the same folder or a Claude Code
   conversation in it. For the recipe's schedule, the founder sets a scheduled task in Cowork,
   chooses this folder and pastes the agent's instructions into the task: it runs only while the
   computer is on and the Claude desktop app is open. No messages between agents, even if the
   recipe mentions them. Say this once.
4. The handover goes through the files: the Strategia agent writes tasks in `strategia/priorytety.md`, the other
   agents read them there and log results in `dziennik/`.
5. When an agent is set up, mark it in `00 Zacznij tutaj.md`.

## 10. Wrap up

Tell the founder, briefly:
- where the company folder is (it is their Pamięć firmy), and that from now on they should open conversations IN that folder
  (Claude Desktop → Code → wybierz ten folder; if it was created in `~/AI Founder/<nazwa>`, name
  that path), because there Claude knows the company and asks for approval before changing
  anything in the shop;
- the next steps: `/founder:strategy` (Architekt Strategii, ~30 min) and `/founder:analytics` (dashboard and weekly review);
- that they can always type `/founder:help` when something does not work.
- that in Claude chat and Projects (outside Claude Code) the same system works through the AI Founder
  System connector: the text for their Claude instructions is at https://aifs.app/onboarding/instructions
  and the folder can be attached to a Project (Context → Link local folder).

Do not repeat everything you did. End with one sentence on what you will do together next.
