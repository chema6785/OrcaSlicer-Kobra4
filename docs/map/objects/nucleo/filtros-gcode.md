---
type: object
title: "Filtros del G-code"
description: "costura, enfriamiento, espiral, presión, ventilador y viajes"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/GCode/SeamPlacer.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Filtros del G-code

Piezas de `src/libslic3r/GCode/` que colocan la costura o reescriben el texto ya generado.

## Por qué es así

Cada una resuelve un efecto físico y se puede apagar; con su ajuste desactivado el G-code debe salir idéntico.

## Forma

- Costura: `src/libslic3r/GCode/SeamPlacer.hpp:132` (`class SeamPlacer`)
- Enfriamiento: `src/libslic3r/GCode/CoolingBuffer.hpp:29` (`class CoolingBuffer`); ventilador: `src/libslic3r/GCode/FanMover.hpp:33` (`class FanMover`)
- Espiral: `src/libslic3r/GCode/SpiralVase.hpp:13` (`class SpiralVase`); presión: `src/libslic3r/GCode/PressureEqualizer.hpp:26` (`class PressureEqualizer`), `src/libslic3r/GCode/AdaptivePAProcessor.hpp:26` (`class AdaptivePAProcessor`)
- Viajes sin cruzar paredes: `src/libslic3r/GCode/AvoidCrossingPerimeters.hpp:19` (`class AvoidCrossingPerimeters`)

## Conectado con

- **pertenece a:** [exportar-gcode](exportar-gcode.md)
- **se une a:** [definicion-ajustes](definicion-ajustes.md)

## Si cambias esto

- **Afecta:** tiempos por capa, calidad y las reglas de [revision-gcode](../kobra4-servidor/revision-gcode.md) que imitan estos efectos
- **No afecta:** los pasos por objeto: no hay que volver a cortar

## Ver

- `src/libslic3r/GCode/SeamPlacer.hpp`
- `src/libslic3r/GCode/CoolingBuffer.hpp`
- `docs/HLSD/seam-alignment.md`
- `docs/HLSD/layer-cooling-time.md`
- `docs/HLSD/travel-optimization.md`
