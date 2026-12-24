---
type: object
title: "Cliente de Anycubic Cloud en C++ (`AnycubicCloud`)"
description: "firma, subida, órdenes de impresión y del ACE"
cluster: kobra4-orca
universe: live
status: verified
entity: src/slic3r/Utils/AnycubicCloud.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Cliente de Anycubic Cloud en C++ (`AnycubicCloud`)

Funciones puras que construyen e interpretan mensajes, más un `Client` HTTP.

## Por qué es así

Lo puro va separado de lo HTTP para probarlo sin red. El token puede ser de dos tipos indistinguibles: primero se prueba como el de la web y solo si falla se intercambia, para que un token web nunca viaje al intercambio.

## Forma

- Cliente: `src/slic3r/Utils/AnycubicCloud.hpp:178` (`class Client`)
- Orden de impresión: `src/slic3r/Utils/AnycubicCloud.cpp:280` (`nlohmann::json start_print_order(`) con `src/slic3r/Utils/AnycubicCloud.hpp:116` (`struct TaskSettings`)
- Reparto del diálogo a la orden: `src/slic3r/Utils/AnycubicCloud.hpp:112` (`slot_mapping_from_ams_mapping_info(`)
- «Archivo aún sin leer», que se reintenta: `src/slic3r/Utils/AnycubicCloud.hpp:167` (`bool file_not_ready(`)

## Conectado con

- **pertenece a:** [agente-anycubic](agente-anycubic.md)
- **se une a:** [cliente-nube-python](../kobra4-servidor/cliente-nube-python.md) y [modo-sin-pc](../kobra4-android/modo-sin-pc.md) (gemelos), [inicio-sesion-anycubic](inicio-sesion-anycubic.md)
- **se parece pero no es:** los `ICloudServiceAgent` de Orca, que son cuentas de usuario y sincronización

## Si cambias esto

- **Afecta:** los dos gemelos si cambia el protocolo; `tests/slic3rutils/test_anycubic_cloud.cpp`
- **No afecta:** Moonraker y Bambu

## Ver

- `src/slic3r/Utils/AnycubicCloud.cpp`
- `src/slic3r/Utils/AnycubicCloud.hpp`
- `docs/HLSD/anycubic-cloud.md`
