"""Fiches publiques du catalogue : indépendantes des couleurs et des APK."""
import argparse
import html
import json
import re
import unicodedata
from urllib.parse import urlsplit
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

FILE = Path("FICHES_APPLICATIONS.json")
from catalog_registry import canonical_key as key, load_registry, resolve, valid_id


def valid_itchio_url(value):
    """Autorise uniquement une page de jeu du compte public tikowikoFamily."""
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(value.strip())
        if (parts.scheme == "https" and parts.netloc == "tikowikofamlly.itch.io"
                and re.fullmatch(r"/[a-z0-9][a-z0-9-]*/?", parts.path)
                and not parts.query and not parts.fragment):
            return "https://tikowikofamlly.itch.io" + parts.path.rstrip("/")
    except ValueError:
        pass
    return None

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


MONTHS = {
    "janvier": 1, "janv": 1, "jan": 1,
    "fevrier": 2, "fevr": 2, "fev": 2,
    "mars": 3, "avril": 4, "avr": 4, "mai": 5,
    "juin": 6, "juillet": 7, "juil": 7,
    "aout": 8, "septembre": 9, "sept": 9, "sep": 9,
    "octobre": 10, "oct": 10, "novembre": 11, "nov": 11,
    "decembre": 12, "dec": 12,
}


def normalize_release_date(value):
    """Accepte les dates françaises et ISO, sans inventer un mois ou un jour."""
    if not isinstance(value, str):
        raise ValueError("Indique une date, par exemple 2027, juin 2027 ou 26 juin 2027.")
    text = " ".join(value.strip().casefold().split())
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = text.replace(".", "").replace("1er", "1")
    parts = re.split(r"[\s/-]+", text)
    year = None
    month = None
    day = None

    def is_year(part):
        return bool(re.fullmatch(r"[0-9]{4}", part))

    def number(part):
        if not re.fullmatch(r"[0-9]{1,2}", part):
            raise ValueError("Nombre de jour ou de mois invalide.")
        return int(part)

    def month_number(part):
        return MONTHS[part] if part in MONTHS else number(part)

    try:
        if len(parts) == 1 and is_year(parts[0]):
            year = parts[0]
        elif len(parts) == 2 and is_year(parts[0]):
            year, month = parts[0], month_number(parts[1])
        elif len(parts) == 2 and is_year(parts[1]):
            month, year = month_number(parts[0]), parts[1]
        elif len(parts) == 3 and is_year(parts[0]):
            year, month, day = parts[0], month_number(parts[1]), number(parts[2])
        elif len(parts) == 3 and is_year(parts[2]):
            day, month, year = number(parts[0]), month_number(parts[1]), parts[2]
        else:
            raise ValueError("Format de date inconnu.")
        result = year
        if month is not None:
            result += f"-{month:02d}"
        if day is not None:
            result += f"-{day:02d}"
        validate_date(result)
        return result
    except (ValueError, TypeError, KeyError):
        raise ValueError("Date invalide. Exemples : 2027, juin 2027, 26 juin 2027, 2027 juin 26 ou 26/06/2027.") from None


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


def update(app, description, release_date, kind, itchio_url=''):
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
        release_date = normalize_release_date(release_date)
        entry["sortie"] = release_date
        entry["publication_verrouillee"] = True
        entry["type_date"] = kind if kind != "conserver" else (
            previous.get("type_date") if previous.get("type_date") in {"estimee", "prevue"} else "estimee"
        )
    elif kind != "conserver":
        if not entry.get("sortie"):
            raise ValueError("Renseigne une date avant de choisir son type.")
        entry["type_date"] = kind
    itchio_url = itchio_url.strip()
    if itchio_url:
        if itchio_url == "-":
            entry.pop("itchio_url", None)
        else:
            validated = valid_itchio_url(itchio_url)
            if not validated:
                raise ValueError("Lien attendu : https://tikowikofamlly.itch.io/nom-du-jeu")
            entry["itchio_url"] = validated
    if not description and not release_date and kind == "conserver" and not itchio_url:
        raise ValueError("Renseigne au moins une modification.")
    records[app] = {
        "description": entry.get("description", ""),
        "sortie": entry.get("sortie"),
        "type_date": entry.get("type_date", "indeterminee"),
    }
    if "itchio_url" in entry:
        records[app]["itchio_url"] = entry["itchio_url"]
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
        update(args.app, os.environ.get("FICHE_DESCRIPTION", ""), os.environ.get("FICHE_DATE", ""), args.kind, os.environ.get("FICHE_ITCHIO", ""))
    except (ValueError, TypeError) as error:
        raise SystemExit(str(error))
