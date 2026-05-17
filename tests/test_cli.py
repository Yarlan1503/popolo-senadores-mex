from __future__ import annotations

import json
import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest

from popolo_senadores import __version__
from popolo_senadores.cli import main
from popolo_senadores.export import export_popolo, export_sqlite, write_json
from popolo_senadores.ids import party_id, person_id, vote_event_id, vote_id
from popolo_senadores.normalize import normalize_gender, normalize_party, normalize_vote
from popolo_senadores.validate import validate_export, validate_sqlite


def test_import_version() -> None:
    assert __version__ == "0.1.0"


def test_cli_help_lists_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])

    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    assert "ETL standalone" in output
    assert "inspect-source" in output
    assert "export" in output
    assert "export-sqlite" in output
    assert "validate" in output
    assert "validate-sqlite" in output


def test_cli_requires_subcommand() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([])

    assert excinfo.value.code == 2


def test_normalize_vote_gender_party() -> None:
    assert normalize_vote("PRO") == "yes"
    assert normalize_vote("CONTRA") == "no"
    assert normalize_vote("ABSTENCIÓN") == "abstain"
    assert normalize_vote("AUSENTE COMISIÓN OFICIAL") == "absent_official_commission"
    assert normalize_vote("") == "unknown"
    assert normalize_gender("Mujer") == "female"
    assert normalize_gender("HOMBRE") == "male"
    assert normalize_party(" morena ") == "MORENA"
    assert normalize_party("") is None


def test_stable_ids() -> None:
    assert person_id(123) == "person/senado/123"
    assert vote_event_id(456) == "vote-event/senado/456"
    assert vote_id(456, 123) == "vote/senado/456/123"
    assert party_id("PVEM") == party_id("PVEM")
    assert party_id("PVEM").startswith("organization/party/pvem-")


def test_export_and_validate_sample_fixture(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.json"

    data = export_popolo(db_path, out_path, limit_votaciones=1)
    result = validate_export(db_path, out_path)

    assert len(data["vote_events"]) == 1
    assert len(data["votes"]) == 3
    assert result["ok"] is True
    assert result["mode"] == "sample"
    assert result["counts"]["export"] == {
        "memberships": 3,
        "organizations": 4,
        "persons": 3,
        "vote_events": 1,
        "votes": 3,
    }


def test_cli_export_validate_fixture(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.json"

    assert main(["export", "--db", str(db_path), "--out", str(out_path), "--limit-votaciones", "1"]) == 0
    assert out_path.exists()
    assert main(["validate", "--db", str(db_path), "--input", str(out_path)]) == 0
    output = capsys.readouterr().out
    assert '"sample": true' in output


def test_export_sqlite_schema_counts_and_fks(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    data = export_sqlite(db_path, out_path, limit_votaciones=1)

    assert out_path.exists()
    with sqlite3.connect(out_path) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert {
            "metadata",
            "persons",
            "organizations",
            "memberships",
            "vote_events",
            "votes",
        } <= tables
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0] == len(data["persons"])
        assert conn.execute("SELECT COUNT(*) FROM organizations").fetchone()[0] == len(data["organizations"])
        assert conn.execute("SELECT COUNT(*) FROM memberships").fetchone()[0] == len(data["memberships"])
        assert conn.execute("SELECT COUNT(*) FROM vote_events").fetchone()[0] == len(data["vote_events"])
        assert conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == len(data["votes"])
        assert conn.execute("SELECT COUNT(*) FROM votes WHERE party_id IS NOT NULL").fetchone()[0] == 3


def test_export_sqlite_uses_closed_organization_classification(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    export_sqlite(db_path, out_path, limit_votaciones=1)

    with sqlite3.connect(out_path) as conn:
        classifications = {
            row[0] for row in conn.execute("SELECT DISTINCT classification FROM organizations")
        }
        assert classifications == {"legislature", "legislative_term", "party"}
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO organizations (id, name, classification) VALUES (?, ?, ?)",
                ("organization/bad", "Bad", "club"),
            )


def test_validate_sqlite_accepts_export(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    export_sqlite(db_path, out_path, limit_votaciones=1)
    result = validate_sqlite(out_path)

    assert result["ok"] is True
    assert result["counts"]["votes"] == 3
    assert result["mode"] == "sample"


def test_validate_sqlite_rejects_full_metric_mismatch(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "full-popolo.db"

    export_sqlite(db_path, out_path)
    result = validate_sqlite(out_path)

    assert result["ok"] is False
    assert result["mode"] == "full"
    assert _has_error(result, "conteo SQLite full persons")
    assert _has_error(result, "conteo SQLite full votes")


def test_validate_sqlite_warns_known_non_blocking_cases(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    export_sqlite(db_path, out_path, limit_votaciones=1)
    result = validate_sqlite(out_path)

    assert result["ok"] is True
    assert result["warning_counts"]["votes_unknown"] == 1
    assert result["warning_counts"]["persons_profile_missing"] == 1
    assert _has_warning(result, "votes con option unknown")
    assert _has_warning(result, "persons sin perfil fuente completo")


def test_validate_sqlite_rejects_counts_json_mismatch(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    export_sqlite(db_path, out_path, limit_votaciones=1)
    with sqlite3.connect(out_path) as conn:
        conn.execute(
            "UPDATE vote_events SET counts_json = ? WHERE id = ?",
            (json.dumps({"yes": 999}), "vote-event/senado/1"),
        )
        conn.commit()
    result = validate_sqlite(out_path)

    assert result["ok"] is False
    assert _has_error(result, "counts de vote-event/senado/1 no coinciden")


def test_validate_sqlite_rejects_missing_contract_metadata(tmp_path: Path) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    export_sqlite(db_path, out_path, limit_votaciones=1)
    with sqlite3.connect(out_path) as conn:
        conn.execute("DELETE FROM metadata WHERE key = 'schema'")
        conn.commit()
    result = validate_sqlite(out_path)

    assert result["ok"] is False
    assert _has_error(result, "metadata.schema inválido o ausente")


def test_cli_export_sqlite_validate_sqlite_smoke(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "sample-popolo.db"

    assert main(["export-sqlite", "--db", str(db_path), "--out", str(out_path), "--limit-votaciones", "1"]) == 0
    assert out_path.exists()
    assert main(["validate-sqlite", "--input", str(out_path)]) == 0
    output = capsys.readouterr().out
    assert '"sample": true' in output
    assert '"ok": true' in output


def test_validate_rejects_duplicate_ids(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["persons"][1]["id"] = data["persons"][0]["id"]
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "persons contiene ids duplicados")


def test_validate_rejects_empty_id(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["votes"][0]["id"] = ""
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "votes contiene items sin id")


def test_validate_rejects_missing_references(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["memberships"][0]["person_id"] = "person/missing"
    data["votes"][0]["voter_id"] = "person/missing"
    data["votes"][1]["party_id"] = "organization/party/missing"
    data["vote_events"][0]["legislature_id"] = "organization/legislature/missing"
    data["posts"] = [{"id": "post/1", "organization_id": "organization/missing"}]
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "membership")
    assert _has_error(result, "voto")
    assert _has_error(result, "party_id inexistente")
    assert _has_error(result, "legislature_id inexistente")
    assert _has_error(result, "post")


def test_validate_rejects_missing_or_invalid_org_classification(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["organizations"][0].pop("classification")
    data["organizations"][1]["classification"] = "club"
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "no tiene classification")
    assert _has_error(result, "classification inválida")


@pytest.mark.parametrize("classification", ["chamber", "committee", "government", "unknown"])
def test_validate_rejects_previous_out_of_contract_org_classifications(
    tmp_path: Path, classification: str
) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["organizations"][0]["classification"] = classification
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, f"classification inválida: {classification!r}")


def test_validate_rejects_empty_person_name(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["persons"][0]["name"] = ""
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "no tiene nombre")


def test_validate_rejects_undocumented_local_extras(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["votes"][0]["extras"]["not_in_contract"] = True
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "extensiones locales no documentadas")


def test_validate_rejects_duplicate_vote_by_senator_event(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    duplicate_vote = deepcopy(data["votes"][0])
    duplicate_vote["id"] = "vote/local/duplicate"
    data["votes"].append(duplicate_vote)
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "voto duplicado por senador/evento")


def test_validate_rejects_vote_option_outside_vocabulary(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["votes"][0]["option"] = "present"
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "option fuera de vocabulario")


def test_validate_counts_mismatch_is_error(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["vote_events"][0]["counts"] = {"yes": 999}
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "counts")


def test_validate_vote_event_without_votes_warns_not_errors(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["vote_events"].append(
        {
            "id": "vote-event/local/no-votes",
            "label": "Evento sin votos",
            "organization_id": "organization/senado",
            "counts": {},
        }
    )
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is True
    assert _has_warning(result, "no tiene votos asociados")


def test_validate_warns_on_incomplete_person_and_empty_party(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["votes"][0]["party_raw"] = ""
    data["votes"][0].pop("party_id", None)
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is True
    assert _has_warning(result, "no tiene perfil fuente completo")
    assert _has_warning(result, "partido vacío/unknown")
    assert _has_warning(result, "option unknown")


def test_validate_allows_missing_motion_title_fields(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    for event in data["vote_events"]:
        event.pop("motion", None)
        event.pop("motion_text", None)
        event.pop("title", None)
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is True


def test_validate_rejects_fabricated_title_placeholder(tmp_path: Path) -> None:
    db_path, data = _export_fixture_data(tmp_path)
    data["vote_events"][0]["title"] = data["vote_events"][0]["label"]
    result = _validate_data(tmp_path, db_path, data)

    assert result["ok"] is False
    assert _has_error(result, "title fabricado/placeholder")


def _build_fixture_db(path: Path) -> Path:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE votaciones (
            id INTEGER PRIMARY KEY,
            date TEXT,
            legislature INTEGER,
            year INTEGER,
            period TEXT,
            scraped_at TEXT,
            url TEXT
        );
        CREATE TABLE votos_nominales (
            id INTEGER PRIMARY KEY,
            votacion_id INTEGER,
            senador_id INTEGER,
            nombre TEXT,
            partido TEXT,
            voto TEXT
        );
        CREATE TABLE senadores (
            id INTEGER PRIMARY KEY,
            nombre TEXT,
            sexo TEXT,
            tipo_eleccion TEXT,
            estado TEXT,
            scraped_at TEXT,
            url TEXT
        );
        """
    )
    conn.executemany(
        "INSERT INTO votaciones VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "2024-09-01", 66, 2024, "PRIMER ORDINARIO", "2026-01-01", "https://example/1"),
            (2, "2024-09-02", 66, 2024, "PRIMER ORDINARIO", "2026-01-01", "https://example/2"),
        ],
    )
    conn.executemany(
        "INSERT INTO votos_nominales VALUES (?, ?, ?, ?, ?, ?)",
        [
            (1, 1, 10, "Ana Senadora", "morena", "PRO"),
            (2, 1, 11, "Bob Senador", "PAN", "CONTRA"),
            (3, 1, 12, "Cara Senadora", "PAN", ""),
            (4, 2, 10, "Ana Senadora", "", "ABSTENCIÓN"),
        ],
    )
    conn.executemany(
        "INSERT INTO senadores VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (10, "Ana Senadora", "Mujer", "MR", "CDMX", "2026-01-01", "https://example/s/10"),
            (11, "Bob Senador", "Hombre", "RP", "JAL", "2026-01-01", "https://example/s/11"),
        ],
    )
    conn.commit()
    conn.close()
    return path


def _export_fixture_data(tmp_path: Path) -> tuple[Path, dict]:
    db_path = _build_fixture_db(tmp_path / "senado.db")
    out_path = tmp_path / "base-popolo.json"
    data = export_popolo(db_path, out_path, limit_votaciones=1)
    return db_path, deepcopy(data)


def _validate_data(tmp_path: Path, db_path: Path, data: dict) -> dict:
    out_path = tmp_path / "case-popolo.json"
    write_json(data, out_path)
    return validate_export(db_path, out_path)


def _has_error(result: dict, fragment: str) -> bool:
    return any(fragment in error for error in result["errors"])


def _has_warning(result: dict, fragment: str) -> bool:
    return any(fragment in warning for warning in result["warnings"])
