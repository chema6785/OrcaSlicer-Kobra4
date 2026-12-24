---
type: object
title: "Núcleo CAD (`CadDocument`)"
description: "documento paramétrico, bocetos y sólidos de la pestaña Design"
cluster: nucleo
universe: live
status: cited
entity: src/libslic3r/CAD/CadDocument.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Núcleo CAD (`CadDocument`)

El modelo de datos de la pestaña Design: bocetos con restricciones y operaciones que producen un sólido.

## Por qué es así

Está en `libslic3r` y no en la ventana para probarlo sin interfaz. La receta se guarda en el `ModelObject`, así un sólido diseñado se puede reeditar.

## Forma

- Documento: `src/libslic3r/CAD/CadDocument.hpp`
- Geometría sólida: `src/libslic3r/CAD/GeometryEngine.hpp`
- Receta dentro del modelo: `src/libslic3r/Model.hpp:1779` (`cad_recipe`)

## Conectado con

- **se une a:** [pestana-design](../gui/pestana-design.md), [modelo](modelo.md), [proyecto-3mf](proyecto-3mf.md)

## Si cambias esto

- **Afecta:** proyectos guardados con receta, el puente MCP de CAD
- **No afecta:** el laminado: recibe una malla normal

## Ver

- `src/libslic3r/CAD/CadDocument.hpp`
- `src/libslic3r/CAD/GeometryEngine.hpp`
- `docs/HLSD/design-tab.md`
