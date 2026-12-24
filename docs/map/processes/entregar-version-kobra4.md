---
type: process
title: "Entregar una versión de la Kobra 4"
description: "subir el número en los tres sitios y publicar desde main"
status: verified
consumes: [../objects/kobra4-servidor/programa-windows.md, ../objects/kobra4-android/app-android.md]
produces: [../objects/plataforma/ci-kobra4.md]
verified: 2026-12-24 @ bdb73d3c
---

# Entregar una versión de la Kobra 4

Un empuje a `main` compila el .exe y el APK que instala el dueño.

## Entrada → movimiento → salida

Entran cambios probados y un número nuevo. GitHub compila y prueba. Salen como artefactos de cada ejecución; el dueño publica la release a mano.

## Por qué es así

Empujar a `main` es entregar: se pregunta antes. El número va escrito en varios sitios porque servidor y app se compilan por separado.

## Pasos

1. Servidor `tools/kobra4_server/k4server.py:55` (`VERSION = `)
2. App `tools/kobra4_android/app/build.gradle:15` (`versionName '`) y `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/BuildConfigInfo.java:5` (`VERSION = `)
3. Notas en `tools/kobra4_server/README.md`
4. Probar con `python test_k4server.py` y revisar el JavaScript de la página con `node --check`
5. Preguntar y empujar a `main`; luego, dar los enlaces de los artefactos

## Si cambias esto

- **Afecta:** [ci-kobra4](../objects/plataforma/ci-kobra4.md)
- **No afecta:** el instalador de Orca, salvo que cambie `src/`, `resources/` o `localization/`

## Ver

- `tools/kobra4_server/README.md`
- `tools/kobra4_server/CLAUDE.md`
- `.github/workflows/kobra4_server_exe.yml`
