---
type: object
title: "Lector NFC (`AceTag.java`)"
description: "interpreta la etiqueta RFID de las bobinas Anycubic"
cluster: kobra4-android
universe: live
status: cited
entity: tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/AceTag.java
verified: 2026-12-24 @ bdb73d3c
---

# Lector NFC (`AceTag.java`)

Traduce las páginas de la etiqueta a material, color, temperaturas y gramos.

## Por qué es así

El formato lo describió la comunidad para el ACE Pro; los proyectos de origen no tienen licencia, así que no se copia su código. Solo lee mientras la app está delante.

## Forma

- Formato: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/AceTag.java:13` (`final class AceTag`)
- Lectura: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java:188` (`private void onTag(Tag tag)`), `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java:210` (`private static byte[] readPages(`)

## Conectado con

- **pertenece a:** [app-android](app-android.md)
- **se une a:** [alta-nfc](../kobra4-servidor/alta-nfc.md) (con PC), [spoolman-android](spoolman-android.md) (sin PC)

## Si cambias esto

- **Afecta:** el JSON que recibe `window.k4Tag` y `POST /api/spoolman/nfc`
- **No afecta:** el ACE: lee sus etiquetas por su cuenta

## Ver

- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/AceTag.java`
