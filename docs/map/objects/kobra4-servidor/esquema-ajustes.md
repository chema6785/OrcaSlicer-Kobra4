---
type: object
title: "Lista de ajustes en español"
description: "settings_schema.json, generado del código del fork"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/gen_settings_schema.py
verified: 2026-12-24 @ bdb73d3c
---

# Lista de ajustes en español

Los ajustes que se pueden cambiar desde el móvil, con nombre, rango y grupo, sacados del propio código de Orca.

## Por qué es así

Se genera leyendo el C++ como texto, para que nombres y rangos no se copien a mano. Por eso depende de cómo están escritos `PrintConfig.cpp` y `Tab.cpp`, no solo de lo que hacen.

## Forma

- Generador: `tools/kobra4_server/gen_settings_schema.py:166` (`def build(root`)
- Definiciones: `tools/kobra4_server/gen_settings_schema.py:117` (`def parse_definitions(`); páginas: `tools/kobra4_server/gen_settings_schema.py:82` (`def parse_layout(`)
- Ajustes añadidos a mano: `tools/kobra4_server/slicing.py:43` (`EXTRA_OPTIONS = {`)

## Conectado con

- **pertenece a:** [laminado-cli](laminado-cli.md)
- **se une a:** [definicion-ajustes](../nucleo/definicion-ajustes.md), [pestanas-ajustes](../gui/pestanas-ajustes.md), [localizacion](../plataforma/localizacion.md)
- **se parece pero no es:** `ConfigDef` de Orca, la fuente original

## Si cambias esto

- **Afecta:** «Más opciones» del móvil y los límites que aplica `sanitize`. El workflow del .exe lo regenera cuando cambian `PrintConfig.cpp` o `Tab.cpp`
- **No afecta:** los valores por defecto: salen de los perfiles

## Ver

- `tools/kobra4_server/gen_settings_schema.py`
- `tools/kobra4_server/settings_schema.json`
