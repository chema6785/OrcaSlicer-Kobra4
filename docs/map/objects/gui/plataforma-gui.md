---
type: object
title: "Centro de trabajo (`Plater`)"
description: "abre archivos, guarda proyectos, lamina y exporta"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/Plater.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Centro de trabajo (`Plater`)

Une modelo, placas, vistas y laminado; `Sidebar` es la columna de perfiles y filamentos.

## Por qué es así

El trabajo real está en la clase interna `Plater::priv`; es el archivo más grande de la ventana y donde más chocan las fusiones con upstream.

## Forma

- Clase: `src/slic3r/GUI/Plater.hpp:344` (`class Plater: public wxPanel`); columna: `src/slic3r/GUI/Plater.hpp:162` (`class Sidebar :`)
- Abrir archivos: `src/slic3r/GUI/Plater.cpp:8993` (`Plater::priv::load_files(`)
- Mandar cambios al laminado: `src/slic3r/GUI/Plater.cpp:11721` (`Plater::priv::update_background_process(`)
- Fin del laminado: `src/slic3r/GUI/Plater.cpp:13671` (`void Plater::priv::on_process_completed(`)
- Guardar: `src/slic3r/GUI/Plater.cpp:16681` (`int Plater::save_project(`)

## Conectado con

- **contiene:** [modelo](../nucleo/modelo.md), [placas](placas.md), [laminado-en-segundo-plano](laminado-en-segundo-plano.md), [lienzo-3d](lienzo-3d.md)
- **pertenece a:** [ventana-principal](ventana-principal.md)
- **se une a:** [dialogo-imprimir](../kobra4-orca/dialogo-imprimir.md), [deshacer](deshacer.md), [proyecto-3mf](../nucleo/proyecto-3mf.md), [hosts-impresion](hosts-impresion.md)

## Si cambias esto

- **Afecta:** casi toda la ventana
- **No afecta:** `libslic3r` y la línea de comandos

## Ver

- `src/slic3r/GUI/Plater.cpp`
- `src/slic3r/GUI/Plater.hpp`
