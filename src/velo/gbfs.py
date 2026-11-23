"""Seul module qui connaît le format GBFS et qui accède au réseau."""

from __future__ import annotations

from datetime import timedelta

from .models import NetworkConfig, Station, StatusSnapshot


def download_static_files(cfg: NetworkConfig) -> int:
    """Télécharge les 3 fichiers rares, les enregistre et renvoie le nombre de stations."""
    raise NotImplementedError


def load_cached_stations(cfg: NetworkConfig) -> list[Station]:
    """Lit station_information.json en cache (jamais le réseau)."""
    raise NotImplementedError


def fetch_live_status(cfg: NetworkConfig) -> StatusSnapshot:
    """Télécharge station_status et renvoie les états avec leur last_updated."""
    raise NotImplementedError


def static_data_age(cfg: NetworkConfig) -> timedelta | None:
    """Âge des fichiers rares, ou None s'ils n'existent pas encore."""
    raise NotImplementedError