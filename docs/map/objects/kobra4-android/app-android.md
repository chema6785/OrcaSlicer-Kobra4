---
type: object
title: "App Android (`com.chema6785.kobra4`)"
description: "WebView de la página, conexión con el PC y «Compartir»"
cluster: kobra4-android
universe: live
status: verified
entity: tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java
verified: 2026-12-24 @ bdb73d3c
---

# App Android (`com.chema6785.kobra4`)

Java puro, sin AndroidX ni Kotlin: abre la página del servidor en un WebView y le añade NFC, avisos y modo sin PC.

## Por qué es así

La interfaz ya existe en el servidor; la app solo aporta lo que un navegador no puede. No hay SDK en el PC del dueño, así que se compila solo en GitHub. La clave de firma es fija para que cada APK se instale encima del anterior.

## Forma

- Pantalla: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java:37` (`public class MainActivity`); puente JavaScript `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java:94` (`addJavascriptInterface(new Bridge(), "Kobra4App")`)
- Encontrar el PC: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Server.java:65` (`static synchronized String reachable(`), por UDP `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Server.java:175` (`static List<Found> discover(`)
- Compartir un modelo: `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/ShareActivity.java:74` (`"/api/pending"`)
- Versión, en dos sitios: `tools/kobra4_android/app/build.gradle:15` (`versionName '`) y `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/BuildConfigInfo.java:5` (`VERSION = `)

## Conectado con

- **contiene:** [modo-sin-pc](modo-sin-pc.md), [spoolman-android](spoolman-android.md), [servicio-y-widget](servicio-y-widget.md), [lector-nfc-android](lector-nfc-android.md)
- **se une a:** [api-http](../kobra4-servidor/api-http.md), [pagina-movil](../kobra4-servidor/pagina-movil.md)

## Si cambias esto

- **Afecta:** `versionName`, `BuildConfigInfo.VERSION` y `VERSION` del servidor suben juntos; [ci-kobra4](../plataforma/ci-kobra4.md)
- **No afecta:** el .exe: se compila aparte

## Ver

- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/MainActivity.java`
- `tools/kobra4_android/app/src/main/java/com/chema6785/kobra4/Server.java`
