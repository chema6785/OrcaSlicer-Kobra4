---
type: object
title: "Puente con el servidor, lado Orca (`Kobra4Bridge`)"
description: "pregunta por las bobinas y avisa de lo enviado"
cluster: kobra4-orca
universe: live
status: verified
entity: src/slic3r/Utils/Kobra4Bridge.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Puente con el servidor, lado Orca (`Kobra4Bridge`)

Lee `orca_bridge.json` y llama a tres rutas del servidor del mismo PC.

## Por qué es así

Todo es opcional y en segundo plano: sin servidor no pregunta ni enseña nada, y un fallo solo deja una línea en el registro. El archivo se relee en cada llamada porque la clave cambia al reiniciar el servidor.

## Forma

- Localizar el servidor: `src/slic3r/Utils/Kobra4Bridge.cpp:45` (`std::optional<Endpoint> find()`)
- Preguntar: `src/slic3r/Utils/Kobra4Bridge.cpp:110` (`"/api/orca/check"`); avisar: `src/slic3r/Utils/Kobra4Bridge.cpp:124` (`"/api/orca/sent"`); token: `src/slic3r/Utils/Kobra4Bridge.cpp:118` (`"/api/orca/token"`)
- Llamadas desde el agente: `src/slic3r/Utils/AnycubicPrinterAgent.cpp:395` (`Kobra4Bridge::share_token(token);`), `src/slic3r/Utils/AnycubicPrinterAgent.cpp:794` (`Kobra4Bridge::notify_sent(filename, slots);`)

## Conectado con

- **se une a:** [puente-servidor](../kobra4-servidor/puente-servidor.md), [agente-anycubic](agente-anycubic.md), [dialogo-imprimir](dialogo-imprimir.md)
- **se parece pero no es:** [plugin-orca](plugin-orca.md), que usa el mismo archivo pero otras rutas

## Si cambias esto

- **Afecta:** `puente-servidor` en Python debe cambiar a la vez; `tests/slic3rutils/test_kobra4_bridge.cpp`
- **No afecta:** imprimir: si el puente falla, la impresión sale igual

## Ver

- `src/slic3r/Utils/Kobra4Bridge.cpp`
- `src/slic3r/Utils/Kobra4Bridge.hpp`
