---
type: process
title: "Imprimir en la Kobra 4 desde Orca"
description: "del botón Imprimir placa a la nube de Anycubic"
status: verified
consumes: [../objects/nucleo/exportar-gcode.md, ../objects/kobra4-orca/dialogo-imprimir.md]
produces: [../objects/kobra4-orca/agente-anycubic.md, ../objects/kobra4-servidor/bobinas.md]
verified: 2026-12-24 @ bdb73d3c
---

# Imprimir en la Kobra 4 desde Orca

El G-code laminado sale por la nube con un reparto de ranuras, y el servidor del PC se entera.

## Entrada → movimiento → salida

Entran el G-code y las ranuras elegidas. El agente sube el archivo, espera a que la nube lo lea y da la orden. Salen una impresión en marcha y un aviso local para descontar el filamento.

## Por qué es así

La nube tarda en leer un archivo recién subido, así que se reintenta. Sin avisar al servidor, el gasto se descontaría adivinando la ranura.

## Pasos

1. El diálogo pregunta por bobinas `src/slic3r/GUI/SelectMachine.cpp:3153` (`void SelectMachineDialog::update_kobra4_spools(`)
2. Se lanza la tarea `src/slic3r/GUI/Jobs/PrintJob.cpp:160` (`void PrintJob::process(`)
3. El agente base sube y ordena `src/slic3r/Utils/MoonrakerPrinterAgent.cpp:476` (`int MoonrakerPrinterAgent::start_local_print(`)
4. Anycubic pone el transporte `src/slic3r/Utils/AnycubicPrinterAgent.cpp:754` (`bool AnycubicPrinterAgent::print_uploaded_file(`)
5. Se avisa al servidor `src/slic3r/Utils/AnycubicPrinterAgent.cpp:794` (`Kobra4Bridge::notify_sent(filename, slots);`)

## Si cambias esto

- **Afecta:** [nube-anycubic-cpp](../objects/kobra4-orca/nube-anycubic-cpp.md), [puente-orca-cpp](../objects/kobra4-orca/puente-orca-cpp.md), [gasto-de-bobinas](gasto-de-bobinas.md)
- **No afecta:** quien no activa «Usar agentes de impresora»: usa [hosts-impresion](../objects/gui/hosts-impresion.md)

## Ver

- `src/slic3r/Utils/AnycubicPrinterAgent.cpp`
- `docs/HLSD/anycubic-cloud.md`
