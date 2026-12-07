"""Inventaire durable : les identifiants ne sont jamais retirés automatiquement."""
import argparse
from collections import Counter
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

NO_SELECTION = "— Sélectionner une application —"
NO_APPLICATION = "— Aucune —"
MENU_WORKFLOWS = (
    "autoriser-sortie.yml",
    "modifier-fiche.yml",
)


def menu_labels(records):
    """Nom lisible dans Actions, identifiant stable si deux noms se ressemblent."""
    labels = {
        key: " ".join(label.split()) if label.strip() and label.casefold() != key else display_for(key)
        for key, label in records.items()
    }
    counts = Counter(label.casefold() for label in labels.values())
    used = {NO_SELECTION.casefold(), NO_APPLICATION.casefold()}
    result = {}
    for key, label in sorted(labels.items(), key=lambda item: (item[1].casefold(), item[0])):
        if (counts[label.casefold()] > 1 or label.casefold() in used
                or (canonical_key(label) in records and canonical_key(label) != key)):
            label = f"{label} [{key}]"
        while label.casefold() in used:
            label += f" [{key}]"
        used.add(label.casefold())
        result[label] = key
    return result


def resolve(value, records):
    value = value.strip()
    key = canonical_key(value)
    if key in records:
        return key
    for label, identifier in menu_labels(records).items():
        if label.casefold() == value.casefold():
            return identifier
    matches = [key for key, label in records.items() if label.casefold() == value.casefold()]
    return matches[0] if len(matches) == 1 else key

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
    labels = list(menu_labels(load_registry()))
    if not labels:
        raise ValueError("L'inventaire est vide ; menus inchangés.")

    def choice_options(first):
        return "".join(f"          - {json.dumps(label, ensure_ascii=False)}\n"
                       for label in [first, *labels])

    directory = Path(".github/workflows")
    updates = {}
    grouped = directory / "choisir-statut.yml"
    content = grouped.read_text(encoding="utf-8")
    pattern = r'(?m)(^      application_[1-8]:\n(?:^        [^\n]+\n)*?^        options:\n)(?:^          - [^\n]+\n)+'
    updated, n = re.subn(pattern, lambda match: match.group(1) + choice_options(NO_APPLICATION), content)
    if n != 8:
        raise ValueError(f"Menu inattendu : {n} listes au lieu de 8.")
    updates[grouped] = updated
    planner = directory / "planifier-sortie.yml"
    planner_content = planner.read_text(encoding="utf-8")
    updated, n = re.subn(pattern, lambda match: match.group(1) + choice_options(NO_APPLICATION), planner_content)
    if n != 7:
        raise ValueError(f"Menu planification inattendu : {n} listes au lieu de 7.")
    updates[planner] = updated
    for name in MENU_WORKFLOWS:
        path = directory / name
        content = path.read_text(encoding="utf-8")
        pattern = r'(?m)^      application:\n(?:^        [^\n]+\n|^          - [^\n]+\n)+'
        block = (
            '      application:\n'
            '        description: "Sélectionne le jeu ou l’application par son nom"\n'
            '        required: true\n'
            '        type: choice\n'
            f'        default: {json.dumps(NO_SELECTION, ensure_ascii=False)}\n'
            '        options:\n'
            + choice_options(NO_SELECTION)
        )
        updated, n = re.subn(pattern, lambda _: block, content)
        if n != 1:
            raise ValueError(f"Menu application introuvable : {name}")
        updates[path] = updated
    # Ne rien écrire jusqu'à validation des quatre structures.
    for path, updated in updates.items():
        path.write_text(updated, encoding="utf-8")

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
