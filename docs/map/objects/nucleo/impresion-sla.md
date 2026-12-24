---
type: object
title: "Impresión SLA (`SLAPrint`)"
description: "camino de resina heredado de PrusaSlicer, sin perfiles que lo usen"
cluster: nucleo
universe: leftover
status: cited
entity: src/libslic3r/SLAPrint.hpp
verified: 2026-12-24 @ bdb73d3c
---

# Impresión SLA (`SLAPrint`)

Laminado para impresoras de resina: compila y está conectado, pero ningún perfil del repositorio lo activa.

## Por qué es así

Se heredó de PrusaSlicer. Quitarlo tocaría muchas ramas `ptSLA`, así que sigue ahí.

## Forma

- Clase: `src/libslic3r/SLAPrint.hpp:454` (`class SLAPrint : public PrintBaseWithState<SLAPrintStep, slapsCount>`)

## Conectado con

- **se parece pero no es:** [impresion](impresion.md), el camino real

## Si cambias esto

- **Afecta:** la compilación y `tests/sla_print`
- **No afecta:** ninguna impresora de los perfiles

## Ver

- `src/libslic3r/SLAPrint.hpp`
- `src/libslic3r/SLAPrint.cpp`
