---
type: object
title: "Aplicación (`GUI_App`)"
description: "arranque, perfiles, agentes, idioma y tema"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/GUI_App.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Aplicación (`GUI_App`)

El objeto global de la ventana (`wxGetApp()`): crea todo lo demás y guarda lo compartido.

## Por qué es así

Casi todo se alcanza por `wxGetApp()`; por eso el orden de arranque importa y tocarlo provoca cierres al iniciar.

## Forma

- Arranque: `src/slic3r/GUI/GUI_App.cpp:3193` (`bool GUI_App::on_init_inner()`), luego `src/slic3r/GUI/GUI_App.cpp:935` (`void GUI_App::post_init()`)
- Cambio de agente de impresora: `src/slic3r/GUI/GUI_App.cpp:4356` (`void GUI_App::switch_printer_agent(`)

## Conectado con

- **contiene:** [ventana-principal](ventana-principal.md), [perfiles](../nucleo/perfiles.md), [preferencias](preferencias.md), [agentes-impresora](agentes-impresora.md)
- **se parece pero no es:** `CLI` ([linea-de-comandos](../nucleo/linea-de-comandos.md)), que decide si se abre la ventana

## Si cambias esto

- **Afecta:** arranque en las tres plataformas
- **No afecta:** el laminado sin ventana

## Ver

- `src/slic3r/GUI/GUI_App.cpp`
- `src/slic3r/GUI/GUI_App.hpp`
