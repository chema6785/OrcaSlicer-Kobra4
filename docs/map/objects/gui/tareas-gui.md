---
type: object
title: "Tareas (`Job`, `Worker`)"
description: "ordenar, orientar e imprimir en un hilo aparte"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/Jobs/PrintJob.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Tareas (`Job`, `Worker`)

Trabajos largos lanzados desde la ventana, con progreso y cancelación.

## Por qué es así

`process` corre en el hilo y no puede tocar wxWidgets; el resultado se aplica en `finalize`, ya en el hilo principal.

## Forma

- Tarea: `src/slic3r/GUI/Jobs/Job.hpp:19` (`class Job`); ejecutor: `src/slic3r/GUI/Jobs/Worker.hpp:16` (`class Worker`)
- Imprimir: `src/slic3r/GUI/Jobs/PrintJob.cpp:160` (`void PrintJob::process(`)

## Conectado con

- **se une a:** [dialogo-imprimir](../kobra4-orca/dialogo-imprimir.md), [plataforma-gui](plataforma-gui.md), [agentes-impresora](agentes-impresora.md)
- **se parece pero no es:** [trabajos](../kobra4-servidor/trabajos.md), los del servidor del móvil; [laminado-en-segundo-plano](laminado-en-segundo-plano.md)

## Si cambias esto

- **Afecta:** `PrintJob` envía a todas las impresoras con agente
- **No afecta:** el laminado

## Ver

- `src/slic3r/GUI/Jobs/PrintJob.cpp`
- `src/slic3r/GUI/Jobs/Job.hpp`
