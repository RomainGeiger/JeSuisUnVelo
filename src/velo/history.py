# src/velo/history.py
"""Decoupage de l'historique en periodes et commande `velo history`."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.table import Table

from velo.models import NetworkConfig
from velo.storage import read_snapshots

GAP_FACTOR = 3  # nombre d'intervalles manques qui separent deux periodes


@dataclass
class Period:
    """Suite de releves sans interruption."""

    number: int
    start: datetime
    end: datetime
    count: int = 1

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


def detect_periods(history_dir: Path, max_gap_seconds: float) -> list[Period]:
    """Retourne les periodes, numerotees a partir de 1 de la plus ancienne a la plus recente.

    Un releve correspond a un horodatage distinct (une ligne CSV par station).
    Un ecart superieur ou egal au seuil ouvre une nouvelle periode.
    """
    periods: list[Period] = []
    for moment in sorted({s.timestamp for s in read_snapshots(history_dir)}):
        if periods and (moment - periods[-1].end).total_seconds() < max_gap_seconds:
            periods[-1].end = moment
            periods[-1].count += 1
        else:
            periods.append(Period(len(periods) + 1, moment, moment))
    return periods


def filter_periods(periods: list[Period], first: date | None, last: date | None) -> list[Period]:
    """Garde les periodes qui touchent l'intervalle [first, last], sans les renumeroter."""
    return [
        p for p in periods
        if (first is None or p.end.date() >= first) and (last is None or p.start.date() <= last)
    ]


def _parse_date(text: str | None) -> date | None:
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"date invalide : {text!r} (format : AAAA-MM-JJ)") from None


def _format_duration(delta: timedelta) -> str:
    hours, minutes = divmod(int(delta.total_seconds()) // 60, 60)
    return f"{hours} h {minutes:02d}"


def cmd_history(args: argparse.Namespace, config: NetworkConfig) -> int:
    """Commande `velo history [--from] [--to]`."""
    first, last = _parse_date(args.date_from), _parse_date(args.date_to)
    if first and last and first > last:
        raise ValueError("--from doit preceder --to")
    max_gap = GAP_FACTOR * config.collect_interval_seconds
    periods = detect_periods(config.history_dir, max_gap)
    if not periods:
        print("Aucun historique. Lancez `velo collect` pour enregistrer des releves.")
        return 0
    periods = filter_periods(periods, first, last)
    if not periods:
        print("Aucun releve sur les dates demandees.")
        return 0

    total = sum(p.count for p in periods)
    table = Table(title=f"Historique {config.name} : {len(periods)} periode(s), {total} releve(s)")
    for column in ("#", "Début", "Fin", "Durée", "Relevés"):
        table.add_column(column)
    fmt = "%d/%m/%Y %H:%M"
    for p in periods:
        table.add_row(
            str(p.number), p.start.strftime(fmt), p.end.strftime(fmt),
            _format_duration(p.duration), str(p.count),
        )
    Console().print(table)
    return 0