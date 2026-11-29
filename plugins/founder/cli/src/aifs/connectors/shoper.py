#!/usr/bin/env python3
"""aifs shoper — Shoper REST client (reads + gated writes). Ported from Founder360.

Auth (primary): SHOPER_API_TOKEN from the shop admin's "Zewnętrzne aplikacje" —
used DIRECTLY as a Bearer token, no exchange (verified on a live shop 2026-07-11).
Auth (legacy fallback, kept for webapi-user credentials): OAuth2 client
credentials (POST /webapi/rest/auth, Basic client_id:client_secret); token
cached in ~/.ai-founder-system/cache/.shoper-token.json, re-auth on 401.

Reads: curated commands + `get PATH` (any GET, `--all` pages a list endpoint).
Writes: ONE generic path — `write` proposes (diff + pending file), `write --confirm`
executes after the person approves the Claude Code permission prompt. No other code path writes.

Credentials: ~/.ai-founder-system/credentials.json ("shoper": shop_url, api_token), set up by
`aifs connect shoper`; SHOPER_* environment variables override the file.
"""

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import bucketcache, gatedwrite
from ..core import aifs_home, connector_credentials

TIMEOUT = 30
TOKEN_MARGIN = 60  # refresh this many seconds before assumed expiry
TOKEN_TTL_FALLBACK = 1800  # if the API doesn't return expires_in
CACHE_TTL_OPEN = 6 * 3600  # top-products cache for periods that include today
CACHE_TTL_STOCK = 3600  # stock-snapshot cache — stock moves during the day
RETRY_5XX_BACKOFF = (2, 5, 10)  # Shoper threw live 500s mid-fetch (live 2026-08-24)
REST_PREFIX = "/webapi/rest/"
REF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "references",
                        "shoper-openapi.json")


def die(error, hint):
    print(json.dumps({"error": error, "hint": hint}, ensure_ascii=False))
    sys.exit(1)


def env():
    """Credentials from ~/.ai-founder-system/credentials.json ("shoper" key); env vars win."""
    c = connector_credentials("shoper")
    url = (os.environ.get("SHOPER_SHOP_URL") or c.get("shop_url") or "").rstrip("/")
    api_token = os.environ.get("SHOPER_API_TOKEN") or c.get("api_token") or ""
    cid = os.environ.get("SHOPER_CLIENT_ID") or c.get("client_id") or ""
    sec = os.environ.get("SHOPER_CLIENT_SECRET") or c.get("client_secret") or ""
    if not (url and (api_token or (cid and sec))):
        die("missing_credentials",
            "Shoper nie jest jeszcze podpięty. Uruchom /founder:connect shoper.")
    if not url.startswith("http"):
        url = "https://" + url
    return url, api_token, cid, sec


def token_path():
    return os.path.join(aifs_home(), "cache", ".shoper-token.json")


def fetch_token(url, cid, sec):
    req = urllib.request.Request(f"{url}/webapi/rest/auth", method="POST")
    basic = base64.b64encode(f"{cid}:{sec}".encode()).decode()
    req.add_header("Authorization", f"Basic {basic}")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        die("auth_failed", f"HTTP {e.code} from /webapi/rest/auth — check client_id/"
            f"client_secret and that the application is active in the shop admin panel.")
    except Exception as e:
        die("shop_unreachable", f"Could not reach {url}: {e}")
    tok = data.get("access_token")
    if not tok:
        die("auth_failed", f"No access_token in auth response: {str(data)[:200]}")
    expires = int(data.get("expires_in") or TOKEN_TTL_FALLBACK)
    cache = {"token": tok, "exp": time.time() + expires - TOKEN_MARGIN, "shop": url}
    try:
        fd = os.open(token_path(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except Exception:
        pass  # cache is an optimization, not a requirement
    return tok


def get_token(url, cid, sec, force=False):
    if not force:
        try:
            c = json.load(open(token_path(), encoding="utf-8"))
            if c.get("shop") == url and c.get("exp", 0) > time.time():
                return c["token"]
        except Exception:
            pass
    return fetch_token(url, cid, sec)


IDEMPOTENT = ("GET", "PUT")


def _has_relative_key(obj):
    """True if any key at any depth ends in `_relative` (a DELTA, e.g. stock.stock_relative)."""
    if isinstance(obj, dict):
        return any(str(k).endswith("_relative") or _has_relative_key(v) for k, v in obj.items())
    if isinstance(obj, list):
        return any(_has_relative_key(v) for v in obj)
    return False


WRITE_SCOPE_HINT = (
    "The shop's integration token has no edit rights for this area. Tell the person to extend "
    "the integration in the Shoper panel (Aplikacje i integracje → Zewnętrzne aplikacje): "
    "Produkty, Warianty produktów, Promocje at 'Odczyt + dodawanie + edycja'.")


UNKNOWN_HINT = ("The change may or may not have been applied — verify with `get` before "
                "proposing it again.")


class ShoperError(Exception):
    def __init__(self, error, hint, status=None):
        super().__init__(f"{error}: {hint}")
        self.error, self.hint, self.status = error, hint, status


def shoper_request(method, path, params=None, body=None):
    """One /webapi/rest/... call; raises ShoperError instead of exiting (the write executor
    reports per op). Retries once on 401 (legacy re-auth) and once on 429 (Retry-After);
    GET/PUT (except a PUT with a `*_relative` delta) also retry up to 3 times on 5xx and transient network errors (backoff 2/5/10 s;
    both seen live killing long bucket fetches, 2026-08-24). POST/DELETE (and delta PUTs) are never retried
    on 5xx/network errors — a lost response may already have been applied."""
    url, api_token, cid, sec = env()
    qs = ("?" + urllib.parse.urlencode(params)) if params else ""
    full = f"{url}{path}{qs}"
    data = None if body is None else json.dumps(body).encode()
    # a PUT carrying a delta (`*_relative`) is NOT idempotent: a retry after a lost response
    # would apply it twice, and the STALE check cannot see it
    retry_ok = method in IDEMPOTENT and not (method == "PUT" and _has_relative_key(body))
    reauthed = retried_429 = False
    fivexx = transient = 0
    force_token = False
    while True:
        # External-app API tokens are static Bearer credentials — no exchange,
        # no cache, nothing to refresh on 401.
        tok = api_token or get_token(url, cid, sec, force=force_token)
        force_token = False  # one-shot: only the attempt right after a 401 forces
        req = urllib.request.Request(full, data=data, method=method)
        req.add_header("Authorization", f"Bearer {tok}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                text = r.read()
            # parsed OUTSIDE the try: a 2xx write with an empty/non-JSON body (204 on
            # DELETE) was applied and must never be reported as a transport failure
            if isinstance(text, bytes):
                text = text.decode("utf-8", "replace")
            if not text.strip():
                return None
            try:
                return json.loads(text)
            except ValueError:
                if method == "GET":
                    raise ShoperError("bad_response", f"{path}: non-JSON body: {text[:200]}")
                return None
        except urllib.error.HTTPError as e:
            if e.code == 401:
                if api_token:
                    raise ShoperError("auth_failed", "Shoper rejected the API token (401). Tell the "
                                      "person to re-connect Shoper with /founder:connect shoper.", 401)
                if not reauthed:
                    reauthed = True  # stale exchanged token — re-auth once
                    force_token = True
                    continue
            if e.code == 429 and not retried_429:
                retried_429 = True
                try:
                    wait = int(e.headers.get("Retry-After") or 3)
                except (TypeError, ValueError):  # HTTP-date form is legal too
                    wait = 3
                time.sleep(min(wait, 15))
                continue
            if e.code >= 500 and retry_ok and fivexx < len(RETRY_5XX_BACKOFF):
                time.sleep(RETRY_5XX_BACKOFF[fivexx])
                fivexx += 1
                continue
            text = ""
            try:
                text = e.read().decode()[:200]
            except Exception:
                pass
            if e.code == 403:
                if method == "GET":
                    raise ShoperError("insufficient_scope",
                                      f"Token lacks a *_read scope for {path}: {text}", 403)
                raise ShoperError("insufficient_scope", f"{WRITE_SCOPE_HINT} ({method} {path}: {text})", 403)
            if e.code >= 500 and not retry_ok:
                raise ShoperError("outcome_unknown", f"{UNKNOWN_HINT} ({method} {path}: HTTP {e.code})", e.code)
            raise ShoperError(f"http_{e.code}", f"{path}: {text}", e.code)
        except ShoperError:  # bad_response raised in the try body
            raise
        except (urllib.error.URLError, TimeoutError) as e:
            # HTTPError is a URLError subclass but is caught above, so only non-HTTP
            # failures (DNS, TLS handshake, resets, timeouts) land here.
            if retry_ok and transient < len(RETRY_5XX_BACKOFF):
                time.sleep(RETRY_5XX_BACKOFF[transient])
                transient += 1
                continue
            if not retry_ok:
                raise ShoperError("outcome_unknown", f"{UNKNOWN_HINT} ({method} {path}: {e})")
            raise ShoperError("shop_unreachable", f"{full}: {e}")
        except Exception as e:
            if not retry_ok:
                raise ShoperError("outcome_unknown", f"{UNKNOWN_HINT} ({method} {path}: {e})")
            raise ShoperError("shop_unreachable", f"{full}: {e}")


def api_get(path, params=None):
    """GET a /webapi/rest/... path; on failure print the error JSON and exit."""
    try:
        return shoper_request("GET", path, params)
    except ShoperError as e:
        die(e.error, e.hint)


def out(data):
    print(json.dumps(data, ensure_ascii=False, indent=1))


# --- trimming -------------------------------------------------------------

ORDER_FIELDS = ("order_id", "date", "status_id", "sum", "paid", "currency_id",
                "shipping_id", "payment_id", "email", "delivery_date", "confirm_date",
                # new-vs-returning signals — the list carries them natively; never
                # fetch orders one-by-one to get these (live incident 2026-08-20)
                "user_order", "user_id", "registered")
PRODUCT_FIELDS = ("product_id", "code", "stock", "translations", "category_id")


def build_orders_params(limit, paid=None, status=None, date_from=None,
                        date_to=None, page=None):
    # Shoper sort syntax is SQL-like ("date desc"); "-date" 404s (live 2026-07-11).
    params = {"limit": min(limit, 50), "order": "date desc"}
    if paid is not None:
        params["filters[is_paid]"] = paid
    if status is not None:
        params["filters[status_id]"] = status
    date_filter = {}
    if date_from:
        date_filter[">="] = date_from
    if date_to:
        date_filter["<="] = date_to
    if date_filter:
        params["filters"] = json.dumps({"date": date_filter})
    if page:
        params["page"] = page
    return params


def trim(item, fields):
    slim = {k: item.get(k) for k in fields if k in item}
    # product name lives under translations.<locale>.name — surface the first one
    tr = slim.pop("translations", None)
    if isinstance(tr, dict) and tr:
        first = next(iter(tr.values()))
        if isinstance(first, dict):
            slim["name"] = first.get("name")
    st = item.get("stock")
    if isinstance(st, dict):
        slim["stock"] = {k: st.get(k) for k in ("price", "stock", "active") if k in st}
    return slim


# --- sales aggregation ------------------------------------------------------
# Shoper has NO server-side aggregation (probe 2026-07-11, live shop): the only
# tractable path for "best sellers in a period" is: resolve the date range to an
# order_id range (orders ARE date-filterable and id-ordered), then page
# order-products with an order_id-range filter (max 50/page; bigger limits
# silently fall back to 10) and aggregate locally. A quarter (~11k items) is
# ~230 requests ≈ 2-4 min — always run this as ONE command, never page by hand.

def aggregate_order_products(items, paid_ids=None, by="name"):
    """Aggregate order-product lines into [{name, qty, revenue}].
    by="name" (default) groups by the order-line name (per variant, as before).
    by="product_id" groups by the parent product (the MODEL) — consolidating a
    model's size/colour variants that Shoper carries as separate stock_ids under
    one product_id. Label = the most common order-line name for that product_id
    (the model name in a properly-configured variant shop)."""
    groups = {}
    for it in items:
        if paid_ids is not None and str(it.get("order_id")) not in paid_ids:
            continue
        nm = it.get("name") or f"product_id={it.get('product_id')}"
        key = str(it.get("product_id") or nm) if by == "product_id" else nm
        q = int(float(it.get("quantity") or 1))
        g = groups.setdefault(key, {"qty": 0, "revenue": 0.0, "_names": {}})
        g["qty"] += q
        g["revenue"] += q * float(it.get("price") or 0)
        g["_names"][nm] = g["_names"].get(nm, 0) + 1
    products = [{"name": max(g["_names"], key=g["_names"].get),
                 "qty": g["qty"], "revenue": round(g["revenue"], 2)}
                for g in groups.values()]
    return sorted(products, key=lambda p: -p["qty"])


def rank_products(products, rank_by="revenue", min_price=0.0, top=25):
    """Rank the aggregated product list for presentation.

    Default ranking is by REVENUE: qty ranking puts freebies and add-ons
    (1-grosz gadgets, engravings, gift cards, care products) on top of every
    "top products" list. min_price drops products whose average unit price
    (revenue/qty) is below the threshold. Returns (ranked_top, dropped_count).
    """
    kept = products
    dropped = 0
    if min_price > 0:
        kept = [p for p in products
                if p.get("qty") and p["revenue"] / p["qty"] >= min_price]
        dropped = len(products) - len(kept)
    key = "qty" if rank_by == "qty" else "revenue"
    ranked = sorted(kept, key=lambda p: -(p.get(key) or 0))
    return ranked[:top], dropped


def status_note(paid_only, paid_orders=None, orders_seen=None):
    if paid_only:
        detail = (f" ({paid_orders} of {orders_seen} orders in range)"
                  if paid_orders is not None else "")
        return f"paid orders only (order.paid > 0){detail}"
    return ("all order statuses included (also unpaid/cancelled) — "
            "pass --paid-only for paid sales only")


# --- order-line bucket fetch (DateBucketCache backend) ----------------------

SECONDS_PER_PAGE_EST = 0.8  # live scale: a quarter ≈ 230 pages ≈ 2-4 min


def progress(msg):
    print(f"# {msg}", file=sys.stderr, flush=True)


def order_lines_dir():
    return os.path.join(aifs_home(), "cache", "shoper", "buckets", "order-lines")


def fetch_span_order_lines(date_from, date_to):
    """fetch_span for DateBucketCache: one date-filtered /orders scan (builds
    order_id -> (day, paid) and the span's id range), then one /order-products
    scan over that id range (monotonic order ids — live-proven assumption).
    Returns {day: {"lines": [...], "orders": n, "orders_paid": m}}; days with
    no orders are simply absent (bucketcache writes them as empty)."""
    f = json.dumps({"date": {">=": date_from, "<=": f"{date_to} 23:59:59"}})
    meta = {}  # order_id -> (day, paid)
    id_lo = id_hi = None
    page, pages = 1, 1
    while page <= pages:
        d = api_get("/webapi/rest/orders",
                    {"limit": 50, "page": page, "order": "date asc",
                     "filters": f})
        pages = int(d.get("pages") or 1)
        if page == 1:
            count = int(d.get("count") or 0)
            est_pages = pages + max(1, count * 2 // 50)  # ~2 lines/order
            est_min = max(1, round(est_pages * SECONDS_PER_PAGE_EST / 60))
            progress(f"fetching {date_from}..{date_to}: {count} orders, "
                     f"~{est_pages} pages, est ~{est_min} min")
        for o in d.get("list", []):
            oid = str(o.get("order_id"))
            day = str(o.get("date") or "")[:10]
            try:
                paid = float(o.get("paid") or 0) > 0
            except (TypeError, ValueError):
                paid = False
            meta[oid] = (day, paid)
            try:
                i = int(oid)
                id_lo = i if id_lo is None or i < id_lo else id_lo
                id_hi = i if id_hi is None or i > id_hi else id_hi
            except ValueError:
                pass
        page += 1
    if not meta:
        return {}

    by_day = {}
    for oid, (day, paid) in meta.items():
        b = by_day.setdefault(day, {"lines": [], "_orders": 0, "_paid": 0})
        b["_orders"] += 1
        b["_paid"] += 1 if paid else 0

    if id_lo is None:
        # every order id in the span was non-numeric — no id-range filter possible
        return {day: {"lines": [], "orders": b["_orders"],
                      "orders_paid": b["_paid"]} for day, b in by_day.items()}

    item_filter = json.dumps({"order_id": {">=": str(id_lo), "<=": str(id_hi)}})
    page, pages = 1, 1
    while page <= pages:
        d = api_get("/webapi/rest/order-products",
                    {"limit": 50, "page": page, "filters": item_filter})
        pages = int(d.get("pages") or 1)
        if page % 20 == 0:
            progress(f"  …page {page}/{pages}")
        for it in d.get("list", []):
            oid = str(it.get("order_id"))
            if oid not in meta:
                continue  # outside the span (paranoia; ids are monotonic)
            day, paid = meta[oid]
            by_day[day]["lines"].append({
                "order_id": oid, "product_id": it.get("product_id"),
                "name": it.get("name"),
                "price": float(it.get("price") or 0),
                "quantity": int(float(it.get("quantity") or 1)),
                "paid": paid})
        page += 1
    return {day: {"lines": b["lines"], "orders": b["_orders"],
                  "orders_paid": b["_paid"]} for day, b in by_day.items()}


def cmd_top_products(date_from, date_to, top, no_cache=False, paid_only=False,
                     rank_by="revenue", min_price=0.0, by_model=False):
    if date_from > date_to:
        die("bad_range", f"date_from {date_from} is after date_to {date_to}.")
    # Fetch-layer cache (spec 2026-08-24): per-day raw order-line buckets.
    # Every aggregation variant (--paid-only / --by-model / --rank-by /
    # --min-price / --top) computes locally from the SAME buckets, so any
    # overlapping date range — however phrased — reuses prior fetches.
    cache = bucketcache.DateBucketCache(
        order_lines_dir(), fetch_span_order_lines,
        ttl_open=CACHE_TTL_OPEN, settle_days=7, progress=progress)
    lines, stats = cache.load_range(date_from, date_to, no_cache=no_cache)
    if not stats["orders"]:
        die("no_orders", f"No orders between {date_from} and {date_to}.")
    use = [ln for ln in lines if ln["paid"]] if paid_only else lines
    products = aggregate_order_products(
        use, None, by="product_id" if by_model else "name")
    ranked, dropped = rank_products(products, rank_by, min_price, top)
    out({
        "date_from": date_from, "date_to": date_to,
        "items_scanned": len(use),
        "note": status_note(paid_only, stats["orders_paid"], stats["orders"]),
        "ranked_by": rank_by, "by_model": bool(by_model),
        **({"min_price_dropped": dropped} if min_price > 0 else {}),
        "top": ranked,
        "_cache": {**stats,
                   "hint": "per-day bucket cache — pass --no-cache only to "
                           "force a FULL refetch of the whole range"},
    })


# --- stock snapshot ---------------------------------------------------------
# Shoper has no bulk-stock endpoint (`GET stocks` 400s: "Missing MODULE") and
# product-stocks caps at 50 rows — the only full-stock path is paging
# /products. This command does that ONCE, caches the result, and answers
# "how is stock overall" without 25 hand-paged calls in front of the user.

def stock_snapshot_path():
    return os.path.join(aifs_home(), "cache",
                        "shoper", "stock-snapshot.json")


SOLD_LIFETIME_NOTE = ("sold_lifetime is Shoper's ALL-TIME sold counter since the "
                      "shop opened — NOT current sales velocity. For current "
                      "bestsellers use top-products with a date range.")


def snapshot_product(p):
    """Compact one /products item to the fields stock analysis needs."""
    def as_int(v):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None

    def as_float(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    st = p.get("stock") if isinstance(p.get("stock"), dict) else {}
    tr = p.get("translations")
    name = None
    if isinstance(tr, dict) and tr:
        first = next(iter(tr.values()))
        if isinstance(first, dict):
            name = first.get("name")
    active = st.get("active") if st.get("active") is not None else p.get("active")
    return {"product_id": p.get("product_id"), "code": p.get("code"),
            "name": name, "stock": as_int(st.get("stock")),
            "price": as_float(st.get("price")),
            "sold_lifetime": as_int(st.get("sold")), "active": as_int(active)}


def summarize_stock(items):
    """Stock health buckets over ACTIVE products (inactive listed separately)."""
    active = [i for i in items if i.get("active") != 0]

    def s(i):
        return i.get("stock") or 0

    return {"products_total": len(items), "products_active": len(active),
            "zero_stock": sum(1 for i in active if s(i) == 0),
            "stock_1_5": sum(1 for i in active if 1 <= s(i) <= 5),
            "stock_6_10": sum(1 for i in active if 6 <= s(i) <= 10),
            "stock_over_10": sum(1 for i in active if s(i) > 10)}


def cmd_stock_snapshot(top, no_cache=False):
    snap = bucketcache.SnapshotCache(stock_snapshot_path(), CACHE_TTL_STOCK)
    c = snap.load(no_cache=no_cache)
    hit = c is not None
    if hit:
        items, fetched_iso = c["products"], c["fetched_at_iso"]
    else:
        items = []
        page, pages = 1, 1
        while page <= pages:
            d = api_get("/webapi/rest/products", {"limit": 50, "page": page})
            pages = int(d.get("pages") or 1)
            items.extend(snapshot_product(x) for x in d.get("list", []))
            page += 1
        snap.store({"products": items})
        fetched_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
    zero = sorted((i for i in items
                   if i.get("active") != 0 and not (i.get("stock") or 0)),
                  key=lambda i: -(i.get("sold_lifetime") or 0))
    out({"summary": summarize_stock(items),
         "top_zero_stock_by_lifetime_sold": zero[:top],
         "note": SOLD_LIFETIME_NOTE,
         "full_snapshot_path": stock_snapshot_path(),
         "full_snapshot_hint": "all products with stock/price/sold_lifetime — "
                               "post-process this file directly, don't re-page",
         "_cache": {"hit": hit, "fetched_at": fetched_iso,
                    "note": f"refreshes after {CACHE_TTL_STOCK // 3600}h",
                    "hint": "pass --no-cache to force a live refetch"}})


# --- API reference (spec D6/D10) -----------------------------------------------

def norm_path(path):
    """Accept `products/93`, `/products/93` or `/webapi/rest/products/93`."""
    p = (path or "").strip()
    if not p.startswith(REST_PREFIX):
        p = REST_PREFIX + p.lstrip("/")
    p = p.rstrip("/")
    if "?" in p or ".." in p or "//" in p or not re.fullmatch(r"/webapi/rest/[A-Za-z0-9_\-/{}]+", p):
        die("bad_path", f"{path!r} is not a /webapi/rest/... resource path (no query string — "
                        "use --params for GET, the body for writes).")
    return p


def match_template(path, templates):
    """Map a concrete path (/webapi/rest/products/93) to its OpenAPI template."""
    if path in templates:
        return path
    parts = path.split("/")
    for tpl in templates:
        tparts = tpl.split("/")
        if len(tparts) == len(parts) and all(
                t == p or (t.startswith("{") and t.endswith("}") and p)
                for t, p in zip(tparts, parts)):
            return tpl
    return None


def _resolve(node, schemas, depth=0):
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            if depth >= 6:
                return {"$ref": node["$ref"]}
            return _resolve(schemas.get(node["$ref"].rsplit("/", 1)[-1], {}), schemas, depth + 1)
        return {k: _resolve(v, schemas, depth) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve(v, schemas, depth) for v in node]
    return node


def cmd_docs(path, method):
    try:
        with open(REF_PATH, encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, ValueError) as e:
        die("reference_missing", f"Shoper API reference unreadable ({e}).")
    paths = spec["paths"]
    if not path:
        out({"paths": {p: sorted(m.upper() for m in ops) for p, ops in paths.items()},
             "hint": "Run `docs <path> [METHOD]` for one endpoint's parameters, body schema "
                     "and required permissions."})
        return
    tpl = match_template(norm_path(path), list(paths))
    if not tpl:
        die("unknown_path", f"{path} is not in the Shoper API reference — run `docs` "
                            "without arguments for the full path list.")
    wanted = [method.lower()] if method else list(paths[tpl])
    ops = {}
    for m in wanted:
        op = paths[tpl].get(m)
        if not op:
            continue
        body = (((op.get("requestBody") or {}).get("content") or {})
                .get("application/json") or {}).get("schema")
        ops[m.upper()] = {"summary": op.get("summary"), "description": op.get("description"),
                          "permissions": op.get("x-shoper-permissions"),
                          "parameters": _resolve(op.get("parameters") or [], spec["schemas"]),
                          "body": _resolve(body, spec["schemas"]) if body else None}
    if not ops:
        die("unknown_method", f"{tpl} supports: {sorted(m.upper() for m in paths[tpl])}.")
    out({"template": tpl, "operations": ops})


GET_ALL_MAX_ROWS = 2000


def get_all(path, params=None):
    params = dict(params or {})
    params["limit"] = 50
    rows, page, pages = [], 1, 1
    while page <= pages:
        params["page"] = page
        data = api_get(path, params)
        if not isinstance(data, dict) or "list" not in data:
            die("not_a_list", f"{path} is not a paged list endpoint — call `get` without --all.")
        count = int(data.get("count") or 0)
        if count > GET_ALL_MAX_ROWS:
            die("too_many_rows", f"{path} matches {count} rows (cap {GET_ALL_MAX_ROWS}) — narrow "
                                 "it with a filters param (see `docs <path> GET`).")
        rows.extend(data.get("list") or [])
        pages = int(data.get("pages") or 1)
        page += 1
    return rows


def cmd_get(path, params_json, all_pages):
    path = norm_path(path)
    try:
        params = json.loads(params_json) if params_json else None
    except ValueError:
        die("bad_params", "--params must be a JSON object.")
    if not all_pages:
        out(api_get(path, params))
        return
    rows = get_all(path, params)
    d = os.path.join(aifs_home(), "cache", "shoper", "get")
    os.makedirs(d, exist_ok=True)
    fp = os.path.join(d, re.sub(r"[^A-Za-z0-9]+", "-", path[len(REST_PREFIX):]).strip("-")
                      + f"-{int(time.time())}.json")
    with os.fdopen(os.open(fp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                   encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    out({"count": len(rows), "file": fp, "sample": rows[:5],
         "hint": "Full result is in `file` — post-process it there, don't re-page."})


# --- generic gated write (spec D1–D5, D9) ---------------------------------------

WRITE_METHODS = ("PUT", "POST", "DELETE")
PROMO_DELETE_RE = re.compile(r"^/webapi/rest/specialoffers/\d+$")
FORBIDDEN_FIELDS = ("historical_lowest_price",)  # Shoper recomputes it (Omnibus) — probe #45
WRITE_TOKEN_TTL = 3600
WRITE_PACE_S = 0.5  # Shoper's leaky bucket drains 2 calls/s
PENDING_DIR = ".shoper-pending"
PROMO_KEYS = ("product_id", "discount", "discount_type", "date_from", "date_to")


def _home_dir(name, mode=0o700):
    return gatedwrite.home_dir(name, mode)


# Moved to gatedwrite.py (2026-09-29, behaviour-preserving) — kept under their old names.
_has_key = gatedwrite.has_key
_has_dotted_key = gatedwrite.has_dotted_key
flatten = gatedwrite.flatten
unflatten = gatedwrite.unflatten
dig = gatedwrite.dig
same = gatedwrite.same


def check_op(op):
    """Validate one {method, path, body} op against the hard deny list (D2)."""
    if not isinstance(op, dict):
        die("bad_ops", "Each op must be an object {method, path, body}.")
    method = str(op.get("method") or "").upper()
    if method not in WRITE_METHODS:
        die("method_not_allowed", "Writes are PUT or POST (DELETE only for a promotion). "
                                  "Use `get` for reads.")
    path = norm_path(str(op.get("path") or ""))
    low = path.lower()
    if low == REST_PREFIX + "bulk" or low.startswith(REST_PREFIX + "bulk/"):
        die("write_not_allowed", "/bulk is not available — put several ops in one --ops-file "
                                 "instead (one approval, a diff per op).")
    if method == "DELETE":
        if not PROMO_DELETE_RE.match(path):
            die("write_not_allowed", "Deleting is not available here (only removing a promotion: "
                                     "DELETE specialoffers/<id>). Tell the person to delete it in "
                                     "the Shoper panel.")
        return {"method": method, "path": path, "body": None}
    body = op.get("body")
    if not isinstance(body, dict) or not body:
        die("bad_body", f"{method} {path} needs a non-empty JSON object body.")
    if _has_dotted_key(body):
        die("bad_body", "Body keys must not contain a '.'.")
    for field in FORBIDDEN_FIELDS:
        if _has_key(body, field):
            die("write_not_allowed", f"`{field}` is computed by Shoper (Omnibus lowest price) "
                                     "and must never be written.")
    return {"method": method, "path": path, "body": body}


def diff_op(op):
    """Field-level diff. PUT: current vs body leaf (unchanged fields dropped); POST: the new
    fields; DELETE (promo): a snapshot of what is being removed."""
    method, path, body = op["method"], op["path"], op["body"]
    if method == "POST":
        return {**op, "label": None,
                "diff": [{"field": f, "old": None, "new": v} for f, v in flatten(body).items()]}
    current = api_get(path)
    current = current if isinstance(current, dict) else {}
    if method == "DELETE":
        return {**op, "label": f"produkt {current.get('product_id', '?')}", "diff": [],
                "before": {k: current.get(k) for k in PROMO_KEYS}}
    diff = [{"field": f, "old": dig(current, f), "new": v}
            for f, v in flatten(body).items() if not same(dig(current, f), v)]
    name = dig(current, "translations.pl_PL.name")
    return {**op, "label": str(name) if name else None, "diff": diff}


def _load_ops(args):
    return gatedwrite.load_ops(args, die)


# ── Fail-closed gate check (write doctrine v2, spec D1/D9) — the engine does it ─────────────


def _gate_armed():
    return gatedwrite.gate_armed()


def _require_gate():
    gatedwrite.require_gate(die)


def _audit(pend, op, result):
    gatedwrite.write_audit("shoper-writes.jsonl", pend, op, result)


def _run_op(op):
    method, path = op["method"], op["path"]
    res = {"path": path, "method": method}
    sent = False  # once True the write request may have reached the shop
    try:
        if method in ("PUT", "DELETE"):
            fresh = shoper_request("GET", path)
            if method == "PUT" and any(not same(dig(fresh, d["field"]), d["old"]) for d in op["diff"]):
                return {**res, "status": "STALE",
                        "hint": "Current values changed since the proposal — this op was skipped."}
            if method == "DELETE" and any(not same(fresh.get(k) if isinstance(fresh, dict) else None,
                                                   (op.get("before") or {}).get(k))
                                          for k in PROMO_KEYS):
                return {**res, "status": "STALE",
                        "hint": "The promotion changed since the proposal — this op was skipped."}
        sent = True
        result = shoper_request(method, path, body=op.get("body"))
    except ShoperError as e:
        if e.status == 403:
            return {**res, "status": "FORBIDDEN", "error": e.error, "hint": e.hint}
        if e.status == 404 and method == "DELETE":
            return {**res, "status": "STALE", "hint": "The promotion no longer exists."}
        if e.error == "outcome_unknown":
            return {**res, "status": "UNKNOWN", "error": e.error, "hint": e.hint}
        return {**res, "status": "FAILED", "error": e.error, "hint": e.hint}
    except Exception as e:  # never let one op take down the batch
        if sent:
            return {**res, "status": "UNKNOWN", "error": "unexpected_error",
                    "hint": f"The change may have been applied — verify with `get` before "
                            f"proposing again ({type(e).__name__})."}
        return {**res, "status": "FAILED", "error": "unexpected_error", "hint": type(e).__name__}
    res.update(status="OK", result=result)
    if method == "PUT":
        try:
            got = shoper_request("GET", path)
            res["after"] = {d["field"]: dig(got, d["field"]) for d in op["diff"]}
        except Exception:
            res["warning"] = "read-back failed — the write WAS applied; verify with `get`."
    return res


class _ShoperWrites:
    """gatedwrite adapter. Methods resolve module names at CALL time, so tests that patch
    shoper_request / api_get / _audit on this module keep steering the engine."""
    name = "shoper"
    pending_dir = PENDING_DIR
    token_ttl = WRITE_TOKEN_TTL
    pace_s = WRITE_PACE_S

    def die(self, error, hint):
        die(error, hint)

    def out(self, obj):
        out(obj)

    def check_op(self, op):
        return check_op(op)

    def diff_op(self, op):
        return diff_op(op)

    def run_op(self, op):
        return _run_op(op)

    def rebuild_body(self, op):
        return gatedwrite.rebuild_from_diff(op, FORBIDDEN_FIELDS, die)

    def audit(self, pend, op, result):
        _audit(pend, op, result)


def _execute_pending(token):
    gatedwrite.execute_pending(_ShoperWrites(), token)


def cmd_write(args):
    return gatedwrite.cmd_write(_ShoperWrites(), args)


def main(argv=None):
    p = argparse.ArgumentParser(prog="aifs shoper", allow_abbrev=False,
                                description="Shoper: zamówienia, produkty, stany, zmiany za zgodą.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check")
    sub.add_parser("stats")
    sub.add_parser("statuses")
    sub.add_parser("activities")

    po = sub.add_parser("orders")
    po.add_argument("--limit", type=int, default=15)
    po.add_argument("--paid", choices=("0", "1"))
    po.add_argument("--status", type=int)
    po.add_argument("--date-from", dest="date_from")
    po.add_argument("--date-to", dest="date_to")
    po.add_argument("--page", type=int)

    sub.add_parser("order").add_argument("id")

    pp = sub.add_parser("products")
    pp.add_argument("--limit", type=int, default=15)

    sub.add_parser("product").add_argument("id")

    pl = sub.add_parser("stocks-low")
    pl.add_argument("--threshold", type=int, default=3)
    pl.add_argument("--limit", type=int, default=25)

    pt = sub.add_parser("top-products")
    pt.add_argument("--date-from", dest="date_from", required=True)
    pt.add_argument("--date-to", dest="date_to", required=True)
    pt.add_argument("--top", type=int, default=25)
    pt.add_argument("--no-cache", dest="no_cache", action="store_true")
    pt.add_argument("--paid-only", dest="paid_only", action="store_true")
    pt.add_argument("--rank-by", dest="rank_by", choices=("revenue", "qty"),
                    default="revenue")
    pt.add_argument("--min-price", dest="min_price", type=float, default=0.0)
    pt.add_argument("--by-model", dest="by_model", action="store_true")

    ps = sub.add_parser("stock-snapshot")
    ps.add_argument("--top", type=int, default=15)
    ps.add_argument("--no-cache", dest="no_cache", action="store_true")

    pg = sub.add_parser("get")
    pg.add_argument("path")
    pg.add_argument("--params", default=None)
    pg.add_argument("--all", dest="all_pages", action="store_true")

    pw = sub.add_parser("write", allow_abbrev=False)  # `--co <tok>` must not mean --confirm
    pw.add_argument("method", nargs="?", type=str.upper)
    pw.add_argument("path", nargs="?")
    pw.add_argument("--body")
    pw.add_argument("--ops-file", dest="ops_file")
    pw.add_argument("--requester")
    pw.add_argument("--intent")
    pw.add_argument("--confirm")

    pd = sub.add_parser("docs")
    pd.add_argument("path", nargs="?")
    pd.add_argument("method", nargs="?", type=str.upper, choices=("GET", "PUT", "POST", "DELETE"))

    a = p.parse_args(argv)

    if a.cmd == "check":
        out({"version": api_get("/webapi/rest/application-version"),
             "config": api_get("/webapi/rest/application-config")})
    elif a.cmd == "stats":
        out(api_get("/webapi/rest/dashboard-stats"))
    elif a.cmd == "statuses":
        data = api_get("/webapi/rest/statuses", {"limit": 50})
        slim = [{"status_id": s.get("status_id"), "type": s.get("type"),
                 "name": (next(iter((s.get("translations") or {}).values()), {}) or {}).get("name")}
                for s in data.get("list", [])]
        out({"count": data.get("count"), "list": slim})
    elif a.cmd == "activities":
        out(api_get("/webapi/rest/dashboard-activities"))
    elif a.cmd == "orders":
        data = api_get("/webapi/rest/orders",
                       build_orders_params(a.limit, a.paid, a.status,
                                           a.date_from, a.date_to, a.page))
        out({"count": data.get("count"),
             "list": [trim(o, ORDER_FIELDS) for o in data.get("list", [])]})
    elif a.cmd == "order":
        out(api_get(f"/webapi/rest/orders/{a.id}"))
    elif a.cmd == "products":
        data = api_get("/webapi/rest/products", {"limit": min(a.limit, 50)})
        out({"count": data.get("count"),
             "list": [trim(x, PRODUCT_FIELDS) for x in data.get("list", [])]})
    elif a.cmd == "product":
        out(api_get(f"/webapi/rest/products/{a.id}"))
    elif a.cmd == "stocks-low":
        data = api_get("/webapi/rest/product-stocks",
                       {"limit": min(a.limit, 50),
                        "filters": json.dumps({"stock": {"<=": a.threshold}})})
        slim = [{**{k: s.get(k) for k in ("stock_id", "product_id", "code",
                                          "stock", "price", "warn_level",
                                          "active") if k in s},
                 "sold_lifetime": s.get("sold")} for s in data.get("list", [])]
        out({"count": data.get("count"), "list": slim,
             "note": "max 50 rows per call — for the full stock picture use "
                     "stock-snapshot. " + SOLD_LIFETIME_NOTE})
    elif a.cmd == "top-products":
        cmd_top_products(a.date_from, a.date_to, a.top, a.no_cache,
                         a.paid_only, a.rank_by, a.min_price, a.by_model)
    elif a.cmd == "stock-snapshot":
        cmd_stock_snapshot(a.top, a.no_cache)
    elif a.cmd == "get":
        cmd_get(a.path, a.params, a.all_pages)
    elif a.cmd == "write":
        cmd_write(a)
    elif a.cmd == "docs":
        cmd_docs(a.path, a.method)


