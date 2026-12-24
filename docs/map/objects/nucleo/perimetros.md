---
type: object
title: "Perímetros (`PerimeterGenerator`, Arachne)"
description: "paredes clásicas o de ancho variable"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/PerimeterGenerator.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Perímetros (`PerimeterGenerator`, Arachne)

Convierte el contorno de cada capa en paredes, por el método clásico o por Arachne.

## Por qué es así

Arachne varía el ancho para llenar paredes finas; el clásico mantiene ancho fijo. Los dos deben entregar el mismo tipo de extrusiones para que el resto no los distinga.

## Forma

- Clásico: `src/libslic3r/PerimeterGenerator.cpp:1462` (`void PerimeterGenerator::process_classic()`)
- Arachne: `src/libslic3r/PerimeterGenerator.cpp:2654` (`void PerimeterGenerator::process_arachne()`), con `src/libslic3r/Arachne/WallToolPaths.cpp`
- Tipos de extrusión: `src/libslic3r/ExtrusionEntity.hpp:28` (`enum ExtrusionRole`); ancho y caudal: `src/libslic3r/Flow.hpp:54` (`class Flow`)

## Conectado con

- **pertenece a:** [objeto-impresion](objeto-impresion.md)
- **se une a:** [relleno](relleno.md) (le deja las superficies), [filtros-gcode](filtros-gcode.md) (costura)

## Si cambias esto

- **Afecta:** una mejora hecha en un método suele faltar en el otro: comprueba los dos
- **No afecta:** los soportes

## Ver

- `src/libslic3r/PerimeterGenerator.cpp`
- `src/libslic3r/Arachne/WallToolPaths.cpp`
- `docs/HLSD/only-one-wall-top.md`
- `docs/HLSD/precise-seam.md`
