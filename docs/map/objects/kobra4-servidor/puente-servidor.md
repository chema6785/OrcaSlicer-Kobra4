---
type: object
title: "Puente con Orca, lado servidor"
description: "archivo con puerto y clave, y rutas /api/orca"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/orca_bridge.py
verified: 2026-12-24 @ bdb73d3c
---

# Puente con Orca, lado servidor

Al arrancar, el servidor escribe `orca_bridge.json` con su puerto y una clave nueva; Orca y el plugin lo leen para hablarle.

## Por qué es así

Sin configuración: si el archivo no está, el servidor no corre y Orca no pregunta nada. La clave cambia en cada arranque y solo vale desde 127.0.0.1. El token de Anycubic viaja por aquí porque iniciar sesión en Orca caduca el del servidor.

## Forma

- Archivo y clave: `tools/kobra4_server/orca_bridge.py:27` (`def write_token(`), cabecera `tools/kobra4_server/orca_bridge.py:16` (`HEADER = `)
- Respuesta al diálogo: `tools/kobra4_server/k4server.py:829` (`def orca_check(`)
- Reparto enviado: `tools/kobra4_server/k4server.py:964` (`def orca_sent(`); token nuevo: `tools/kobra4_server/k4server.py:899` (`def orca_login(`)
- Perfiles y calibración para el plugin: `tools/kobra4_server/orca_presets.py:54` (`def filament_entries(`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [puente-orca-cpp](../kobra4-orca/puente-orca-cpp.md), [plugin-orca](../kobra4-orca/plugin-orca.md)
- **se parece pero no es:** el agente de impresora ([agente-anycubic](../kobra4-orca/agente-anycubic.md)), que habla con la nube

## Si cambias esto

- **Afecta:** el JSON lo leen dos clientes: C++ (`check`, `sent`, `token`) y el plugin (`review`, `spools`, `calibration`). Un Orca ya instalado sigue con el formato viejo
- **No afecta:** el móvil: usa contraseña y otras rutas

## Quién lo usa

- Orca y plugin del mismo PC

## Ver

- `tools/kobra4_server/orca_bridge.py`
- `tools/kobra4_server/orca_presets.py`
