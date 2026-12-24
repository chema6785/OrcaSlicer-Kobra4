---
type: process
title: "Dar de alta una bobina con el móvil"
description: "de la etiqueta RFID a Spoolman y a una ranura"
status: cited
consumes: [../objects/kobra4-android/lector-nfc-android.md]
produces: [../objects/kobra4-servidor/alta-nfc.md, ../objects/kobra4-servidor/bobinas.md]
verified: 2026-12-24 @ bdb73d3c
---

# Dar de alta una bobina con el móvil

Se acerca el móvil a la bobina y queda en Spoolman, enlazada a su ranura si se quiere.

## Entrada → movimiento → salida

Entra la etiqueta leída. El servidor, o la app si no hay PC, busca o crea la bobina. Sale una bobina con el identificador de la etiqueta.

## Por qué es así

Buscar antes por identificador evita duplicados; la cola evita perder una lectura si Spoolman está apagado.

## Pasos

1. Leer `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java:188` (`private void onTag(Tag tag)`)
2. Con PC `tools/kobra4_server/k4server.py:637` (`def add_nfc_spool(`), sin PC `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Spoolman.java:289` (`static JSONObject addTag(`)
3. Crear o encontrar `tools/kobra4_server/nfc_spools.py:141` (`def add(spoolman`)
4. Reintentar lo pendiente `tools/kobra4_server/k4server.py:678` (`def nfc_flush(self)`)

## Si cambias esto

- **Afecta:** [spoolman-android](../objects/kobra4-android/spoolman-android.md), [spoolman-y-ha](../objects/kobra4-servidor/spoolman-y-ha.md)
- **No afecta:** el enlace automático de lo que lee el ACE

## Ver

- `tools/kobra4_server/nfc_spools.py`
- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/AceTag.java`
