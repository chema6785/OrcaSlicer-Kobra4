---
type: object
title: "Páginas de ajustes (`Tab`)"
description: "dónde aparece cada ajuste y cuándo se activa"
cluster: gui
universe: live
status: verified
entity: src/slic3r/GUI/Tab.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Páginas de ajustes (`Tab`)

Las páginas de proceso, filamento e impresora, y las reglas que ocultan o corrigen campos.

## Por qué es así

Definir un ajuste no lo enseña: hay que ponerlo en su página. Las reglas de activación están aparte, en `ConfigManipulation`, y las comparten los ajustes por objeto.

## Forma

- Proceso: `src/slic3r/GUI/Tab.cpp:3033` (`void TabPrint::build()`); filamento: `src/slic3r/GUI/Tab.cpp:4802` (`void TabFilament::build()`); impresora: `src/slic3r/GUI/Tab.cpp:5519` (`void TabPrinter::build()`)
- Activar campos: `src/slic3r/GUI/ConfigManipulation.cpp:769` (`void ConfigManipulation::toggle_print_fff_options(`)
- Corregir combinaciones: `src/slic3r/GUI/ConfigManipulation.cpp:339` (`void ConfigManipulation::update_print_fff_config(`)

## Conectado con

- **pertenece a:** [ventana-principal](ventana-principal.md)
- **se une a:** [definicion-ajustes](../nucleo/definicion-ajustes.md), [perfiles](../nucleo/perfiles.md), [esquema-ajustes](../kobra4-servidor/esquema-ajustes.md), [localizacion](../plataforma/localizacion.md)
- **se parece pero no es:** [preferencias](preferencias.md)

## Si cambias esto

- **Afecta:** `gen_settings_schema.py` lee `Tab.cpp` como texto: cambiar cómo se escriben las páginas puede vaciar el esquema del móvil
- **No afecta:** el resultado del laminado, salvo por las correcciones automáticas

## Ver

- `src/slic3r/GUI/Tab.cpp`
- `src/slic3r/GUI/ConfigManipulation.cpp`
- `src/slic3r/GUI/OptionsGroup.hpp`
- `.claude/skills/orca-wxwidgets/SKILL.md`
