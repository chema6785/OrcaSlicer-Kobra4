---
type: object
title: "Orden de filamentos y torre de purga"
description: "qué filamento imprime cada capa y cómo se purga"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/GCode/ToolOrdering.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Orden de filamentos y torre de purga

`ToolOrdering` decide los cambios de filamento por capa y la torre los purga.

## Por qué es así

Hay dos torres: Bambu usa siempre `WipeTower`; las demás eligen con el ajuste `wipe_tower_type` (`type1` o `type2`, que es `WipeTower2`). En la Kobra 4 la purga la hace además el firmware con los volúmenes de [cabecera-ace](../kobra4-orca/cabecera-ace.md).

## Forma

- Capas y filamentos: `src/libslic3r/GCode/ToolOrdering.hpp:151` (`class LayerTools`), `src/libslic3r/GCode/ToolOrdering.hpp:269` (`class ToolOrdering`)
- Torres: `src/libslic3r/GCode/WipeTower.hpp:42` (`class WipeTower`), `src/libslic3r/GCode/WipeTower2.hpp:28` (`class WipeTower2`)

## Conectado con

- **pertenece a:** [impresion](impresion.md)
- **se une a:** [exportar-gcode](exportar-gcode.md), [pintura](pintura.md), [soportes](soportes.md)

## Si cambias esto

- **Afecta:** material gastado, tiempo, vista previa y simulación de la torre en el lienzo
- **No afecta:** impresiones de un solo filamento, salvo que se fuerce la torre

## Ver

- `src/libslic3r/GCode/ToolOrdering.hpp`
- `src/libslic3r/GCode/WipeTower2.hpp`
- `src/libslic3r/GCode/WipeTower.hpp`
- `docs/HLSD/prime-tower-sparse-layers.md`
- `docs/HLSD/filament-for-features.md`
