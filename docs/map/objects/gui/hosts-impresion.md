---
type: object
title: "Subida clásica (`PrintHost`)"
description: "OctoPrint, Klipper, PrusaLink, Duet y otros"
cluster: gui
universe: live
status: cited
entity: src/slic3r/Utils/PrintHost.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Subida clásica (`PrintHost`)

Sube el G-code a un servidor de impresión y, si se pide, empieza a imprimir.

## Por qué es así

Más antiguo y sencillo que los agentes: no lee el estado.

## Forma

- Interfaz: `src/slic3r/Utils/PrintHost.hpp:54` (`class PrintHost`)
- Elegir cuál: `src/slic3r/Utils/PrintHost.cpp:59` (`PrintHost::get_print_host(`)

## Conectado con

- **se une a:** [plataforma-gui](plataforma-gui.md), [laminado-en-segundo-plano](laminado-en-segundo-plano.md)
- **se parece pero no es:** [agentes-impresora](agentes-impresora.md)

## Si cambias esto

- **Afecta:** diálogo de impresora física y perfiles con `host_type`
- **No afecta:** la Kobra 4 cuando usa su agente

## Ver

- `src/slic3r/Utils/PrintHost.cpp`
- `src/slic3r/Utils/PrintHost.hpp`
