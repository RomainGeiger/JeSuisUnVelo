"""Tests de la couche CSV (`storage`), de `collect`, de `history` et de la syntaxe `query`."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from velo import collect as collect_mod
from velo.cli import build_parser, main
from velo.collect import collect, parse_duration
from velo.errors import NetworkError, UserError
from velo.history import detect_periods
from velo.models import StationStatus, StatusSnapshot
from velo.storage import CSV_HEADER, append_snapshot, read_snapshots

TZ = timezone(timedelta(hours=1))


def make_status(station_id: str, bikes: int, docks: int, dt: datetime) -> StationStatus:
    return StationStatus(station_id, bikes, docks, True, True, True, dt, dt)


def test_append_snapshot_midnight_rollover_and_read(tmp_path: Path) -> None:
    history_dir = tmp_path / "history"
    t1 = datetime(2026, 11, 18, 23, 59, 0, tzinfo=TZ)
    t2 = datetime(2026, 11, 19, 0, 1, 0, tzinfo=TZ)

    p1 = append_snapshot(history_dir, t1, [make_status("42", 3, 17, t1)])
    p2 = append_snapshot(history_dir, t2, [make_status("42", 2, 18, t2)])

    assert p1.name == "2026-11-18.csv"
    assert p2.name == "2026-11-19.csv"
    rows = list(read_snapshots(history_dir))
    assert len(rows) == 2
    assert [r.bikes for r in rows] == [3, 2]
    assert rows[0].timestamp is not None and rows[0].timestamp.utcoffset() is not None


def test_read_csv_ignores_corrupt_lines(tmp_path: Path) -> None:
    history_dir = tmp_path / "history"
    history_dir.mkdir()
    csv_file = history_dir / "2026-11-18.csv"
    csv_file.write_text(
        ",".join(CSV_HEADER) + "\n"
        "2026-11-18T08:00:00+01:00,42,3,17,true,true,true,2026-11-18T07:59:00+01:00\n"
        "2026-11-18T08:02:00+01:00,42,pas_un_entier,17,true,true,true,2026-11-18T08:01:00+01:00\n"
        "2026-11-18T08:04:00+01:00,,1,19,true,true,true,2026-11-18T08:03:00+01:00\n"
        "2026-11-18T08:06:00+01:00,43,5,15,true,true,true,2026-11-18T08:05:00+01:00\n",
        encoding="utf-8",
    )
    rows = list(read_snapshots(history_dir))
    assert [r.station_id for r in rows] == ["42", "43"]


def test_collect_deduplicates_same_last_updated_and_survives_network_error(
    tmp_path: Path, capsys
) -> None:
    history_dir = tmp_path / "history"
    t0 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    current = [t0]

    def fake_now() -> datetime:
        return current[0]

    def fake_sleep(seconds: float) -> None:
        current[0] = current[0] + timedelta(seconds=max(int(seconds), 1))

    events = [
        StatusSnapshot(t0, [make_status("42", 3, 17, t0)]),
        StatusSnapshot(t0, [make_status("42", 3, 17, t0)]),
        NetworkError("coupure temporaire"),
        StatusSnapshot(t0 + timedelta(minutes=4), [make_status("42", 4, 16, t0)]),
    ]
    idx = [0]

    def fake_fetch() -> StatusSnapshot:
        item = events[idx[0]]
        idx[0] += 1
        if isinstance(item, Exception):
            raise item
        return item

    count = collect(
        history_dir=history_dir,
        fetch_snapshot=fake_fetch,
        interval=60,
        duration="3m30s",
        sleep=fake_sleep,
        now_func=fake_now,
    )
    assert count == 2
    assert "2 relevé(s)" in capsys.readouterr().out
    assert len(list(read_snapshots(history_dir))) == 2


def test_parse_duration_and_invalid_values() -> None:
    assert parse_duration("1h30m") == timedelta(hours=1, minutes=30)
    with pytest.raises(UserError):
        parse_duration("abc")


def test_detect_periods_across_midnight_and_interruptions(tmp_path: Path) -> None:
    history_dir = tmp_path / "history"
    t1 = datetime(2026, 11, 18, 23, 58, 0, tzinfo=TZ)
    t2 = datetime(2026, 11, 19, 0, 0, 0, tzinfo=TZ)
    t3 = datetime(2026, 11, 19, 0, 2, 0, tzinfo=TZ)
    t4 = datetime(2026, 11, 19, 2, 0, 0, tzinfo=TZ)

    for moment in (t1, t2, t3, t4):
        append_snapshot(history_dir, moment, [make_status("42", 5, 15, moment)])

    periods = detect_periods(history_dir, max_gap_seconds=3 * 120)
    assert len(periods) == 2
    assert (periods[0].number, periods[0].count) == (1, 3)
    assert (periods[1].number, periods[1].count) == (2, 1)


def test_cli_collect_and_history_end_to_end(
    config_file: Path, tmp_path: Path, monkeypatch, capsys
) -> None:
    data_dir = tmp_path / "data"
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        f'network:\n  gbfs_url: "https://exemple.test/gbfs.json"\n'
        f'data:\n  folder: "{data_dir.as_posix()}"\n',
        encoding="utf-8",
    )
    t0 = datetime(2026, 11, 18, 8, 0, 0, tzinfo=TZ)
    monkeypatch.setattr(
        collect_mod,
        "fetch_live_status",
        lambda _cfg: StatusSnapshot(t0, [make_status("42", 3, 17, t0)]),
    )

    assert main(["collect", "--once"]) == 0
    assert "1 relevé(s)" in capsys.readouterr().out

    assert main(["history"]) == 0
    out = capsys.readouterr().out
    assert "1 période(s), 1 relevé(s)" in out

    assert main(["collect", "--interval", "10", "--once"]) == 1
    err = capsys.readouterr().err
    assert "60" in err and "Traceback" not in err

    assert main(["history", "--from", "date-fausse"]) == 1
    err = capsys.readouterr().err
    assert "--from" in err and "Traceback" not in err


def test_cli_query_uses_metric_flag() -> None:
    args = build_parser().parse_args(
        [
            "query",
            "--metric",
            "empty_rate",
            "avg_bikes",
            "--days",
            "weekdays",
            "--hours",
            "7-9",
            "--by",
            "station",
            "--top",
            "3",
        ]
    )
    assert args.metrics == ["empty_rate", "avg_bikes"]
    assert args.by == "station"
    assert args.top == 3
