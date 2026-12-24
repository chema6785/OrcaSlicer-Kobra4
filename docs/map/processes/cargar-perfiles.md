---
type: process
title: "Cargar perfiles al arrancar"
description: "de los JSON o .opc a los perfiles elegibles"
status: cited
consumes: [../objects/plataforma/perfiles-sistema.md, ../objects/plataforma/cache-perfiles.md]
produces: [../objects/nucleo/perfiles.md]
verified: 2026-12-24 @ bdb73d3c
---

# Cargar perfiles al arrancar

Los perfiles de sistema y de usuario pasan del disco a memoria, resolviendo la herencia.

## Entrada → movimiento → salida

Entran paquetes por fabricante y perfiles de usuario. Se leen de la caché si vale, o de los JSON. Salen colecciones con todos los valores resueltos.

## Por qué es así

Primero el sistema y después el usuario: el de usuario hereda por nombre de uno de sistema.

## Pasos

1. Arranca `src/libslic3r/PresetBundle.cpp:907` (`PresetsConfigSubstitutions PresetBundle::load_presets(`)
2. Cada fabricante `src/libslic3r/PresetBundle.cpp:8150` (`PresetBundle::load_vendor_configs_from_json(`)
3. Los de usuario `src/libslic3r/Preset.cpp:2048` (`void PresetCollection::load_presets(`)

## Si cambias esto

- **Afecta:** [aplicacion](../objects/gui/aplicacion.md), [linea-de-comandos](../objects/nucleo/linea-de-comandos.md)
- **No afecta:** el servidor del móvil, que aplana los JSON con su propio código ([laminado-cli](../objects/kobra4-servidor/laminado-cli.md))

## Ver

- `src/libslic3r/PresetBundle.cpp`
- `docs/HLSD/preset-cache.md`
