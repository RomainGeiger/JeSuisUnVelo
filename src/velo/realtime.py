"""Calculs temps réel : état global du réseau, alertes et recherche de stations."""

import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from .errors import UserError
from .models import Station, StationStatus


class InvalidPatternError(UserError):
    """Expression régulière invalide fournie à `velo station search`."""


class NetworkSummary:
    """Indicateurs agrégés de l'état du réseau."""

    def __init__(
        self, in_service: int, out_of_service: int, empty: int, full: int, bikes: int, docks: int
    ) -> None:
        self.in_service = in_service
        self.out_of_service = out_of_service
        self.empty = empty
        self.full = full
        self.bikes = bikes
        self.docks = docks

    @property
    def total_stations(self) -> int:
        return self.in_service + self.out_of_service

    @property
    def fill_rate(self) -> float:
        total = self.bikes + self.docks
        return self.bikes / total * 100 if total else 0.0


def compute_network_summary(statuses: list[StationStatus]) -> NetworkSummary:
    """Calcule les compteurs globaux sur les stations en service."""
    statuses = list(statuses)
    in_service = [s for s in statuses if not s.is_out_of_service]
    return NetworkSummary(
        in_service=len(in_service),
        out_of_service=len(statuses) - len(in_service),
        empty=sum(1 for s in in_service if s.is_empty()),
        full=sum(1 for s in in_service if s.is_full()),
        bikes=sum(s.bikes for s in in_service),
        docks=sum(s.docks for s in in_service),
    )


def stale_static_files(
    paths: list[Path],
    max_age_days: int,
    now: datetime | None = None,
) -> list[Path]:
    """Retourne les fichiers statiques manquants ou plus anciens que `max_age_days`."""
    now = now or datetime.now()
    limit = timedelta(days=max_age_days)
    stale: list[Path] = []
    for path in paths:
        if not path.exists():
            stale.append(path)
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime)
        if now - modified > limit:
            stale.append(path)
    return stale


class Alerts:
    """Stations en alerte réparties en catégories exclusives."""

    def __init__(
        self,
        out_of_service: list[StationStatus] | None = None,
        almost_empty: list[StationStatus] | None = None,
        almost_full: list[StationStatus] | None = None,
    ) -> None:
        self.out_of_service = out_of_service if out_of_service is not None else []
        self.almost_empty = almost_empty if almost_empty is not None else []
        self.almost_full = almost_full if almost_full is not None else []

    @property
    def is_empty(self) -> bool:
        return not (self.out_of_service or self.almost_empty or self.almost_full)


def compute_alerts(
    statuses: list[StationStatus],
    low_bikes: int,
    low_docks: int,
) -> Alerts:
    """Classe les stations en hors service, vide ou presque, ou pleine ou presque."""
    out_of_service: list[StationStatus] = []
    almost_empty: list[StationStatus] = []
    almost_full: list[StationStatus] = []
    for status in statuses:
        if status.is_out_of_service:
            out_of_service.append(status)
        elif status.is_almost_empty(low_bikes):
            almost_empty.append(status)
        elif status.is_almost_full(low_docks):
            almost_full.append(status)
    return Alerts(
        out_of_service=sorted(out_of_service, key=lambda s: _id_sort_key(s.station_id)),
        almost_empty=sorted(almost_empty, key=lambda s: _id_sort_key(s.station_id)),
        almost_full=sorted(almost_full, key=lambda s: _id_sort_key(s.station_id)),
    )


def strip_accents(text: str) -> str:
    """Retire les diacritiques d'une chaîne Unicode."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _id_sort_key(station_id: str) -> tuple[int, int, str]:
    if station_id.isdigit():
        return (0, int(station_id), station_id)
    return (1, 0, station_id)


def list_stations(stations: list[Station]) -> list[Station]:
    """Trie les stations par identifiant numérique croissant."""
    return sorted(stations, key=lambda s: _id_sort_key(s.station_id))


def search_stations(stations: list[Station], pattern: str) -> list[Station]:
    """Recherche les stations par expression régulière insensible à la casse et aux accents."""
    try:
        regex = re.compile(strip_accents(pattern), re.IGNORECASE)
    except re.error as exc:
        raise InvalidPatternError(
            f"Expression régulière invalide « {pattern} » : {exc}"
        ) from exc
    found = [s for s in stations if regex.search(strip_accents(s.name))]
    return list_stations(found)
