---
type: object
title: "Herramientas 3D (gizmos)"
description: "mover, rotar, cortar, pintar, texto y demás"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/Gizmos/GLGizmosManager.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Herramientas 3D (gizmos)

Las herramientas de la barra del lienzo, dirigidas por `GLGizmosManager`.

## Por qué es así

El orden del enum `EType` debe coincidir con el orden en que se crean; insertar una en medio de uno solo activa la equivocada.

## Forma

- Gestor: `src/slic3r/GUI/Gizmos/GLGizmosManager.hpp:85` (`enum EType`)

## Conectado con

- **pertenece a:** [lienzo-3d](lienzo-3d.md)
- **se une a:** [modelo](../nucleo/modelo.md), [pintura](../nucleo/pintura.md), [deshacer](deshacer.md)

## Si cambias esto

- **Afecta:** atajos de teclado, iconos y los pasos de deshacer
- **No afecta:** las herramientas de boceto de [pestana-design](pestana-design.md)

## Ver

- `src/slic3r/GUI/Gizmos/GLGizmosManager.hpp`
- `src/slic3r/GUI/Gizmos/GLGizmosManager.cpp`
