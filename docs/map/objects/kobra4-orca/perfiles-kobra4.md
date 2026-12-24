---
type: object
title: "Perfiles de la Kobra 4"
description: "impresora, procesos y filamentos por boquilla"
cluster: kobra4-orca
universe: live
status: verified
entity: resources/profiles/Anycubic.json
verified: 2026-12-24 @ bdb73d3c
---

# Perfiles de la Kobra 4

Los JSON de la Kobra 4 (0,25, 0,4, 0,6 y 0,8 mm) dentro del proveedor Anycubic.

## Por qué es así

Cada perfil de impresora lleva `printer_agent: anycubic`, que enciende la nube. Upstream tiene una propuesta propia (PR 17532): si se fusiona, se conservan estos perfiles y se traen sus correcciones.

## Forma

- Modelo: `resources/profiles/Anycubic/machine/Anycubic Kobra 4.json:7` (`"nozzle_diameter"`)
- Impresora: `resources/profiles/Anycubic/machine/Anycubic Kobra 4 0.4 nozzle.json:11` (`"printer_agent": "anycubic"`), sabor `resources/profiles/Anycubic/machine/Anycubic Kobra 4 0.4 nozzle.json:21` (`"gcode_flavor": "klipper"`)
- Índice del proveedor y su versión: `resources/profiles/Anycubic.json:3` (`"version"`)

## Conectado con

- **pertenece a:** [perfiles-sistema](../plataforma/perfiles-sistema.md)
- **se une a:** [laminado-cli](../kobra4-servidor/laminado-cli.md), [revision-gcode](../kobra4-servidor/revision-gcode.md), [cabecera-ace](cabecera-ace.md), [agente-anycubic](agente-anycubic.md)
- **se parece pero no es:** los perfiles de Kobra 3 o Kobra S1

## Si cambias esto

- **Afecta:** el catálogo del móvil, la copia dentro del .exe ([ci-kobra4](../plataforma/ci-kobra4.md)), los perfiles que hereda el [plugin-orca](plugin-orca.md) por nombre. Sube `version` en `Anycubic.json` o los instalados no se actualizan
- **No afecta:** los perfiles de usuario ya guardados, salvo por herencia

## Ver

- `resources/profiles/Anycubic.json`
- `resources/profiles/Anycubic/machine/Anycubic Kobra 4 0.4 nozzle.json`
- `.claude/skills/orca-profiles/SKILL.md`
