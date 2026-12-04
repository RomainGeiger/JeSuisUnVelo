"""Fixtures communes aux tests unitaires."""

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from velo.models import NetworkConfig

DATA = Path(__file__).parent / "data"
URL = "https://test.invalid/"


def lire_json(nom: str) -> dict:
    """Charge un fichier JSON de test depuis `tests/data`."""
    with open(DATA / nom, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def routes() -> dict:
    """ Contenu JSON renvoyé par le serveur GBFS simulé."""
    return {
        URL + "gbfs.json": lire_json("gbfs.json"),
        URL + "station_information.json": lire_json("station_information.json"),
        URL + "vehicle_types.json": lire_json("vehicle_types.json"),
        URL + "system_information.json": lire_json("system_information.json"),
        URL + "station_status.json": lire_json("station_status.json"),
    }


@pytest.fixture
def faux_reseau(routes):
    """Simule `requests.get` sans aucun appel réseau externe."""

    def fausse_requete(url, timeout=None):
        reponse = MagicMock()
        reponse.status_code = 200
        reponse.json.return_value = routes[url]
        return reponse

    with patch("velo.gbfs.requests.get", side_effect=fausse_requete) as mock_get:
        yield mock_get


@pytest.fixture
def cfg(tmp_path) -> NetworkConfig:
    return NetworkConfig(gbfs_url=URL + "gbfs.json", data_folder=tmp_path / "data")


@pytest.fixture
def config_file(tmp_path):
    """Redirige `default_config_path` vers un fichier `config.yaml` temporaire."""
    path = tmp_path / "config" / "config.yaml"
    with patch("velo.config.default_config_path", return_value=path):
        yield path


@pytest.fixture(autouse=True)
def reset_logger():
    """Ferme et vide les handlers du logger `velo` après chaque test."""
    yield
    logger = logging.getLogger("velo")
    for handler in logger.handlers:
        handler.close()
    logger.handlers.clear()
