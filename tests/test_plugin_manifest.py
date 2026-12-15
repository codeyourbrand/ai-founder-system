"""The plugin takes knowledge from the AI Founder System server, never from files in this public repo."""
import json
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
