---
type: object
title: "Laminado por línea de comandos"
description: "aplana perfiles, corrige valores y llama a orca-slicer --slice"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/slicing.py
verified: 2026-12-24 @ bdb73d3c
---

# Laminado por línea de comandos

`slicing.py` convierte una «receta» del móvil en tres JSON planos y ejecuta el Orca instalado.

## Por qué es así

La línea de comandos de Orca es más estricta que su ventana: rechaza `nil` y valores fuera de rango que la GUI tolera. Por eso `sanitize` limpia antes y `slice_model` reintenta, quitando etiquetas de objeto o claves del 3MF que Orca no acepta.

## Forma

- Ejecución y reintentos: `tools/kobra4_server/slicing.py:283` (`def slice_model(`)
- Herencia de perfiles (`inherits`): `tools/kobra4_server/slicing.py:200` (`def flatten_preset(`)
- Limpieza: `tools/kobra4_server/slicing.py:83` (`def sanitize(`); cambios del móvil: `tools/kobra4_server/slicing.py:51` (`def apply_overrides(`)
- De dónde salen los perfiles: `tools/kobra4_server/slicing.py:169` (`def find_profiles_dir(`) (el .exe lleva copia, porque las instalaciones los traen en `.opc`)
- Un 3MF de Bambu más nuevo entra con `tools/kobra4_server/slicing.py:315` (`"--allow-newer-file"`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [linea-de-comandos](../nucleo/linea-de-comandos.md), [perfiles-kobra4](../kobra4-orca/perfiles-kobra4.md), [esquema-ajustes](esquema-ajustes.md)
- **se parece pero no es:** [laminado-en-segundo-plano](../gui/laminado-en-segundo-plano.md), el de la ventana

## Si cambias esto

- **Afecta:** todo trabajo del móvil, el catálogo de la página, el botón «Arreglar y relaminar»
- **No afecta:** lo que se lamina desde la ventana de Orca

## Quién lo usa

- Jobs.run: escribe G-code en `trabajo/gcode`

## Ver

- `tools/kobra4_server/slicing.py`
