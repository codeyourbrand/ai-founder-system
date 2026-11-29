"""aifs company init: template copy, placeholders, marker, never overwrite."""
import json

from aifs import company, core


def test_init_creates_a_complete_armed_company_folder(tmp_path, monkeypatch):
    root, created, kept = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", tmp_path)
    assert root == tmp_path / "Przykład"
    assert kept == []
    for rel in ("CLAUDE.md", "firma/profil.md", "strategia/priorytety.md", "decyzje.md",
                ".claude/settings.json", ".founder"):
        assert (root / rel).is_file(), rel
    for d in ("raporty", "marketing", "finanse"):
        assert (root / d).is_dir()
    claude_md = (root / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Przykład" in claude_md and "{{" not in claude_md
    assert "shoper" in (root / "firma" / "profil.md").read_text(encoding="utf-8")
    assert json.loads((root / ".founder").read_text(encoding="utf-8"))["platform"] == "shoper"
    monkeypatch.chdir(root)
    assert core.approval_gate_armed() is True


def test_init_never_overwrites(tmp_path):
    root, _, _ = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", tmp_path)
    (root / "decyzje.md").write_text("moje decyzje", encoding="utf-8")
    _, created, kept = company.init("Przykład", "https://inny.pl", "shopify", tmp_path)
    assert (root / "decyzje.md").read_text(encoding="utf-8") == "moje decyzje"
    assert "decyzje.md" in kept and created == []


def test_folder_name_keeps_polish_and_strips_path_characters():
    assert company.folder_name("  Sklep Żółw / Wąż: 2  ") == "Sklep Żółw Wąż 2"
