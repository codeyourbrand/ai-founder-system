"""The plugin, the CLI package and the marketplace must agree on names and versions."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "founder"


def test_versions_match():
    plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    pyproject = re.search(r'^version = "([^"]+)"', (PLUGIN / "cli" / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    init = re.search(r'__version__ = "([^"]+)"', (PLUGIN / "cli" / "src" / "aifs" / "__init__.py").read_text(encoding="utf-8")).group(1)
    assert plugin == pyproject == init


def test_marketplace_points_at_the_plugin():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = market["plugins"][0]
    assert entry["name"] == "founder"
    assert (ROOT / entry["source"] / ".claude-plugin" / "plugin.json").is_file()


def test_every_skill_has_name_and_description():
    for skill in (PLUGIN / "skills").glob("*/SKILL.md"):
        head = skill.read_text(encoding="utf-8").split("---")[1]
        assert re.search(r"^name: \S+", head, re.M), skill
        assert re.search(r"^description: .{40,}", head, re.M), skill


def test_changelog_mentions_current_version():
    plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert f"## {plugin}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
