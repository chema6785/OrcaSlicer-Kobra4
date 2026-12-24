---
type: object
title: "Instalador de Spoolman para Windows"
description: "Spoolman-Setup.exe por usuario, sin administrador ni Docker"
cluster: kobra4-orca
universe: live
status: verified
entity: tools/spoolman_installer/spoolman_launcher.pyw
verified: 2026-12-24 @ bdb73d3c
---

# Instalador de Spoolman para Windows

Empaqueta Spoolman con un Python propio y lo deja en el puerto 7912, donde el servidor lo encuentra solo.

## Por qué es así

Quita Docker y Home Assistant del camino del usuario; solo pide administrador si se marca abrir el cortafuegos. El Python incrustable no trae `alembic.exe`, así que el lanzador lo ejecuta como módulo. La app va precompilada para que el primer arranque no tarde minutos.

## Forma

- Lanzador: `tools/spoolman_installer/spoolman_launcher.pyw:33` (`def run(args`)
- Montaje: `tools/spoolman_installer/build.ps1`; instalador: `tools/spoolman_installer/spoolman.iss`

## Conectado con

- **se une a:** [spoolman-y-ha](../kobra4-servidor/spoolman-y-ha.md) (`find_local`), [ci-kobra4](../plataforma/ci-kobra4.md)
- **se parece pero no es:** el complemento de Spoolman en Home Assistant

## Si cambias esto

- **Afecta:** el puerto 7912 está también en `homeassist.py`
- **No afecta:** los datos del usuario: viven en `%LOCALAPPDATA%\Spoolman`

## Ver

- `tools/spoolman_installer/spoolman_launcher.pyw`
- `tools/spoolman_installer/build.ps1`
- `tools/spoolman_installer/spoolman.iss`
