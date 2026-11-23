"""Lecture, validation et écriture de config.yaml."""

from __future__ import annotations

from pathlib import Path

from .models import NetworkConfig


def default_config_path() -> Path:
    """Chemin par défaut de config.yaml."""
    raise NotImplementedError


def write_default_config(path: Path | None = None, force: bool = False) -> Path:
    """Écrit le config.yaml par défaut (sans écraser sauf force) et renvoie son chemin."""
    raise NotImplementedError


def load_config(path: Path | None = None) -> NetworkConfig:
    """Lit et valide config.yaml. Lève ConfigError en nommant le réglage invalide."""
    raise NotImplementedError


def resolve_param(cli_value: int | None, cfg_value: int, default: int) -> int:
    """Priorité : option CLI, puis config.yaml, puis valeur par défaut."""
    raise NotImplementedError