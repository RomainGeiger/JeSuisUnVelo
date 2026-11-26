"""Configuration de la journalisation (console + fichier)."""

from __future__ import annotations

import logging
from pathlib import Path


def setup_logging(level_name: str, log_file: Path) -> logging.Logger:
    """Configure le logger 'velo' avec une sortie console et une sortie fichier.

    Args:
        level_name: niveau de log ("DEBUG", "INFO", ...). Si le nom est inconnu, on prend INFO.
        log_file: chemin du fichier de log (le dossier est créé si besoin).

    Returns:
        Le logger configuré.
    """
    logger = logging.getLogger("velo")
    logger.setLevel(getattr(logging, level_name.upper(), logging.INFO))
    # On vide les handlers déjà présents, sinon chaque appel ajouterait des doublons
    logger.handlers.clear()

    log_file.parent.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(console_handler)

    return logger
