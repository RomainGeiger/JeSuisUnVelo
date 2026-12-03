# src/velo/realtime.py
"""Calculs temps réel : résumé du réseau, alertes, recherche de stations.

Ce module ne fait aucun affichage : il retourne des objets simples que
`display.py` (et le tableau de bord) peuvent réutiliser tels quels.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .models import Station, StationStatus


class InvalidPatternError(ValueError):
    """Levée quand l'expression régulière saisie par l'utilisateur est invalide."""


@dataclass(frozen=True)
class NetworkSnapshot:
    """État temps réel du réseau : date du flux `station_status` et statuts.

    `last_updated` est la date de mise à jour du flux GBFS (pas celle du
    téléchargement) : c'est elle qu'affichent `status` et `alerts`.
    """

    last_updated: datetime
    statuses: list[StationStatus]


# ---------------------------------------------------------------------------
# Résumé du réseau (velo status)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NetworkSummary:
    """Indicateurs agrégés de l'état du réseau."""

    in_service: int
    out_of_service: int
    empty: int
    full: int
    bikes: int
    docks: int

    @property
    def total_stations(self) -> int:
        """Nombre total de stations du réseau."""
        return self.in_service + self.out_of_service

    @property
    def fill_rate(self) -> float:
        """Taux de remplissage en % : vélos / (vélos + places libres)."""
        total = self.bikes + self.docks
        return self.bikes / total * 100 if total else 0.0


def compute_network_summary(statuses: Iterable[StationStatus]) -> NetworkSummary:
    """Calcule les indicateurs globaux à partir de l'état des stations.

    Les vélos, places libres et le taux de remplissage ne portent que sur les
    stations en service. Une station est « vide » ou « pleine » au sens strict
    (0 vélo, 0 place libre) ; les seuils « presque » sont réservés aux alertes.
    """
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
    paths: Iterable[Path],
    max_age_days: int,
    now: datetime | None = None,
) -> list[Path]:
    """Retourne les fichiers statiques absents ou plus vieux que `max_age_days`."""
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


# ---------------------------------------------------------------------------
# Alertes (velo alerts)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Alerts:
    """Stations à signaler, classées par type d'alerte."""

    out_of_service: list[StationStatus] = field(default_factory=list)
    almost_empty: list[StationStatus] = field(default_factory=list)
    almost_full: list[StationStatus] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        """True s'il n'y a aucune alerte."""
        return not (self.out_of_service or self.almost_empty or self.almost_full)


def compute_alerts(
    statuses: Iterable[StationStatus],
    low_bikes: int,
    low_docks: int,
) -> Alerts:
    """Classe les stations en hors service / vide ou presque / pleine ou presque.

    Les trois catégories sont exclusives : une station n'apparaît que dans une
    seule. Ordre de priorité : hors service, puis vide ou presque, puis pleine
    ou presque. Une station hors service n'est donc jamais comptée une seconde
    fois, et une petite station à la fois presque vide et presque pleine est
    classée « vide ou presque » (manquer de vélos est plus gênant pour un usager
    que manquer de places). Chaque liste est triée par numéro de station.
    """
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
    key = lambda s: _id_sort_key(s.station_id)  # noqa: E731
    return Alerts(
        out_of_service=sorted(out_of_service, key=key),
        almost_empty=sorted(almost_empty, key=key),
        almost_full=sorted(almost_full, key=key),
    )


# ---------------------------------------------------------------------------
# Recherche et liste des stations (velo station)
# ---------------------------------------------------------------------------


def strip_accents(text: str) -> str:
    """Supprime les accents : « Gare Lille Flandres » = « Gàré Lillé Flandrés »."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _id_sort_key(station_id: str) -> tuple[int, int, str]:
    """Trie les identifiants numériquement quand c'est possible (2 avant 10)."""
    if station_id.isdigit():
        return (0, int(station_id), station_id)
    return (1, 0, station_id)


def list_stations(stations: Iterable[Station]) -> list[Station]:
    """Retourne toutes les stations, triées par identifiant."""
    return sorted(stations, key=lambda s: _id_sort_key(s.station_id))


def search_stations(stations: Iterable[Station], pattern: str) -> list[Station]:
    """Cherche les stations dont le nom correspond à l'expression régulière.

    Choix de recherche :
    - insensible à la casse (`re.IGNORECASE`) ;
    - insensible aux accents (appliqué au nom ET au motif) ;
    - correspondance partielle (`re.search`) : « gare » trouve « Gare Lille Flandres ».

    Le motif n'est volontairement pas passé en minuscules : cela transformerait
    des classes comme `\\D` ou `\\S` en `\\d` ou `\\s`.

    Raises:
        InvalidPatternError: si le motif n'est pas une expression régulière valide.
    """
    try:
        regex = re.compile(strip_accents(pattern), re.IGNORECASE)
    except re.error as exc:
        raise InvalidPatternError(
            f"Expression régulière invalide « {pattern} » : {exc}"
        ) from exc
    found = [s for s in stations if regex.search(strip_accents(s.name))]
    return list_stations(found)