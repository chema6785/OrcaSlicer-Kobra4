---
type: object
title: "Entregas de la Kobra 4 en GitHub"
description: ".exe, APK, instalador de Spoolman y vigía de upstream"
cluster: plataforma
universe: live
status: verified
entity: .github/workflows/kobra4_server_exe.yml
verified: 2026-12-24 @ bdb73d3c
---

# Entregas de la Kobra 4 en GitHub

Cuatro workflows del fork, cada uno con sus rutas.

## Por qué es así

El dueño no compila nada: un empuje a `main` compila lo que instala y lo deja como artefacto de la ejecución (la release la publica a mano). Por eso empujar a `main` es entregar una versión.

## Forma

- Servidor: `.github/workflows/kobra4_server_exe.yml`; app: `.github/workflows/kobra4_android_apk.yml`
- Spoolman: `.github/workflows/kobra4_spoolman_installer.yml`
- Vigía semanal: `.github/workflows/kobra4_upstream_watch.yml`, con `tools/kobra4_server/upstream_watch.py:109` (`def main(`)

## Conectado con

- **se une a:** [programa-windows](../kobra4-servidor/programa-windows.md), [app-android](../kobra4-android/app-android.md), [instalador-spoolman](../kobra4-orca/instalador-spoolman.md), [esquema-ajustes](../kobra4-servidor/esquema-ajustes.md)
- **se parece pero no es:** [ci-upstream](ci-upstream.md)

## Si cambias esto

- **Afecta:** los artefactos que se descargan y luego se suben a Releases; la firma del APK depende de dos secretos del repositorio
- **No afecta:** ramas que no sean `main`, salvo pull requests y la rama escrita en cada workflow

## Ver

- `.github/workflows/kobra4_server_exe.yml`
- `.github/workflows/kobra4_android_apk.yml`
- `.github/workflows/kobra4_upstream_watch.yml`
- `tools/kobra4_server/upstream_watch.py`
