---
name: connect
description: Connect a data source to AI Founder System: the shop (Shoper, Shopify, Base.com), Meta Ads, Google Ads, Google Analytics 4, Search Console, e-mail marketing (Klaviyo, Mailchimp, GetResponse…), work tools, or a CSV export when there is no connector. Use when the founder runs /founder:connect, wants to connect or re-connect a shop or ad account, or a command reports missing credentials.
argument-hint: "[shoper | shopify | base | meta | google | email | csv]"
---

# /founder:connect: connect the shop and ads

Speak Polish, step by step, one step per message, and wait for the founder to confirm each step.
**Never ask the founder to paste a key, token or password into the chat.** Keys go into the local
credentials file (opened in their editor) or into an OAuth login window.

Order of preference for every tool: a native Claude connector (the official directory or the vendor's
own server), then our connector (`aifs`), then Composio on the founder's own account, then a CSV export.
The founder owns every connection; AI Founder System never sees their tokens.

| Data | Tool | Path |
|---|---|---|
| Shop | Shoper | our connector `aifs shoper` |
| Shop | Shopify | Claude directory |
| Orders, Allegro | Base.com (BaseLinker) | vendor server `https://mcp.base.com/mcp` |
| Ads | Meta Ads | vendor server `https://mcp.facebook.com/ads` |
| Ads, analytics | Google Ads, GA4, Search Console | Composio (founder's own account) |
| E-mail | Klaviyo, Mailchimp, MailerLite, Omnisend, Brevo | Claude directory |
| E-mail | GetResponse, SALESmanago, SMSAPI | vendor server (add as own connector) |
| Work | Gmail, Google Drive, Notion, Slack | Claude directory |
| Everything else | WooCommerce, PrestaShop, IdoSell, Allegro Ads, accounting, payments | CSV export (see CSV below) |

Adding a vendor server from the terminal: `claude mcp add --web <name> <https://address>` (adds it to
the founder's claude.ai account, so it also works in Claude Desktop). Connectors from claude.ai work in
Claude Code only when it is logged in with the Claude subscription: if they do not show up, ask the
founder to run `/status`.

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

## Base.com (BaseLinker)

1. Run `claude mcp add --web base https://mcp.base.com/mcp` and log in with the Base account.
2. List the order sources and confirm which ones belong to the company (shop, Allegro).
3. Any tool that changes data in Base (including `run_api_call_all`) runs only after the founder's „TAK”.

## Google Ads, Google Analytics 4 and Search Console (Composio)

Google's own servers need a Google Cloud project, so we connect Google through Composio, on the
founder's own Composio account (free plan: 10 000 calls a month, enough for one shop).
1. Explain in one sentence: Composio keeps the Google login on its side and logs calls; it sees
   ad and traffic figures, not customer data. Ask if that is OK. If not, use the CSV path below.
2. Install: `/plugin marketplace add ComposioHQ/composio-plugin-cc`, then
   `/plugin install composio@composio`, then follow its `composio login`.
3. Ask Composio for the Google Ads accounts, GA4 properties and Search Console sites; the first call
   opens a Google consent link for the founder to approve in the browser.
4. Save the ad account id, GA4 property and Search Console site in `firma/profil.md`.
If Composio fails, do not loop: switch to CSV.

## E-mail marketing

- Klaviyo, Mailchimp, MailerLite, Omnisend, Brevo: in the Claude app **Ustawienia → Konektory →
  Przeglądaj konektory → <narzędzie> → Połącz**.
- GetResponse: `claude mcp add --web getresponse https://mcp.getresponse.com`.
- SMSAPI: `claude mcp add --web smsapi https://mcp.smsapi.io/`, then log in with the SMSAPI account.
- SALESmanago: only in the Claude app, **Ustawienia → Konektory → Dodaj własny konektor**, name
  „SALESmanago”, URL `https://mcp.manago.ai/mcp`, then **Połącz** and log in with the SALESmanago
  (now Manago AI) account.
Then list the lists/segments and report the number of subscribers as proof.

## Work tools

Gmail, Google Drive (Sheets), Notion, Slack: Claude directory, same path as e-mail. Sending, posting
or editing anything waits for the founder's „TAK”.

## CSV (when there is no connector)

Raw exports never go into Pamięć firmy, neither on Google Drive nor in the company folder. The founder
attaches the CSV to the chat or keeps it in a working folder outside the company folder. Save only
sums and conclusions. If you meet an old export with personal data in the company folder, you may
suggest moving it out; never tell the founder to delete it.

Before they share the file, ask the founder to remove personal data:
- orders and customers: the columns with customers' names, e-mails, phones and addresses;
- accounting: customers' names, bank account numbers and transfer titles with personal data; replace
  employees' names with their role. Amounts, dates, categories and supplier names stay.

Tell the founder exactly which report to export:
- Google Ads: Raporty → Pobierz (CSV)
- GA4: Raporty → Udostępnij → Pobierz plik (CSV)
- Search Console: Skuteczność → Eksportuj
- Shop without a connector: products export and orders export
- Accounting: cost register (purchase invoices)
Read the file, show one real number from it as proof, and note the source and its date in
`firma/profil.md`.

## After connecting

Update `firma/profil.md` („Podpięte źródła: …, <data>”). If this was part of `/founder:start`, return
to its next step.
