import pytest
import yaml

from velo.config import load_config, resolve_param, write_default_config
from velo.errors import ConfigError

MINIMAL = "network:\n  gbfs_url: https://exemple.invalid/gbfs.json\n"


def ecrire(path, texte):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(texte, encoding="utf-8")
    return path


def test_config_par_defaut_est_valide(tmp_path):
    path = write_default_config(tmp_path / "config.yaml")
    with open(path, encoding="utf-8") as f:
        assert yaml.safe_load(f)["network"]["name"] == "V'Lille"

    cfg = load_config(path)
    assert cfg.collect_interval_seconds == 120
    assert cfg.network_slug == "vlille"


def test_write_default_ecrase_seulement_avec_force(tmp_path):
    path = ecrire(tmp_path / "config.yaml", "mon contenu")

    write_default_config(path)
    assert path.read_text(encoding="utf-8") == "mon contenu"

    write_default_config(path, force=True)
    assert "network" in path.read_text(encoding="utf-8")


def test_fichier_absent(tmp_path):
    with pytest.raises(ConfigError, match="velo init"):
        load_config(tmp_path / "absent.yaml")


def test_yaml_corrompu(tmp_path):
    path = ecrire(tmp_path / "config.yaml", "network: [pas fermé\n  - : :")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(path)


def test_config_minimale_utilise_les_valeurs_par_defaut(tmp_path):
    cfg = load_config(ecrire(tmp_path / "config.yaml", MINIMAL))
    assert cfg.name == "V'Lille"
    assert cfg.low_bikes_threshold == 2
    assert cfg.dashboard_refresh_seconds == 60


def test_gbfs_url_obligatoire(tmp_path):
    with pytest.raises(ConfigError, match="network.gbfs_url"):
        load_config(ecrire(tmp_path / "config.yaml", "network:\n  name: X\n"))


@pytest.mark.parametrize(
    "ajout, reglage",
    [
        ("collect:\n  interval_seconds: 10\n", "collect.interval_seconds"),
        ("collect:\n  interval_seconds: abc\n", "collect.interval_seconds"),
        ("collect:\n  interval_seconds: 90.5\n", "collect.interval_seconds"),
        ("collect:\n  interval_seconds: true\n", "collect.interval_seconds"),
        ("dashboard:\n  refresh_seconds: 10\n", "dashboard.refresh_seconds"),
        ("alerts:\n  low_bikes: -1\n", "alerts.low_bikes"),
        ("alerts:\n  low_docks: deux\n", "alerts.low_docks"),
        ("refresh:\n  max_age_days: 0\n", "refresh.max_age_days"),
        ("logging:\n  level: BAVARD\n", "logging.level"),
        ("data:\n  folder: 12\n", "data.folder"),
        ("collect: 5\n", "collect"),
    ],
)
def test_valeur_invalide_nomme_le_reglage(tmp_path, ajout, reglage):
    path = ecrire(tmp_path / "config.yaml", MINIMAL + ajout)
    with pytest.raises(ConfigError, match=reglage):
        load_config(path)


def test_valeurs_personnalisees(tmp_path):
    texte = MINIMAL + "collect:\n  interval_seconds: 300\nlogging:\n  level: debug\n"
    cfg = load_config(ecrire(tmp_path / "config.yaml", texte))
    assert cfg.collect_interval_seconds == 300
    assert cfg.logging_level == "DEBUG"


@pytest.mark.parametrize(
    "cli, cfg, defaut, attendu",
    [
        (5, 2, 1, 5),  # l'option de la commande gagne
        (None, 2, 1, 2),  # sinon config.yaml
        (None, None, 1, 1),  # sinon la valeur par défaut
        (0, 2, 1, 0),  # 0 est une vraie valeur
    ],
)
def test_resolve_param(cli, cfg, defaut, attendu):
    assert resolve_param(cli, cfg, defaut) == attendu
