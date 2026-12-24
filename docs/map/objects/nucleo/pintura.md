---
type: object
title: "Pintura de caras (`TriangleSelector`)"
description: "soporte, costura, color y piel difusa pintados sobre la malla"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/TriangleSelector.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Pintura de caras (`TriangleSelector`)

Guarda qué triángulos, subdivididos, están pintados, y los traduce a zonas por capa.

## Por qué es así

La pintura se guarda como texto por triángulo en el 3MF; sobrevive a mover la pieza, pero no a cambiar la malla.

## Forma

- Subdivisión: `src/libslic3r/TriangleSelector.hpp:74` (`class TriangleSelector`)
- A color por capa: `src/libslic3r/MultiMaterialSegmentation.cpp`

## Conectado con

- **pertenece a:** [modelo](modelo.md)
- **se une a:** [herramientas-3d](../gui/herramientas-3d.md), [proyecto-3mf](proyecto-3mf.md), [orden-herramientas](orden-herramientas.md)

## Si cambias esto

- **Afecta:** proyectos guardados con pintura; el reparto multicolor del servidor lee la misma pintura del 3MF
- **No afecta:** los modificadores, que son volúmenes aparte

## Ver

- `src/libslic3r/TriangleSelector.hpp`
- `src/libslic3r/MultiMaterialSegmentation.hpp`
- `docs/HLSD/painted-modifiers.md`
