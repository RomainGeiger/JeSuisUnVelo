# src/velo/commands.py
"""Gestionnaires des commandes status, station, favorites et alerts.

Ce module relie la CLI aux calculs (`realtime`, `favorites`) et à l'affichage
(`display`). Il ne connaît ni la lecture de `config.yaml` ni le téléchargement
GBFS : ces deux services sont regroupés dans un `Backend`, que les autres
membres de l'équipe fournissent (voir `default_backend`). Les tests passent
un faux `Backend`, donc aucun accès réseau n'est nécessaire.
"""

from __future__ import annotations

import argparse
import functools
import importlib
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

from .display import (
    render_alerts,
    render_favorites,
    render_header,
    render_stale_warning,
    render_stations,
    render_status,
)
from .errors import ConfigError, DataError, NetworkError
from .favorites import (
    FavoritesError,
    add_favorite,
    build_favorite_rows,
    favorites_path,
    load_favorites,
    remove_favorite,
)
from .models import NetworkConfig, Station, StatusSnapshot
from .realtime import (
    InvalidPatternError,
    compute_alerts,
    compute_network_summary,
    list_stations,
    search_stations,
    stale_static_files,
)

logger = logging.getLogger(__name__)


class CommandError(Exception):
    """Erreur d'utilisation (argument invalide) : message destiné à l'utilisateur."""


class BackendUnavailableError(CommandError):
    """Les modules de configuration ou de lecture GBFS ne sont pas disponibles."""


@dataclass(frozen=True)
class Backend:
    """Services fournis par les autres modules du projet.

    - `load_config()` : lit `config.yaml` et retourne un `NetworkConfig`.
    - `load_stations(config)` : lit `station_information.json` (fichier local
      créé par `velo refresh`) et retourne la liste des `Station`.
    - `fetch_snapshot(config)` : télécharge `station_status` et retourne un
      `StatusSnapshot` (date du flux et états des stations).
    - `static_files(config)` : chemins des fichiers statiques locaux dont on
      vérifie l'ancienneté.
    """

    load_config: Callable[[], NetworkConfig]
    load_stations: Callable[[NetworkConfig], list[Station]]
    fetch_snapshot: Callable[[NetworkConfig], StatusSnapshot]
    static_files: Callable[[NetworkConfig], list[Path]]


def default_backend() -> Backend:
    """Construit le `Backend` à partir de `velo.config` et `velo.gbfs`.

    Les modules sont importés ici, au moment de l'exécution d'une commande, pour
    qu'un problème d'installation (par exemple `requests` absent) donne un message
    clair au lieu de bloquer tout l'outil.
    """
    try:
        config_module = importlib.import_module(".config", package=__package__)
        gbfs_module = importlib.import_module(".gbfs", package=__package__)
    except ImportError as exc:
        raise BackendUnavailableError(
            f"La configuration ou la lecture GBFS est indisponible ({exc})."
        ) from exc

    def load_config() -> NetworkConfig:
        return config_module.load_config(config_module.default_config_path())

    def static_files(config: NetworkConfig) -> list[Path]:
        return [
            config.network_dir / f"{name}.json" for name in gbfs_module.STATIC_FEEDS
        ]

    return Backend(
        load_config=load_config,
        load_stations=gbfs_module.load_cached_stations,
        fetch_snapshot=gbfs_module.fetch_live_status,
        static_files=static_files,
    )


_USER_ERRORS = (
    CommandError,
    FavoritesError,
    InvalidPatternError,
    ConfigError,
    DataError,
    NetworkError,
)

Handler = Callable[[argparse.Namespace, Backend], int]


def _guarded(handler: Handler) -> Callable[..., int]:
    """Transforme les erreurs attendues en message clair et code de sortie 1."""

    @functools.wraps(handler)
    def wrapper(args: argparse.Namespace, backend: Backend | None = None) -> int:
        try:
            return handler(args, backend or default_backend())
        except _USER_ERRORS as exc:
            logger.debug("Erreur utilisateur : %s", exc)
            print(f"Erreur : {exc}", file=sys.stderr)
            return 1

    return wrapper


def _threshold(cli_value: int | None, config_value: int, option: str) -> int:
    """Applique la priorité option CLI > config.yaml > défaut du code."""
    value = config_value if cli_value is None else cli_value
    if value < 0:
        raise CommandError(f"{option} doit être un entier positif ou nul.")
    return value


@_guarded
def cmd_status(args: argparse.Namespace, backend: Backend) -> int:
    """velo status : résumé de l'état du réseau."""
    config = backend.load_config()
    console = Console()
    stale = stale_static_files(
        backend.static_files(config), config.refresh_max_age_days
    )
    snapshot = backend.fetch_snapshot(config)
    summary = compute_network_summary(snapshot.statuses)
    console.print(render_status(config.name, snapshot.last_updated, summary))
    if stale:
        console.print()
        console.print(render_stale_warning(config.refresh_max_age_days))
    return 0


@_guarded
def cmd_station(args: argparse.Namespace, backend: Backend) -> int:
    """velo station search <texte> | list."""
    config = backend.load_config()
    stations = backend.load_stations(config)
    if args.station_action == "search":
        found = search_stations(stations, args.text)
    else:
        found = list_stations(stations)
    Console().print(render_stations(found))
    return 0


@_guarded
def cmd_favorites(args: argparse.Namespace, backend: Backend) -> int:
    """velo favorites [add <id> | remove <id>]."""
    config = backend.load_config()
    path = favorites_path(config.network_dir)
    console = Console()
    action = getattr(args, "fav_action", None) or "list"

    if action == "add":
        stations = backend.load_stations(config)
        known = {station.station_id: station.name for station in stations}
        add_favorite(path, args.station_id, known.keys())
        station_id = args.station_id.strip()
        console.print(
            f"Station {station_id} ({known[station_id]}) ajoutée aux favoris.",
            markup=False,
            highlight=False,
        )
        return 0

    if action == "remove":
        remove_favorite(path, args.station_id)
        console.print(
            f"Station {args.station_id.strip()} retirée des favoris.",
            markup=False,
            highlight=False,
        )
        return 0

    favorites = load_favorites(path)
    if not favorites:
        # Inutile d'interroger le réseau pour afficher le message d'aide.
        console.print(render_favorites([]))
        return 0
    stations = backend.load_stations(config)
    snapshot = backend.fetch_snapshot(config)
    rows = build_favorite_rows(favorites, stations, snapshot.statuses)
    console.print(render_header(config.name, "données", snapshot.last_updated))
    console.print(render_favorites(rows))
    return 0


@_guarded
def cmd_alerts(args: argparse.Namespace, backend: Backend) -> int:
    """velo alerts [--low-bikes N] [--low-docks N]."""
    config = backend.load_config()
    low_bikes = _threshold(args.low_bikes, config.low_bikes_threshold, "--low-bikes")
    low_docks = _threshold(args.low_docks, config.low_docks_threshold, "--low-docks")
    stations = backend.load_stations(config)
    snapshot = backend.fetch_snapshot(config)
    alerts = compute_alerts(snapshot.statuses, low_bikes, low_docks)
    names = {station.station_id: station.name for station in stations}
    Console().print(render_alerts(config.name, snapshot.last_updated, alerts, names))
    return 0