"""Lecture, validation et écriture de config.yaml."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from .errors import ConfigError
from .models import NetworkConfig

LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def default_config_path() -> Path:
    """Chemin par défaut de config.yaml (~/.config/velo/config.yaml).

    La variable d'environnement VELO_CONFIG permet de le remplacer, ce qui sert
    surtout pour les tests.
    """
    env_path = os.environ.get("VELO_CONFIG")
    if env_path:
        return Path(env_path)
    return Path.home() / ".config" / "velo" / "config.yaml"


def write_default_config(path: Path | None = None, force: bool = False) -> Path:
    """Écrit le config.yaml par défaut (sans écraser sauf force) et renvoie son chemin."""
    path = path or default_config_path()
    if path.exists() and not force:
        return path

    d = NetworkConfig()  # les valeurs par défaut sont définies une seule fois, dans models.py
    data = {
        "network": {"name": d.name, "gbfs_url": d.gbfs_url},
        "data": {"folder": str(d.data_folder)},
        "refresh": {"max_age_days": d.refresh_max_age_days},
        "collect": {"interval_seconds": d.collect_interval_seconds},
        "alerts": {"low_bikes": d.low_bikes_threshold, "low_docks": d.low_docks_threshold},
        "dashboard": {"refresh_seconds": d.dashboard_refresh_seconds},
        "logging": {"level": d.logging_level},
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, sort_keys=False, allow_unicode=True)
    except OSError as exc:
        raise ConfigError(f"Impossible d'écrire la configuration {path} : {exc}") from exc
    return path


def _get_section(raw: dict, name: str) -> dict:
    """Renvoie la section `name` du YAML ({} si elle est absente)."""
    section = raw.get(name)
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise ConfigError(f"Réglage '{name}' invalide : une section est attendue.")
    return section


def _get_str(section: dict, section_name: str, key: str, default: str | None = None) -> str:
    """Lit un texte non vide. Sans valeur par défaut, le réglage est obligatoire."""
    value = section.get(key, default)
    if value is None:
        raise ConfigError(f"Réglage manquant : '{section_name}.{key}'.")
    if not isinstance(value, str) or value.strip() == "":
        raise ConfigError(f"Réglage '{section_name}.{key}' invalide : texte non vide attendu (reçu {value!r}).")
    return value.strip()


def _get_int(section: dict, section_name: str, key: str, default: int, minimum: int) -> int:
    """Lit un entier supérieur ou égal à `minimum`."""
    value = section.get(key, default)
    # En Python True est un int (True == 1), il faut donc le refuser à part
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"Réglage '{section_name}.{key}' invalide : entier attendu (reçu {value!r}).")
    if value < minimum:
        raise ConfigError(f"Réglage '{section_name}.{key}' invalide : doit être >= {minimum} (reçu {value}).")
    return value


def load_config(path: Path | None = None) -> NetworkConfig:
    """Lit et valide config.yaml. Lève ConfigError en nommant le réglage invalide."""
    path = path or default_config_path()
    if not path.exists():
        raise ConfigError(f"Configuration introuvable : {path}. Lancez d'abord `velo init`.")

    try:
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Le fichier {path} n'est pas un YAML valide : {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"Impossible de lire {path} : {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Le fichier {path} est invalide : des sections (clé: valeur) sont attendues.")

    d = NetworkConfig()
    network = _get_section(raw, "network")
    name = _get_str(network, "network", "name", d.name)
    gbfs_url = _get_str(network, "network", "gbfs_url")  # pas de valeur par défaut : obligatoire
    if not gbfs_url.startswith(("http://", "https://")):
        raise ConfigError(f"Réglage 'network.gbfs_url' invalide : URL http(s) attendue (reçu {gbfs_url!r}).")

    folder = _get_str(_get_section(raw, "data"), "data", "folder", str(d.data_folder))

    log = _get_section(raw, "logging")
    level = _get_str(log, "logging", "level", d.logging_level).upper()
    if level not in LOG_LEVELS:
        raise ConfigError(f"Réglage 'logging.level' invalide : {level!r} (choix : {', '.join(LOG_LEVELS)}).")

    refresh = _get_section(raw, "refresh")
    collect = _get_section(raw, "collect")
    alerts = _get_section(raw, "alerts")
    dashboard = _get_section(raw, "dashboard")

    return NetworkConfig(
        name=name,
        gbfs_url=gbfs_url,
        data_folder=Path(folder).expanduser(),
        refresh_max_age_days=_get_int(refresh, "refresh", "max_age_days", d.refresh_max_age_days, 1),
        collect_interval_seconds=_get_int(collect, "collect", "interval_seconds", d.collect_interval_seconds, 60),
        low_bikes_threshold=_get_int(alerts, "alerts", "low_bikes", d.low_bikes_threshold, 0),
        low_docks_threshold=_get_int(alerts, "alerts", "low_docks", d.low_docks_threshold, 0),
        dashboard_refresh_seconds=_get_int(dashboard, "dashboard", "refresh_seconds", d.dashboard_refresh_seconds, 60),
        logging_level=level,
    )


def resolve_param(cli_value: int | None, cfg_value: int | None, default: int) -> int:
    """Priorité : option CLI, puis config.yaml, puis valeur par défaut."""
    if cli_value is not None:
        return cli_value
    # On teste "is not None" et pas "if cfg_value" : 0 est une valeur valide (ex. low_bikes: 0)
    if cfg_value is not None:
        return cfg_value
    return default
