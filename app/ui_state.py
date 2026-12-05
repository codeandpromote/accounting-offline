"""Persist small UI preferences next to the DB on the pendrive.

Right now: table column widths keyed by (page, table). Keep this file *very*
small — it lives next to accounting.db and is written often."""
from __future__ import annotations
import json
import os
from typing import Any

from . import paths


def _path() -> str:
    return os.path.join(paths.data_dir(), "ui.json")


def _load() -> dict:
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(state: dict) -> None:
    try:
        tmp = _path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(tmp, _path())
    except OSError:
        pass


def save_column_widths(key: str, widths: list[int]) -> None:
    s = _load(); s.setdefault("col_widths", {})[key] = widths; _save(s)


def load_column_widths(key: str) -> list[int] | None:
    return _load().get("col_widths", {}).get(key)


def get_theme() -> str:
    """Return 'light' or 'dark'; defaults to 'light'."""
    v = _load().get("theme", "light")
    return "dark" if v == "dark" else "light"


def set_theme(mode: str) -> None:
    s = _load(); s["theme"] = "dark" if mode == "dark" else "light"; _save(s)


def attach_column_persistence(table, key: str) -> None:
    """Wire a QTableWidget to persist its column widths on change, and restore
    them on construction."""
    from PySide6 import QtWidgets
    saved = load_column_widths(key)
    if saved and len(saved) == table.columnCount():
        for i, w in enumerate(saved):
            if w > 0:
                table.setColumnWidth(i, w)
    hh = table.horizontalHeader()
    def _save_now(*_):
        widths = [table.columnWidth(i) for i in range(table.columnCount())]
        save_column_widths(key, widths)
    hh.sectionResized.connect(_save_now)
