---
type: object
title: "Avisos y widget"
description: "servicio en primer plano, notificaciones y widget con botones"
cluster: kobra4-android
universe: live
status: cited
entity: tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/KobraService.java
verified: 2026-12-24 @ bdb73d3c
---

# Avisos y widget

`KobraService` pregunta al servidor (o a la nube) y alimenta la notificación y el widget.

## Por qué es así

Consulta periódica en lugar de push, para no depender de Google ni de un servidor propio. Pausar se hace desde el widget; detener abre la app y pide confirmación, porque no se puede deshacer.

## Forma

- Bucle: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/KobraService.java:76` (`private void loop()`), con `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/KobraService.java:95` (`"/api/events?since="`)
- Widget: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Kobra4Widget.java:13` (`class Kobra4Widget`); botones: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/WidgetAction.java:12` (`class WidgetAction`)
- Arranque con el móvil: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/BootReceiver.java:8` (`class BootReceiver`)

## Conectado con

- **pertenece a:** [app-android](app-android.md)
- **se une a:** [api-http](../kobra4-servidor/api-http.md), [modo-sin-pc](modo-sin-pc.md)
- **se parece pero no es:** ntfy, el otro canal de avisos del servidor

## Si cambias esto

- **Afecta:** los campos de `/api/events` y `/api/printer`
- **No afecta:** los avisos ntfy

## Ver

- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/KobraService.java`
- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Kobra4Widget.java`
