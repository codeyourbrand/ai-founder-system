"""Shared paths, credentials and output helpers for the `aifs` CLI.

Layout on the user's machine:
  ~/.ai-founder-system/                 aifs_home() (override with the AIFS_HOME env var)
    credentials.json                    API keys per connector, 0600, Claude is denied reading it
    cache/ pending/ logs/               connector caches, pending writes, audit logs
  ~/AI Founder/<Firma>/                 the company folder (Polish, owned by the user)
    .founder                            marker file written by /founder:start
    historia-zmian.md                   human-readable log of approved external changes
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

COMPANY_MARKER = ".founder"


def aifs_home():
    """Resolved on every call so tests (and power users) can point AIFS_HOME elsewhere."""
    return os.environ.get("AIFS_HOME") or str(Path.home() / ".ai-founder-system")


def credentials_path():
    return os.path.join(aifs_home(), "credentials.json")


def home_dir(name, mode=0o700):
    """A private subdirectory of AIFS_HOME, created on demand."""
    d = os.path.join(aifs_home(), name)
    os.makedirs(d, mode=mode, exist_ok=True)
    return d


def out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1, default=str))


def die(error, hint):
    """Machine-readable error for Claude: {"error", "hint"} on stdout, exit 1."""
    print(json.dumps({"error": error, "hint": hint}, ensure_ascii=False))
    sys.exit(1)


# ── Credentials ──────────────────────────────────────────────────────────────

def load_credentials():
    try:
        with open(credentials_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except ValueError:
        die("credentials_unreadable",
            f"Plik {credentials_path()} nie jest poprawnym JSON-em. Uruchom /founder:help.")


def save_credentials(data):
    os.makedirs(aifs_home(), mode=0o700, exist_ok=True)
    tmp = credentials_path() + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, credentials_path())


def connector_credentials(name):
    """Credentials of one connector; environment variables (e.g. SHOPER_API_TOKEN) win."""
    return load_credentials().get(name) or {}


# ── Company folder ───────────────────────────────────────────────────────────

def company_root(start=None):
    """The company folder containing `start` (default: cwd), or None."""
    p = Path(start or os.getcwd()).resolve()
    for d in (p, *p.parents):
        if (d / COMPANY_MARKER).is_file():
            return d
    return None


def log_change(system, summary, before=None, after=None, status="OK"):
    """Append one approved external change to historia-zmian.md in the company folder."""
    root = company_root()
    if root is None:
        return False
    path = root / "historia-zmian.md"
    new = not path.exists()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []
    if new:
        lines += ["# Historia zmian", "",
                  "Każda zmiana w sklepie i reklamach, którą zatwierdziłeś. Najnowsze na dole.", ""]
    lines.append(f"## {stamp} · {system} · {status}")
    lines.append(f"- {summary}")
    if before is not None or after is not None:
        lines.append(f"- przed: `{json.dumps(before, ensure_ascii=False)}`")
        lines.append(f"- po: `{json.dumps(after, ensure_ascii=False)}`")
    lines.append("")
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return True


# ── Approval gate (Claude Code permissions) ──────────────────────────────────

def approval_gate_armed():
    """True when the company folder's .claude/settings.json makes every `--confirm` call ask the
    person first. Writes refuse to run without it (fail-closed)."""
    root = company_root()
    if root is None:
        return False
    try:
        with open(root / ".claude" / "settings.json", encoding="utf-8") as f:
            settings = json.load(f)
    except (OSError, ValueError):
        return False
    perms = settings.get("permissions") if isinstance(settings, dict) else None
    ask = perms.get("ask") if isinstance(perms, dict) else None
    allow = perms.get("allow") if isinstance(perms, dict) else []
    if not isinstance(ask, list):
        return False
    gated = any(isinstance(r, str) and r.startswith("Bash(aifs") and "--confirm" in r for r in ask)
    # Claude Code evaluates deny → ask → allow, so a broad `Bash(aifs:*)` allow stays behind the
    # ask rule; only an explicit allow of the confirm call is treated as a bypass.
    bypass = any(isinstance(r, str) and "--confirm" in r for r in (allow or []))
    return gated and not bypass
