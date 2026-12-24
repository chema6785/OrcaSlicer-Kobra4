---
type: object
title: "Compilación"
description: "CMake, dependencias aparte y guiones por sistema"
cluster: plataforma
universe: live
status: cited
entity: CMakeLists.txt
verified: 2026-12-24 @ bdb73d3c
---

# Compilación

Primero se compilan las dependencias (`deps/`) y después el programa.

## Por qué es así

Las dependencias tardan mucho y cambian poco; por eso van aparte y en caché. La cabecera precompilada no cuenta como `#include`: `clang-tidy` lo comprueba.

## Forma

- Raíz: `CMakeLists.txt`; versión: `version.inc:10` (`SoftFever_VERSION`)
- Guiones: `build_linux.sh`, `build_release_macos.sh`, `build_release_vs.bat`
- Código de terceros dentro del repositorio: `deps_src`

## Conectado con

- **se une a:** [ci-upstream](ci-upstream.md), [pruebas](pruebas.md)

## Si cambias esto

- **Afecta:** un archivo nuevo se apunta en el `CMakeLists.txt` de su biblioteca; tres sistemas
- **No afecta:** `tools/kobra4_*`, que no pasan por CMake

## Ver

- `CMakeLists.txt`
- `deps/CMakeLists.txt`
- `src/slic3r/CMakeLists.txt`
- `src/libslic3r/CMakeLists.txt`
- `scripts/run_clang_tidy.sh`
