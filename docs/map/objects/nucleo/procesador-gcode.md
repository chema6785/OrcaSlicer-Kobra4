---
type: object
title: "Lectura del G-code (`GCodeProcessor`)"
description: "estima tiempo y filamento y prepara la vista previa"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/GCode/GCodeProcessor.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Lectura del G-code (`GCodeProcessor`)

Vuelve a leer el G-code escrito para calcular tiempos, gasto y los movimientos que enseña la vista previa.

## Por qué es así

Lee el texto, no las capas, así también sirve para abrir un G-code ajeno. Sus etiquetas reservadas son el contrato con [exportar-gcode](exportar-gcode.md).

## Forma

- Etiquetas: `src/libslic3r/GCode/GCodeProcessor.hpp:623` (`enum class ETags : unsigned char`), `src/libslic3r/GCode/GCodeProcessor.hpp:658` (`reserved_tag(`)

## Conectado con

- **se une a:** [exportar-gcode](exportar-gcode.md), [visor-gcode](../gui/visor-gcode.md)
- **se parece pero no es:** [revision-gcode](../kobra4-servidor/revision-gcode.md), el simulador en Python del servidor

## Si cambias esto

- **Afecta:** el tiempo que se ve en Orca, en el móvil y en la nube (sale de los comentarios del G-code)
- **No afecta:** los movimientos que hará la impresora

## Ver

- `src/libslic3r/GCode/GCodeProcessor.hpp`
- `src/libslic3r/GCode/GCodeProcessor.cpp`
