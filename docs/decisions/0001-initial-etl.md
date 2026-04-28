# 0001 — Scaffold inicial del ETL Popolo Senado

## Contexto

El target `/home/cachorro/Documentos/Proyectos/popolo-senadores-mex` nació vacío. Sofia autorizó implementar el scaffold inicial sin issue formal previo.

## Issue-first exception

Se aplica excepción explícita al flujo issue-first porque el proyecto nació vacío y la autorización de sofia cubre esta fase inicial de scaffold y trazabilidad.

## Decisiones base

- El ETL será standalone.
- Observatorio Congreso es legacy y no será dependencia.
- La fuente futura será SQLite y se abrirá en modo read-only: `/home/cachorro/Documentos/Proyectos/camara-senadores-mex/senado.db`.
- No se inicializa git por ahora.
- Los outputs pesados quedan fuera de versionado mediante `.gitignore`.
- El scaffold usa paquete Python bajo `src/`, Python `>=3.13`, `uv`, `pytest` y `ruff` como herramientas mínimas de desarrollo.
- No se implementan transformaciones completas en esta fase.

## Rollback exacto de esta fase

Borrar los archivos y carpetas creados en este scaffold:

```bash
rm -rf \
  /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/README.md \
  /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/pyproject.toml \
  /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/.gitignore \
  /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/docs \
  /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/src \
  /home/cachorro/Documentos/Proyectos/popolo-senadores-mex/tests
```

No hay cambios esperados fuera de `/home/cachorro/Documentos/Proyectos/popolo-senadores-mex`.
