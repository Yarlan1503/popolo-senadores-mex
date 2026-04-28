"""IDs estables para la salida Popolo adaptada."""

from __future__ import annotations

import hashlib
import re
import unicodedata


SENATE_ORG_ID = "organization/senado"


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_value).strip("-").lower()
    return slug or "unknown"


def person_id(senador_id: int | str) -> str:
    return f"person/senado/{senador_id}"


def senate_id() -> str:
    return SENATE_ORG_ID


def legislature_id(legislature: int | str) -> str:
    return f"organization/senado/legislature/{legislature}"


def party_id(party: str) -> str:
    # Hash corto para evitar colisiones entre siglas que compartan slug después de
    # normalización Unicode/símbolos, manteniendo IDs legibles y estables.
    digest = hashlib.sha1(party.encode("utf-8")).hexdigest()[:8]
    return f"organization/party/{_slug(party)}-{digest}"


def vote_event_id(votacion_id: int | str) -> str:
    return f"vote-event/senado/{votacion_id}"


def vote_id(votacion_id: int | str, senador_id: int | str) -> str:
    return f"vote/senado/{votacion_id}/{senador_id}"


def membership_id(person_identifier: int | str, organization_id: str) -> str:
    safe_org = organization_id.replace("/", "-")
    return f"membership/{person_identifier}/{safe_org}"
