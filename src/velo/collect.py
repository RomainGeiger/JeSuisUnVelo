# src/velo/collector.py
"""Collecte periodique de l'etat des stations."""
from __future__ import annotations

import argparse
import logging
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from velo.models import NetworkConfig, StationStatus
from velo.storage import append_snapshot

logger = logging.getLogger(__name__)

FetchStatus = Callable[[], tuple[datetime, list[StationStatus]]]


def parse_duration(text: str) -> timedelta:
    """Convertit '3h', '45m', '90s' ou '1h30m' en timedelta."""
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text.strip().lower())
    hours, minutes, seconds = (int(g or 0) for g in match.groups()) if match else (0, 0, 0)
    delta = timedelta(hours=hours, minutes=minutes, seconds=seconds)
    if not delta:
        raise ValueError(f"duree invalide : {text!r} (exemples : 3h, 45m, 1h30m)")
    return delta


def collect(
    history_dir: Path,
    fetch_status: FetchStatus,
    interval: int,
    duration: str | None = None,
    until: str | None = None,
    once: bool = False,
    sleep: Callable[[float], None] = time.sleep,
    now_func: Callable[[], datetime] = lambda: datetime.now().astimezone(),
) -> int:
    """Collecte jusqu'a --once, --duration, --until ou Ctrl+C.

    Retourne le nombre de releves enregistres.
    """
    if interval < 60:
        raise ValueError(f"intervalle invalide : {interval}s (minimum 60s)")
    deadline = None
    if duration is not None:
        deadline = now_func() + parse_duration(duration)
    elif until is not None:
        try:
            deadline = datetime.strptime(until, "%Y-%m-%d %H:%M").astimezone()
        except ValueError:
            raise ValueError(f"date invalide : {until!r} (format : AAAA-MM-JJ HH:MM)") from None
        if deadline <= now_func():
            raise ValueError("la date --until est deja passee")

    times: list[datetime] = []
    previous = None
    try:
        while deadline is None or now_func() < deadline:
            try:
                last_updated, statuses = fetch_status()
                if last_updated == previous:
                    logger.info("Donnees inchangees : releve ignore.")
                else:
                    now = now_func()
                    append_snapshot(history_dir, now, statuses)
                    previous = last_updated
                    times.append(now)
                    logger.info("Releve %d enregistre.", len(times))
            except Exception as exc:  # noqa: BLE001
                logger.error("Releve impossible, nouvel essai plus tard : %s", exc)
            if once:
                break
            wait = float(interval)
            if deadline is not None:
                wait = min(wait, (deadline - now_func()).total_seconds())
            sleep(max(wait, 0))
    except KeyboardInterrupt:
        logger.info("Arret demande par l'utilisateur (Ctrl+C).")
    finally:
        print(f"Bilan de la collecte : {len(times)} releve(s)")
        if times:
            print(f"  Debut : {times[0]:%d/%m/%Y %H:%M:%S}")
            print(f"  Fin   : {times[-1]:%d/%m/%Y %H:%M:%S}")
    return len(times)


def cmd_collect(args: argparse.Namespace, config: NetworkConfig, fetch_status: FetchStatus) -> int:
    """Commande `velo collect` : l'option --interval prime sur la configuration."""
    interval = config.collect_interval_seconds if args.interval is None else args.interval
    collect(config.history_dir, fetch_status, interval, args.duration, args.until, args.once)
    return 0