---
type: object
title: "Plugin de Orca «Kobra 4 - Revisión»"
description: "revisa cada G-code exportado y crea perfiles desde Spoolman"
cluster: kobra4-orca
universe: live
status: verified
entity: tools/kobra4_server/orca_plugin/kobra4_review_any.py
verified: 2026-12-24 @ bdb73d3c
---

# Plugin de Orca «Kobra 4 - Revisión»

Un plugin en Python que corre dentro de Orca y pregunta al servidor.

## Por qué es así

Se engancha al evento de fin de exportación para revisar sin tocar C++. Los cambios de perfil se hacen desde un hilo, nunca desde el de la interfaz. Los perfiles van a un paquete local propio, así que regenerarlos no pisa los del usuario.

## Forma

- Capacidad: `tools/kobra4_server/orca_plugin/kobra4_review_any.py:251` (`class Kobra4Review(`)
- Gancho: `tools/kobra4_server/orca_plugin/kobra4_review_any.py:356` (`def on_lifecycle_event(`)
- Aplicar arreglos: `tools/kobra4_server/orca_plugin/kobra4_review_any.py:393` (`def apply_fix(self)`)
- Escribir perfiles: `tools/kobra4_server/orca_plugin/kobra4_review_any.py:143` (`def write_bundle(`); versión que Orca acepta: `tools/kobra4_server/orca_plugin/kobra4_review_any.py:69` (`PRESET_VERSION = `)

## Conectado con

- **se une a:** [puente-servidor](../kobra4-servidor/puente-servidor.md), [sistema-plugins](../gui/sistema-plugins.md), [revision-gcode](../kobra4-servidor/revision-gcode.md)
- **se parece pero no es:** [puente-orca-cpp](puente-orca-cpp.md), que está compilado en Orca

## Si cambias esto

- **Afecta:** depende de la API de plugins de upstream (`orca.host.*`, `LifecycleEvent`): repásalo en cada fusión
- **No afecta:** el servidor sin Orca

## Ver

- `tools/kobra4_server/orca_plugin/kobra4_review_any.py`
- `tools/kobra4_server/orca_presets.py`
