---
type: object
title: "Impresión (`Print`)"
description: "coordina el laminado de una placa y sabe qué hay que rehacer"
cluster: nucleo
universe: live
status: verified
entity: src/libslic3r/Print.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Impresión (`Print`)

`Print` recibe modelo y configuración con `apply`, valida, ejecuta los pasos con `process` y termina en `export_gcode`.

## Por qué es así

Cada paso guarda su resultado. Al cambiar un ajuste, una lista dice qué pasos caducan; una clave que no esté en ninguna lista los caduca todos, que es seguro pero lento.

## Forma

- Pasos: `src/libslic3r/Print.hpp:108` (`enum PrintStep`) y por objeto `src/libslic3r/Print.hpp:123` (`enum PrintObjectStep`)
- Qué caduca: `src/libslic3r/Print.cpp:267` (`bool Print::invalidate_state_by_config_options(`)
- Validar: `src/libslic3r/Print.cpp:2155` (`StringObjectException Print::validate(`); ejecutar: `src/libslic3r/Print.cpp:3445` (`void Print::process(`)
- Recibir cambios: `src/libslic3r/PrintApply.cpp:1355` (`Print::ApplyStatus Print::apply(`)

## Conectado con

- **contiene:** [objeto-impresion](objeto-impresion.md), [orden-herramientas](orden-herramientas.md)
- **se une a:** [modelo](modelo.md), [definicion-ajustes](definicion-ajustes.md), [exportar-gcode](exportar-gcode.md), [laminado-en-segundo-plano](../gui/laminado-en-segundo-plano.md), [linea-de-comandos](linea-de-comandos.md)
- **se parece pero no es:** el botón de imprimir: eso es [dialogo-imprimir](../kobra4-orca/dialogo-imprimir.md) y [tareas-gui](../gui/tareas-gui.md)

## Si cambias esto

- **Afecta:** los eventos de plugins siguen estos pasos: `SlicingPipelineStepPlugin` debe mantener el orden de `kStepNames` en `PluginHooks.cpp`
- **No afecta:** la impresión SLA, que tiene su propia clase ([impresion-sla](impresion-sla.md))

## Quién lo usa

- ventana: a través de BackgroundSlicingProcess
- línea de comandos: directamente

## Ver

- `src/libslic3r/Print.cpp`
- `src/libslic3r/Print.hpp`
- `src/libslic3r/PrintApply.cpp`
