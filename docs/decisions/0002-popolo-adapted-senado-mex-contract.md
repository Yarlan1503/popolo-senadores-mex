# 0002 — Contrato Popolo adaptado Senado México

## Contexto

La auditoría contra Popolo Project confirmó que el export actual de `popolo-senadores-mex` es una salida Popolo adaptada/pragmática, no una implementación estricta del estándar Popolo.

El paquete real del proyecto es `src/popolo_senadores/`. La fuente operativa en runtime es `../camara-senadores-mex/senado.db`, abierta solo en lectura. Observatorio Congreso queda como antecedente conceptual legacy y no es dependencia runtime ni fuente de datos.

## Decisión

Formalizar el contrato local como `popolo-adapted/senado-mex` y documentarlo en:

```text
docs/schema/popolo-adapted-senado-mex.md
```

El contrato acepta una salida conservadora con estas decisiones explícitas:

- `senador_id` se conserva como identificador operativo local de la fuente Senado, no como identidad universal de persona.
- No se inventan `motion`, `motion_text` ni `title` cuando la fuente no los contiene; los eventos usan `label` técnico.
- `organizations.classification` queda limitado a una taxonomía mínima permitida: `legislature`, `legislative_term`, `party`.
- Las `memberships` actuales son planas/conservadoras: conectan personas con el Senado como institución; la mejora semántica por legislatura, partido y temporalidad queda pendiente.
- Los campos locales existentes se documentan como extensiones pragmáticas actuales; el roadmap es mover extensiones locales nuevas o normalizadas bajo namespace conceptual `senado_mx.*`.
- Las opciones de voto permitidas son `yes`, `no`, `abstain`, `absent_official_commission`, `unknown`.
- `unknown` es warning cuando proviene de voto vacío o no informativo; una opción fuera del vocabulario permitido es error.
- Si un evento tiene votos, sus `counts` deben coincidir con los votos asociados. Eventos sin votos son warning, no error.
- Partidos vacíos/unknown y personas sin perfil completo son warnings, no bloqueos.

## Alcance de esta decisión

Esta fase es solo documental/trazabilidad:

- Se crea el ADR.
- Se crea el contrato documental.
- Se actualiza `README.md` con operación compatible y validación sample.
- No se modifica `transform.py`, `validate.py` ni tests.
- No se ejecuta export full.
- No se modifica `/home/cachorro/Documentos/Proyectos/camara-senadores-mex`.

## Consecuencias

- El proyecto puede comunicar con precisión que produce `popolo-adapted/senado-mex`, evitando prometer conformidad Popolo estricta.
- La validación futura puede evolucionar sin ambigüedad: warnings para límites de fuente/dataset y errores para violaciones contractuales.
- El export full sigue bloqueado hasta que se autorice explícitamente y exista validación suficiente.

## Rollback exacto de esta fase

Aplicar el diff inverso de esta decisión o ejecutar manualmente:

```bash
rm -f /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/docs/decisions/0002-popolo-adapted-senado-mex-contract.md
rm -f /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/docs/schema/popolo-adapted-senado-mex.md
```

Luego revertir las secciones agregadas o editadas en:

```text
/home/cachorro/Documentos/Proyectos/popolo-senadores-mex/README.md
/home/cachorro/Documentos/CachorroLand/congreso-union-mex/popolo-senadores-mex.md
```

No hay rollback requerido en `camara-senadores-mex` porque no se toca en esta fase.
