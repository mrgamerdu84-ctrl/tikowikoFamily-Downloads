"""Fiches publiques du catalogue : indépendantes des couleurs et des APK."""
import argparse
import html
import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

FILE = Path("FICHES_APPLICATIONS.json")
from catalog_registry import canonical_key as key, load_registry, resolve, valid_id


def load_metadata():
    if not FILE.exists():
        return {}
    raw = json.loads(FILE.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("FICHES_APPLICATIONS.json doit contenir un objet JSON.")
    return {key(k): v for k, v in raw.items() if isinstance(v, dict)}


def markdown_text(value):
    # Texte public, jamais interprété comme HTML ou lien Markdown.
    text = " ".join(str(value).split())
    return html.escape(text, quote=False).replace("|", "&#124;").replace("\\", "&#92;").replace("[", "&#91;").replace("]", "&#93;").replace("*", "&#42;").replace("_", "&#95;").replace("`", "&#96;").replace("!", "&#33;")


def validate_date(value):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        date.fromisoformat(value)
    elif re.fullmatch(r"\d{4}-\d{2}", value):
        date.fromisoformat(value + "-01")
    elif re.fullmatch(r"\d{4}", value):
        date.fromisoformat(value + "-01-01")
    else:
        raise ValueError("Date attendue : AAAA-MM-JJ, AAAA-MM ou AAAA.")


def today_paris():
    return datetime.now(ZoneInfo("Europe/Paris")).date()


def release_start(value):
    """Borne minimale de publication, jamais affichée comme date précise."""
    validate_date(value)
    suffix = {"4": "-01-01", "7": "-01"}.get(str(len(value)), "")
    return date.fromisoformat(value + suffix)


def release_locked(entry, today=None):
    if entry.get("publication_verrouillee") is True:
        return True
    value = entry.get("sortie")
    if not value:
        return False
    try:
        start = release_start(value)
    except (ValueError, TypeError):
        return True
    # Une date seule ne vaut PAS autorisation ; même une prévision passée reste bloquée.
    return start > (today or today_paris()) or entry.get("publication_verrouillee") is not False


def format_release(entry):
    value = entry.get("sortie")
    if not value:
        return "À déterminer"
    try:
        validate_date(value)
    except (ValueError, TypeError):
        return "À déterminer"
    parts = value.split("-")
    display = "/".join(reversed(parts))
    label = "Prévue" if entry.get("type_date") == "prevue" else "Estimée"
    if len(parts) == 1:
        return f"{label} en {display} — date à préciser"
    if len(parts) == 2:
        return f"{label} en {display} — jour à préciser"
    return f"{label} : {display}"


def fields(metadata, repo_name):
    entry = metadata.get(key(repo_name), {})
    return (
        markdown_text(entry.get("description") or "Description à compléter"),
        format_release(entry),
    )


def update(app, description, release_date, kind):
    app = resolve(app, load_registry())
    if not valid_id(app):
        raise ValueError("Sélectionne une application dans la liste.")
    records = load_metadata()
    previous = records.get(app, {})
    entry = dict(previous)
    description = description.strip()
    release_date = release_date.strip()
    if description:
        entry["description"] = "" if description == "-" else " ".join(description.split())
        if len(entry["description"]) > 280:
            raise ValueError("La description doit faire au maximum 280 caractères.")
    if release_date == "-":
        # Effacer une annonce ne doit pas ouvrir involontairement un téléchargement.
        if release_locked(entry):
            entry["publication_verrouillee"] = True
        entry.update(sortie=None, type_date="indeterminee")
    elif release_date:
        validate_date(release_date)
        entry["sortie"] = release_date
        entry["publication_verrouillee"] = True
        entry["type_date"] = kind if kind != "conserver" else (
            previous.get("type_date") if previous.get("type_date") in {"estimee", "prevue"} else "estimee"
        )
    elif kind != "conserver":
        if not entry.get("sortie"):
            raise ValueError("Renseigne une date avant de choisir son type.")
        entry["type_date"] = kind
    if not description and not release_date and kind == "conserver":
        raise ValueError("Renseigne au moins une modification.")
    records[app] = {
        "description": entry.get("description", ""),
        "sortie": entry.get("sortie"),
        "type_date": entry.get("type_date", "indeterminee"),
    }
    if "publication_verrouillee" in entry:
        records[app]["publication_verrouillee"] = entry["publication_verrouillee"]
    FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--kind", choices=["conserver", "estimee", "prevue"], default="conserver")
    args = parser.parse_args()
    try:
        update(args.app, os.environ.get("FICHE_DESCRIPTION", ""), os.environ.get("FICHE_DATE", ""), args.kind)
    except (ValueError, TypeError) as error:
        raise SystemExit(str(error))
