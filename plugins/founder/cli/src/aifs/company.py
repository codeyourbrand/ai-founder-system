"""`aifs company init`: create the company folder from the bundled Polish template.

Never overwrites anything: an existing file is kept and reported. The `.founder` marker makes
every other `aifs` command recognise the folder (approval gate, change log, doctor).
"""

import json
import re
import shutil
import unicodedata
from datetime import date
from pathlib import Path

from . import __version__
from .core import COMPANY_MARKER, die, out

TEMPLATE = Path(__file__).parent / "templates" / "company"
DEFAULT_PARENT = Path.home() / "AI Founder"


def folder_name(name):
    """A safe, readable folder name: keeps Polish letters and spaces, drops path characters."""
    cleaned = unicodedata.normalize("NFC", name).strip()
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        die("bad_name", "Podaj nazwę firmy, np. --name \"Moja Firma\".")
    return cleaned[:60]


def render(text, values):
    for key, val in values.items():
        text = text.replace("{{" + key + "}}", val)
    return text


def here_folder():
    """The current folder as the company folder: only if it is empty (hidden files aside), already a
    company folder, and not the home folder. The founder chose it when opening the chat."""
    cwd = Path.cwd().resolve()
    if cwd == Path.home().resolve():
        die("folder_is_home", "To Twój folder domowy. Załóż folder firmy bez --here (powstanie w ~/AI Founder).")
    if "scratch-workspaces" in cwd.parts:
        die("folder_is_scratch", "Ta rozmowa nie ma własnego folderu („Start from scratch”). Załóż folder firmy bez --here (powstanie w ~/AI Founder).")
    if not (cwd / COMPANY_MARKER).exists() and any(not p.name.startswith(".") for p in cwd.iterdir()):
        die("folder_not_empty", "W tym folderze są już inne pliki. Załóż folder firmy bez --here (powstanie w ~/AI Founder).")
    return cwd


def init(name, url, platform, parent=None, here=False):
    if here:
        root = here_folder()
    else:
        target = Path(parent).expanduser() if parent else DEFAULT_PARENT
        root = target / folder_name(name)
    values = {"NAZWA_FIRMY": name.strip(), "ADRES_SKLEPU": url.strip(),
              "PLATFORMA": (platform or "nieznana").strip()}
    created, kept = [], []
    for src in sorted(TEMPLATE.rglob("*")):
        if src.is_dir():
            continue
        rel = src.relative_to(TEMPLATE)
        dst = root / rel
        if dst.exists():
            kept.append(str(rel))
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.name == ".gitkeep":
            continue  # the folder is enough
        if src.suffix in (".md", ".json"):
            dst.write_text(render(src.read_text(encoding="utf-8"), values), encoding="utf-8")
        else:
            shutil.copyfile(src, dst)
        created.append(str(rel))
    marker = root / COMPANY_MARKER
    if not marker.exists():
        marker.write_text(json.dumps({"name": values["NAZWA_FIRMY"], "shop_url": values["ADRES_SKLEPU"],
                                      "platform": values["PLATFORMA"], "created": date.today().isoformat(),
                                      "aifs": __version__}, ensure_ascii=False, indent=2), encoding="utf-8")
        created.append(COMPANY_MARKER)
    return root, created, kept


def main(argv):
    import argparse
    p = argparse.ArgumentParser(prog="aifs company", description="Folder firmy.")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init", help="utwórz folder firmy z szablonu (nic nie nadpisuje)")
    pi.add_argument("--name", required=True)
    pi.add_argument("--url", required=True)
    pi.add_argument("--platform", default="nieznana")
    pi.add_argument("--parent", help="katalog nadrzędny (domyślnie ~/AI Founder)")
    pi.add_argument("--here", action="store_true",
                    help="folder firmy w bieżącym folderze, jeśli jest pusty (zamiast ~/AI Founder/<nazwa>)")
    a = p.parse_args(argv)
    root, created, kept = init(a.name, a.url, a.platform, a.parent, a.here)
    out({"company_folder": str(root), "created": created, "kept_existing": kept,
         "next": "Od teraz pracuj w tym folderze. Uzupełnij firma/*.md na podstawie analizy strony "
                 "i wywiadu. Poproś foundera, żeby kolejne rozmowy otwierał w tym folderze."})
