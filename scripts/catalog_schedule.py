"""Planifier une sortie, puis l'autoriser volontairement quand sa période arrive."""
import argparse
import json
import os
from catalog_metadata import FILE, load_metadata, release_start, today_paris, update, normalize_release_date
from catalog_registry import load_registry, resolve, valid_id, archived_keys, NO_APPLICATION, NO_SELECTION
from catalog_status import change_status, is_abandoned, FILE as STATUS_FILE

PLANNED = "⚫ Noir — Sortie à venir"
PUBLIC = {
    "🩷 Rose — Disponible uniquement sur GitHub",
    "🟢 Vert — Disponible sur Google Play",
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

def cancel_many(keys, registry):
    records = load_metadata()
    archived = archived_keys(registry)
    statuses = {}
    if STATUS_FILE.exists():
        for line in STATUS_FILE.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("#") or "|" not in line:
                continue
            name, color = line.split("|", 1)
            statuses[resolve(name, registry)] = color.strip().lower()
    to_blue = []
    cancelled = 0
    for key in keys:
        previous = records.get(key, {})
        status = statuses.get(key)
        # Aucun changement si le jeu n'a pas de sortie à annuler.
        if not previous.get("sortie") and status != "black":
            continue
        entry = dict(previous)
        entry.update(sortie=None, type_date="indeterminee", publication_verrouillee=True)
        records[key] = entry
        cancelled += 1
        # Préserver les archives et les décisions personnel/abandonné.
        if key not in archived and status not in {"brown", "abandoned"}:
            to_blue.append(key)
    if cancelled:
        FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if to_blue:
        change_status(to_blue, "🔵 Bleu — Développement / non publié")
    print(f"{cancelled} sortie(s) annulée(s) ; {len(keys)-cancelled} sans date à annuler. Aucune APK publiée.")


def plan_many(apps, value, kind, description=""):
    registry = load_registry()
    keys = list(dict.fromkeys(resolve(app, registry) for app in apps
                             if app.strip() and app not in (NO_APPLICATION, NO_SELECTION)))
    if not keys or any(key not in registry for key in keys):
        raise ValueError("Sélectionne au moins une application existante dans les listes.")
    if value.strip().casefold() in {"annuler", "-"}:
        if description.strip():
            raise ValueError("Pour annuler une sortie, écris annuler dans le champ date et laisse la description vide.")
        cancel_many(keys, registry)
        return
    if description.strip().casefold() == "annuler":
        raise ValueError("Annulation non effectuée : pour retirer les dates, écris annuler dans le champ date, puis vide la description. Pour planifier, conserve la date et vide la description.")
    if kind not in {"estimee", "prevue"}:
        raise ValueError("Précise si la date est estimée ou prévue.")
    value = normalize_release_date(value)
    if len(" ".join(description.split())) > 280:
        raise ValueError("La description doit faire au maximum 280 caractères.")
    if len(keys) > 1 and description.strip():
        raise ValueError("Pour plusieurs jeux, laisse la description vide afin de conserver chaque fiche.")
    for key in keys:
        update(key, description, value, kind)
    change_status(keys, PLANNED)
    print(f"Date commune enregistrée : {value} pour {len(keys)} projet(s).")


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
        if args.action == "planifier":
            apps = [os.environ.get("SORTIE_APP", "")]
            apps += [os.environ.get(f"SORTIE_APP{i}", "") for i in range(1, 8)]
            plan_many(apps, os.environ["SORTIE_DATE"], os.environ["SORTIE_TYPE"], os.environ.get("SORTIE_DESCRIPTION", ""))
        else:
            authorize(os.environ["SORTIE_APP"], os.environ["SORTIE_STATUT"])
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(str(error))
