# Popolo Senadores México

ETL standalone para convertir la base SQLite del Senado de México a **Popolo adaptado/pragmático**. Produce JSON auditable/regenerable y SQLite local para análisis.

## Requisitos

- Python gestionado con `uv`.
- Fuente Senado disponible en SQLite: `../camara-senadores-mex/senado.db` desde este repo, o una ruta absoluta equivalente.
- La fuente se abre en modo read-only; el ETL no modifica `senado.db`.

Instalación para desarrollo:

```bash
uv sync --dev
```

## Fuente y contrato

- Fuente operativa: `/home/cachorro/Documentos/Proyectos/camara-senadores-mex/senado.db`.
- Contrato canónico del modelo exportado: [`docs/schema/popolo-adapted-senado-mex.md`](docs/schema/popolo-adapted-senado-mex.md).
- `senador_id` es un identificador operativo local del dataset, no identidad universal.
- No se inventan campos Popolo ausentes como `motion`, `motion_text` o `title`.
- `organizations.classification` usa la taxonomía mínima del contrato: `legislature`, `legislative_term`, `party`.

## Comandos operativos

```bash
# Ver comandos disponibles
uv run popolo-senadores --help

# Inspeccionar conteos y estructura relevante de la fuente Senado
uv run popolo-senadores inspect-source \
  --db ../camara-senadores-mex/senado.db

# Exportar JSON Popolo adaptado completo o parcial
uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo-full.json

# Exportar un sample JSON para smoke checks
uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/sample-popolo.json \
  --limit-votaciones 3

# Validar JSON contra la fuente Senado
uv run popolo-senadores validate \
  --db ../camara-senadores-mex/senado.db \
  --input outputs/popolo-full.json

# Materializar SQLite local de análisis desde la fuente Senado
uv run popolo-senadores export-sqlite \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo.db

# Validar integridad interna del SQLite derivado
uv run popolo-senadores validate-sqlite \
  --input outputs/popolo.db
```

Notas:

- En `export-sqlite`, `--db` es la entrada fuente Senado y `--out` es la salida SQLite derivada.
- `export --indent 0` escribe JSON minimizado; por defecto usa indentación de 2 espacios.
- `validate` distingue samples de exports completos: un sample valida solo eventos/votos exportados; un full exige cobertura completa contra la fuente.
- `validate-sqlite` revisa tablas requeridas, `PRAGMA foreign_key_check`, `PRAGMA integrity_check`, vocabularios contractuales y duplicados voto-evento/votante. No reemplaza la validación de cobertura JSON contra `senado.db`.

## Artefactos locales y regenerables

- `outputs/popolo.db` es la capa principal local para análisis y está ignorada/no publicada.
- `outputs/popolo-full.json` es un snapshot portable/auditable y regenerable; no es la capa principal de análisis local.
- `outputs/sample-popolo.json` sirve para smoke checks y también es regenerable.
- No versionar outputs pesados ni tratar `outputs/` como fuente canónica.
- Parquet/DuckDB no están implementados.

## Validación de desarrollo

```bash
uv run pytest
uv run ruff check .
```

Último estado reportado: `pytest 28 passed` y `ruff OK`.

## Postura documental

Este README es la entrada operativa breve. El contrato canónico vive en [`docs/schema/popolo-adapted-senado-mex.md`](docs/schema/popolo-adapted-senado-mex.md) y las decisiones/trazabilidad en [`docs/decisions/`](docs/decisions/). Conviene conservar `/docs` y no migrarlo completo al README. CachorroLand puede contener contexto o bitácora externa, pero no es la fuente operativa única del proyecto.

## Estructura

```text
docs/decisions/   ADR y trazabilidad
docs/schema/      Contrato Popolo adaptado del export
src/              Paquete Python
tests/            Pruebas
outputs/          Artefactos locales regenerables ignorados
```
