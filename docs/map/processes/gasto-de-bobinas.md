---
type: process
title: "Descontar el filamento"
description: "de una impresión terminada a los gramos de Spoolman"
status: verified
consumes: [../objects/kobra4-servidor/cliente-nube-python.md, ../objects/kobra4-servidor/bobinas.md]
produces: [../objects/kobra4-servidor/spoolman-y-ha.md]
verified: 2026-12-24 @ bdb73d3c
---

# Descontar el filamento

Cuando la nube da por acabado un trabajo, sus gramos se restan de la bobina que lo imprimió.

## Entrada → movimiento → salida

Entran el historial de la nube y el reparto recordado al enviar. Se calcula el gasto por filamento y se asigna a cada ranura. Sale una resta por bobina, encolada hasta que Spoolman la acepte.

## Por qué es así

Descontar al enviar cobraría impresiones canceladas. La cola evita perder gramos cuando Spoolman está apagado.

## Pasos

1. Recordar el reparto `tools/kobra4_server/spools.py:178` (`def remember(`) (los de Orca y la app llegan por `tools/kobra4_server/spools.py:190` (`def remember_many(`))
2. Cada minuto, contar lo terminado `tools/kobra4_server/spools.py:201` (`def account(`)
3. Mandar lo pendiente `tools/kobra4_server/spools.py:149` (`def flush(`), llamado desde `tools/kobra4_server/k4server.py:698` (`def spoolman_tick(self)`)

## Si cambias esto

- **Afecta:** [bobinas](../objects/kobra4-servidor/bobinas.md), [ace-y-humedad](../objects/kobra4-servidor/ace-y-humedad.md), el recuadro del [dialogo-imprimir](../objects/kobra4-orca/dialogo-imprimir.md)
- **No afecta:** el gasto en dinero, que calcula [biblioteca](../objects/kobra4-servidor/biblioteca.md)

## Ver

- `tools/kobra4_server/spools.py`
- `tools/kobra4_server/homeassist.py`
