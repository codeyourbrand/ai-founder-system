import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from conftest import make_company

def load():
    from aifs.connectors import shoper as mod
    return mod


@pytest.fixture
def shoper(monkeypatch, tmp_path):
    mod = load()
    monkeypatch.setenv("AIFS_HOME", str(tmp_path))
    monkeypatch.setenv("SHOPER_SHOP_URL", "https://shop.example")
    monkeypatch.setenv("SHOPER_API_TOKEN", "tok")
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    (tmp_path / "firma").mkdir()
    monkeypatch.chdir(tmp_path / "firma")
    return mod


def run_out(fn, *a, **kw):
    buf = io.StringIO()
    with redirect_stdout(buf):
        try:
            fn(*a, **kw)
        except SystemExit:
            pass
    return json.loads(buf.getvalue())


MINI_SPEC = {
    "paths": {
        "/webapi/rest/products": {"get": {"summary": "List products", "parameters": [{"name": "limit"}]}},
        "/webapi/rest/products/{id}": {"put": {"summary": "Update products",
                                               "x-shoper-permissions": ["products_edit"],
                                               "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ProductUpdate"}}}}}},
    },
    "schemas": {"ProductUpdate": {"type": "object", "properties": {"stock": {"$ref": "#/components/schemas/Stock"}}},
                "Stock": {"type": "object", "properties": {"price": {"type": "number"}}}},
}


def test_match_template_maps_concrete_ids(shoper):
    tpls = list(MINI_SPEC["paths"])
    assert shoper.match_template("/webapi/rest/products/93", tpls) == "/webapi/rest/products/{id}"
    assert shoper.match_template("/webapi/rest/products", tpls) == "/webapi/rest/products"
    assert shoper.match_template("/webapi/rest/nope", tpls) is None


def test_docs_resolves_refs_for_one_endpoint(shoper, tmp_path, monkeypatch):
    ref = tmp_path / "ref.json"
    ref.write_text(json.dumps(MINI_SPEC), encoding="utf-8")
    monkeypatch.setattr(shoper, "REF_PATH", str(ref))
    got = run_out(shoper.cmd_docs, "products/93", "PUT")
    put = got["operations"]["PUT"]
    assert got["template"] == "/webapi/rest/products/{id}"
    assert put["permissions"] == ["products_edit"]
    assert put["body"]["properties"]["stock"]["properties"]["price"]["type"] == "number"


def test_docs_without_path_lists_all_paths(shoper, tmp_path, monkeypatch):
    ref = tmp_path / "ref.json"
    ref.write_text(json.dumps(MINI_SPEC), encoding="utf-8")
    monkeypatch.setattr(shoper, "REF_PATH", str(ref))
    got = run_out(shoper.cmd_docs, None, None)
    assert got["paths"]["/webapi/rest/products/{id}"] == ["PUT"]


def test_shipped_reference_is_stripped_and_complete(shoper):
    spec = json.load(open(shoper.REF_PATH, encoding="utf-8"))
    assert "put" in spec["paths"]["/webapi/rest/products/{id}"]
    assert "post" in spec["paths"]["/webapi/rest/specialoffers"]
    blob = json.dumps(spec)
    assert "x-codeSamples" not in blob and '"responses"' not in blob


import urllib.error


class FakeResp:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return io.StringIO(json.dumps(self.payload))

    def __exit__(self, *a):
        return False


def http_error(code, headers=None):
    return urllib.error.HTTPError("https://shop.example/x", code, "err", headers or {}, io.BytesIO(b'{"error":"x"}'))


def test_request_sends_method_and_json_body(shoper, monkeypatch):
    seen = {}

    def fake(req, timeout=None):
        seen.update(method=req.get_method(), data=req.data, ctype=req.get_header("Content-type"))
        return FakeResp(1)

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    assert shoper.shoper_request("PUT", "/webapi/rest/products/1", body={"stock": {"price": 5}}) == 1
    assert seen["method"] == "PUT" and json.loads(seen["data"]) == {"stock": {"price": 5}}
    assert seen["ctype"] == "application/json"


def test_post_is_not_retried_on_5xx(shoper, monkeypatch):
    calls = []

    def fake(req, timeout=None):
        calls.append(1)
        raise http_error(500)

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("POST", "/webapi/rest/specialoffers", body={"a": 1})
    assert len(calls) == 1 and ei.value.status == 500


def test_put_is_retried_on_5xx(shoper, monkeypatch):
    calls = []

    def fake(req, timeout=None):
        calls.append(1)
        if len(calls) < 2:
            raise http_error(502)
        return FakeResp(1)

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    assert shoper.shoper_request("PUT", "/webapi/rest/products/1", body={"a": 1}) == 1
    assert len(calls) == 2


def test_write_403_carries_permission_hint(shoper, monkeypatch):
    monkeypatch.setattr(shoper.urllib.request, "urlopen", lambda req, timeout=None: (_ for _ in ()).throw(http_error(403)))
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("PUT", "/webapi/rest/products/1", body={"a": 1})
    assert ei.value.status == 403 and "Odczyt + dodawanie + edycja" in ei.value.hint


def test_get_all_pages_and_writes_file(shoper, monkeypatch, tmp_path):
    pages = {1: {"count": "3", "pages": 2, "page": 1, "list": [{"id": 1}, {"id": 2}]},
             2: {"count": "3", "pages": 2, "page": 2, "list": [{"id": 3}]}}
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: pages[params["page"]])
    got = run_out(shoper.cmd_get, "redirects", None, True)
    assert got["count"] == 3 and [r["id"] for r in got["sample"]] == [1, 2, 3]
    assert json.load(open(got["file"], encoding="utf-8")) == [{"id": 1}, {"id": 2}, {"id": 3}]


def test_get_all_refuses_over_cap(shoper, monkeypatch):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: {"count": "2001", "pages": 41, "list": []})
    got = run_out(shoper.cmd_get, "products", None, True)
    assert got["error"] == "too_many_rows"


def test_get_all_rejects_non_list_endpoint(shoper, monkeypatch):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: {"product_id": 1})
    got = run_out(shoper.cmd_get, "products/1", None, True)
    assert got["error"] == "not_a_list"


class RawResp:
    def __init__(self, raw):
        self.raw = raw

    def __enter__(self):
        return io.BytesIO(self.raw)

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize("raw", [b"", b"  ", b"not json"])
def test_2xx_write_with_empty_or_non_json_body_is_success(shoper, monkeypatch, raw):
    monkeypatch.setattr(shoper.urllib.request, "urlopen", lambda req, timeout=None: RawResp(raw))
    assert shoper.shoper_request("DELETE", "/webapi/rest/specialoffers/1") is None


def test_2xx_get_with_non_json_body_is_bad_response(shoper, monkeypatch):
    monkeypatch.setattr(shoper.urllib.request, "urlopen", lambda req, timeout=None: RawResp(b"<html>"))
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("GET", "/webapi/rest/products")
    assert ei.value.error == "bad_response"


@pytest.mark.parametrize("method", ["POST", "DELETE"])
@pytest.mark.parametrize("exc", [urllib.error.URLError("reset"), TimeoutError("t")])
def test_non_idempotent_network_error_not_retried_outcome_unknown(shoper, monkeypatch, method, exc):
    calls = []

    def fake(req, timeout=None):
        calls.append(1)
        raise exc

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request(method, "/webapi/rest/specialoffers", body={"a": 1})
    assert len(calls) == 1 and ei.value.error == "outcome_unknown"
    assert "verify with `get`" in ei.value.hint


def test_delete_5xx_not_retried_outcome_unknown(shoper, monkeypatch):
    calls = []

    def fake(req, timeout=None):
        calls.append(1)
        raise http_error(503)

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("DELETE", "/webapi/rest/specialoffers/1")
    assert len(calls) == 1 and ei.value.error == "outcome_unknown" and ei.value.status == 503


def test_put_5xx_exhausted_stays_http_error(shoper, monkeypatch):
    monkeypatch.setattr(shoper.urllib.request, "urlopen", lambda req, timeout=None: (_ for _ in ()).throw(http_error(500)))
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("PUT", "/webapi/rest/products/1", body={"a": 1})
    assert ei.value.error == "http_500"


def test_get_403_keeps_read_scope_wording(shoper, monkeypatch):
    monkeypatch.setattr(shoper.urllib.request, "urlopen", lambda req, timeout=None: (_ for _ in ()).throw(http_error(403)))
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("GET", "/webapi/rest/products")
    assert "*_read scope" in ei.value.hint and "Odczyt + dodawanie" not in ei.value.hint


def test_get_all_file_is_0600(shoper, monkeypatch):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: {"count": "1", "pages": 1, "list": [{"id": 1}]})
    got = run_out(shoper.cmd_get, "redirects", None, True)
    assert os.name == "nt" or (oct(os.stat(got["file"]).st_mode & 0o777) == "0o600")


# --- Task 3: write propose ---

import types


def wargs(**kw):
    base = dict(method=None, path=None, body=None, ops_file=None, requester="Oskar", confirm=None)
    base.update(kw)
    return types.SimpleNamespace(**base)


PRODUCT_93 = {"product_id": "93", "translations": {"pl_PL": {"name": "Sandstone", "description": "<p>stary</p>"}},
              "stock": {"price": "1484.28", "active": "1"}}


@pytest.mark.parametrize("op,err", [
    ({"method": "DELETE", "path": "products/93"}, "write_not_allowed"),
    ({"method": "POST", "path": "bulk", "body": {"x": 1}}, "write_not_allowed"),
    ({"method": "PUT", "path": "products/93", "body": {"stock": {"historical_lowest_price": 1}}}, "write_not_allowed"),
    ({"method": "PATCH", "path": "products/93", "body": {"a": 1}}, "method_not_allowed"),
    ({"method": "PUT", "path": "products/93", "body": {}}, "bad_body"),
    ({"method": "PUT", "path": "products/93?x=1", "body": {"a": 1}}, "bad_path"),
])
def test_deny_list(shoper, op, err):
    assert run_out(shoper.check_op, op)["error"] == err


def test_promo_delete_is_allowed(shoper):
    assert shoper.check_op({"method": "delete", "path": "specialoffers/14"}) == {
        "method": "DELETE", "path": "/webapi/rest/specialoffers/14", "body": None}


def test_same_handles_shoper_string_numbers(shoper):
    assert shoper.same("1500.00", 1500) and shoper.same("1", True) and not shoper.same("1484.28", 1500)


def test_put_proposal_writes_pending_with_diff(shoper, monkeypatch, tmp_path):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: PRODUCT_93)
    got = run_out(shoper.cmd_write, wargs(method="PUT", path="products/93",
                                          body='{"stock": {"price": 1500}, "translations": {"pl_PL": {"name": "Sandstone"}}}'))
    assert got["pending_write"] is True and len(got["confirm_token"]) == 16
    pend = json.load(open(tmp_path / ".shoper-pending" / f"{got['confirm_token']}.json", encoding="utf-8"))
    assert os.name == "nt" or (oct(os.stat(tmp_path / ".shoper-pending" / f"{got['confirm_token']}.json").st_mode)[-3:] == "600")
    op = pend["ops"][0]
    assert op["label"] == "Sandstone" and op["diff"] == [{"field": "stock.price", "old": "1484.28", "new": 1500}]
    assert pend["requester"] == "Oskar"


def test_numeric_string_equal_is_no_change(shoper, monkeypatch):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: PRODUCT_93)
    got = run_out(shoper.cmd_write, wargs(method="PUT", path="products/93",
                                          body='{"stock": {"price": 1484.28, "active": true}}'))
    assert got["error"] == "no_change"


def test_ops_file_multi_op_drops_unchanged(shoper, monkeypatch, tmp_path):
    other = {"product_id": "94", "translations": {"pl_PL": {"name": "Petal"}}, "stock": {"price": "1500.00"}}
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: PRODUCT_93 if path.endswith("/93") else other)
    f = tmp_path / "ops.json"
    f.write_text(json.dumps([{"method": "PUT", "path": "products/93", "body": {"stock": {"price": 1500}}},
                             {"method": "PUT", "path": "products/94", "body": {"stock": {"price": 1500}}}]))
    got = run_out(shoper.cmd_write, wargs(ops_file=str(f)))
    assert got["ops"] == 1 and got["unchanged"] == ["/webapi/rest/products/94"]


def test_post_proposal_lists_new_fields(shoper, monkeypatch, tmp_path):
    body = {"product_id": 93, "discount": 10, "discount_type": 3, "date_from": "2026-10-01 00:00:00",
            "date_to": "2026-10-03 23:59:59", "condition_type": 1}
    got = run_out(shoper.cmd_write, wargs(method="POST", path="specialoffers", body=json.dumps(body)))
    pend = json.load(open(tmp_path / ".shoper-pending" / f"{got['confirm_token']}.json", encoding="utf-8"))
    assert {d["field"] for d in pend["ops"][0]["diff"]} == set(body)


def test_promo_delete_proposal_snapshots_promo(shoper, monkeypatch, tmp_path):
    promo = {"promo_id": "14", "product_id": "93", "discount": "10.00", "discount_type": "3",
             "date_from": "2026-09-29 00:00:00", "date_to": "2026-10-01 23:59:59", "stocks": [181]}
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: promo)
    got = run_out(shoper.cmd_write, wargs(method="DELETE", path="specialoffers/14"))
    op = json.load(open(tmp_path / ".shoper-pending" / f"{got['confirm_token']}.json", encoding="utf-8"))["ops"][0]
    assert op["before"]["discount"] == "10.00" and op["label"] == "produkt 93"


def test_write_needs_method_path_or_ops(shoper):
    assert run_out(shoper.cmd_write, wargs())["error"] == "bad_usage"


@pytest.mark.parametrize("path", ["/webapi/rest//bulk", "//bulk", "BULK", "Bulk/x", "products//93"])
def test_bulk_and_double_slash_denied(shoper, path):
    got = run_out(shoper.check_op, {"method": "POST", "path": path, "body": {"x": 1}})
    assert got["error"] in ("write_not_allowed", "bad_path")


def test_forbidden_key_inside_list_rejected(shoper):
    op = {"method": "PUT", "path": "products/93", "body": {"stock": [{"historical_lowest_price": 1}]}}
    assert run_out(shoper.check_op, op)["error"] == "write_not_allowed"


def test_same_two_strings_compare_exactly(shoper):
    assert not shoper.same("00123", "123") and not shoper.same("1e2", "100")
    assert shoper.same("1500.00", 1500) and shoper.same("1", True)


def test_leading_zero_code_produces_diff(shoper, monkeypatch):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: {"code": "00123"})
    d = shoper.diff_op({"method": "PUT", "path": "/webapi/rest/products/93", "body": {"code": "123"}})
    assert d["diff"] == [{"field": "code", "old": "00123", "new": "123"}]


# --- Task 4: write --confirm ---

def arm(tmp_path):
    make_company(tmp_path / "firma")


def propose(shoper, monkeypatch, current, body):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: current)
    return run_out(shoper.cmd_write, wargs(method="PUT", path="products/93", body=json.dumps(body)))["confirm_token"]


def test_confirm_refuses_without_gate(shoper, monkeypatch):
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["error"] == "gate_not_armed"


def test_confirm_executes_and_audits(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    state = {"price": "1484.28"}
    calls = []

    def fake(method, path, params=None, body=None):
        calls.append(method)
        if method == "PUT":
            state["price"] = "1500.00"
            return 1
        return {**PRODUCT_93, "stock": {"price": state["price"], "active": "1"}}

    monkeypatch.setattr(shoper, "shoper_request", fake)
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["summary"] == {"OK": 1} and got["results"][0]["after"] == {"stock.price": "1500.00"}
    assert calls == ["GET", "PUT", "GET"]
    line = json.loads((tmp_path / "logs" / "shoper-writes.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert line["status"] == "OK" and line["before"] == {"stock.price": "1484.28"} and line["requester"] == "Oskar"
    assert not (tmp_path / ".shoper-pending" / f"{tok}.json").exists()


def test_stale_op_is_skipped(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    monkeypatch.setattr(shoper, "shoper_request",
                        lambda m, p, params=None, body=None: {**PRODUCT_93, "stock": {"price": "999.00"}} if m == "GET" else pytest.fail("wrote a stale op"))
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["summary"] == {"STALE": 1} and got["executed"] is False


def test_readback_failure_keeps_ok(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    n = {"get": 0}

    def fake(method, path, params=None, body=None):
        if method == "GET":
            n["get"] += 1
            if n["get"] == 2:
                raise shoper.ShoperError("shop_unreachable", "boom")
            return PRODUCT_93
        return 1

    monkeypatch.setattr(shoper, "shoper_request", fake)
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["results"][0]["status"] == "OK" and "warning" in got["results"][0]


def test_forbidden_is_reported_with_hint(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})

    def fake(method, path, params=None, body=None):
        if method == "GET":
            return PRODUCT_93
        raise shoper.ShoperError("insufficient_scope", shoper.WRITE_SCOPE_HINT, 403)

    monkeypatch.setattr(shoper, "shoper_request", fake)
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["summary"] == {"FORBIDDEN": 1} and "Zewnętrzne aplikacje" in got["results"][0]["hint"]


def test_confirm_revalidates_ops(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    p = tmp_path / ".shoper-pending" / f"{tok}.json"
    pend = json.loads(p.read_text(encoding="utf-8"))
    pend["ops"][0]["method"] = "DELETE"
    p.write_text(json.dumps(pend), encoding="utf-8")
    monkeypatch.setattr(shoper, "shoper_request", lambda *a, **k: pytest.fail("executed a tampered op"))
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["error"] == "write_not_allowed"


def test_token_is_one_shot_and_expires(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    p = tmp_path / ".shoper-pending" / f"{tok}.json"
    pend = json.loads(p.read_text(encoding="utf-8"))
    pend["ts"] -= 3601
    p.write_text(json.dumps(pend), encoding="utf-8")
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["error"] == "token_expired"
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["error"] == "unknown_token"
    assert run_out(shoper.cmd_write, wargs(confirm="nothex"))["error"] == "bad_token"


def test_multi_op_is_paced_and_counts_mixed(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    other = {**PRODUCT_93, "product_id": "94", "stock": {"price": "10.00"}}
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: PRODUCT_93 if path.endswith("/93") else other)
    f = tmp_path / "ops.json"
    f.write_text(json.dumps([{"method": "PUT", "path": "products/93", "body": {"stock": {"price": 1500}}},
                             {"method": "PUT", "path": "products/94", "body": {"stock": {"price": 11}}}]))
    tok = run_out(shoper.cmd_write, wargs(ops_file=str(f)))["confirm_token"]
    sleeps = []
    monkeypatch.setattr(shoper.time, "sleep", sleeps.append)

    def fake(method, path, params=None, body=None):
        if method == "GET":
            return PRODUCT_93 if path.endswith("/93") else {**other, "stock": {"price": "99.00"}}
        return 1

    monkeypatch.setattr(shoper, "shoper_request", fake)
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["summary"] == {"OK": 1, "STALE": 1} and sleeps == [shoper.WRITE_PACE_S]


def test_promo_delete_404_is_stale(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: {"product_id": "93", "discount": "10.00"})
    tok = run_out(shoper.cmd_write, wargs(method="DELETE", path="specialoffers/14"))["confirm_token"]

    def fake(method, path, params=None, body=None):
        raise shoper.ShoperError("http_404", "gone", 404)

    monkeypatch.setattr(shoper, "shoper_request", fake)
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["summary"] == {"STALE": 1}


def test_post_outcome_unknown_maps_to_unknown_status(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = run_out(shoper.cmd_write, wargs(method="POST", path="specialoffers",
                                          body=json.dumps({"product_id": 93, "discount": 10})))["confirm_token"]

    def fake(method, path, params=None, body=None):
        raise shoper.ShoperError("outcome_unknown", "verify with `get` first", 502)

    monkeypatch.setattr(shoper, "shoper_request", fake)
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["summary"] == {"UNKNOWN": 1} and got["executed"] is False
    assert got["results"][0]["error"] == "outcome_unknown" and "verify" in got["results"][0]["hint"]
    assert "UNKNOWN" in got["hint"]


# --- Task 4 fix round 1 ---

def test_readback_unexpected_exception_keeps_ok(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    n = {"get": 0}

    def fake(method, path, params=None, body=None):
        if method == "GET":
            n["get"] += 1
            if n["get"] == 2:
                raise ValueError("boom")
            return PRODUCT_93
        return 1

    monkeypatch.setattr(shoper, "shoper_request", fake)
    r = run_out(shoper.cmd_write, wargs(confirm=tok))["results"][0]
    assert r["status"] == "OK" and "warning" in r


def test_unexpected_exception_on_write_is_unknown_before_is_failed(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})

    def fake(method, path, params=None, body=None):
        if method == "GET":
            return PRODUCT_93
        raise ValueError("boom")

    monkeypatch.setattr(shoper, "shoper_request", fake)
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["summary"] == {"UNKNOWN": 1}
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1600}})
    monkeypatch.setattr(shoper, "shoper_request", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["summary"] == {"FAILED": 1}


def test_audit_failure_is_non_fatal(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    other = {**PRODUCT_93, "product_id": "94", "stock": {"price": "10.00"}}
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: PRODUCT_93 if path.endswith("/93") else other)
    f = tmp_path / "ops.json"
    f.write_text(json.dumps([{"method": "PUT", "path": "products/93", "body": {"stock": {"price": 1500}}},
                             {"method": "PUT", "path": "products/94", "body": {"stock": {"price": 11}}}]))
    tok = run_out(shoper.cmd_write, wargs(ops_file=str(f)))["confirm_token"]
    monkeypatch.setattr(shoper, "shoper_request",
                        lambda m, p, params=None, body=None: (PRODUCT_93 if p.endswith("/93") else other) if m == "GET" else 1)
    monkeypatch.setattr(shoper, "_audit", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    got = run_out(shoper.cmd_write, wargs(confirm=tok))
    assert got["summary"] == {"OK": 2} and "audit" in got["results"][0]["warning"]


def test_retry_after_http_date_does_not_crash(shoper, monkeypatch):
    import email.message
    import urllib.error
    hdrs = email.message.Message()
    hdrs["Retry-After"] = "Wed, 21 Oct 2026 07:28:00 GMT"
    calls = {"n": 0}

    class R:
        def read(self): return b"{}"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError("u", 429, "slow", hdrs, io.BytesIO(b""))
        return R()

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake_open)
    assert shoper.shoper_request("PUT", "products/1", body={"a": 1}) == {}


def test_executed_body_is_rebuilt_from_diff(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    p = tmp_path / ".shoper-pending" / f"{tok}.json"
    pend = json.loads(p.read_text(encoding="utf-8"))
    pend["ops"][0]["body"]["stock"]["evil"] = "x"
    pend["ops"][0]["body"]["other"] = 1
    p.write_text(json.dumps(pend), encoding="utf-8")
    sent = []

    def fake(method, path, params=None, body=None):
        if method == "PUT":
            sent.append(body)
        return PRODUCT_93

    monkeypatch.setattr(shoper, "shoper_request", fake)
    run_out(shoper.cmd_write, wargs(confirm=tok))
    assert sent == [{"stock": {"price": 1500}}]
    line = json.loads((tmp_path / "logs" / "shoper-writes.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert line["body"] == {"stock": {"price": 1500}}


def test_empty_diff_at_confirm_is_bad_pending(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    p = tmp_path / ".shoper-pending" / f"{tok}.json"
    pend = json.loads(p.read_text(encoding="utf-8"))
    pend["ops"][0]["diff"] = []
    p.write_text(json.dumps(pend), encoding="utf-8")
    monkeypatch.setattr(shoper, "shoper_request", lambda *a, **k: pytest.fail("executed"))
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["error"] == "bad_pending"


def test_dotted_body_key_rejected_at_propose(shoper):
    assert run_out(shoper.cmd_write, wargs(method="PUT", path="products/93",
                                           body=json.dumps({"stock.price": 1})))["error"] == "bad_body"
    assert run_out(shoper.cmd_write, wargs(method="PUT", path="products/93",
                                           body=json.dumps({"a": [{"b.c": 1}]})))["error"] == "bad_body"


def test_promo_delete_changed_since_proposal_is_stale(shoper, monkeypatch, tmp_path):
    arm(tmp_path)
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: {"product_id": "93", "discount": "10.00"})
    tok = run_out(shoper.cmd_write, wargs(method="DELETE", path="specialoffers/14"))["confirm_token"]
    monkeypatch.setattr(shoper, "shoper_request",
                        lambda m, p, params=None, body=None: {"product_id": "93", "discount": "25.00"} if m == "GET"
                        else pytest.fail("deleted a changed promo"))
    assert run_out(shoper.cmd_write, wargs(confirm=tok))["summary"] == {"STALE": 1}


# --- final review fixes ---

def test_delta_put_5xx_not_retried_outcome_unknown(shoper, monkeypatch):
    calls = []

    def fake(req, timeout=None):
        calls.append(1)
        raise http_error(502)

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("PUT", "/webapi/rest/products/1", body={"stock": {"stock_relative": -1}})
    assert len(calls) == 1 and ei.value.error == "outcome_unknown"


def test_delta_put_network_error_not_retried_outcome_unknown(shoper, monkeypatch):
    calls = []

    def fake(req, timeout=None):
        calls.append(1)
        raise urllib.error.URLError("reset")

    monkeypatch.setattr(shoper.urllib.request, "urlopen", fake)
    with pytest.raises(shoper.ShoperError) as ei:
        shoper.shoper_request("PUT", "/webapi/rest/products/1", body={"stock": {"stock_relative": -1}})
    assert len(calls) == 1 and ei.value.error == "outcome_unknown"


def test_requester_is_optional_for_a_solo_founder(shoper, monkeypatch):
    monkeypatch.setattr(shoper, "api_get", lambda path, params=None: PRODUCT_93)
    got = run_out(shoper.cmd_write, wargs(method="PUT", path="products/93", body='{"stock": {"price": 1}}', requester=None))
    assert got["pending_write"] is True


def _tamper(shoper, monkeypatch, tmp_path, mutate):
    arm(tmp_path)
    tok = propose(shoper, monkeypatch, PRODUCT_93, {"stock": {"price": 1500}})
    p = tmp_path / ".shoper-pending" / f"{tok}.json"
    pend = json.loads(p.read_text(encoding="utf-8"))
    mutate(pend["ops"][0])
    p.write_text(json.dumps(pend), encoding="utf-8")
    monkeypatch.setattr(shoper, "shoper_request", lambda *a, **k: pytest.fail("executed"))
    return run_out(shoper.cmd_write, wargs(confirm=tok))


def test_colliding_diff_fields_are_bad_pending(shoper, monkeypatch, tmp_path):
    def m(op):
        op["diff"] = [{"field": "stock", "old": 1, "new": 5}, {"field": "stock.price", "old": 1, "new": 2}]
    assert _tamper(shoper, monkeypatch, tmp_path, m)["error"] == "bad_pending"


def test_colliding_diff_fields_reverse_order_are_bad_pending(shoper, monkeypatch, tmp_path):
    def m(op):
        op["diff"] = [{"field": "stock.price", "old": 1, "new": 2}, {"field": "stock", "old": 1, "new": 5}]
    assert _tamper(shoper, monkeypatch, tmp_path, m)["error"] == "bad_pending"


def test_forbidden_field_in_diff_is_refused_at_confirm(shoper, monkeypatch, tmp_path):
    def m(op):
        op["diff"] = [{"field": "stock.historical_lowest_price", "old": 1, "new": 2}]
    assert _tamper(shoper, monkeypatch, tmp_path, m)["error"] == "bad_pending"
