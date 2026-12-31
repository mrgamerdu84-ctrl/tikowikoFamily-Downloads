"""Modification groupée : seule une couleur volontaire réveille une archive."""
from pathlib import Path
import os
import re
from catalog_registry import add_record, load_registry, resolve, unarchive, valid_id, write_registry

COLORS = {
    "🔵 Bleu — Développement / non publié": "blue",
    "⚫ Noir — Sortie à venir": "black",
    "🩷 Rose — Disponible uniquement sur GitHub": "pink",
    "🟢 Vert — Disponible sur Google Play": "green",
    "🟠 Orange — Disponible sur itch.io": "itch",
    "🟤 Marron — Usage personnel (réservé au créateur)": "brown",
    "🔴 Rouge — Abandonné": "abandoned",
}
FILE = Path("STATUTS_MANUELS.txt")

def is_abandoned(app, records=None):
    records = load_registry() if records is None else records
    key = resolve(app, records)
    if not FILE.exists():
        return False
    for line in FILE.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#") or "|" not in line:
            continue
        name, color = line.split("|", 1)
        if resolve(name, records) == key and color.strip().lower() == "abandoned":
            return True
    return False

def change_status(apps, status):
    records = load_registry()
    keys = list(dict.fromkeys(resolve(app, records) for app in apps if app.strip() and app != "— Aucune —"))
    if not keys or any(not valid_id(key) for key in keys):
        raise ValueError("Choisis une application ou indique son identifiant exact.")
    color = COLORS[status]
    for key in keys:
        add_record(records, key)
    lines = FILE.read_text(encoding="utf-8").splitlines() if FILE.exists() else []
    kept = [line for line in lines if not line.strip() or line.lstrip().startswith("#")
            or "|" not in line or resolve(line.split("|", 1)[0], records) not in keys]
    kept.extend(f"{key}|{color}" for key in keys)
    # Seul un choix volontaire autre qu’abandonné réactive une archive.
    if color != "abandoned":
        unarchive(set(keys), records)
    FILE.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")
    write_registry(records)
    print("Applications modifiées : " + ", ".join(keys))

if __name__ == "__main__":
    try:
        chosen = [os.environ.get(f"APP{i}", "") for i in range(1, 9)]
        chosen += re.split(r"[,;\n]+", os.environ.get("APP_CUSTOM", ""))
        change_status(chosen, os.environ["STATUT"])
    except (ValueError, KeyError) as error:
        raise SystemExit(str(error))
