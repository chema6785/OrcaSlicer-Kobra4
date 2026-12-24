---
type: object
title: "Pruebas"
description: "Catch2 por biblioteca y las pruebas del servidor"
cluster: plataforma
universe: live
status: cited
entity: tests/AGENTS.md
verified: 2026-12-24 @ bdb73d3c
---

# Pruebas

`tests/` para C++ y `test_k4server.py` para el servidor del móvil.

## Por qué es así

Todas corren sin red ni impresora. Las de C++ necesitan compilar; las del servidor, solo Python.

## Forma

- Dónde va cada prueba: `tests/AGENTS.md`
- Del fork: `tests/slic3rutils/test_anycubic_cloud.cpp`, `tests/slic3rutils/test_kobra4_bridge.cpp`, `tests/fff_print/test_anycubic_header.cpp`, `tools/kobra4_server/test_k4server.py`

## Conectado con

- **se une a:** [compilacion](compilacion.md), [ci-upstream](ci-upstream.md), [ci-kobra4](ci-kobra4.md)

## Si cambias esto

- **Afecta:** los workflows, que las ejecutan
- **No afecta:** la app Android: no tiene pruebas automáticas

## Ver

- `tests/AGENTS.md`
- `tools/kobra4_server/test_k4server.py`
