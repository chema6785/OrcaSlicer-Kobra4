---
type: object
title: "Cámara, fotos y vigilancia de fallos"
description: "navegador oculto que hace fotos y detector de fallos por comparación"
cluster: kobra4-servidor
universe: live
status: cited
entity: tools/kobra4_server/failwatch.py
verified: 2026-12-24 @ bdb73d3c
---

# Cámara, fotos y vigilancia de fallos

Un Chrome o Edge oculto abre la página de la cámara, manda un fotograma y el servidor compara cada foto con las anteriores.

## Por qué es así

La cámara es WebRTC de Agora: solo un navegador puede ver un fotograma. Python no decodifica JPEG, así que la página manda además una copia gris pequeña para el detector. Este avisa con dos fotos sospechosas seguidas y, como mucho, pausa; nunca detiene.

## Forma

- Sacar la foto: `tools/kobra4_server/k4server.py:317` (`def camera_snapshot(`)
- Cerrar todos los navegadores ocultos: `tools/kobra4_server/k4server.py:1820` (`def kill_snapshot_browsers(`)
- Detector: `tools/kobra4_server/failwatch.py:135` (`class Watcher:`)
- Cada cuánto: `tools/kobra4_server/k4server.py:1781` (`PHOTO_EVERY = 300`), `tools/kobra4_server/k4server.py:1783` (`FAIL_EVERY = 90`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [pagina-movil](pagina-movil.md) (`CAMERA_PAGE`), [servicio-y-widget](../kobra4-android/servicio-y-widget.md) (foto en el widget)
- **se parece pero no es:** `resources/web/anycubic/camera.html`, la cámara de la página Dispositivo de Orca

## Si cambias esto

- **Afecta:** avisos de fin con foto, álbumes, botones de ntfy, widget. Si un navegador oculto queda abierto, se acumulan y agotan la memoria
- **No afecta:** la cámara dentro de Orca

## Quién lo usa

- `_monitor`: pide fotos
- página: las muestra

## Ver

- `tools/kobra4_server/failwatch.py`
- `tools/kobra4_server/k4server.py`
