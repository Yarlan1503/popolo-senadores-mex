"""Helpers deterministas de exportación JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from popolo_senadores.sqlite_writer import write_sqlite
from popolo_senadores.transform import build_popolo


def write_json(data: Any, path: str | Path, *, indent: int | None = 2) -> None:
    """Escribe JSON determinista en UTF-8."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, sort_keys=True)
        f.write("\n")


def read_json(path: str | Path) -> Any:
    """Lee JSON UTF-8."""
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def export_popolo(
    db_path: str | Path,
    output_path: str | Path | None = None,
    *,
    indent: int | None = 2,
    limit_votaciones: int | None = None,
) -> dict[str, Any]:
    """Construye Popolo adaptado y opcionalmente lo escribe a JSON."""
    data = build_popolo(db_path, limit_votaciones=limit_votaciones)
    if output_path is not None:
        write_json(data, output_path, indent=indent)
    return data


def export_sqlite(
    db_path: str | Path,
    output_path: str | Path,
    *,
    limit_votaciones: int | None = None,
) -> dict[str, Any]:
    """Construye Popolo adaptado y lo escribe como SQLite relacional."""
    data = build_popolo(db_path, limit_votaciones=limit_votaciones)
    write_sqlite(data, output_path)
    return data
