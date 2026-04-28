"""Transformación de la fuente Senado a Popolo adaptado."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from popolo_senadores import __version__
from popolo_senadores import ids
from popolo_senadores.normalize import normalize_gender, normalize_party, normalize_vote, squash_spaces
from popolo_senadores.source import connect_readonly, fetch_all


def build_popolo(db_path: str | Path, *, limit_votaciones: int | None = None) -> dict[str, Any]:
    """Construye un diccionario Popolo adaptado desde la base fuente.

    ``limit_votaciones`` limita la cantidad de eventos por ``id`` ascendente para
    samples/smoke checks; personas y organizaciones se derivan de perfiles + votos
    del universo seleccionado.
    """
    with connect_readonly(db_path) as conn:
        votaciones = _load_votaciones(conn, limit_votaciones=limit_votaciones)
        votacion_ids = [int(row["id"]) for row in votaciones]
        votes = _load_votes(conn, votacion_ids)
        profiles = _load_profiles(conn)

    person_source = _build_person_source(profiles, votes)
    persons = _build_persons(person_source)
    organizations = _build_organizations(votaciones, votes)
    memberships = _build_memberships(person_source)
    vote_events = _build_vote_events(votaciones, votes)
    transformed_votes = _build_votes(votes)

    return {
        "metadata": {
            "title": "Senado de México — votaciones nominales (Popolo adaptado)",
            "schema": "popolo-adapted/senado-mex",
            "etl_version": __version__,
            "source": {
                "type": "sqlite",
                "db_path": str(Path(db_path).expanduser().resolve()),
                "read_mode": "read-only",
            },
            "limits": {"limit_votaciones": limit_votaciones},
            "notes": [
                "senador_id se preserva como identifier de fuente, no como identidad universal.",
                "counts de vote_events se derivan de votos_nominales, no de agregados externos.",
                "No se inventa motion text/title; labels son técnicos.",
            ],
        },
        "persons": persons,
        "organizations": organizations,
        "memberships": memberships,
        "vote_events": vote_events,
        "votes": transformed_votes,
    }


def _load_votaciones(conn: sqlite3.Connection, *, limit_votaciones: int | None) -> list[sqlite3.Row]:
    query = "SELECT * FROM votaciones ORDER BY id"
    params: list[int] = []
    if limit_votaciones is not None:
        if limit_votaciones < 0:
            raise ValueError("limit_votaciones debe ser >= 0")
        query += " LIMIT ?"
        params.append(limit_votaciones)
    return fetch_all(conn, query, params)


def _load_votes(conn: sqlite3.Connection, votacion_ids: list[int]) -> list[sqlite3.Row]:
    if not votacion_ids:
        return []
    placeholders = ",".join("?" for _ in votacion_ids)
    return fetch_all(
        conn,
        f"""
        SELECT * FROM votos_nominales
        WHERE votacion_id IN ({placeholders})
        ORDER BY votacion_id, senador_id, id
        """,
        votacion_ids,
    )


def _load_profiles(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return fetch_all(conn, "SELECT * FROM senadores ORDER BY id")


def _build_person_source(
    profiles: list[sqlite3.Row], votes: list[sqlite3.Row]
) -> dict[int, dict[str, Any]]:
    people: dict[int, dict[str, Any]] = {}
    for row in profiles:
        sid = int(row["id"])
        people[sid] = {
            "senador_id": sid,
            "profile": row,
            "vote_names": set(),
            "parties": set(),
        }

    for row in votes:
        sid = int(row["senador_id"])
        people.setdefault(
            sid,
            {"senador_id": sid, "profile": None, "vote_names": set(), "parties": set()},
        )
        name = squash_spaces(row["nombre"])
        if name:
            people[sid]["vote_names"].add(name)
        party = normalize_party(row["partido"])
        if party:
            people[sid]["parties"].add(party)
    return people


def _build_persons(person_source: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    persons = []
    for sid in sorted(person_source):
        source = person_source[sid]
        profile = source["profile"]
        profile_name = squash_spaces(profile["nombre"]) if profile is not None else ""
        vote_names = sorted(source["vote_names"])
        name = profile_name or (vote_names[0] if vote_names else f"Senador/a {sid}")
        person: dict[str, Any] = {
            "id": ids.person_id(sid),
            "name": name,
            "identifiers": [{"scheme": "senado.gob.mx/senador_id", "identifier": str(sid)}],
        }
        if profile is not None:
            gender = normalize_gender(profile["sexo"])
            if gender:
                person["gender"] = gender
            person["extras"] = {
                "senador_id": sid,
                "sexo_raw": profile["sexo"],
                "tipo_eleccion": profile["tipo_eleccion"],
                "estado": profile["estado"],
                "scraped_at": profile["scraped_at"],
            }
            if profile["url"]:
                person["sources"] = [{"url": profile["url"]}]
        else:
            person["extras"] = {"senador_id": sid, "profile_missing": True}
        if vote_names and profile_name and profile_name not in vote_names:
            person["other_names"] = [{"name": vote_name} for vote_name in vote_names]
        persons.append(person)
    return persons


def _build_organizations(
    votaciones: list[sqlite3.Row], votes: list[sqlite3.Row]
) -> list[dict[str, Any]]:
    organizations: list[dict[str, Any]] = [
        {
            "id": ids.senate_id(),
            "name": "Senado de la República",
            "classification": "legislature",
            "identifiers": [{"scheme": "senado.gob.mx", "identifier": "senado"}],
        }
    ]
    legislatures = sorted({row["legislature"] for row in votaciones if row["legislature"] is not None})
    for legislature in legislatures:
        organizations.append(
            {
                "id": ids.legislature_id(legislature),
                "name": f"Legislatura {legislature} del Senado",
                "classification": "legislative_term",
                "parent_id": ids.senate_id(),
                "identifiers": [{"scheme": "senado.gob.mx/legislature", "identifier": str(legislature)}],
            }
        )
    parties = sorted({party for row in votes if (party := normalize_party(row["partido"]))})
    for party in parties:
        organizations.append(
            {
                "id": ids.party_id(party),
                "name": party,
                "classification": "party",
                "identifiers": [{"scheme": "senado.gob.mx/party_raw", "identifier": party}],
            }
        )
    return organizations


def _build_memberships(person_source: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    memberships = []
    for sid in sorted(person_source):
        memberships.append(
            {
                "id": ids.membership_id(sid, ids.senate_id()),
                "person_id": ids.person_id(sid),
                "organization_id": ids.senate_id(),
                "role": "senator",
                "label": "Membresía institucional observada en fuente Senado",
            }
        )
    return memberships


def _build_vote_events(
    votaciones: list[sqlite3.Row], votes: list[sqlite3.Row]
) -> list[dict[str, Any]]:
    counts_by_event: dict[int, Counter[str]] = defaultdict(Counter)
    for row in votes:
        counts_by_event[int(row["votacion_id"])][normalize_vote(row["voto"])] += 1

    events = []
    for row in votaciones:
        votacion_id = int(row["id"])
        event: dict[str, Any] = {
            "id": ids.vote_event_id(votacion_id),
            "label": f"Votación Senado {votacion_id}",
            "date": row["date"],
            "organization_id": ids.senate_id(),
            "identifiers": [{"scheme": "senado.gob.mx/votacion_id", "identifier": str(votacion_id)}],
            "counts": dict(sorted(counts_by_event[votacion_id].items())),
            "extras": {
                "source_id": votacion_id,
                "year": row["year"],
                "period": row["period"],
                "scraped_at": row["scraped_at"],
            },
        }
        if row["legislature"] is not None:
            event["legislature_id"] = ids.legislature_id(row["legislature"])
            event["extras"]["legislature"] = row["legislature"]
        if row["url"]:
            event["sources"] = [{"url": row["url"]}]
        events.append(event)
    return events


def _build_votes(votes: list[sqlite3.Row]) -> list[dict[str, Any]]:
    transformed = []
    for row in votes:
        votacion_id = int(row["votacion_id"])
        senador_id = int(row["senador_id"])
        party = normalize_party(row["partido"])
        vote: dict[str, Any] = {
            "id": ids.vote_id(votacion_id, senador_id),
            "vote_event_id": ids.vote_event_id(votacion_id),
            "voter_id": ids.person_id(senador_id),
            "option": normalize_vote(row["voto"]),
            "raw_option": row["voto"],
            "party_raw": row["partido"],
            "extras": {"source_id": row["id"], "senador_id": senador_id},
        }
        if party:
            vote["party_id"] = ids.party_id(party)
        transformed.append(vote)
    return transformed
