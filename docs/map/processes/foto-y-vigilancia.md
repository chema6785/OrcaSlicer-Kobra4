---
type: process
title: "Foto y vigilancia de la impresión"
description: "del aviso de cada minuto a la foto, el detector y la pausa"
status: cited
consumes: [../objects/kobra4-servidor/trabajos.md]
produces: [../objects/kobra4-servidor/camara-y-fallos.md]
verified: 2026-12-24 @ bdb73d3c
---

# Foto y vigilancia de la impresión

Mientras imprime, el servidor saca fotos, las guarda en el álbum y busca fallos.

## Entrada → movimiento → salida

Entra una impresión en marcha. Un navegador oculto se une a la cámara y manda un fotograma. Salen fotos, un aviso si dos seguidas son sospechosas y, si se activó, una pausa.

## Por qué es así

Un solo navegador de foto a la vez y siempre se cierra: si quedara abierto, se acumularían hasta agotar la memoria.

## Pasos

1. Decidir si toca `tools/kobra4_server/k4server.py:973` (`def _monitor(self)`)
2. Abrir el navegador `tools/kobra4_server/k4server.py:320` (`def camera_snapshot(`)
3. Comparar `tools/kobra4_server/k4server.py:519` (`def watch_frame(`) con `tools/kobra4_server/failwatch.py:135` (`class Watcher:`)

## Si cambias esto

- **Afecta:** [camara-y-fallos](../objects/kobra4-servidor/camara-y-fallos.md), [servicio-y-widget](../objects/kobra4-android/servicio-y-widget.md)
- **No afecta:** la cámara en vivo de la página ni la de Orca

## Ver

- `tools/kobra4_server/k4server.py`
- `tools/kobra4_server/failwatch.py`
