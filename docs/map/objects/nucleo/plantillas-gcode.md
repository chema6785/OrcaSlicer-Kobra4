---
type: object
title: "Plantillas de G-code (`PlaceholderParser`)"
description: "variables y condiciones del G-code de inicio, fin y cambio"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/PlaceholderParser.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Plantillas de G-code (`PlaceholderParser`)

Evalúa `{variable}` e `{if}` en los bloques de G-code personalizados de los perfiles.

## Por qué es así

Las variables disponibles dependen del momento (inicio, capa, cambio de filamento); una variable inexistente detiene la exportación.

## Forma

- Clase: `src/libslic3r/PlaceholderParser.hpp:17` (`class PlaceholderParser`)
- Uso al exportar: `src/libslic3r/GCode.cpp:5386` (`std::string GCode::placeholder_parser_process(`)

## Conectado con

- **pertenece a:** [exportar-gcode](exportar-gcode.md)
- **se une a:** [perfiles-sistema](../plataforma/perfiles-sistema.md), [definicion-ajustes](definicion-ajustes.md)

## Si cambias esto

- **Afecta:** los bloques de G-code de todos los fabricantes: renombrar una variable rompe perfiles de terceros
- **No afecta:** los nombres `{...}` de archivo de salida usan el mismo motor, con otras variables

## Ver

- `src/libslic3r/PlaceholderParser.hpp`
- `src/libslic3r/PlaceholderParser.cpp`
