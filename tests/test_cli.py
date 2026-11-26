import requests

from velo.cli import main

from .conftest import URL, fausse_reponse


def creer_config(config_file, tmp_path):
    """Écrit un config.yaml qui pointe vers le faux serveur et un dossier temporaire."""
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        f'network:\n  gbfs_url: "{URL}gbfs.json"\ndata:\n  folder: "{(tmp_path / "data").as_posix()}"\n',
        encoding="utf-8",
    )


def test_init_cree_config_dossiers_et_fichiers(config_file, tmp_path, faux_reseau, routes, monkeypatch, capsys):
    # Sans config existante, init prend les valeurs par défaut : on redirige donc le "home" vers
    # tmp_path et on fait répondre le faux serveur à l'URL par défaut du manifeste.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # équivalent de HOME sous Windows
    routes["https://media.ilevia.fr/opendata/gbfs.json"] = routes[URL + "gbfs.json"]

    assert main(["init"]) == 0
    sortie = capsys.readouterr().out
    assert "Configuration créée" in sortie
    assert "OK (3 stations)" in sortie

    dossier = tmp_path / ".local" / "share" / "velo"
    assert (dossier / "vlille" / "station_information.json").exists()
    assert (dossier / "velo.log").exists()


def test_init_garde_la_config_existante(config_file, tmp_path, faux_reseau, capsys):
    creer_config(config_file, tmp_path)
    avant = config_file.read_text(encoding="utf-8")

    assert main(["init"]) == 0
    assert "conservée" in capsys.readouterr().out
    assert config_file.read_text(encoding="utf-8") == avant


def test_init_force_remplace_la_config(config_file, tmp_path, faux_reseau, routes, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    routes["https://media.ilevia.fr/opendata/gbfs.json"] = routes[URL + "gbfs.json"]
    config_file.parent.mkdir(parents=True)
    config_file.write_text("network:\n  gbfs_url: https://autre.invalid/gbfs.json\n", encoding="utf-8")

    assert main(["init", "--force"]) == 0
    assert "media.ilevia.fr" in config_file.read_text(encoding="utf-8")


def test_init_sans_reseau_ne_plante_pas(config_file, tmp_path, faux_reseau, routes, capsys):
    creer_config(config_file, tmp_path)
    routes[URL + "gbfs.json"] = requests.exceptions.ConnectionError("hors ligne")

    assert main(["init"]) == 0  # simple avertissement
    assert "WARNING" in capsys.readouterr().err
    assert (tmp_path / "data").is_dir()
    assert config_file.exists()


def test_refresh(config_file, tmp_path, faux_reseau, capsys):
    creer_config(config_file, tmp_path)
    assert main(["refresh"]) == 0
    assert "3 stations" in capsys.readouterr().out


def test_refresh_serveur_en_panne(config_file, tmp_path, faux_reseau, routes, capsys):
    creer_config(config_file, tmp_path)
    routes[URL + "gbfs.json"] = fausse_reponse(None, status=500)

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
