---
type: object
title: "Escritura del G-code (`GCode`)"
description: "recorre las capas y escribe el archivo"
cluster: nucleo
universe: live
status: verified
entity: src/libslic3r/GCode.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Escritura del G-code (`GCode`)

Convierte las extrusiones en texto G-code, capa a capa, en una tubería paralela.

## Por qué es así

Cada etapa recibe las capas en orden, pero las etapas corren a la vez (TBB): mientras una filtra la capa 5, otra genera la 7. Por eso un filtro no debe compartir estado con el generador.

## Forma

- Entrada: `src/libslic3r/GCode.cpp:2852` (`void GCode::do_export(`)
- Tubería de capas: `src/libslic3r/GCode.cpp:5193` (`void GCode::process_layers(`); una capa: `src/libslic3r/GCode.cpp:6626` (`LayerResult GCode::process_layer(`)
- Orden: generar → espiral → ecualizador de presión → enfriamiento → ventilador → avance de presión (salvo en espiral) → escribir
- Una extrusión: `src/libslic3r/GCode.cpp:9391` (`std::string GCode::_extrude(`); cambio de herramienta: `src/libslic3r/GCode.cpp:11123` (`std::string GCode::set_extruder(`)

## Conectado con

- **contiene:** [filtros-gcode](filtros-gcode.md), [cabecera-ace](../kobra4-orca/cabecera-ace.md)
- **pertenece a:** [impresion](impresion.md)
- **se une a:** [orden-herramientas](orden-herramientas.md), [plantillas-gcode](plantillas-gcode.md), [procesador-gcode](procesador-gcode.md)

## Si cambias esto

- **Afecta:** lo que lee el texto: [procesador-gcode](procesador-gcode.md), [visor-gcode](../gui/visor-gcode.md), [revision-gcode](../kobra4-servidor/revision-gcode.md) del servidor y las impresoras. Las etiquetas `;TYPE:` y `;LAYER_CHANGE` son contrato
- **No afecta:** la geometría de las capas

## Ver

- `src/libslic3r/GCode.cpp`
- `src/libslic3r/GCode.hpp`
