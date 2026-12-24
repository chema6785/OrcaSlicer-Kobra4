---
type: object
title: "Mis impresiones y gasto (`Library`)"
description: "G-code guardado para repetir, precios y gasto mensual"
cluster: kobra4-servidor
universe: live
status: cited
entity: tools/kobra4_server/library.py
verified: 2026-12-24 @ bdb73d3c
---

# Mis impresiones y gasto (`Library`)

Guarda G-code, imagen y receta de cada impresión para repetirla sin laminar, y calcula el dinero gastado.

## Por qué es así

El historial de la nube no permite reimprimir: el archivo es temporal y se borra al acabar. El gasto sí sale del historial, porque trae los milímetros de filamento gastados de verdad, también en canceladas.

## Forma

- Almacén: `tools/kobra4_server/library.py:120` (`class Library:`), en `%LOCALAPPDATA%\Kobra4Server\guardados`
- Gasto real de un trabajo de la nube: `tools/kobra4_server/library.py:25` (`def project_usage(`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [modo-sin-pc](../kobra4-android/modo-sin-pc.md) (copia la lista en `files/saved.json`), [cliente-nube-python](cliente-nube-python.md)
- **se parece pero no es:** [bobinas](bobinas.md) (gramos que quedan, no dinero)

## Si cambias esto

- **Afecta:** la lista y la cola de la página, la copia de la app, el gasto que muestra el diálogo de Orca ([dialogo-imprimir](../kobra4-orca/dialogo-imprimir.md))
- **No afecta:** Spoolman

## Quién lo usa

- página y app: leen y repiten
- puente de Orca: lee el gasto del mes

## Ver

- `tools/kobra4_server/library.py`
