"""Fixtures communes aux tests."""

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from velo.models import NetworkConfig

DATA = Path(__file__).parent / "data"
URL = "https://test.invalid/"


def lire_json(nom: str) -> dict:
    """Lit un petit fichier JSON préparé à la main dans tests/data."""
    with open(DATA / nom, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def routes() -> dict:
    """Pour chaque URL, le contenu que renverra le faux serveur."""
    return {
        URL + "gbfs.json": lire_json("gbfs.json"),
        URL + "station_information.json": lire_json("station_information.json"),
        URL + "vehicle_types.json": lire_json("vehicle_types.json"),
        URL + "system_information.json": lire_json("system_information.json"),
        URL + "station_status.json": lire_json("station_status.json"),
    }


@pytest.fixture
def faux_reseau(routes):
    """Remplace requests.get par un faux serveur : aucun vrai appel réseau pendant les tests."""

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
    """Un config.yaml temporaire, utilisé à la place de ~/.config/velo/config.yaml."""
    path = tmp_path / "config" / "config.yaml"
    with patch("velo.cli.default_config_path", return_value=path):
        yield path


@pytest.fixture(autouse=True)
def reset_logger():
    """Retire les handlers du logger 'velo' après chaque test."""
    yield
    logger = logging.getLogger("velo")
    for handler in logger.handlers:
        handler.close()
    logger.handlers.clear()
