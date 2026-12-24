---
type: object
title: "Pestaña Design (`DesignPanel`)"
description: "CAD paramétrico dentro de Orca"
cluster: gui
universe: live
status: cited
entity: src/slic3r/GUI/CAD/DesignPanel.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Pestaña Design (`DesignPanel`)

La interfaz de bocetos y operaciones, y el puente MCP que la controla desde fuera.

## Por qué es así

La lógica está en [nucleo-cad](../nucleo/nucleo-cad.md); aquí solo interacción. El puente MCP solo se abre con la función CAD activada en Preferencias y la variable `ORCA_CAD_MCP`.

## Forma

- Panel: `src/slic3r/GUI/CAD/DesignPanel.hpp:64` (`class DesignPanel : public wxPanel, public LazyInstance<DesignPanel>`)
- Puente externo: `tools/orca_cad_mcp_bridge.py`

## Conectado con

- **pertenece a:** [ventana-principal](ventana-principal.md)
- **se une a:** [nucleo-cad](../nucleo/nucleo-cad.md), [modelo](../nucleo/modelo.md)

## Si cambias esto

- **Afecta:** la receta que se guarda con el objeto
- **No afecta:** las herramientas de Preparar

## Ver

- `src/slic3r/GUI/CAD/DesignPanel.cpp`
- `src/slic3r/GUI/CAD/DesignPanel.hpp`
- `docs/HLSD/design-tab.md`
