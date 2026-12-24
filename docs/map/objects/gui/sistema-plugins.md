---
type: object
title: "Sistema de plugins de Python"
description: "intérprete incrustado, permisos y tipos de plugin"
cluster: gui
universe: live
status: cited
entity: src/slic3r/plugin/PluginManager.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Sistema de plugins de Python

Carga plugins de Python que añaden páginas, agentes, scripts o pasos del laminado.

## Por qué es así

Un plugin puede ser de cualquiera: sus permisos se declaran y se vigilan. El GIL y el hilo de la interfaz son el riesgo principal; por eso los ganchos tienen reglas de hilo.

## Forma

- Gestor: `src/slic3r/plugin/PluginManager.hpp:145` (`class PluginManager`)
- Ganchos: `src/slic3r/plugin/PluginHooks.cpp`; eventos: `src/libslic3r/LifecycleEvents.hpp:19` (`enum class LifecycleEvent`)
- Ejemplos: `sandboxes`

## Conectado con

- **se une a:** [impresion](../nucleo/impresion.md), [agentes-impresora](agentes-impresora.md), [perfiles](../nucleo/perfiles.md), [plugin-orca](../kobra4-orca/plugin-orca.md)

## Si cambias esto

- **Afecta:** plugins ya instalados, el de la Kobra 4 incluido; el orden de `kStepNames`
- **No afecta:** quien no tiene plugins

## Ver

- `src/slic3r/plugin/PluginManager.hpp`
- `src/slic3r/plugin/PluginHooks.cpp`
- `docs/HLSD/plugin-permissions.md`
- `docs/HLSD/preset-plugin-api.md`
- `docs/HLSD/python-plugin-async-bridge.md`
