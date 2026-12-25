# Shoper analysis recipes and pitfalls

Basis for every number below: `top-products` revenue = product lines only (no shipping, no returns). Name the basis in the answer.

## Reading the data correctly

- `top-products --top N` truncates to N rows. Any total (revenue, units) needs `--top 3000`; check `items_scanned` against the rows returned. The default top 25 silently undercounts.
- Order counts for a day or period come from the `_cache` block of `top-products` (`orders_paid` = paid, `orders` = all). Average order value = paid product-line revenue / `_cache.orders_paid` for the same range and basis; say the basis.
- One calendar day: `top-products --date-from D --date-to D --paid-only --top 3000`. Days are cached, so a multi-day sweep is cheap but must run as ONE background job with `notify_on_complete=true`, not a foreground loop.
- Paid revenue per day: the same call, summing `revenue`. It can differ slightly from order value including shipping.
- `stats` returns rolling windows (today, 7 and 30 days) plus all-time totals. It cannot answer a calendar-month or year-to-date question: use `top-products --paid-only` per period.
- `products --limit N` returns one page of 50 rows even when `count` is larger. For a full catalogue or to resolve product ids use `get products --all` (cap 2000 rows) and compare its row count with `count`. Above 2000, page explicitly with `limit: 50` and check unique ids against `count`. Absence from a capped list proves nothing.
- The search "alternative phrases" of a product are `translations.pl_PL.booster` (not `seo_keywords`). The trimmed `products` command omits it: read it via `get products` / `get products/<id>`.
- `top-products` rows carry name, qty and revenue but NO `product_id`. Collection or line totals are therefore a name match: sum the rows whose name contains the token, state how many rows matched, and say variants or renamed items may be missing. For joins by id (stock, baskets) use the order-line day buckets, which carry `product_id`.
- A date filter that returns zero rows is not proof of zero orders. Confirm by paging the newest-first list and reading the dates on the page; filters can lag right after a sync.
- Ad-hoc reads go through the CLI (`orders`, `get`, `top-products`). Do not import the script's helpers into your own snippet: the direct-API guard refuses it. If a read is missing, use `get PATH --params JSON --all`.
- Quote only numbers you have seen printed. A code run that only reports a line count did not show its values: write results to a file under the company folder's `analityka/tmp/`, print them in a separate call, and quote from that. Those files hold totals only: raw order or customer rows never go into the company folder (keep them in `~/.ai-founder-system/cache/` or another working folder outside it). Print `list(data.keys())` of a cached snapshot before indexing it; snapshot and cache files differ by command.
- Any loop that walks `orders --page N` needs a hard page cap and must stop on a short page (`count` is the window total). Run long scans as background jobs writing to a file. Read the paid-status ids once from `statuses`; never hardcode them across companies.

## Comparing periods and days

- Resolve relative dates ("wczoraj", "w sobote") from the current date in context and state the calendar date. Never decide a day "has not happened" from memory.
- Re-pull both windows fresh before saying which day or weekend was bigger. Remembered figures can carry another cutoff hour or revenue definition. If a quoted benchmark differs from the pull, show both, name the basis, and ask which definition the person uses.
- Two reads of one month that differ by tens of percent almost always mean a different basis (paid vs all statuses, gross vs net, day count, partial day). Pick one basis, state it, recheck before presenting a trend.
- Compare a promotion only on the dates in the campaign's own record or the dates the person confirmed. A weekday with no mechanic is a baseline day.
- Impact of a shop change (module, price, placement, promo) is measured from the exact date and hour the person gives; never infer it from the first sale in the data. Before/after shows association only; state the cart or order counts of both windows and do not call a 1-2 order difference an effect.
- Promo day vs baseline: baseline = the last 4 same-weekday days without a promotion, excluding the day after a product premiere. Compare orders, revenue, pieces and average basket with the baseline mean. Orders and revenue both up = it worked; more orders with flat revenue = weak; falling basket with rising revenue = report both sides, no win/loss call without margin.
- Finding a past event from a vague hint ("sometime in January"): scan every day of the candidate window per day and pick the peak of paid revenue; do not stop at the first similar weekend.
- Price-band share ("how many pieces under a limit"): pull the period once with `--paid-only --top 3000`, unit price = revenue / qty (approximate), drop accessories with a floor price, report rows under/over, median unit price and share of pieces.
- Before calling a top seller "thinning" or "sold out", check what it belongs to (pre-sale, limited drop, collaboration): those sell out by design. Look in `firma/oferta.md` or ask.

## Stock vs sales

- Zero-stock list in `stock-snapshot` is sorted by lifetime sales, so an old model can top it while no longer selling. Check the paid units of the last 90 days (`top-products --paid-only --by-model --top 500`) before calling a zero-stock item "rotating". Rotating + zero stock: restock first, do not discount. Not selling + zero stock: low discount risk.
- Dead stock (stock on hand, no sales in the window): (1) `stock-snapshot --top 3000`, read the per-product file (`stock`, `price`; its `sold` is all-time, ignore it); (2) `top-products --paid-only --top 3000` for the window (default 90 days); (3) dead = stock > 0, name not in the sold set, average unit price above the person's floor; (4) drop test/placeholder products, service lines (personalisation, engraving) and off-category items, and say how many rows and why; (5) report units and stock value (stock x price) as totals first, then the top 10-25 by value; say the match is by name.
- Sales of a hand-picked list (shop tab, manual ranking): the unit is the MODEL. Resolve ids with `get products --all`, stock from the snapshot ("stock as of today"), sales from one `top-products --paid-only --top 3000` call; match by lowercase model-name prefix, print matched row count per model, and report a model with zero matched rows as zero sales instead of dropping it. Prefix matching can merge models with short shared names: check the printed matches. A list order from an earlier date is a hypothesis, not an error.

## Baskets and thresholds (order-line day buckets)

Source: `~/.ai-founder-system/cache/shoper/buckets/order-lines/<YYYY-MM-DD>.json`: `lines[]` (`order_id`, `product_id`, `name`, `price` = gross unit price, `quantity`, `paid`) plus `orders` and `orders_paid`. Fill missing days first with a per-day `top-products` run.

1. Keep only paid lines; skip missing or empty files.
2. Group by `order_id`: basket value = sum(price x quantity), product set = set of `product_id`.
3. Bin baskets into bands around the threshold; report carts per band.
4. Co-purchase for product X: among orders containing X, count other `product_id`s and divide by the number of orders with X (state this denominator).

The bucket basket is product-line value before shipping and order-level discounts: say so when a threshold is the question. Bands of a few dozen carts move by noise; state the base size.
