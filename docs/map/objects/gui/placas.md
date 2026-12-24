---
type: object
title: "Placas (`PartPlate`)"
description: "varias camas en un mismo proyecto"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/PartPlate.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Placas (`PartPlate`)

Cada placa tiene sus objetos, sus ajustes y su propio resultado de laminado.

## Por qué es así

Las placas viven en un único espacio 3D, separadas; la coordenada de un objeto depende de su placa.

## Forma

- Placa: `src/slic3r/GUI/PartPlate.hpp:109` (`class PartPlate :`); lista: `src/slic3r/GUI/PartPlate.hpp:787` (`class PartPlateList : public ObjectBase`)

## Conectado con

- **pertenece a:** [plataforma-gui](plataforma-gui.md)
- **se une a:** [impresion](../nucleo/impresion.md) (una por placa), [proyecto-3mf](../nucleo/proyecto-3mf.md), [lienzo-3d](lienzo-3d.md)

## Si cambias esto

- **Afecta:** «laminar todo», guardar proyecto, ordenar piezas
- **No afecta:** proyectos de una sola placa, en lo visible

## Ver

- `src/slic3r/GUI/PartPlate.cpp`
- `src/slic3r/GUI/PartPlate.hpp`
