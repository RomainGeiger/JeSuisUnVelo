"""Seul module qui connaît le format GBFS et qui accède au réseau."""

from __future__ import annotations

import json
import logging
from datetime import datetime

import requests

from .errors import DataError, NetworkError
from .models import NetworkConfig, Station, StationStatus, StatusSnapshot

logger = logging.getLogger("velo.gbfs")

# Les 3 fichiers qui changent rarement : chacun est enregistré dans <dossier du réseau>/<nom>.json
STATIC_FEEDS = ["system_information", "station_information", "vehicle_types"]


def _fetch_json(url: str) -> dict:
    """Télécharge `url` et renvoie le JSON.

    Raises:
        NetworkError: serveur injoignable ou code HTTP différent de 200.
        DataError: la réponse n'est pas du JSON.
    """
    try:
        response = requests.get(url, timeout=10)
    except requests.exceptions.RequestException as exc:
        raise NetworkError(f"Réseau indisponible ({url}) : {exc}") from exc

    if response.status_code != 200:
        raise NetworkError(f"Le serveur a répondu avec le code {response.status_code} ({url}).")

    try:
        return response.json()
    except ValueError as exc:
        raise DataError(f"La réponse de {url} n'est pas du JSON.") from exc


def _check_feed(payload: dict, name: str) -> dict:
    """Vérifie qu'un flux contient `data` et `last_updated` (un nombre) et renvoie `data`."""
    if not isinstance(payload, dict) or "data" not in payload or "last_updated" not in payload:
        raise DataError(f"Flux {name} invalide : les clés 'data' et 'last_updated' sont attendues.")
    if not isinstance(payload["last_updated"], int):
        raise DataError(f"Flux {name} invalide : 'last_updated' doit être un entier.")
    return payload["data"]


def _to_datetime(timestamp: int) -> datetime:
    """Convertit un timestamp Unix en datetime avec le décalage horaire local."""
    return datetime.fromtimestamp(timestamp).astimezone()


def discover_feeds(manifest: dict, lang: str = "fr") -> dict[str, str]:
    """Extrait {nom du flux: url} du manifeste gbfs.json.

    Args:
        manifest: contenu du fichier gbfs.json.
        lang: langue souhaitée. Si elle est absente, on prend la première disponible
            (V'Lille ne publie que "en").

    Returns:
        Un dictionnaire nom du flux -> url.
    """
    feeds_by_lang = _check_feed(manifest, "gbfs")
    try:
        feed_list = feeds_by_lang.get(lang) or next(iter(feeds_by_lang.values()))
        return {item["name"]: item["url"] for item in feed_list["feeds"]}
    except (KeyError, TypeError, StopIteration) as exc:
        raise DataError("Manifeste GBFS invalide : liste des flux introuvable.") from exc


def _get_feed_urls(cfg: NetworkConfig) -> dict[str, str]:
    """Télécharge le manifeste (seule URL qui vient de la config) et renvoie les URLs des flux."""
    return discover_feeds(_fetch_json(cfg.gbfs_url))


def _parse_stations(payload: dict) -> list[Station]:
    """Construit la liste des Station à partir du contenu de station_information."""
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
        raise DataError(f"Flux station_information invalide : {exc!r} manquant ou incorrect.") from exc


def download_static_files(cfg: NetworkConfig) -> int:
    """Télécharge les 3 fichiers rares, les enregistre et renvoie le nombre de stations."""
    urls = _get_feed_urls(cfg)

    # On télécharge et on vérifie tout avant d'écrire, pour ne pas abîmer les anciens fichiers
    payloads = {}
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
    """Lit station_information.json enregistré sur le disque (pas de requête réseau)."""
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
    """Télécharge station_status et renvoie les états des stations avec leur last_updated."""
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
                is_installed=item["is_installed"],
                is_renting=item["is_renting"],
                is_returning=item["is_returning"],
                # last_reported peut manquer : on prend alors la date du flux
                last_reported=_to_datetime(item.get("last_reported") or payload["last_updated"]),
                timestamp=last_updated,
            )
            for item in data["stations"]
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise DataError(f"Flux station_status invalide : {exc!r} manquant ou incorrect.") from exc

    return StatusSnapshot(last_updated=last_updated, statuses=statuses)
