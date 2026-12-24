---
type: object
title: "Agentes de impresora (`IPrinterAgent`)"
description: "interfaz para hablar con impresoras de varias marcas"
cluster: gui
universe: live
status: verified
entity: src/slic3r/Utils/IPrinterAgent.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Agentes de impresora (`IPrinterAgent`)

Cada marca implementa la misma interfaz: conectar, leer estado, enviar órdenes e imprimir.

## Por qué es así

Separa la impresora (`IPrinterAgent`) de la cuenta en la nube (`ICloudServiceAgent`). Está detrás de la preferencia `use_printer_agents`; sin ella se usan los [hosts-impresion](hosts-impresion.md).

## Forma

- Impresora: `src/slic3r/Utils/IPrinterAgent.hpp:93` (`class IPrinterAgent`); cuenta: `src/slic3r/Utils/ICloudServiceAgent.hpp:48` (`class ICloudServiceAgent`)
- Registro de todos: `src/slic3r/Utils/NetworkAgentFactory.cpp:184` (`register_all_agents()`)
- Moonraker, del que hereda la Kobra 4: `src/slic3r/Utils/MoonrakerPrinterAgent.cpp:476` (`int MoonrakerPrinterAgent::start_local_print(`)

## Conectado con

- **contiene:** [agente-anycubic](../kobra4-orca/agente-anycubic.md)
- **se une a:** [gestor-dispositivos](gestor-dispositivos.md), [tareas-gui](tareas-gui.md), [perfiles-sistema](../plataforma/perfiles-sistema.md) (clave `printer_agent`)
- **se parece pero no es:** `NetworkAgent`, la fachada que los envuelve

## Si cambias esto

- **Afecta:** todos los agentes y los de plugins (`printerAgent`)
- **No afecta:** la subida clásica por `PrintHost`

## Ver

- `src/slic3r/Utils/IPrinterAgent.hpp`
- `src/slic3r/Utils/NetworkAgentFactory.cpp`
- `src/slic3r/Utils/MoonrakerPrinterAgent.cpp`
- `src/slic3r/Utils/NetworkAgent.hpp`
- `docs/HLSD/printer-agent.md`
