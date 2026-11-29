import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error

from aifs.connectors import shoper as shoper  # noqa: E402

# The live-observed failure mode this guards (live, 2026-07-20): qty ranking put a
# 1-grosz freebie cosmetic bag and engraving add-ons on top of "top products".
PRODUCTS = [
    {"name": "Kosmetyczka (za 1 grosz)", "qty": 352, "revenue": 3.52},
    {"name": "PERSONALIZACJA Zawieszka", "qty": 44, "revenue": 2596.0},
    {"name": "Torebka Model A beżowa", "qty": 15, "revenue": 10485.0},
    {"name": "Nerka Model B czarna", "qty": 14, "revenue": 6986.0},
]


class RankProducts(unittest.TestCase):
    def test_default_revenue_ranking_puts_real_products_first(self):
        ranked, dropped = shoper.rank_products(PRODUCTS, top=25)
        self.assertEqual(ranked[0]["name"], "Torebka Model A beżowa")
        self.assertEqual(dropped, 0)
        self.assertEqual(ranked[-1]["name"], "Kosmetyczka (za 1 grosz)")

    def test_qty_ranking_still_available(self):
        ranked, _ = shoper.rank_products(PRODUCTS, rank_by="qty", top=2)
        self.assertEqual([p["name"] for p in ranked],
                         ["Kosmetyczka (za 1 grosz)", "PERSONALIZACJA Zawieszka"])

    def test_min_price_drops_freebies_by_avg_unit_price(self):
        # avg unit prices: 0.01, 59, 699, 499 — min_price 100 keeps the two bags
        ranked, dropped = shoper.rank_products(PRODUCTS, min_price=100, top=25)
        self.assertEqual([p["name"] for p in ranked],
                         ["Torebka Model A beżowa", "Nerka Model B czarna"])
        self.assertEqual(dropped, 2)

    def test_top_cuts_after_filtering(self):
        ranked, _ = shoper.rank_products(PRODUCTS, min_price=100, top=1)
        self.assertEqual(len(ranked), 1)

    def test_zero_qty_product_survives_without_division_error(self):
        ranked, dropped = shoper.rank_products(
            [{"name": "x", "qty": 0, "revenue": 0.0}] + PRODUCTS, min_price=100, top=25)
        self.assertEqual(dropped, 3)  # zero-qty row + 2 cheap rows


class SnapshotProduct(unittest.TestCase):
    def test_extracts_compact_fields(self):
        p = {"product_id": "380", "code": "p-05",
             "translations": {"pl_PL": {"name": "ALIVE p-05 portfel"}},
             "stock": {"stock": "0", "price": "170.00", "sold": "85", "active": "1"}}
        self.assertEqual(shoper.snapshot_product(p), {
            "product_id": "380", "code": "p-05", "name": "ALIVE p-05 portfel",
            "stock": 0, "price": 170.0, "sold_lifetime": 85, "active": 1})

    def test_tolerates_missing_stock_and_translations(self):
        slim = shoper.snapshot_product({"product_id": "1"})
        self.assertIsNone(slim["name"])
        self.assertIsNone(slim["stock"])
        self.assertIsNone(slim["sold_lifetime"])


class SummarizeStock(unittest.TestCase):
    def test_buckets_active_products_only(self):
        items = [
            {"stock": 0, "active": 1}, {"stock": 3, "active": 1},
            {"stock": 8, "active": 1}, {"stock": 40, "active": 1},
            {"stock": 0, "active": 0},  # inactive — excluded from buckets
            {"stock": None, "active": 1},  # unknown stock counts as 0
        ]
        s = shoper.summarize_stock(items)
        self.assertEqual(s["products_total"], 6)
        self.assertEqual(s["products_active"], 5)
        self.assertEqual(s["zero_stock"], 2)
        self.assertEqual(s["stock_1_5"], 1)
        self.assertEqual(s["stock_6_10"], 1)
        self.assertEqual(s["stock_over_10"], 1)


class StatusNote(unittest.TestCase):
    def test_all_statuses_note_mentions_flag(self):
        self.assertIn("unpaid/cancelled", shoper.status_note(False))
        self.assertIn("--paid-only", shoper.status_note(False))

    def test_paid_note_reports_counts(self):
        n = shoper.status_note(True, paid_orders=42, orders_seen=50)
        self.assertIn("paid orders only", n)
        self.assertIn("42 of 50", n)


class AggregateByModel(unittest.TestCase):
    def test_by_model_groups_variants_on_product_id(self):
        items = [
            {"order_id": "1", "product_id": "500", "name": "MAYA sukienka", "price": "100", "quantity": "1"},
            {"order_id": "1", "product_id": "500", "name": "MAYA sukienka", "price": "100", "quantity": "2"},
            {"order_id": "2", "product_id": "700", "name": "FLOW spodnie", "price": "200", "quantity": "1"},
        ]
        agg = {p["name"]: p for p in shoper.aggregate_order_products(items, by="product_id")}
        self.assertEqual(agg["MAYA sukienka"]["qty"], 3)
        self.assertAlmostEqual(agg["MAYA sukienka"]["revenue"], 300.0)
        self.assertIn("FLOW spodnie", agg)

    def test_by_model_consolidates_differently_named_variants_under_one_product_id(self):
        # size embedded in the order-line name but sizes share product_id → consolidated,
        # labelled by the most common line name
        items = [
            {"order_id": "1", "product_id": "500", "name": "MAYA S", "price": "100", "quantity": "1"},
            {"order_id": "2", "product_id": "500", "name": "MAYA M", "price": "100", "quantity": "1"},
            {"order_id": "3", "product_id": "500", "name": "MAYA M", "price": "100", "quantity": "1"},
        ]
        res = shoper.aggregate_order_products(items, by="product_id")
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["qty"], 3)
        self.assertEqual(res[0]["name"], "MAYA M")   # most common line name

    def test_default_by_name_keeps_variants_separate(self):
        items = [
            {"order_id": "1", "product_id": "500", "name": "MAYA S", "price": "100", "quantity": "1"},
            {"order_id": "2", "product_id": "500", "name": "MAYA M", "price": "100", "quantity": "1"},
        ]
        self.assertEqual(len({p["name"] for p in shoper.aggregate_order_products(items)}), 2)

    def test_paid_ids_filter_applies(self):
        items = [
            {"order_id": "1", "product_id": "500", "name": "MAYA", "price": "100", "quantity": "1"},
            {"order_id": "2", "product_id": "500", "name": "MAYA", "price": "100", "quantity": "1"},
        ]
        res = shoper.aggregate_order_products(items, paid_ids={"1"}, by="product_id")
        self.assertEqual(res[0]["qty"], 1)   # only order 1 counted


class OrdersBulk(unittest.TestCase):
    # Live incident (live, 2026-08-20): the orders LIST already carries the
    # new-vs-returning signals, but trim() dropped them — the agent fell back to
    # fetching ~4k orders one-by-one for 1.5h. These fields must stay exposed.
    def test_order_fields_expose_new_vs_returning_signals(self):
        for f in ("user_order", "user_id", "registered"):
            self.assertIn(f, shoper.ORDER_FIELDS)

    def test_build_orders_params_defaults_match_legacy(self):
        self.assertEqual(shoper.build_orders_params(limit=15),
                         {"limit": 15, "order": "date desc"})

    def test_build_orders_params_caps_limit_at_50(self):
        self.assertEqual(shoper.build_orders_params(limit=500)["limit"], 50)

    def test_build_orders_params_date_range_and_page(self):
        p = shoper.build_orders_params(limit=50, date_from="2026-08-01",
                                       date_to="2026-08-31", page=3)
        self.assertEqual(p["page"], 3)
        self.assertEqual(json.loads(p["filters"]),
                         {"date": {">=": "2026-08-01", "<=": "2026-08-31"}})

    def test_build_orders_params_paid_and_status_unchanged(self):
        p = shoper.build_orders_params(limit=15, paid="1", status=7)
        self.assertEqual(p["filters[is_paid]"], "1")
        self.assertEqual(p["filters[status_id]"], 7)


def _http_error(code, url="https://shop/webapi/rest/orders"):
    return urllib.error.HTTPError(url, code, "boom", {}, io.BytesIO(b"{}"))


class ApiGet5xxRetry(unittest.TestCase):
    def setUp(self):
        os.environ["SHOPER_SHOP_URL"] = "https://shop"
        os.environ["SHOPER_API_TOKEN"] = "tok"
        self.sleeps = []
        self._sleep, shoper.time.sleep = shoper.time.sleep, self.sleeps.append

    def tearDown(self):
        shoper.time.sleep = self._sleep
        os.environ.pop("SHOPER_SHOP_URL", None)
        os.environ.pop("SHOPER_API_TOKEN", None)

    def test_retries_500_then_succeeds(self):
        attempts = []

        class OK:
            def __enter__(self):  # urlopen context manager
                return io.StringIO('{"list": []}')

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            attempts.append(1)
            if len(attempts) < 3:
                raise _http_error(500)
            return OK()

        orig = shoper.urllib.request.urlopen
        shoper.urllib.request.urlopen = fake_urlopen
        try:
            self.assertEqual(shoper.api_get("/webapi/rest/orders"), {"list": []})
        finally:
            shoper.urllib.request.urlopen = orig
        self.assertEqual(len(attempts), 3)
        self.assertEqual(self.sleeps, [2, 5])

    def test_gives_up_after_three_retries(self):
        def fake_urlopen(req, timeout=None):
            raise _http_error(502)

        orig = shoper.urllib.request.urlopen
        shoper.urllib.request.urlopen = fake_urlopen
        try:
            with self.assertRaises(SystemExit):
                buf = io.StringIO()
                import contextlib
                with contextlib.redirect_stdout(buf):
                    shoper.api_get("/webapi/rest/orders")
        finally:
            shoper.urllib.request.urlopen = orig
        self.assertEqual(self.sleeps, [2, 5, 10])

    def test_reauth_forces_token_only_once(self):
        os.environ.pop("SHOPER_API_TOKEN", None)
        os.environ["SHOPER_CLIENT_ID"] = "cid"
        os.environ["SHOPER_CLIENT_SECRET"] = "sec"
        forces = []
        orig_get_token = shoper.get_token
        shoper.get_token = lambda url, cid, sec, force=False: (forces.append(force), "tok")[1]
        attempts = []

        class OK:
            def __enter__(self):
                return io.StringIO('{"list": []}')

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            attempts.append(1)
            if len(attempts) == 1:
                raise _http_error(401)
            if len(attempts) in (2, 3):
                raise _http_error(500)
            return OK()

        orig = shoper.urllib.request.urlopen
        shoper.urllib.request.urlopen = fake_urlopen
        try:
            self.assertEqual(shoper.api_get("/webapi/rest/orders"), {"list": []})
        finally:
            shoper.urllib.request.urlopen = orig
            shoper.get_token = orig_get_token
            os.environ.pop("SHOPER_CLIENT_ID", None)
            os.environ.pop("SHOPER_CLIENT_SECRET", None)
            os.environ["SHOPER_API_TOKEN"] = "tok"
        self.assertEqual(forces, [False, True, False, False])


ORDERS_PAGE = {"count": 3, "pages": 1, "list": [
    {"order_id": "100", "date": "2026-01-01 10:00:00", "paid": "249.00"},
    {"order_id": "101", "date": "2026-01-01 12:00:00", "paid": "0.00"},
    {"order_id": "102", "date": "2026-01-03 09:00:00", "paid": "99.00"},
]}
ITEMS_PAGE = {"count": 3, "pages": 1, "list": [
    {"order_id": "100", "product_id": "9", "name": "Plecak X",
     "price": "249.00", "quantity": "1"},
    {"order_id": "101", "product_id": "9", "name": "Plecak X",
     "price": "249.00", "quantity": "2"},
    {"order_id": "102", "product_id": "7", "name": "Torebka Y",
     "price": "99.00", "quantity": "1"},
]}


class FetchSpanOrderLines(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def fake_api_get(path, params=None):
            self.calls.append((path, params))
            if path.endswith("/orders"):
                return ORDERS_PAGE
            if path.endswith("/order-products"):
                # assert the order_id range filter derived from the orders scan
                f = json.loads(params["filters"])
                assert f == {"order_id": {">=": "100", "<=": "102"}}, f
                return ITEMS_PAGE
            raise AssertionError(path)

        self._orig, shoper.api_get = shoper.api_get, fake_api_get
        self._stderr, sys.stderr = sys.stderr, io.StringIO()

    def tearDown(self):
        shoper.api_get = self._orig
        sys.stderr = self._stderr

    def test_groups_lines_by_day_with_paid_flags_and_empty_gap_day(self):
        got = shoper.fetch_span_order_lines("2026-01-01", "2026-01-03")
        self.assertEqual(sorted(got), ["2026-01-01", "2026-01-03"])
        d1 = got["2026-01-01"]
        self.assertEqual(d1["orders"], 2)
        self.assertEqual(d1["orders_paid"], 1)
        self.assertEqual(len(d1["lines"]), 2)
        self.assertEqual(d1["lines"][0],
                         {"order_id": "100", "product_id": "9",
                          "name": "Plecak X", "price": 249.0,
                          "quantity": 1, "paid": True})
        self.assertFalse(d1["lines"][1]["paid"])  # order 101 unpaid
        self.assertEqual(got["2026-01-03"]["orders_paid"], 1)

    def test_no_orders_returns_empty_dict(self):
        def empty_api_get(path, params=None):
            return {"count": 0, "pages": 1, "list": []}
        shoper.api_get = empty_api_get
        self.assertEqual(shoper.fetch_span_order_lines("2026-02-01",
                                                       "2026-02-02"), {})

    def test_progress_line_goes_to_stderr(self):
        shoper.fetch_span_order_lines("2026-01-01", "2026-01-03")
        err = sys.stderr.getvalue()
        self.assertIn("fetching 2026-01-01..2026-01-03", err)
        self.assertIn("3 orders", err)


class CmdTopProductsBucketed(unittest.TestCase):
    """Golden: the bucket path must produce the same aggregation the old
    exact-range path produced on identical canned data — and a second call
    for a closed range must hit only the bucket files (zero API calls)."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self._home = os.environ.get("AIFS_HOME")
        os.environ["AIFS_HOME"] = self.home.name
        self.api_calls = []

        def fake_api_get(path, params=None):
            self.api_calls.append(path)
            if path.endswith("/orders"):
                return ORDERS_PAGE
            return ITEMS_PAGE

        self._orig, shoper.api_get = shoper.api_get, fake_api_get
        self._stderr, sys.stderr = sys.stderr, io.StringIO()

    def tearDown(self):
        shoper.api_get = self._orig
        sys.stderr = self._stderr
        if self._home is not None:
            os.environ["AIFS_HOME"] = self._home
        self.home.cleanup()

    def _run(self, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            shoper.cmd_top_products("2026-01-01", "2026-01-03", 25, **kw)
        return json.loads(buf.getvalue())

    def test_golden_aggregation_matches_old_semantics(self):
        got = self._run()
        # Plecak X: 1+2 szt × 249 = 747; Torebka Y: 1 × 99
        self.assertEqual(got["top"][0],
                         {"name": "Plecak X", "qty": 3, "revenue": 747.0})
        self.assertEqual(got["top"][1],
                         {"name": "Torebka Y", "qty": 1, "revenue": 99.0})
        self.assertEqual(got["items_scanned"], 3)
        self.assertFalse(got["_cache"]["hit_ratio"] == 1.0)

    def test_paid_only_filters_lines_locally(self):
        got = self._run(paid_only=True)
        # order 101 (2 szt Plecak X) is unpaid → dropped
        self.assertEqual(got["top"][0],
                         {"name": "Plecak X", "qty": 1, "revenue": 249.0})
        self.assertIn("2 of 3 orders", got["note"])

    def test_second_call_closed_range_makes_zero_api_calls(self):
        self._run()
        self.api_calls.clear()
        got = self._run(by_model=True)   # different variant, SAME buckets
        self.assertEqual(self.api_calls, [])
        self.assertEqual(got["_cache"]["hit_ratio"], 1.0)
        self.assertEqual(got["_cache"]["fetched_days"], 0)

    def test_no_orders_dies(self):
        shoper.api_get = lambda path, params=None: {"count": 0, "pages": 1,
                                                    "list": []}
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stdout(io.StringIO()):
                shoper.cmd_top_products("2026-02-01", "2026-02-02", 25)

    def test_reversed_range_dies_cleanly(self):
        buf = io.StringIO()
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stdout(buf):
                shoper.cmd_top_products("2026-01-03", "2026-01-01", 25)
        self.assertEqual(json.loads(buf.getvalue())["error"], "bad_range")


class CmdStockSnapshotCached(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self._home = os.environ.get("AIFS_HOME")
        os.environ["AIFS_HOME"] = self.home.name
        self.api_calls = []
        product = {"product_id": "1", "code": "c",
                   "translations": {"pl_PL": {"name": "X"}},
                   "stock": {"stock": "0", "price": "10", "sold": "5",
                             "active": "1"}}

        def fake_api_get(path, params=None):
            self.api_calls.append(path)
            return {"pages": 1, "list": [product]}

        self._orig, shoper.api_get = shoper.api_get, fake_api_get

    def tearDown(self):
        shoper.api_get = self._orig
        if self._home is not None:
            os.environ["AIFS_HOME"] = self._home
        self.home.cleanup()

    def _run(self, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            shoper.cmd_stock_snapshot(5, **kw)
        return json.loads(buf.getvalue())

    def test_second_call_serves_from_snapshot_cache(self):
        first = self._run()
        self.assertFalse(first["_cache"]["hit"])
        self.api_calls.clear()
        second = self._run()
        self.assertTrue(second["_cache"]["hit"])
        self.assertEqual(self.api_calls, [])
        self.assertEqual(second["summary"], first["summary"])

    def test_no_cache_refetches(self):
        self._run()
        self.api_calls.clear()
        got = self._run(no_cache=True)
        self.assertFalse(got["_cache"]["hit"])
        self.assertEqual(self.api_calls, ["/webapi/rest/products"])


if __name__ == "__main__":
    unittest.main()


class ApiGetTransientRetry(unittest.TestCase):
    """Transient network errors (SSL handshake timeout, connection reset) must
    retry like 5xx — seen live killing a year warm-up 2026-08-24."""

    def setUp(self):
        os.environ["SHOPER_SHOP_URL"] = "https://shop"
        os.environ["SHOPER_API_TOKEN"] = "tok"
        self.sleeps = []
        self._sleep, shoper.time.sleep = shoper.time.sleep, self.sleeps.append

    def tearDown(self):
        shoper.time.sleep = self._sleep
        os.environ.pop("SHOPER_SHOP_URL", None)
        os.environ.pop("SHOPER_API_TOKEN", None)

    def test_retries_transient_urlerror_then_succeeds(self):
        attempts = []

        class OK:
            def __enter__(self):
                return io.StringIO('{"list": []}')

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            attempts.append(1)
            if len(attempts) < 3:
                raise urllib.error.URLError("_ssl.c:1012: handshake timed out")
            return OK()

        orig = shoper.urllib.request.urlopen
        shoper.urllib.request.urlopen = fake_urlopen
        try:
            self.assertEqual(shoper.api_get("/webapi/rest/orders"), {"list": []})
        finally:
            shoper.urllib.request.urlopen = orig
        self.assertEqual(self.sleeps, [2, 5])

    def test_gives_up_after_three_transient_retries(self):
        def fake_urlopen(req, timeout=None):
            raise urllib.error.URLError("connection reset")

        buf = io.StringIO()
        orig = shoper.urllib.request.urlopen
        shoper.urllib.request.urlopen = fake_urlopen
        try:
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(buf):
                shoper.api_get("/webapi/rest/orders")
        finally:
            shoper.urllib.request.urlopen = orig
        self.assertEqual(self.sleeps, [2, 5, 10])
        self.assertEqual(json.loads(buf.getvalue())["error"], "shop_unreachable")

    def test_timeout_error_also_retried(self):
        attempts = []

        class OK:
            def __enter__(self):
                return io.StringIO('{"ok": 1}')

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            attempts.append(1)
            if len(attempts) == 1:
                raise TimeoutError("timed out")
            return OK()

        orig = shoper.urllib.request.urlopen
        shoper.urllib.request.urlopen = fake_urlopen
        try:
            self.assertEqual(shoper.api_get("/webapi/rest/orders"), {"ok": 1})
        finally:
            shoper.urllib.request.urlopen = orig
        self.assertEqual(self.sleeps, [2])
