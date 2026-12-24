---
type: process
title: "Imprimir desde el móvil"
description: "de un modelo compartido a una impresión, pasando por revisión"
status: verified
consumes: [../objects/kobra4-servidor/entrada-de-modelos.md, ../objects/kobra4-servidor/laminado-cli.md]
produces: [../objects/kobra4-servidor/trabajos.md, ../objects/kobra4-servidor/biblioteca.md]
verified: 2026-12-24 @ bdb73d3c
---

# Imprimir desde el móvil

Un modelo enviado desde el teléfono se lamina en el PC, se revisa y se manda a la impresora.

## Entrada → movimiento → salida

Entran un archivo y una receta. El servidor lamina con el Orca instalado, revisa y espera decisión si hay avisos. Salen la impresión, una copia en «Mis impresiones» y el reparto recordado.

## Por qué es así

La persona no está delante: se comprueba que la impresora esté libre antes de laminar y otra vez antes de enviar, y un aviso convierte «Imprimir ya» en espera. Nunca se envía sin saber que la cama está libre.

## Pasos

1. Recibir y encolar `tools/kobra4_server/k4server.py:1102` (`def _worker(self)`)
2. Laminar todas las camas `tools/kobra4_server/k4server.py:1317` (`def run(self, job)`)
3. Estadísticas, vista previa y revisión `tools/kobra4_server/k4server.py:1381` (`def finish_slice(self`), `tools/kobra4_server/k4server.py:1441` (`def review_gcode(`)
4. Relaminar con el arreglo, si se pide `tools/kobra4_server/k4server.py:1494` (`def fix_and_reslice(`)
5. Subir, ordenar y recordar el reparto `tools/kobra4_server/k4server.py:1738` (`def send(self, job)`)

## Si cambias esto

- **Afecta:** [pagina-movil](../objects/kobra4-servidor/pagina-movil.md), [revision-gcode](../objects/kobra4-servidor/revision-gcode.md), [cliente-nube-python](../objects/kobra4-servidor/cliente-nube-python.md), [bobinas](../objects/kobra4-servidor/bobinas.md)
- **No afecta:** [imprimir-desde-orca](imprimir-desde-orca.md)

## Ver

- `tools/kobra4_server/k4server.py`
- `tools/kobra4_server/slicing.py`
