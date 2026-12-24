---
type: object
title: "Relleno (`Fill`)"
description: "patrones de relleno, superficies sólidas y alisado"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/Fill/Fill.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Relleno (`Fill`)

Agrupa superficies con los mismos parámetros y las llena con el patrón elegido.

## Por qué es así

Cada patrón es una clase que se crea por tipo; así un patrón nuevo no toca a los demás.

## Forma

- Fábrica de patrones: `src/libslic3r/Fill/FillBase.cpp:65` (`Fill* Fill::new_from_type(const InfillPattern type)`)
- Agrupar y llenar: `src/libslic3r/Fill/Fill.cpp:917` (`std::vector<SurfaceFill> group_fills(`), `src/libslic3r/Fill/Fill.cpp:1371` (`void Layer::make_fills(`)
- Alisado: `src/libslic3r/Fill/Fill.cpp:1727` (`void Layer::make_ironing()`)

## Conectado con

- **pertenece a:** [objeto-impresion](objeto-impresion.md)
- **se une a:** [perimetros](perimetros.md), [definicion-ajustes](definicion-ajustes.md) (enum `InfillPattern`)

## Si cambias esto

- **Afecta:** un patrón nuevo necesita enum, nombre, fábrica e icono en `resources/images`
- **No afecta:** las paredes

## Ver

- `src/libslic3r/Fill/Fill.cpp`
- `src/libslic3r/Fill/FillBase.cpp`
- `docs/HLSD/adaptive-infill.md`
- `docs/HLSD/separated-infills.md`
- `docs/HLSD/multiline-infill.md`
