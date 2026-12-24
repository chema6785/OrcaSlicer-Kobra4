---
type: object
title: "Entrada de modelos"
description: "enlaces de Printables y Thingiverse, ZIP, carpeta vigilada y vista previa"
cluster: kobra4-servidor
universe: live
status: cited
entity: tools/kobra4_server/model_links.py
verified: 2026-12-24 @ bdb73d3c
---

# Entrada de modelos

Las maneras de que un modelo llegue al servidor y la imagen que se le pone.

## Por qué es así

Printables y Thingiverse están tras Cloudflare y a veces devuelven 403: la decisión es no saltárselo y mandar a descargar en el móvil. MakerWorld no se admite por enlace; se usa «Compartir».

## Forma

- Enlaces: `tools/kobra4_server/model_links.py:111` (`def resolve(`)
- Carpeta vigilada: `tools/kobra4_server/k4server.py:1993` (`def watch_folder(`)
- ZIP con varios modelos: `tools/kobra4_server/slicing.py:125` (`def models_in_zip(`)
- Miniatura dibujada desde el G-code: `tools/kobra4_server/preview.py:149` (`def add_to_gcode(`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [app-android](../kobra4-android/app-android.md) (`ShareActivity` manda a `/api/pending`)
- **se parece pero no es:** el importador de Orca ([proyecto-3mf](../nucleo/proyecto-3mf.md))

## Si cambias esto

- **Afecta:** extensiones admitidas (`tools/kobra4_server/slicing.py:18` (`MODEL_EXTENSIONS = `)), selector de modelos de la página
- **No afecta:** el laminado una vez que el archivo está en disco

## Ver

- `tools/kobra4_server/model_links.py`
- `tools/kobra4_server/preview.py`
