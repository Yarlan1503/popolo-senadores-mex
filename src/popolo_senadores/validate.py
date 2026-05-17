"""Validación fuerte de exports Popolo adaptados/pragmáticos del Senado.

El contrato validado aquí no intenta imponer Popolo estricto: ``senador_id`` se
trata como identificador operativo local y los samples se validan por integridad
interna sin exigir cobertura total de la base fuente.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from popolo_senadores.export import read_json
from popolo_senadores.ids import person_id
from popolo_senadores.normalize import normalize_vote
from popolo_senadores.source import connect_readonly, fetch_all, fetch_one_value
from popolo_senadores.sqlite_writer import ORGANIZATION_CLASSIFICATIONS, VOTE_OPTIONS


COLLECTIONS_WITH_IDS = ("persons", "organizations", "memberships", "vote_events", "votes")
ALLOWED_ORGANIZATION_CLASSIFICATIONS = {
    "legislature",
    "legislative_term",
    "party",
}
ALLOWED_VOTE_OPTIONS = {"yes", "no", "abstain", "absent_official_commission", "unknown"}
DOCUMENTED_EXTRAS_KEYS = {
    "estado",
    "legislature",
    "period",
    "profile_missing",
    "scraped_at",
    "senador_id",
    "sexo_raw",
    "source_id",
    "tipo_eleccion",
    "year",
}
EXPECTED_SQLITE_FULL_COUNTS = {
    "persons": 737,
    "organizations": 17,
    "memberships": 737,
    "vote_events": 4993,
    "votes": 454094,
}
FABRICATED_TEXT_MARKERS = {
    "",
    "n/a",
    "na",
    "no disponible",
    "sin titulo",
    "sin título",
    "placeholder",
    "tbd",
}


def validate_export(db_path: str | Path, input_path: str | Path) -> dict[str, Any]:
    """Valida un JSON exportado contra ``db_path`` en modo read-only.

    La validación distingue exports completos de samples. En samples se validan
    solo los eventos exportados; en exports completos se exigen conteos exactos
    contra las tres tablas fuente principales.
    """
    data = read_json(input_path)
    events = _list(data, "vote_events")
    votes = _list(data, "votes")
    persons = _list(data, "persons")
    organizations = _list(data, "organizations")
    memberships = _list(data, "memberships")
    posts = _list(data, "posts") if "posts" in data else []

    event_source_ids = _event_source_ids(events)
    exported_event_ids = {event.get("id") for event in events}
    exported_voter_ids = {vote.get("voter_id") for vote in votes}
    person_ids = _ids(persons)
    organization_ids = _ids(organizations)

    errors: list[str] = []
    warnings: list[str] = []

    with connect_readonly(db_path) as conn:
        source_counts = {
            "votaciones": int(fetch_one_value(conn, "SELECT COUNT(*) FROM votaciones")),
            "votos_nominales": int(fetch_one_value(conn, "SELECT COUNT(*) FROM votos_nominales")),
            "senadores": int(fetch_one_value(conn, "SELECT COUNT(*) FROM senadores")),
        }
        sample_vote_rows = _source_votes_for_events(conn, event_source_ids)
        source_profile_ids = {
            int(row[0]) for row in fetch_all(conn, "SELECT id FROM senadores ORDER BY id")
        }

    limit = data.get("metadata", {}).get("limits", {}).get("limit_votaciones")
    mode = "sample" if limit is not None or len(events) != source_counts["votaciones"] else "full"

    if mode == "full":
        _expect_equal(errors, "conteo vote_events full", len(events), source_counts["votaciones"])
        _expect_equal(errors, "conteo votes full", len(votes), source_counts["votos_nominales"])
        expected_persons = source_profile_ids | {int(row["senador_id"]) for row in sample_vote_rows}
        _expect_equal(errors, "conteo persons full", len(persons), len(expected_persons))
    else:
        if event_source_ids and len(event_source_ids) != len(events):
            warnings.append(
                "Sample con vote_events sin source_id; se valida integridad interna sin cobertura total"
            )

    _validate_unique_ids(errors, data)
    _validate_documented_extras(errors, data)
    _validate_organization_classifications(errors, warnings, organizations)
    _validate_membership_refs(errors, memberships, person_ids, organization_ids)
    _validate_post_refs(errors, posts, organization_ids)
    _validate_vote_edges(errors, warnings, votes, exported_event_ids, person_ids, organization_ids)
    _validate_vote_event_refs(errors, events, organization_ids)
    _validate_event_counts(errors, warnings, events, votes)
    _validate_person_coverage(errors, exported_voter_ids, person_ids)
    _validate_no_fabricated_motion_or_title(errors, events)
    _validate_person_profile_warnings(errors, warnings, persons)
    _validate_party_warnings(warnings, votes, organizations)
    _validate_source_vote_options(errors, votes, sample_vote_rows)

    if not event_source_ids and events:
        warnings.append("No se pudieron extraer source_id de algunos vote_events exportados")

    return {
        "input_path": str(Path(input_path).expanduser().resolve()),
        "db_path": str(Path(db_path).expanduser().resolve()),
        "mode": mode,
        "sample": mode == "sample",
        "counts": {
            "export": {
                "persons": len(persons),
                "organizations": len(organizations),
                "memberships": len(memberships),
                "vote_events": len(events),
                "votes": len(votes),
            },
            "source": source_counts,
            "validated_source_event_ids": event_source_ids,
            "validated_source_votes": len(sample_vote_rows),
        },
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def validate_sqlite(input_path: str | Path) -> dict[str, Any]:
    """Valida fail-closed un export SQLite relacional.

    Los samples se detectan por ``metadata.limits.limit_votaciones`` y validan
    integridad interna. Los exports full, además, deben conservar las métricas
    contractuales esperadas para la capa local principal.
    """
    path = Path(input_path).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    required_tables = {
        "metadata",
        "persons",
        "organizations",
        "memberships",
        "vote_events",
        "votes",
    }
    counts = dict.fromkeys(sorted(required_tables), 0)
    warning_counts: dict[str, int] = {}
    metadata: dict[str, Any] = {}
    mode = "unknown"

    if not path.is_file():
        return {
            "input_path": str(path),
            "counts": counts,
            "mode": mode,
            "sample": None,
            "expected_counts": EXPECTED_SQLITE_FULL_COUNTS,
            "warning_counts": warning_counts,
            "errors": [f"No existe el SQLite exportado: {path}"],
            "warnings": warnings,
            "ok": False,
        }

    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        missing_tables = sorted(required_tables - tables)
        if missing_tables:
            errors.append(f"faltan tablas requeridas: {missing_tables!r}")
        for table in sorted(required_tables & tables):
            counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

        if not missing_tables:
            metadata = _read_sqlite_metadata(conn, errors)
            mode = _sqlite_mode(metadata)

            if metadata.get("schema") != "popolo-adapted/senado-mex":
                errors.append(
                    "metadata.schema inválido o ausente: "
                    f"{metadata.get('schema')!r}; esperado='popolo-adapted/senado-mex'"
                )
            source_metadata = metadata.get("source")
            if not isinstance(source_metadata, dict):
                errors.append("metadata.source ausente o no objeto")
            else:
                if source_metadata.get("type") != "sqlite":
                    errors.append(f"metadata.source.type inválido: {source_metadata.get('type')!r}")
                if source_metadata.get("read_mode") != "read-only":
                    errors.append(
                        f"metadata.source.read_mode inválido: {source_metadata.get('read_mode')!r}"
                    )

            fk_violations = [dict(row) for row in conn.execute("PRAGMA foreign_key_check")]
            if fk_violations:
                errors.append(f"foreign_key_check reporta violaciones: {fk_violations!r}")

            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                errors.append(f"integrity_check={integrity!r}")

            bad_orgs = [
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT classification FROM organizations "
                    "WHERE classification NOT IN ({})".format(_sql_placeholders(ORGANIZATION_CLASSIFICATIONS)),
                    ORGANIZATION_CLASSIFICATIONS,
                )
            ]
            if bad_orgs:
                errors.append(f"organizations classification fuera de vocabulario: {bad_orgs!r}")

            bad_votes = [
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT option FROM votes WHERE option NOT IN ({})".format(
                        _sql_placeholders(VOTE_OPTIONS)
                    ),
                    VOTE_OPTIONS,
                )
            ]
            if bad_votes:
                errors.append(f"votes option fuera de vocabulario: {bad_votes!r}")

            duplicate_votes = [
                tuple(row)
                for row in conn.execute(
                    """
                    SELECT vote_event_id, voter_id, COUNT(*) AS n
                    FROM votes
                    GROUP BY vote_event_id, voter_id
                    HAVING n > 1
                    """
                )
            ]
            if duplicate_votes:
                errors.append(f"votes duplicados por evento/votante: {duplicate_votes[:10]!r}")

            _validate_sqlite_event_counts(conn, errors, warnings)
            _add_sqlite_warning_counts(conn, warnings, warning_counts)

            if mode == "full":
                for table, expected in EXPECTED_SQLITE_FULL_COUNTS.items():
                    _expect_equal(errors, f"conteo SQLite full {table}", counts[table], expected)

    return {
        "input_path": str(path),
        "counts": counts,
        "mode": mode,
        "sample": mode == "sample",
        "expected_counts": EXPECTED_SQLITE_FULL_COUNTS,
        "warning_counts": warning_counts,
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def _list(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"Campo {key!r} debe ser una lista")
    return value


def _sql_placeholders(values: tuple[str, ...]) -> str:
    return ",".join("?" for _ in values)


def _read_sqlite_metadata(conn: sqlite3.Connection, errors: list[str]) -> dict[str, Any]:
    metadata: dict[str, Any] = {}
    rows = conn.execute("SELECT key, value_json FROM metadata").fetchall()
    for row in rows:
        key = row["key"]
        try:
            metadata[key] = json.loads(row["value_json"])
        except json.JSONDecodeError as exc:
            errors.append(f"metadata {key!r} contiene JSON inválido: {exc}")
    return metadata


def _sqlite_mode(metadata: dict[str, Any]) -> str:
    limits = metadata.get("limits")
    if isinstance(limits, dict) and limits.get("limit_votaciones") is not None:
        return "sample"
    return "full"


def _validate_sqlite_event_counts(
    conn: sqlite3.Connection, errors: list[str], warnings: list[str]
) -> None:
    observed_counts = {
        row["vote_event_id"]: json.loads(row["counts_json"])
        for row in conn.execute("SELECT id AS vote_event_id, counts_json FROM vote_events")
    }
    vote_counts: dict[str, Counter[str]] = {}
    for row in conn.execute(
        "SELECT vote_event_id, option, COUNT(*) AS n FROM votes GROUP BY vote_event_id, option"
    ):
        vote_counts.setdefault(row["vote_event_id"], Counter())[row["option"]] = int(row["n"])

    for event_id, observed in observed_counts.items():
        expected = dict(sorted(vote_counts.get(event_id, Counter()).items()))
        if not expected:
            warnings.append(f"vote_event {event_id} no tiene votos asociados")
            continue
        if observed != expected:
            errors.append(
                f"counts de {event_id} no coinciden con votes: "
                f"observado={observed!r}, esperado={expected!r}"
            )


def _add_sqlite_warning_counts(
    conn: sqlite3.Connection, warnings: list[str], warning_counts: dict[str, int]
) -> None:
    warning_counts["votes_unknown"] = int(
        conn.execute("SELECT COUNT(*) FROM votes WHERE option = 'unknown'").fetchone()[0]
    )
    warning_counts["vote_events_without_votes"] = int(
        conn.execute(
            """
            SELECT COUNT(*)
            FROM vote_events AS event
            WHERE NOT EXISTS (SELECT 1 FROM votes AS vote WHERE vote.vote_event_id = event.id)
            """
        ).fetchone()[0]
    )
    warning_counts["persons_profile_missing"] = int(
        conn.execute(
            """
            SELECT COUNT(*)
            FROM persons
            WHERE json_extract(extras_json, '$.profile_missing') = 1
            """
        ).fetchone()[0]
    )
    warning_counts["votes_empty_party"] = int(
        conn.execute(
            "SELECT COUNT(*) FROM votes WHERE party_raw IS NULL OR trim(party_raw) = ''"
        ).fetchone()[0]
    )

    if warning_counts["votes_unknown"]:
        warnings.append(f"votes con option unknown: {warning_counts['votes_unknown']}")
    if warning_counts["vote_events_without_votes"]:
        warnings.append(
            f"vote_events sin votos asociados: {warning_counts['vote_events_without_votes']}"
        )
    if warning_counts["persons_profile_missing"]:
        warnings.append(
            "persons sin perfil fuente completo: "
            f"{warning_counts['persons_profile_missing']}"
        )
    if warning_counts["votes_empty_party"]:
        warnings.append(f"votes con partido vacío/unknown: {warning_counts['votes_empty_party']}")


def _ids(items: list[dict[str, Any]]) -> set[Any]:
    return {item.get("id") for item in items if item.get("id") is not None}


def _event_source_ids(events: list[dict[str, Any]]) -> list[int]:
    ids: list[int] = []
    for event in events:
        source_id = event.get("extras", {}).get("source_id")
        if source_id is None:
            source_id = _identifier_value(event, "senado.gob.mx/votacion_id")
        if source_id is not None:
            ids.append(int(source_id))
    return sorted(set(ids))


def _identifier_value(item: dict[str, Any], scheme: str) -> str | None:
    for identifier in item.get("identifiers", []):
        if identifier.get("scheme") == scheme:
            return identifier.get("identifier")
    return None


def _source_votes_for_events(conn: Any, event_source_ids: list[int]) -> list[Any]:
    if not event_source_ids:
        return []
    placeholders = ",".join("?" for _ in event_source_ids)
    return fetch_all(
        conn,
        f"""
        SELECT * FROM votos_nominales
        WHERE votacion_id IN ({placeholders})
        ORDER BY votacion_id, senador_id, id
        """,
        event_source_ids,
    )


def _expect_equal(errors: list[str], label: str, observed: Any, expected: Any) -> None:
    if observed != expected:
        errors.append(f"{label}: observado={observed!r}, esperado={expected!r}")


def _validate_unique_ids(errors: list[str], data: dict[str, Any]) -> None:
    for collection in COLLECTIONS_WITH_IDS:
        items = _list(data, collection)
        ids = [item.get("id") for item in items]
        missing = [idx for idx, item_id in enumerate(ids) if item_id in (None, "")]
        if missing:
            errors.append(f"{collection} contiene items sin id en posiciones {missing[:10]!r}")
        duplicates = sorted(item_id for item_id, count in Counter(ids).items() if item_id and count > 1)
        if duplicates:
            errors.append(f"{collection} contiene ids duplicados: {duplicates[:10]!r}")


def _validate_documented_extras(errors: list[str], data: dict[str, Any]) -> None:
    for collection in COLLECTIONS_WITH_IDS:
        for item in _list(data, collection):
            extras = item.get("extras")
            if extras is None:
                continue
            if not isinstance(extras, dict):
                errors.append(f"{collection} {item.get('id')} tiene extras no objeto")
                continue
            undocumented = sorted(set(extras) - DOCUMENTED_EXTRAS_KEYS)
            if undocumented:
                errors.append(
                    f"{collection} {item.get('id')} contiene extensiones locales no documentadas: "
                    f"{undocumented[:10]!r}"
                )


def _validate_organization_classifications(
    errors: list[str], warnings: list[str], organizations: list[dict[str, Any]]
) -> None:
    for org in organizations:
        classification = org.get("classification")
        if classification in (None, ""):
            errors.append(f"organization {org.get('id')} no tiene classification")
            continue
        if classification not in ALLOWED_ORGANIZATION_CLASSIFICATIONS:
            errors.append(
                f"organization {org.get('id')} classification inválida: {classification!r}; "
                f"permitidas={sorted(ALLOWED_ORGANIZATION_CLASSIFICATIONS)!r}"
            )
        if classification == "unknown":
            warnings.append(f"organization {org.get('id')} usa classification unknown")


def _validate_membership_refs(
    errors: list[str],
    memberships: list[dict[str, Any]],
    person_ids: set[Any],
    organization_ids: set[Any],
) -> None:
    for membership in memberships:
        person_ref = membership.get("person_id")
        org_ref = membership.get("organization_id")
        if person_ref not in person_ids:
            errors.append(f"membership {membership.get('id')} referencia person inexistente: {person_ref!r}")
        if org_ref not in organization_ids:
            errors.append(f"membership {membership.get('id')} referencia organization inexistente: {org_ref!r}")


def _validate_post_refs(
    errors: list[str], posts: list[dict[str, Any]], organization_ids: set[Any]
) -> None:
    for post in posts:
        org_ref = post.get("organization_id")
        if org_ref not in organization_ids:
            errors.append(f"post {post.get('id')} referencia organization inexistente: {org_ref!r}")


def _validate_vote_edges(
    errors: list[str],
    warnings: list[str],
    votes: list[dict[str, Any]],
    exported_event_ids: set[Any],
    person_ids: set[Any],
    organization_ids: set[Any],
) -> None:
    seen_voter_event: Counter[tuple[Any, Any]] = Counter()
    for vote in votes:
        if "raw_option" not in vote:
            errors.append(f"voto {vote.get('id')} no preserva raw_option")
        raw_option = vote.get("raw_option")
        if raw_option in (None, "") and vote.get("option") != "unknown":
            errors.append(f"voto {vote.get('id')} con raw_option vacío no normaliza a unknown")
        if vote.get("vote_event_id") not in exported_event_ids:
            errors.append(f"voto {vote.get('id')} referencia vote_event no exportado")
        if vote.get("voter_id") not in person_ids:
            errors.append(f"voto {vote.get('id')} referencia person no exportado")
        option = vote.get("option")
        if option not in ALLOWED_VOTE_OPTIONS:
            errors.append(
                f"voto {vote.get('id')} tiene option fuera de vocabulario: {option!r}; "
                f"permitidas={sorted(ALLOWED_VOTE_OPTIONS)!r}"
            )
        elif option == "unknown":
            warnings.append(f"voto {vote.get('id')} tiene option unknown")
        party_ref = vote.get("party_id")
        if party_ref is not None and party_ref not in organization_ids:
            errors.append(f"voto {vote.get('id')} referencia party_id inexistente: {party_ref!r}")
        seen_voter_event[(vote.get("vote_event_id"), vote.get("voter_id"))] += 1

    duplicate_voter_event = sorted(
        key for key, count in seen_voter_event.items() if all(key) and count > 1
    )
    if duplicate_voter_event:
        errors.append(
            "votes contiene voto duplicado por senador/evento: "
            f"{duplicate_voter_event[:10]!r}"
        )


def _validate_vote_event_refs(
    errors: list[str], events: list[dict[str, Any]], organization_ids: set[Any]
) -> None:
    for event in events:
        org_ref = event.get("organization_id")
        if org_ref is not None and org_ref not in organization_ids:
            errors.append(f"vote_event {event.get('id')} referencia organization inexistente: {org_ref!r}")
        legislature_ref = event.get("legislature_id")
        if legislature_ref is not None and legislature_ref not in organization_ids:
            errors.append(
                f"vote_event {event.get('id')} referencia legislature_id inexistente: {legislature_ref!r}"
            )


def _validate_event_counts(
    errors: list[str], warnings: list[str], events: list[dict[str, Any]], votes: list[dict[str, Any]]
) -> None:
    counts_by_event: dict[str, Counter[str]] = {}
    for vote in votes:
        counts_by_event.setdefault(vote["vote_event_id"], Counter())[vote["option"]] += 1
    for event in events:
        expected = dict(sorted(counts_by_event.get(event["id"], Counter()).items()))
        if not expected:
            warnings.append(f"vote_event {event.get('id')} no tiene votos asociados")
            continue
        if "counts" not in event:
            warnings.append(f"vote_event {event.get('id')} no tiene counts; no se compara contra votes")
            continue
        observed = event.get("counts", {})
        if observed != expected:
            errors.append(
                f"counts de {event.get('id')} no coinciden con votes: "
                f"observado={observed!r}, esperado={expected!r}"
            )


def _validate_person_coverage(
    errors: list[str], exported_voter_ids: set[Any], person_ids: set[Any]
) -> None:
    missing = sorted(exported_voter_ids - person_ids)
    if missing:
        errors.append(f"persons no cubren voter_ids exportados: {missing[:10]!r}")


def _validate_no_fabricated_motion_or_title(
    errors: list[str], events: list[dict[str, Any]]
) -> None:
    checked_fields = {"motion", "motion_text", "title"}
    for event in events:
        for field in sorted(checked_fields & set(event)):
            value = event.get(field)
            if _looks_fabricated_text(value, event):
                errors.append(
                    f"vote_event {event.get('id')} contiene {field} fabricado/placeholder: {value!r}"
                )


def _looks_fabricated_text(value: Any, event: dict[str, Any]) -> bool:
    if not isinstance(value, str):
        return False
    normalized = " ".join(value.strip().casefold().split())
    if normalized in FABRICATED_TEXT_MARKERS:
        return True
    label = event.get("label")
    if isinstance(label, str) and normalized == " ".join(label.strip().casefold().split()):
        return True
    source_id = event.get("extras", {}).get("source_id")
    fabricated_by_id = {
        f"votación senado {source_id}",
        f"votacion senado {source_id}",
        f"votación {source_id}",
        f"votacion {source_id}",
    }
    return source_id is not None and normalized in fabricated_by_id


def _validate_person_profile_warnings(
    errors: list[str], warnings: list[str], persons: list[dict[str, Any]]
) -> None:
    for person in persons:
        extras = person.get("extras", {})
        if extras.get("profile_missing"):
            warnings.append(f"person {person.get('id')} no tiene perfil fuente completo")
        if not person.get("name"):
            errors.append(f"person {person.get('id')} no tiene nombre")


def _validate_party_warnings(
    warnings: list[str], votes: list[dict[str, Any]], organizations: list[dict[str, Any]]
) -> None:
    empty_party_votes = [vote.get("id") for vote in votes if vote.get("party_raw") in (None, "")]
    if empty_party_votes:
        warnings.append(f"votos con partido vacío/unknown: {empty_party_votes[:10]!r}")
    unknown_party_orgs = [
        org.get("id")
        for org in organizations
        if org.get("classification") == "party"
        and str(org.get("name", "")).strip().casefold() in {"", "unknown", "desconocido"}
    ]
    if unknown_party_orgs:
        warnings.append(f"partidos vacíos/unknown exportados: {unknown_party_orgs[:10]!r}")


def _validate_source_vote_options(
    errors: list[str], votes: list[dict[str, Any]], source_rows: list[Any]
) -> None:
    source_by_id = {int(row["id"]): row for row in source_rows}
    for vote in votes:
        source_id = vote.get("extras", {}).get("source_id")
        row = source_by_id.get(int(source_id)) if source_id is not None else None
        if row is None:
            continue
        if vote.get("voter_id") != person_id(int(row["senador_id"])):
            errors.append(f"voto {vote.get('id')} no conserva senador_id fuente")
        if vote.get("raw_option") != row["voto"]:
            errors.append(f"voto {vote.get('id')} no preserva raw_option fuente")
        expected_option = normalize_vote(row["voto"])
        if vote.get("option") != expected_option:
            errors.append(
                f"voto {vote.get('id')} option={vote.get('option')!r}, esperado={expected_option!r}"
            )
