# Cómo se usa este mapa

## Recorrido

`AGENTS.md` → el `_index.md` de un grupo → una ficha. Con esas tres lecturas basta para empezar; abre el código en la
línea que cita la ficha. Un nombre de clase o función que no aparezca aquí se busca con `git grep`: el mapa cubre las
piezas principales, no cada archivo.

## Mundos

- **live**: en vigor.
- **leftover**: sigue en el código pero no es el camino actual ([SLA](objects/nucleo/impresion-sla.md)).
- **ghost**: existe y nadie lo usa ([mrgtmp0](objects/gui/webviewdialog-temporal.md)). Si tu búsqueda acaba ahí, vuelve.

## Cuánto fiarse

`status` lo dice en cada ficha; los valores están en [schema.md](_meta/schema.md). `cited` significa que las citas son
buenas y que «Afecta» no se ha seguido llamada a llamada. El fork se añade sobre un upstream que se mueve: las fichas de
`nucleo` y `gui` envejecen con cada fusión.

## Reglas que ya no se cumplen del todo

- «Un protocolo, tres copias iguales»: la orden de impresión de Python y Java no envía compensación de vibraciones ni
  calibración de flujo, y la de C++ sí.
- «La tabla de secado es una»: hay dos, `tools/kobra4_server/ace_watch.py` y `sinpc.html`. Hoy coinciden.
- `tools/kobra4_server/CLAUDE.md` nombra una rama de trabajo antigua y un tamaño de `k4server.py` que ya no es el real.

## Mantenerlo

| Cuándo | Qué |
|---|---|
| Tras una fusión con upstream | `python3 -I docs/map/_tools/cites.py --fix`, y a mano lo que diga que ha desaparecido |
| Ficha nueva o renombrada | copia la plantilla de `_templates/`, y regenera el índice de su carpeta |
| Regenerar un índice | `python3 -I docs/map/_tools/index.py objects/gui` (o el grupo que sea, o `processes`) |
| Antes de subir | `python3 -I docs/map/_tools/links.py` |

La estructura es la forma «System map» de [icm-architect](https://github.com/RinDig/icm-architect); `links.py` e
`index.py` vienen de ahí (licencia MIT en `_tools/`), y `cites.py` es de este repositorio.
