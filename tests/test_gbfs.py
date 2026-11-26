import os
import time

import pytest
import requests

from velo import gbfs
from velo.errors import DataError, NetworkError

from .conftest import URL, fausse_reponse, lire_json


def test_discover_feeds_repli_si_langue_absente():
    # Le manifeste ne contient que "en" alors qu'on demande "fr"
    feeds = gbfs.discover_feeds(lire_json("gbfs.json"), lang="fr")
    assert feeds["station_status"] == URL + "station_status.json"
    assert len(feeds) == 4


def test_discover_feeds_prend_la_langue_demandee():
    manifest = {"data": {"en": {"feeds": [{"name": "a", "url": "u-en"}]}, "fr": {"feeds": [{"name": "a", "url": "u-fr"}]}}}
    assert gbfs.discover_feeds(manifest, "fr") == {"a": "u-fr"}


@pytest.mark.parametrize("manifest", [{}, {"data": {}}, {"data": {"en": {}}}, {"data": "texte"}])
def test_discover_feeds_manifeste_invalide(manifest):
    with pytest.raises(DataError):
        gbfs.discover_feeds(manifest)


def test_download_static_files(cfg, faux_reseau):
    assert gbfs.download_static_files(cfg) == 3
    for nom in gbfs.STATIC_FEEDS:
        assert (cfg.network_dir / f"{nom}.json").exists()
    # le manifeste est téléchargé 3 fois (une par fichier) et station_status jamais
    appels = [c.args[0] for c in faux_reseau.call_args_list]
    assert URL + "station_status.json" not in appels


def test_flux_invalide_ne_modifie_pas_le_cache(cfg, faux_reseau, routes):
    gbfs.download_static_files(cfg)
    chemin = cfg.network_dir / "station_information.json"
    avant = chemin.read_text(encoding="utf-8")

    routes[URL + "vehicle_types.json"] = {"n_importe": "quoi"}  # ni data ni last_updated
    with pytest.raises(DataError, match="vehicle_types"):
        gbfs.download_static_files(cfg)
    assert chemin.read_text(encoding="utf-8") == avant


def test_erreur_reseau(cfg, faux_reseau, routes):
    routes[cfg.gbfs_url] = requests.exceptions.ConnectionError("pas de réseau")
    with pytest.raises(NetworkError, match="indisponible"):
        gbfs.download_static_files(cfg)


def test_code_http_different_de_200(cfg, faux_reseau, routes):
    routes[cfg.gbfs_url] = fausse_reponse(None, status=503)
    with pytest.raises(NetworkError, match="503"):
        gbfs.download_static_files(cfg)


def test_reponse_pas_json(cfg, faux_reseau, routes):
    reponse = fausse_reponse(None)
    reponse.json.side_effect = ValueError
    routes[cfg.gbfs_url] = reponse
    with pytest.raises(DataError, match="JSON"):
        gbfs.download_static_files(cfg)


def test_flux_absent_du_manifeste(cfg, faux_reseau, routes):
    routes[cfg.gbfs_url] = {"last_updated": 1, "data": {"en": {"feeds": []}}}
    with pytest.raises(DataError, match="absent du manifeste"):
        gbfs.download_static_files(cfg)


def test_load_cached_stations(cfg, faux_reseau):
    gbfs.download_static_files(cfg)
    stations = gbfs.load_cached_stations(cfg)
    assert [s.station_id for s in stations] == ["42", "43", "44"]
    assert stations[0].name == "Vauban"
    assert stations[0].capacity == 20
    assert stations[2].capacity is None


def test_load_cached_stations_sans_cache(cfg):
    with pytest.raises(DataError, match="velo refresh"):
        gbfs.load_cached_stations(cfg)


def test_load_cached_stations_fichier_corrompu(cfg):
    cfg.network_dir.mkdir(parents=True)
    (cfg.network_dir / "station_information.json").write_text("{pas du json", encoding="utf-8")
    with pytest.raises(DataError, match="illisible"):
        gbfs.load_cached_stations(cfg)


def test_station_invalide_est_ignoree(cfg, faux_reseau, routes):
    routes[URL + "station_information.json"]["data"]["stations"].append({"station_id": "1"})  # pas de nom ni de position
    gbfs.download_static_files(cfg)
    assert len(gbfs.load_cached_stations(cfg)) == 3


def test_fetch_live_status(cfg, faux_reseau):
    snapshot = gbfs.fetch_live_status(cfg)
    assert snapshot.last_updated.utcoffset() is not None  # la date a bien un fuseau horaire

    # la station 99 (nombre de vélos invalide) est ignorée
    assert [s.station_id for s in snapshot.statuses] == ["42", "43", "44"]
    s42, s43, s44 = snapshot.statuses
    assert (s42.bikes, s42.docks) == (3, 17)
    assert s43.is_empty()
    assert s44.is_out_of_service


def test_fetch_live_status_sans_last_updated(cfg, faux_reseau, routes):
    routes[URL + "station_status.json"] = {"data": {"stations": []}}
    with pytest.raises(DataError, match="last_updated"):
        gbfs.fetch_live_status(cfg)


def test_fetch_live_status_aucune_station_valide(cfg, faux_reseau, routes):
    routes[URL + "station_status.json"] = {"last_updated": 1, "data": {"stations": [{"x": 1}]}}
    with pytest.raises(DataError, match="aucun état"):
        gbfs.fetch_live_status(cfg)


def test_static_data_age(cfg, faux_reseau):
    assert gbfs.static_data_age(cfg) is None  # rien n'a été téléchargé

    gbfs.download_static_files(cfg)
    assert gbfs.static_data_age(cfg).total_seconds() < 5

    il_y_a_10_jours = time.time() - 10 * 86400
    os.utime(cfg.network_dir / "vehicle_types.json", (il_y_a_10_jours, il_y_a_10_jours))
    assert gbfs.static_data_age(cfg).days == 10  # on prend le plus ancien des trois fichiers
