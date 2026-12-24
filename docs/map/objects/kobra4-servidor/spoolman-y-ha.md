---
type: object
title: "Spoolman y Home Assistant"
description: "cliente de Spoolman, directo o a través de Home Assistant"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/homeassist.py
verified: 2026-12-24 @ bdb73d3c
---

# Spoolman y Home Assistant

`HomeAssistant` habla con Spoolman de dos maneras: directa por HTTP, o por la «ingress» de Home Assistant.

## Por qué es así

Desde la v31 el camino recomendado es Spoolman en el propio PC y Home Assistant ya no aparece en la ventana ni en la guía; su código sigue para los `config.json` que ya lo tienen. Cuando el TLS de Python falla contra Nabu Casa, pasa al de Windows (`winhttp.py`) durante 6 horas.

## Forma

- Clase con los dos caminos: `tools/kobra4_server/homeassist.py:144` (`class HomeAssistant:`)
- Listo para Spoolman: `tools/kobra4_server/homeassist.py:187` (`def spoolman_ready(self)`); configurado con HA: `tools/kobra4_server/homeassist.py:182` (`def configured(self)`)
- Encontrar un Spoolman local (puerto 7912): `tools/kobra4_server/homeassist.py:402` (`def find_local(`)
- Sensores `sensor.kobra4_*`: `tools/kobra4_server/homeassist.py:536` (`class Publisher:`)
- TLS de Windows: `tools/kobra4_server/winhttp.py:83` (`class Session:`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [bobinas](bobinas.md), [alta-nfc](alta-nfc.md), [spoolman-android](../kobra4-android/spoolman-android.md) (puerto en Java), [instalador-spoolman](../kobra4-orca/instalador-spoolman.md)
- **se parece pero no es:** [bobinas](bobinas.md): este es el transporte, aquel la contabilidad

## Si cambias esto

- **Afecta:** stock y lista de la compra, alta NFC, perfiles desde Spoolman del [plugin-orca](../kobra4-orca/plugin-orca.md), el gemelo Java
- **No afecta:** los gramos ya pendientes: siguen en la cola aunque no haya conexión

## Quién lo usa

- `spoolman_tick` cada minuto

## Ver

- `tools/kobra4_server/homeassist.py`
- `tools/kobra4_server/winhttp.py`
