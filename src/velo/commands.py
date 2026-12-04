"""Gestionnaires des commandes init, refresh, status, station, favorites et alerts."""

from __future__ import annotations

import argparse
import logging
from datetime import datetime

from rich.console import Console

from . import config
from .display import (
    render_alerts,
    render_favorites,
    render_header,
    render_stale_warning,
    render_stations,
    render_status,
)
from .errors import NetworkError, UserError
from .favorites import (
    add_favorite,
    build_favorite_rows,
    favorites_path,
    load_favorites,
    remove_favorite,
)
from .gbfs import (
    download_static_files,
    fetch_live_status,
    load_cached_stations,
    static_file_paths,
)
from .logger import setup_logging
from .realtime import (
    compute_alerts,
    compute_network_summary,
    list_stations,
    search_stations,
    stale_static_files,
)

logger = logging.getLogger("velo.commands")


def _threshold(
    cli_value: int | None, cfg_value: int, default: int, option: str
) -> int:
    value = config.resolve_param(cli_value, cfg_value, default)
    if value < 0:
        raise UserError(f"{option} doit être un entier positif ou nul.")
    return value


def cmd_init(args: argparse.Namespace) -> int:
    """Initialise config.yaml, le dossier de données et les 3 fichiers statiques."""
    path = config.default_config_path()
    if path.exists() and not args.force:
        print(f"Configuration déjà existante (conservée) : {path}")
    else:
        config.write_default_config(path, force=args.force)
        print(f"Configuration créée : {path}")

    cfg = config.load_config(path)
    setup_logging(cfg.logging_level, cfg.data_folder / "velo.log")
    cfg.network_dir.mkdir(parents=True, exist_ok=True)
    print(f"Dossier de données créé : {cfg.data_folder}")

    try:
        nb_stations = download_static_files(cfg)
    except NetworkError as exc:
        logger.warning("Connexion à %s impossible : %s", cfg.name, exc)
        return 0
    print(f"Connexion à {cfg.name} : OK ({nb_stations} stations)")
    return 0


def cmd_refresh(args: argparse.Namespace) -> int:
    """Met à jour les 3 fichiers statiques du réseau."""
    cfg = config.prepare()
    nb_stations = download_static_files(cfg)
    date = datetime.now().strftime("%d/%m/%Y à %H:%M")
    print(f"Fichiers mis à jour le {date} : {nb_stations} stations enregistrées.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Affiche le résumé de l'état actuel du réseau."""
    cfg = config.prepare()
    console = Console()
    stale = stale_static_files(static_file_paths(cfg), cfg.refresh_max_age_days)
    snapshot = fetch_live_status(cfg)
    summary = compute_network_summary(snapshot.statuses)
    console.print(render_status(cfg.name, snapshot.last_updated, summary))
    if stale:
        console.print()
        console.print(render_stale_warning(cfg.refresh_max_age_days))
    return 0


def cmd_station(args: argparse.Namespace) -> int:
    """Recherche ou liste les stations du réseau."""
    cfg = config.prepare()
    stations = load_cached_stations(cfg)
    if args.station_action == "search":
        found = search_stations(stations, args.text)
    else:
        found = list_stations(stations)
    Console().print(render_stations(found))
    return 0


def cmd_favorites(args: argparse.Namespace) -> int:
    """Affiche, ajoute ou retire des stations favorites."""
    cfg = config.prepare()
    path = favorites_path(cfg.network_dir)
    console = Console()
    action = getattr(args, "fav_action", None) or "list"

    if action == "add":
        stations = load_cached_stations(cfg)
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
        console.print(render_favorites([]))
        return 0
    stations = load_cached_stations(cfg)
    snapshot = fetch_live_status(cfg)
    rows = build_favorite_rows(favorites, stations, snapshot.statuses)
    console.print(render_header(cfg.name, "données", snapshot.last_updated))
    console.print(render_favorites(rows))
    return 0


def cmd_alerts(args: argparse.Namespace) -> int:
    """Affiche les stations hors service, presque vides ou presque pleines."""
    cfg = config.prepare()
    low_bikes = _threshold(
        args.low_bikes,
        cfg.low_bikes_threshold,
        config.DEFAUT.low_bikes_threshold,
        "--low-bikes",
    )
    low_docks = _threshold(
        args.low_docks,
        cfg.low_docks_threshold,
        config.DEFAUT.low_docks_threshold,
        "--low-docks",
    )
    stations = load_cached_stations(cfg)
    snapshot = fetch_live_status(cfg)
    alerts = compute_alerts(snapshot.statuses, low_bikes, low_docks)
    names = {station.station_id: station.name for station in stations}
    Console().print(render_alerts(cfg.name, snapshot.last_updated, alerts, names))
    return 0
