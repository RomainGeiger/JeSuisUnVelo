import logging

from velo.logger import setup_logging


def test_ecrit_dans_le_fichier_sans_doublon_de_handlers(tmp_path):
    log_file = tmp_path / "logs" / "velo.log"
    setup_logging("INFO", log_file)
    logger = setup_logging("DEBUG", log_file)  # deuxième appel

    assert len(logger.handlers) == 2  # un fichier + la console
    assert logger.level == logging.DEBUG

    logger.info("bonjour é")
    assert "bonjour é" in log_file.read_text(encoding="utf-8")


def test_niveau_inconnu_donne_info(tmp_path):
    logger = setup_logging("N_IMPORTE_QUOI", tmp_path / "velo.log")
    assert logger.level == logging.INFO
