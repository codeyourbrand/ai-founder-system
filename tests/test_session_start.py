"""SessionStart hook: version notice and the Monday dashboard nudge (pure parts, no network)."""
import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins" / "founder" / "scripts" / "session_start.py"
spec = importlib.util.spec_from_file_location("session_start", SCRIPT)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

MONDAY, TUESDAY = date(2027, 1, 18), date(2027, 1, 19)


def test_parse_version_orders_semver():
    assert hook.parse_version("0.10.0") > hook.parse_version("0.9.3")
    assert hook.parse_version("1.0.0") > hook.parse_version("0.99.99")


def test_plugin_version_reads_the_real_manifest():
    assert hook.plugin_version(SCRIPT.parents[1]) is not None


def test_update_notice_uses_cached_check(tmp_path, monkeypatch):
    monkeypatch.setenv("AIFS_HOME", str(tmp_path))
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "update-check.json").write_text(json.dumps({"ts": 1000, "latest": "0.2.0"}), encoding="utf-8")
    assert "0.2.0 is available" in hook.update_notice("0.1.0", now=1001)
    assert hook.update_notice("0.2.0", now=1001) is None


def make_company(tmp_path, dashboards=()):
    (tmp_path / ".founder").write_text("{}", encoding="utf-8")
    (tmp_path / "raporty").mkdir()
    for d in dashboards:
        (tmp_path / "raporty" / f"dashboard-{d}.html").write_text("<html></html>", encoding="utf-8")
    return tmp_path


def test_dashboard_nudge_only_on_monday_and_when_stale(tmp_path):
    root = make_company(tmp_path, ["2027-01-04"])
    assert hook.dashboard_nudge(root, MONDAY) is not None
    assert hook.dashboard_nudge(root, TUESDAY) is None


def test_no_nudge_with_a_fresh_dashboard(tmp_path):
    root = make_company(tmp_path, ["2027-01-15"])
    assert hook.dashboard_nudge(root, MONDAY) is None


def test_nudge_when_no_dashboard_yet(tmp_path):
    assert hook.dashboard_nudge(make_company(tmp_path), MONDAY) is not None


@pytest.mark.parametrize("files, nudge", [
    (["analityka/przeglad-tygodnia-2027-01-15.md"], False),
    (["raporty/przeglad-tygodnia-2027-01-15.md"], False),
    (["analityka/dashboard-2027-01-15.html"], False),
    (["analityka/przeglad-tygodnia-2027-01-15.md", "raporty/przeglad-tygodnia-2027-01-04.md"], False),
    (["analityka/przeglad-tygodnia-2027-01-04.md", "raporty/dashboard-2027-01-15.html"], False),
    (["analityka/przeglad-tygodnia-2027-01-04.md", "raporty/dashboard-2027-01-04.html"], True),
    (["analityka/dashboard-foundera.md"], True),
])
def test_nudge_counts_the_newest_review_in_both_folders(tmp_path, files, nudge):
    for rel in files:
        path = tmp_path / rel
        path.parent.mkdir(exist_ok=True)
        path.write_text("x", encoding="utf-8")
    assert (hook.dashboard_nudge(tmp_path, MONDAY) is not None) is nudge


def test_company_root_from_subfolder(tmp_path):
    root = make_company(tmp_path)
    (root / "marketing").mkdir()
    assert hook.company_root(root / "marketing") == root.resolve()
