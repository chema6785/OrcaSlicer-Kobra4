---
type: object
title: "Preferencias (`AppConfig`)"
description: "OrcaSlicer.conf: idioma, tema, opciones y últimos perfiles"
cluster: gui
universe: live
status: cited
entity: src/libslic3r/AppConfig.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Preferencias (`AppConfig`)

Lo que el programa recuerda entre sesiones y no es de una impresora.

## Por qué es así

Son pares de texto por sección; no pasan por `PrintConfigDef` ni por los perfiles.

## Forma

- Clase: `src/libslic3r/AppConfig.hpp:105` (`class AppConfig`)
- Opción que activa la Kobra 4: `src/slic3r/GUI/MainFrame.cpp:907` (`use_printer_agents`)

## Conectado con

- **pertenece a:** [aplicacion](aplicacion.md)
- **se une a:** [agentes-impresora](agentes-impresora.md)
- **se parece pero no es:** [definicion-ajustes](../nucleo/definicion-ajustes.md)

## Si cambias esto

- **Afecta:** `autodetect.py` del servidor busca datos en la carpeta de configuración de Orca
- **No afecta:** el laminado

## Ver

- `src/libslic3r/AppConfig.hpp`
- `src/libslic3r/AppConfig.cpp`
- `src/slic3r/GUI/Preferences.cpp`
