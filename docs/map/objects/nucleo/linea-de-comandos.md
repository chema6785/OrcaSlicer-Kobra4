---
type: object
title: "Línea de comandos (`CLI::run`)"
description: "laminar y exportar sin ventana"
cluster: nucleo
universe: live
status: verified
entity: src/OrcaSlicer.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Línea de comandos (`CLI::run`)

`orca-slicer --slice` y compañía; si no se pide ninguna acción, abre la ventana.

## Por qué es así

Es el mismo ejecutable. Es más estricta con los valores que la interfaz, y sus códigos de error negativos son contrato con quien la llama.

## Forma

- Entrada: `src/OrcaSlicer.cpp:1214` (`int CLI::run(`)
- Códigos de error: `src/libslic3r/Utils.hpp:37` (`CLI_SUCCESS`)

## Conectado con

- **se une a:** [impresion](impresion.md), [laminado-cli](../kobra4-servidor/laminado-cli.md), [perfiles](perfiles.md)

## Si cambias esto

- **Afecta:** el servidor del móvil entero depende de sus opciones y códigos (por ejemplo, el de versión más nueva); `tests/cli`
- **No afecta:** el laminado desde la ventana

## Ver

- `src/OrcaSlicer.cpp`
- `src/libslic3r/Utils.hpp`
