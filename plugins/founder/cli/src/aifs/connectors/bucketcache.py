#!/usr/bin/env python3
"""bucketcache — file-backed caches for connector scripts.

Shared by connectors that read date-ranged data (orders, order lines). Two primitives:
- DateBucketCache: date-bucketed families, one JSON file per calendar day.
  Freshness (D3): a day older than `settle_days` is immutable; younger days
  (incl. today) refresh after `ttl_open`. no_cache → full-range refetch.
- SnapshotCache: one named JSON snapshot with a TTL (stock snapshots, dicts).

Stdlib-only. Writes are atomic (tmp + os.replace), 0600. Cache is an
optimization, never a requirement: missing/corrupt/stale files are refetched.
Concurrency: two writers of the same day produce identical complete-day
content; atomic rename = last-writer-wins — no locks, by design.
"""

import datetime as _dt
import json
import os
import tempfile
import time

BUCKET_VERSION = 1


def _write_json_0600(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # cache is an optimization, not a requirement


class SnapshotCache:
    """A single named JSON snapshot with a TTL."""

    def __init__(self, path, ttl):
        self.path, self.ttl = path, ttl

    def load(self, no_cache=False):
        if no_cache:
            return None
        try:
            with open(self.path, encoding="utf-8") as fh:
                c = json.load(fh)
            if time.time() - c["fetched_at"] < self.ttl:
                return c
        except Exception:
            pass  # missing/corrupt — caller refetches
        return None

    def store(self, obj):
        _write_json_0600(self.path, {
            "fetched_at": time.time(),
            "fetched_at_iso": time.strftime("%Y-%m-%dT%H:%M:%S"), **obj})


def days_between(date_from, date_to):
    """Inclusive list of ISO days from date_from to date_to."""
    d0 = _dt.date.fromisoformat(date_from)
    d1 = _dt.date.fromisoformat(date_to)
    return [(d0 + _dt.timedelta(days=i)).isoformat()
            for i in range((d1 - d0).days + 1)]


def coalesce(days):
    """Group a SORTED list of ISO days into contiguous (first, last) spans."""
    spans = []
    for day in days:
        if spans and (_dt.date.fromisoformat(day)
                      - _dt.date.fromisoformat(spans[-1][1])).days == 1:
            spans[-1][1] = day
        else:
            spans.append([day, day])
    return [tuple(s) for s in spans]


def chunk_span(span_from, span_to, max_days):
    """Split a span into chunks of at most max_days days (crash-resilience:
    each chunk's buckets are written before the next chunk is fetched, so a
    dead process loses at most one chunk of work, never the whole range)."""
    if max_days < 1:
        raise ValueError("max_days must be >= 1")
    out = []
    d0 = _dt.date.fromisoformat(span_from)
    d1 = _dt.date.fromisoformat(span_to)
    while d0 <= d1:
        end = min(d0 + _dt.timedelta(days=max_days - 1), d1)
        out.append((d0.isoformat(), end.isoformat()))
        d0 = end + _dt.timedelta(days=1)
    return out


class DateBucketCache:
    """Date-bucketed cache: one JSON file per calendar day under `dir`."""

    def __init__(self, dir, fetch_span, ttl_open=6 * 3600, settle_days=7,
                 max_span_days=45, today=None, progress=None,
                 settle_fetch_margin_days=0):
        self.dir = dir
        self.fetch_span = fetch_span
        self.ttl_open = ttl_open
        self.settle_days = settle_days
        self.max_span_days = max_span_days
        self.today = today or time.strftime("%Y-%m-%d")
        self.progress = progress
        self.settle_fetch_margin_days = settle_fetch_margin_days

    def bucket_path(self, day):
        return os.path.join(self.dir, f"{day}.json")

    def _load_fresh(self, day):
        """The bucket dict if present and fresh per the D3 doctrine, else None."""
        try:
            with open(self.bucket_path(day), encoding="utf-8") as fh:
                b = json.load(fh)
        except Exception:
            return None  # missing/corrupt — refetch
        if b.get("v") != BUCKET_VERSION or b.get("day") != day:
            return None
        settle_cutoff = (_dt.date.fromisoformat(self.today)
                         - _dt.timedelta(days=self.settle_days)).isoformat()
        if day < settle_cutoff:
            # Settled only if fetched AFTER the day (plus the connector's
            # late-mutation margin) closed — a bucket fetched too early would
            # freeze forever while late confirmations/payments still arrive
            # (Baselinker: date_confirmed trails date_add up to 3 days).
            settled_after = (_dt.date.fromisoformat(day)
                             + _dt.timedelta(days=self.settle_fetch_margin_days)
                             ).isoformat()
            if b.get("fetched_at_iso", "")[:10] > settled_after:
                return b
            return None
        if time.time() - b.get("fetched_at", 0) < self.ttl_open:
            return b
        return None

    def load_range(self, date_from, date_to, no_cache=False):
        if date_from > date_to:
            raise ValueError(f"date_from {date_from} > date_to {date_to}")
        days = days_between(date_from, date_to)
        buckets, missing = {}, []
        for day in days:
            b = None if no_cache else self._load_fresh(day)
            if b is None:
                missing.append(day)
            else:
                buckets[day] = b
        spans = coalesce(missing)
        if missing and self.progress:
            n_chunks = sum(len(chunk_span(a, b, self.max_span_days))
                           for a, b in spans)
            self.progress(f"filling {date_from}..{date_to}: {len(missing)} "
                          f"missing day(s), {n_chunks} fetch chunk(s)")
        for span_from, span_to in spans:
            for chunk_from, chunk_to in chunk_span(span_from, span_to,
                                                   self.max_span_days):
                fetched = self.fetch_span(chunk_from, chunk_to)
                for day in days_between(chunk_from, chunk_to):
                    data = fetched.get(day) or {"lines": [], "orders": 0,
                                                "orders_paid": 0}
                    b = {"v": BUCKET_VERSION, "day": day,
                         "fetched_at": time.time(),
                         "fetched_at_iso": time.strftime("%Y-%m-%dT%H:%M:%S"),
                         "orders": data.get("orders", 0),
                         "orders_paid": data.get("orders_paid", 0),
                         "lines": data.get("lines", [])}
                    _write_json_0600(self.bucket_path(day), b)
                    buckets[day] = b
        lines = [ln for day in days for ln in buckets[day]["lines"]]
        stats = {"buckets": len(days), "fetched_days": len(missing),
                 "hit_ratio": round(1 - (len(missing) / len(days)), 3),
                 "spans_fetched": [f"{a}..{b}" for a, b in spans],
                 "orders": sum(b.get("orders", 0) for b in buckets.values()),
                 "orders_paid": sum(b.get("orders_paid", 0)
                                    for b in buckets.values())}
        return lines, stats
