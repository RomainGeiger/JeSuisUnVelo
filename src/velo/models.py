"""Modèles de données partagés entre les modules."""

from datetime import datetime
from pathlib import Path


class NetworkConfig:
    """Configuration validée de l'application et du réseau."""

    def __init__(
        self,
        name: str = "V'Lille",
        gbfs_url: str = "https://media.ilevia.fr/opendata/gbfs.json",
        data_folder: Path | None = None,
        refresh_max_age_days: int = 7,
        collect_interval_seconds: int = 120,
        low_bikes_threshold: int = 2,
        low_docks_threshold: int = 2,
        dashboard_refresh_seconds: int = 60,
        logging_level: str = "INFO",
    ) -> None:
        if data_folder is None:
            data_folder = Path.home() / ".local" / "share" / "velo"
        self.name = name
        self.gbfs_url = gbfs_url
        self.data_folder = data_folder
        self.refresh_max_age_days = refresh_max_age_days
        self.collect_interval_seconds = collect_interval_seconds
        self.low_bikes_threshold = low_bikes_threshold
        self.low_docks_threshold = low_docks_threshold
        self.dashboard_refresh_seconds = dashboard_refresh_seconds
        self.logging_level = logging_level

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


class Station:
    """Informations statiques d'une station."""

    def __init__(
        self, station_id: str, name: str, lat: float, lon: float, capacity: int | None = None
    ) -> None:
        self.station_id = station_id
        self.name = name
        self.lat = lat
        self.lon = lon
        self.capacity = capacity


class StationStatus:
    """État d'une station à un instant donné."""

    def __init__(
        self,
        station_id: str,
        bikes: int,
        docks: int,
        is_installed: bool,
        is_renting: bool,
        is_returning: bool,
        last_reported: datetime,
        timestamp: datetime | None = None,
    ) -> None:
        self.station_id = station_id
        self.bikes = bikes
        self.docks = docks
        self.is_installed = is_installed
        self.is_renting = is_renting
        self.is_returning = is_returning
        self.last_reported = last_reported
        self.timestamp = timestamp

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


class StatusSnapshot:
    """Relevé complet de l'état des stations d'un réseau."""

    def __init__(self, last_updated: datetime, statuses: list[StationStatus]) -> None:
        self.last_updated = last_updated
        self.statuses = statuses
