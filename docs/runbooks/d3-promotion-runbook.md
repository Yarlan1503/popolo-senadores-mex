# Runbook D3 — operación y promoción fail-closed

Este runbook operacionaliza la ruta D0–D3 para `popolo-senadores-mex`. Mantiene
el contrato vigente: `outputs/popolo.db` es la capa SQLite derivada local
principal, regenerable e ignorada; los JSON son auxiliares para auditoría o smoke
checks.

## Límites transversales D0–D3

- La fuente primaria autorizada es `../camara-senadores-mex/senado.db` abierta en
  modo solo lectura, o su ruta absoluta equivalente:

  ```text
  /home/cachorro/Documentos/Proyectos/camara-senadores-mex/senado.db
  ```

- `Observatorio-Congreso-Mex` es solo contenedor local legacy de checkouts. No es
  runtime, fuente primaria, dependencia importable ni federador operativo.
- `outputs/popolo.db` es derivado local principal para análisis. No es fuente
  primaria, no se publica y no se versiona.
- `validate-sqlite` valida un SQLite derivado existente; no regenera
  `outputs/popolo.db`. La regeneración ocurre solo con un paso explícito
  `export-sqlite`.

## Artefactos permitidos e ignorados

Versionables:

- Código, tests y documentación contractual/operativa.
- Decisions/ADRs, runbooks y manifests documentales.
- Fixtures pequeños y determinísticos si una fase futura los autoriza.

No versionables:

- `outputs/`, `exports/`.
- `*.db`, `*.db-*`, `*.sqlite`, `*.sqlite3`.
- `data/raw/`, `data/interim/`, `data/processed/`.
- JSON/SQLite derivados y snapshots pesados.

Si un derivado aparece como candidato a versionado, la promoción queda bloqueada
hasta retirarlo del versionado o ajustar explícitamente la regla documental.

## Comandos operativos esperados

Instalación y validación de desarrollo:

```bash
uv sync --dev
uv run ruff check .
uv run pytest
```

Inspección de fuente:

```bash
uv run popolo-senadores inspect-source \
  --db ../camara-senadores-mex/senado.db
```

Regeneración explícita de la capa principal local:

```bash
uv run popolo-senadores export-sqlite \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo.db
```

Validación de un SQLite derivado ya existente:

```bash
uv run popolo-senadores validate-sqlite \
  --input outputs/popolo.db
```

Importante: el comando anterior espera que `outputs/popolo.db` ya exista. Si no
existe, no debe asumirse regeneración implícita; ejecutar `export-sqlite` solo si
la operación fue aprobada para esa fase.

JSON auxiliares regenerables:

```bash
uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo-full.json

uv run popolo-senadores validate \
  --db ../camara-senadores-mex/senado.db \
  --input outputs/popolo-full.json

uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/sample-popolo.json \
  --limit-votaciones 3
```

## Métricas y WARN contractuales

Métricas esperadas para SQLite completo validado localmente:

| Tabla | Conteo esperado |
|-------|-----------------|
| `persons` | 737 |
| `organizations` | 17 |
| `memberships` | 737 |
| `vote_events` | 4993 |
| `votes` | 454094 |

WARN conocidos no bloqueantes si no hay errores contractuales:

- 14 votos con `option == "unknown"` por valor fuente vacío/no informativo.
- 7 `vote_events` sin votos asociados.
- Perfiles/personas incompletas (`profile_missing: true`).
- Partidos vacíos, ausentes o no normalizables.

Bloquean promoción: errores de integridad SQLite, claves foráneas inválidas,
vocabularios fuera de contrato, duplicados voto-evento/votante, inconsistencia de
`counts_json`, métricas incompatibles sin explicación/aprobación, dependencia de
`Observatorio-Congreso-Mex` como runtime/federador u outputs versionados.

## Checklist de promoción fail-closed

Promover una salida como lista para consumo local solo si todos los puntos son
verdaderos:

- [ ] La fuente primaria es `../camara-senadores-mex/senado.db` o ruta absoluta
      equivalente, abierta read-only.
- [ ] Si se regeneró `outputs/popolo.db`, fue mediante `export-sqlite` explícito.
- [ ] `validate-sqlite --input outputs/popolo.db` termina sin errores
      contractuales.
- [ ] `PRAGMA foreign_key_check` no reporta filas y `integrity_check` es `ok`.
- [ ] Las métricas completas coinciden con 737/17/737/4993/454094 o la desviación
      está documentada y aprobada antes de consumo.
- [ ] Los WARN conocidos permanecen visibles y no se corrigen inventando datos.
- [ ] Ningún SQLite/JSON derivado queda staged o versionado.
- [ ] No se requiere ETL primario desde `Observatorio-Congreso-Mex` ni un
      federador inexistente.

Si cualquier casilla falla, la promoción queda bloqueada hasta nueva decisión.

## Stop rules operativas

Detener y no promover ante cualquiera de estos casos:

1. `senado.db` no existe, no puede abrirse read-only o exige migración desde este
   repo.
2. `outputs/popolo.db` falta y no hay autorización explícita para regenerarlo con
   `export-sqlite`.
3. `validate-sqlite` reporta errores de integridad, FK, vocabulario, duplicados,
   `counts_json` o métricas.
4. Un WARN conocido cambia de magnitud o semántica sin decisión documental.
5. Un output derivado aparece como candidato a commit.
6. Se necesita usar `Observatorio-Congreso-Mex` como runtime, fuente o federador.
7. Se requiere implementar Parquet/DuckDB, federación bicameral o enriquecimiento
   externo para completar la promoción.
8. Se requiere resolver un problema documental modificando código/tests fuera del
   alcance aprobado.

## Rollback y troubleshooting

- Rollback documental: aplicar el diff inverso de este runbook y retirar cualquier
  enlace añadido desde `README.md` u otros documentos.
- SQLite ausente: reportar bloqueo si no hay autorización de regeneración; si la
  hay, ejecutar `export-sqlite` desde `senado.db` read-only y validar después.
- Fallo de `validate-sqlite`: conservar stdout/stderr, no modificar datos ni
  código sin autorización, y bloquear promoción.
- Métricas divergentes: revisar si el artefacto es sample o full; para full, no
  consumir hasta explicar y aprobar la desviación.
- Outputs staged: retirar del versionado antes de promover; no publicar
  `outputs/popolo.db` ni JSON pesados desde este repo.
