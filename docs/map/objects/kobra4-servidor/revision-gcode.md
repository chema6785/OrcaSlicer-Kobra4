---
type: object
title: "Revisión del G-code"
description: "caudal, bandas VFA, vuelco, costura, material y voladizos"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/gcode_check.py
verified: 2026-12-24 @ bdb73d3c
---

# Revisión del G-code

Lee el G-code laminado y devuelve avisos, algunos con un arreglo aplicable («Arreglar y relaminar»).

## Por qué es así

Compara con el perfil de la Kobra 4 elegido, no con una tabla propia: lo quiere así el dueño. La velocidad real la da un simulador (`motion.py`) con límites de Klipper, porque la programada no se alcanza en tramos cortos. No copies código de LayerSpy: su licencia no lo permite.

## Forma

- Entrada: `tools/kobra4_server/gcode_check.py:880` (`def review(`); arreglos: `tools/kobra4_server/gcode_check.py:898` (`def fixes(`)
- Tabla de reserva por material: `tools/kobra4_server/gcode_check.py:617` (`MATERIALS = {`)
- Movimiento real: `tools/kobra4_server/motion.py:55` (`def plan(`)
- Voladizos medidos sobre la malla: `tools/kobra4_server/overhangs.py`

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [plugin-orca](../kobra4-orca/plugin-orca.md) (misma revisión, por `/api/orca/review`), [perfiles-kobra4](../kobra4-orca/perfiles-kobra4.md)
- **se parece pero no es:** `GCodeProcessor` de Orca ([procesador-gcode](../nucleo/procesador-gcode.md)), que estima el tiempo

## Si cambias esto

- **Afecta:** un aviso nuevo de nivel `warn` detiene «Imprimir ya» en [trabajos](trabajos.md); el panel del plugin; los tests de revisión
- **No afecta:** el G-code en sí: la revisión nunca lo modifica, propone ajustes y se vuelve a laminar

## Quién lo usa

- móvil y plugin: leen avisos y aplican arreglos

## Ver

- `tools/kobra4_server/gcode_check.py`
- `tools/kobra4_server/motion.py`
- `tools/kobra4_server/overhangs.py`
