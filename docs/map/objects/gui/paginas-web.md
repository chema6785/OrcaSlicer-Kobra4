---
type: object
title: "Páginas web internas"
description: "inicio, asistente de impresoras y cámara"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/WebGuideDialog.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Páginas web internas

HTML de `resources/web` mostrado en un WebView, con mensajes JSON hacia C++.

## Por qué es así

Cada sistema trae un motor distinto (WebView2, WebKit): lo que va en uno puede fallar en otro.

## Forma

- Asistente: `src/slic3r/GUI/WebGuideDialog.hpp:59` (`class GuideFrame : public DPIDialog`)
- Cámara de Anycubic: `resources/web/anycubic/camera.html`

## Conectado con

- **se une a:** [perfiles-sistema](../plataforma/perfiles-sistema.md), [inicio-sesion-anycubic](../kobra4-orca/inicio-sesion-anycubic.md), [agente-anycubic](../kobra4-orca/agente-anycubic.md)
- **se parece pero no es:** [pagina-movil](../kobra4-servidor/pagina-movil.md)

## Si cambias esto

- **Afecta:** los textos: salen de los `.po` y la ventana los inyecta como `ORCA_UI_STRINGS` (los usa `resources/web/include/i18n.js`)
- **No afecta:** la página del servidor

## Ver

- `src/slic3r/GUI/WebGuideDialog.cpp`
- `src/slic3r/GUI/WebViewDialog.cpp`
- `resources/web/anycubic/camera.html`
