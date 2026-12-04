# src/velo/favorites.py
"""Gestion des stations favorites : stockage JSON et règles métier.

Les favoris sont enregistrés dans un fichier géré par l'outil (jamais dans
`config.yaml`). Ce module ne fait aucun affichage : `display.py` s'appuie sur
`build_favorite_rows` pour présenter les favoris.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

from .models import Station, StationStatus

logger = logging.getLogger(__name__)

MAX_FAVORITES = 10
FAVORITES_FILENAME = "favorites.json"


class FavoritesError(ValueError):
    """Erreur de gestion des favoris (message destiné à l'utilisateur)."""


def favorites_path(network_dir: Path) -> Path:
    """Retourne le chemin du fichier des favoris d'un réseau."""
    return network_dir / FAVORITES_FILENAME


def load_favorites(path: Path) -> list[str]:
    """Lit la liste des identifiants favoris (liste vide si le fichier n'existe pas).

    Raises:
        FavoritesError: si le fichier existe mais son contenu est invalide.
    """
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
    # Supprime les doublons éventuels en gardant l'ordre.
    return list(dict.fromkeys(data))


def save_favorites(path: Path, favorites: Iterable[str]) -> None:
    """Enregistre la liste des favoris (crée le dossier si besoin)."""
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
    path: Path, station_id: str, known_ids: Collection[str]
) -> list[str]:
    """Ajoute une station aux favoris et retourne la nouvelle liste.

    Raises:
        FavoritesError: identifiant inconnu, station déjà en favori, ou liste pleine.
    """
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
    """Retire une station des favoris et retourne la nouvelle liste.

    Raises:
        FavoritesError: si la station n'est pas dans les favoris.
    """
    station_id = station_id.strip()
    favorites = load_favorites(path)
    if station_id not in favorites:
        raise FavoritesError(f"La station {station_id} n'est pas dans les favoris.")
    favorites.remove(station_id)
    save_favorites(path, favorites)
    logger.info("Favori retiré : %s", station_id)
    return favorites


@dataclass(frozen=True)
class FavoriteRow:
    """Une ligne de `velo favorites` : une station favorite et son état actuel.

    `status` vaut None si la station n'apparaît pas dans les données temps réel.
    """

    station_id: str
    name: str
    status: StationStatus | None


def build_favorite_rows(
    favorites: Iterable[str],
    stations: Iterable[Station],
    statuses: Iterable[StationStatus],
) -> list[FavoriteRow]:
    """Associe chaque favori à son nom et à son état, dans l'ordre des favoris."""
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