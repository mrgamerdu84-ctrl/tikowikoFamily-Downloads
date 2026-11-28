"""Inventaire durable : les identifiants ne sont jamais retirés automatiquement."""
import argparse
import json
import re
from pathlib import Path

REGISTRY = Path("APPLICATIONS_DETECTEES.json")
ARCHIVES = Path("APPLICATIONS_SUPPRIMEES.txt")
ALIASES = {
    "la-petite-boulangerie-refonte": "la-petite-boulangerie",
    "tikowikocitybulder-": "tikowikocitybulder",
    "tikowikoexpress-": "tiko-express",
    "html-vers-apk-application": "tikowikoconvertie",
    "retro-city-gang-gps-v9-unifie": "beta-retro-city-gang",
    "retrocitygang": "retro-city-gang",
}
RESERVED = {"auto-nouveau-jeu", "tikowikofamily-builder", "tikowikofamily-downloads"}

def canonical_key(value):
    value = value.strip().casefold()
    return ALIASES.get(value, value)

def valid_id(value):
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9._-]*", value)) and value not in RESERVED

def display_for(value):
    return value.strip("-").replace("-", " ").replace("_", " ").title()

def load_registry():
    if not REGISTRY.exists():
        return {}
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Inventaire invalide.")
    result = {}
    for name, label in raw.items():
        key = canonical_key(name)
        if valid_id(key) and isinstance(label, str):
            result.setdefault(key, label)
    return result

def write_registry(records):
    REGISTRY.write_text(json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def add_record(records, name, label=None):
    key = canonical_key(name)
    if valid_id(key):
        records.setdefault(key, label or display_for(key))
    return key

def resolve(value, records):
    value = value.strip()
    for key, label in records.items():
        if label.casefold() == value.casefold():
            return key
    return canonical_key(value)

def archived_keys(records):
    if not ARCHIVES.exists():
        return set()
    return {resolve(line, records) for line in ARCHIVES.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")}

def unarchive(selected, records):
    if not ARCHIVES.exists():
        return
    lines = ARCHIVES.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.strip() or line.lstrip().startswith("#")
            or resolve(line, records) not in selected]
    ARCHIVES.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")

def archive(app):
    records = load_registry()
    key = resolve(app, records)
    if not valid_id(key):
        raise ValueError("Nom d’application invalide.")
    add_record(records, key)
    write_registry(records)
    if key not in archived_keys(records):
        with ARCHIVES.open("a", encoding="utf-8") as handle:
            handle.write("\n" + key + "\n")

def refresh_menu():
    menu = Path(".github/workflows/choisir-statut.yml")
    content = menu.read_text(encoding="utf-8")
    options = '          - "— Aucune —"\n' + "".join(
        f"          - {json.dumps(key, ensure_ascii=False)}\n" for key in sorted(load_registry())
    )
    pattern = r'(?m)(^      application_[1-8]:\n(?:^        [^\n]+\n)*?^        options:\n)(?:^          - [^\n]+\n)+'
    updated, n = re.subn(pattern, lambda match: match.group(1) + options, content)
    if n != 8:
        raise ValueError(f"Menu inattendu : {n} listes au lieu de 8.")
    menu.write_text(updated, encoding="utf-8")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--merge", type=Path)
    parser.add_argument("--menu", action="store_true")
    parser.add_argument("--archive")
    args = parser.parse_args()
    if args.merge:
        records = load_registry()
        values = json.loads(args.merge.read_text(encoding="utf-8"))
        for value in values:
            add_record(records, value)
        write_registry(records)
    if args.archive:
        archive(args.archive)
    if args.menu:
        refresh_menu()
