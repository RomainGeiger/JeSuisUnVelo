# src/velo/models.py
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class NetworkConfig:
    """Configuration globale et parametres du reseau."""

    name: str = "V'Lille"
    gbfs_url: str = "https://media.ilevia.fr/opendata/gbfs.json"
    data_folder: Path = field(
        default_factory=lambda: Path.home() / ".local" / "share" / "velo"
    )
    refresh_max_age_days: int = 7
    collect_interval_seconds: int = 120
    low_bikes_threshold: int = 2
    low_docks_threshold: int = 2
    dashboard_refresh_seconds: int = 60
    logging_level: str = "INFO"

    @property
    def network_slug(self) -> str:
        """Retourne un nom de dossier normalise pour le reseau."""
        return "".join(c.lower() for c in self.name if c.isalnum())

    @property
    def network_dir(self) -> Path:
        """Chemin du repertoire dedie au reseau."""
        return self.data_folder / self.network_slug

    @property
    def history_dir(self) -> Path:
        """Chemin du sous-repertoire contenant les fichiers CSV."""
        return self.network_dir / "history"


@dataclass(frozen=True)
class Station:
    """Informations statiques d'une station (issue de station_information.json)."""

    station_id: str
    name: str
    lat: float
    lon: float
    capacity: int | None = None


@dataclass(frozen=True)
class StationStatus:
    """Etat temps reel ou historique d'une station."""

    station_id: str
    bikes: int
    docks: int
    is_installed: bool
    is_renting: bool
    is_returning: bool
    last_reported: datetime
    timestamp: datetime | None = None

    @property
    def is_out_of_service(self) -> bool:
        """Une station est hors service si elle n'est pas installee ou ne permet ni retrait ni retour."""
        return not (self.is_installed and self.is_renting and self.is_returning)

    def is_empty(self) -> bool:
        """True si la station est en service et a 0 velo."""
        return not self.is_out_of_service and self.bikes == 0

    def is_almost_empty(self, threshold: int) -> bool:
        """True si la station est en service et sous le seuil de velos."""
        return not self.is_out_of_service and self.bikes <= threshold

    def is_full(self) -> bool:
        """True si la station est en service et a 0 place libre."""
        return not self.is_out_of_service and self.docks == 0

    def is_almost_full(self, threshold: int) -> bool:
        """True si la station est en service et sous le seuil de places libres."""
        return not self.is_out_of_service and self.docks <= threshold

@dataclass(frozen=True)
class StatusSnapshot:
    """État de toutes les stations à un instant donné."""

    last_updated: datetime  # heure des données côté serveur (fuseau Europe/Paris)
    statuses: list[StationStatus]