---
type: object
title: "Modelo (`Model`)"
description: "objetos, volúmenes, instancias y pintura; lo que se guarda en el proyecto"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/Model.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Modelo (`Model`)

La geometría que edita el usuario: `Model` contiene `ModelObject`, y este contiene `ModelVolume` (piezas y modificadores) y `ModelInstance` (copias).

## Por qué es así

`Print` no trabaja sobre este modelo sino sobre su copia: la ventana puede seguir editando mientras se lamina. Los `ObjectID` permiten comparar las dos y rehacer solo lo cambiado.

## Forma

- Objeto: `src/libslic3r/Model.hpp:387` (`class ModelObject final`); pieza o modificador: `src/libslic3r/Model.hpp:855` (`class ModelVolume final`); copia: `src/libslic3r/Model.hpp:1471` (`class ModelInstance final`)
- Pintura de soporte, costura y color: `src/libslic3r/Model.hpp:782` (`class FacetsAnnotation final`)

## Conectado con

- **contiene:** [pintura](pintura.md)
- **se une a:** [impresion](impresion.md) (la copia por `apply`), [proyecto-3mf](proyecto-3mf.md), [deshacer](../gui/deshacer.md), [plataforma-gui](../gui/plataforma-gui.md)
- **se parece pero no es:** [objeto-impresion](objeto-impresion.md) (`PrintObject`), el mismo objeto ya en proceso de laminado

## Si cambias esto

- **Afecta:** guardado y carga de 3MF, deshacer (serialización cereal), `PrintApply.cpp`, el lienzo 3D, los enlaces de [sistema-plugins](../gui/sistema-plugins.md)
- **No afecta:** los perfiles

## Ver

- `src/libslic3r/Model.hpp`
- `src/libslic3r/Model.cpp`
