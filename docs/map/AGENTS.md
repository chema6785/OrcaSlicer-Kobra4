# Mapa de OrcaSlicer-Kobra4

Qué es cada pieza del fork, con qué se conecta y qué rompes si la cambias. Las fichas apuntan al código, no lo copian.
Lee [CONTEXT.md](CONTEXT.md) solo si es la primera vez o si vas a escribir fichas.

## Rutas

| Lo que buscas | Abre |
|---|---|
| Servidor del móvil: trabajos, API, nube, revisión, bobinas, cámara | [kobra4-servidor](objects/kobra4-servidor/_index.md) |
| App Android, NFC, modo sin PC, widget | [kobra4-android](objects/kobra4-android/_index.md) |
| Lo que el fork añade a Orca: nube, agente, cabecera ACE, plugin, perfiles | [kobra4-orca](objects/kobra4-orca/_index.md) |
| Motor de laminado (`src/libslic3r`), 3MF, ajustes, línea de comandos | [nucleo](objects/nucleo/_index.md) |
| Ventana (`src/slic3r`): Plater, ajustes, lienzo, Dispositivo, plugins | [gui](objects/gui/_index.md) |
| Perfiles JSON, traducciones, compilación, pruebas, GitHub | [plataforma](objects/plataforma/_index.md) |
| Cómo ocurre algo de principio a fin | [procesos](processes/_index.md) |
| «Voy a tocar X, ¿qué se rompe?» | [efectos](effects/CONTEXT.md) |

## Nombres que engañan

| Palabra | Puede ser |
|---|---|
| trabajo / `Job` | un modelo en el [servidor](objects/kobra4-servidor/trabajos.md), una [tarea de la ventana](objects/gui/tareas-gui.md) o una impresión en la nube |
| `Client` de Anycubic | tres copias: [C++](objects/kobra4-orca/nube-anycubic-cpp.md), [Python](objects/kobra4-servidor/cliente-nube-python.md) y [Java](objects/kobra4-android/modo-sin-pc.md) |
| perfil | [JSON del disco](objects/plataforma/perfiles-sistema.md) o [cargado en memoria](objects/nucleo/perfiles.md) |
| objeto | [`ModelObject`](objects/nucleo/modelo.md), editable, o [`PrintObject`](objects/nucleo/objeto-impresion.md), ya laminándose |
| cámara | [la del servidor](objects/kobra4-servidor/camara-y-fallos.md) o la de [Dispositivo](objects/gui/paginas-web.md) |
| puente | [lado servidor](objects/kobra4-servidor/puente-servidor.md) o [lado Orca](objects/kobra4-orca/puente-orca-cpp.md) |
| revisión | [G-code en el servidor](objects/kobra4-servidor/revision-gcode.md); el tiempo lo estima [`GCodeProcessor`](objects/nucleo/procesador-gcode.md) |

## Reglas

- Si la ficha y el código discrepan, manda el código: corrige la ficha en el mismo cambio.
- Las reglas de trabajo están en `AGENTS.md` de la raíz y en `tools/kobra4_server/CLAUDE.md`; aquí no se repiten.
- Después de tocar código o fichas: `python3 -I docs/map/_tools/cites.py` y `python3 -I docs/map/_tools/links.py`.
