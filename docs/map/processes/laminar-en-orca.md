---
type: process
title: "Laminar en la ventana"
description: "del cambio de un ajuste al G-code temporal y la vista previa"
status: verified
consumes: [../objects/nucleo/modelo.md, ../objects/nucleo/definicion-ajustes.md]
produces: [../objects/nucleo/exportar-gcode.md, ../objects/gui/visor-gcode.md]
verified: 2026-12-24 @ bdb73d3c
---

# Laminar en la ventana

Un cambio en modelo o ajustes acaba en un G-code nuevo rehaciendo solo lo necesario.

## Entrada → movimiento → salida

Entran el modelo y la configuración completa. `apply` compara con la copia anterior y marca qué pasos caducan; un hilo los rehace. Salen un G-code temporal y los datos de la vista previa.

## Por qué es así

Laminar sobre el modelo vivo obligaría a bloquear la ventana; rehacer todo siempre haría lento cada cambio.

## Pasos

1. La ventana entrega modelo y ajustes `src/slic3r/GUI/Plater.cpp:11721` (`Plater::priv::update_background_process(`)
2. Se decide qué caduca `src/libslic3r/PrintApply.cpp:1355` (`Print::ApplyStatus Print::apply(`)
3. El hilo lamina `src/slic3r/GUI/BackgroundSlicingProcess.cpp:223` (`void BackgroundSlicingProcess::process_fff()`) con `src/libslic3r/Print.cpp:3445` (`void Print::process(`)
4. Se escribe el G-code `src/libslic3r/GCode.cpp:2852` (`void GCode::do_export(`)
5. La ventana recibe el final `src/slic3r/GUI/Plater.cpp:13671` (`void Plater::priv::on_process_completed(`)

## Si cambias esto

- **Afecta:** [impresion](../objects/nucleo/impresion.md), [laminado-en-segundo-plano](../objects/gui/laminado-en-segundo-plano.md), [visor-gcode](../objects/gui/visor-gcode.md), [plugin-orca](../objects/kobra4-orca/plugin-orca.md) (escucha el fin de exportación)
- **No afecta:** el laminado del móvil ([trabajo-del-movil](trabajo-del-movil.md))

## Ver

- `src/slic3r/GUI/BackgroundSlicingProcess.cpp`
- `src/libslic3r/Print.cpp`
