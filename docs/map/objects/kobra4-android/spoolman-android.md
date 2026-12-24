---
type: object
title: "Spoolman sin el PC (`Spoolman.java`)"
description: "stock y alta de bobinas desde la app, directo o por Home Assistant"
cluster: kobra4-android
universe: live
status: verified
entity: tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Spoolman.java
verified: 2026-12-24 @ bdb73d3c
---

# Spoolman sin el PC (`Spoolman.java`)

Puerto en Java de `homeassist.py` y de `nfc_spools.add`; apagado por defecto en Ajustes.

## Por qué es así

Guarda el acceso (dirección o token de Home Assistant) solo si se marca la casilla, y lo borra al quitarla. Los enlaces hechos sin PC se encolan y se mandan al encontrarlo.

## Forma

- Copiar acceso: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Spoolman.java:42` (`static void copyFromServer(`)
- Llamada REST: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Spoolman.java:142` (`static Object call(`)
- Cola de enlaces: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Spoolman.java:65` (`queueLink(`)
- WebSocket propio: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/HaSocket.java:27` (`final class HaSocket`)

## Conectado con

- **pertenece a:** [app-android](app-android.md)
- **se une a:** [spoolman-y-ha](../kobra4-servidor/spoolman-y-ha.md), [alta-nfc](../kobra4-servidor/alta-nfc.md)

## Si cambias esto

- **Afecta:** colores, densidades y criterio de «mismo color» están también en Python
- **No afecta:** el gasto de gramos: lo descuenta siempre el PC

## Ver

- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Spoolman.java`
- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/HaSocket.java`
