"""Collecte périodique de l'état des stations vers les fichiers CSV."""

from __future__ import annotations

import argparse
import logging
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from .config import DEFAUT, prepare, resolve_param
from .errors import UserError, VeloError
from .gbfs import fetch_live_status
from .models import StatusSnapshot
from .storage import append_snapshot

logger = logging.getLogger("velo.collect")

FetchSnapshot = Callable[[], StatusSnapshot]


def parse_duration(text: str) -> timedelta:
    """Convertit une durée comme `3h`, `45m`, `90s` ou `1h30m` en `timedelta`."""
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text.strip().lower())
    hours, minutes, seconds = (
        (int(g or 0) for g in match.groups()) if match else (0, 0, 0)
    )
    delta = timedelta(hours=hours, minutes=minutes, seconds=seconds)
    if not delta:
        raise UserError(
            f"Durée invalide « {text} » (exemples attendus : 3h, 45m, 1h30m)."
        )
    return delta


def collect(
    history_dir: Path,
    fetch_snapshot: FetchSnapshot,
    interval: int,
    duration: str | None = None,
    until: str | None = None,
    once: bool = False,
    sleep: Callable[[float], None] = time.sleep,
    now_func: Callable[[], datetime] = lambda: datetime.now().astimezone(),
) -> int:
    """Exécute la boucle de collecte jusqu'à l'échéance demandée ou Ctrl+C."""
    if interval < 60:
        raise UserError(
            f"Intervalle invalide ({interval} s) : le minimum autorisé est 60 secondes."
        )

    deadline: datetime | None = None
    if duration is not None:
        deadline = now_func() + parse_duration(duration)
    elif until is not None:
        try:
            deadline = datetime.strptime(until, "%Y-%m-%d %H:%M").astimezone()
        except ValueError as exc:
            raise UserError(
                f"Date invalide « {until} » (format attendu : AAAA-MM-JJ HH:MM)."
            ) from exc
        if deadline <= now_func():
            raise UserError("La date passée à --until est déjà dépassée.")

    times: list[datetime] = []
    previous_updated: datetime | None = None
    try:
        while deadline is None or now_func() < deadline:
            try:
                snapshot = fetch_snapshot()
                if snapshot.last_updated == previous_updated:
                    logger.info("Données inchangées (last_updated identique) : relevé ignoré.")
                else:
                    now = now_func()
                    append_snapshot(history_dir, now, snapshot.statuses)
                    previous_updated = snapshot.last_updated
                    times.append(now)
                    logger.info("Relevé %d enregistré.", len(times))
            except (VeloError, OSError) as exc:
                logger.warning("Échec du relevé, nouvel essai au prochain cycle : %s", exc)

            if once:
                break
            wait = float(interval)
            if deadline is not None:
                remaining = (deadline - now_func()).total_seconds()
                if remaining <= 0:
                    break
                wait = min(wait, remaining)
            sleep(wait)
    except KeyboardInterrupt:
        logger.info("Arrêt de la collecte demandé (Ctrl+C).")
    finally:
        print(f"Bilan de la collecte : {len(times)} relevé(s)")
        if times:
            print(f"  Début : {times[0]:%d/%m/%Y %H:%M:%S}")
            print(f"  Fin   : {times[-1]:%d/%m/%Y %H:%M:%S}")
    return len(times)


def cmd_collect(args: argparse.Namespace) -> int:
    """Gestionnaire de `velo collect`."""
    cfg = prepare()
    interval = resolve_param(
        args.interval, cfg.collect_interval_seconds, DEFAUT.collect_interval_seconds
    )
    collect(
        history_dir=cfg.history_dir,
        fetch_snapshot=lambda: fetch_live_status(cfg),
        interval=interval,
        duration=args.duration,
        until=args.until,
        once=args.once,
    )
    return 0
