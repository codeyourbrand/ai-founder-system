"""The plugin takes knowledge from the AI Founder System server, never from files in this public repo."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "founder"
KNOWLEDGE_URL = "https://aifs.app/mcp"


def test_mcp_json_points_to_https_knowledge_server():
    config = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert config == {"mcpServers": {"aif": {"type": "http", "url": KNOWLEDGE_URL}}}


def test_no_knowledge_content_in_repo():
    assert not (PLUGIN / "playbooks").exists()
    assert not (ROOT / ".claude" / "skills" / "new-playbook").exists()


def test_help_checks_the_knowledge_server():
    text = (PLUGIN / "skills" / "help" / "SKILL.md").read_text(encoding="utf-8")
    assert "mcp__plugin_founder_aif__whoami" in text
    assert "wpisz /mcp i zaloguj się" in text


CATEGORY_COMMANDS = ["strategy", "diagnosis", "brand", "products", "offer", "store", "ads", "content",
                     "email", "promo", "analytics", "finance", "team", "ops"]


def _frontmatter(path):
    text = path.read_text(encoding="utf-8")
    head = text.split("---", 2)[1]
    meta = dict(line.split(":", 1) for line in head.strip().splitlines() if ":" in line)
    return {k.strip(): v.strip() for k, v in meta.items()}, text


def test_category_commands_fetch_playbooks_from_the_server():
    for name in CATEGORY_COMMANDS:
        meta, text = _frontmatter(PLUGIN / "skills" / name / "SKILL.md")
        assert meta["name"] == name
        assert 0 < len(meta["description"]) <= 1024, name
        assert "mcp__plugin_founder_aif__list_skills" in text, name
        assert "mcp__plugin_founder_aif__get_document" in text, name


def test_every_command_named_anywhere_exists():
    files = [ROOT / "README.md", ROOT / "CHANGELOG.md", *PLUGIN.rglob("*.md"), *PLUGIN.rglob("*.py")]
    for path in files:
        for name in re.findall(r"/founder:([a-z-]+)", path.read_text(encoding="utf-8")):
            assert (PLUGIN / "skills" / name / "SKILL.md").exists(), f"{path.name}: /founder:{name}"


def test_start_explains_the_schedule_of_a_local_agent():
    text = " ".join((PLUGIN / "skills" / "start" / "SKILL.md").read_text(encoding="utf-8").split())
    assert "scheduled task in Cowork" in text
    assert "only while the computer is on and the Claude desktop app is open" in text
    assert "field Instructions" in text


def test_update_keeps_old_reports_and_saves_new_ones_in_analityka():
    text = " ".join((PLUGIN / "skills" / "update" / "SKILL.md").read_text(encoding="utf-8").split())
    assert "`raporty/` stay valid" in text
    assert "new results go to `analityka/`" in text


def test_find_searches_the_whole_catalog():
    meta, text = _frontmatter(PLUGIN / "skills" / "find" / "SKILL.md")
    assert meta["name"] == "find"
    assert "mcp__plugin_founder_aif__search_knowledge" in text
    assert "mcp__plugin_founder_aif__list_skills" in text


def test_connect_covers_catalog_composio_and_csv():
    text = (PLUGIN / "skills" / "connect" / "SKILL.md").read_text(encoding="utf-8")
    for needle in ("Klaviyo", "mcp.base.com", "Composio", "Search Console", "CSV", "claude mcp add --web"):
        assert needle in text, needle


def test_connect_never_saves_a_raw_export_in_the_company_memory():
    text = (PLUGIN / "skills" / "connect" / "SKILL.md").read_text(encoding="utf-8")
    assert not re.search(r"\.csv\b", text)  # no file path for an export
    flat = " ".join(text.split())
    assert "Raw exports never go into Pamięć firmy" in flat
    assert "supplier names stay" in flat and "employee" in flat


def test_connect_has_the_vendor_addresses_from_the_cards():
    flat = " ".join((PLUGIN / "skills" / "connect" / "SKILL.md").read_text(encoding="utf-8").split())
    assert "https://mcp.smsapi.io/" in flat
    assert "https://mcp.manago.ai/mcp" in flat
    assert "claude mcp add --web salesmanago" not in flat


def test_start_falls_back_to_project_recipe():
    flat = " ".join((PLUGIN / "skills" / "start" / "SKILL.md").read_text(encoding="utf-8").split())
    assert "call `mcp__plugin_founder_aif__project_recipe` with the same value" in flat
