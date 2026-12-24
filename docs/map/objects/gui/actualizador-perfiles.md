---
type: object
title: "Actualización de perfiles (`PresetUpdater`)"
description: "descarga perfiles nuevos sin cambiar de versión"
cluster: gui
universe: live
status: cited
entity: src/slic3r/Utils/PresetUpdater.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Actualización de perfiles (`PresetUpdater`)

Comprueba si hay versiones nuevas de los proveedores y las instala.

## Por qué es así

Compara la `version` del JSON del proveedor: sin subirla, el cambio no llega.

## Forma

- Clase: `src/slic3r/Utils/PresetUpdater.hpp:21` (`class PresetUpdater`)

## Conectado con

- **se une a:** [perfiles-sistema](../plataforma/perfiles-sistema.md), [cache-perfiles](../plataforma/cache-perfiles.md), [aplicacion](aplicacion.md)

## Si cambias esto

- **Afecta:** una actualización de upstream podría sustituir perfiles de Anycubic con versión mayor que la del fork; no se ha comprobado
- **No afecta:** los perfiles de usuario

## Ver

- `src/slic3r/Utils/PresetUpdater.cpp`
- `src/slic3r/Utils/PresetUpdater.hpp`
