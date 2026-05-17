# Contrato `popolo-adapted/senado-mex`

Este documento define el contrato técnico vigente de la representación Popolo adaptada generada por `popolo-senadores-mex` desde la fuente operativa `../camara-senadores-mex/senado.db`.

No es Popolo estricto: es una adaptación conservadora para preservar trazabilidad hacia la fuente del Senado mexicano sin inventar datos ausentes en el SQLite fuente.

El JSON y el SQLite exportado comparten la misma representación lógica. El SQLite derivado se materializa desde el Popolo adaptado ya transformado; no es una fuente nueva ni reinterpreta `senado.db`. El JSON full funciona como snapshot portable/auditable y el SQLite derivado es la capa principal local para consulta/análisis. Parquet y DuckDB no forman parte del contrato implementado.

## Fuente runtime

- **Fuente operativa**: `../camara-senadores-mex/senado.db`.
- **Modo de acceso**: solo lectura (`mode=ro`, `PRAGMA query_only = ON`).
- **No dependencia runtime**: `Observatorio-Congreso-Mex` es un contenedor/ruta local legacy de este checkout; no es fuente primaria, dependencia de ejecución ni federador de ETL.
- **Paquete**: `src/popolo_senadores/`.

## Contrato de promoción D1

La promoción de artefactos derivados se evalúa de forma fail-closed:

1. La única fuente primaria autorizada para regeneración es `../camara-senadores-mex/senado.db` en modo solo lectura.
2. `outputs/popolo.db` es el artefacto local principal para análisis. Es derivado, regenerable, ignorado por git y no debe publicarse/versionarse desde este repositorio.
3. `outputs/popolo-full.json` y `outputs/sample-popolo.json` son snapshots JSON regenerables e ignorados. Pueden usarse para auditoría o smoke checks, pero no desplazan al SQLite como capa local principal.
4. Una promoción local válida requiere regenerar desde fuente primaria, ejecutar `validate-sqlite`, mantener integridad SQLite (`foreign_key_check` vacío e `integrity_check` `ok`) y conservar métricas esperadas o documentar la desviación antes de consumir la salida.
5. Debe fallar cerrada si aparece cualquier error contractual, métrica incompatible sin explicación, output derivado versionado, dependencia runtime de `Observatorio-Congreso-Mex`, o necesidad de usar un federador/ETL primario distinto de `camara-senadores-mex`.

Métricas esperadas para el SQLite completo actualmente validado:

| Tabla | Conteo esperado |
|-------|-----------------|
| `persons` | 737 |
| `organizations` | 17 |
| `memberships` | 737 |
| `vote_events` | 4993 |
| `votes` | 454094 |

WARN conocidos no bloqueantes bajo el contrato vigente:

- 14 votos con `option == "unknown"` por valor fuente vacío/no informativo.
- 7 `vote_events` sin votos asociados.
- Personas/perfiles incompletos representados con `profile_missing: true`.
- Partidos vacíos, ausentes o no normalizables.

Estos WARN no autorizan correcciones implícitas ni enriquecimiento externo; solo deben documentarse o resolverse con una decisión separada si cambia la fuente.

## Estructura raíz JSON

El export produce un objeto JSON con estas colecciones:

- `metadata`
- `persons`
- `organizations`
- `memberships`
- `vote_events`
- `votes`

`metadata.schema` debe indicar:

```json
"popolo-adapted/senado-mex"
```

## Identidad y trazabilidad

### `senador_id`

`senador_id` es un ID operativo local dentro del dataset fuente. No representa identidad universal de una persona política.

Uso permitido:

- `persons[].identifiers[]` con `scheme: "senado.gob.mx/senador_id"`.
- `persons[].extras.senador_id`.
- `votes[].extras.senador_id`.

Interpretación prohibida:

- No usarlo como clave universal fuera del dataset.
- No asumir que resuelve homónimos, cambios de nombre o continuidad histórica fuera de la fuente.

## Extensiones locales

El export conserva campos locales por trazabilidad. Estos campos son parte del contrato mientras existan en los artefactos generados:

- `raw_option`
- `party_raw`
- `extras.source_id`
- `extras.senador_id`
- `extras.profile_missing`
- `extras.sexo_raw`
- `extras.tipo_eleccion`
- `extras.estado`
- `extras.year`
- `extras.period`
- `extras.scraped_at`
- `extras.legislature`

Las extensiones locales deben interpretarse como campos pragmáticos de compatibilidad y trazabilidad, no como vocabulario Popolo estándar. Cualquier extensión nueva debe documentarse aquí antes de considerarse contractual.

## `organizations`

Toda organización debe tener `classification`.

Taxonomía mínima permitida:

| Classification | Uso |
|----------------|-----|
| `legislature` | Senado de la República como institución legislativa |
| `legislative_term` | Legislaturas observadas en la fuente |
| `party` | Siglas/partidos normalizados desde votos nominales |

Cualquier `classification` fuera de esta taxonomía debe tratarse como error contractual hasta que se apruebe y documente.

Partidos vacíos, ausentes o no normalizables son warning: no deben bloquear el export ni forzar `party_id` inventado.

## `memberships`

Las `memberships` son conservadoras/planas:

- Conectan `person_id` con `organization/senado`.
- Usan `role: "senator"`.
- No modelan pertenencia partidista, intervalos temporales, legislatura específica ni cambios históricos.

Cualquier cambio a esta semántica requiere actualizar este contrato y, si altera decisiones de diseño, registrar una decisión en ADR.

## `vote_events`

Campos esperados actuales:

- `id`
- `label`
- `date`
- `organization_id`
- `identifiers`
- `counts`
- `extras`
- `legislature_id` cuando exista legislatura fuente
- `sources` cuando exista URL fuente

Campos prohibidos si no existen en la fuente:

- `motion`
- `motion_text`
- `title`

No se deben inventar mociones, texto legislativo ni títulos. Si la fuente solo permite una etiqueta técnica, usar `label` como `Votación Senado {id}`.

## `votes.option`

Vocabulario permitido:

| Option | Significado |
|--------|-------------|
| `yes` | Voto a favor |
| `no` | Voto en contra |
| `abstain` | Abstención |
| `absent_official_commission` | Ausente por comisión oficial |
| `unknown` | Valor vacío, ausente o no informativo |

Reglas:

- `raw_option` debe preservar el valor fuente cuando exista.
- `unknown` produce warning, no error, cuando deriva de voto vacío/no informativo verificable.
- Cualquier `option` fuera del vocabulario permitido es error.
- Si el export actual contiene otra opción explícita, solo debe documentarse si se verifica contra fuente real; mientras no esté verificada, no queda aprobada por este contrato.

## Counts

Para eventos con votos asociados:

- `vote_events[].counts` debe coincidir exactamente con el conteo de `votes[]` del mismo `vote_event_id` agrupado por `option`.
- La cobertura contra la fuente se valida sobre el universo senatorial conservado en `votos_nominales`: filas nominales del Senado (`Sen.`). No debe compararse contra el total AJAX bruto mixto cuando ese total incluye filas de Diputados (`Dip.`), porque esas filas quedan fuera del contrato `popolo-adapted/senado-mex`.

Para eventos sin votos asociados:

- Debe emitirse warning o registrarse como caso pendiente.
- No debe bloquear como error si la ausencia está en la fuente y no es una ruptura referencial del export.

## Capa SQLite derivada

`export-sqlite` materializa la representación Popolo adaptada en tablas relacionales:

- `metadata`
- `persons`
- `organizations`
- `memberships`
- `vote_events`
- `votes`

Reglas de alcance:

- Se construye desde la misma transformación usada por el JSON (`build_popolo`), antes de escribir tablas.
- Conserva extensiones y listas Popolo/locales en columnas JSON auxiliares cuando no son columnas relacionales principales.
- Aplica claves foráneas, vocabularios cerrados para `organizations.classification` y `votes.option`, e índice básico para consultas frecuentes.
- `validate-sqlite` valida integridad interna del archivo exportado, consistencia de `counts_json`, metadata contractual y métricas full esperadas; no reemplaza la validación JSON contra la fuente (`validate --db ... --input ...`).
- Para promoción D1, `outputs/popolo.db` es la capa derivada local preferente y debe mantenerse fuera de git junto con el resto de `outputs/`.
- No hay export Parquet ni DuckDB en esta versión.

## Warnings vs errors

### Warnings

- `votes.option == "unknown"` por voto fuente vacío/no informativo.
- Evento sin votos asociados cuando existe como votación fuente.
- Partido vacío, ausente o no normalizable.
- Persona exportada sin perfil completo (`profile_missing: true`).
- Metadata de fuente incompleta que no rompe referencias internas.

### Errors

- `votes.option` fuera del vocabulario permitido.
- `organizations[].classification` ausente o fuera de taxonomía mínima.
- `vote_event` con `motion`, `motion_text` o `title` inventado.
- `counts` que no coinciden con votos asociados en eventos con votos.
- `votes[].vote_event_id` que referencia un evento no exportado.
- `votes[].voter_id` que no tiene `person` exportada.
- Pérdida de trazabilidad fuente obligatoria cuando impide validar el registro.

## Modo `sample` y modo `full`

### Sample

Un export es sample cuando usa `metadata.limits.limit_votaciones` o cuando el número de eventos exportados no coincide con el total de votaciones fuente.

En sample:

- Se validan solo los eventos exportados y sus votos asociados.
- Sirve para smoke checks rápidos.
- No prueba cobertura total del dataset.

Comandos compatibles:

```bash
uv run popolo-senadores export \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/sample-popolo.json \
  --limit-votaciones 3

uv run popolo-senadores validate \
  --db ../camara-senadores-mex/senado.db \
  --input outputs/sample-popolo.json

uv run popolo-senadores export-sqlite \
  --db ../camara-senadores-mex/senado.db \
  --out outputs/popolo.db \
  --limit-votaciones 3

uv run popolo-senadores validate-sqlite \
  --input outputs/popolo.db
```

### Full

Un export full no usa límite y debe cubrir todos los eventos y votos fuente.

En full:

- Los conteos de `vote_events`, `votes` y `persons` deben coincidir con el universo fuente esperado.
- Para `votes`, el universo fuente esperado excluye filas AJAX de Diputados (`Dip.`) y conserva filas senatoriales (`Sen.`) materializadas en `votos_nominales`.
- Puede generar artefactos grandes bajo `outputs/`.
- El JSON full es snapshot portable/auditable; para análisis local, preferir el SQLite derivado.

## Validación implementada

La validación vigente debe tratar como contrato verificable:

- Taxonomía de `organizations.classification`.
- Integridad referencial entre `organizations`, `memberships`, `persons`, `vote_events` y `votes`.
- Vocabulario cerrado de `votes.option`, con warning específico para `unknown` cuando derive de fuente vacía/no informativa.
- Consistencia de `counts` contra votos exportados.
- Warnings para eventos sin votos, partidos vacíos/no normalizables, perfiles incompletos y metadata fuente incompleta que no rompa referencias.
- Fail-closed para SQLite full cuando los conteos contractuales (`persons`, `organizations`, `memberships`, `vote_events`, `votes`) no coinciden con las métricas esperadas.

La validación SQLite cubre integridad interna de la capa derivada. La validación JSON contra fuente sigue siendo la referencia para comprobar correspondencia con `senado.db`.
