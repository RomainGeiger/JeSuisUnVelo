"""Découpage des relevés en périodes continues et commande `velo history`."""

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.table import Table

from .config import prepare
from .errors import UserError
from .storage import read_snapshots

GAP_FACTOR = 3


class Period:
    """Suite de relevés consécutifs sans interruption."""

    def __init__(self, number: int, start: datetime, end: datetime, count: int = 1) -> None:
        self.number = number
        self.start = start
        self.end = end
        self.count = count

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


def detect_periods(history_dir: Path, max_gap_seconds: float) -> list[Period]:
    """Reconstitue les périodes numérotées de 1 à N à partir des fichiers CSV."""
    timestamps = sorted(
        {s.timestamp for s in read_snapshots(history_dir) if s.timestamp is not None}
    )
    periods: list[Period] = []
    for moment in timestamps:
        if periods and (moment - periods[-1].end).total_seconds() < max_gap_seconds:
            periods[-1].end = moment
            periods[-1].count += 1
        else:
            periods.append(Period(len(periods) + 1, moment, moment))
    return periods


def filter_periods(
    periods: list[Period], first: date | None, last: date | None
) -> list[Period]:
    """Filtre les périodes qui recoupent `[first, last]` en gardant leur numéro."""
    return [
        p
        for p in periods
        if (first is None or p.end.date() >= first)
        and (last is None or p.start.date() <= last)
    ]


def _parse_date(text: str | None, option: str) -> date | None:
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise UserError(
            f"Date invalide pour {option} : « {text} » (format attendu : AAAA-MM-JJ)."
        ) from exc


def _format_duration(delta: timedelta) -> str:
    hours, minutes = divmod(int(delta.total_seconds()) // 60, 60)
    return f"{hours} h {minutes:02d}"


def cmd_history(args: argparse.Namespace) -> int:
    """Gestionnaire de `velo history`."""
    cfg = prepare()
    first = _parse_date(args.date_from, "--from")
    last = _parse_date(args.date_to, "--to")
    if first and last and first > last:
        raise UserError("La date --from doit précéder ou égaler --to.")

    max_gap = GAP_FACTOR * cfg.collect_interval_seconds
    periods = detect_periods(cfg.history_dir, max_gap)
    if not periods:
        print("Aucun historique enregistré. Lancez `velo collect` pour démarrer une collecte.")
        return 0

    periods = filter_periods(periods, first, last)
    if not periods:
        print("Aucun relevé trouvé sur la plage de dates demandée.")
        return 0

    total = sum(p.count for p in periods)
    console = Console()
    console.print(
        f"Historique {cfg.name} : {len(periods)} période(s), {total} relevé(s)"
    )
    table = Table()
    table.add_column("#", justify="right")
    table.add_column("Début")
    table.add_column("Fin")
    table.add_column("Durée", justify="right")
    table.add_column("Relevés", justify="right")
    fmt = "%d/%m/%Y %H:%M"
    for p in periods:
        table.add_row(
            str(p.number),
            p.start.strftime(fmt),
            p.end.strftime(fmt),
            _format_duration(p.duration),
            str(p.count),
        )
    console.print(table)
    return 0
