---
type: object
title: "Modo sin PC (`Cloud.java` y `sinpc.html`)"
description: "la app habla con Anycubic Cloud directamente"
cluster: kobra4-android
universe: live
status: verified
entity: tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Cloud.java
verified: 2026-12-24 @ bdb73d3c
---

# Modo sin PC (`Cloud.java` y `sinpc.html`)

Cuando el PC no responde, la app usa la nube con el token que copió del servidor.

## Por qué es así

Es un puerto parcial de `anycubic_cloud.py` y de parte de la página. Copia por adelantado (token, stock, Mis impresiones, cámara) cada vez que ve el PC, porque después ya no podrá pedirlo.

## Forma

- Copiar del PC: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Cloud.java:52` (`static void copyFromServer(`)
- Imprimir: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Cloud.java:624` (`static String print(`); reparto de ranuras: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Cloud.java:566` (`static JSONArray mapping(`)
- Reparto recordado que se manda luego al PC: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Cloud.java:725` (`private static void rememberSlots(`)
- Página propia: `tools/kobra4_android/app/src/main/assets/sinpc.html`

## Conectado con

- **pertenece a:** [app-android](app-android.md)
- **se une a:** [cliente-nube-python](../kobra4-servidor/cliente-nube-python.md) (original), [bobinas](../kobra4-servidor/bobinas.md), [biblioteca](../kobra4-servidor/biblioteca.md)
- **se parece pero no es:** [spoolman-android](spoolman-android.md), que quita la dependencia del PC para Spoolman, no para imprimir

## Si cambias esto

- **Afecta:** si tocas protocolo, reparto o tabla `DRY`, mira el gemelo en Python; sin PC se eligen nivelación, resonancia y flujo, pero no timelapse
- **No afecta:** laminar: sin PC solo se imprime G-code que ya está en la nube

## Ver

- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Cloud.java`
- `tools/kobra4_android/app/src/main/assets/sinpc.html`
