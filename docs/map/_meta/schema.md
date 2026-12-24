# schema - tipos cerrados del mapa

Dos tipos de ficha y ninguno más. Nombres de archivo en kebab-case, en español salvo nombres propios del código.

## `type: object` (un sustantivo: `objects/<cluster>/<slug>.md`)

| Campo | Valores |
|---|---|
| `title`, `description` | una línea cada uno; de ahí sale `_index.md` |
| `cluster` | el nombre de la carpeta |
| `universe` | `live` (en vigor), `leftover` (sigue ahí, ya no es el camino principal), `ghost` (existe pero nadie lo usa) |
| `status` | ver abajo |
| `entity` | archivo que manda sobre el objeto, desde la raíz del repositorio |
| `verified` | fecha y commit de la última comprobación |

## `type: process` (un verbo: `processes/<slug>.md`)

Igual, con `consumes:` y `produces:` (fichas de objeto, rutas relativas) en vez de `cluster`, `universe` y `entity`.

## `status`

- `stub`: solo cabecera.
- `cited`: las citas apuntan al código; «Afecta» y «No afecta» salen de leer interfaces, no de seguir cada llamada.
  Antes de un cambio grande, confirma con `git grep`.
- `verified`: además se siguieron en el código las llamadas que sostienen «Afecta» y «No afecta».
- `stale`: se sabe que ya no cuadra; di qué en la ficha.

## Citas

`` `ruta:línea` (`texto de esa línea`) ``, con la ruta desde la raíz del repositorio. `_tools/cites.py` las comprueba y
con `--fix` corrige las líneas que se movieron. Si comentario y código discrepan, manda el código.
