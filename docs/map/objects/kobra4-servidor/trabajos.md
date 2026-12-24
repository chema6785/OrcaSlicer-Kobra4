---
type: object
title: "Trabajos del servidor (`Jobs`)"
description: "cola, laminado, envío y vigilancia de la impresora"
cluster: kobra4-servidor
universe: live
status: verified
entity: tools/kobra4_server/k4server.py
verified: 2026-12-24 @ bdb73d3c
---

# Trabajos del servidor (`Jobs`)

`Jobs` es el centro del servidor del móvil: cada modelo recibido es un «trabajo», y todos los demás módulos cuelgan de él.

## Por qué es así

Hay una sola impresora y una sola cama, así que un único hilo procesa los trabajos de uno en uno; otro hilo mira la impresora cada minuto y de ahí salen avisos, fotos y gasto de bobinas. Si la revisión encuentra avisos, «Imprimir ya» se convierte en «preview»: decide la persona en el móvil.

## Forma

- Clase y acciones `print` / `upload` / `preview`: `tools/kobra4_server/k4server.py:247` (`class Jobs:`)
- Hilo de trabajos: `tools/kobra4_server/k4server.py:1102` (`def _worker(self)`); hilo de vigilancia (60 s): `tools/kobra4_server/k4server.py:970` (`def _monitor(self)`)
- Laminar `tools/kobra4_server/k4server.py:1317` (`def run(self, job)`), cerrar el laminado `tools/kobra4_server/k4server.py:1381` (`def finish_slice(self`), enviar `tools/kobra4_server/k4server.py:1738` (`def send(self, job)`)
- Versión que se entrega: `tools/kobra4_server/k4server.py:55` (`VERSION = `)

## Conectado con

- **contiene:** [biblioteca](biblioteca.md), [bobinas](bobinas.md), [camara-y-fallos](camara-y-fallos.md), [spoolman-y-ha](spoolman-y-ha.md), [puente-servidor](puente-servidor.md)
- **pertenece a:** [programa-windows](programa-windows.md) o `python k4server.py`
- **se une a:** [api-http](api-http.md) (la puerta de entrada, junto con la carpeta vigilada), [cliente-nube-python](cliente-nube-python.md), [laminado-cli](laminado-cli.md), [revision-gcode](revision-gcode.md)
- **se parece pero no es:** `Slic3r::GUI::Job` de Orca ([tareas-gui](../gui/tareas-gui.md)), que son tareas de la ventana

## Si cambias esto

- **Afecta:** [api-http](api-http.md) y [pagina-movil](pagina-movil.md) (leen los campos del trabajo; los que empiezan por `_` no salen), los avisos ntfy y `/api/events`, [servicio-y-widget](../kobra4-android/servicio-y-widget.md), `tools/kobra4_server/test_k4server.py`
- **No afecta:** el laminado dentro de la ventana de Orca ([laminado-en-segundo-plano](../gui/laminado-en-segundo-plano.md)); el servidor usa otro proceso de Orca

## Quién lo usa

- página del móvil y app: crean y deciden trabajos
- hilo `_monitor`: lee la nube y dispara avisos

## Ver

- `tools/kobra4_server/k4server.py`
- `tools/kobra4_server/CLAUDE.md`
