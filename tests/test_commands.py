"""Tests de bout en bout des commandes status, station, favorites et alerts."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from velo import commands, gbfs
from velo.cli import build_parser, main
from velo.errors import NetworkError
from velo.models import NetworkConfig, Station, StationStatus, StatusSnapshot

NOW = datetime(2026, 11, 16, 12, 5).astimezone()

STATIONS = [
    Station("1", "Vauban", 50.63, 3.05),
    Station("2", "Gare Lille Flandres", 50.64, 3.07),
    Station("3", "Hôtel de Ville", 50.65, 3.06),
    Station("4", "Cormontaigne", 50.62, 3.04),
]
STATUSES = [
    StationStatus("1", 10, 10, True, True, True, NOW),
    StationStatus("2", 0, 40, True, True, True, NOW),
    StationStatus("3", 20, 0, True, True, True, NOW),
    StationStatus("4", 0, 0, False, True, True, NOW),
]


@pytest.fixture
def env_reseau(config_file: Path, tmp_path: Path, monkeypatch) -> NetworkConfig:
    """Prépare un config.yaml valide, les fichiers statiques et mocke les lectures GBFS."""
    data_dir = tmp_path / "data"
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        f'network:\n  gbfs_url: "https://exemple.test/gbfs.json"\n'
        f'data:\n  folder: "{data_dir.as_posix()}"\n',
        encoding="utf-8",
    )
    cfg = NetworkConfig(gbfs_url="https://exemple.test/gbfs.json", data_folder=data_dir)
    cfg.network_dir.mkdir(parents=True, exist_ok=True)
    for name in gbfs.STATIC_FEEDS:
        (cfg.network_dir / f"{name}.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(commands, "load_cached_stations", lambda _cfg: list(STATIONS))
    monkeypatch.setattr(
        commands,
        "fetch_live_status",
        lambda _cfg: StatusSnapshot(NOW, list(STATUSES)),
    )
    return cfg


def test_status_prints_summary(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "V'Lille - données du 16/11/2026 à 12:05" in out
    assert "3 / 4" in out
    assert "Avertissement" not in out
    assert (env_reseau.data_folder / "velo.log").exists()


def test_status_warns_when_static_files_are_old(
    env_reseau: NetworkConfig, capsys
) -> None:
    old = (datetime.now() - timedelta(days=30)).timestamp()
    target = env_reseau.network_dir / "station_information.json"
    os.utime(target, (old, old))
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Avertissement" in out
    assert "velo refresh" in out


def test_station_search(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["station", "search", "hotel"]) == 0
    out = capsys.readouterr().out
    assert "Hôtel de Ville" in out
    assert "Vauban" not in out


def test_station_search_no_result_is_not_an_error(
    env_reseau: NetworkConfig, capsys
) -> None:
    assert main(["station", "search", "zzz"]) == 0
    assert "Aucune station" in capsys.readouterr().out


def test_station_search_invalid_regex(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["station", "search", "gare("]) == 1
    captured = capsys.readouterr()
    assert "Erreur" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_station_list(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["station", "list"]) == 0
    out = capsys.readouterr().out
    for station in STATIONS:
        assert station.name in out


def test_favorites_without_subcommand_is_list() -> None:
    args = build_parser().parse_args(["favorites"])
    assert args.func is commands.cmd_favorites
    assert (getattr(args, "fav_action", None) or "list") == "list"


def test_favorites_empty_explains_and_needs_no_network(
    env_reseau: NetworkConfig, monkeypatch, capsys
) -> None:
    def forbidden(_cfg: NetworkConfig):
        raise AssertionError("aucun accès réseau attendu")

    monkeypatch.setattr(commands, "load_cached_stations", forbidden)
    monkeypatch.setattr(commands, "fetch_live_status", forbidden)
    assert main(["favorites"]) == 0
    assert "velo favorites add" in capsys.readouterr().out


def test_favorites_add_list_remove(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["favorites", "add", "2"]) == 0
    assert "Gare Lille Flandres" in capsys.readouterr().out

    assert main(["favorites"]) == 0
    out = capsys.readouterr().out
    assert "Gare Lille Flandres" in out
    assert "vide" in out

    assert main(["favorites", "remove", "2"]) == 0
    capsys.readouterr()
    assert main(["favorites"]) == 0
    assert "Aucun favori" in capsys.readouterr().out


def test_favorites_add_unknown_station(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["favorites", "add", "999"]) == 1
    assert "inconnue" in capsys.readouterr().err


def test_favorites_add_duplicate(env_reseau: NetworkConfig, capsys) -> None:
    main(["favorites", "add", "1"])
    capsys.readouterr()
    assert main(["favorites", "add", "1"]) == 1
    assert "déjà" in capsys.readouterr().err


def test_favorites_remove_absent(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["favorites", "remove", "1"]) == 1
    assert "n'est pas" in capsys.readouterr().err


def test_favorites_eleventh_is_refused(
    env_reseau: NetworkConfig, monkeypatch, capsys
) -> None:
    many = [Station(str(i), f"Station {i}", 50.6, 3.0) for i in range(1, 13)]
    monkeypatch.setattr(commands, "load_cached_stations", lambda _cfg: many)
    for i in range(1, 11):
        assert main(["favorites", "add", str(i)]) == 0
    capsys.readouterr()
    assert main(["favorites", "add", "11"]) == 1
    assert "pleine" in capsys.readouterr().err


def test_alerts_with_default_thresholds(env_reseau: NetworkConfig, capsys) -> None:
    assert main(["alerts"]) == 0
    out = capsys.readouterr().out
    assert "V'Lille - alertes du 16/11/2026 à 12:05" in out
    assert "Hors service (1)" in out
    assert "4 Cormontaigne" in out
    assert "2 Gare Lille Flandres (0)" in out
    assert "3 Hôtel de Ville (0 place)" in out


def test_alerts_cli_option_overrides_config(
    env_reseau: NetworkConfig, capsys
) -> None:
    main(["alerts"])
    assert "1 Vauban" not in capsys.readouterr().out
    main(["alerts", "--low-bikes", "10", "--low-docks", "10"])
    out = capsys.readouterr().out
    assert "1 Vauban (10)" in out


def test_alerts_negative_threshold_is_refused(
    env_reseau: NetworkConfig, capsys
) -> None:
    assert main(["alerts", "--low-bikes", "-1"]) == 1
    assert "--low-bikes" in capsys.readouterr().err


def test_network_error_gives_clear_message(
    env_reseau: NetworkConfig, monkeypatch, capsys
) -> None:
    def offline(_cfg: NetworkConfig) -> StatusSnapshot:
        raise NetworkError("Réseau indisponible (https://exemple.test)")

    monkeypatch.setattr(commands, "fetch_live_status", offline)
    assert main(["status"]) == 1
    err = capsys.readouterr().err
    assert "Réseau indisponible" in err
    assert "Traceback" not in err
