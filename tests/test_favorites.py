# tests/test_favorites.py
"""Tests de velo.favorites sur de petits jeux de données écrits à la main."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from velo.favorites import (
    MAX_FAVORITES,
    FavoritesError,
    add_favorite,
    build_favorite_rows,
    favorites_path,
    load_favorites,
    remove_favorite,
    save_favorites,
)
from velo.models import Station, StationStatus

KNOWN_IDS = {str(i) for i in range(1, 21)}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return favorites_path(tmp_path / "vlille")


def test_load_missing_file_returns_empty(path: Path) -> None:
    assert load_favorites(path) == []


def test_add_then_load(path: Path) -> None:
    add_favorite(path, "3", KNOWN_IDS)
    add_favorite(path, "1", KNOWN_IDS)
    assert load_favorites(path) == ["3", "1"]


def test_add_strips_whitespace(path: Path) -> None:
    assert add_favorite(path, " 5 ", KNOWN_IDS) == ["5"]


def test_add_unknown_station_fails(path: Path) -> None:
    with pytest.raises(FavoritesError, match="inconnue"):
        add_favorite(path, "999", KNOWN_IDS)
    assert load_favorites(path) == []


def test_add_duplicate_fails(path: Path) -> None:
    add_favorite(path, "1", KNOWN_IDS)
    with pytest.raises(FavoritesError, match="déjà"):
        add_favorite(path, "1", KNOWN_IDS)
    assert load_favorites(path) == ["1"]


def test_add_eleventh_favorite_fails(path: Path) -> None:
    for i in range(1, MAX_FAVORITES + 1):
        add_favorite(path, str(i), KNOWN_IDS)
    with pytest.raises(FavoritesError, match="pleine"):
        add_favorite(path, "11", KNOWN_IDS)
    assert len(load_favorites(path)) == MAX_FAVORITES


def test_remove_then_add_when_full(path: Path) -> None:
    for i in range(1, MAX_FAVORITES + 1):
        add_favorite(path, str(i), KNOWN_IDS)
    remove_favorite(path, "1")
    assert "11" not in load_favorites(path)
    assert "11" in add_favorite(path, "11", KNOWN_IDS)


def test_remove_missing_fails(path: Path) -> None:
    with pytest.raises(FavoritesError, match="n'est pas"):
        remove_favorite(path, "1")


def test_load_corrupt_json(path: Path) -> None:
    path.parent.mkdir(parents=True)
    path.write_text("{pas du json", encoding="utf-8")
    with pytest.raises(FavoritesError, match="illisible"):
        load_favorites(path)


def test_load_wrong_format(path: Path) -> None:
    path.parent.mkdir(parents=True)
    path.write_text('{"a": 1}', encoding="utf-8")
    with pytest.raises(FavoritesError, match="format invalide"):
        load_favorites(path)


def test_load_removes_duplicates(path: Path) -> None:
    path.parent.mkdir(parents=True)
    path.write_text('["2", "1", "2"]', encoding="utf-8")
    assert load_favorites(path) == ["2", "1"]


def test_save_creates_parent_folder(path: Path) -> None:
    save_favorites(path, ["1"])
    assert path.exists()


def test_build_favorite_rows_keeps_favorites_order() -> None:
    now = datetime(2026, 11, 26, 8, 0)
    stations = [
        Station("1", "Vauban", 50.6, 3.0),
        Station("2", "Gare Lille Flandres", 50.6, 3.07),
    ]
    statuses = [
        StationStatus("1", 3, 17, True, True, True, now),
        StationStatus("2", 0, 40, True, True, True, now),
    ]
    rows = build_favorite_rows(["2", "1"], stations, statuses)
    assert [row.name for row in rows] == ["Gare Lille Flandres", "Vauban"]
    assert rows[0].status is not None
    assert rows[0].status.is_empty()


def test_build_favorite_rows_missing_status_or_name() -> None:
    rows = build_favorite_rows(["7"], [], [])
    assert rows[0].station_id == "7"
    assert rows[0].status is None
    assert "7" in rows[0].name