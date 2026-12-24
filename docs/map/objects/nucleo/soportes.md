---
type: object
title: "Soportes"
description: "normales, de árbol y orgánicos"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/Support/TreeSupport.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Soportes

Tres generadores para sostener voladizos, elegidos por el tipo y estilo de soporte.

## Por qué es así

El árbol clásico y el orgánico (`TreeSupport3D`) son algoritmos distintos con nombres parecidos.

## Forma

- Normales: `src/libslic3r/Support/SupportMaterial.hpp:22` (`class PrintObjectSupportMaterial`)
- Árbol: `src/libslic3r/Support/TreeSupport.hpp:368` (`class TreeSupport`)
- Orgánicos: `src/libslic3r/Support/TreeSupport3D.cpp`
- Capa de soporte: `src/libslic3r/Layer.hpp:304` (`class SupportLayer : public Layer`)

## Conectado con

- **pertenece a:** [objeto-impresion](objeto-impresion.md)
- **se une a:** [pintura](pintura.md) (soporte pintado), [exportar-gcode](exportar-gcode.md)

## Si cambias esto

- **Afecta:** tiempo y material estimados, la torre de purga si el soporte usa otro filamento, los avisos de vuelco del servidor
- **No afecta:** las paredes y el relleno del objeto

## Ver

- `src/libslic3r/Support/TreeSupport.hpp`
- `src/libslic3r/Support/SupportMaterial.hpp`
- `src/libslic3r/Support/TreeSupport3D.hpp`
