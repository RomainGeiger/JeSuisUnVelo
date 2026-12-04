# src/velo/storage.py
"""Persistance CSV de l'historique (un fichier par jour)."""
from __future__ import annotations

import csv
import logging
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from velo.models import StationStatus

logger = logging.getLogger(__name__)

CSV_HEADER = [
    "timestamp", "station_id", "bikes", "docks",
    "is_installed", "is_renting", "is_returning", "last_reported",
]
BOOLS = {"true": True, "false": False}


def _iso(moment: datetime) -> str:
    """ISO 8601 en heure locale avec decalage horaire."""
    return moment.astimezone().isoformat(timespec="seconds")


def append_snapshot(history_dir: Path, snap_time: datetime, statuses: list[StationStatus]) -> Path:
    """Ajoute un releve au fichier CSV du jour."""
    history_dir.mkdir(parents=True, exist_ok=True)
    path = history_dir / f"{snap_time.astimezone():%Y-%m-%d}.csv"
    new_file = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(CSV_HEADER)
        for s in statuses:
            flags = (s.is_installed, s.is_renting, s.is_returning)
            writer.writerow([
                _iso(snap_time), s.station_id, s.bikes, s.docks,
                *(str(v).lower() for v in flags), _iso(s.last_reported),
            ])
    return path


def _row_to_status(row: dict[str, str]) -> StationStatus:
    """Convertit une ligne CSV, ou leve une exception si elle est invalide."""
    status = StationStatus(
        station_id=row["station_id"].strip(),
        bikes=int(row["bikes"]),
        docks=int(row["docks"]),
        is_installed=BOOLS[row["is_installed"].lower()],
        is_renting=BOOLS[row["is_renting"].lower()],
        is_returning=BOOLS[row["is_returning"].lower()],
        last_reported=datetime.fromisoformat(row["last_reported"]),
        timestamp=datetime.fromisoformat(row["timestamp"]).astimezone(),
    )
    if not status.station_id or status.bikes < 0 or status.docks < 0:
        raise ValueError("identifiant vide ou nombre negatif")
    return status


def list_csv_files(history_dir: Path) -> list[Path]:
    """Liste les fichiers d'historique par ordre chronologique."""
    return sorted(history_dir.glob("????-??-??.csv"))


def read_csv_file(path: Path) -> Iterator[StationStatus]:
    """Lit un fichier CSV en ignorant (et journalisant) les lignes invalides."""
    try:
        with path.open(encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            if not set(CSV_HEADER) <= set(reader.fieldnames or []):
                logger.error("En-tete invalide dans %s : fichier ignore.", path)
                return
            for row in reader:
                try:
                    yield _row_to_status(row)
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    logger.warning("%s ligne %d ignoree : %r", path.name, reader.line_num, exc)
    except (OSError, csv.Error) as exc:
        logger.error("Lecture impossible de %s : %s", path, exc)


def read_snapshots(history_dir: Path) -> Iterator[StationStatus]:
    """Lit tout l'historique."""
    for path in list_csv_files(history_dir):
        yield from read_csv_file(path)