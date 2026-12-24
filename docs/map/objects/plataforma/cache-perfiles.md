---
type: object
title: "Caché de perfiles (`.opc`)"
description: "perfiles empaquetados en binario para arrancar rápido"
cluster: plataforma
universe: live
status: cited
entity: src/libslic3r/PresetCacheFormat.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Caché de perfiles (`.opc`)

Las instalaciones llevan los perfiles en `.opc` en vez de miles de JSON.

## Por qué es así

Leer todos los JSON en cada arranque era lento. El formato tiene versión y se descarta si no cuadra.

## Forma

- Formato: `src/libslic3r/PresetCacheFormat.hpp`

## Conectado con

- **se une a:** [perfiles](../nucleo/perfiles.md), [perfiles-sistema](perfiles-sistema.md)

## Si cambias esto

- **Afecta:** [laminado-cli](../kobra4-servidor/laminado-cli.md) no sabe leer `.opc`: por eso el .exe del servidor lleva copia de los JSON
- **No afecta:** ejecutar desde el árbol de fuentes, con JSON

## Ver

- `src/libslic3r/PresetCacheFormat.hpp`
- `docs/HLSD/preset-cache.md`
