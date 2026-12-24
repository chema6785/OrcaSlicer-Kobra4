---
type: object
title: "Lienzo 3D (`GLCanvas3D`)"
description: "dibuja la placa y recibe el ratón y el teclado"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/GLCanvas3D.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Lienzo 3D (`GLCanvas3D`)

La vista OpenGL que comparten Preparar, Vista previa y el montaje.

## Por qué es así

Una sola clase para varias vistas: un cambio para una puede afectar a las otras.

## Forma

- Lienzo: `src/slic3r/GUI/GLCanvas3D.hpp:240` (`class GLCanvas3D`)
- Volumen dibujado: `src/slic3r/GUI/3DScene.hpp:87` (`class GLVolume`)
- Selección: `src/slic3r/GUI/Selection.hpp:46` (`class Selection`)

## Conectado con

- **contiene:** [herramientas-3d](herramientas-3d.md)
- **pertenece a:** [plataforma-gui](plataforma-gui.md)
- **se une a:** [placas](placas.md), [visor-gcode](visor-gcode.md), [modelo](../nucleo/modelo.md)

## Si cambias esto

- **Afecta:** rendimiento con escenas grandes y las tres vistas
- **No afecta:** el G-code

## Ver

- `src/slic3r/GUI/GLCanvas3D.cpp`
- `src/slic3r/GUI/GLCanvas3D.hpp`
- `docs/HLSD/scene-benchmark.md`
- `docs/HLSD/selection-outline.md`
- `docs/HLSD/section-view.md`
