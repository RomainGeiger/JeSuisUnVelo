# tests/test_display.py
"""Tests de velo.display : on capture le texte affiché par Rich."""

from __future__ import annotations

from datetime import datetime

from rich.console import Console, RenderableType

from velo.display import (
    render_alerts,
    render_favorites,
    render_stale_warning,
    render_stations,
    render_status,
)
from velo.favorites import FavoriteRow
from velo.models import Station, StationStatus
from velo.realtime import Alerts, NetworkSummary, compute_alerts

NOW = datetime(2026, 11, 16, 12, 5)


def to_text(renderable: RenderableType, width: int = 120) -> str:
    console = Console(record=True, width=width, color_system=None)
    console.print(renderable)
    return console.export_text()


def make_status(
    station_id: str, bikes: int, docks: int, installed: bool = True
) -> StationStatus:
    return StationStatus(station_id, bikes, docks, installed, True, True, NOW)


def test_render_status_shows_all_figures() -> None:
    summary = NetworkSummary(
        in_service=285, out_of_service=4, empty=23, full=9, bikes=1284, docks=2917
    )
    text = to_text(render_status("V'Lille", NOW, summary))
    assert "V'Lille - données du 16/11/2026 à 12:05" in text
    assert "285 / 289" in text
    assert "hors service 4" in text
    assert "vides 23" in text
    assert "pleines 9" in text
    assert "1284" in text
    assert "2917" in text
    assert "31 %" in text


def test_render_stations_table_and_empty() -> None:
    stations = [Station("43", "Gare Lille Flandres", 50.6, 3.07)]
    text = to_text(render_stations(stations))
    assert "43" in text
    assert "Gare Lille Flandres" in text
    assert "Aucune station" in to_text(render_stations([]))


def test_render_favorites_empty_explains_how_to_add() -> None:
    text = to_text(render_favorites([]))
    assert "velo favorites add" in text
    assert "velo station search" in text


def test_render_favorites_states() -> None:
    rows = [
        FavoriteRow("42", "Vauban", make_status("42", 3, 17)),
        FavoriteRow("43", "Gare Lille Flandres", make_status("43", 0, 40)),
        FavoriteRow("44", "Rihour", make_status("44", 20, 0)),
        FavoriteRow("45", "Cormontaigne", make_status("45", 5, 5, installed=False)),
        FavoriteRow("46", "Inconnue", None),
    ]
    text = to_text(render_favorites(rows))
    assert "vide" in text
    assert "pleine" in text
    assert "hors service" in text
    assert "indisponible" in text
    assert "Vauban" in text


def test_render_favorites_shows_evolution() -> None:
    rows = [FavoriteRow("42", "Vauban", make_status("42", 5, 15))]
    previous = {"42": make_status("42", 3, 17)}
    text = to_text(render_favorites(rows, previous))
    assert "(+2)" in text
    assert "(-2)" in text


def test_render_favorites_no_evolution_when_unchanged() -> None:
    rows = [FavoriteRow("42", "Vauban", make_status("42", 3, 17))]
    text = to_text(render_favorites(rows, {"42": make_status("42", 3, 17)}))
    assert "(+" not in text
    assert "(-" not in text


def test_render_alerts_categories() -> None:
    statuses = [
        make_status("27", 0, 0, installed=False),
        make_status("43", 0, 40),
        make_status("18", 20, 0),
        make_status("61", 1, 30),
    ]
    names = {"27": "Cormontaigne", "43": "Gare Lille Flandres", "18": "Rihour"}
    alerts = compute_alerts(statuses, low_bikes=1, low_docks=0)
    text = to_text(render_alerts("V'Lille", NOW, alerts, names))
    assert "V'Lille - alertes du 16/11/2026 à 12:05" in text
    assert "Hors service (1)" in text
    assert "27 Cormontaigne" in text
    assert "Vide ou presque (2)" in text
    assert "43 Gare Lille Flandres (0)" in text
    assert "61 (1)" in text  # nom inconnu : seulement l'identifiant
    assert "Pleine ou presque (1)" in text
    assert "18 Rihour (0 place)" in text


def test_render_alerts_none() -> None:
    text = to_text(render_alerts("V'Lille", NOW, Alerts(), {}))
    assert "Aucune alerte" in text


def test_station_name_with_brackets_does_not_break_display() -> None:
    names = {"1": "Gare [rouge] [/bold]"}
    alerts = compute_alerts([make_status("1", 0, 10)], low_bikes=0, low_docks=0)
    text = to_text(render_alerts("V'Lille", NOW, alerts, names))
    assert "Gare [rouge] [/bold]" in text


def test_render_stale_warning_mentions_refresh() -> None:
    text = to_text(render_stale_warning(7))
    assert "Avertissement" in text
    assert "7 jours" in text
    assert "velo refresh" in text