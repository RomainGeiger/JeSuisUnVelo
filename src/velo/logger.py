"""Configuration de la journalisation vers la console et le fichier de log."""

from __future__ import annotations

import logging
from pathlib import Path


def setup_logging(level_name: str, log_file: Path) -> logging.Logger:
    """Configure le logger `velo` avec sortie fichier et sortie console."""
    logger = logging.getLogger("velo")
    logger.setLevel(getattr(logging, level_name.upper(), logging.INFO))
    if logger.handlers:
        return logger

    log_file.parent.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.addFilter(lambda record: record.levelno < logging.ERROR)
    console_handler.setFormatter(logging.Formatter("%(levelname)s - %(message)s"))
    logger.addHandler(console_handler)

    return logger
