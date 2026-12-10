"""Moteur de requêtes statistiques sur l'historique CSV (`velo query`)."""

import argparse
from datetime import date, datetime, time

from rich.console import Console
from rich.table import Table

from .config import prepare
from .display import render_warning
from .errors import DataError, UserError
from .gbfs import load_cached_stations
from .history import GAP_FACTOR, Period, detect_periods
from .models import StationStatus
from .realtime import _id_sort_key
from .storage import read_snapshots

METRIC_LABELS = {
    "avg_bikes": "Vélos moy.",
    "avg_docks": "Places moy.",
    "empty_rate": "Taux vide (%)",
    "full_rate": "Taux plein (%)",
}

WEEKDAY_NAMES = [
    "Lundi",
    "Mardi",
    "Mercredi",
    "Jeudi",
    "Vendredi",
    "Samedi",
    "Dimanche",
]

DAY_ALIASES = {
    "0": 0,
    "lun": 0,
    "lundi": 0,
    "mon": 0,
    "monday": 0,
    "1": 1,
    "mar": 1,
    "mardi": 1,
    "tue": 1,
    "tuesday": 1,
    "2": 2,
    "mer": 2,
    "mercredi": 2,
    "wed": 2,
    "wednesday": 2,
    "3": 3,
    "jeu": 3,
    "jeudi": 3,
    "thu": 3,
    "thursday": 3,
    "4": 4,
    "ven": 4,
    "vendredi": 4,
    "fri": 4,
    "friday": 4,
    "5": 5,
    "sam": 5,
    "samedi": 5,
    "sat": 5,
    "saturday": 5,
    "6": 6,
    "dim": 6,
    "dimanche": 6,
    "sun": 6,
    "sunday": 6,
}

GROUP_HEADERS = {
    "station": "Station",
    "hour": "Heure",
    "weekday": "Jour",
    "day": "Date",
}


class QueryRow:
    def __init__(self, sort_key, label: str, metrics: dict[str, float | int]) -> None:
        self.sort_key = sort_key
        self.label = label
        self.metrics = metrics


def parse_date_arg(text: str | None, option: str) -> date | None:
    """Convertit une option de date ISO ou lève `UserError`."""
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise UserError(
            f"Date invalide pour {option} : « {text} » (format attendu : AAAA-MM-JJ)."
        ) from exc


def _parse_date_bound(text: str | None, option: str, default_time: time) -> datetime | None:
    if text is None:
        return None
    try:
        if " " not in text and "T" not in text:
            return datetime.combine(date.fromisoformat(text), default_time)
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            return moment
    except ValueError as exc:
        raise UserError(
            f"Date invalide pour {option} : « {text} » (attendu : AAAA-MM-JJ ou AAAA-MM-JJ HH:MM)."
        ) from exc
    raise UserError(f"Indiquez une heure locale sans fuseau pour {option} : « {text} ».")


def parse_days_arg(text: str | None) -> set[int] | None:
    """Convertit `--days` (`weekdays`, `weekend` ou liste de jours) en ensemble 0..6."""
    if text is None:
        return None
    value = text.strip().lower()
    if value == "weekdays":
        return {0, 1, 2, 3, 4}
    if value == "weekend":
        return {5, 6}
    days: set[int] = set()
    for part in value.split(","):
        token = part.strip()
        if token not in DAY_ALIASES:
            raise UserError(
                f"Jour invalide pour --days : « {token} » "
                "(attendu : weekdays, weekend, ou noms/chiffres 0..6)."
            )
        days.add(DAY_ALIASES[token])
    return days


def parse_hours_arg(text: str | None) -> tuple[int, int] | None:
    """Convertit `--hours` (ex. `7-9`) en couple `(debut, fin)`."""
    if text is None:
        return None
    parts = text.strip().split("-")
    if len(parts) != 2:
        raise UserError(f"Plage horaire invalide pour --hours : « {text} » (ex. 7-9).")
    try:
        start_h = int(parts[0])
        end_h = int(parts[1])
    except ValueError as exc:
        raise UserError(f"Plage horaire invalide pour --hours : « {text} » (ex. 7-9).") from exc
    if not (0 <= start_h < end_h <= 24):
        raise UserError("La plage --hours doit vérifier 0 <= début < fin <= 24.")
    return (start_h, end_h)


def format_available_periods(periods: list[Period]) -> str:
    """Formate la liste des périodes disponibles pour le message d'erreur."""
    fmt = "%d/%m/%Y %H:%M"
    lines = ["Périodes disponibles :"]
    for p in periods:
        lines.append(
            f"  #{p.number} : {p.start.strftime(fmt)} -> {p.end.strftime(fmt)} ({p.count} relevé(s))"
        )
    return "\n".join(lines)


def _in_periods(ts: datetime, periods: list[Period]) -> bool:
    for period in periods:
        if period.start <= ts <= period.end:
            return True
    return False


def filter_rows(
    rows: list[StationStatus],
    periods: list[Period],
    target_date: date | None = None,
    date_from: date | datetime | None = None,
    date_to: date | datetime | None = None,
    period_nums: list[int] | None = None,
    allowed_days: set[int] | None = None,
    hour_range: tuple[int, int] | None = None,
    station_id: str | None = None,
) -> list[StationStatus]:
    """Filtre les relevés selon l'ensemble des critères fournis."""
    selected_periods: list[Period] | None = None
    if period_nums is not None:
        wanted = set(period_nums)
        selected_periods = [p for p in periods if p.number in wanted]

    if date_from is not None and not isinstance(date_from, datetime):
        date_from = datetime.combine(date_from, time.min)
    if date_to is not None and not isinstance(date_to, datetime):
        date_to = datetime.combine(date_to, time.max)

    clean_station = station_id.strip() if station_id else None
    result: list[StationStatus] = []

    for row in rows:
        if row.timestamp is None:
            continue
        if clean_station and row.station_id != clean_station:
            continue
        row_date = row.timestamp.date()
        if target_date is not None and row_date != target_date:
            continue
        local_time = row.timestamp.replace(tzinfo=None)
        if date_from is not None and local_time < date_from:
            continue
        if date_to is not None and local_time > date_to:
            continue
        if selected_periods is not None and not _in_periods(row.timestamp, selected_periods):
            continue
        if allowed_days is not None and row.timestamp.weekday() not in allowed_days:
            continue
        if hour_range is not None:
            start_h, end_h = hour_range
            if not (start_h <= row.timestamp.hour < end_h):
                continue
        result.append(row)

    return result


def has_interruption(
    rows: list[StationStatus],
    periods: list[Period],
    max_gap_seconds: float,
    filtered_by_day_or_hour: bool = False,
) -> bool:
    """Vérifie si la sélection couvre une interruption ou des données manquantes."""
    timestamps = sorted({r.timestamp for r in rows if r.timestamp is not None})
    if len(timestamps) < 2:
        return False

    touched_periods: set[int] = set()
    for period in periods:
        current_period = [period]
        for ts in timestamps:
            if _in_periods(ts, current_period):
                touched_periods.add(period.number)
                if len(touched_periods) > 1:
                    return True
                break

    for i in range(1, len(timestamps)):
        prev_ts = timestamps[i - 1]
        next_ts = timestamps[i]
        gap = (next_ts - prev_ts).total_seconds()
        if gap >= max_gap_seconds:
            if not filtered_by_day_or_hour or prev_ts.date() == next_ts.date():
                return True
    return False


def compute_metrics(rows: list[StationStatus]) -> dict[str, float | int]:
    """Calcule les 4 métriques statistiques sur une liste non vide de relevés."""
    n = len(rows)
    return {
        "count": n,
        "avg_bikes": sum(r.bikes for r in rows) / n,
        "avg_docks": sum(r.docks for r in rows) / n,
        "empty_rate": sum(1 for r in rows if r.is_empty()) / n * 100,
        "full_rate": sum(1 for r in rows if r.is_full()) / n * 100,
    }


def _group_key_and_label(
    row: StationStatus, by: str | None, station_names: dict[str, str]
) -> tuple[int | date | tuple[int, int, str], str]:
    if by == "station":
        name = station_names.get(row.station_id)
        label = f"{row.station_id} {name}" if name else row.station_id
        return (_id_sort_key(row.station_id), label)
    if by == "hour":
        hour = row.timestamp.hour
        return (hour, f"{hour:02d}h")
    if by == "weekday":
        day = row.timestamp.weekday()
        return (day, WEEKDAY_NAMES[day])
    if by == "day":
        day_date = row.timestamp.date()
        return (day_date, day_date.strftime("%d/%m/%Y"))
    return (0, "Global")


def aggregate_rows(
    rows: list[StationStatus],
    metrics: list[str],
    by: str | None = None,
    top: int | None = None,
    station_names: dict[str, str] | None = None,
) -> list[QueryRow]:
    """Regroupe les relevés, calcule les métriques et applique le tri `--top`."""
    names = station_names or {}
    groups = {}
    for row in rows:
        key = _group_key_and_label(row, by, names)
        if key not in groups:
            groups[key] = []
        groups[key].append(row)

    results: list[QueryRow] = []
    for (sort_key, label), group_rows in groups.items():
        results.append(QueryRow(sort_key, label, compute_metrics(group_rows)))

    if top is not None:
        first_metric = metrics[0]
        results.sort(key=lambda item: item.metrics[first_metric], reverse=True)
        results = results[:top]
    else:
        results.sort(key=lambda item: item.sort_key)

    return results


def _format_metric(name: str, value: float) -> str:
    if name in ("empty_rate", "full_rate"):
        return f"{value:.1f} %"
    return f"{value:.2f}"


def render_query_table(
    results: list[QueryRow],
    metrics: list[str],
    by: str | None,
) -> Table:
    """Construit le tableau Rich des résultats de `velo query`."""
    table = Table()
    table.add_column(GROUP_HEADERS.get(by, "Sélection"))
    table.add_column("Relevés", justify="right")
    for metric in metrics:
        table.add_column(METRIC_LABELS[metric], justify="right")

    for item in results:
        values = item.metrics
        row_cells = [item.label, str(values["count"])]
        for metric in metrics:
            row_cells.append(_format_metric(metric, values[metric]))
        table.add_row(*row_cells)
    return table


def _load_station_names(cfg) -> dict[str, str]:
    try:
        stations = load_cached_stations(cfg)
    except DataError:
        return {}
    return {s.station_id: s.name for s in stations}


def run_query(args: argparse.Namespace, console: Console | None = None) -> int:
    """Exécute l'analyse statistique complète et affiche le résultat."""
    cfg = prepare()
    target_date = parse_date_arg(args.date, "--date")
    date_from = _parse_date_bound(args.date_from, "--from", time.min)
    date_to = _parse_date_bound(args.date_to, "--to", time.max)
    if date_from and date_to and date_from > date_to:
        raise UserError("La date --from doit précéder ou égaler --to.")

    allowed_days = parse_days_arg(args.days)
    hour_range = parse_hours_arg(args.hours)
    if args.top is not None and args.top <= 0:
        raise UserError("--top doit être un entier strictement positif.")

    snapshots = read_snapshots(cfg.history_dir)
    max_gap = GAP_FACTOR * cfg.collect_interval_seconds
    periods = detect_periods(cfg.history_dir, max_gap)
    if not snapshots or not periods:
        raise UserError(
            "Aucun historique enregistré. Lancez `velo collect` pour démarrer une collecte."
        )

    filtered = filter_rows(
        snapshots,
        periods,
        target_date=target_date,
        date_from=date_from,
        date_to=date_to,
        period_nums=args.period,
        allowed_days=allowed_days,
        hour_range=hour_range,
        station_id=args.station,
    )
    if not filtered:
        raise UserError(
            "Aucun relevé ne correspond aux filtres demandés.\n"
            + format_available_periods(periods)
        )

    station_names = _load_station_names(cfg) if args.by == "station" else {}
    results = aggregate_rows(
        filtered,
        metrics=args.metrics,
        by=args.by,
        top=args.top,
        station_names=station_names,
    )

    out = console or Console()
    snapshot_count = len({row.timestamp for row in filtered})
    out.print(f"Analyse {cfg.name} : {snapshot_count} relevé(s) utilisé(s)")
    if has_interruption(
        filtered,
        periods,
        max_gap,
        filtered_by_day_or_hour=(allowed_days is not None or hour_range is not None),
    ):
        out.print(
            render_warning(
                "la plage sélectionnée contient une interruption (données manquantes non estimées)."
            )
        )
    out.print(render_query_table(results, args.metrics, args.by))
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    """Gestionnaire CLI de `velo query`."""
    return run_query(args)
