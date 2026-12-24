---
type: object
title: "Página Dispositivo (`DeviceManager`)"
description: "impresoras conectadas, estado, cámara y controles"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/DeviceManager.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Página Dispositivo (`DeviceManager`)

`MachineObject` guarda el estado de una impresora y `Monitor`/`StatusPanel` lo dibujan.

## Por qué es así

Nació para Bambu, por eso entiende mensajes con su forma; los demás agentes traducen a ella.

## Forma

- Impresora: `src/slic3r/GUI/DeviceManager.hpp:110` (`class MachineObject`)
- Página: `src/slic3r/GUI/Monitor.hpp:79` (`class MonitorPanel : public wxPanel, public StagedBuild, public LazyInstance<MonitorPanel>`)

## Conectado con

- **se une a:** [agentes-impresora](agentes-impresora.md), [agente-anycubic](../kobra4-orca/agente-anycubic.md), [dialogo-imprimir](../kobra4-orca/dialogo-imprimir.md)
- **se parece pero no es:** la página web del host, que sale cuando no se usan agentes

## Si cambias esto

- **Afecta:** todas las impresoras con agente; la Kobra 4 rellena solo parte de los campos
- **No afecta:** imprimir desde el móvil

## Ver

- `src/slic3r/GUI/DeviceManager.cpp`
- `src/slic3r/GUI/DeviceManager.hpp`
- `src/slic3r/GUI/StatusPanel.cpp`
