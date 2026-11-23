"""Configuration de la journalisation (console + fichier)."""

from __future__ import annotations

import logging
from pathlib import Path


def setup_logging(level_name: str, log_file: Path) -> logging.Logger:
    """Configure le logger 'velo' avec une sortie console et une sortie fichier."""
    raise NotImplementedError