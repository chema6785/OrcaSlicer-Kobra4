---
type: object
title: "Archivo de proyecto (3MF)"
description: "lee y escribe .3mf con modelo, placas, ajustes y G-code"
cluster: nucleo
universe: live
status: verified
entity: src/libslic3r/Format/bbs_3mf.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Archivo de proyecto (3MF)

Todo lo que guarda «Guardar proyecto», y también el `.gcode.3mf` ya laminado.

## Por qué es así

Compatibilidad obligatoria hacia atrás, y con los archivos de Bambu Studio y MakerWorld; por eso el código y los nombres internos son `bbs_`.

## Forma

- Leer: `src/libslic3r/Format/bbs_3mf.cpp:9654` (`bool load_bbs_3mf(`); escribir: `src/libslic3r/Format/bbs_3mf.cpp:9808` (`bool store_bbs_3mf(`)
- Ajustes dentro del zip: `src/libslic3r/Format/bbs_3mf.cpp:234` (`BBS_PROJECT_CONFIG_FILE = `)

## Conectado con

- **se une a:** [modelo](modelo.md), [perfiles](perfiles.md), [plataforma-gui](../gui/plataforma-gui.md), [laminado-cli](../kobra4-servidor/laminado-cli.md)
- **se parece pero no es:** `Format/3mf.cpp`, el formato heredado de PrusaSlicer

## Si cambias esto

- **Afecta:** proyectos de todos los usuarios; el servidor lee y recorta estos archivos por su cuenta en `slicing.py`
- **No afecta:** STL, STEP y OBJ, que tienen su lector en `src/libslic3r/Format`

## Ver

- `src/libslic3r/Format/bbs_3mf.cpp`
- `src/libslic3r/Format/bbs_3mf.hpp`
