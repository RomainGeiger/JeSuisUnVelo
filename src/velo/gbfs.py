"""Seul module qui connaît le format GBFS et qui accède au réseau."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from .errors import DataError, NetworkError
from .models import NetworkConfig, Station, StationStatus, StatusSnapshot

logger = logging.getLogger("velo.gbfs")

TIMEOUT = 10  # secondes
LOCAL_TZ = ZoneInfo("Europe/Paris")
# Les 3 fichiers qui changent rarement (un fichier .json par nom, dans le dossier du réseau)
STATIC_FEEDS = ["system_information", "station_information", "vehicle_types"]


def _fetch_json(url: str) -> dict:
    """Télécharge `url` et renvoie le JSON sous forme de dictionnaire.

    Raises:
        NetworkError: serveur injoignable ou code HTTP différent de 200.
        DataError: la réponse n'est pas un JSON valide.
    """
    logger.debug("Téléchargement de %s", url)
    try:
        response = requests.get(url, timeout=TIMEOUT)
    except requests.exceptions.RequestException as exc:
        raise NetworkError(f"Réseau indisponible ({url}) : {exc}") from exc

    if response.status_code != 200:
        raise NetworkError(f"Le serveur a répondu avec le code {response.status_code} ({url}).")

    try:
        payload = response.json()
    except ValueError as exc:
        raise DataError(f"La réponse de {url} n'est pas un JSON valide.") from exc
    if not isinstance(payload, dict):
        raise DataError(f"La réponse de {url} n'est pas un objet JSON.")
    return payload


def _check_feed(payload: dict, name: str) -> dict:
    """Vérifie les clés `data` et `last_updated` d'un flux et renvoie `data`."""
    if not isinstance(payload.get("data"), dict):
        raise DataError(f"Flux {name} invalide : clé 'data' absente.")
    if not isinstance(payload.get("last_updated"), (int, float)):
        raise DataError(f"Flux {name} invalide : clé 'last_updated' absente ou incorrecte.")
    return payload["data"]


def _to_datetime(timestamp: float) -> datetime:
    """Convertit un timestamp Unix en datetime à l'heure de Paris."""
    return datetime.fromtimestamp(timestamp, tz=LOCAL_TZ)


def discover_feeds(manifest: dict, lang: str = "fr") -> dict[str, str]:
    """Extrait {nom du flux: url} du manifeste gbfs.json.

    Args:
        manifest: contenu du fichier gbfs.json.
        lang: langue souhaitée. Si elle est absente on prend la première disponible
            (V'Lille ne publie que "en").

    Returns:
        Un dictionnaire nom du flux -> url.
    """
    feeds_by_lang = manifest.get("data")
    if not isinstance(feeds_by_lang, dict) or not feeds_by_lang:
        raise DataError("Manifeste GBFS invalide : clé 'data' absente ou vide.")

    feed_list = feeds_by_lang.get(lang) or next(iter(feeds_by_lang.values()))
    try:
        return {item["name"]: item["url"] for item in feed_list["feeds"]}
    except (KeyError, TypeError) as exc:
        raise DataError("Manifeste GBFS invalide : liste 'feeds' incorrecte.") from exc


def _get_feed_url(cfg: NetworkConfig, name: str) -> str:
    """Télécharge le manifeste (seule URL qui vient de la config) et renvoie l'url du flux `name`."""
    feeds = discover_feeds(_fetch_json(cfg.gbfs_url))
    if name not in feeds:
        raise DataError(f"Le flux {name} est absent du manifeste GBFS.")
    return feeds[name]


def _parse_stations(payload: dict) -> list[Station]:
    """Construit la liste des Station à partir du contenu de station_information."""
    data = _check_feed(payload, "station_information")
    if not isinstance(data.get("stations"), list):
        raise DataError("Flux station_information invalide : 'data.stations' doit être une liste.")

    stations = []
    for item in data["stations"]:
        try:
            station = Station(
                station_id=str(item["station_id"]),
                name=item["name"],
                lat=float(item["lat"]),
                lon=float(item["lon"]),
                capacity=item.get("capacity"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            # Une station abîmée ne doit pas bloquer les autres
            logger.warning("Station ignorée (%r) : %s", item, exc)
            continue
        stations.append(station)

    if not stations:
        raise DataError("Flux station_information : aucune station valide.")
    return stations


def download_static_files(cfg: NetworkConfig) -> int:
    """Télécharge les 3 fichiers rares, les enregistre et renvoie le nombre de stations."""
    # On télécharge et on vérifie tout avant d'écrire : en cas de problème, le cache existant reste intact
    payloads = {}
    for name in STATIC_FEEDS:
        payloads[name] = _fetch_json(_get_feed_url(cfg, name))
        _check_feed(payloads[name], name)
    stations = _parse_stations(payloads["station_information"])

    try:
        cfg.network_dir.mkdir(parents=True, exist_ok=True)
        for name, payload in payloads.items():
            with open(cfg.network_dir / f"{name}.json", "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
    except OSError as exc:
        raise DataError(f"Impossible d'écrire dans {cfg.network_dir} : {exc}") from exc

    logger.info("%d stations enregistrées dans %s", len(stations), cfg.network_dir)
    return len(stations)


def load_cached_stations(cfg: NetworkConfig) -> list[Station]:
    """Lit station_information.json en cache (jamais le réseau)."""
    path = cfg.network_dir / "station_information.json"
    if not path.exists():
        raise DataError("Fichier station_information.json absent. Lancez `velo refresh`.")
    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, ValueError) as exc:
        raise DataError(f"Fichier {path} illisible : {exc}. Lancez `velo refresh`.") from exc
    if not isinstance(payload, dict):
        raise DataError(f"Fichier {path} invalide. Lancez `velo refresh`.")
    return _parse_stations(payload)


def _get_bool(item: dict, key: str) -> bool:
    """Lit un booléen dans un dictionnaire (ValueError si ce n'en est pas un)."""
    if not isinstance(item[key], bool):
        raise ValueError(f"{key} doit être un booléen")
    return item[key]


def fetch_live_status(cfg: NetworkConfig) -> StatusSnapshot:
    """Télécharge station_status et renvoie les états avec leur last_updated."""
    payload = _fetch_json(_get_feed_url(cfg, "station_status"))
    data = _check_feed(payload, "station_status")
    if not isinstance(data.get("stations"), list):
        raise DataError("Flux station_status invalide : 'data.stations' doit être une liste.")

    last_updated = _to_datetime(payload["last_updated"])
    statuses = []
    for item in data["stations"]:
        try:
            status = StationStatus(
                station_id=str(item["station_id"]),
                bikes=int(item["num_bikes_available"]),
                docks=int(item["num_docks_available"]),
                is_installed=_get_bool(item, "is_installed"),
                is_renting=_get_bool(item, "is_renting"),
                is_returning=_get_bool(item, "is_returning"),
                # last_reported peut manquer : on prend alors la date du flux
                last_reported=_to_datetime(item.get("last_reported") or payload["last_updated"]),
                timestamp=last_updated,
            )
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Etat de station ignoré (%r) : %s", item, exc)
            continue
        statuses.append(status)

    if not statuses:
        raise DataError("Flux station_status : aucun état de station valide.")
    return StatusSnapshot(last_updated=last_updated, statuses=statuses)


def static_data_age(cfg: NetworkConfig) -> timedelta | None:
    """Âge des fichiers rares (le plus ancien des trois), ou None s'ils n'existent pas encore."""
    paths = [cfg.network_dir / f"{name}.json" for name in STATIC_FEEDS]
    if not all(p.exists() for p in paths):
        return None
    oldest = min(p.stat().st_mtime for p in paths)
    return timedelta(seconds=time.time() - oldest)
