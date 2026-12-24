---
type: object
title: "ACE: humedad y enlace automático"
description: "tabla de secado y emparejado de ranura con bobina"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/ace_watch.py
verified: 2026-12-24 @ bdb73d3c
---

# ACE: humedad y enlace automático

Avisa cuando el ACE está húmedo para lo que lleva cargado y enlaza solo la ranura con la única bobina que encaja.

## Por qué es así

La nube no da el identificador de la etiqueta de la bobina cargada, así que solo se enlaza cuando hay una única candidata libre de ese material y color. Con la impresora apagada la nube repite la última lectura: desde la v32 se muestra «sin datos» y no se puede secar.

## Forma

- Tabla (humedad %, °C, minutos): `tools/kobra4_server/ace_watch.py:14` (`DRY = {`)
- Avisos: `tools/kobra4_server/ace_watch.py:23` (`def humidity_warnings(`); enlaces: `tools/kobra4_server/ace_watch.py:53` (`def auto_links(`)
- Orden de secado: `tools/kobra4_server/k4server.py:1223` (`def dry(self`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [bobinas](bobinas.md), [agente-anycubic](../kobra4-orca/agente-anycubic.md) (secador en la página Dispositivo)
- **se parece pero no es:** el ajuste de secado del perfil de filamento de Orca

## Si cambias esto

- **Afecta:** `tools/kobra4_android/app/src/main/assets/sinpc.html` repite la tabla `DRY` en JavaScript, con horas en lugar de minutos
- **No afecta:** el diálogo de secado de Orca, que no lee esta tabla

## Quién lo usa

- página, app y diálogo de Orca: leen avisos

## Ver

- `tools/kobra4_server/ace_watch.py`
