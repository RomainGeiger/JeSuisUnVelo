# tests/test_realtime.py
"""Tests de velo.realtime sur de petits jeux de données écrits à la main."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from velo.models import Station, StationStatus
from velo.realtime import (
    InvalidPatternError,
    compute_alerts,
    compute_network_summary,
    list_stations,
    search_stations,
    stale_static_files,
    strip_accents,
)

NOW = datetime(2026, 11, 26, 8, 0)


def make_status(
    station_id: str,
    bikes: int,
    docks: int,
    installed: bool = True,
    renting: bool = True,
    returning: bool = True,
) -> StationStatus:
    return StationStatus(
        station_id=station_id,
        bikes=bikes,
        docks=docks,
        is_installed=installed,
        is_renting=renting,
        is_returning=returning,
        last_reported=NOW,
    )


def make_station(station_id: str, name: str) -> Station:
    return Station(station_id=station_id, name=name, lat=50.6, lon=3.06)


@pytest.fixture
def statuses() -> list[StationStatus]:
    return [
        make_status("1", bikes=10, docks=10),  # normale
        make_status("2", bikes=0, docks=20),  # vide
        make_status("3", bikes=20, docks=0),  # pleine
        make_status("4", bikes=1, docks=19),  # presque vide
        make_status("5", bikes=0, docks=0, installed=False),  # hors service
        make_status("6", bikes=0, docks=15, renting=False),  # hors service ET 0 vélo
    ]


@pytest.fixture
def stations() -> list[Station]:
    return [
        make_station("43", "Gare Lille Flandres"),
        make_station("44", "Gare Lille Europe"),
        make_station("5", "Hôtel de Ville"),
        make_station("10", "Solférino"),
        make_station("2", "Place de la République"),
    ]


# --- résumé -----------------------------------------------------------------


def test_summary_counts(statuses: list[StationStatus]) -> None:
    summary = compute_network_summary(statuses)
    assert summary.in_service == 4
    assert summary.out_of_service == 2
    assert summary.total_stations == 6
    assert summary.empty == 1
    assert summary.full == 1
    assert summary.bikes == 31
    assert summary.docks == 49
    assert summary.fill_rate == pytest.approx(31 / 80 * 100)


def test_summary_ignores_out_of_service_in_bikes_and_empty() -> None:
    summary = compute_network_summary([make_status("1", 0, 0, installed=False)])
    assert summary.empty == 0
    assert summary.bikes == 0
    assert summary.fill_rate == 0.0  # pas de division par zéro


def test_summary_empty_network() -> None:
    summary = compute_network_summary([])
    assert summary.total_stations == 0
    assert summary.fill_rate == 0.0


# --- ancienneté des fichiers statiques --------------------------------------


def test_stale_static_files(tmp_path: Path) -> None:
    fresh = tmp_path / "fresh.json"
    old = tmp_path / "old.json"
    missing = tmp_path / "missing.json"
    fresh.write_text("{}", encoding="utf-8")
    old.write_text("{}", encoding="utf-8")
    ten_days_ago = (datetime.now() - timedelta(days=10)).timestamp()
    os.utime(old, (ten_days_ago, ten_days_ago))

    stale = stale_static_files([fresh, old, missing], max_age_days=7)

    assert stale == [old, missing]


# --- alertes ----------------------------------------------------------------


def test_alerts_categories(statuses: list[StationStatus]) -> None:
    alerts = compute_alerts(statuses, low_bikes=1, low_docks=0)
    assert [s.station_id for s in alerts.out_of_service] == ["5", "6"]
    assert [s.station_id for s in alerts.almost_empty] == ["2", "4"]
    assert [s.station_id for s in alerts.almost_full] == ["3"]


def test_out_of_service_station_never_listed_twice(
    statuses: list[StationStatus],
) -> None:
    # Seuils très larges : tout serait « presque vide » ou « presque pleine ».
    alerts = compute_alerts(statuses, low_bikes=100, low_docks=100)
    broken = {s.station_id for s in alerts.out_of_service}
    others = {s.station_id for s in alerts.almost_empty + alerts.almost_full}
    assert broken == {"5", "6"}
    assert broken.isdisjoint(others)

def test_alert_categories_are_exclusive() -> None:
    # 1 vélo et 1 place avec des seuils de 2 : presque vide ET presque pleine.
    statuses = [
        make_status("1", bikes=1, docks=1),
        make_status("2", bikes=5, docks=0),
        make_status("3", bikes=0, docks=0, installed=False),
    ]
    alerts = compute_alerts(statuses, low_bikes=2, low_docks=2)
    assert [s.station_id for s in alerts.almost_empty] == ["1"]  # priorité à « vide »
    assert [s.station_id for s in alerts.almost_full] == ["2"]
    assert [s.station_id for s in alerts.out_of_service] == ["3"]
    listed = [
        s.station_id
        for group in (alerts.out_of_service, alerts.almost_empty, alerts.almost_full)
        for s in group
    ]
    assert len(listed) == len(set(listed))  # aucune station en double


def test_alerts_none() -> None:
    alerts = compute_alerts([make_status("1", 10, 10)], low_bikes=2, low_docks=2)
    assert alerts.is_empty


def test_alerts_sorted_numerically() -> None:
    data = [make_status("10", 0, 5), make_status("9", 0, 5), make_status("100", 0, 5)]
    alerts = compute_alerts(data, low_bikes=0, low_docks=0)
    assert [s.station_id for s in alerts.almost_empty] == ["9", "10", "100"]


# --- recherche --------------------------------------------------------------


def test_strip_accents() -> None:
    assert strip_accents("Solférino Hôtel") == "Solferino Hotel"


def test_search_partial_and_case_insensitive(stations: list[Station]) -> None:
    result = search_stations(stations, "GARE")
    assert [s.station_id for s in result] == ["43", "44"]


def test_search_accent_insensitive_both_ways(stations: list[Station]) -> None:
    assert [s.station_id for s in search_stations(stations, "solferino")] == ["10"]
    assert [s.station_id for s in search_stations(stations, "Solférino")] == ["10"]
    assert [s.station_id for s in search_stations(stations, "hotel")] == ["5"]
    assert [s.station_id for s in search_stations(stations, "république")] == ["2"]


def test_search_regex(stations: list[Station]) -> None:
    result = search_stations(stations, r"^gare.*europe$")
    assert [s.station_id for s in result] == ["44"]
    result = search_stations(stations, r"flandres|europe")
    assert [s.station_id for s in result] == ["43", "44"]


def test_search_no_match(stations: list[Station]) -> None:
    assert search_stations(stations, "zzz") == []


def test_search_invalid_regex(stations: list[Station]) -> None:
    with pytest.raises(InvalidPatternError, match="invalide"):
        search_stations(stations, "gare(")


def test_list_stations_sorted_by_numeric_id(stations: list[Station]) -> None:
    ids = [s.station_id for s in list_stations(stations)]
    assert ids == ["2", "5", "10", "43", "44"]