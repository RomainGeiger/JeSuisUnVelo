from unittest.mock import patch

import pytest
import requests

from velo import gbfs
from velo.errors import DataError, NetworkError

from .conftest import URL, lire_json


def test_discover_feeds_repli_si_langue_absente():
    # Le manifeste ne contient que "en" alors qu'on demande "fr"
    feeds = gbfs.discover_feeds(lire_json("gbfs.json"), lang="fr")
    assert feeds["station_status"] == URL + "station_status.json"
    assert len(feeds) == 4


@pytest.mark.parametrize(
    "manifest",
    [
        {},
        {"data": {}, "last_updated": 1},
        {"data": {"en": {}}, "last_updated": 1},
        {"data": [], "last_updated": 1},
    ],
)
def test_discover_feeds_manifeste_invalide(manifest):
    with pytest.raises(DataError):
        gbfs.discover_feeds(manifest)


def test_download_static_files(cfg, faux_reseau):
    assert gbfs.download_static_files(cfg) == 3
    for nom in gbfs.STATIC_FEEDS:
        assert (cfg.network_dir / f"{nom}.json").exists()


def test_flux_invalide_ne_modifie_pas_les_fichiers(cfg, faux_reseau, routes):
    gbfs.download_static_files(cfg)
    chemin = cfg.network_dir / "station_information.json"
    avant = chemin.read_text(encoding="utf-8")

    routes[URL + "vehicle_types.json"] = {"n_importe": "quoi"}  # ni data ni last_updated
    with pytest.raises(DataError, match="vehicle_types"):
        gbfs.download_static_files(cfg)
    assert chemin.read_text(encoding="utf-8") == avant


def test_erreur_reseau(cfg):
    with patch("velo.gbfs.requests.get", side_effect=requests.exceptions.ConnectionError("hors ligne")):
        with pytest.raises(NetworkError, match="indisponible"):
            gbfs.download_static_files(cfg)


def test_code_http_different_de_200(cfg):
    with patch("velo.gbfs.requests.get") as mock_get:
        mock_get.return_value.status_code = 503
        with pytest.raises(NetworkError, match="503"):
            gbfs.download_static_files(cfg)


def test_reponse_pas_json(cfg):
    with patch("velo.gbfs.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.side_effect = ValueError
        with pytest.raises(DataError, match="JSON"):
            gbfs.download_static_files(cfg)


def test_flux_absent_du_manifeste(cfg, faux_reseau, routes):
    routes[URL + "gbfs.json"] = {"last_updated": 1, "data": {"en": {"feeds": []}}}
    with pytest.raises(DataError, match="absent du manifeste"):
        gbfs.download_static_files(cfg)


def test_load_cached_stations(cfg, faux_reseau):
    gbfs.download_static_files(cfg)
    stations = gbfs.load_cached_stations(cfg)
    assert [s.station_id for s in stations] == ["42", "43", "44"]
    assert stations[0].name == "Vauban"
    assert stations[0].capacity == 20


def test_load_cached_stations_sans_fichier(cfg):
    with pytest.raises(DataError, match="velo refresh"):
        gbfs.load_cached_stations(cfg)


def test_load_cached_stations_fichier_corrompu(cfg):
    cfg.network_dir.mkdir(parents=True)
    (cfg.network_dir / "station_information.json").write_text("{pas du json", encoding="utf-8")
    with pytest.raises(DataError, match="illisible"):
        gbfs.load_cached_stations(cfg)


def test_station_invalide(cfg, faux_reseau, routes):
    routes[URL + "station_information.json"]["data"]["stations"].append({"station_id": "1"})  # pas de nom
    with pytest.raises(DataError, match="station_information"):
        gbfs.download_static_files(cfg)


def test_fetch_live_status(cfg, faux_reseau, routes):
    routes[URL + "station_status.json"]["data"]["stations"].pop()  # on retire la station invalide du fichier de test
    snapshot = gbfs.fetch_live_status(cfg)
    assert snapshot.last_updated.utcoffset() is not None  # la date a bien un décalage horaire

    s42, s43, s44 = snapshot.statuses
    assert (s42.bikes, s42.docks) == (3, 17)
    assert s43.is_empty()
    assert s44.is_out_of_service


def test_fetch_live_status_sans_last_updated(cfg, faux_reseau, routes):
    routes[URL + "station_status.json"] = {"data": {"stations": []}}
    with pytest.raises(DataError, match="last_updated"):
        gbfs.fetch_live_status(cfg)


def test_fetch_live_status_etat_invalide(cfg, faux_reseau):
    # la dernière station du fichier de test a un nombre de vélos invalide ("oops")
    with pytest.raises(DataError, match="station_status"):
        gbfs.fetch_live_status(cfg)
