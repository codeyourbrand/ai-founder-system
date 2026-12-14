"""`aifs`: the AI Founder System command line. Skills call it through Bash; output is JSON."""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

from . import __version__
from .core import (aifs_home, credentials_path, approval_gate_armed, company_root, die,
                   load_credentials, out, save_credentials)

KNOWLEDGE_URL = "https://aifs.app/mcp"  # same address as plugins/founder/.mcp.json

CONNECTORS = {
    "shoper": {
        "fields": {"shop_url": "Adres sklepu, np. https://twojsklep.pl",
                   "api_token": "Token API (Panel Shoper → Aplikacje i integracje → Zewnętrzne aplikacje)"},
        "check": ["shoper", "check"],
    },
}


def cmd_version(_args):
    out({"aifs": __version__, "python": platform.python_version(), "home": aifs_home()})


def cmd_connect(args):
    """Prepare the credentials file for one connector and open it in the person's editor.
    Keys never pass through the chat: the person pastes them into the file themselves."""
    spec = CONNECTORS.get(args.name)
    if spec is None:
        die("unknown_connector", f"Nieznany konektor: {args.name}. Dostępne: {', '.join(CONNECTORS)}.")
    creds = load_credentials()
    entry = creds.setdefault(args.name, {})
    for field in spec["fields"]:
        entry.setdefault(field, "")
    creds.setdefault("_instrukcja", {})[args.name] = spec["fields"]
    save_credentials(creds)
    if not args.no_open:
        _open_in_editor(credentials_path())
    out({"credentials_file": credentials_path(), "connector": args.name,
         "fields_to_fill": spec["fields"],
         "next": f"Poproś osobę, żeby wkleiła dane w otwartym pliku i zapisała go. Potem uruchom: "
                 f"aifs {' '.join(spec['check'])}. Nigdy nie proś o wklejenie kluczy w czacie."})


def _open_in_editor(path):
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", "-t", path], check=False)
        elif os.name == "nt":
            os.startfile(path)  # noqa: S606 (Windows: default editor)
        else:
            subprocess.run(["xdg-open", path], check=False)
    except Exception:
        pass  # the JSON output still names the file


def _reachable(url):
    """True when the server answers at all. Before Claude logs in it answers 401, which still means it is up."""
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=5)
        return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, OSError):
        return False


def cmd_doctor(_args):
    """Health check used by /founder:help. Never prints secret values."""
    creds = load_credentials()
    connected = {name: all(bool((creds.get(name) or {}).get(f)) for f in spec["fields"])
                 for name, spec in CONNECTORS.items()}
    root = company_root()
    company = None
    if root is not None:
        expected = ["CLAUDE.md", "firma/profil.md", ".claude/settings.json"]
        company = {"path": str(root),
                   "missing": [f for f in expected if not (root / f).exists()],
                   "approvals_armed": approval_gate_armed()}
    mode = None
    if os.path.exists(credentials_path()) and os.name != "nt":
        mode = oct(os.stat(credentials_path()).st_mode & 0o777)
    out({"aifs": __version__,
         "python": platform.python_version(),
         "os": f"{platform.system()} {platform.release()}",
         "tools": {t: bool(shutil.which(t)) for t in ("git", "gh", "uv")},
         "home": aifs_home(),
         "credentials_file": {"exists": os.path.exists(credentials_path()), "mode": mode},
         "connectors": connected,
         "knowledge_server": {"url": KNOWLEDGE_URL, "reachable": _reachable(KNOWLEDGE_URL)},
         "company_folder": company or "Nie jesteś w folderze firmy (brak pliku .founder).",
         })


def build_parser():
    p = argparse.ArgumentParser(prog="aifs", description="AI Founder System: dane sklepu i reklam.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version", help="wersja i ścieżki").set_defaults(func=cmd_version)
    sub.add_parser("doctor", help="diagnoza instalacji (bez sekretów)").set_defaults(func=cmd_doctor)
    pc = sub.add_parser("connect", help="przygotuj plik z kluczami dla konektora")
    pc.add_argument("name", choices=sorted(CONNECTORS))
    pc.add_argument("--no-open", action="store_true", help="nie otwieraj edytora")
    pc.set_defaults(func=cmd_connect)
    sub.add_parser("shoper", help="Shoper (aifs shoper --help)", add_help=False)
    sub.add_parser("site", help="publiczna analiza strony sklepu (aifs site --help)", add_help=False)
    sub.add_parser("company", help="folder firmy (aifs company --help)", add_help=False)
    return p


def _utf8_console():
    """Windows consoles default to a legacy code page; Polish output would crash there."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _utf8_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "shoper":  # connector subcommands keep their own parser
        from .connectors import shoper
        return shoper.main(argv[1:])
    if argv and argv[0] == "site":
        from . import site
        return site.main(argv[1:])
    if argv and argv[0] == "company":
        from . import company
        return company.main(argv[1:])
    args = build_parser().parse_args(argv)
    return args.func(args)
