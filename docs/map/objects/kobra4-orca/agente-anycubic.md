---
type: object
title: "Agente de impresora Anycubic (`AnycubicPrinterAgent`)"
description: "conecta la Kobra 4 a la página Dispositivo y al diálogo de imprimir"
cluster: kobra4-orca
universe: live
status: verified
entity: src/slic3r/Utils/AnycubicPrinterAgent.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Agente de impresora Anycubic (`AnycubicPrinterAgent`)

Hereda de `MoonrakerPrinterAgent` y cambia solo el transporte: en vez de la red local, la nube.

## Por qué es así

La página Dispositivo entiende mensajes con forma de Bambu; el agente traduce la nube a esa forma. Consulta cada 15 s porque el MQTT de Anycubic exige certificados que no implementa. Solo actúa si está activado «Usar agentes de impresora».

## Forma

- Clase: `src/slic3r/Utils/AnycubicPrinterAgent.hpp:30` (`class AnycubicPrinterAgent final : public MoonrakerPrinterAgent`)
- Estado para la página: `src/slic3r/Utils/AnycubicPrinterAgent.cpp:123` (`nlohmann::json AnycubicPrinterAgent::status_payload(`)
- Bucle de consulta: `src/slic3r/Utils/AnycubicPrinterAgent.cpp:532` (`void AnycubicPrinterAgent::run_connection(`)
- Imprimir: `src/slic3r/Utils/AnycubicPrinterAgent.cpp:754` (`bool AnycubicPrinterAgent::print_uploaded_file(`)
- Registro: `src/slic3r/Utils/NetworkAgentFactory.cpp:193` (`register_agent<AnycubicPrinterAgent>();`)

## Conectado con

- **pertenece a:** [agentes-impresora](../gui/agentes-impresora.md)
- **se une a:** [nube-anycubic-cpp](nube-anycubic-cpp.md), [puente-orca-cpp](puente-orca-cpp.md) (avisa del token y del reparto), [perfiles-kobra4](perfiles-kobra4.md) (`"printer_agent": "anycubic"`)
- **se parece pero no es:** un [hosts-impresion](../gui/hosts-impresion.md): esos solo suben archivos

## Si cambias esto

- **Afecta:** [gestor-dispositivos](../gui/gestor-dispositivos.md) y la sincronización de filamento; cambios en `MoonrakerPrinterAgent` le llegan por herencia, y ahí es donde un upstream lo puede romper
- **No afecta:** los demás agentes

## Quién lo usa

- página Dispositivo, diálogo de imprimir, botón de sincronizar filamentos

## Ver

- `src/slic3r/Utils/AnycubicPrinterAgent.cpp`
- `src/slic3r/Utils/AnycubicPrinterAgent.hpp`
- `docs/HLSD/anycubic-cloud.md`
