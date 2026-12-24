---
type: process
title: "Cargar y ejecutar un plugin"
description: "del archivo .py a un gancho llamado durante el laminado"
status: cited
consumes: [../objects/gui/sistema-plugins.md]
produces: [../objects/nucleo/impresion.md]
verified: 2026-12-24 @ bdb73d3c
---

# Cargar y ejecutar un plugin

Un plugin se carga en el intérprete incrustado, registra capacidades y se le llama en su momento.

## Entrada → movimiento → salida

Entra un archivo Python. El gestor comprueba permisos y lo registra. Salen llamadas en cada paso o evento al que se apuntó.

## Por qué es así

Quien lanza el evento puede ser el hilo de laminado: el plugin no debe tocar la ventana desde ahí.

## Pasos

1. Descubrir y cargar `src/slic3r/plugin/PluginManager.hpp:145` (`class PluginManager`)
2. Conectar los ganchos en `src/slic3r/plugin/PluginHooks.cpp`
3. Llamar en cada evento `src/libslic3r/LifecycleEvents.hpp:19` (`enum class LifecycleEvent`)

## Si cambias esto

- **Afecta:** [plugin-orca](../objects/kobra4-orca/plugin-orca.md), [agentes-impresora](../objects/gui/agentes-impresora.md) (agentes en Python)
- **No afecta:** el laminado sin plugins, que debe ser idéntico

## Ver

- `src/slic3r/plugin/PluginManager.hpp`
- `src/slic3r/plugin/PluginHooks.cpp`
- `docs/HLSD/plugin-permissions.md`
