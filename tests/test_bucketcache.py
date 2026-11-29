import importlib.util
import json
import os
import tempfile
import time
import unittest

from aifs.connectors import bucketcache as bucketcache  # noqa: E402


class SnapshotCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "snap.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_missing_returns_none(self):
        c = bucketcache.SnapshotCache(self.path, ttl=3600)
        self.assertIsNone(c.load())

    def test_store_then_load_roundtrips_and_stamps(self):
        c = bucketcache.SnapshotCache(self.path, ttl=3600)
        c.store({"products": [1, 2]})
        got = c.load()
        self.assertEqual(got["products"], [1, 2])
        self.assertIn("fetched_at", got)
        self.assertIn("fetched_at_iso", got)
        if os.name != "nt":  # POSIX permissions only
            self.assertEqual(oct(os.stat(self.path).st_mode & 0o777), oct(0o600))

    def test_stale_returns_none(self):
        c = bucketcache.SnapshotCache(self.path, ttl=3600)
        c.store({"products": []})
        with open(self.path, encoding="utf-8") as fh:
            raw = json.load(fh)
        raw["fetched_at"] = time.time() - 7200
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(raw, fh)
        self.assertIsNone(c.load())

    def test_no_cache_skips_load(self):
        c = bucketcache.SnapshotCache(self.path, ttl=3600)
        c.store({"products": []})
        self.assertIsNone(c.load(no_cache=True))

    def test_corrupt_file_returns_none(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        c = bucketcache.SnapshotCache(self.path, ttl=3600)
        self.assertIsNone(c.load())


class DayMathTest(unittest.TestCase):
    def test_days_between_inclusive(self):
        self.assertEqual(bucketcache.days_between("2026-08-30", "2026-09-02"),
                         ["2026-08-30", "2026-08-31", "2026-09-01", "2026-09-02"])

    def test_single_day(self):
        self.assertEqual(bucketcache.days_between("2026-08-24", "2026-08-24"),
                         ["2026-08-24"])

    def test_coalesce_groups_contiguous_runs(self):
        days = ["2026-01-01", "2026-01-02", "2026-01-05", "2026-02-01"]
        self.assertEqual(bucketcache.coalesce(days),
                         [("2026-01-01", "2026-01-02"),
                          ("2026-01-05", "2026-01-05"),
                          ("2026-02-01", "2026-02-01")])

    def test_coalesce_empty(self):
        self.assertEqual(bucketcache.coalesce([]), [])

    def test_chunk_span_splits_at_max_days(self):
        self.assertEqual(bucketcache.chunk_span("2026-01-01", "2026-01-10", 4),
                         [("2026-01-01", "2026-01-04"),
                          ("2026-01-05", "2026-01-08"),
                          ("2026-01-09", "2026-01-10")])

    def test_chunk_span_short_span_single_chunk(self):
        self.assertEqual(bucketcache.chunk_span("2026-01-01", "2026-01-02", 45),
                         [("2026-01-01", "2026-01-02")])

    def test_chunk_span_rejects_nonpositive_max_days(self):
        with self.assertRaises(ValueError):
            bucketcache.chunk_span("2026-01-01", "2026-01-02", 0)

    def test_chunk_span_max_days_one(self):
        self.assertEqual(bucketcache.chunk_span("2026-01-01", "2026-01-03", 1),
                         [("2026-01-01", "2026-01-01"),
                          ("2026-01-02", "2026-01-02"),
                          ("2026-01-03", "2026-01-03")])


def _mk_cache(tmpdir, fetch_span, **kw):
    kw.setdefault("today", "2026-08-24")
    return bucketcache.DateBucketCache(
        os.path.join(tmpdir, "order-lines"), fetch_span, **kw)


def _span_result(day_lines):
    """day_lines: {day: [names]} -> fetch_span return shape."""
    return {d: {"lines": [{"order_id": "1", "product_id": "9", "name": n,
                           "price": 10.0, "quantity": 1, "paid": True}
                          for n in names],
                "orders": 1 if names else 0,
                "orders_paid": 1 if names else 0}
            for d, names in day_lines.items()}


class DateBucketCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_fill_from_empty_writes_buckets_and_returns_lines(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return _span_result({"2026-01-01": ["A"], "2026-01-03": ["B"]})

        c = _mk_cache(self.tmp.name, fetch)
        lines, stats = c.load_range("2026-01-01", "2026-01-03")
        self.assertEqual(calls, [("2026-01-01", "2026-01-03")])
        self.assertEqual([ln["name"] for ln in lines], ["A", "B"])
        # empty day 2026-01-02 got a bucket file too
        empty = json.load(open(os.path.join(self.tmp.name, "order-lines",
                                            "2026-01-02.json"), encoding="utf-8"))
        self.assertEqual(empty["lines"], [])
        self.assertEqual(stats["buckets"], 3)
        self.assertEqual(stats["fetched_days"], 3)
        self.assertEqual(stats["orders"], 2)

    def test_second_call_closed_range_fetches_nothing(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return _span_result({"2026-01-01": ["A"]})

        c = _mk_cache(self.tmp.name, fetch)
        c.load_range("2026-01-01", "2026-01-02")
        lines, stats = c.load_range("2026-01-01", "2026-01-02")
        self.assertEqual(len(calls), 1)  # no second fetch
        self.assertEqual(stats["fetched_days"], 0)
        self.assertEqual(stats["hit_ratio"], 1.0)
        self.assertEqual([ln["name"] for ln in lines], ["A"])

    def test_partial_hit_fetches_only_gap_spans(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return {}

        c = _mk_cache(self.tmp.name, fetch)
        c.load_range("2026-01-02", "2026-01-03")   # warm the middle
        calls.clear()
        c.load_range("2026-01-01", "2026-01-05")
        self.assertEqual(calls, [("2026-01-01", "2026-01-01"),
                                 ("2026-01-04", "2026-01-05")])

    def test_trailing_window_day_refetched_after_ttl_old_day_not(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return {}

        c = _mk_cache(self.tmp.name, fetch)  # today=2026-08-24, settle_days=7
        c.load_range("2026-08-10", "2026-08-23")
        calls.clear()
        # age every bucket's fetched_at beyond ttl_open
        d = os.path.join(self.tmp.name, "order-lines")
        for f in os.listdir(d):
            p = os.path.join(d, f)
            raw = json.load(open(p, encoding="utf-8"))
            raw["fetched_at"] = time.time() - 7 * 3600
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(raw, fh)
        c.load_range("2026-08-10", "2026-08-23")
        # settle cutoff = 2026-08-17: days 10..16 immutable, 17..23 refetched
        self.assertEqual(calls, [("2026-08-17", "2026-08-23")])

    def test_no_cache_refetches_everything(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return {}

        c = _mk_cache(self.tmp.name, fetch)
        c.load_range("2026-01-01", "2026-01-02")
        calls.clear()
        c.load_range("2026-01-01", "2026-01-02", no_cache=True)
        self.assertEqual(calls, [("2026-01-01", "2026-01-02")])

    def test_long_span_fetched_in_chunks_with_incremental_writes(self):
        seen_files_at_call = []

        def fetch(a, b):
            d = os.path.join(self.tmp.name, "order-lines")
            seen_files_at_call.append(
                len(os.listdir(d)) if os.path.isdir(d) else 0)
            return {}

        c = _mk_cache(self.tmp.name, fetch, max_span_days=4)
        c.load_range("2026-01-01", "2026-01-10")
        # 3 chunks; by the 2nd call the 1st chunk's 4 buckets are on disk,
        # by the 3rd call 8 are — crash loses at most one chunk.
        self.assertEqual(seen_files_at_call, [0, 4, 8])

    def test_corrupt_bucket_refetched(self):
        def fetch(a, b):
            return _span_result({"2026-01-01": ["A"]})

        c = _mk_cache(self.tmp.name, fetch)
        c.load_range("2026-01-01", "2026-01-01")
        p = os.path.join(self.tmp.name, "order-lines", "2026-01-01.json")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("{broken")
        lines, stats = c.load_range("2026-01-01", "2026-01-01")
        self.assertEqual([ln["name"] for ln in lines], ["A"])
        self.assertEqual(stats["fetched_days"], 1)

    def test_reversed_range_raises_value_error(self):
        c = _mk_cache(self.tmp.name, lambda a, b: {})
        with self.assertRaises(ValueError):
            c.load_range("2026-01-05", "2026-01-01")

    def test_bucket_fetched_same_day_is_refetched_after_settling(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return {}

        c = _mk_cache(self.tmp.name, fetch)
        c.load_range("2026-08-01", "2026-08-01")
        p = os.path.join(self.tmp.name, "order-lines", "2026-08-01.json")
        with open(p, encoding="utf-8") as fh:
            raw = json.load(fh)
        raw["fetched_at_iso"] = "2026-08-01T12:00:00"  # fetched mid-day
        raw["fetched_at"] = time.time() - 7 * 3600     # stale by TTL too
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(raw, fh)
        calls.clear()
        c.load_range("2026-08-01", "2026-08-01")
        self.assertEqual(calls, [("2026-08-01", "2026-08-01")])

    def test_bucket_fetched_after_day_close_stays_settled(self):
        calls = []

        def fetch(a, b):
            calls.append((a, b))
            return {}

        c = _mk_cache(self.tmp.name, fetch)
        c.load_range("2026-08-01", "2026-08-01")
        p = os.path.join(self.tmp.name, "order-lines", "2026-08-01.json")
        with open(p, encoding="utf-8") as fh:
            raw = json.load(fh)
        raw["fetched_at_iso"] = "2026-08-02T04:00:00"       # after day close
        raw["fetched_at"] = time.time() - 30 * 24 * 3600    # ancient — must not matter
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(raw, fh)
        calls.clear()
        lines, stats = c.load_range("2026-08-01", "2026-08-01")
        self.assertEqual(calls, [])

    def test_progress_summary_line_on_miss_and_silence_on_hit(self):
        msgs = []
        c = _mk_cache(self.tmp.name, lambda a, b: {}, max_span_days=4,
                      progress=msgs.append)
        c.load_range("2026-01-01", "2026-01-10")
        self.assertTrue(any("10 missing day(s)" in m and "3 fetch chunk(s)" in m
                            for m in msgs), msgs)
        msgs.clear()
        c.load_range("2026-01-01", "2026-01-10")
        self.assertEqual(msgs, [])


class SettleFetchMarginTest(unittest.TestCase):
    """Connector-specific late-mutation margin: a bucket for day D is settled
    only when fetched AFTER D + margin (Baselinker confirmations trail
    date_add by up to 3 days)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _cache(self, calls, margin):
        def fetch(a, b):
            calls.append((a, b))
            return {}
        return bucketcache.DateBucketCache(
            os.path.join(self.tmp.name, "d"), fetch, today="2026-08-25",
            settle_fetch_margin_days=margin)

    def _age_bucket(self, day, fetched_iso):
        p = os.path.join(self.tmp.name, "d", f"{day}.json")
        with open(p, encoding="utf-8") as fh:
            raw = json.load(fh)
        raw["fetched_at_iso"] = fetched_iso
        raw["fetched_at"] = time.time() - 30 * 24 * 3600  # ancient by TTL
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(raw, fh)

    def test_bucket_fetched_inside_margin_is_refetched(self):
        calls = []
        c = self._cache(calls, margin=3)
        c.load_range("2026-08-01", "2026-08-01")
        self._age_bucket("2026-08-01", "2026-08-03T12:00:00")  # day+2 <= day+3
        calls.clear()
        c.load_range("2026-08-01", "2026-08-01")
        self.assertEqual(calls, [("2026-08-01", "2026-08-01")])

    def test_bucket_fetched_after_margin_is_settled(self):
        calls = []
        c = self._cache(calls, margin=3)
        c.load_range("2026-08-01", "2026-08-01")
        self._age_bucket("2026-08-01", "2026-08-05T04:00:00")  # > day+3
        calls.clear()
        c.load_range("2026-08-01", "2026-08-01")
        self.assertEqual(calls, [])

    def test_margin_zero_keeps_current_semantics(self):
        calls = []
        c = self._cache(calls, margin=0)
        c.load_range("2026-08-01", "2026-08-01")
        self._age_bucket("2026-08-01", "2026-08-02T04:00:00")  # > day
        calls.clear()
        c.load_range("2026-08-01", "2026-08-01")
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
