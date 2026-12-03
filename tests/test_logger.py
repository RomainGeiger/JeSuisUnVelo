import logging

from velo.logger import setup_logging


def test_ecrit_dans_le_fichier(tmp_path):
    log_file = tmp_path / "logs" / "velo.log"
    logger = setup_logging("INFO", log_file)

    logger.info("bonjour é")
    assert "bonjour é" in log_file.read_text(encoding="utf-8")


def test_niveau_inconnu_donne_info(tmp_path):
    logger = setup_logging("N_IMPORTE_QUOI", tmp_path / "velo.log")
    assert logger.level == logging.INFO


def test_console_n_affiche_pas_les_erreurs(tmp_path, capsys):
    logger = setup_logging("INFO", tmp_path / "velo.log")
    logger.warning("attention")
    logger.error("echec")

    erreur = capsys.readouterr().err
    assert "attention" in erreur
    assert "echec" not in erreur  # affichée par la commande, pas par le logger
    assert "echec" in (tmp_path / "velo.log").read_text(encoding="utf-8")
