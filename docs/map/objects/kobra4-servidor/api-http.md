---
type: object
title: "API HTTP del servidor"
description: "rutas, autenticación y descubrimiento en la red"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/k4server.py
verified: 2026-12-24 @ bdb73d3c
---

# API HTTP del servidor

Todas las rutas viven en un solo `Handler`, creado por `make_handler` con la configuración y los trabajos.

## Por qué es así

Solo librería estándar, para que el .exe sea pequeño y no haya dependencias. Hay cuatro formas de entrar, cada una con el alcance mínimo: contraseña (cookie o Basic), token de un uso de la foto, clave del botón de ntfy, y la clave de Orca, que solo vale desde 127.0.0.1 y para `/api/orca/*`.

## Forma

- Rutas (busca `path ==`): `tools/kobra4_server/k4server.py:2558` (`def make_handler(`)
- Autenticación: `tools/kobra4_server/k4server.py:2567` (`def _has_auth(self)`)
- Descubrimiento por UDP que usa la app: `tools/kobra4_server/k4server.py:3101` (`DISCOVERY_PORT = 8764`)
- No reutiliza el puerto a propósito: `tools/kobra4_server/k4server.py:3139` (`class _Server(ThreadingHTTPServer)`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [pagina-movil](pagina-movil.md), [app-android](../kobra4-android/app-android.md), [puente-orca-cpp](../kobra4-orca/puente-orca-cpp.md), [plugin-orca](../kobra4-orca/plugin-orca.md)
- **se parece pero no es:** `HttpServer` de Orca, que solo atiende el inicio de sesión

## Si cambias esto

- **Afecta:** cuatro clientes que no se compilan juntos: [pagina-movil](pagina-movil.md), [app-android](../kobra4-android/app-android.md) y [modo-sin-pc](../kobra4-android/modo-sin-pc.md) (Java), [puente-orca-cpp](../kobra4-orca/puente-orca-cpp.md) (C++), [plugin-orca](../kobra4-orca/plugin-orca.md) (Python). Quitar o renombrar una ruta rompe apps ya instaladas
- **No afecta:** [cliente-nube-python](cliente-nube-python.md) (esa es la API de Anycubic, no la nuestra)

## Quién lo usa

- móvil, app Android, Orca del mismo PC, plugin de Orca, botones de ntfy

## Ver

- `tools/kobra4_server/k4server.py`
