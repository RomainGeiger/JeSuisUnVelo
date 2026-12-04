"""Modèles de données partagés entre les modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class NetworkConfig:
    """Configuration validée de l'application et du réseau."""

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
        """Nom de sous-dossier normalisé pour le réseau."""
        return "".join(c.lower() for c in self.name if c.isalnum())

    @property
    def network_dir(self) -> Path:
        """Dossier contenant les fichiers du réseau."""
        return self.data_folder / self.network_slug

    @property
    def history_dir(self) -> Path:
        """Sous-dossier contenant les relevés CSV quotidiens."""
        return self.network_dir / "history"


@dataclass(frozen=True)
class Station:
    """Informations statiques d'une station."""

    station_id: str
    name: str
    lat: float
    lon: float
    capacity: int | None = None


@dataclass(frozen=True)
class StationStatus:
    """État d'une station à un instant donné."""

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
        """Vrai si la station n'est pas installée ou ne permet pas location et retour."""
        return not (self.is_installed and self.is_renting and self.is_returning)

    def is_empty(self) -> bool:
        """Vrai si la station est en service et n'a aucun vélo."""
        return not self.is_out_of_service and self.bikes == 0

    def is_almost_empty(self, threshold: int) -> bool:
        """Vrai si la station est en service et au plus à `threshold` vélos."""
        return not self.is_out_of_service and self.bikes <= threshold

    def is_full(self) -> bool:
        """Vrai si la station est en service et n'a aucune place libre."""
        return not self.is_out_of_service and self.docks == 0

    def is_almost_full(self, threshold: int) -> bool:
        """Vrai si la station est en service et au plus à `threshold` places libres."""
        return not self.is_out_of_service and self.docks <= threshold


@dataclass(frozen=True)
class StatusSnapshot:
    """Relevé complet de l'état des stations d'un réseau."""

    last_updated: datetime
    statuses: list[StationStatus]
