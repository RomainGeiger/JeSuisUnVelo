# src/velo/cli.py
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence


def _not_implemented_handler(args: argparse.Namespace) -> int:
    """Gestionnaire temporaire avant branchement des modules metiers."""
    print(f"Commande '{args.command}' prete (en attente d'implementation).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construit l'analyseur d'arguments principal et les 10 sous-commandes."""
    parser = argparse.ArgumentParser(
        prog="velo",
        description="Outil en ligne de commande pour le suivi des velos en libre-service.",
    )
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="COMMANDE",
    )

    # 1. velo init [--force]
    p_init = subparsers.add_parser(
        "init",
        help="Initialise la configuration et le dossier de donnees.",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Ecrase le fichier config.yaml s'il existe deja.",
    )
    p_init.set_defaults(func=_not_implemented_handler)

    # 2. velo refresh
    p_refresh = subparsers.add_parser(
        "refresh",
        help="Met a jour les fichiers statiques du reseau (stations, types de velos).",
    )
    p_refresh.set_defaults(func=_not_implemented_handler)

    # 3. velo status
    p_status = subparsers.add_parser(
        "status",
        help="Affiche le resume de l'etat du reseau en temps reel.",
    )
    p_status.set_defaults(func=_not_implemented_handler)

    # 4. velo station (search <texte> | list)
    p_station = subparsers.add_parser(
        "station",
        help="Recherche ou liste les stations du reseau.",
    )
    station_sub = p_station.add_subparsers(
        dest="station_action",
        required=True,
        metavar="ACTION",
    )
    p_station_search = station_sub.add_parser(
        "search",
        help="Cherche une station par expression reguliere sur son nom.",
    )
    p_station_search.add_argument("text", help="Texte ou motif regex a rechercher.")
    p_station_search.set_defaults(func=_not_implemented_handler)

    p_station_list = station_sub.add_parser(
        "list",
        help="Liste toutes les stations du reseau.",
    )
    p_station_list.set_defaults(func=_not_implemented_handler)

    # 5. velo favorites [add <id> | remove <id>]
    p_fav = subparsers.add_parser(
        "favorites",
        help="Affiche ou gere les stations favorites (10 maximum).",
    )
    p_fav.set_defaults(func=_not_implemented_handler, fav_action="list")
    fav_sub = p_fav.add_subparsers(dest="fav_action", metavar="ACTION")

    p_fav_add = fav_sub.add_parser("add", help="Ajoute une station aux favoris.")
    p_fav_add.add_argument("station_id", help="Identifiant de la station.")
    p_fav_add.set_defaults(func=_not_implemented_handler)

    p_fav_remove = fav_sub.add_parser("remove", help="Retire une station des favoris.")
    p_fav_remove.add_argument("station_id", help="Identifiant de la station.")
    p_fav_remove.set_defaults(func=_not_implemented_handler)

    # 6. velo alerts [--low-bikes N] [--low-docks N]
    p_alerts = subparsers.add_parser(
        "alerts",
        help="Liste les stations hors service, vides ou pleines.",
    )
    p_alerts.add_argument(
        "--low-bikes",
        type=int,
        default=None,
        metavar="N",
        help="Seuil de velos disponibles (remplace config.yaml).",
    )
    p_alerts.add_argument(
        "--low-docks",
        type=int,
        default=None,
        metavar="N",
        help="Seuil de places libres (remplace config.yaml).",
    )
    p_alerts.set_defaults(func=_not_implemented_handler)

    # 7. velo dashboard [--refresh SECONDES]
    p_dash = subparsers.add_parser(
        "dashboard",
        help="Affiche le tableau de bord temps reel.",
    )
    p_dash.add_argument(
        "--refresh",
        type=int,
        default=None,
        metavar="SECONDES",
        help="Intervalle de mise a jour en secondes (minimum 60).",
    )
    p_dash.set_defaults(func=_not_implemented_handler)

    # 8. velo collect [--interval S] (--duration D | --until DT | --once)
    p_collect = subparsers.add_parser(
        "collect",
        help="Enregistre periodiquement l'etat des stations au format CSV.",
    )
    p_collect.add_argument(
        "--interval",
        type=int,
        default=None,
        metavar="SECONDES",
        help="Secondes entre deux releves (minimum 60).",
    )
    stop_group = p_collect.add_mutually_exclusive_group()
    stop_group.add_argument(
        "--duration",
        type=str,
        default=None,
        metavar="DUREE",
        help="Arret automatique apres une duree (ex: 3h, 45m).",
    )
    stop_group.add_argument(
        "--until",
        type=str,
        default=None,
        metavar="AAAA-MM-JJ HH:MM",
        help="Arret automatique a une date et heure donnees.",
    )
    stop_group.add_argument(
        "--once",
        action="store_true",
        help="Effectue un seul releve puis quitte.",
    )
    p_collect.set_defaults(func=_not_implemented_handler)

    # 9. velo history [--from AAAA-MM-JJ] [--to AAAA-MM-JJ]
    p_history = subparsers.add_parser(
        "history",
        help="Affiche les periodes et releves enregistres.",
    )
    p_history.add_argument(
        "--from",
        dest="date_from",
        type=str,
        default=None,
        metavar="AAAA-MM-JJ",
        help="Date de debut de filtrage.",
    )
    p_history.add_argument(
        "--to",
        dest="date_to",
        type=str,
        default=None,
        metavar="AAAA-MM-JJ",
        help="Date de fin de filtrage.",
    )
    p_history.set_defaults(func=_not_implemented_handler)

    # 10. velo query / query-metric METRIQUE ...
    p_query = subparsers.add_parser(
        "query",
        aliases=["query-metric"],
        help="Analyse statistique de l'historique collecte.",
    )
    p_query.add_argument(
        "metrics",
        nargs="+",
        choices=["avg_bikes", "avg_docks", "empty_rate", "full_rate"],
        metavar="METRIQUE",
        help="Metriques a calculer (avg_bikes, avg_docks, empty_rate, full_rate).",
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
        help="Critere de regroupement des resultats.",
    )
    p_query.add_argument(
        "--top",
        type=int,
        default=None,
        metavar="N",
        help="Limite l'affichage aux N premiers resultats.",
    )
    p_query.set_defaults(func=_not_implemented_handler)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entree principal declare dans pyproject.toml."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
