---
type: object
title: "Objeto en laminado (`PrintObject`)"
description: "capas, regiones y los pasos por objeto"
cluster: nucleo
universe: live
status: verified
entity: src/libslic3r/PrintObject.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Objeto en laminado (`PrintObject`)

Un objeto del modelo ya cortado en capas; aquí ocurren cortes, perímetros, relleno, alisado y soportes.

## Por qué es así

Copias idénticas de un objeto comparten un `PrintObject`, para laminarlo una sola vez.

## Forma

- Clase: `src/libslic3r/Print.hpp:364` (`class PrintObject :`)
- Cortar: `src/libslic3r/PrintObjectSlice.cpp:893` (`void PrintObject::slice()`)
- Perímetros: `src/libslic3r/PrintObject.cpp:536` (`void PrintObject::make_perimeters()`); relleno: `src/libslic3r/PrintObject.cpp:830` (`void PrintObject::infill()`); soportes: `src/libslic3r/PrintObject.cpp:984` (`void PrintObject::generate_support_material(`)
- Qué caduca: `src/libslic3r/PrintObject.cpp:1480` (`bool PrintObject::invalidate_state_by_config_options(`)
- Capas: `src/libslic3r/Layer.hpp:137` (`class Layer`)

## Conectado con

- **contiene:** [perimetros](perimetros.md), [relleno](relleno.md), [soportes](soportes.md)
- **pertenece a:** [impresion](impresion.md)
- **se parece pero no es:** `ModelObject` ([modelo](modelo.md))

## Si cambias esto

- **Afecta:** todo paso posterior del mismo objeto; una clave de ajuste que falte en la lista rehace el objeto entero
- **No afecta:** los demás objetos de la placa, salvo por la torre de purga

## Ver

- `src/libslic3r/PrintObject.cpp`
- `src/libslic3r/PrintObjectSlice.cpp`
- `src/libslic3r/Layer.hpp`
