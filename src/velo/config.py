"""Lecture, validation Pydantic et écriture de config.yaml."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from .errors import ConfigError
from .logger import setup_logging
from .models import NetworkConfig

INIT_GBFS_URL = "https://media.ilevia.fr/opendata/gbfs.json"
DEFAUT = NetworkConfig(gbfs_url=INIT_GBFS_URL)


class NetworkSection(BaseModel):
    name: str = DEFAUT.name
    gbfs_url: str


class DataSection(BaseModel):
    folder: str = str(DEFAUT.data_folder)


class RefreshSection(BaseModel):
    max_age_days: int = Field(default=DEFAUT.refresh_max_age_days, ge=1)


class CollectSection(BaseModel):
    interval_seconds: int = Field(default=DEFAUT.collect_interval_seconds, ge=60)


class AlertsSection(BaseModel):
    low_bikes: int = Field(default=DEFAUT.low_bikes_threshold, ge=0)
    low_docks: int = Field(default=DEFAUT.low_docks_threshold, ge=0)


class DashboardSection(BaseModel):
    refresh_seconds: int = Field(default=DEFAUT.dashboard_refresh_seconds, ge=60)


class LoggingSection(BaseModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = DEFAUT.logging_level


class ConfigFile(BaseModel):
    network: NetworkSection
    data: DataSection = DataSection()
    refresh: RefreshSection = RefreshSection()
    collect: CollectSection = CollectSection()
    alerts: AlertsSection = AlertsSection()
    dashboard: DashboardSection = DashboardSection()
    logging: LoggingSection = LoggingSection()


def default_config_path() -> Path:
    """Retourne l'emplacement par défaut `~/.config/velo/config.yaml`."""
    return Path.home() / ".config" / "velo" / "config.yaml"


def write_default_config(path: Path, force: bool = False) -> None:
    """Crée `config.yaml` avec les valeurs par défaut (sans écraser sauf `force`)."""
    if path.exists() and not force:
        return
    data = {
        "network": {"name": DEFAUT.name, "gbfs_url": DEFAUT.gbfs_url},
        "data": {"folder": str(DEFAUT.data_folder)},
        "refresh": {"max_age_days": DEFAUT.refresh_max_age_days},
        "collect": {"interval_seconds": DEFAUT.collect_interval_seconds},
        "alerts": {
            "low_bikes": DEFAUT.low_bikes_threshold,
            "low_docks": DEFAUT.low_docks_threshold,
        },
        "dashboard": {"refresh_seconds": DEFAUT.dashboard_refresh_seconds},
        "logging": {"level": DEFAUT.logging_level},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, sort_keys=False)


def load_config(path: Path) -> NetworkConfig:
    """Lit et valide `config.yaml`, ou lève `ConfigError` en nommant le réglage fautif."""
    if not path.exists():
        raise ConfigError(
            f"Configuration introuvable : {path}. Lancez d'abord `velo init`."
        )

    try:
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Le fichier {path} n'est pas un YAML valide : {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(
            f"Le fichier {path} est vide ou mal structuré : des sections sont attendues."
        )

    try:
        config = ConfigFile.model_validate(raw)
    except ValidationError as exc:
        erreur = exc.errors()[0]
        reglage = ".".join(str(part) for part in erreur["loc"])
        raise ConfigError(f"Réglage '{reglage}' invalide : {erreur['msg']}.") from exc

    return NetworkConfig(
        name=config.network.name,
        gbfs_url=config.network.gbfs_url,
        data_folder=Path(config.data.folder),
        refresh_max_age_days=config.refresh.max_age_days,
        collect_interval_seconds=config.collect.interval_seconds,
        low_bikes_threshold=config.alerts.low_bikes,
        low_docks_threshold=config.alerts.low_docks,
        dashboard_refresh_seconds=config.dashboard.refresh_seconds,
        logging_level=config.logging.level,
    )


def prepare() -> NetworkConfig:
    """Charge la configuration par défaut et initialise la journalisation."""
    cfg = load_config(default_config_path())
    setup_logging(cfg.logging_level, cfg.data_folder / "velo.log")
    return cfg


def resolve_param(cli_value: int | None, cfg_value: int | None, default: int) -> int:
    """Applique l'ordre de priorité : option CLI > config.yaml > défaut du code."""
    if cli_value is not None:
        return cli_value
    if cfg_value is not None:
        return cfg_value
    return default
