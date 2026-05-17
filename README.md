# Popolo Senadores México

ETL standalone para convertir la base SQLite del Senado de México a **Popolo adaptado/pragmático**. Materializa un SQLite local derivado como capa principal de análisis y puede regenerar JSON auditable cuando se necesite.

> Estado del repositorio público: snapshot legacy/operativo del ETL Senado. No es una base activa de datos, no publica outputs derivados y no debe tratarse como fuente primaria de análisis sin regenerar y validar localmente desde `camara-senadores-mex`.

## Requisitos

- Python gestionado con `uv`.
- Fuente Senado disponible en SQLite: `../camara-senadores-mex/senado.db` desde este repo, o una ruta absoluta equivalente.
- La fuente se abre en modo read-only; el ETL no modifica `senado.db`.

## Licencia

Este repositorio se publica bajo **GNU General Public License v3.0 or later (GPL-3.0-or-later)**. Ver [`LICENSE`](LICENSE).

Instalación para desarrollo:

```bash
uv sync --dev
```

## Fuente y contrato

- Fuente operativa: `/home/cachorro/Documentos/Proyectos/camara-senadores-mex/senado.db`.
- Contrato canónico del modelo exportado: [`docs/schema/popolo-adapted-senado-mex.md`](docs/schema/popolo-adapted-senado-mex.md).
- Contrato D1 de promoción/capacidad operativa: [`docs/decisions/0003-d1-promotion-contract.md`](docs/decisions/0003-d1-promotion-contract.md).
- `senador_id` es un identificador operativo local del dataset, no identidad universal.
- No se inventan campos Popolo ausentes como `motion`, `motion_text` o `title`.
- `organizations.classification` usa la taxonomía mínima del contrato: `legislature`, `legislative_term`, `party`.
- `Observatorio-Congreso-Mex` es solo un contenedor/ruta local legacy para este checkout; no es fuente primaria, dependencia runtime ni federador del ETL.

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
- `validate-sqlite` revisa tablas requeridas, `PRAGMA foreign_key_check`, `PRAGMA integrity_check`, vocabularios contractuales, duplicados voto-evento/votante, consistencia de `counts_json` y métricas completas esperadas cuando el export no es sample. Reporta WARN conocidos sin bloquear promoción si no hay errores. No reemplaza la validación de cobertura JSON contra `senado.db`.

## Contrato D1 de promoción

- **Fuente primaria**: `../camara-senadores-mex/senado.db`, abierta read-only.
- **Capa principal local**: `outputs/popolo.db`, SQLite derivado/regenerable, ignorado por git y no publicable desde este repo.
- **JSON full/sample**: `outputs/popolo-full.json` y `outputs/sample-popolo.json` son regenerables, ignorados y no deben versionarse; el full sirve como snapshot portable/auditable, no como capa principal de análisis.
- **Versionado**: se versionan código, tests y documentación contractual; no se versionan `outputs/`, `exports/`, bases SQLite derivadas ni snapshots pesados.
- **Promoción fail-closed**: una salida solo puede promoverse a “lista para consumo local” si se regenera desde la fuente primaria, pasa `validate-sqlite`, conserva métricas esperadas o explica desviaciones, y no requiere ETL primario desde `Observatorio-Congreso-Mex`.
- **Fallo de promoción**: métricas incompatibles, errores de integridad/FK/vocabulario, dependencia de fuentes legacy o outputs versionados bloquean promoción hasta decisión explícita.

Métricas conocidas del SQLite completo en validación local previa:

| Tabla | Conteo esperado |
|-------|-----------------|
| `persons` | 737 |
| `organizations` | 17 |
| `memberships` | 737 |
| `vote_events` | 4993 |
| `votes` | 454094 |

WARN conocidos no bloqueantes: 14 votos `unknown`, 7 `vote_events` sin votos, perfiles incompletos/personas sin perfil completo y partidos vacíos/no normalizables. Cualquier cambio en estos WARN debe revisarse antes de promover una nueva salida.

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

Runbook operativo D3: [`docs/runbooks/d3-promotion-runbook.md`](docs/runbooks/d3-promotion-runbook.md).

## Estructura

```text
docs/decisions/   ADR y trazabilidad
docs/runbooks/    Operación y promoción fail-closed
docs/schema/      Contrato Popolo adaptado del export
src/              Paquete Python
tests/            Pruebas
outputs/          Artefactos locales regenerables ignorados
```
