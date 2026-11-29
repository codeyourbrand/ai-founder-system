---
name: connect
description: Connect a data source to AI Founder System: the shop (Shoper, Shopify), Meta Ads, Google Ads, Google Analytics 4. Use when the founder runs /founder:connect, wants to connect or re-connect a shop or ad account, or a command reports missing credentials.
argument-hint: "[shoper | shopify | meta | google]"
---

# /founder:connect: connect the shop and ads

Speak Polish, step by step, one step per message, and wait for the founder to confirm each step.
**Never ask the founder to paste a key, token or password into the chat.** Keys go into the local
credentials file (opened in their editor) or into an OAuth login window.

If `$ARGUMENTS` names a source, connect that one. Otherwise check `firma/profil.md` / `.founder` for
the platform and ask which source to connect.

After each connection run its check command and show the founder one real number from their data
(e.g. last 30 days revenue) as proof it works.

## Shoper (our connector, `aifs shoper`)

1. Ask the founder to open the Shoper admin panel and go to **Aplikacje i integracje → Zewnętrzne
   aplikacje**, then add a new application (any name, e.g. „AI Founder System”).
2. Permissions: **read** for orders, products, product stocks, categories, statistics. If the founder
   wants Claude to edit descriptions, SEO or promotions, also **Produkty, Warianty produktów,
   Promocje: odczyt + dodawanie + edycja**. Explain: every change still waits for their approval.
3. Run `aifs connect shoper`. It opens `credentials.json` in their editor. They paste the shop
   address (`shop_url`) and the generated token (`api_token`) and save the file.
4. Run `aifs shoper check`, then `aifs shoper stats` and report one number.

Errors: `auth_failed` = wrong or inactive token (generate again); `missing_credentials` = the file
was not saved or a field is empty; FORBIDDEN on a write = missing edit permission (step 2).

## Shopify (official Shopify connector)

1. In the Claude app: **Ustawienia → Konektory → Przeglądaj konektory → Shopify → Połącz**, and log in
   to the store admin.
2. Back here, check the Shopify tools are available (they appear as `mcp__…shopify…` tools) and ask
   for the last 30 days of orders.
If the tools do not show up in this session, ask the founder to start a new conversation in the
company folder.

## Meta Ads (official Meta connector)

1. In the Claude app: **Ustawienia → Konektory → Dodaj własny konektor**, name „Meta Ads”, URL
   `https://mcp.facebook.com/ads`, then **Połącz** and log in with the Facebook account that has access
   to the ad account.
2. Back here, list the ad accounts and confirm which one belongs to the company. Save its id and name
   in `firma/profil.md` under „Kanały marketingu”.

## Google Ads and Google Analytics 4

Connected through an aggregator with one Google login (the exact provider is being finalised). Until
it is available in this version, tell the founder honestly, and offer the fallback: export a report
as CSV (Google Ads: Raporty → Pobierz; GA4: Raporty → Udostępnij → Pobierz plik) into the company
folder's `analityka/` and you will work from the file.

## After connecting

Update `firma/profil.md` („Podpięte źródła: …, <data>”). If this was part of `/founder:start`, return
to its next step.
