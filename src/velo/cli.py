"""Analyseur de ligne de commande (`argparse`) et point d'entrée `velo`."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from .collect import cmd_collect
from .commands import (
    cmd_alerts,
    cmd_favorites,
    cmd_init,
    cmd_refresh,
    cmd_station,
    cmd_status,
)
from .errors import VeloError
from .history import cmd_history

logger = logging.getLogger("velo.cli")


def _not_implemented_handler(args: argparse.Namespace) -> int:
    """Gestionnaire d'attente pour les commandes du Membre 4."""
    print(f"Commande '{args.command}' pas encore implémentée.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construit le parseur principal et les sous-commandes de `velo`."""
    parser = argparse.ArgumentParser(
        prog="velo",
        description="Suivi en ligne de commande du réseau de vélos en libre-service.",
    )
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="COMMANDE",
    )

    p_init = subparsers.add_parser(
        "init",
        help="Initialise la configuration et le dossier de données.",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Écrase config.yaml s'il existe déjà.",
    )
    p_init.set_defaults(func=cmd_init)

    p_refresh = subparsers.add_parser(
        "refresh",
        help="Met à jour les données statiques du réseau.",
    )
    p_refresh.set_defaults(func=cmd_refresh)

    p_status = subparsers.add_parser(
        "status",
        help="Affiche le résumé de l'état du réseau en temps réel.",
    )
    p_status.set_defaults(func=cmd_status)

    p_station = subparsers.add_parser(
        "station",
        help="Recherche ou liste les stations du réseau.",
    )
    station_sub = p_station.add_subparsers(
        dest="station_action",
        required=True,
        metavar="ACTION",
    )
    p_station_search = station_sub.add_parser(
        "search",
        help="Cherche une station par expression régulière sur son nom.",
    )
    p_station_search.add_argument("text", help="Texte ou motif regex à rechercher.")
    p_station_search.set_defaults(func=cmd_station)

    p_station_list = station_sub.add_parser(
        "list",
        help="Liste toutes les stations du réseau.",
    )
    p_station_list.set_defaults(func=cmd_station)

    p_fav = subparsers.add_parser(
        "favorites",
        help="Affiche, ajoute ou retire des stations favorites.",
    )
    p_fav.set_defaults(func=cmd_favorites, fav_action="list")
    fav_sub = p_fav.add_subparsers(dest="fav_action", metavar="ACTION")

    p_fav_add = fav_sub.add_parser("add", help="Ajoute une station aux favoris.")
    p_fav_add.add_argument("station_id", help="Identifiant de la station.")
    p_fav_add.set_defaults(func=cmd_favorites)

    p_fav_remove = fav_sub.add_parser("remove", help="Retire une station des favoris.")
    p_fav_remove.add_argument("station_id", help="Identifiant de la station.")
    p_fav_remove.set_defaults(func=cmd_favorites)

    p_alerts = subparsers.add_parser(
        "alerts",
        help="Liste les stations hors service, presque vides ou presque pleines.",
    )
    p_alerts.add_argument(
        "--low-bikes",
        type=int,
        default=None,
        metavar="N",
        help="Seuil de vélos disponibles.",
    )
    p_alerts.add_argument(
        "--low-docks",
        type=int,
        default=None,
        metavar="N",
        help="Seuil de places libres.",
    )
    p_alerts.set_defaults(func=cmd_alerts)

    p_dash = subparsers.add_parser(
        "dashboard",
        help="Tableau de bord du réseau mis à jour en temps réel.",
    )
    p_dash.add_argument(
        "--refresh",
        type=int,
        default=None,
        metavar="SECONDES",
        help="Intervalle de mise à jour en secondes (minimum 60).",
    )
    p_dash.set_defaults(func=_not_implemented_handler)

    p_collect = subparsers.add_parser(
        "collect",
        help="Enregistre l'état des stations à intervalle régulier.",
    )
    p_collect.add_argument(
        "--interval",
        type=int,
        default=None,
        metavar="SECONDES",
        help="Secondes entre deux relevés (minimum 60).",
    )
    stop_group = p_collect.add_mutually_exclusive_group()
    stop_group.add_argument(
        "--duration",
        type=str,
        default=None,
        metavar="DUREE",
        help="Arrêt automatique après une durée (ex: 3h, 45m).",
    )
    stop_group.add_argument(
        "--until",
        type=str,
        default=None,
        metavar="AAAA-MM-JJ HH:MM",
        help="Arrêt automatique à une date et heure données.",
    )
    stop_group.add_argument(
        "--once",
        action="store_true",
        help="Enregistre un seul relevé puis quitte.",
    )
    p_collect.set_defaults(func=cmd_collect)

    p_history = subparsers.add_parser(
        "history",
        help="Affiche les périodes et relevés enregistrés.",
    )
    p_history.add_argument(
        "--from",
        dest="date_from",
        type=str,
        default=None,
        metavar="AAAA-MM-JJ",
        help="Date de début.",
    )
    p_history.add_argument(
        "--to",
        dest="date_to",
        type=str,
        default=None,
        metavar="AAAA-MM-JJ",
        help="Date de fin.",
    )
    p_history.set_defaults(func=cmd_history)

    p_query = subparsers.add_parser(
        "query",
        help="Analyse l'historique enregistré.",
    )
    p_query.add_argument(
        "--metric",
        dest="metrics",
        required=True,
        nargs="+",
        choices=["avg_bikes", "avg_docks", "empty_rate", "full_rate"],
        metavar="METRIQUE",
        help="Métriques à calculer (avg_bikes, avg_docks, empty_rate, full_rate).",
    )
    p_query.add_argument("--date", type=str, default=None, metavar="AAAA-MM-JJ")
    p_query.add_argument("--from", dest="date_from", type=str, default=None)
    p_query.add_argument("--to", dest="date_to", type=str, default=None)
    p_query.add_argument("--period", type=int, nargs="+", default=None, metavar="N")
    p_query.add_argument("--days", type=str, default=None)
    p_query.add_argument("--hours", type=str, default=None)
    p_query.add_argument("--station", type=str, default=None, metavar="ID")
    p_query.add_argument(
        "--by",
        choices=["station", "hour", "weekday", "day"],
        default=None,
        help="Regroupement des résultats.",
    )
    p_query.add_argument(
        "--top",
        type=int,
        default=None,
        metavar="N",
        help="N'affiche que les N premiers résultats.",
    )
    p_query.set_defaults(func=_not_implemented_handler)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Exécute la commande demandée et intercepte proprement les erreurs métier."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except VeloError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        if logging.getLogger("velo").hasHandlers():
            logger.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
