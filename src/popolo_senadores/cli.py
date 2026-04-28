"""CLI para el ETL Popolo Senado."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from popolo_senadores import __version__
from popolo_senadores.export import export_popolo, export_sqlite
from popolo_senadores.source import inspect_source
from popolo_senadores.validate import validate_export, validate_sqlite


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser del CLI."""
    parser = argparse.ArgumentParser(
        prog="popolo-senadores",
        description="ETL standalone para generar salidas Popolo del Senado de México.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser(
        "inspect-source",
        help="Inspecciona conteos y edge cases de la base fuente SQLite.",
    )
    inspect_parser.add_argument("--db", required=True, type=Path, help="Ruta a senado.db fuente")
    inspect_parser.set_defaults(func=_inspect_source)

    export_parser = subparsers.add_parser(
        "export",
        help="Exporta JSON Popolo adaptado desde la base fuente.",
    )
    export_parser.add_argument("--db", required=True, type=Path, help="Ruta a senado.db fuente")
    export_parser.add_argument("--out", required=True, type=Path, help="Ruta destino del JSON")
    export_parser.add_argument("--indent", type=int, default=2, help="Indentación JSON; 0 minimiza")
    export_parser.add_argument(
        "--limit-votaciones",
        type=int,
        default=None,
        help="Limita eventos por id ascendente para samples/smoke checks",
    )
    export_parser.set_defaults(func=_export)

    export_sqlite_parser = subparsers.add_parser(
        "export-sqlite",
        help="Exporta SQLite relacional desde la representación Popolo adaptada.",
    )
    export_sqlite_parser.add_argument("--db", required=True, type=Path, help="Ruta a senado.db fuente")
    export_sqlite_parser.add_argument("--out", required=True, type=Path, help="Ruta destino del SQLite")
    export_sqlite_parser.add_argument(
        "--limit-votaciones",
        type=int,
        default=None,
        help="Limita eventos por id ascendente para samples/smoke checks",
    )
    export_sqlite_parser.set_defaults(func=_export_sqlite)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Valida un export JSON contra la base fuente SQLite.",
    )
    validate_parser.add_argument("--db", required=True, type=Path, help="Ruta a senado.db fuente")
    validate_parser.add_argument("--input", required=True, type=Path, help="JSON exportado a validar")
    validate_parser.set_defaults(func=_validate)

    validate_sqlite_parser = subparsers.add_parser(
        "validate-sqlite",
        help="Valida integridad interna de un export SQLite relacional.",
    )
    validate_sqlite_parser.add_argument("--input", required=True, type=Path, help="SQLite exportado a validar")
    validate_sqlite_parser.set_defaults(func=_validate_sqlite)

    return parser


def _print_json(data: object) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))


def _inspect_source(args: argparse.Namespace) -> int:
    """Ejecuta inspección de fuente y reporta JSON."""
    result = inspect_source(args.db)
    _print_json(result)
    return 0 if result["ok"] else 1


def _export(args: argparse.Namespace) -> int:
    """Ejecuta exportación Popolo adaptada."""
    indent = None if args.indent == 0 else args.indent
    data = export_popolo(
        args.db,
        args.out,
        indent=indent,
        limit_votaciones=args.limit_votaciones,
    )
    _print_json(
        {
            "ok": True,
            "out": str(args.out),
            "counts": {
                "persons": len(data["persons"]),
                "organizations": len(data["organizations"]),
                "memberships": len(data["memberships"]),
                "vote_events": len(data["vote_events"]),
                "votes": len(data["votes"]),
            },
            "sample": args.limit_votaciones is not None,
        }
    )
    return 0


def _export_sqlite(args: argparse.Namespace) -> int:
    """Ejecuta exportación SQLite Popolo adaptada."""
    data = export_sqlite(
        args.db,
        args.out,
        limit_votaciones=args.limit_votaciones,
    )
    _print_json(
        {
            "ok": True,
            "out": str(args.out),
            "counts": {
                "persons": len(data["persons"]),
                "organizations": len(data["organizations"]),
                "memberships": len(data["memberships"]),
                "vote_events": len(data["vote_events"]),
                "votes": len(data["votes"]),
            },
            "sample": args.limit_votaciones is not None,
        }
    )
    return 0


def _validate(args: argparse.Namespace) -> int:
    """Ejecuta validación de un JSON exportado."""
    result = validate_export(args.db, args.input)
    _print_json(result)
    return 0 if result["ok"] else 1


def _validate_sqlite(args: argparse.Namespace) -> int:
    """Ejecuta validación de un SQLite exportado."""
    result = validate_sqlite(args.input)
    _print_json(result)
    return 0 if result["ok"] else 1


def _no_command(_args: argparse.Namespace) -> int:
    """Fallback defensivo; argparse exige subcomando."""
    return 0


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada del CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return getattr(args, "func", _no_command)(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
