from unittest.mock import patch

import requests

from velo.cli import main

from .conftest import URL


def creer_config(config_file, tmp_path):
    """Écrit un config.yaml qui pointe vers le faux serveur et un dossier temporaire."""
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        f'network:\n  gbfs_url: "{URL}gbfs.json"\ndata:\n  folder: "{(tmp_path / "data").as_posix()}"\n',
        encoding="utf-8",
    )


def test_init_cree_config_dossiers_et_fichiers(config_file, tmp_path, faux_reseau, cfg, capsys):
    # Sans config.yaml, init écrit les valeurs par défaut : on les remplace par celles de la fixture cfg
    # (faux serveur + dossier temporaire) pour ne rien créer chez l'utilisateur.
    with patch("velo.config.DEFAUT", cfg):
        assert main(["init"]) == 0

    sortie = capsys.readouterr().out
    assert "Configuration créée" in sortie
    assert "OK (3 stations)" in sortie
    assert config_file.exists()
    assert (cfg.network_dir / "station_information.json").exists()
    assert (cfg.data_folder / "velo.log").exists()


def test_init_garde_la_config_existante(config_file, tmp_path, faux_reseau, capsys):
    creer_config(config_file, tmp_path)
    avant = config_file.read_text(encoding="utf-8")

    assert main(["init"]) == 0
    assert "conservée" in capsys.readouterr().out
    assert config_file.read_text(encoding="utf-8") == avant


def test_init_sans_reseau_garde_config_et_dossiers(config_file, tmp_path, capsys):
    creer_config(config_file, tmp_path)
    with patch("velo.gbfs.requests.get", side_effect=requests.exceptions.ConnectionError("hors ligne")):
        assert main(["init"]) == 0  # simple avertissement

    assert "WARNING" in capsys.readouterr().err
    assert (tmp_path / "data").is_dir()
    assert config_file.exists()


def test_refresh(config_file, tmp_path, faux_reseau, capsys):
    creer_config(config_file, tmp_path)
    assert main(["refresh"]) == 0
    assert "3 stations" in capsys.readouterr().out


def test_refresh_serveur_en_panne(config_file, tmp_path, capsys):
    creer_config(config_file, tmp_path)
    with patch("velo.gbfs.requests.get") as mock_get:
        mock_get.return_value.status_code = 500
        assert main(["refresh"]) == 1  # code de sortie non nul

    erreur = capsys.readouterr().err
    assert "500" in erreur
    assert "Traceback" not in erreur


def test_refresh_sans_config(config_file, capsys):
    assert main(["refresh"]) == 1
    assert "velo init" in capsys.readouterr().err


def test_refresh_config_invalide(config_file, tmp_path, capsys):
    creer_config(config_file, tmp_path)
    with open(config_file, "a", encoding="utf-8") as f:
        f.write("collect:\n  interval_seconds: 10\n")

    assert main(["refresh"]) == 1
    assert "collect.interval_seconds" in capsys.readouterr().err
