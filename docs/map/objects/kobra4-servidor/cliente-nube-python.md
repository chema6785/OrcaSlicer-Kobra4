---
type: object
title: "Cliente de Anycubic Cloud en Python"
description: "firma, subida, orden de impresión, ACE, cámara e historial"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/anycubic_cloud.py
verified: 2026-12-24 @ bdb73d3c
---

# Cliente de Anycubic Cloud en Python

Puerto en Python de `AnycubicCloud.cpp`, más las llamadas que solo necesita el servidor (historial, archivos, cámara).

## Por qué es así

Anycubic no documenta esta API; firma y constantes vienen del proyecto anycubic-cloud-api (GPL-3.0+). El mismo protocolo está escrito tres veces (C++, Python, Java) porque cada uno corre en un sitio distinto.

## Forma

- Cliente: `tools/kobra4_server/anycubic_cloud.py:432` (`class Client:`)
- Cabeceras firmadas: `tools/kobra4_server/anycubic_cloud.py:43` (`def request_headers(`)
- Orden de impresión: `tools/kobra4_server/anycubic_cloud.py:161` (`def start_print_order(`). Envía detección por IA, timelapse y nivelación; el C++ envía además compensación de vibraciones y calibración de flujo
- Reparto de ranuras: `tools/kobra4_server/anycubic_cloud.py:398` (`def auto_slot_mapping(`)
- Bloque de estadísticas que lee la nube: `tools/kobra4_server/anycubic_cloud.py:309` (`def statistics_block(`)

## Conectado con

- **pertenece a:** [trabajos](trabajos.md)
- **se une a:** [nube-anycubic-cpp](../kobra4-orca/nube-anycubic-cpp.md) y [modo-sin-pc](../kobra4-android/modo-sin-pc.md), sus dos gemelos
- **se parece pero no es:** [agente-anycubic](../kobra4-orca/agente-anycubic.md), que usa el cliente C++

## Si cambias esto

- **Afecta:** si cambia el protocolo de Anycubic, hay que tocar los tres clientes; [trabajos](trabajos.md), [programa-windows](programa-windows.md) (comprueba el token), `tools/kobra4_server/test_k4server.py`
- **No afecta:** [puente-servidor](puente-servidor.md) (habla con Orca, no con la nube)

## Quién lo usa

- Jobs: lee estado y envía órdenes
- ventana de Windows: prueba el token

## Ver

- `tools/kobra4_server/anycubic_cloud.py`
- `docs/HLSD/anycubic-cloud.md`
