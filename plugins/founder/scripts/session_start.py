"""SessionStart hook: keep the `aifs` CLI in sync with the plugin, notice new versions, and nudge
the weekly dashboard. Prints short context lines for Claude; prints nothing when all is well.

Stdlib only and fail-safe: any problem is skipped silently, a hook must never block a session.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

MARKETPLACE = "ai-founder-system"
CHECK_EVERY_S = 12 * 3600


def aifs_home():
    return Path(os.environ.get("AIFS_HOME") or Path.home() / ".ai-founder-system")


def parse_version(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def plugin_version(root):
    try:
        return json.loads((Path(root) / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except Exception:
        return None


def run(cmd, timeout=30, cwd=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
                           stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout.strip()
    except Exception:
        return 1, ""


def ensure_cli(root, version):
    """Install or refresh the aifs CLI when it is missing or older than the plugin."""
    installed = None
    if shutil.which("aifs"):
        code, outp = run(["aifs", "version"], timeout=15)
        if code == 0:
            try:
                installed = json.loads(outp).get("aifs")
            except ValueError:
                pass
    if installed == version:
        return None
    if not shutil.which("uv"):
        return "The `aifs` command is missing and `uv` is not installed: suggest /founder:help."
    code, _ = run(["uv", "tool", "install", "--force", "--reinstall", str(Path(root) / "cli")], timeout=120)
    if code != 0:
        return "Installing the `aifs` command failed: suggest /founder:help."
    return None if installed is None else f"The `aifs` command was updated to {version}."


def remote_version(marketplace_dir):
    code, _ = run(["git", "-C", str(marketplace_dir), "fetch", "--quiet", "origin"], timeout=15)
    if code != 0:
        return None
    for ref in ("origin/HEAD", "origin/main"):
        code, outp = run(["git", "-C", str(marketplace_dir), "show",
                          f"{ref}:plugins/founder/.claude-plugin/plugin.json"], timeout=10)
        if code == 0:
            try:
                return json.loads(outp)["version"]
            except Exception:
                return None
    return None


def update_notice(version, now=None):
    """At most every 12 h: compare with the latest version on GitHub."""
    now = now or time.time()
    stamp = aifs_home() / "cache" / "update-check.json"
    try:
        last = json.loads(stamp.read_text(encoding="utf-8"))
    except Exception:
        last = {}
    latest = last.get("latest")
    if now - last.get("ts", 0) > CHECK_EVERY_S:
        mdir = Path.home() / ".claude" / "plugins" / "marketplaces" / MARKETPLACE
        if (mdir / ".git").exists():
            latest = remote_version(mdir) or latest
        try:
            stamp.parent.mkdir(parents=True, exist_ok=True)
            stamp.write_text(json.dumps({"ts": now, "latest": latest}), encoding="utf-8")
        except Exception:
            pass
    if latest and parse_version(latest) > parse_version(version):
        return (f"AI Founder System {latest} is available (installed: {version}). In your first reply, "
                f"tell the founder in one Polish sentence and offer /founder:update.")
    return None


def company_root(start):
    p = Path(start).resolve()
    for d in (p, *p.parents):
        if (d / ".founder").is_file():
            return d
    return None


def dashboard_nudge(root, today=None):
    """Mondays: suggest refreshing the dashboard when the newest dashboard or weekly review is 6+ days
    old (or missing). Older company folders keep them in raporty/, newer ones in analityka/."""
    today = today or date.today()
    if today.weekday() != 0:
        return None
    newest = None
    for f in (f for folder in ("analityka", "raporty") for f in (root / folder).glob("*-*")):
        m = re.match(r"(?:dashboard|przeglad-tygodnia)-(\d{4}-\d{2}-\d{2})", f.name)
        if m:
            d = datetime.strptime(m.group(1), "%Y-%m-%d").date()
            newest = max(newest, d) if newest else d
    if newest and (today - newest).days < 6:
        return None
    return ("It is Monday: after answering the founder's first message, offer to refresh the weekly "
            "dashboard (/founder:dashboard).")


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CLAUDE_PLUGIN_ROOT")
    if not root:
        return
    version = plugin_version(root)
    notes = []
    for fn in (lambda: ensure_cli(root, version) if version else None,
               lambda: update_notice(version) if version else None):
        try:
            note = fn()
        except Exception:
            note = None
        if note:
            notes.append(note)
    company = company_root(os.getcwd())
    if company:
        try:
            note = dashboard_nudge(company)
        except Exception:
            note = None
        if note:
            notes.append(note)
    if notes:
        print("AI Founder System:\n- " + "\n- ".join(notes))


if __name__ == "__main__":
    main()
