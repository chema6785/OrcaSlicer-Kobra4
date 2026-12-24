---
type: object
title: "Perfiles en memoria (`PresetBundle`)"
description: "colecciones de impresora, proceso y filamento, y la configuración final"
cluster: nucleo
universe: live
status: verified
entity: src/libslic3r/PresetBundle.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Perfiles en memoria (`PresetBundle`)

`PresetBundle` carga los perfiles de sistema y de usuario y los mezcla en la configuración que recibe el laminado.

## Por qué es así

Un perfil solo guarda las claves de su lista: si un ajuste nuevo no se añade a `s_Preset_*_options`, funciona en la sesión pero se pierde al guardar.

## Forma

- Lista de proceso: `src/libslic3r/Preset.cpp:1183` (`s_Preset_print_options`); filamento: `src/libslic3r/Preset.cpp:1540` (`s_Preset_filament_options`); impresora: `src/libslic3r/Preset.cpp:1620` (`s_Preset_printer_options`)
- Un proveedor completo desde JSON: `src/libslic3r/PresetBundle.cpp:8150` (`PresetBundle::load_vendor_configs_from_json(`)
- Configuración final: `src/libslic3r/PresetBundle.cpp:5560` (`DynamicPrintConfig PresetBundle::full_fff_config(`)
- Sincronizar filamentos con la impresora: `src/libslic3r/PresetBundle.cpp:4595` (`PresetBundle::sync_ams_list(`)

## Conectado con

- **se une a:** [definicion-ajustes](definicion-ajustes.md), [perfiles-sistema](../plataforma/perfiles-sistema.md), [cache-perfiles](../plataforma/cache-perfiles.md), [pestanas-ajustes](../gui/pestanas-ajustes.md), [agentes-impresora](../gui/agentes-impresora.md)
- **se parece pero no es:** [perfiles-sistema](../plataforma/perfiles-sistema.md), los JSON del disco

## Si cambias esto

- **Afecta:** selección de perfiles en toda la ventana, el 3MF (incrusta los perfiles usados), la línea de comandos
- **No afecta:** el laminado en curso: ya tiene su copia de la configuración

## Ver

- `src/libslic3r/PresetBundle.cpp`
- `src/libslic3r/Preset.cpp`
- `docs/HLSD/filament_id.md`
- `docs/HLSD/preset-plugin-api.md`
