---
type: process
title: "Añadir un ajuste de impresión"
description: "los sitios que hay que tocar para que un ajuste exista de verdad"
status: verified
consumes: [../objects/nucleo/definicion-ajustes.md]
produces: [../objects/nucleo/perfiles.md, ../objects/gui/pestanas-ajustes.md, ../objects/kobra4-servidor/esquema-ajustes.md]
verified: 2026-12-24 @ bdb73d3c
---

# Añadir un ajuste de impresión

Un ajuste nuevo recorre definición, perfil, caducidad, interfaz y uso.

## Entrada → movimiento → salida

Entra una clave nueva. Se declara, se guarda, se enseña y se lee. Sale un ajuste que sobrevive a guardar, cerrar y abrir.

## Por qué es así

Olvidar un paso no da error: el ajuste se pierde al guardar, no se ve o hace relaminar todo.

## Pasos

1. Declararlo `src/libslic3r/PrintConfig.cpp:1338` (`void PrintConfigDef::init_fff_params()`) y en su clase `src/libslic3r/PrintConfig.hpp:1245` (`PRINT_CONFIG_CLASS_DEFINE(`)
2. Guardarlo en el perfil `src/libslic3r/Preset.cpp:1183` (`s_Preset_print_options`) (o filamento, o impresora)
3. Decir qué caduca `src/libslic3r/Print.cpp:267` (`bool Print::invalidate_state_by_config_options(`) o `src/libslic3r/PrintObject.cpp:1480` (`bool PrintObject::invalidate_state_by_config_options(`)
4. Enseñarlo `src/slic3r/GUI/Tab.cpp:3033` (`void TabPrint::build()`) y activarlo `src/slic3r/GUI/ConfigManipulation.cpp:769` (`void ConfigManipulation::toggle_print_fff_options(`)
5. Si sustituye a otro, traducir el viejo `src/libslic3r/PrintConfig.cpp:9983` (`void PrintConfigDef::handle_legacy(`)
6. Usarlo, con prueba; el esquema del móvil se regenera solo

## Si cambias esto

- **Afecta:** [impresion](../objects/nucleo/impresion.md), [perfiles](../objects/nucleo/perfiles.md), [localizacion](../objects/plataforma/localizacion.md) y el .exe del servidor
- **No afecta:** los perfiles existentes, si el valor por defecto conserva el comportamiento

## Ver

- `src/libslic3r/PrintConfig.cpp`
- `src/libslic3r/Preset.cpp`
- `src/slic3r/GUI/Tab.cpp`
