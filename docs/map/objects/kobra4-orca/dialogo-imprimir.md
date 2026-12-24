---
type: object
title: "Diálogo de imprimir (`SelectMachineDialog`)"
description: "elige impresora, ranuras y opciones, y muestra las bobinas de la Kobra 4"
cluster: kobra4-orca
universe: live
status: verified
entity: src/slic3r/GUI/SelectMachine.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Diálogo de imprimir (`SelectMachineDialog`)

El diálogo de «Imprimir placa» de Orca, con un recuadro propio del fork que muestra gramos, faltas y coste.

## Por qué es así

Es código de upstream muy grande; lo del fork está concentrado en `update_kobra4_spools` y `show_kobra4_spools` para que las fusiones choquen poco. La respuesta llega en otro hilo y vuelve con `CallAfter`, comprobando que el diálogo siga vivo.

## Forma

- Clase: `src/slic3r/GUI/SelectMachine.hpp:313` (`class SelectMachineDialog : public DPIDialog`)
- Consulta de bobinas: `src/slic3r/GUI/SelectMachine.cpp:3153` (`void SelectMachineDialog::update_kobra4_spools(`)
- Enviar: `src/slic3r/GUI/SelectMachine.cpp:3848` (`std::make_shared<PrintJob>(m_printer_last_select)`)

## Conectado con

- **se une a:** [puente-orca-cpp](puente-orca-cpp.md), [tareas-gui](../gui/tareas-gui.md) (`PrintJob`), [gestor-dispositivos](../gui/gestor-dispositivos.md)
- **se parece pero no es:** el diálogo de subida de [hosts-impresion](../gui/hosts-impresion.md), que sale si no se usan agentes de impresora

## Si cambias esto

- **Afecta:** todas las impresoras con agente, no solo la Kobra 4: el diálogo es compartido
- **No afecta:** lo que se imprime desde el móvil

## Ver

- `src/slic3r/GUI/SelectMachine.cpp`
- `src/slic3r/GUI/SelectMachine.hpp`
