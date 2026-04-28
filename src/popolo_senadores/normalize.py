"""Normalización conservadora para el ETL Popolo Senado.

Las funciones de este módulo normalizan valores para claves analíticas, pero no
descartan el valor crudo: los transformadores deben conservarlo en campos
``*_raw`` cuando el dato venga de la fuente.
"""

from __future__ import annotations

import re
import unicodedata


_SPACE_RE = re.compile(r"\s+")

VOTE_MAP = {
    "PRO": "yes",
    "CONTRA": "no",
    "ABSTENCION": "abstain",
    "ABSTENCIÓN": "abstain",
    "AUSENTE COMISION OFICIAL": "absent_official_commission",
    "AUSENTE COMISIÓN OFICIAL": "absent_official_commission",
    "": "unknown",
}

GENDER_MAP = {
    "HOMBRE": "male",
    "MASCULINO": "male",
    "M": "male",
    "MUJER": "female",
    "FEMENINO": "female",
    "F": "female",
}


def squash_spaces(value: str | None) -> str:
    """Devuelve ``value`` sin espacios externos y con espacios internos únicos."""
    if value is None:
        return ""
    return _SPACE_RE.sub(" ", value).strip()


def strip_accents(value: str) -> str:
    """Quita acentos para comparaciones tolerantes a variantes Unicode."""
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_vote(value: str | None) -> str:
    """Normaliza el sentido de voto al vocabulario Popolo adaptado."""
    compact = squash_spaces(value).upper()
    return VOTE_MAP.get(compact, VOTE_MAP.get(strip_accents(compact), "other"))


def normalize_party(value: str | None) -> str | None:
    """Normaliza partido preservando siglas; valores vacíos quedan como ``None``."""
    party = squash_spaces(value).upper()
    return party or None


def normalize_gender(value: str | None) -> str | None:
    """Normaliza sexo/género cuando la fuente lo permite."""
    gender = squash_spaces(value).upper()
    if not gender:
        return None
    return GENDER_MAP.get(gender, GENDER_MAP.get(strip_accents(gender)))
