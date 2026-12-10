"""Tests de velo.query et velo.dashboard."""

from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from velo.cli import main
from velo.dashboard import build_dashboard_layout, run_dashboard
from velo.errors import NetworkError, UserError
from velo.models import NetworkConfig, Station, StationStatus, StatusSnapshot
from velo.query import compute_metrics
from velo.storage import append_snapshot

TZ = timezone(timedelta(hours=1))


def make_status(
    station_id: str,
    bikes: int,
    docks: int,
    dt: datetime,
    in_service: bool = True,
) -> StationStatus:
    return StationStatus(
        station_id=station_id,
        bikes=bikes,
        docks=docks,
        is_installed=in_service,
        is_renting=in_service,
        is_returning=in_service,
        last_reported=dt,
        timestamp=dt,
    )


def write_test_config(config_file: Path, tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        'network:\n  gbfs_url: "https://exemple.test/gbfs.json"\n'
        f'data:\n  folder: "{data_dir.as_posix()}"\n',
        encoding="utf-8",
    )
    return data_dir / "vlille" / "history"


def test_compute_metrics_sur_donnees_connues() -> None:
    t0 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    rows = [
        make_status("1", 0, 10, t0, in_service=True),
        make_status("1", 4, 0, t0, in_service=True),
        make_status("1", 2, 8, t0, in_service=True),
        make_status("1", 0, 0, t0, in_service=False),
    ]
    res = compute_metrics(rows)
    assert res["count"] == 4
    assert res["avg_bikes"] == pytest.approx(1.5)
    assert res["avg_docks"] == pytest.approx(4.5)
    assert res["empty_rate"] == pytest.approx(25.0)
    assert res["full_rate"] == pytest.approx(25.0)


def test_query_avertissement_interruption_et_compte_exact(
    config_file: Path, tmp_path: Path, capsys
) -> None:
    history_dir = write_test_config(config_file, tmp_path)
    t1 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    t2 = datetime(2026, 11, 18, 8, 2, 0, tzinfo=TZ)
    t3 = datetime(2026, 11, 18, 10, 0, 0, tzinfo=TZ)

    for dt, bikes in ((t1, 2), (t2, 4), (t3, 6)):
        append_snapshot(history_dir, dt, [make_status("1", bikes, 10 - bikes, dt)])

    code = main(["query", "--metric", "avg_bikes", "empty_rate", "--date", "2026-11-18"])
    assert code == 0
    out = capsys.readouterr().out
    assert "3 relevé(s) utilisé(s)" in out
    assert "interruption" in out.lower()
    assert "4.00" in out


def test_query_sans_interruption_pas_davertissement(
    config_file: Path, tmp_path: Path, capsys
) -> None:
    history_dir = write_test_config(config_file, tmp_path)
    t1 = datetime(2026, 11, 18, 7, 30, 0, tzinfo=TZ)
    t2 = datetime(2026, 11, 18, 7, 32, 0, tzinfo=TZ)
    for dt in (t1, t2):
        append_snapshot(history_dir, dt, [make_status("1", 5, 5, dt)])

    assert main(["query", "--metric", "avg_bikes", "--hours", "7-9"]) == 0
    out = capsys.readouterr().out
    assert "2 relevé(s) utilisé(s)" in out
    assert "interruption" not in out.lower()


@pytest.mark.parametrize(
    ("start", "end", "count", "average"),
    [
        ("2026-11-18 08:30", "2026-11-18 09:30", 2, "4.00"),
        ("2026-11-18T08:30", "2026-11-18T09:30", 2, "4.00"),
        ("2026-11-18", "2026-11-18", 4, "6.00"),
    ],
)
def test_query_intervalle_et_compte_des_releves(
    config_file: Path, tmp_path: Path, capsys, start: str, end: str, count: int, average: str
) -> None:
    history_dir = write_test_config(config_file, tmp_path)
    for hour, minute, second, bikes in [(0, 0, 0, 8), (8, 30, 0, 2), (9, 30, 0, 4), (23, 59, 59, 6)]:
        dt = datetime(2026, 11, 18, hour, minute, second).astimezone()
        append_snapshot(
            history_dir, dt, [make_status("1", bikes, 10, dt), make_status("2", bikes + 2, 10, dt)]
        )

    assert main(["query", "--metric", "avg_bikes", "--from", start, "--to", end]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].endswith(f" {count} relevé(s) utilisé(s)")
    assert average in out


def test_query_selection_vide_affiche_periodes(
    config_file: Path, tmp_path: Path, capsys
) -> None:
    history_dir = write_test_config(config_file, tmp_path)
    t1 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    append_snapshot(history_dir, t1, [make_status("1", 3, 7, t1)])

    assert main(["query", "--metric", "avg_bikes", "--date", "2026-11-25"]) == 1
    err = capsys.readouterr().err
    assert "Périodes disponibles" in err
    assert "#1" in err
    assert "18/11/2026 08:00" in err


def test_query_regroupement_et_tri_top(
    config_file: Path, tmp_path: Path, capsys
) -> None:
    history_dir = write_test_config(config_file, tmp_path)
    t_wed = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    t_sat = datetime(2026, 11, 21, 8, 0, 0, tzinfo=TZ)

    append_snapshot(
        history_dir,
        t_wed,
        [
            make_status("1", 2, 8, t_wed),
            make_status("2", 10, 0, t_wed),
            make_status("3", 6, 4, t_wed),
        ],
    )
    append_snapshot(history_dir, t_sat, [make_status("1", 9, 1, t_sat)])

    code = main(
        [
            "query",
            "--metric",
            "avg_bikes",
            "--days",
            "weekdays",
            "--hours",
            "7-9",
            "--by",
            "station",
            "--top",
            "2",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "10.00" in out
    assert "6.00" in out
    assert "2.00" not in out


def test_query_filtres_invalides(config_file: Path, tmp_path: Path, capsys) -> None:
    write_test_config(config_file, tmp_path)
    assert main(["query", "--metric", "avg_bikes", "--hours", "9-7"]) == 1
    assert "--hours" in capsys.readouterr().err

    assert main(["query", "--metric", "avg_bikes", "--days", "inconnu"]) == 1
    assert "--days" in capsys.readouterr().err


def test_dashboard_deltas_erreur_reseau_et_ctrl_c(tmp_path: Path) -> None:
    cfg = NetworkConfig(gbfs_url="https://exemple.test/gbfs.json", data_folder=tmp_path)
    stations = [
        Station("1", "Gare", 50.6, 3.0),
        Station("2", "Rihour", 50.6, 3.0),
    ]
    t0 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    t1 = datetime(2026, 11, 18, 8, 1, 0, tzinfo=TZ)

    snap0 = StatusSnapshot(t0, [make_status("1", 5, 10, t0), make_status("2", 0, 12, t0)])
    snap1 = StatusSnapshot(t1, [make_status("1", 7, 8, t1), make_status("2", 0, 12, t1)])

    events = [snap0, snap1, NetworkError("timeout")]
    pending = list(events)

    def fake_fetch() -> StatusSnapshot:
        item = pending.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    buf = StringIO()
    console = Console(file=buf, width=120, force_terminal=False)
    code = run_dashboard(
        cfg=cfg,
        stations=stations,
        favorites=["1"],
        refresh=60,
        fetch_snapshot=fake_fetch,
        sleep=lambda _s: None,
        max_cycles=2,
        console=console,
    )
    assert code == 0
    rendered = buf.getvalue()
    assert "+2" in rendered
    assert "-2" in rendered
    assert "timeout" in rendered
    assert "Gare" in rendered

    def interrupt_sleep(_s: float) -> None:
        raise KeyboardInterrupt

    pending = list(events)
    assert (
        run_dashboard(
            cfg=cfg,
            stations=stations,
            favorites=["1"],
            refresh=60,
            fetch_snapshot=fake_fetch,
            sleep=interrupt_sleep,
            console=Console(file=StringIO(), width=120, force_terminal=False),
        )
        == 0
    )


def test_dashboard_refresh_trop_court_et_layout(tmp_path: Path) -> None:
    cfg = NetworkConfig(gbfs_url="https://exemple.test/gbfs.json", data_folder=tmp_path)
    t0 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    snap = StatusSnapshot(t0, [make_status("1", 3, 7, t0)])

    with pytest.raises(UserError):
        run_dashboard(
            cfg=cfg,
            stations=[],
            favorites=[],
            refresh=30,
            fetch_snapshot=lambda: snap,
        )

    layout = build_dashboard_layout(
        cfg=cfg,
        stations=[Station("1", "Gare", 50.6, 3.0)],
        favorites=["1"],
        snapshot=snap,
        baseline={"1": make_status("1", 1, 9, t0)},
        remaining_seconds=45,
        warning="Erreur réseau test",
    )
    console = Console(file=StringIO(), width=120)
    console.print(layout)
    text = console.file.getvalue()
    assert "45 s" in text
    assert "Erreur réseau test" in text


def test_query_period_from_to_station_et_groupes(
    config_file: Path, tmp_path: Path, capsys
) -> None:
    history_dir = write_test_config(config_file, tmp_path)
    t1 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    t2 = datetime(2026, 11, 19, 9, 0, 0, tzinfo=TZ)
    append_snapshot(
        history_dir,
        t1,
        [make_status("1", 4, 6, t1), make_status("2", 8, 2, t1)],
    )
    append_snapshot(
        history_dir,
        t2,
        [make_status("1", 2, 8, t2), make_status("2", 6, 4, t2)],
    )

    assert main(["query", "--metric", "avg_bikes", "--period", "1", "--station", "1"]) == 0
    out = capsys.readouterr().out
    assert "1 relevé(s) utilisé(s)" in out
    assert "4.00" in out

    for by_mode, expected in (("hour", "08h"), ("weekday", "Mercredi"), ("day", "18/11/2026")):
        assert (
            main(
                [
                    "query",
                    "--metric",
                    "avg_docks",
                    "--from",
                    "2026-11-18",
                    "--to",
                    "2026-11-19",
                    "--by",
                    by_mode,
                ]
            )
            == 0
        )
        assert expected in capsys.readouterr().out
