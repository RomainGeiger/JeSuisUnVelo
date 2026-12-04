"""Collecte périodique de l'état des stations vers les fichiers CSV."""

import argparse
import logging
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from .config import DEFAUT, prepare, resolve_param
from .errors import UserError, VeloError
from .gbfs import fetch_live_status
from .storage import append_snapshot

logger = logging.getLogger("velo.collect")


def parse_duration(text: str) -> timedelta:
    """Convertit une durée comme `3h`, `45m`, `90s` ou `1h30m` en `timedelta`."""
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text.strip().lower())
    error_message = f"Durée invalide « {text} » (exemples attendus : 3h, 45m, 1h30m)."
    if not match:
        raise UserError(error_message)
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    delta = timedelta(hours=hours, minutes=minutes, seconds=seconds)
    if not delta:
        raise UserError(error_message)
    return delta


def _local_now() -> datetime:
    return datetime.now().astimezone()


def collect(
    history_dir: Path,
    fetch_snapshot,
    interval: int,
    duration: str | None = None,
    until: str | None = None,
    once: bool = False,
    sleep=None,
    now_func=None,
) -> int:
    """Exécute la boucle de collecte jusqu'à l'échéance demandée ou Ctrl+C."""
    if interval < 60:
        raise UserError(
            f"Intervalle invalide ({interval} s) : le minimum autorisé est 60 secondes."
        )

    if sleep is None:
        sleep = time.sleep
    if now_func is None:
        now_func = _local_now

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
            date_format = "%d/%m/%Y %H:%M:%S"
            print(f"  Début : {times[0].strftime(date_format)}")
            print(f"  Fin   : {times[-1].strftime(date_format)}")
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
