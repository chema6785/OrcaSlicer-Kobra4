---
type: object
title: "Cabecera del ACE en el G-code (`AnycubicHeader`)"
description: "líneas paint_info y project_info que lee la Kobra 4"
cluster: kobra4-orca
universe: live
status: verified
entity: src/libslic3r/GCode/AnycubicHeader.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Cabecera del ACE en el G-code (`AnycubicHeader`)

Dos líneas al principio del G-code dicen al firmware qué color y material es cada herramienta y los volúmenes de purga.

## Por qué es así

La purga la hace el firmware al recibir `T<n>`, no el G-code. Se activa solo si `printer_model` está en una lista cerrada, para no tocar el G-code de otras impresoras.

## Forma

- Condición: `src/libslic3r/GCode/AnycubicHeader.cpp:34` (`bool anycubic_ace_header_wanted(`)
- Modelos: `src/libslic3r/GCode/AnycubicHeader.cpp:19` (`ace_printer_models{`)
- Texto: `src/libslic3r/GCode/AnycubicHeader.cpp:44` (`std::string anycubic_ace_header(`)
- Dónde se escribe: `src/libslic3r/GCode.cpp:4321` (`if (anycubic_ace_header_wanted(print.config()))`)

## Conectado con

- **pertenece a:** [exportar-gcode](../nucleo/exportar-gcode.md)
- **se une a:** [cliente-nube-python](../kobra4-servidor/cliente-nube-python.md) (`read_paint_info` lee `paint_info`), [perfiles-kobra4](perfiles-kobra4.md)
- **se parece pero no es:** el bloque de estadísticas del final, que añade la subida

## Si cambias esto

- **Afecta:** el reparto de ranuras en servidor y app, la purga, `tests/fff_print/test_anycubic_header.cpp`. Renombrar `printer_model` en el perfil la apaga sin avisar
- **No afecta:** el G-code de cualquier otra impresora

## Ver

- `src/libslic3r/GCode/AnycubicHeader.cpp`
- `src/libslic3r/GCode/AnycubicHeader.hpp`
