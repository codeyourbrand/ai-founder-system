---
name: shoper
description: The company's Shoper store, the source of truth for orders, sales, products, stock and customers. Use for any question about the shop's sales, orders, bestsellers, products or inventory when the shop runs on Shoper, and for approved changes to products, prices, descriptions, SEO and promotions. Not for ad performance.
---

# Shoper

Reads and changes the founder's Shoper store through the `aifs shoper` command (JSON output; it
handles auth, token cache, rate limits and response trimming). Never call the Shoper API with curl
or Python yourself: that skips the approval and the change log.

If a command returns `missing_credentials`, Shoper is not connected yet: run `/founder:connect`.

## Commands

| Command | Returns |
|---|---|
| `aifs shoper check` | Connection check (shop config + API version) |
| `aifs shoper stats` | Dashboard stats: sales, clients, subscribers |
| `aifs shoper orders [--limit N] [--paid 0/1] [--status ID] [--date-from YYYY-MM-DD] [--date-to YYYY-MM-DD] [--page N]` | Orders, newest first, trimmed. Rows include `user_order` (0 = that customer's first order), `user_id`, `registered`: enough for new-vs-returning and cohorts |
| `aifs shoper order ID` / `aifs shoper product ID` | One full order / product |
| `aifs shoper products [--limit N]` | Products, trimmed |
| `aifs shoper top-products --date-from A --date-to B [--top N] [--paid-only] [--rank-by revenue/qty] [--min-price N] [--by-model]` | Best sellers in a period, aggregated, ranked by revenue. First run of a quarter takes ~2 min (say so first), repeats are instant (cached per day) |
| `aifs shoper stock-snapshot [--top N]` | THE stock overview: health buckets, top zero-stock items. Never hand-page products for stock questions |
| `aifs shoper stocks-low [--threshold N]` | Up to 50 low-stock rows |
| `aifs shoper statuses` | Order status dictionary (id → name) |
| `aifs shoper activities` | Recent shop activity |
| `aifs shoper get PATH [--params JSON] [--all]` | Any `/webapi/rest/...` read. `--all` pages a list (cap 2000) into a file |
| `aifs shoper docs [PATH] [METHOD]` | The API reference: body schema, filters, permissions |
| `aifs shoper write ...` | Change something: see below |

Errors come back as `{"error", "hint"}`: read the hint and explain it to the founder in plain Polish.

## Numbers that bite (confirmed mistakes, do not repeat)

- `sold` / `sold_lifetime` is an ALL-TIME counter. Never present it as current bestsellers. For
  current sales use `top-products` with a date range.
- `top-products` counts all order statuses by default. For real sales use `--paid-only`, and always
  say which basis the numbers are on.
- Quantity rankings surface junk (1-grosz gifts, engravings, gift cards). Rank by revenue (default)
  and use `--min-price` before presenting a list.
- Customer analyses: page the orders LIST, never fetch orders one by one.
- Sales analytics: always `top-products`, never hand-page order-products.
- Filters: `--params '{"filters": "{\"stock.stock\":{\"<\":1}}"}'`; sort `order=date desc`;
  `limit` caps at 50.

More recipes (period comparisons, dead stock, baskets, thresholds): `references/analysis-recipes.md`.

## Changing the shop

Every change goes through one gated path. The founder approves it in Claude Code.

1. Find the endpoint: `aifs shoper docs products/93 PUT`. Build a body with ONLY the fields you
   change (partial PUT is fine, nested too).
2. Propose: `aifs shoper write PUT products/93 --body '{"stock": {"price": 129}}' --intent "<one
   plain Polish sentence: what this does for the founder>"`. Several changes = ONE proposal: write a
   JSON list `[{"method": "PUT", "path": "products/93", "body": {...}}, ...]` to a file in the
   company folder (`produkt/tmp/zmiany.json`) and run `aifs shoper write --ops-file <file> --intent "..."`.
   Fields that already have the value are dropped; `no_change` means nothing to do.
3. Show the founder the change as a short table **przed → po** in Polish, then in the SAME turn run
   `aifs shoper write --confirm <token>`. Claude Code asks the founder to approve that command; it
   runs only after they do. Never call `--confirm` twice.
4. Report the result per change: OK / STALE (changed meanwhile, skipped) / FORBIDDEN (the token
   lacks edit rights: tell the founder to extend the app permissions in Shoper: Aplikacje i
   integracje → Zewnętrzne aplikacje) / FAILED / UNKNOWN (may have been applied: check with `get`
   before proposing again). Never call a non-OK change done.

Approved changes land in `historia-zmian.md` in the company folder automatically. To undo, propose
the old values from there.

If the command answers `gate_not_armed`, the session is not in a company folder with approvals set
up: run `/founder:help`.

At launch, prefer low-risk changes: product descriptions, SEO fields, deactivating a product,
promotions. For price changes across many products, confirm the list with the founder first.

Never available: deleting anything except a promotion (`DELETE specialoffers/<id>`), `/bulk`,
`historical_lowest_price` (Shoper computes the Omnibus price itself).

## Shoper API map

- Products `products/{id}`: `translations.pl_PL.{name, description, short_description, seo_title,
  seo_description, seo_keywords, seo_url, active}`, `stock.{price, price_special, stock, active}`,
  `category_id`, `producer_id`, `code`, `ean`. **Prices are gross.**
- Photos: `get product-images --params '{"filters": "{\"product_id\": <id>}"}'`; public file:
  `<shop_url>/userdata/public/gfx/<gfx_id>.<extension>`.
- Change the URL via `seo_url` (`permalink` is read-only); offer a 301 via `POST redirects`.
- Stock deltas: `stock.stock_relative` instead of overwriting `stock.stock`.
- Variants have their own price (`product-stocks/{id}`, `price_type`). If a product has variants,
  ask which ones before changing "the price". Joins with other systems go by VARIANT codes.
- Temporary discounts are promotions: `POST specialoffers` (`product_id`, `discount`,
  `discount_type` 2 = amount / 3 = percent, `date_from`, `date_to`, `condition_type` 1).
- If the shop also runs Baselinker, stock and order statuses usually live there.
