---
type: object
title: "Definición de ajustes (`PrintConfigDef`)"
description: "todos los ajustes de impresión, impresora y filamento, con tipo, rango y texto"
cluster: nucleo
universe: live
status: verified
entity: src/libslic3r/PrintConfig.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Definición de ajustes (`PrintConfigDef`)

Cada ajuste se declara una vez en `PrintConfig.cpp`; las clases estáticas y los perfiles salen de ahí.

## Por qué es así

Los proyectos y perfiles viejos se tienen que seguir abriendo: un ajuste renombrado o borrado se traduce en `handle_legacy`, nunca se quita sin más.

## Forma

- Ajustes FFF: `src/libslic3r/PrintConfig.cpp:1338` (`void PrintConfigDef::init_fff_params()`)
- Traducción de claves antiguas: `src/libslic3r/PrintConfig.cpp:9983` (`void PrintConfigDef::handle_legacy(`)
- Clases con acceso directo: `src/libslic3r/PrintConfig.hpp:1245` (`PRINT_CONFIG_CLASS_DEFINE(`)
- Configuración dinámica, por nombre: `src/libslic3r/PrintConfig.hpp:947` (`class DynamicPrintConfig : public DynamicConfig`)

## Conectado con

- **se une a:** [perfiles](perfiles.md), [pestanas-ajustes](../gui/pestanas-ajustes.md), [impresion](impresion.md), [esquema-ajustes](../kobra4-servidor/esquema-ajustes.md)
- **se parece pero no es:** `AppConfig` ([preferencias](../gui/preferencias.md)), que son las preferencias del programa

## Si cambias esto

- **Afecta:** un ajuste nuevo toca al menos cinco sitios: véase [anadir-un-ajuste](../../processes/anadir-un-ajuste.md). Además, cambiar `PrintConfig.cpp` hace que se recompile casi todo y se publique otro .exe del servidor móvil
- **No afecta:** los valores de cada impresora: están en `resources/profiles`

## Ver

- `src/libslic3r/PrintConfig.cpp`
- `src/libslic3r/PrintConfig.hpp`
- `src/libslic3r/Config.hpp`
