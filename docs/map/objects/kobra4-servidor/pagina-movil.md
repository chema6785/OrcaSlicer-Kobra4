---
type: object
title: "Página del móvil (`PAGE`)"
description: "HTML y JavaScript en una cadena dentro de k4server.py"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/k4server.py
verified: 2026-12-24 @ bdb73d3c
---

# Página del móvil (`PAGE`)

La interfaz del móvil es una cadena de Python, no un archivo aparte.

## Por qué es así

Un solo .exe sin recursos que extraer. El precio es que Python no detecta errores de JavaScript: tras tocarla, extrae el `<script>` y pasa `node --check`.

## Forma

- Página: `tools/kobra4_server/k4server.py:2017` (`PAGE = r"""`), hasta `tools/kobra4_server/k4server.py:2465` (`MANIFEST = {`)
- Página de la cámara (WebRTC de Agora): `tools/kobra4_server/k4server.py:2475` (`CAMERA_PAGE = r"""`)
- Visor 3D, otra cadena servida en `/viewer.js`: `tools/kobra4_server/viewer.py:6` (`VIEWER_JS`)

## Conectado con

- **pertenece a:** [api-http](api-http.md)
- **se une a:** [app-android](../kobra4-android/app-android.md) (la abre en un WebView y le ofrece `window.Kobra4App` y `window.k4Tag`)
- **se parece pero no es:** `sinpc.html` ([modo-sin-pc](../kobra4-android/modo-sin-pc.md)), la página que la app usa cuando el PC no responde

## Si cambias esto

- **Afecta:** la app Android (es la misma página dentro del WebView), los navegadores con la página ya abierta, las fotos automáticas si tocas `CAMERA_PAGE` ([camara-y-fallos](camara-y-fallos.md))
- **No afecta:** `sinpc.html`: si la función debe existir también sin PC, hay que escribirla allí aparte

## Quién lo usa

- navegador del móvil y WebView de la app

## Ver

- `tools/kobra4_server/k4server.py`
- `tools/kobra4_server/viewer.py`
