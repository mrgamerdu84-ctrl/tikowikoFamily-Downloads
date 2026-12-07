"""Planifier une sortie, puis l'autoriser volontairement quand sa période arrive."""
import argparse
import json
import os
from catalog_metadata import FILE, load_metadata, release_start, today_paris, update, normalize_release_date
from catalog_registry import load_registry, resolve, valid_id
from catalog_status import change_status, is_abandoned

PLANNED = "⚫ Noir — Sortie à venir"
PUBLIC = {
    "🔵 Bleu — Développement actif",
    "🩷 Rose — Disponible uniquement sur GitHub",
    "🟢 Vert — Disponible / test",
    "⚪ Gris — Stable pour le moment",
}

def plan(app, value, kind, description=""):
    key = resolve(app, load_registry())
    if not valid_id(key):
        raise ValueError("Indique un identifiant d'application valide.")
    if kind not in {"estimee", "prevue"}:
        raise ValueError("Précise si la date est estimée ou prévue.")
    value = normalize_release_date(value)
    update(key, description, value, kind)
    change_status([key], PLANNED)

def authorize(app, status, today=None):
    key = resolve(app, load_registry())
    if not valid_id(key) or status not in PUBLIC:
        raise ValueError("Application ou statut de diffusion invalide.")
    if is_abandoned(key):
        raise ValueError("Ce projet est abandonné. Reprends son développement explicitement avant toute autorisation de sortie.")
    records = load_metadata()
    entry = records.get(key)
    if not entry or not entry.get("sortie"):
        raise ValueError("Renseigne au moins l'année de sortie avant d'autoriser sa publication.")
    # 2027 signifie une sortie possible pendant 2027, pas le 1er janvier.
    if (today or today_paris()) < release_start(entry["sortie"]):
        raise ValueError("La période de sortie annoncée n'a pas encore commencé. L'APK reste privée.")
    entry["publication_verrouillee"] = False
    FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    change_status([key], status)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["planifier","autoriser"])
    args = parser.parse_args()
    try:
        app = os.environ["SORTIE_APP"]
        if args.action == "planifier":
            plan(app, os.environ["SORTIE_DATE"].strip(), os.environ["SORTIE_TYPE"], os.environ.get("SORTIE_DESCRIPTION", ""))
        else:
            authorize(app, os.environ["SORTIE_STATUT"])
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(str(error))
