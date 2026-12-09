"""Tableau de bord temps réel en terminal (`velo dashboard`)."""

import argparse
import time
from datetime import datetime

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.text import Text

from .config import DEFAUT, prepare, resolve_param
from .display import (
    format_datetime,
    render_alerts,
    render_favorites,
    render_status,
    render_warning,
)
from .errors import UserError, VeloError
from .favorites import build_favorite_rows, favorites_path, load_favorites
from .gbfs import fetch_live_status, load_cached_stations
from .models import NetworkConfig, Station, StationStatus, StatusSnapshot
from .realtime import compute_alerts, compute_network_summary


def build_dashboard_layout(
    cfg: NetworkConfig,
    stations: list[Station],
    favorites: list[str],
    snapshot: StatusSnapshot,
    baseline: dict[str, StationStatus],
    remaining_seconds: int,
    warning: str | None = None,
) -> Layout:
    """Assemble la mise en page Rich du tableau de bord."""
    summary = compute_network_summary(snapshot.statuses)
    fav_rows = build_favorite_rows(favorites, stations, snapshot.statuses)
    alerts = compute_alerts(
        snapshot.statuses, cfg.low_bikes_threshold, cfg.low_docks_threshold
    )
    names = {s.station_id: s.name for s in stations}

    header_text = Text.assemble(
        (f"{cfg.name}", "bold red"),
        f" · données du {format_datetime(snapshot.last_updated)} · ",
        (f"rafraîchissement dans {remaining_seconds} s", "cyan"),
        " (Ctrl+C pour quitter)",
    )
    if warning:
        header_content = Text.assemble(header_text, "\n", render_warning(warning))
        header_size = 4
    else:
        header_content = header_text
        header_size = 3

    layout = Layout()
    layout.split_column(
        Layout(Panel(header_content, title="Tableau de bord"), size=header_size),
        Layout(name="body"),
        Layout(
            Panel(
                render_alerts(cfg.name, snapshot.last_updated, alerts, names),
                title="Alertes",
            ),
            size=9,
        ),
    )
    layout["body"].split_row(
        Layout(
            Panel(
                render_status(cfg.name, snapshot.last_updated, summary),
                title="État global",
            )
        ),
        Layout(
            Panel(
                render_favorites(fav_rows, previous=baseline),
                title="Stations favorites",
            )
        ),
    )
    return layout


def run_dashboard(
    cfg: NetworkConfig,
    stations: list[Station],
    favorites: list[str],
    refresh: int,
    fetch_snapshot,
    sleep=None,
    max_cycles: int | None = None,
    console: Console | None = None,
) -> int:
    """Lance la boucle temps réel avec compte à rebours et tolérance aux pannes réseau."""
    if refresh < 60:
        raise UserError(
            f"Intervalle invalide ({refresh} s) : le minimum autorisé est 60 secondes."
        )
    if sleep is None:
        sleep = time.sleep

    out = console or Console()
    snapshot = fetch_snapshot()
    baseline = {s.station_id: s for s in snapshot.statuses}
    warning: str | None = None
    cycles = 0

    try:
        with Live(
            build_dashboard_layout(
                cfg, stations, favorites, snapshot, baseline, refresh, warning
            ),
            console=out,
            screen=out.is_terminal,
            refresh_per_second=4,
        ) as live:
            while max_cycles is None or cycles < max_cycles:
                for remaining in range(refresh, 0, -1):
                    live.update(
                        build_dashboard_layout(
                            cfg,
                            stations,
                            favorites,
                            snapshot,
                            baseline,
                            remaining,
                            warning,
                        )
                    )
                    sleep(1)
                try:
                    snapshot = fetch_snapshot()
                    warning = None
                except (VeloError, OSError) as exc:
                    now_str = datetime.now().strftime("%H:%M:%S")
                    warning = (
                        f"Erreur réseau à {now_str} ({exc}) : "
                        "dernières données valides conservées."
                    )
                cycles += 1
                live.update(
                    build_dashboard_layout(
                        cfg, stations, favorites, snapshot, baseline, refresh, warning
                    )
                )
    except KeyboardInterrupt:
        return 0

    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    """Gestionnaire CLI de `velo dashboard`."""
    cfg = prepare()
    refresh = resolve_param(
        args.refresh, cfg.dashboard_refresh_seconds, DEFAUT.dashboard_refresh_seconds
    )
    stations = load_cached_stations(cfg)
    favorites = load_favorites(favorites_path(cfg.network_dir))
    return run_dashboard(
        cfg=cfg,
        stations=stations,
        favorites=favorites,
        refresh=refresh,
        fetch_snapshot=lambda: fetch_live_status(cfg),
    )
