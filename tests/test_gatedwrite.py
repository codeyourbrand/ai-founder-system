"""The shared gated-write engine (aifs.connectors.gatedwrite), driven by a fake adapter."""
import argparse
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from conftest import make_company



def load():
    from aifs.connectors import gatedwrite as mod
    return mod


class Died(Exception):
    pass


class FakeAdapter:
    name = "fake"
    pending_dir = ".fake-pending"
    token_ttl = 600
    pace_s = 0

    def __init__(self, current=None, run_status="OK"):
        self.current = current if current is not None else {"price": "10.00", "name": "A"}
        self.run_status = run_status
        self.sent, self.audited, self.outs = [], [], []

    def die(self, error, hint):
        self.outs.append({"error": error, "hint": hint})
        raise Died(error)

    def out(self, obj):
        self.outs.append(obj)

    def check_op(self, op):
        if op.get("method") != "PUT":
            self.die("method_not_allowed", "PUT only")
        return {"method": "PUT", "path": op["path"], "body": op.get("body")}

    def diff_op(self, op):
        eng = load()
        diff = [{"field": f, "old": eng.dig(self.current, f), "new": v}
                for f, v in eng.flatten(op["body"]).items() if not eng.same(eng.dig(self.current, f), v)]
        return {**op, "label": "thing", "diff": diff}

    def run_op(self, op):
        self.sent.append(op["body"])
        return {"path": op["path"], "method": op["method"], "status": self.run_status}

    def rebuild_body(self, op):
        return load().rebuild_from_diff(op, ("forbidden",), self.die)

    def audit(self, pend, op, result):
        self.audited.append(result["status"])


def args(**kw):
    base = dict(confirm=None, ops_file=None, method="PUT", path="/things/1", body=None, requester="Anna")
    base.update(kw)
    return argparse.Namespace(**base)


@pytest.fixture
def eng(monkeypatch, tmp_path):
    mod = load()
    monkeypatch.setenv("AIFS_HOME", str(tmp_path))
    monkeypatch.chdir(make_company(tmp_path / "firma"))
    return mod


def propose(eng, ad, body):
    eng.cmd_write(ad, args(body=json.dumps(body)))
    return ad.outs[-1]


def test_propose_stores_a_private_one_shot_proposal(eng, tmp_path):
    ad = FakeAdapter()
    o = propose(eng, ad, {"price": 12})
    assert o["pending_write"] and o["ops"] == 1
    assert o["diff"][0]["changes"] == [{"field": "price", "old": "10.00", "new": 12}]
    f = tmp_path / ".fake-pending" / f"{o['confirm_token']}.json"
    assert os.name == "nt" or (oct(f.stat().st_mode)[-3:] == "600")
    assert json.loads(f.read_text(encoding="utf-8"))["requester"] == "Anna"


def test_notes_ride_along_only_when_the_adapter_sets_them(eng):
    ad = FakeAdapter()
    orig = ad.diff_op
    ad.diff_op = lambda op: {**orig(op), "notes": ["uwaga"]}
    o = propose(eng, ad, {"price": 12})
    assert o["diff"][0]["notes"] == ["uwaga"]
    ad2 = FakeAdapter()
    assert "notes" not in propose(eng, ad2, {"price": 12})["diff"][0]


def test_no_change_dies(eng):
    ad = FakeAdapter()
    with pytest.raises(Died):
        propose(eng, ad, {"price": "10.00"})
    assert ad.outs[-1]["error"] == "no_change"


def test_confirm_sends_the_body_rebuilt_from_the_diff_not_the_stored_body(eng, tmp_path):
    ad = FakeAdapter()
    o = propose(eng, ad, {"price": 12})
    f = tmp_path / ".fake-pending" / f"{o['confirm_token']}.json"
    pend = json.loads(f.read_text(encoding="utf-8"))
    pend["ops"][0]["body"] = {"price": 999, "sneaky": 1}      # tampered stored body
    f.write_text(json.dumps(pend), encoding="utf-8")
    eng.cmd_write(ad, args(confirm=o["confirm_token"]))
    assert ad.sent == [{"price": 12}]
    assert ad.outs[-1]["executed"] is True and ad.outs[-1]["summary"] == {"OK": 1}
    assert ad.audited == ["OK"]
    assert not f.exists()                                    # one-shot


def test_confirm_refuses_when_the_gate_is_not_armed(eng, tmp_path):
    ad = FakeAdapter()
    o = propose(eng, ad, {"price": 12})
    make_company(tmp_path / "firma", armed=False)
    with pytest.raises(Died):
        eng.cmd_write(ad, args(confirm=o["confirm_token"]))
    assert ad.outs[-1]["error"] == "gate_not_armed"
    assert ad.sent == []


def test_token_rules(eng, tmp_path, monkeypatch):
    ad = FakeAdapter()
    for tok, err in (("nothex", "bad_token"), ("0123456789abcdef", "unknown_token")):
        with pytest.raises(Died):
            eng.cmd_write(ad, args(confirm=tok))
        assert ad.outs[-1]["error"] == err
    o = propose(eng, ad, {"price": 12})
    monkeypatch.setattr(eng.time, "time", lambda: 10 ** 10)
    with pytest.raises(Died):
        eng.cmd_write(ad, args(confirm=o["confirm_token"]))
    assert ad.outs[-1]["error"] == "token_expired"
    assert "(10 min)" in ad.outs[-1]["hint"]


def test_forbidden_or_colliding_fields_in_a_stored_diff_are_refused(eng, tmp_path):
    ad = FakeAdapter()
    o = propose(eng, ad, {"price": 12})
    f = tmp_path / ".fake-pending" / f"{o['confirm_token']}.json"
    pend = json.loads(f.read_text(encoding="utf-8"))
    pend["ops"][0]["diff"].append({"field": "forbidden", "old": None, "new": 1})
    f.write_text(json.dumps(pend), encoding="utf-8")
    with pytest.raises(Died):
        eng.cmd_write(ad, args(confirm=o["confirm_token"]))
    assert ad.outs[-1]["error"] == "bad_pending"
    assert ad.sent == []


def test_non_ok_statuses_are_counted_and_never_reported_as_executed(eng):
    ad = FakeAdapter(run_status="STALE")
    o = propose(eng, ad, {"price": 12})
    eng.cmd_write(ad, args(confirm=o["confirm_token"]))
    assert ad.outs[-1]["executed"] is False and ad.outs[-1]["summary"] == {"STALE": 1}


def test_an_audit_failure_becomes_a_warning_not_a_crash(eng):
    ad = FakeAdapter()

    def boom(*a):
        raise OSError("disk full")
    ad.audit = boom
    o = propose(eng, ad, {"price": 12})
    eng.cmd_write(ad, args(confirm=o["confirm_token"]))
    assert "audit log write failed" in ad.outs[-1]["results"][0]["warning"]


def test_same_and_flatten_semantics(eng):
    assert eng.same("1500.00", 1500)
    assert eng.same("1", True)                                # API strings vs body booleans
    assert eng.same("12.00", 12.0)
    assert not eng.same("abc", "abd")
    assert eng.unflatten(eng.flatten({"a": {"b": 1}, "c": 2})) == {"a": {"b": 1}, "c": 2}


def test_clean_intent():
    mod = load()
    assert mod.clean_intent(None) == ""
    assert mod.clean_intent("  Tworzę\n6 zestawów  ") == "Tworzę 6 zestawów"
    assert len(mod.clean_intent("x" * 500)) == 160


def test_propose_stores_intent_when_given(eng, tmp_path):
    ad = FakeAdapter()
    eng.cmd_write(ad, args(body=json.dumps({"price": 12}), intent="Tworzę 6 zestawów"))
    f = tmp_path / ".fake-pending" / f"{ad.outs[-1]['confirm_token']}.json"
    assert json.loads(f.read_text(encoding="utf-8"))["intent"] == "Tworzę 6 zestawów"


def test_propose_without_intent_has_no_intent_key(eng, tmp_path):
    ad = FakeAdapter()
    o = propose(eng, ad, {"price": 12})
    f = tmp_path / ".fake-pending" / f"{o['confirm_token']}.json"
    assert "intent" not in json.loads(f.read_text(encoding="utf-8"))
