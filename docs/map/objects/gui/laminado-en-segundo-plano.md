---
type: object
title: "Laminado en segundo plano (`BackgroundSlicingProcess`)"
description: "hilo que ejecuta Print::process y exporta"
cluster: gui
universe: live
status: verified
entity: src/slic3r/GUI/BackgroundSlicingProcess.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Laminado en segundo plano (`BackgroundSlicingProcess`)

Un hilo que lamina mientras la ventana sigue respondiendo.

## Por qué es así

Primero avisa de «laminado» y luego exporta a un archivo temporal. En impresoras Bambu los scripts de posproceso corren sobre ese temporal; en las demás, sobre una copia al exportar o subir, por eso la vista previa no los refleja.

## Forma

- Hilo: `src/slic3r/GUI/BackgroundSlicingProcess.cpp:369` (`void BackgroundSlicingProcess::thread_proc()`)
- Trabajo: `src/slic3r/GUI/BackgroundSlicingProcess.cpp:223` (`void BackgroundSlicingProcess::process_fff()`)
- Exportar: `src/slic3r/GUI/BackgroundSlicingProcess.cpp:857` (`void BackgroundSlicingProcess::finalize_gcode()`); preparar subida: `src/slic3r/GUI/BackgroundSlicingProcess.cpp:991` (`void BackgroundSlicingProcess::prepare_upload()`)

## Conectado con

- **pertenece a:** [plataforma-gui](plataforma-gui.md)
- **se une a:** [impresion](../nucleo/impresion.md), [visor-gcode](visor-gcode.md), [hosts-impresion](hosts-impresion.md)
- **se parece pero no es:** [tareas-gui](tareas-gui.md), el hilo de tareas generales

## Si cambias esto

- **Afecta:** laminar, exportar y subir desde la ventana; eventos que reciben los plugins
- **No afecta:** el servidor del móvil y la línea de comandos

## Ver

- `src/slic3r/GUI/BackgroundSlicingProcess.cpp`
- `src/slic3r/GUI/BackgroundSlicingProcess.hpp`
