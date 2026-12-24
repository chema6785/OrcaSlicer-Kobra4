---
type: object
title: "Vista previa (`GCodeViewer`)"
description: "dibuja el G-code por capas, tipos, velocidad o caudal"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/GCodeViewer.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Vista previa (`GCodeViewer`)

Enseña el resultado del laminado o un G-code abierto.

## Por qué es así

Dibujar millones de segmentos lo hace la biblioteca `src/libvgcode`; el visor solo traduce y pone leyendas.

## Forma

- Clase: `src/slic3r/GUI/GCodeViewer.hpp:58` (`class GCodeViewer`)

## Conectado con

- **pertenece a:** [lienzo-3d](lienzo-3d.md)
- **se une a:** [procesador-gcode](../nucleo/procesador-gcode.md), [laminado-en-segundo-plano](laminado-en-segundo-plano.md)
- **se parece pero no es:** el visor del móvil (`viewer.py` en [pagina-movil](../kobra4-servidor/pagina-movil.md))

## Si cambias esto

- **Afecta:** un tipo de extrusión nuevo necesita color y nombre aquí y en `libvgcode`
- **No afecta:** el archivo que se imprime

## Ver

- `src/slic3r/GUI/GCodeViewer.cpp`
- `src/slic3r/GUI/GCodeViewer.hpp`
- `docs/HLSD/gcode-preview-dragging.md`
