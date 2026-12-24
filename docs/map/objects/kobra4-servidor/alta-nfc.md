---
type: object
title: "Alta de bobinas por NFC"
description: "crea o encuentra la bobina de Spoolman desde la etiqueta RFID"
cluster: kobra4-servidor
universe: live
status: cited
entity: tools/kobra4_server/nfc_spools.py
verified: 2026-12-24 @ bdb73d3c
---

# Alta de bobinas por NFC

La app lee la etiqueta de la bobina Anycubic y el servidor crea fabricante, filamento y bobina, o encuentra la que ya existe.

## Por qué es así

El identificador de la etiqueta queda en el comentario y en el campo extra `nfc`, para que leerla dos veces no cree dos bobinas. Los nombres de color salen de una tabla oficial por hex exacto.

## Forma

- Alta: `tools/kobra4_server/nfc_spools.py:141` (`def add(spoolman`)
- Colores oficiales: `tools/kobra4_server/nfc_spools.py:23` (`ANYCUBIC_COLOURS = {`)
- Si Spoolman no contesta, espera en cola: `tools/kobra4_server/k4server.py:675` (`def nfc_flush(self)`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [lector-nfc-android](../kobra4-android/lector-nfc-android.md), [spoolman-android](../kobra4-android/spoolman-android.md) (misma tabla y misma alta sin PC)
- **se parece pero no es:** el SKU que da la nube para lo cargado en el ACE

## Si cambias esto

- **Afecta:** `Spoolman.java` lleva la misma tabla de colores: cambia las dos
- **No afecta:** el enlace automático por material y color ([ace-y-humedad](ace-y-humedad.md))

## Quién lo usa

- app Android: `POST /api/spoolman/nfc`

## Ver

- `tools/kobra4_server/nfc_spools.py`
