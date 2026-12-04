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

    log_file.parent.mkdir(parents=True, exist_ok=True)

    # Le fichier garde tous les messages
    handler_fichier = logging.FileHandler(log_file, encoding="utf-8")
    handler_fichier.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
    logger.addHandler(handler_fichier)

    # La console affiche tout sauf les erreurs : celles-ci sont déjà affichées par la commande
    handler_console = logging.StreamHandler()
    handler_console.addFilter(lambda record: record.levelno < logging.ERROR)
    handler_console.setFormatter(logging.Formatter("%(levelname)s - %(message)s"))
    logger.addHandler(handler_console)

    return logger
