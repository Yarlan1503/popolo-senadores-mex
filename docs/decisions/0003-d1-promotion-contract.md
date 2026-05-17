# 0003 — Contrato D1 de promoción local

## Contexto

Después de materializar la capa SQLite derivada, el repositorio necesita un contrato transversal claro para distinguir fuente primaria, artefactos derivados, reglas de versionado y condiciones de promoción local.

El checkout actual vive bajo el contenedor local `Observatorio-Congreso-Mex`, pero ese contenedor es legacy/local. No forma parte del runtime del ETL ni debe convertirse en fuente primaria o federador.

## Decisión

El contrato D1 queda definido así:

- **Fuente primaria**: `../camara-senadores-mex/senado.db`, abierta en modo solo lectura.
- **Capa principal local**: `outputs/popolo.db`, SQLite derivado y regenerable mediante `export-sqlite`.
- **JSON regenerable**: `outputs/popolo-full.json` y `outputs/sample-popolo.json` son artefactos auxiliares regenerables para auditoría/smoke checks; no son la capa principal de análisis.
- **No versionado de derivados**: `outputs/`, `exports/`, bases SQLite derivadas y snapshots pesados permanecen ignorados/no versionados.
- **Versionado permitido**: código, tests y documentación contractual/operativa.
- **No runtime legacy**: `Observatorio-Congreso-Mex` no debe ser usado como dependencia runtime, fuente de datos ni federador de ETL.

## Regeneración

Comandos base para regenerar la capa principal local:

```bash
uv run popolo-senadores export-sqlite \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo.db

uv run popolo-senadores validate-sqlite \
  --input outputs/popolo.db
```

Comandos auxiliares para JSON regenerable:

```bash
uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo-full.json

uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/sample-popolo.json \
  --limit-votaciones 3
```

## Métricas y WARN esperados

Para el SQLite completo validado localmente:

| Tabla | Conteo esperado |
|-------|-----------------|
| `persons` | 737 |
| `organizations` | 17 |
| `memberships` | 737 |
| `vote_events` | 4993 |
| `votes` | 454094 |

WARN conocidos y no bloqueantes bajo el contrato vigente:

- 14 votos `unknown`.
- 7 `vote_events` sin votos.
- Perfiles/personas incompletas por ausencia en la fuente.
- Partidos vacíos, ausentes o no normalizables.

Estos WARN deben seguir visibles en documentación o validación; no deben corregirse inventando datos ni enriqueciendo desde fuentes no aprobadas.

## Gate fail-closed

Una salida derivada solo puede considerarse promovible para consumo local si:

1. Fue regenerada desde `../camara-senadores-mex/senado.db`.
2. `validate-sqlite` termina sin errores contractuales.
3. La integridad SQLite pasa (`PRAGMA foreign_key_check` sin filas e `integrity_check` `ok`).
4. Las métricas coinciden con los conteos esperados o la desviación queda explicada y aprobada antes de consumo.
5. Ningún output derivado se agrega al versionado.
6. No requiere ETL primario desde `Observatorio-Congreso-Mex` ni otro federador.

Si cualquiera de estas condiciones falla, la promoción queda bloqueada hasta nueva decisión.

## Consecuencias

- La capa SQLite local queda como contrato operativo principal para análisis.
- Los JSON full/sample se tratan como productos regenerables y no como estado persistente del repo.
- El repositorio evita publicar accidentalmente artefactos pesados o derivados.
- Las futuras integraciones bicamerales o federadas deberán diseñarse fuera de este contrato y no pueden inferirse desde el contenedor legacy local.

## Rollback exacto de esta fase

Aplicar el diff inverso de este ADR y retirar las referencias D1 añadidas a:

```text
README.md
docs/schema/popolo-adapted-senado-mex.md
```

No hay rollback de datos porque no se crean, borran ni modifican outputs en esta fase.
