---
type: object
title: "Calibración"
description: "torres y patrones de temperatura, flujo, avance de presión y más"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/calib.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Calibración

Las pruebas del menú Calibración: preparan un modelo y ajustes que varían con la altura.

## Por qué es así

Usan el laminado normal con un modo especial, así prueban lo mismo que después se imprime.

## Forma

- Modos: `src/libslic3r/calib.hpp:23` (`enum class CalibMode : int`)

## Conectado con

- **se une a:** [exportar-gcode](exportar-gcode.md), [plataforma-gui](../gui/plataforma-gui.md), [definicion-ajustes](definicion-ajustes.md)
- **se parece pero no es:** la calibración que guarda el [plugin-orca](../kobra4-orca/plugin-orca.md), que copia resultados ya medidos a Spoolman

## Si cambias esto

- **Afecta:** `src/slic3r/GUI/calib_dlg.cpp` y los modelos de `resources/calib`
- **No afecta:** la calibración de Bambu desde la impresora

## Ver

- `src/libslic3r/calib.hpp`
- `src/libslic3r/calib.cpp`
- `src/slic3r/GUI/calib_dlg.cpp`
