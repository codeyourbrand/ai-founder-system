#!/usr/bin/env python3
"""gatedwrite — the gated-write engine shared by connector scripts (write doctrine v2).

Shared by every connector that can change an external system: each connector provides an
adapter, this module owns the proposal → approval → execution → audit flow.

Flow (identical for every connector):
  1. `write METHOD PATH --body JSON` / `write --ops-file FILE` + `--requester NAME`
     → the adapter validates each op (its allow/deny rules) and diffs it against the current
     state; the proposal is saved to ~/.ai-founder-system/<pending_dir>/<token>.json (0600, O_EXCL, TTL).
  2. `write --confirm TOKEN` → Claude Code asks the person (permission rule `ask` in the company
     folder's .claude/settings.json); without that rule the engine refuses (fail-closed).
  3. On approval: refuse unless the gate is armed; one-shot token; every op re-validated and its
     body REBUILT from the stored diff (what the preview showed, never the stored body); ops run
     sequentially through the adapter (STALE re-read, vendor call, read-back); an audit line per op
     in logs/<name>-writes.jsonl and a readable entry in the company's historia-zmian.md.

An adapter is any object with: name, pending_dir, token_ttl, pace_s, die(error, hint), out(obj),
check_op(op), diff_op(op), run_op(op), rebuild_body(op), audit(pend, op, result).
Stdlib only. `time.sleep` is looked up at call time (tests patch it on the shared module).
"""
import json
import os
import re
import secrets as pysecrets
import time
from datetime import datetime, timezone

from ..core import aifs_home, approval_gate_armed, log_change



def home_dir(name, mode=0o700):
    d = os.path.join(aifs_home(), name)
    os.makedirs(d, mode=mode, exist_ok=True)
    return d


def has_key(obj, key):
    if isinstance(obj, dict):
        return any(k == key or has_key(v, key) for k, v in obj.items())
    if isinstance(obj, list):
        return any(has_key(v, key) for v in obj)
    return False


def has_dotted_key(obj):
    if isinstance(obj, dict):
        return any("." in str(k) or has_dotted_key(v) for k, v in obj.items())
    if isinstance(obj, list):
        return any(has_dotted_key(v) for v in obj)
    return False


def flatten(obj, prefix=""):
    """{'stock': {'price': 1}} -> {'stock.price': 1}. Lists and empty dicts are leaves."""
    flat = {}
    for k, v in obj.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict) and v:
            flat.update(flatten(v, key))
        else:
            flat[key] = v
    return flat


def unflatten(flat):
    """Inverse of flatten: {'stock.price': 1} -> {'stock': {'price': 1}}."""
    nested = {}
    for key, v in flat.items():
        cur = nested
        parts = key.split(".")
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = v
    return nested


def dig(obj, dotted):
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


INTENT_MAX = 160


def clean_intent(text):
    """The agent's one-sentence headline for the preview: one line, bounded. Display only."""
    text = " ".join(str(text or "").split())
    return text[:INTENT_MAX]


def same(a, b):
    """APIs return numbers/booleans as strings ('1500.00', '1'); bodies carry 1500 / true."""
    if a == b:
        return True
    if isinstance(a, str) and isinstance(b, str):
        return False
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)


def load_ops(args, die):
    if args.ops_file:
        try:
            with open(args.ops_file, encoding="utf-8") as f:
                ops = json.load(f)
        except (OSError, ValueError) as e:
            die("bad_ops", f"--ops-file must be a readable JSON list of ops: {e}")
        if not isinstance(ops, list) or not ops:
            die("bad_ops", "--ops-file must hold a NON-EMPTY JSON list of {method, path, body}.")
        return ops
    try:
        body = json.loads(args.body) if args.body else None
    except ValueError:
        die("bad_body", "--body must be a JSON object.")
    return [{"method": args.method, "path": args.path, "body": body}]


# ── Fail-closed gate check ───────────────────────────────────────────────────────────────
# `write --confirm` is the call Claude Code pauses for the person's approval. Where that rule is
# missing nothing would pause it, so the engine refuses to execute there at all.
def gate_armed():
    """In Claude Code the approval is the permission prompt on `write --confirm`: the company
    folder's .claude/settings.json must put that call under `ask` (written by /founder:start)."""
    return approval_gate_armed()


def require_gate(die):
    if not gate_armed():
        die("gate_not_armed", "Zmiany w sklepie działają tylko w folderze firmy z ustawionymi zgodami "
                              "(.claude/settings.json). Uruchom /founder:help, żeby to naprawić.")


def write_audit(filename, pend, op, result):
    fd = os.open(os.path.join(home_dir("logs", mode=0o755), filename),
                 os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(), "requester": pend.get("requester", "unknown"),
            "method": op["method"], "path": op["path"], "body": op.get("body"),
            "before": op.get("before") or {d["field"]: d["old"] for d in op.get("diff") or []},
            "after": result.get("after"), "status": result["status"]}, ensure_ascii=False) + "\n")
    system = filename.split("-")[0].capitalize()
    label = op.get("label") or op["path"]
    log_change(system, f"{op['method']} {label}" + (f" ({pend['intent']})" if pend.get("intent") else ""),
               before=op.get("before") or {d["field"]: d["old"] for d in op.get("diff") or []},
               after=result.get("after"), status=result["status"])


def rebuild_from_diff(op, forbidden_fields, die):
    """The body to send = the diff the card showed (never the stored body), validated."""
    fields = [d.get("field") if isinstance(d, dict) else None for d in op["diff"]]
    if not all(isinstance(f, str) and f for f in fields):
        die("bad_pending", "Pending op has a malformed diff — refused. Propose again.")
    try:
        rebuilt = unflatten({d["field"]: d["new"] for d in op["diff"]})
    except (TypeError, AttributeError):
        rebuilt = None
    # colliding fields ("a" and "a.b") cannot round-trip through flatten
    if rebuilt is None or sorted(flatten(rebuilt)) != sorted(fields):
        die("bad_pending", "Pending op has inconsistent diff fields — refused. Propose again.")
    if has_dotted_key(rebuilt) or any(has_key(rebuilt, f) for f in forbidden_fields):
        die("bad_pending", "Pending op has a forbidden field — refused. Propose again.")
    return rebuilt


def execute_pending(adapter, token):
    require_gate(adapter.die)
    if not re.fullmatch(r"[0-9a-f]{16}", token or ""):
        adapter.die("bad_token", "Malformed confirmation token — propose the write again.")
    path = os.path.join(home_dir(adapter.pending_dir), token + ".json")
    if not os.path.exists(path):
        adapter.die("unknown_token", "No pending write for this token — propose the write again.")
    try:
        with open(path, encoding="utf-8") as f:
            pend = json.load(f)
    except (ValueError, OSError):
        pend = None
    try:
        os.remove(path)  # one-shot: a token never executes twice
    except OSError:
        adapter.die("unknown_token", "No pending write for this token — propose the write again.")
    if not (isinstance(pend, dict) and isinstance(pend.get("ops"), list) and pend["ops"]
            and isinstance(pend.get("ts"), (int, float))):
        adapter.die("bad_pending", "Pending write is unreadable or malformed — refused. Propose again.")
    if time.time() - pend["ts"] > adapter.token_ttl:
        adapter.die("token_expired", f"Confirmation window ({adapter.token_ttl // 60} min) passed — "
                                     "propose the write again.")
    for op in pend["ops"]:
        checked = adapter.check_op(op)  # the file could have been edited since the preview was rendered
        if checked["method"] != "DELETE" and not isinstance(op.get("diff"), list):
            adapter.die("bad_pending", "Pending op has no diff — refused. Propose again.")
        op.update(checked)
        if checked["method"] != "DELETE":
            if not op["diff"]:
                adapter.die("bad_pending", "Pending op has an empty diff — refused. Propose again.")
            op["body"] = adapter.rebuild_body(op)  # send exactly what the preview showed
    results, counts = [], {}
    for i, op in enumerate(pend["ops"]):
        if i:
            time.sleep(adapter.pace_s)
        r = adapter.run_op(op)
        try:
            adapter.audit(pend, op, r)
        except Exception:
            r["warning"] = (r.get("warning", "") + " audit log write failed.").strip()
        results.append(r)
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    adapter.out({"executed": counts.get("OK", 0) > 0, "summary": counts, "results": results,
                 "hint": "Report exactly this outcome: how many changes were applied, and name any "
                         "STALE / FORBIDDEN / FAILED / UNKNOWN op. UNKNOWN = may have been applied — "
                         "verify with `get` before proposing again. Never report a non-OK op as done; "
                         "to retry, PROPOSE AGAIN (new diff, new approval)."})


def cmd_write(adapter, args):
    if args.confirm:
        return execute_pending(adapter, args.confirm)
    if not args.ops_file and not (args.method and args.path):
        adapter.die("bad_usage", "Use `write METHOD PATH --body JSON`, `write --ops-file FILE`, or "
                                 "`write --confirm <token>`.")
    ops = [adapter.check_op(op) for op in load_ops(args, adapter.die)]
    proposed, unchanged = [], []
    for op in ops:
        d = adapter.diff_op(op)
        if d["method"] == "PUT" and not d["diff"]:
            unchanged.append(d["path"])
        else:
            proposed.append(d)
    if not proposed:
        adapter.die("no_change", "Every field already has the requested value — nothing to change.")
    token = pysecrets.token_hex(8)
    pend = {"ops": proposed, "unchanged": unchanged, "requester": (args.requester or "founder").strip(),
            "ts": time.time()}
    intent = clean_intent(getattr(args, "intent", None))
    if intent:
        pend["intent"] = intent
    fd = os.open(os.path.join(home_dir(adapter.pending_dir), token + ".json"),
                 os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(pend, f, ensure_ascii=False)
    adapter.out({"pending_write": True, "confirm_token": token, "ops": len(proposed),
                 "unchanged": unchanged,
                 "diff": [{"path": o["path"], "method": o["method"], "label": o["label"],
                           "changes": o["diff"][:10], **({"notes": o["notes"]} if o.get("notes") else {})}
                          for o in proposed[:10]],
                 "expires_in_s": adapter.token_ttl,
                 "next": "Show the person this change as a short before → after table (in Polish), "
                         "then in the SAME turn run: write --confirm " + token + " — Claude Code "
                         "pauses that call and asks the person to approve it; it executes only after "
                         "they do. Never call --confirm twice."})
