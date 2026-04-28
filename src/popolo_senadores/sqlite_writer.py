"""Writer SQLite para la representación Popolo adaptada del Senado."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

ORGANIZATION_CLASSIFICATIONS = ("legislature", "legislative_term", "party")
VOTE_OPTIONS = ("yes", "no", "abstain", "absent_official_commission", "unknown")


def write_sqlite(data: dict[str, Any], output_path: str | Path) -> None:
    """Escribe una base SQLite relacional desde Popolo adaptado ya transformado.

    La función no reinterpreta la fuente Senado: consume únicamente ``data`` y
    materializa las relaciones principales con claves foráneas. Las extensiones
    Popolo/locales quedan en columnas JSON auxiliares.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(tmp_path)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        with conn:
            _create_schema(conn)
            _insert_metadata(conn, data.get("metadata", {}))
            _insert_persons(conn, _collection(data, "persons"))
            _insert_organizations(conn, _collection(data, "organizations"))
            _insert_memberships(conn, _collection(data, "memberships"))
            _insert_vote_events(conn, _collection(data, "vote_events"))
            _insert_votes(conn, _collection(data, "votes"))
            violations = conn.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise ValueError(f"SQLite export contiene FKs inválidas: {violations!r}")
        conn.close()
        path.unlink(missing_ok=True)
        tmp_path.replace(path)
    except Exception:
        conn.close()
        tmp_path.unlink(missing_ok=True)
        raise


def _create_schema(conn: sqlite3.Connection) -> None:
    org_values = _sql_values(ORGANIZATION_CLASSIFICATIONS)
    vote_values = _sql_values(VOTE_OPTIONS)
    conn.executescript(
        f"""
        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL CHECK (json_valid(value_json))
        );

        CREATE TABLE persons (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL CHECK (name <> ''),
            gender TEXT,
            identifiers_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(identifiers_json)),
            extras_json TEXT CHECK (extras_json IS NULL OR json_valid(extras_json)),
            sources_json TEXT CHECK (sources_json IS NULL OR json_valid(sources_json)),
            other_names_json TEXT CHECK (other_names_json IS NULL OR json_valid(other_names_json))
        );

        CREATE TABLE organizations (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL CHECK (name <> ''),
            classification TEXT NOT NULL CHECK (classification IN ({org_values})),
            parent_id TEXT REFERENCES organizations(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            identifiers_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(identifiers_json))
        );

        CREATE TABLE memberships (
            id TEXT PRIMARY KEY,
            person_id TEXT NOT NULL REFERENCES persons(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            organization_id TEXT NOT NULL REFERENCES organizations(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            role TEXT,
            label TEXT
        );

        CREATE TABLE vote_events (
            id TEXT PRIMARY KEY,
            label TEXT NOT NULL CHECK (label <> ''),
            date TEXT,
            organization_id TEXT NOT NULL REFERENCES organizations(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            legislature_id TEXT REFERENCES organizations(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            identifiers_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(identifiers_json)),
            counts_json TEXT NOT NULL DEFAULT '{{}}' CHECK (json_valid(counts_json)),
            extras_json TEXT CHECK (extras_json IS NULL OR json_valid(extras_json)),
            sources_json TEXT CHECK (sources_json IS NULL OR json_valid(sources_json))
        );

        CREATE TABLE votes (
            id TEXT PRIMARY KEY,
            vote_event_id TEXT NOT NULL REFERENCES vote_events(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            voter_id TEXT NOT NULL REFERENCES persons(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            option TEXT NOT NULL CHECK (option IN ({vote_values})),
            raw_option TEXT,
            party_id TEXT REFERENCES organizations(id) ON UPDATE CASCADE ON DELETE RESTRICT,
            party_raw TEXT,
            extras_json TEXT CHECK (extras_json IS NULL OR json_valid(extras_json)),
            UNIQUE (vote_event_id, voter_id)
        );

        CREATE INDEX idx_organizations_classification ON organizations(classification);
        CREATE INDEX idx_memberships_person ON memberships(person_id);
        CREATE INDEX idx_memberships_organization ON memberships(organization_id);
        CREATE INDEX idx_vote_events_organization ON vote_events(organization_id);
        CREATE INDEX idx_vote_events_legislature ON vote_events(legislature_id);
        CREATE INDEX idx_votes_vote_event ON votes(vote_event_id);
        CREATE INDEX idx_votes_voter ON votes(voter_id);
        CREATE INDEX idx_votes_party ON votes(party_id);
        """
    )


def _insert_metadata(conn: sqlite3.Connection, metadata: dict[str, Any]) -> None:
    conn.executemany(
        "INSERT INTO metadata (key, value_json) VALUES (?, ?)",
        [(key, _json(value)) for key, value in sorted(metadata.items())],
    )


def _insert_persons(conn: sqlite3.Connection, persons: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO persons
            (id, name, gender, identifiers_json, extras_json, sources_json, other_names_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["id"],
                item["name"],
                item.get("gender"),
                _json(item.get("identifiers", [])),
                _json_or_none(item.get("extras")),
                _json_or_none(item.get("sources")),
                _json_or_none(item.get("other_names")),
            )
            for item in persons
        ],
    )


def _insert_organizations(conn: sqlite3.Connection, organizations: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO organizations (id, name, classification, parent_id, identifiers_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (
                item["id"],
                item["name"],
                item["classification"],
                item.get("parent_id"),
                _json(item.get("identifiers", [])),
            )
            for item in organizations
        ],
    )


def _insert_memberships(conn: sqlite3.Connection, memberships: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO memberships (id, person_id, organization_id, role, label)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (
                item["id"],
                item["person_id"],
                item["organization_id"],
                item.get("role"),
                item.get("label"),
            )
            for item in memberships
        ],
    )


def _insert_vote_events(conn: sqlite3.Connection, vote_events: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO vote_events
            (id, label, date, organization_id, legislature_id, identifiers_json,
             counts_json, extras_json, sources_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["id"],
                item["label"],
                item.get("date"),
                item["organization_id"],
                item.get("legislature_id"),
                _json(item.get("identifiers", [])),
                _json(item.get("counts", {})),
                _json_or_none(item.get("extras")),
                _json_or_none(item.get("sources")),
            )
            for item in vote_events
        ],
    )


def _insert_votes(conn: sqlite3.Connection, votes: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO votes
            (id, vote_event_id, voter_id, option, raw_option, party_id, party_raw, extras_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["id"],
                item["vote_event_id"],
                item["voter_id"],
                item["option"],
                item.get("raw_option"),
                item.get("party_id"),
                item.get("party_raw"),
                _json_or_none(item.get("extras")),
            )
            for item in votes
        ],
    )


def _collection(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"Campo {key!r} debe ser una lista")
    return value


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_or_none(value: Any) -> str | None:
    return None if value is None else _json(value)


def _sql_values(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)
