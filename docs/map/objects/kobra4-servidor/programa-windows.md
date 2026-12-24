---
type: object
title: "Programa de Windows (`Kobra4Server.exe`)"
description: "ventana tkinter, detección de Orca y token, bandeja y Tailscale"
cluster: kobra4-servidor
universe: live
status: cited
entity: tools/kobra4_server/k4gui.py
verified: 2026-12-24 @ bdb73d3c
---

# Programa de Windows (`Kobra4Server.exe`)

`k4gui.py` arranca el servidor dentro de una ventana; `autodetect.py` encuentra lo necesario para no configurar nada.

## Por qué es así

Dos copias abiertas hacían que el móvil hablara con la vieja: al abrirse cierra las otras. «Leer del fork» suele dar un token caducado, porque Orca guarda el nuevo solo al guardar el perfil; el bueno llega por el puente.

## Forma

- Ventana: `tools/kobra4_server/k4gui.py:75` (`class App:`)
- Buscar Orca: `tools/kobra4_server/autodetect.py:41` (`def find_orca(`); token: `tools/kobra4_server/autodetect.py:97` (`def find_token(`)
- Cerrar otras copias: `tools/kobra4_server/k4gui.py:539` (`def close_other_copies(`)

## Conectado con

- **contiene:** `config.json` en `%APPDATA%\Kobra4Server`
- **se une a:** [trabajos](trabajos.md), [cliente-nube-python](cliente-nube-python.md), [ci-kobra4](../plataforma/ci-kobra4.md) (PyInstaller)
- **se parece pero no es:** OrcaSlicer, que es otro programa

## Si cambias esto

- **Afecta:** el empaquetado: un módulo o archivo de datos nuevo puede necesitar `--add-data` o `--hidden-import` en el workflow
- **No afecta:** quien ejecuta `python k4server.py` sin ventana

## Ver

- `tools/kobra4_server/k4gui.py`
- `tools/kobra4_server/autodetect.py`
