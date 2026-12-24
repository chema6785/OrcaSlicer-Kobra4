---
type: object
title: "Bobinas por ranura (`Spools`)"
description: "gramos que quedan, enlaces a Spoolman y gasto pendiente"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/spools.py
verified: 2026-12-24 @ bdb73d3c
---

# Bobinas por ranura (`Spools`)

`bobinas.json`: qué hay en cada ranura del ACE, a qué bobina de Spoolman corresponde y qué gramos faltan por descontar.

## Por qué es así

La nube dice cuánto gastó cada filamento, pero no de qué ranura salió. Por eso quien imprime «recuerda» el reparto al enviar; sin ese recuerdo se adivina por material y color. El gasto se encola y se reintenta en orden si Spoolman no contesta.

## Forma

- Recordar el reparto: `tools/kobra4_server/spools.py:178` (`def remember(`)
- Descontar trabajos terminados: `tools/kobra4_server/spools.py:201` (`def account(`)
- Mandar lo pendiente a Spoolman: `tools/kobra4_server/spools.py:149` (`def flush(`)
- Ranura → bobina: `tools/kobra4_server/spools.py:115` (`def link(`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [spoolman-y-ha](spoolman-y-ha.md), [puente-servidor](puente-servidor.md) (Orca avisa del reparto), [ace-y-humedad](ace-y-humedad.md) (enlaces automáticos)
- **se parece pero no es:** el perfil de filamento de Orca

## Si cambias esto

- **Afecta:** el aviso «⚠️ Filamento justo», la lista de la compra, el recuadro de bobinas del diálogo de Orca, la app sin PC (manda sus repartos)
- **No afecta:** lo impreso antes de enlazar una bobina: no se resta, a propósito

## Quién lo usa

- Jobs: escribe
- página, app y diálogo de Orca: leen

## Ver

- `tools/kobra4_server/spools.py`
