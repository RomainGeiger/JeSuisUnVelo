"""Gestion persistante des stations favorites (stockage JSON hors config.yaml)."""

import json
import logging
from pathlib import Path

from .errors import UserError
from .models import Station, StationStatus

logger = logging.getLogger("velo.favorites")

MAX_FAVORITES = 10
FAVORITES_FILENAME = "favorites.json"


class FavoritesError(UserError):
    """Erreur métier liée à la liste des stations favorites."""


def favorites_path(network_dir: Path) -> Path:
    """Chemin du fichier `favorites.json` du réseau."""
    return network_dir / FAVORITES_FILENAME


def load_favorites(path: Path) -> list[str]:
    """Charge la liste des identifiants favoris depuis `path`."""
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Lecture des favoris impossible (%s) : %s", path, exc)
        raise FavoritesError(
            f"Le fichier des favoris est illisible ({path}) : {exc}"
        ) from exc
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        logger.error("Format de favoris invalide dans %s", path)
        raise FavoritesError(
            f"Le fichier des favoris a un format invalide ({path}) : "
            "une liste d'identifiants est attendue."
        )
    uniques: list[str] = []
    for station_id in data:
        if station_id not in uniques:
            uniques.append(station_id)
    return uniques


def save_favorites(path: Path, favorites: list[str]) -> None:
    """Enregistre la liste des identifiants favoris dans `path`."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as file:
            json.dump(list(favorites), file, ensure_ascii=False, indent=2)
            file.write("\n")
    except OSError as exc:
        logger.error("Écriture des favoris impossible (%s) : %s", path, exc)
        raise FavoritesError(
            f"Impossible d'enregistrer les favoris ({path}) : {exc}"
        ) from exc


def add_favorite(
    path: Path, station_id: str, known_ids: set[str] | list[str]
) -> list[str]:
    """Ajoute une station aux favoris (limite fixée à 10)."""
    station_id = station_id.strip()
    if station_id not in known_ids:
        raise FavoritesError(
            f"Station inconnue : « {station_id} ». "
            "Utilise `velo station search <texte>` pour trouver son identifiant."
        )
    favorites = load_favorites(path)
    if station_id in favorites:
        raise FavoritesError(f"La station {station_id} est déjà dans les favoris.")
    if len(favorites) >= MAX_FAVORITES:
        raise FavoritesError(
            f"La liste est pleine ({MAX_FAVORITES} favoris maximum). "
            "Retire un favori avec `velo favorites remove <id>` avant d'en ajouter."
        )
    favorites.append(station_id)
    save_favorites(path, favorites)
    logger.info("Favori ajouté : %s", station_id)
    return favorites


def remove_favorite(path: Path, station_id: str) -> list[str]:
    """Retire une station de la liste des favoris."""
    station_id = station_id.strip()
    favorites = load_favorites(path)
    if station_id not in favorites:
        raise FavoritesError(f"La station {station_id} n'est pas dans les favoris.")
    favorites.remove(station_id)
    save_favorites(path, favorites)
    logger.info("Favori retiré : %s", station_id)
    return favorites


class FavoriteRow:
    """Ligne associant un favori à son nom et à son état courant."""

    def __init__(self, station_id: str, name: str, status: StationStatus | None) -> None:
        self.station_id = station_id
        self.name = name
        self.status = status


def build_favorite_rows(
    favorites: list[str],
    stations: list[Station],
    statuses: list[StationStatus],
) -> list[FavoriteRow]:
    """Construit les lignes des favoris en conservant leur ordre d'enregistrement."""
    names = {station.station_id: station.name for station in stations}
    status_by_id = {status.station_id: status for status in statuses}
    return [
        FavoriteRow(
            station_id=station_id,
            name=names.get(station_id, f"Station {station_id}"),
            status=status_by_id.get(station_id),
        )
        for station_id in favorites
    ]
