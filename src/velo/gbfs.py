"""Client GBFS isolé : découverte dynamique des flux et lecture des données."""

import json
import logging
from datetime import datetime
from pathlib import Path

import requests

from .errors import DataError, NetworkError
from .models import NetworkConfig, Station, StationStatus, StatusSnapshot

logger = logging.getLogger("velo.gbfs")

STATIC_FEEDS = ("system_information", "station_information", "vehicle_types")


def static_file_paths(cfg: NetworkConfig) -> list[Path]:
    """Chemins locaux des trois fichiers statiques d'un réseau."""
    return [cfg.network_dir / f"{name}.json" for name in STATIC_FEEDS]


def _fetch_json(url: str) -> dict:
    """Télécharge une URL et retourne son contenu JSON décodé."""
    try:
        response = requests.get(url, timeout=10)
    except requests.exceptions.RequestException as exc:
        raise NetworkError(f"Réseau indisponible ({url}) : {exc}") from exc

    if response.status_code != 200:
        raise NetworkError(
            f"Le serveur a répondu avec le code {response.status_code} ({url})."
        )

    try:
        return response.json()
    except ValueError as exc:
        raise DataError(f"La réponse de {url} n'est pas du JSON.") from exc


def _check_feed(payload: dict, name: str) -> dict:
    """Vérifie la présence de `data` et `last_updated` dans un flux GBFS."""
    if not isinstance(payload, dict) or "data" not in payload or "last_updated" not in payload:
        raise DataError(
            f"Flux {name} invalide : les clés 'data' et 'last_updated' sont attendues."
        )
    if not isinstance(payload["last_updated"], int):
        raise DataError(f"Flux {name} invalide : 'last_updated' doit être un entier.")
    return payload["data"]


def _to_datetime(timestamp: int) -> datetime:
    """Convertit un timestamp Unix en datetime locale avec décalage horaire."""
    return datetime.fromtimestamp(timestamp).astimezone()


def discover_feeds(manifest: dict, lang: str = "fr") -> dict[str, str]:
    """Extrait le dictionnaire `{nom_du_flux: url}` depuis `gbfs.json`."""
    feeds_by_lang = _check_feed(manifest, "gbfs")
    error_message = "Manifeste GBFS invalide : liste des flux introuvable."
    if not isinstance(feeds_by_lang, dict) or not feeds_by_lang:
        raise DataError(error_message)

    feed_list = feeds_by_lang.get(lang)
    if not feed_list:
        feed_list = list(feeds_by_lang.values())[0]
    try:
        return {item["name"]: item["url"] for item in feed_list["feeds"]}
    except (KeyError, TypeError) as exc:
        raise DataError(error_message) from exc


def _get_feed_urls(cfg: NetworkConfig) -> dict[str, str]:
    return discover_feeds(_fetch_json(cfg.gbfs_url))


def _parse_stations(payload: dict) -> list[Station]:
    data = _check_feed(payload, "station_information")
    try:
        return [
            Station(
                station_id=str(item["station_id"]),
                name=item["name"],
                lat=float(item["lat"]),
                lon=float(item["lon"]),
                capacity=item.get("capacity"),
            )
            for item in data["stations"]
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise DataError(
            f"Flux station_information invalide : {exc} manquant ou incorrect."
        ) from exc


def download_static_files(cfg: NetworkConfig) -> int:
    """Télécharge et valide les 3 fichiers statiques avant de les écrire sur disque."""
    urls = _get_feed_urls(cfg)

    payloads: dict[str, dict] = {}
    for name in STATIC_FEEDS:
        if name not in urls:
            raise DataError(f"Le flux {name} est absent du manifeste GBFS.")
        payloads[name] = _fetch_json(urls[name])
        _check_feed(payloads[name], name)
    stations = _parse_stations(payloads["station_information"])

    cfg.network_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in payloads.items():
        with open(cfg.network_dir / f"{name}.json", "w", encoding="utf-8") as f:
            json.dump(payload, f)

    logger.info("%d stations enregistrées dans %s", len(stations), cfg.network_dir)
    return len(stations)


def load_cached_stations(cfg: NetworkConfig) -> list[Station]:
    """Charge la liste des stations depuis `station_information.json` en local."""
    path = cfg.network_dir / "station_information.json"
    if not path.exists():
        raise DataError("Fichier station_information.json absent. Lancez `velo refresh`.")
    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
    except ValueError as exc:
        raise DataError(f"Fichier {path} illisible. Lancez `velo refresh`.") from exc
    return _parse_stations(payload)


def fetch_live_status(cfg: NetworkConfig) -> StatusSnapshot:
    """Télécharge `station_status` en direct et retourne un `StatusSnapshot`."""
    urls = _get_feed_urls(cfg)
    if "station_status" not in urls:
        raise DataError("Le flux station_status est absent du manifeste GBFS.")
    payload = _fetch_json(urls["station_status"])
    data = _check_feed(payload, "station_status")

    last_updated = _to_datetime(payload["last_updated"])
    try:
        statuses = [
            StationStatus(
                station_id=str(item["station_id"]),
                bikes=int(item["num_bikes_available"]),
                docks=int(item["num_docks_available"]),
                is_installed=bool(item["is_installed"]),
                is_renting=bool(item["is_renting"]),
                is_returning=bool(item["is_returning"]),
                last_reported=_to_datetime(
                    item.get("last_reported") or payload["last_updated"]
                ),
                timestamp=last_updated,
            )
            for item in data["stations"]
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise DataError(
            f"Flux station_status invalide : {exc} manquant ou incorrect."
        ) from exc

    return StatusSnapshot(last_updated=last_updated, statuses=statuses)
