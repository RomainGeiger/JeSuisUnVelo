"""Lecture et écriture des relevés historiques au format CSV quotidien."""

import csv
import logging
from datetime import datetime
from pathlib import Path

from .models import StationStatus

logger = logging.getLogger("velo.storage")

CSV_HEADER = [
    "timestamp",
    "station_id",
    "bikes",
    "docks",
    "is_installed",
    "is_renting",
    "is_returning",
    "last_reported",
]
BOOLS = {"true": True, "false": False}


def _iso(moment: datetime) -> str:
    return moment.astimezone().isoformat(timespec="seconds")


def append_snapshot(
    history_dir: Path, snap_time: datetime, statuses: list[StationStatus]
) -> Path:
    """Ajoute un relevé complet dans le fichier CSV `AAAA-MM-JJ.csv` du jour local."""
    history_dir.mkdir(parents=True, exist_ok=True)
    local_time = snap_time.astimezone()
    date = local_time.strftime("%Y-%m-%d")
    path = history_dir / f"{date}.csv"
    new_file = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(CSV_HEADER)
        for s in statuses:
            writer.writerow(
                [
                    _iso(local_time),
                    s.station_id,
                    s.bikes,
                    s.docks,
                    str(s.is_installed).lower(),
                    str(s.is_renting).lower(),
                    str(s.is_returning).lower(),
                    _iso(s.last_reported),
                ]
            )
    return path


def _row_to_status(row: dict[str, str]) -> StationStatus:
    status = StationStatus(
        station_id=row["station_id"].strip(),
        bikes=int(row["bikes"]),
        docks=int(row["docks"]),
        is_installed=BOOLS[row["is_installed"].strip().lower()],
        is_renting=BOOLS[row["is_renting"].strip().lower()],
        is_returning=BOOLS[row["is_returning"].strip().lower()],
        last_reported=datetime.fromisoformat(row["last_reported"]),
        timestamp=datetime.fromisoformat(row["timestamp"]).astimezone(),
    )
    if not status.station_id or status.bikes < 0 or status.docks < 0:
        raise ValueError("identifiant vide ou compteur négatif")
    return status


def list_csv_files(history_dir: Path) -> list[Path]:
    """Liste les fichiers CSV d'historique triés par date."""
    if not history_dir.exists():
        return []
    return sorted(history_dir.glob("????-??-??.csv"))


def read_csv_file(path: Path) -> list[StationStatus]:
    """Lit un fichier CSV en journalisant et ignorant les lignes mal formées."""
    statuses: list[StationStatus] = []
    try:
        with path.open(encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            if not all(name in fieldnames for name in CSV_HEADER):
                logger.warning("En-tête invalide dans %s : fichier ignoré.", path)
                return []
            for row in reader:
                try:
                    statuses.append(_row_to_status(row))
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    logger.warning(
                        "%s ligne %d ignorée : %s", path.name, reader.line_num, exc
                    )
    except (OSError, csv.Error) as exc:
        logger.warning("Lecture impossible de %s : %s", path, exc)
    return statuses


def read_snapshots(history_dir: Path) -> list[StationStatus]:
    """Lit l'ensemble des relevés CSV d'un dossier d'historique."""
    snapshots: list[StationStatus] = []
    for path in list_csv_files(history_dir):
        snapshots.extend(read_csv_file(path))
    return snapshots
