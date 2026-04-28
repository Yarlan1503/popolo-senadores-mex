"""Lectura read-only de la base SQLite fuente del Senado."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any


SOURCE_TABLES = ("votaciones", "votos_nominales", "senadores")
EXPECTED_COUNTS = {
    "votaciones": 4_993,
    "votos_nominales": 454_094,
    "senadores": 700,
    "distinct_senador_ids_in_votes": 737,
    "senador_ids_in_votes_without_profile": 37,
    "empty_votes": 14,
    "empty_parties": 88,
}
EXPECTED_MISSING_VOTACION_IDS = [800, 803, 1302, 2867, 3506, 3892, 4387]
EXPECTED_VOTACIONES_WITHOUT_VOTES = [408, 621, 801, 848, 3697, 3698, 3848]


def connect_readonly(db_path: str | Path) -> sqlite3.Connection:
    """Abre ``db_path`` en modo read-only robusto, sin crear archivos nuevos."""
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"No existe la base SQLite fuente: {path}")
    uri = f"{path.as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def fetch_all(
    conn: sqlite3.Connection,
    query: str,
    params: Sequence[Any] | None = None,
) -> list[sqlite3.Row]:
    """Ejecuta una consulta SELECT y devuelve filas SQLite Row."""
    return list(conn.execute(query, params or ()))


def fetch_one_value(
    conn: sqlite3.Connection,
    query: str,
    params: Sequence[Any] | None = None,
) -> Any:
    """Devuelve el primer valor de la primera fila."""
    row = conn.execute(query, params or ()).fetchone()
    return None if row is None else row[0]


def count_table(conn: sqlite3.Connection, table: str) -> int:
    """Cuenta filas de una tabla fuente conocida."""
    if table not in SOURCE_TABLES:
        raise ValueError(f"Tabla no permitida para conteo: {table}")
    return int(fetch_one_value(conn, f"SELECT COUNT(*) FROM {table}"))


def rows_by_ids(conn: sqlite3.Connection, table: str, id_column: str, ids: Iterable[int]) -> list[sqlite3.Row]:
    """Obtiene filas por IDs usando placeholders seguros."""
    if table not in SOURCE_TABLES:
        raise ValueError(f"Tabla no permitida: {table}")
    ids_list = list(ids)
    if not ids_list:
        return []
    placeholders = ",".join("?" for _ in ids_list)
    return fetch_all(
        conn,
        f"SELECT * FROM {table} WHERE {id_column} IN ({placeholders}) ORDER BY {id_column}",
        ids_list,
    )


def inspect_source(db_path: str | Path) -> dict[str, Any]:
    """Inspecciona conteos y casos edge del contrato aprobado del analista."""
    with connect_readonly(db_path) as conn:
        counts = {table: count_table(conn, table) for table in SOURCE_TABLES}
        counts["distinct_senador_ids_in_votes"] = int(
            fetch_one_value(conn, "SELECT COUNT(DISTINCT senador_id) FROM votos_nominales")
        )
        counts["senador_ids_in_votes_without_profile"] = int(
            fetch_one_value(
                conn,
                """
                SELECT COUNT(*)
                FROM (
                    SELECT DISTINCT senador_id FROM votos_nominales
                    EXCEPT
                    SELECT id FROM senadores
                )
                """,
            )
        )
        counts["empty_votes"] = int(
            fetch_one_value(conn, "SELECT COUNT(*) FROM votos_nominales WHERE COALESCE(voto, '') = ''")
        )
        counts["empty_parties"] = int(
            fetch_one_value(
                conn, "SELECT COUNT(*) FROM votos_nominales WHERE COALESCE(partido, '') = ''"
            )
        )

        max_votacion_id = int(fetch_one_value(conn, "SELECT MAX(id) FROM votaciones"))
        present_ids = {
            int(row[0]) for row in fetch_all(conn, "SELECT id FROM votaciones WHERE id BETWEEN 1 AND ?", [max_votacion_id])
        }
        missing_votacion_ids = [idx for idx in range(1, max_votacion_id + 1) if idx not in present_ids]
        votaciones_without_votes = [
            int(row[0])
            for row in fetch_all(
                conn,
                """
                SELECT id FROM votaciones
                WHERE id NOT IN (SELECT DISTINCT votacion_id FROM votos_nominales)
                ORDER BY id
                """,
            )
        ]

    expected = {
        "counts": EXPECTED_COUNTS,
        "missing_votacion_ids": EXPECTED_MISSING_VOTACION_IDS,
        "votaciones_without_votes": EXPECTED_VOTACIONES_WITHOUT_VOTES,
    }
    observed = {
        "counts": counts,
        "missing_votacion_ids": missing_votacion_ids,
        "votaciones_without_votes": votaciones_without_votes,
    }
    discrepancies = _diff_expected(observed, expected)
    return {
        "db_path": str(Path(db_path).expanduser().resolve()),
        **observed,
        "expected": expected,
        "discrepancies": discrepancies,
        "ok": not discrepancies,
    }


def _diff_expected(observed: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    discrepancies: dict[str, Any] = {}
    for key, expected_value in expected.items():
        observed_value = observed.get(key)
        if observed_value != expected_value:
            discrepancies[key] = {"observed": observed_value, "expected": expected_value}
    return discrepancies
