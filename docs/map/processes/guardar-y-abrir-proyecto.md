---
type: process
title: "Guardar y abrir un proyecto"
description: "ida y vuelta entre el modelo y el .3mf"
status: cited
consumes: [../objects/nucleo/modelo.md, ../objects/nucleo/perfiles.md]
produces: [../objects/nucleo/proyecto-3mf.md]
verified: 2026-12-24 @ bdb73d3c
---

# Guardar y abrir un proyecto

El modelo, las placas y los ajustes van a un `.3mf` y vuelven.

## Entrada → movimiento → salida

Entran modelo, placas y configuración completa. Se escriben como XML y JSON dentro de un zip. Al abrir, las claves viejas se traducen y sale el mismo proyecto.

## Por qué es así

El 3MF lleva los perfiles usados dentro porque quien lo abre puede no tenerlos.

## Pasos

1. Guardar `src/slic3r/GUI/Plater.cpp:16681` (`int Plater::save_project(`) → `src/libslic3r/Format/bbs_3mf.cpp:9808` (`bool store_bbs_3mf(`)
2. Abrir `src/slic3r/GUI/Plater.cpp:8993` (`Plater::priv::load_files(`) → `src/libslic3r/Format/bbs_3mf.cpp:9654` (`bool load_bbs_3mf(`)
3. Traducir claves antiguas `src/libslic3r/PrintConfig.cpp:9983` (`void PrintConfigDef::handle_legacy(`)

## Si cambias esto

- **Afecta:** [pintura](../objects/nucleo/pintura.md), [placas](../objects/gui/placas.md), [nucleo-cad](../objects/nucleo/nucleo-cad.md), el lector del servidor en [laminado-cli](../objects/kobra4-servidor/laminado-cli.md)
- **No afecta:** los perfiles instalados

## Ver

- `src/libslic3r/Format/bbs_3mf.cpp`
- `src/slic3r/GUI/Plater.cpp`
