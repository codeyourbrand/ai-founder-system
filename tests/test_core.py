"""aifs core: approval gate, change log, credentials handling and the doctor command."""
import io
import json
import os
from contextlib import redirect_stdout

import pytest
from conftest import make_company

from aifs import cli, core

REAL_REACHABLE = cli._reachable


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("AIFS_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(cli, "_reachable", lambda url: False)  # tests never touch the network
    return tmp_path


def run_json(fn, *a):
    buf = io.StringIO()
    with redirect_stdout(buf):
        try:
            fn(*a)
        except SystemExit:
            pass
    return json.loads(buf.getvalue())


def test_gate_is_closed_outside_a_company_folder(home, monkeypatch):
    monkeypatch.chdir(home)
    assert core.company_root() is None
    assert core.approval_gate_armed() is False


def test_gate_is_open_only_with_the_ask_rule(home, monkeypatch):
    monkeypatch.chdir(make_company(home / "firma", armed=True))
    assert core.approval_gate_armed() is True
    monkeypatch.chdir(make_company(home / "inna", armed=False))
    assert core.approval_gate_armed() is False


def test_explicit_allow_of_confirm_counts_as_bypass(home, monkeypatch):
    root = make_company(home / "firma")
    settings = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
    settings["permissions"]["allow"].append("Bash(aifs shoper write --confirm *)")
    (root / ".claude" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    monkeypatch.chdir(root)
    assert core.approval_gate_armed() is False


def test_gate_works_from_a_subfolder(home, monkeypatch):
    root = make_company(home / "firma")
    (root / "marketing").mkdir()
    monkeypatch.chdir(root / "marketing")
    assert core.company_root() == root.resolve()
    assert core.approval_gate_armed() is True


def test_log_change_appends_to_historia_zmian(home, monkeypatch):
    root = make_company(home / "firma")
    monkeypatch.chdir(root)
    assert core.log_change("Shoper", "PUT Torebka Model A", {"stock.price": 699}, {"stock.price": 649})
    assert core.log_change("Shoper", "PUT Torebka Model B", {"stock.price": 499}, {"stock.price": 459})
    text = (root / "historia-zmian.md").read_text(encoding="utf-8")
    assert text.startswith("# Historia zmian")
    assert text.count("· Shoper · OK") == 2
    assert '"stock.price": 649' in text


def test_log_change_outside_company_is_a_noop(home, monkeypatch):
    monkeypatch.chdir(home)
    assert core.log_change("Shoper", "x") is False


def test_credentials_file_is_private(home):
    core.save_credentials({"shoper": {"shop_url": "https://a.pl", "api_token": "SECRET"}})
    assert core.connector_credentials("shoper")["api_token"] == "SECRET"
    if os.name != "nt":
        assert os.name == "nt" or (oct(os.stat(core.credentials_path()).st_mode & 0o777) == "0o600")


def test_connect_prepares_fields_without_overwriting(home):
    core.save_credentials({"shoper": {"shop_url": "https://a.pl", "api_token": "SECRET"}})
    got = run_json(cli.main, ["connect", "shoper", "--no-open"])
    assert got["connector"] == "shoper"
    assert core.connector_credentials("shoper")["api_token"] == "SECRET"


def test_doctor_never_prints_secret_values(home, monkeypatch):
    monkeypatch.chdir(home)
    core.save_credentials({"shoper": {"shop_url": "https://a.pl", "api_token": "SUPER-SECRET-TOKEN"}})
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main(["doctor"])
    assert "SUPER-SECRET-TOKEN" not in buf.getvalue()
    assert json.loads(buf.getvalue())["connectors"]["shoper"] is True


def test_shoper_reads_credentials_from_file(home, monkeypatch):
    from aifs.connectors import shoper
    for k in ("SHOPER_SHOP_URL", "SHOPER_API_TOKEN", "SHOPER_CLIENT_ID", "SHOPER_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)
    core.save_credentials({"shoper": {"shop_url": "twojsklep.pl", "api_token": "tok"}})
    url, token, _, _ = shoper.env()
    assert (url, token) == ("https://twojsklep.pl", "tok")


def test_shoper_without_credentials_points_to_connect(home, monkeypatch):
    from aifs.connectors import shoper
    for k in ("SHOPER_SHOP_URL", "SHOPER_API_TOKEN", "SHOPER_CLIENT_ID", "SHOPER_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)
    got = run_json(shoper.env)
    assert got["error"] == "missing_credentials"
    assert "/founder:connect shoper" in got["hint"]


def test_doctor_reports_knowledge_server_reachable(home, monkeypatch, capsys):
    import urllib.error
    from aifs import cli

    def unauthorized(req, timeout):  # the server answers 401 until Claude logs in: it is up
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(cli, "_reachable", REAL_REACHABLE)
    monkeypatch.setattr(cli.urllib.request, "urlopen", unauthorized)
    cli.main(["doctor"])
    report = json.loads(capsys.readouterr().out)
    assert report["knowledge_server"] == {"url": "https://aifs.app/mcp", "reachable": True}


def test_doctor_reports_knowledge_server_unreachable(home, monkeypatch, capsys):
    import urllib.error
    from aifs import cli

    def offline(req, timeout):
        raise urllib.error.URLError("no network")

    monkeypatch.setattr(cli, "_reachable", REAL_REACHABLE)
    monkeypatch.setattr(cli.urllib.request, "urlopen", offline)
    cli.main(["doctor"])
    assert json.loads(capsys.readouterr().out)["knowledge_server"]["reachable"] is False
