# tests/test_commands.py
"""Tests des commandes status, station, favorites et alerts (faux Backend)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from velo import commands
from velo.cli import build_parser
from velo.commands import Backend
from velo.errors import NetworkError
from velo.models import NetworkConfig, Station, StationStatus, StatusSnapshot

NOW = datetime(2026, 11, 16, 12, 5)


def make_status(
    station_id: str, bikes: int, docks: int, installed: bool = True
) -> StationStatus:
    return StationStatus(station_id, bikes, docks, installed, True, True, NOW)


STATIONS = [
    Station("1", "Vauban", 50.63, 3.05),
    Station("2", "Gare Lille Flandres", 50.64, 3.07),
    Station("3", "Hôtel de Ville", 50.65, 3.06),
    Station("4", "Cormontaigne", 50.62, 3.04),
]
STATUSES = [
    make_status("1", 10, 10),
    make_status("2", 0, 40),
    make_status("3", 20, 0),
    make_status("4", 0, 0, installed=False),
]


@pytest.fixture
def config(tmp_path: Path) -> NetworkConfig:
    return NetworkConfig(data_folder=tmp_path)


@pytest.fixture
def static_file(config: NetworkConfig) -> Path:
    path = config.network_dir / "station_information.json"
    path.parent.mkdir(parents=True)
    path.write_text("{}", encoding="utf-8")
    return path


@pytest.fixture
def backend(config: NetworkConfig, static_file: Path) -> Backend:
    return Backend(
        load_config=lambda: config,
        load_stations=lambda _config: list(STATIONS),
        fetch_snapshot=lambda _config: StatusSnapshot(NOW, list(STATUSES)),
        static_files=lambda _config: [static_file],
    )


def run(argv: list[str], backend: Backend) -> int:
    """Analyse la ligne de commande avec le vrai parser puis appelle le handler."""
    args = build_parser().parse_args(argv)
    return args.func(args, backend)


# --- status -----------------------------------------------------------------


def test_status_prints_summary(backend: Backend, capsys) -> None:
    assert run(["status"], backend) == 0
    out = capsys.readouterr().out
    assert "V'Lille - données du 16/11/2026 à 12:05" in out
    assert "3 / 4" in out  # en service / total
    assert "Avertissement" not in out


def test_status_warns_when_static_files_are_old(
    backend: Backend, static_file: Path, capsys
) -> None:
    old = (datetime.now() - timedelta(days=30)).timestamp()
    os.utime(static_file, (old, old))
    assert run(["status"], backend) == 0
    out = capsys.readouterr().out
    assert "Avertissement" in out
    assert "velo refresh" in out


# --- station ----------------------------------------------------------------


def test_station_search(backend: Backend, capsys) -> None:
    assert run(["station", "search", "hotel"], backend) == 0
    out = capsys.readouterr().out
    assert "Hôtel de Ville" in out
    assert "Vauban" not in out


def test_station_search_no_result_is_not_an_error(backend: Backend, capsys) -> None:
    assert run(["station", "search", "zzz"], backend) == 0
    assert "Aucune station" in capsys.readouterr().out


def test_station_search_invalid_regex(backend: Backend, capsys) -> None:
    assert run(["station", "search", "gare("], backend) == 1
    captured = capsys.readouterr()
    assert "Erreur" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_station_list(backend: Backend, capsys) -> None:
    assert run(["station", "list"], backend) == 0
    out = capsys.readouterr().out
    for station in STATIONS:
        assert station.name in out


# --- favorites --------------------------------------------------------------


def test_favorites_without_subcommand_is_list(backend: Backend) -> None:
    args = build_parser().parse_args(["favorites"])
    assert args.func is commands.cmd_favorites
    assert (getattr(args, "fav_action", None) or "list") == "list"


def test_favorites_empty_explains_and_needs_no_network(
    config: NetworkConfig, capsys
) -> None:
    def forbidden(_config: NetworkConfig):
        raise AssertionError("aucun accès réseau attendu")

    offline = Backend(
        load_config=lambda: config,
        load_stations=forbidden,
        fetch_snapshot=forbidden,
        static_files=lambda _config: [],
    )
    assert run(["favorites"], offline) == 0
    assert "velo favorites add" in capsys.readouterr().out


def test_favorites_add_list_remove(backend: Backend, capsys) -> None:
    assert run(["favorites", "add", "2"], backend) == 0
    assert "Gare Lille Flandres" in capsys.readouterr().out

    assert run(["favorites"], backend) == 0
    out = capsys.readouterr().out
    assert "Gare Lille Flandres" in out
    assert "vide" in out

    assert run(["favorites", "remove", "2"], backend) == 0
    capsys.readouterr()
    assert run(["favorites"], backend) == 0
    assert "Aucun favori" in capsys.readouterr().out


def test_favorites_add_unknown_station(backend: Backend, capsys) -> None:
    assert run(["favorites", "add", "999"], backend) == 1
    assert "inconnue" in capsys.readouterr().err


def test_favorites_add_duplicate(backend: Backend, capsys) -> None:
    run(["favorites", "add", "1"], backend)
    capsys.readouterr()
    assert run(["favorites", "add", "1"], backend) == 1
    assert "déjà" in capsys.readouterr().err


def test_favorites_remove_absent(backend: Backend, capsys) -> None:
    assert run(["favorites", "remove", "1"], backend) == 1
    assert "n'est pas" in capsys.readouterr().err


def test_favorites_eleventh_is_refused(
    config: NetworkConfig, static_file: Path, capsys
) -> None:
    many = [Station(str(i), f"Station {i}", 50.6, 3.0) for i in range(1, 13)]
    big = Backend(
        load_config=lambda: config,
        load_stations=lambda _config: many,
        fetch_snapshot=lambda _config: StatusSnapshot(NOW, []),
        static_files=lambda _config: [static_file],
    )
    for i in range(1, 11):
        assert run(["favorites", "add", str(i)], big) == 0
    capsys.readouterr()
    assert run(["favorites", "add", "11"], big) == 1
    assert "pleine" in capsys.readouterr().err


# --- alerts -----------------------------------------------------------------


def test_alerts_with_default_thresholds(backend: Backend, capsys) -> None:
    assert run(["alerts"], backend) == 0
    out = capsys.readouterr().out
    assert "V'Lille - alertes du 16/11/2026 à 12:05" in out
    assert "Hors service (1)" in out
    assert "4 Cormontaigne" in out
    assert "2 Gare Lille Flandres (0)" in out
    assert "3 Hôtel de Ville (0 place)" in out


def test_alerts_cli_option_overrides_config(backend: Backend, capsys) -> None:
    # Seuil par défaut = 2 : la station 1 (10 vélos) n'est pas signalée.
    run(["alerts"], backend)
    assert "1 Vauban" not in capsys.readouterr().out
    # Avec --low-bikes 10, elle devient « presque vide ».
    run(["alerts", "--low-bikes", "10", "--low-docks", "10"], backend)
    out = capsys.readouterr().out
    assert "1 Vauban (10)" in out


def test_alerts_negative_threshold_is_refused(backend: Backend, capsys) -> None:
    assert run(["alerts", "--low-bikes", "-1"], backend) == 1
    assert "--low-bikes" in capsys.readouterr().err


# --- services indisponibles -------------------------------------------------


def test_missing_backend_gives_clear_error(monkeypatch, capsys) -> None:
    def unavailable() -> Backend:
        raise commands.BackendUnavailableError("module absent")

    monkeypatch.setattr(commands, "default_backend", unavailable)
    args = build_parser().parse_args(["status"])
    assert args.func(args) == 1
    assert "module absent" in capsys.readouterr().err


def test_network_error_gives_clear_message(
    config: NetworkConfig, static_file: Path, capsys
) -> None:
    def offline(_config: NetworkConfig) -> StatusSnapshot:
        raise NetworkError("Réseau indisponible (https://exemple.test)")

    broken = Backend(
        load_config=lambda: config,
        load_stations=lambda _config: list(STATIONS),
        fetch_snapshot=offline,
        static_files=lambda _config: [static_file],
    )
    assert run(["status"], broken) == 1
    err = capsys.readouterr().err
    assert "Réseau indisponible" in err
    assert "Traceback" not in err