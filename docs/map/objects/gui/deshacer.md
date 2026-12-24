---
type: object
title: "Deshacer y rehacer (`UndoRedo::Stack`)"
description: "copias del modelo por serialización"
cluster: gui
universe: live
status: cited
entity: src/slic3r/Utils/UndoRedo.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Deshacer y rehacer (`UndoRedo::Stack`)

Cada acción guarda una instantánea del modelo; lo que no cambia se comparte.

## Por qué es así

Serializa con cereal los objetos con `ObjectID`; un miembro nuevo de `Model` que no se serialice se pierde al deshacer.

## Forma

- Pila: `src/slic3r/Utils/UndoRedo.hpp:118` (`class Stack`)
- Tomar instantánea: `src/slic3r/GUI/Plater.cpp:15625` (`void Plater::priv::take_snapshot(`)

## Conectado con

- **pertenece a:** [plataforma-gui](plataforma-gui.md)
- **se une a:** [modelo](../nucleo/modelo.md), [herramientas-3d](herramientas-3d.md)

## Si cambias esto

- **Afecta:** todas las acciones que editan el modelo
- **No afecta:** el deshacer propio de [pestana-design](pestana-design.md); los cambios de perfiles

## Ver

- `src/slic3r/Utils/UndoRedo.cpp`
- `src/slic3r/Utils/UndoRedo.hpp`
