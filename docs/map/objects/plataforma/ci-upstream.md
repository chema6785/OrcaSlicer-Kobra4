---
type: object
title: "Compilaciones de Orca en GitHub (`build_*.yml`)"
description: "instaladores de los tres sistemas y comprobaciones de upstream"
cluster: plataforma
universe: live
status: verified
entity: .github/workflows/build_all.yml
verified: 2026-12-24 @ bdb73d3c
---

# Compilaciones de Orca en GitHub (`build_*.yml`)

Los workflows heredados de OrcaSlicer.

## Por qué es así

Vienen de upstream y se tocan lo menos posible. Los del fork no se llaman `build_*.yml` porque ese patrón dispara la compilación entera.

## Forma

- General: `.github/workflows/build_all.yml`; perfiles: `.github/workflows/check_profiles.yml`

## Conectado con

- **se une a:** [compilacion](compilacion.md), [perfiles-sistema](perfiles-sistema.md)
- **se parece pero no es:** [ci-kobra4](ci-kobra4.md)

## Si cambias esto

- **Afecta:** un cambio en `src/`, `deps/`, `resources/` o `localization/` en `main` lanza la compilación larga
- **No afecta:** `docs/`: este mapa no compila nada

## Ver

- `.github/workflows/build_all.yml`
- `.github/workflows/check_profiles.yml`
