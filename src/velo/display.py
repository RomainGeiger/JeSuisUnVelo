# src/velo/display.py
"""Affichage terminal (Rich) : aucun calcul, uniquement de la mise en forme.

Chaque fonction `render_*` retourne un élément Rich (table, texte ou groupe).
La CLI l'affiche avec `Console.print`, et le tableau de bord peut l'assembler
avec d'autres éléments dans un même écran.

Les noms de stations sont toujours insérés via `Text` (et non via du balisage
Rich) : un nom contenant des crochets ne peut donc pas casser l'affichage.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text

from .favorites import FavoriteRow
from .models import Station, StationStatus
from .realtime import Alerts, NetworkSummary

DATE_FORMAT = "%d/%m/%Y à %H:%M"


def format_datetime(value: datetime) -> str:
    """Formate une date comme dans l'énoncé : 16/11/2026 à 12:05."""
    return value.strftime(DATE_FORMAT)


def render_header(network_name: str, label: str, updated_at: datetime) -> Text:
    """En-tête commun : « V'Lille - données du 16/11/2026 à 12:05 »."""
    return Text(
        f"{network_name} - {label} du {format_datetime(updated_at)}", style="bold"
    )


def render_warning(message: str) -> Text:
    """Message d'avertissement (résultat à interpréter avec prudence)."""
    return Text(f"Avertissement : {message}", style="yellow")


def render_stale_warning(max_age_days: int) -> Text:
    """Avertissement : les fichiers statiques sont trop anciens."""
    return render_warning(
        f"les données du réseau datent de plus de {max_age_days} jours. "
        "Lance `velo refresh` pour les mettre à jour."
    )


# ---------------------------------------------------------------------------
# velo status
# ---------------------------------------------------------------------------


def render_status(
    network_name: str, updated_at: datetime, summary: NetworkSummary
) -> RenderableType:
    """Résumé de l'état du réseau (velo status)."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    out_style = "red" if summary.out_of_service else ""
    grid.add_row(
        "Stations",
        Text.assemble(
            "en service ",
            (f"{summary.in_service} / {summary.total_stations}", "green"),
            "   hors service ",
            (str(summary.out_of_service), out_style),
        ),
    )
    grid.add_row(
        "",
        Text.assemble(
            "vides ",
            (str(summary.empty), "yellow" if summary.empty else ""),
            "   pleines ",
            (str(summary.full), "yellow" if summary.full else ""),
        ),
    )
    grid.add_row(
        "Vélos",
        Text(f"disponibles {summary.bikes}   places libres {summary.docks}"),
    )
    grid.add_row("", Text(f"taux de remplissage {summary.fill_rate:.0f} %"))
    return Group(render_header(network_name, "données", updated_at), grid)


# ---------------------------------------------------------------------------
# velo station search / list
# ---------------------------------------------------------------------------


def render_stations(stations: Sequence[Station]) -> RenderableType:
    """Tableau des stations avec leur identifiant (search et list)."""
    if not stations:
        return Text("Aucune station ne correspond.", style="yellow")
    table = Table()
    table.add_column("ID", justify="right")
    table.add_column("Station")
    for station in stations:
        table.add_row(Text(station.station_id), Text(station.name))
    return table


# ---------------------------------------------------------------------------
# velo favorites
# ---------------------------------------------------------------------------


def _with_delta(value: int, previous: int | None) -> Text:
    """Valeur suivie de son évolution, par exemple « 3 (+2) »."""
    text = Text(str(value))
    if previous is not None and value != previous:
        diff = value - previous
        text.append(f" ({diff:+d})", style="green" if diff > 0 else "red")
    return text


def _state_label(status: StationStatus) -> Text:
    """Étiquette d'état d'une station : hors service, vide, pleine ou rien."""
    if status.is_out_of_service:
        return Text("hors service", style="red")
    if status.is_empty():
        return Text("vide", style="yellow")
    if status.is_full():
        return Text("pleine", style="yellow")
    return Text("")


def render_favorites(
    rows: Sequence[FavoriteRow],
    previous: Mapping[str, StationStatus] | None = None,
) -> RenderableType:
    """Tableau des stations favorites.

    Si `previous` est fourni (état précédent, indexé par identifiant de
    station), l'évolution des vélos et des places est affichée à côté des
    valeurs : c'est ce qu'utilise le tableau de bord.
    """
    if not rows:
        return Text(
            "Aucun favori pour le moment.\n"
            "Cherche une station : velo station search <texte>\n"
            "Ajoute-la aux favoris : velo favorites add <id>"
        )
    table = Table()
    table.add_column("ID", justify="right")
    table.add_column("Station")
    table.add_column("Vélos", justify="right")
    table.add_column("Places", justify="right")
    table.add_column("État")
    for row in rows:
        if row.status is None:
            table.add_row(
                Text(row.station_id),
                Text(row.name),
                Text("-"),
                Text("-"),
                Text("indisponible", style="dim"),
            )
            continue
        before = (previous or {}).get(row.station_id)
        table.add_row(
            Text(row.station_id),
            Text(row.name),
            _with_delta(row.status.bikes, before.bikes if before else None),
            _with_delta(row.status.docks, before.docks if before else None),
            _state_label(row.status),
        )
    return table


# ---------------------------------------------------------------------------
# velo alerts
# ---------------------------------------------------------------------------


def _station_label(station_id: str, names: Mapping[str, str]) -> str:
    """« 43 Gare Lille Flandres », ou « 43 » si le nom est inconnu."""
    name = names.get(station_id)
    return f"{station_id} {name}" if name else station_id


def _alert_line(
    statuses: Sequence[StationStatus],
    names: Mapping[str, str],
    detail: str | None,
) -> Text:
    """Liste de stations séparées par des virgules, avec un détail optionnel.

    `detail` vaut « bikes » ou « docks » pour ajouter le nombre concerné,
    par exemple « 43 Gare Lille Flandres (0) » ou « 18 Rihour (0 place) ».
    """
    line = Text()
    for index, status in enumerate(statuses):
        if index:
            line.append(", ")
        line.append(_station_label(status.station_id, names))
        if detail == "bikes":
            line.append(f" ({status.bikes})")
        elif detail == "docks":
            unit = "place" if status.docks <= 1 else "places"
            line.append(f" ({status.docks} {unit})")
    return line


def render_alerts(
    network_name: str,
    updated_at: datetime,
    alerts: Alerts,
    names: Mapping[str, str],
) -> RenderableType:
    """Alertes du réseau, classées par type (velo alerts).

    `names` associe un identifiant de station à son nom.
    """
    header = render_header(network_name, "alertes", updated_at)
    if alerts.is_empty:
        return Group(header, Text("Aucune alerte.", style="green"))
    grid = Table.grid(padding=(0, 2))
    grid.add_column(no_wrap=True)
    grid.add_column(ratio=1)
    categories = (
        ("Hors service", "red", alerts.out_of_service, None),
        ("Vide ou presque", "yellow", alerts.almost_empty, "bikes"),
        ("Pleine ou presque", "yellow", alerts.almost_full, "docks"),
    )
    for label, style, statuses, detail in categories:
        if statuses:
            grid.add_row(
                Text(f"{label} ({len(statuses)})", style=f"bold {style}"),
                _alert_line(statuses, names, detail),
            )
    return Group(header, grid)