#!/usr/bin/env python3
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from catalog_metadata import load_metadata, fields, markdown_text, release_locked, validate_date
from catalog_registry import canonical_key, load_registry, add_record, archived_keys, write_registry

METADATA_ONLY = os.environ.get("CATALOG_METADATA_ONLY") == "1"
APP_METADATA = load_metadata()

OWNER = "mrgamerdu84-ctrl"
REPO = "tikowikoFamily-Downloads"
README = "README.md"
BUGFIX_FILE = "CORRECTIONS_BUGS.txt"
STATUS_FILE = "STATUTS_COULEURS.txt"
DELETED_FILE = "APPLICATIONS_SUPPRIMEES.txt"
STABLE_FILE = "APPLICATIONS_STABLES.txt"
MANUAL_STATUS_FILE = "STATUTS_MANUELS.txt"

# Applications déjà disponibles sur Google Play en version de test.
# Une application en correction de bugs reste prioritairement orange.
STORE_APPS = {
    "la-jungle-de-l-arcade": {
        "label": "Google Play — version test",
        "url": "https://play.google.com/store/apps/details?id=com.planete.sharky.game",
    },
}

# Référentiel initial ; les statuts manuels et les Releases ajoutent les nouveaux jeux.
KNOWN_APPS = {
    "batterie-super-intelligente": "Batterie Super Intelligente",
    "chicken-coop-charm": "Chicken Coop Charm",
    "clandestin-arcade-manager": "Clandestin Arcade Manager",
    "divertissement-zen-": "Divertissement Zen +",
    "Game-Booster4K": "Game Booster 4K",
    "gang-de-serpent": "Gang de Serpent",
    "gleam-mine-adventure": "Gleam Mine Adventure",
    "Grimoix-petit-dragon": "Grimoix Petit Dragon",
    "histoire-pour-enfants": "Histoire pour Enfants",
    "ilopolis": "Îlopolis",
    "jackpot-sucr-casino": "Jackpot Sucré Casino",
    "l-attaque-des-dieux": "L'Attaque des Dieux",
    "la-jungle-de-l-arcade": "La Jungle de l'Arcade",
    "my-taxi-world-les-rue-sont-nous-bc60a008": "My Taxi World",
    "N-on-Jetons-": "N-on Jetons",
    "planete-sharky-game": "Planète Sharky",
    "ProxYvpn": "ProxyVpn",
    "SmoothinCreams": "SmoothinCreams",
    "snack-attack-": "Snack Attack",
    "super-winner-de-la-fortune": "Super Winner de la Fortune",
    "tapas-fiesta": "Tapas Fiesta",
    "tikowiko-agenda-budg-taire": "Tikowiko Agenda Budgétaire",
    "tikoWiko-Anti-virus-": "TikoWiko Anti-virus",
    "TikoWiko-Aviator": "TikoWiko Aviator",
    "tikowiko-security": "Tikowiko Security",
    "tikowikocity": "Tikowiko City",
    "tikowikocosystme": "Ecosylune",
    "tikowikointelligent-": "Tikowiko Intelligent",
    "tikoWiko-taxi-": "tikoWikoTaxi",
    "TikowikoMusic": "Tikowiko Music",
    "TikowikoMusicV2": "Tikowiko Music V2",
    "TikowikoMusicV3": "Tikowiko Music V3",
    "la-petite-boulangerie": "La Petite Boulangerie",
    "pousseville": "Pousseville",
    "tikowikodelivery": "Tikowiko Delivery",
    "tiko-express": "Tiko Express",
    "tikowikocitybulder": "Tikowiko City Builder",
}

def safe_tag(name):
    return re.sub(r"[^a-z0-9._-]", "-", name.lower()) + "-latest"

def api_get(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "tikowikoFamily-catalog",
    }
    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as response:
        return json.load(response)

def api_patch(url, payload):
    if METADATA_ONLY:
        return None
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        return None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "tikowikoFamily-catalog",
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="PATCH")
    with urllib.request.urlopen(req) as response:
        return json.load(response)

def forced_download_url(asset):
    """Force le navigateur mobile à traiter l'asset GitHub comme un téléchargement."""
    url = (asset or {}).get("browser_download_url", "#")
    if not url or url == "#":
        return "#"
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}download=1"

def human_size(size):
    value = float(size)
    for unit in ("o", "Ko", "Mo", "Go"):
        if value < 1024 or unit == "Go":
            return f"{value:.1f} {unit}" if unit != "o" else f"{int(value)} {unit}"
        value /= 1024
    return f"{int(size)} o"

def formatted_date(value):
    if not value:
        return "—"
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.strftime("%d/%m/%Y")

def load_bugfix_apps():
    selected = set()
    if not os.path.exists(BUGFIX_FILE):
        return selected
    with open(BUGFIX_FILE, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            selected.add(line.casefold())
    return selected

BUGFIX_APPS = load_bugfix_apps()

def load_stable_apps():
    selected = set()
    if not os.path.exists(STABLE_FILE):
        return selected
    with open(STABLE_FILE, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            selected.add(line.casefold())
    return selected

STABLE_APPS = load_stable_apps()

def load_manual_statuses():
    selected = {}
    if not os.path.exists(MANUAL_STATUS_FILE):
        return selected
    with open(MANUAL_STATUS_FILE, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "|" not in line:
                continue
            app, color = line.split("|", 1)
            app = canonical_key(app)
            color = color.strip().lower()
            if app and color in {"purple", "cyan", "yellow", "orange", "blue", "pink", "green", "gray", "brown", "black", "red", "abandoned"}:
                selected[app] = color
    return selected

MANUAL_STATUSES = load_manual_statuses()

MANUAL_STATUS_META = {
    "purple": ("🟣", "En réflexion", "Projet en suspens : décision en cours sur la poursuite ou non du développement.", "purple"),
    "cyan": ("💙", "Passé par Lovable / à vérifier", "Ce projet contient des traces Lovable confirmées. Il doit être vérifié avant d’être considéré comme totalement autonome.", "cyan"),
    "yellow": ("🟡", "Test développeur", "Le développeur teste actuellement cette application avant une éventuelle mise à disposition publique.", "yellow"),
    "orange": ("🟠", "Correction active", "Des corrections de bugs ou correctifs sont en cours.", "orange"),
    "blue": ("🔵", "Développement actif", "Développement maintenu actif manuellement par le créateur.", "blue"),
    "pink": ("🩷", "Disponible sur GitHub uniquement", "APK de test disponible uniquement sur GitHub Releases, pas sur Google Play.", "pink"),
    "green": ("🟢", "Disponible / test", "Application déclarée disponible en version de test par le créateur.", "green"),
    "gray": ("⚪", "Stable pour le moment", "Application déclarée stable pour le moment par le créateur.", "gray"),
    "brown": ("🟤", "Usage personnel", "Application réservée au créateur ; aucune diffusion publique prévue.", "brown"),
    "black": ("⚫", "Sortie à venir", "Sortie annoncée ou estimée ; APK réservée au créateur jusqu’à validation.", "black"),
    "abandoned": ("🟧", "Abandonné", "Développement arrêté par décision du créateur ; aucune sortie publique annoncée.", "abandoned"),
    "red": ("🔴", "Pas disponible", "Application déclarée indisponible par le créateur.", "red"),
}

MANUAL_STATUS_ALIASES = {
    "tikowikocitybulder": "tikowikocity",
}

def manual_status_for(repo_name, display_name):
    keys = [canonical_key(repo_name), canonical_key(display_name)]
    alias = MANUAL_STATUS_ALIASES.get(repo_name.casefold())
    if alias:
        keys.append(alias.casefold())
    for key in keys:
        if key in MANUAL_STATUSES:
            return MANUAL_STATUSES[key]
    return None

def is_stable_selected(repo_name, display_name):
    return (
        repo_name.casefold() in STABLE_APPS
        or display_name.casefold() in STABLE_APPS
    )

def is_bugfix_selected(repo_name, display_name):
    return (
        repo_name.casefold() in BUGFIX_APPS
        or display_name.casefold() in BUGFIX_APPS
    )

FIX_KEYWORDS = (
    "corrig", "fix", "bug", "répar", "repar", "patch",
    "crash", "erreur", "bloqu", "rame", "problème", "probleme"
)

def release_age_days(release):
    value = release.get("published_at") or release.get("updated_at")
    if not value:
        return None
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return max(0, (datetime.now(timezone.utc) - dt).days)

def automatic_status(repo_name, display_name, release, apk, bugfix, stable, store_info=None, manual=None):
    body = (release.get("body") or "").casefold() if release else ""
    age = release_age_days(release) if release else None

    # Un statut manuel choisi dans GitHub Actions est prioritaire.
    if manual in MANUAL_STATUS_META:
        icon, label, reason, key = MANUAL_STATUS_META[manual]
        if age is not None and key not in ("purple", "cyan", "yellow", "brown", "black", "red", "abandoned"):
            reason += f" Dernière mise à jour il y a {age} jour(s)."
        return icon, label, reason, key

    # Une correction déclarée manuellement reste prioritaire.
    if bugfix:
        reason = "Des corrections de bugs ou correctifs sont en cours."
        if age is not None:
            reason += f" Dernière mise à jour il y a {age} jour(s)."
        return "🟠", "Correction active", reason, "orange"

    # Le statut stable explicite neutralise les anciens mots fix/bug des notes de Release.
    if stable:
        reason = "Application déclarée stable pour le moment."
        if age is not None:
            reason += f" Dernière mise à jour il y a {age} jour(s)."
        return "⚪", "Stable pour le moment", reason, "gray"

    if any(keyword in body for keyword in FIX_KEYWORDS):
        reason = "Des corrections de bugs ou correctifs sont indiqués dans la dernière version."
        if age is not None:
            reason += f" Dernière mise à jour il y a {age} jour(s)."
        return "🟠", "Correction active", reason, "orange"

    if store_info:
        return (
            "🟢",
            "Google Play Test",
            "Cette application est disponible sur Google Play en version de test.",
            "green",
        )

    if not release or not apk:
        return "🔴", "Pas disponible", "Aucune APK publique disponible dans Download.", "red"

    # La présence d'une APK n'autorise jamais sa publication automatiquement.
    return "🔴", "Pas disponible", "Nouvelle APK en attente de validation du créateur.", "red"

def release_timestamp(release):
    if not release:
        return 0
    value = release.get("published_at") or release.get("updated_at") or release.get("created_at")
    if not value:
        return 0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0

def release_belongs_to_app(repo_name, release):
    guessed = release_repo_guess(release)
    return bool(guessed) and canonical_key(guessed) == canonical_key(repo_name)

def sync_app_release_visibility(repo_name, should_hide):
    """Orange = toutes les Releases APK de l'app passent en brouillon privé."""
    changed = 0
    for release in releases:
        if not release_belongs_to_app(repo_name, release):
            continue
        has_apk = any(
            asset.get("name", "").lower().endswith(".apk")
            for asset in release.get("assets", [])
        )
        if not has_apk:
            continue
        if bool(release.get("draft")) == bool(should_hide):
            continue
        updated = api_patch(
            f"https://api.github.com/repos/{OWNER}/{REPO}/releases/{release['id']}",
            {"draft": bool(should_hide)},
        )
        if updated:
            release.update(updated)
            changed += 1
    return changed

releases = []
for page in range(1, 1001):
    batch = api_get(f"https://api.github.com/repos/{OWNER}/{REPO}/releases?per_page=100&page={page}")
    releases.extend(batch)
    if len(batch) < 100:
        break
else:
    raise RuntimeError("Pagination des Releases incomplète.")

def release_repo_guess(release):
    tag = release.get("tag_name") or ""
    if tag.endswith("-latest"):
        return tag[:-7]
    match = re.fullmatch(r"(.+)-v\d+", tag)
    return match.group(1) if match else ""

# L'inventaire durable réunit projets anciens, nouveaux, fiches, statuts et Releases.
apps = load_registry()
for repo_name, display_name in KNOWN_APPS.items():
    add_record(apps, repo_name, display_name)
for repo_name in MANUAL_STATUSES:
    add_record(apps, repo_name)
for repo_name in APP_METADATA:
    add_record(apps, repo_name)
for release in releases:
    repo_name = release_repo_guess(release)
    if not repo_name or not any(a.get("name", "").lower().endswith(".apk") for a in release.get("assets", [])):
        continue
    title = (release.get("name") or "").replace(" — Android", "").strip()
    title = re.sub(r"\s+v\d+\s*(?:\(dernière\))?$", "", title, flags=re.IGNORECASE).strip()
    add_record(apps, repo_name, title or None)
for repo_name in archived_keys(apps):
    add_record(apps, repo_name)
archived = archived_keys(apps)
write_registry(apps)

# Conserver toutes les versions historiques, afficher seulement la -latest
# la plus récente de chaque jeu canonique.
def newest_release_for(repo_name):
    candidates = [
        item for item in releases
        if (item.get("tag_name") or "").endswith("-latest")
        and canonical_key(release_repo_guess(item)) == canonical_key(repo_name)
    ]
    return max(candidates, key=release_timestamp) if candidates else None

rows = []
for repo_name, display_name in apps.items():
    release = newest_release_for(repo_name)
    apk = None
    if release:
        apks = [a for a in release.get("assets", []) if a.get("name", "").lower().endswith(".apk")]
        apk = apks[0] if apks else None

    bugfix = is_bugfix_selected(repo_name, display_name)
    stable = is_stable_selected(repo_name, display_name)
    manual = manual_status_for(repo_name, display_name)
    store_info = STORE_APPS.get(repo_name)
    color_icon, progress_label, reason, color_key = automatic_status(
        repo_name, display_name, release, apk, bugfix, stable, store_info, manual
    )
    if canonical_key(repo_name) in archived and manual != "abandoned":
        color_icon, progress_label, reason, color_key = ("🔴", "Pas disponible · en sommeil", "Ancien projet en sommeil. Seul le créateur peut décider de le réactiver.", "red")

    # Le calendrier verrouille les APK indépendamment de la couleur.
    entry = APP_METADATA.get(canonical_key(repo_name), {})
    locked = release_locked(entry)
    is_archived = canonical_key(repo_name) in archived
    sync_app_release_visibility(repo_name, locked or color_key in ("orange", "purple", "cyan", "yellow", "brown", "black", "red", "abandoned"))

    ts = release_timestamp(release)
    description, planned_release = fields(APP_METADATA, repo_name)
    if color_key == "brown":
        planned_release = "Aucune sortie publique prévue"
    elif color_key == "abandoned":
        planned_release = "Sortie abandonnée"
    base = {
        "description": description,
        "planned_release": planned_release,
        "release_target": entry.get("sortie"),
        "release_locked": locked,
        "archived": is_archived,
        "name": markdown_text(display_name),
        "app_id": repo_name,
        "status": f"{color_icon} {progress_label}",
        "reason": reason,
        "bugfix": color_key == "orange",
        "manual": manual,
        "progress": progress_label,
        "color_key": color_key,
        "updated_ts": ts,
        "store": bool(store_info),
        "store_url": store_info.get("url") if store_info else None,
    }

    if color_key == "abandoned":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🟧 Indisponible · développement abandonné",
            "details": "Développement arrêté · reprise uniquement sur décision du créateur",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "black" or (locked and color_key != "brown" and not is_archived):
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🔒 Sortie verrouillée · aucun téléchargement public",
            "details": "📅 Disponible uniquement après la période annoncée et l’autorisation du créateur",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "green" and store_info:
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": human_size(apk.get("size", 0)) if apk else "Google Play",
            "download": f"[▶️ Ouvrir sur Google Play]({store_info['url']})",
            "details": f"[Voir la Release GitHub]({release.get('html_url', '#')})" if release and not release.get("draft") else "Version test sur le Store",
            "downloads": int(apk.get("download_count", 0) or 0) if apk else 0,
            "ready": True,
            "download_blocked": False,
        })
    elif color_key == "orange":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🟠 Indisponible · correction de bugs en cours",
            "details": "🛠️ Correction en cours",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "purple":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🟣 Indisponible · projet en réflexion",
            "details": "🤔 Projet en suspens",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "cyan":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "💙 Indisponible · projet passé par Lovable à vérifier",
            "details": "🔎 Vérification Lovable",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "yellow":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🟡 Indisponible · test développeur en cours",
            "details": "🧪 Test développeur",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "brown":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🟤 Réservée au créateur",
            "details": "🔒 APK privée · aucun accès public",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif color_key == "red":
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")) if release else "—",
            "size": "—",
            "download": "🔴 APK indisponible",
            "details": "⛔ Indisponible",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })
    elif release and apk and (not METADATA_ONLY or not release.get("draft")):
        rows.append({
            **base,
            "date": formatted_date(release.get("published_at") or release.get("updated_at")),
            "size": human_size(apk.get("size", 0)),
            "download": f"[⬇️ Télécharger l'APK]({forced_download_url(apk)})",
            "details": f"[Voir la Release]({release.get('html_url', '#')})",
            "downloads": int(apk.get("download_count", 0) or 0),
            "ready": True,
            "download_blocked": False,
        })
    else:
        rows.append({
            **base,
            "date": "—",
            "size": "—",
            "download": "⏳ APK pas encore publié",
            "details": "—",
            "downloads": 0,
            "ready": False,
            "download_blocked": True,
        })

# Mettre en avant : corrections, développement récent, Store, puis stable et indisponible.
priority = {"cyan": 0, "purple": 1, "yellow": 2, "orange": 3, "blue": 4, "pink": 5, "green": 6, "gray": 7, "black": 8, "brown": 9, "red": 10, "abandoned": 11}
rows.sort(key=lambda item: (
    priority.get(item["color_key"], 9),
    -item["updated_ts"],
    item["name"].lower(),
))

ready_count = sum(1 for row in rows if row["ready"])
lovable_count = sum(1 for row in rows if row["color_key"] == "cyan")
reflection_count = sum(1 for row in rows if row["color_key"] == "purple")
developer_test_count = sum(1 for row in rows if row["color_key"] == "yellow")
bugfix_count = sum(1 for row in rows if row["color_key"] == "orange")
active_count = sum(1 for row in rows if row["color_key"] in ("orange", "blue"))
store_count = sum(1 for row in rows if row["color_key"] == "green" and row["store"] and row["ready"])
github_only_count = sum(1 for row in rows if row["color_key"] == "pink" and row["ready"])
personal_count = sum(1 for row in rows if row["color_key"] == "brown")
abandoned_count = sum(1 for row in rows if row["color_key"] == "abandoned")
planned_rows = [row for row in rows if not row["archived"] and row["color_key"] not in ("brown", "abandoned") and (row["release_locked"] or row["color_key"] == "black")]
planned_count = len(planned_rows)
unavailable_count = sum(1 for row in rows if row["color_key"] == "red")
download_total = sum(row["downloads"] for row in rows)

def calendar_lines(items):
    groups = {}
    for row in items:
        value = row["release_target"]
        try:
            validate_date(value)
            year = value[:4]
        except (ValueError, TypeError):
            year = "Année à déterminer"
        groups.setdefault(year, []).append(row)
    result = []
    for year in sorted(groups, key=lambda y: (not y.isdigit(), y)):
        result.extend(["", f"### {year}", ""])
        for row in sorted(groups[year], key=lambda r: (r["release_target"] or "", r["name"].lower())):
            result.append(f"- {row['status']} **{row['name']}** — {row['planned_release']} · 🔒 Non téléchargeable")
    return result or ["_Aucune sortie prévisionnelle annoncée actuellement._"]

catalog = [
    '<div align="center">',
    '',
    '<img src="https://raw.githubusercontent.com/mrgamerdu84-ctrl/tikowikoFamily-Downloads/main/branding/1000034393.png" width="1100" alt="Bannière officielle Tikowiko Family Downloads — jeux et applications Android">',
    '',
    '# 🎮 tikowikoFamily',
    '',
    '### Jeux & applications Android',
    '',
    '![Android](https://img.shields.io/badge/Android-APK-3DDC84?logo=android&logoColor=white) ![Tests](https://img.shields.io/badge/Versions-Tests%20publics-orange) ![Développement](https://img.shields.io/badge/Statut-En%20développement-blue)',
    '',
    '**Créateur : tikowikoFamily**  ',
    '**Contact : mrgamerdu84@gmail.com**',
    '',
    '</div>',
    '',
    '---',
    '',
    '> 🔒 **Le code source n’est pas public.** Les projets restent dans des dépôts privés. Ce dépôt public sert de vitrine et de page officielle de téléchargement des APK de test.',
    '>',
    '> 🆓 **Pour le moment, tous les jeux et applications proposés ici sont gratuits et sans publicité.** Aucun paiement n’est nécessaire actuellement. À l’avenir, certains jeux pourront éventuellement utiliser un système de cœurs ou de crédits à financer pour continuer à jouer, mais ce système n’est pas encore actif.',
    '',
    f'**{len(rows)} projets référencés · {lovable_count} passés par Lovable à vérifier · {reflection_count} en réflexion · {developer_test_count} en test développeur · {active_count} en développement actuel · {bugfix_count} en correction · {store_count} sur Google Play Test · {github_only_count} disponibles uniquement sur GitHub · {planned_count} sorties à venir · {personal_count} usage personnel · {abandoned_count} abandonnés · {unavailable_count} indisponibles · {download_total} téléchargements APK**',
    '',
    '> ⚠️ Certaines APK sont encore en développement et peuvent donc contenir quelques bugs.',
    '>',
    '> **Couleurs :** 💙 Passé par Lovable / à vérifier · 🟣 En réflexion · 🟡 Test développeur · 🟠 Correction active · 🔵 Développement actif · 🩷 GitHub uniquement · 🟢 Google Play / test · ⚪ Stable · 🟤 Usage personnel · ⚫ Sortie à venir · 🟧 Abandonné · 🔴 Indisponible.',
    '>',
    '> Les nouveaux jeux sont 🔴 non disponibles tant que le créateur n’a pas autorisé leur publication ; les choix manuels restent prioritaires. Les anciens projets supprimés restent visibles en rouge, en sommeil, jusqu’à une décision du créateur.',
    '>',
    '> 🧪 Les APK disponibles sont des **versions de test en développement** : elles sont installables et testables, mais ne sont pas encore considérées comme des versions finales.',
    '>',
    '> 🛠️ Les applications en **🟠 Correction active** restent visibles dans le catalogue, mais toutes leurs Releases APK sont temporairement masquées du public jusqu’à la fin de la correction.',
    '>',
    '> 🚧 Les applications sans APK sont encore en cours de développement.',
    '',
    '## 💙 Projets passés par Lovable / à vérifier',
    '',
    *([f"- **{row['name']}** — traces Lovable détectées ; autonomie à vérifier." for row in rows if row["color_key"] == "cyan"] or ["_Aucun projet passé par Lovable à vérifier actuellement._"]),
    '',
    '## 🟣 Projets en réflexion',
    '',
    *([f"- **{row['name']}** — projet en suspens, décision en cours sur la suite du développement." for row in rows if row["color_key"] == "purple"] or ["_Aucun projet en réflexion actuellement._"]),
    '',
    '## 🟡 Tests développeur',
    '',
    *([f"- **{row['name']}** — test en cours par le développeur ; téléchargement public temporairement bloqué." for row in rows if row["color_key"] == "yellow"] or ["_Aucune application en test développeur actuellement._"]),
    '',
    '## 🟤 Applications personnelles',
    '',
    *([f"- **{row['name']}** — réservé au créateur, aucune diffusion publique prévue." for row in rows if row['color_key'] == 'brown'] or ['_Aucune application déclarée personnelle actuellement._']),
    '',
    '## 🟧 Projets abandonnés',
    '',
    *([f"- **{row['name']}** — développement arrêté ; aucun téléchargement public." for row in rows if row["color_key"] == "abandoned"] or ["_Aucun projet déclaré abandonné actuellement._"]),
    '',
    '## 📅 Calendrier des sorties prévues ou estimées',
    '',
    '> Les années et les mois sans jour précis sont des périodes indicatives. Toutes les APK de ces projets restent privées, quelle que soit leur couleur de développement, jusqu’à la période annoncée et l’autorisation explicite du créateur. Aucune publication automatique.',
    '',
    *calendar_lines(planned_rows),
    '',
    '## 🔥 Développement actuel',
    '',
    *([f"- {row['status']} **{row['name']}** — {row['description']} · Sortie : {row['planned_release']} · mise à jour {row['date']}" for row in rows if row["color_key"] in ("orange", "blue")] or ["_Aucun développement récent détecté._"]),
    '',
    'Les applications les plus récemment mises à jour apparaissent en premier dans le catalogue.',
    '',
    '## 🟢 Applications sur Google Play',
    '',
    *([f"- **{row['name']}** — [▶️ Ouvrir la version test sur Google Play]({row['store_url']})" for row in rows if row["color_key"] == "green" and row["store_url"] and row["ready"]] or ["_Aucune application Store signalée actuellement._"]),
    '',
    '## 🩷 Applications disponibles uniquement sur GitHub',
    '',
    *([f"- **{row['name']}** — téléchargement APK via GitHub Releases." for row in rows if row["color_key"] == "pink" and row["ready"]] or ["_Aucune APK GitHub uniquement signalée actuellement._"]),
    '',
    '## 🛠️ Applications en correction de bugs',
    '',
    *([f"- **{row['name']}**" for row in rows if row["color_key"] == "orange"] or ["_Aucune application signalée actuellement._"]),
    '',
    'Pour modifier cette liste, édite simplement le fichier **CORRECTIONS_BUGS.txt** : une application par ligne. Tu peux écrire soit le nom du dépôt, soit le nom affiché dans le catalogue.',
    '',
    '## 🎨 Couleurs automatiques',
    '',
    '- 💙 **Bleu clair — Passé par Lovable / à vérifier** : des traces Lovable sont présentes ; il faut vérifier l’autonomie du projet. Les APK sont masquées du public pendant la vérification.',
    '- 🟣 **Violet — En réflexion** : projet en suspens ; on décide s’il sera poursuivi, revu ou arrêté. Les APK sont masquées du public.',
    '- 🟡 **Jaune — Test développeur** : l’APK est testée par le développeur avant publication. Les joueurs ne peuvent pas encore la télécharger.',
    '- 🟠 **Orange — Correction active** : une correction est déclarée ou détectée. Toutes les Releases APK de l’application sont temporairement masquées du public.',
    '- 🔵 **Bleu — Développement actif** : statut choisi par le créateur ; ne dépend plus de l’âge de l’APK.',
    '- 🩷 **Rose — Disponible uniquement sur GitHub** : APK publique sur GitHub Releases ; aucune publication Google Play indiquée.',
    '- 🟢 **Vert — Google Play / test** : réservé à la version de test Google Play lorsque sa fiche Store est renseignée.',
    '- ⚪ **Gris — Stable pour le moment** : une APK existe mais aucune activité récente n’est détectée.',
    '- 🟤 **Marron — Usage personnel** : application réservée au créateur. Les APK restent en brouillon privé et aucune sortie publique n’est prévue. Ce statut doit être choisi manuellement.',
    '- ⚫ **Noir — Sortie à venir** : projet annoncé avec date estimée ou prévue, non téléchargeable. Le verrou de sortie persiste même si le projet change de couleur ; publication uniquement sur autorisation après la période annoncée.',
    '- 🟧 **Abandonné — Développement arrêté** : projet conservé au catalogue, retiré du calendrier des sorties et non téléchargeable. Les dates restent enregistrées ; seule une décision volontaire du créateur peut relancer le projet.',
    '- 🔴 **Rouge — Pas disponible** : aucune APK publique n’est disponible dans Download.',
    '',
    'Chaque ligne du catalogue explique automatiquement pourquoi la couleur a été choisie.',
    '',
    '## 📱 Catalogue complet',
    '',
    '> 📅 La sortie prévisionnelle concerne la version publique finale. Une date estimée ou prévue est indicative et peut évoluer ; « À déterminer » signifie qu’aucune date n’a été fixée. Elle ne modifie ni la couleur ni l’accès aux APK.',
    '',
    '| Application | Statut | Description | Sortie prévisionnelle | Pourquoi cette couleur ? | Mise à jour | Taille | Téléchargements | Télécharger | Détails |',
    '|---|---|---|---|---|---:|---:|---:|---|---|',
]
for item in rows:
    catalog.append(
        f"| 🎮 **{item['name']}**<br><code>{item['app_id']}</code> | {item['status']} | {item['description']} | {item['planned_release']} | {item['reason']} | {item['date']} | {item['size']} | "
        f"{item['downloads']} | {item['download']} | {item['details']} |"
    )

catalog += [
    '',
    '## 📊 Statistiques',
    '',
    f'- **Téléchargements APK comptabilisés par GitHub : {download_total}**',
    '- Les compteurs sont actualisés automatiquement plusieurs fois par jour.',
    '- Les statistiques par pays ne sont pas encore affichées : GitHub ne fournit pas directement le pays des téléchargements de Releases.',
    '',
    '## 👨‍💻 Développeur',
    '',
    f'<img src="https://github.com/{OWNER}.png" width="90" alt="Développeur tikowikoFamily">',
    '',
    '**tikowikoFamily**  ',
    'Contact : **mrgamerdu84@gmail.com**',
    '',
    '## ℹ️ Installation',
    '',
    'Pour une application disponible, appuie sur **Télécharger l’APK** : le lien force maintenant le téléchargement du fichier .apk sur Android.',
    'Android peut demander l’autorisation d’installer une application provenant de ton navigateur ou de ton gestionnaire de fichiers.',
    '',
    '## 🔄 Mises à jour automatiques',
    '',
    'Quand le Builder publie un nouvel APK, sa Release publique met automatiquement ce catalogue à jour.',
    'Le Builder détecte régulièrement les projets anciens et nouveaux, même sans APK. Aucun projet détecté ne disparaît automatiquement du catalogue. Les identifiants sous les noms servent aussi au champ applications_libres.',
    '',
    'Pour réactiver un projet en sommeil, choisir volontairement une couleur différente du rouge dans **Actions → Changer le statut de plusieurs applications**. Le statut automatique ne réactive pas une archive et aucune APK supprimée n’est recréée.',
    '',
    'Pour annoncer une sortie, utiliser **Actions → Planifier une sortie**. Année seule (ex. 2027), mois ou date précise : aucune date exacte n’est inventée. Pour ouvrir le téléchargement, utiliser **Autoriser une sortie planifiée** après le début de la période annoncée.',
    '',
    'Le créateur peut modifier une description ou une date via **Actions → Modifier la fiche d’une application → Run workflow**. Une fiche est indépendante du statut et ne publie aucune APK.',
    '',
    '---',
    '',
    'Copyright © 2026 **tikowikoFamily**',
    '',
]
with open(README, "w", encoding="utf-8") as handle:
    handle.write("\n".join(catalog))
