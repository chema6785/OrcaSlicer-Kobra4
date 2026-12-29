---
type: process
title: "Traer cambios de OrcaSlicer"
description: "del aviso semanal a un fork al día"
status: cited
consumes: [../objects/plataforma/ci-kobra4.md]
produces: [../objects/plataforma/compilacion.md, ../objects/kobra4-orca/agente-anycubic.md]
verified: 2026-12-24 @ bdb73d3c
---

# Traer cambios de OrcaSlicer

El vigía dice cuánto hay nuevo en upstream y si hay nuevas propuestas sobre la Kobra 4; luego se fusiona a mano.

## Entrada → movimiento → salida

Entra `upstream/main`. Se fusiona, se resuelven los choques conservando lo del fork y se compila. Sale un fork al día.

## Por qué es así

Solo se lee del repositorio de origen: nunca se le empuja ni se le abre nada. Si upstream acepta su propio perfil de la Kobra 4, se conserva el del fork y se traen sus correcciones.

## Pasos

1. Leer las novedades (incidencia, o resumen de la ejecución si los issues están desactivados) de `tools/kobra4_server/upstream_watch.py:109` (`def main(`)
2. Fusionar y mirar lo compartido: [dialogo-imprimir](../objects/kobra4-orca/dialogo-imprimir.md), [agentes-impresora](../objects/gui/agentes-impresora.md), [exportar-gcode](../objects/nucleo/exportar-gcode.md), [perfiles-kobra4](../objects/kobra4-orca/perfiles-kobra4.md)
3. Revisar la API que usa el [plugin-orca](../objects/kobra4-orca/plugin-orca.md)
4. Corregir este mapa con `python3 -I docs/map/_tools/cites.py --fix`

## Si cambias esto

- **Afecta:** todo el fork; las citas de este mapa
- **No afecta:** `tools/kobra4_*`, que upstream no tiene

## Ver

- `tools/kobra4_server/upstream_watch.py`
- `.github/workflows/kobra4_upstream_watch.yml`
- `CONTRIBUTING.md`
