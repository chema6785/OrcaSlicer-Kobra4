---
type: object
title: "Perfiles de sistema (JSON)"
description: "fabricantes, impresoras, procesos y filamentos en resources/profiles"
cluster: plataforma
universe: live
status: cited
entity: resources/profiles/Anycubic.json
verified: 2026-12-24 @ bdb73d3c
---

# Perfiles de sistema (JSON)

Un `<Fabricante>.json` índice y una carpeta con `machine`, `process` y `filament`.

## Por qué es así

Usan herencia por nombre (`inherits`) para no repetir; las bases llevan `instantiation: false`. Cambiar una base mueve a todos sus hijos.

## Forma

- Índice de ejemplo: `resources/profiles/Anycubic.json:6` (`"machine_model_list"`)

## Conectado con

- **contiene:** [perfiles-kobra4](../kobra4-orca/perfiles-kobra4.md)
- **se une a:** [perfiles](../nucleo/perfiles.md), [cache-perfiles](cache-perfiles.md), [actualizador-perfiles](../gui/actualizador-perfiles.md), [laminado-cli](../kobra4-servidor/laminado-cli.md)
- **se parece pero no es:** [perfiles](../nucleo/perfiles.md), ya cargados en memoria

## Si cambias esto

- **Afecta:** subir `version` en el índice del fabricante; el workflow «Check profiles»
- **No afecta:** los perfiles de usuario independientes

## Ver

- `resources/profiles/Anycubic.json`
- `.claude/skills/orca-profiles/SKILL.md`
- `docs/HLSD/filament_id.md`
- `docs/HLSD/per-nozzle-settings.md`
