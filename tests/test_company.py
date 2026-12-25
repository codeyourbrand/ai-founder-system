"""aifs company init: template copy, placeholders, marker, never overwrite."""
import json

from aifs import company, core


def test_init_creates_a_complete_armed_company_folder(tmp_path, monkeypatch):
    root, created, kept = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", tmp_path)
    assert root == tmp_path / "Przykład"
    assert kept == []
    for rel in ("CLAUDE.md", "firma/profil.md", "strategia/priorytety.md", "decyzje.md",
                "00 Zacznij tutaj.md",
                ".claude/settings.json", ".founder"):
        assert (root / rel).is_file(), rel
    for d in ("analityka", "marketing", "finanse", "dziennik"):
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


def test_init_adds_only_what_an_older_folder_misses(tmp_path):
    root, _, _ = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", tmp_path)
    (root / "00 Zacznij tutaj.md").unlink()
    (root / "dziennik").rmdir()
    _, created, _ = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", tmp_path)
    assert created == ["00 Zacznij tutaj.md"]
    assert (root / "dziennik").is_dir()
    assert "Przykład" in (root / "00 Zacznij tutaj.md").read_text(encoding="utf-8")


def test_folder_name_keeps_polish_and_strips_path_characters():
    assert company.folder_name("  Sklep Żółw / Wąż: 2  ") == "Sklep Żółw Wąż 2"


def test_init_here_uses_the_empty_current_folder(tmp_path, monkeypatch):
    work = tmp_path / "moja-firma"
    work.mkdir()
    (work / ".DS_Store").write_text("", encoding="utf-8")  # hidden files do not count
    monkeypatch.chdir(work)
    root, created, _ = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", here=True)
    assert root == work
    assert (work / ".founder").is_file() and "CLAUDE.md" in created


def test_init_here_refuses_a_folder_with_other_files(tmp_path, monkeypatch, capsys):
    (tmp_path / "notatki.txt").write_text("moje", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    try:
        company.init("Przykład", "https://przyklad-sklep.pl", "shoper", here=True)
    except SystemExit:
        pass
    else:
        raise AssertionError("expected a refusal")
    assert not (tmp_path / ".founder").exists()
    assert "folder_not_empty" in capsys.readouterr().out


def test_init_here_refuses_the_home_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(company.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.chdir(tmp_path)
    try:
        company.init("Przykład", "https://przyklad-sklep.pl", "shoper", here=True)
    except SystemExit:
        pass
    else:
        raise AssertionError("expected a refusal")
    assert "folder_is_home" in capsys.readouterr().out


def test_init_here_fills_gaps_in_an_existing_company_folder(tmp_path, monkeypatch):
    root, _, _ = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", tmp_path)
    monkeypatch.chdir(root)
    again, created, kept = company.init("Przykład", "https://przyklad-sklep.pl", "shoper", here=True)
    assert again == root and created == [] and "CLAUDE.md" in kept


def test_init_here_refuses_a_claude_scratch_workspace(tmp_path, monkeypatch, capsys):
    scratch = tmp_path / "Application Support" / "Claude" / "scratch-workspaces" / "a" / "b"
    scratch.mkdir(parents=True)
    monkeypatch.chdir(scratch)
    try:
        company.init("Przykład", "https://przyklad-sklep.pl", "shoper", here=True)
    except SystemExit:
        pass
    else:
        raise AssertionError("expected a refusal")
    assert "folder_is_scratch" in capsys.readouterr().out
    assert not (scratch / ".founder").exists()
