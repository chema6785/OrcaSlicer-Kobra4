---
type: process
title: "Revisar un G-code exportado en Orca"
description: "del evento de exportación al panel de avisos"
status: verified
consumes: [../objects/nucleo/exportar-gcode.md, ../objects/kobra4-orca/plugin-orca.md]
produces: [../objects/kobra4-servidor/revision-gcode.md]
verified: 2026-12-24 @ bdb73d3c
---

# Revisar un G-code exportado en Orca

Cada vez que Orca termina de exportar, el plugin pide la revisión al servidor y enseña los avisos.

## Entrada → movimiento → salida

Entra la ruta del G-code. El plugin la manda por el puente en un hilo; el servidor la analiza. Salen avisos y arreglos que se aplican al perfil de proceso.

## Por qué es así

Hacerlo en el hilo del evento congelaría Orca. Pasar la ruta y no el archivo vale porque es el mismo PC.

## Pasos

1. Llega el evento `tools/kobra4_server/orca_plugin/kobra4_review_any.py:356` (`def on_lifecycle_event(`)
2. El servidor revisa `tools/kobra4_server/k4server.py:918` (`def orca_review(`)
3. Aplicar un arreglo `tools/kobra4_server/orca_plugin/kobra4_review_any.py:393` (`def apply_fix(self)`)

## Si cambias esto

- **Afecta:** [puente-servidor](../objects/kobra4-servidor/puente-servidor.md), [sistema-plugins](../objects/gui/sistema-plugins.md)
- **No afecta:** exportar: funciona igual sin servidor

## Ver

- `tools/kobra4_server/orca_plugin/kobra4_review_any.py`
- `tools/kobra4_server/gcode_check.py`
