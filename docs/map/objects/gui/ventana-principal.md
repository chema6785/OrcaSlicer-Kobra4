---
type: object
title: "Ventana principal (`MainFrame`)"
description: "pestañas, menús y botones de laminar e imprimir"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/MainFrame.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Ventana principal (`MainFrame`)

Contiene las pestañas (Preparar, Vista previa, Dispositivo, Design…) y la barra superior.

## Por qué es así

La pestaña Dispositivo tiene dos versiones: la nativa, si la impresora usa un agente, o una página web de su host. Lo decide `show_device`.

## Forma

- Clase: `src/slic3r/GUI/MainFrame.hpp:157` (`class MainFrame : public DPIFrame`)
- Pestañas: `src/slic3r/GUI/MainFrame.cpp:1495` (`void MainFrame::init_tabpanel()`); Dispositivo: `src/slic3r/GUI/MainFrame.cpp:1667` (`void MainFrame::show_device(`)

## Conectado con

- **pertenece a:** [aplicacion](aplicacion.md)
- **se une a:** [plataforma-gui](plataforma-gui.md), [pestanas-ajustes](pestanas-ajustes.md), [gestor-dispositivos](gestor-dispositivos.md), [paginas-web](paginas-web.md)

## Si cambias esto

- **Afecta:** quien selecciona pestañas por identificador; páginas de plugins
- **No afecta:** el contenido de cada pestaña

## Ver

- `src/slic3r/GUI/MainFrame.cpp`
- `src/slic3r/GUI/MainFrame.hpp`
- `docs/HLSD/deferred-page-construction.md`
- `docs/HLSD/focus-mode.md`
