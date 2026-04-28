# Popolo Senadores México

ETL standalone para convertir datos SQLite del Senado de México a salidas Popolo adaptadas: JSON portable/auditable y SQLite relacional derivado para análisis local.

## Estado

Implementación incremental con lectura read-only de la fuente, export JSON, export SQLite derivado y validación. La salida se declara como **Popolo adaptado/pragmático**, no Popolo estricto.

Contrato vigente: [`docs/schema/popolo-adapted-senado-mex.md`](docs/schema/popolo-adapted-senado-mex.md).

## Restricciones aprobadas

- Proyecto standalone: no depende de Observatorio Congreso ni de otros sistemas legacy.
- Fuente operativa runtime: `/home/cachorro/Documentos/Proyectos/camara-senadores-mex/senado.db`.
- La capa SQLite exportada se deriva del Popolo adaptado ya transformado; no reinterpreta la fuente Senado.
- El JSON full sigue siendo snapshot portable/auditable; no es la capa principal para análisis local.
- Parquet/DuckDB no están implementados.
- Observatorio Congreso es antecedente conceptual legacy, no dependencia runtime ni fuente.
- La fuente SQLite se usa únicamente en modo read-only.
- No versionar outputs pesados ni modificar configuración/remotes de git como parte del ETL.
- `senador_id` es ID operativo local del dataset, no identidad universal.
- No inventar `motion`, `motion_text` ni `title`.
- `organizations.classification` usa taxonomía mínima: `legislature`, `legislative_term`, `party`.

## Uso

Todos los comandos leen la fuente SQLite en modo `mode=ro` y no modifican
`camara-senadores-mex/senado.db`.

```bash
uv run popolo-senadores --help

# Inspeccionar contrato de conteos de la fuente real
uv run popolo-senadores inspect-source --db ../camara-senadores-mex/senado.db

# Exportar un sample pequeño para smoke checks
uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/sample-popolo.json \
  --limit-votaciones 3

# Validar un export completo o sample contra la fuente
uv run popolo-senadores validate \
  --db ../camara-senadores-mex/senado.db \
  --input outputs/sample-popolo.json

# Materializar SQLite relacional derivado para análisis local
uv run popolo-senadores export-sqlite \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo-senadores.sqlite \
  --limit-votaciones 3

# Validar integridad interna del SQLite derivado
uv run popolo-senadores validate-sqlite \
  --input outputs/popolo-senadores.sqlite
```

`--indent 0` escribe JSON minimizado; por defecto usa indentación de 2 espacios.

`validate-sqlite` valida tablas requeridas, `PRAGMA foreign_key_check`, `PRAGMA integrity_check`, vocabularios contractuales y duplicados voto-evento/votante. No compara cobertura contra `senado.db`; esa validación sigue correspondiendo a `validate` sobre JSON.

### Artefactos de análisis

El flujo recomendado para análisis local es generar un SQLite derivado con `export-sqlite` desde la transformación Popolo adaptada. El JSON full, cuando se genere, debe tratarse como snapshot portable/auditable y no como formato principal de consulta analítica.

El modo `validate` distingue:

- `sample`: valida solo eventos exportados y votos asociados.
- `full`: exige cobertura completa contra la fuente.

Contrato de severidad esperado:

- **Warnings**: `unknown` verificable, evento sin votos, partido vacío/unknown, persona sin perfil completo.
- **Errors**: option fuera de vocabulario, `organizations.classification` ausente/fuera de taxonomía, `counts` inconsistente con votos asociados, referencias rotas, campos `motion`/`motion_text`/`title` inventados.

## Outputs

- Los exports completos pueden ser grandes: no versionarlos.
- Usar `outputs/` para artefactos locales de smoke checks y análisis (`*.json`, `*.sqlite`, `*.db`); mantenerlos fuera de git.
- Si se genera un sample temporal para validar, documentar si se deja en disco o borrarlo.

## Desarrollo

```bash
uv sync --dev
uv run pytest
uv run ruff check .
```

## Estructura

```text
docs/decisions/   Decisiones de implementación y trazabilidad
docs/schema/      Contrato Popolo adaptado del export
src/              Paquete Python
tests/            Pruebas mínimas
```
