"""Shared fixtures. The connector modules ship inside the plugin, so tests import the package
from plugins/founder/cli/src."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "founder" / "cli" / "src"))

ASK_CONFIRM = "Bash(aifs *--confirm*)"


def make_company(root, armed=True):
    """A minimal company folder; `armed` puts every `--confirm` call behind a permission ask."""
    root.mkdir(parents=True, exist_ok=True)
    (root / ".founder").write_text("{}", encoding="utf-8")
    (root / ".claude").mkdir(exist_ok=True)
    perms = {"allow": ["Bash(aifs shoper *)"], "ask": [ASK_CONFIRM] if armed else []}
    (root / ".claude" / "settings.json").write_text(json.dumps({"permissions": perms}), encoding="utf-8")
    return root
