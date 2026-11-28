# Modo servidor para la Kobra 4

Manda modelos desde el móvil y deja que el PC los lamine y los envíe a la Kobra 4 por Anycubic Cloud.

```
Móvil ──(página web o carpeta sincronizada)──▶ PC con el fork ──(laminado por línea de comandos)──▶ G-code
      ──▶ Anycubic Cloud ──▶ Kobra 4 (imprime ya, o queda en la nube para lanzarlo desde la app)
```

Usa el ejecutable del fork para laminar (con su cabecera del ACE) y un puerto en Python del cliente de Anycubic Cloud
del fork (`src/slic3r/Utils/AnycubicCloud.cpp`), con el mismo protocolo, la misma firma y el mismo bloque de
estadísticas. Solo necesita Python 3.9 o superior, sin librerías extra.

## Lo más fácil: el programa para Windows

1. Descarga `Kobra4Server.exe`: en GitHub, pestaña **Actions → Build Kobra 4 Server → la última ejecución → Artifacts**.
   No necesita instalar Python.
2. En el fork, inicia sesión en la impresora física de la Kobra 4 con **Log in to Anycubic**.
3. Abre `Kobra4Server.exe`. Encuentra solo OrcaSlicer y el token de Anycubic, y arranca el servidor.
4. En el móvil, escanea el **código QR** de la ventana (con el mismo wifi) y entra con la contraseña que muestra.

En la ventana también puedes comprobar la impresora y las ranuras del ACE, activar la nivelación antes de cada
impresión, elegir una carpeta vigilada, poner avisos de ntfy y hacer que arranque con Windows. Al cerrarla con el
servidor en marcha, sigue funcionando junto al reloj. La configuración se guarda en `%APPDATA%\Kobra4Server`.

Windows puede avisar al abrirlo porque no está firmado: "Más información → Ejecutar de todas formas".

Lo que sigue es para usarlo sin el programa, desde la línea de comandos.

## Puesta en marcha

1. Instala el fork y Python (en Windows, marca "Add Python to PATH").
2. Copia `config.example.json` a `config.json` en esta carpeta.
3. **Token de Anycubic:** en el fork, abre la impresora física de la Kobra 4, pulsa "Log in to Anycubic" y, cuando
   rellene el campo *API key*, copia ese valor en `anycubic_token`. El token caduca si cierras sesión en la web de
   Anycubic; entonces repite este paso.
4. Si tienes varias impresoras en la cuenta, pon en `printer` su nombre de la app.
5. Pon una contraseña en `web.password`.
6. Comprueba que todo está bien:

   ```
   python k4server.py --check
   ```

   Debe decir "Token correcto", listar la Kobra 4 con las ranuras del ACE y marcar cada receta como OK.

7. Arranca el servidor:

   ```
   python k4server.py
   ```

   y abre en el móvil `http://IP-del-PC:8765` (la IP sale con `ipconfig`). La página
   pide la contraseña de `web.password` la primera vez. Añádela a la pantalla de inicio para tenerla como una app.

## Uso

**Página web:** arriba ves la impresora y las ranuras del ACE con su color; toca la que quieras usar. Eliges el
archivo (o pegas un enlace directo a un `.stl`/`.3mf`), la boquilla, la calidad y el filamento ("Según la ranura
elegida" escoge el perfil del material de esa ranura). En "Más opciones" están los soportes, el borde, el relleno, la
escala y el timelapse. Los atajos rellenan todo de una vez con una receta.

- **Laminar y ver:** lamina y te enseña el tiempo y los gramos; luego eliges *Imprimir*, *A la nube* o *Descartar*.
- **Imprimir ya** y **Solo subir a la nube** hacen todo de una vez.

Con una impresión en marcha, la página muestra el progreso, el tiempo que queda, la capa y las temperaturas, con
botones para **pausar, reanudar y detener**.

**3MF multicolor:** si el 3MF es un proyecto de OrcaSlicer o Bambu Studio con varios filamentos pintados, cada color
va a la ranura del ACE con el mismo material y el color más parecido, sin elegir nada.

**Desde fuera de casa y desde "Compartir" de Android:** con [Tailscale](https://tailscale.com) instalado en el PC y en
el móvil, marca en el programa "Acceso desde fuera de casa". La página queda en una dirección `https://…ts.net` que
funciona en cualquier sitio (la primera vez puede pedir activar "HTTPS Certificates" en la consola de Tailscale). Abre
esa dirección en Chrome del móvil y "Añadir a pantalla de inicio": desde entonces, al compartir un STL o 3MF desde
Drive, el navegador o Descargas, aparece **Kobra 4** en la lista y el archivo llega directo a la página.

La página recuerda tus últimas elecciones. Desde el menú del navegador, "Añadir a pantalla de inicio" la deja como
una app.

**Carpeta vigilada:** pon en `watch.folder` una carpeta (por ejemplo, dentro de Google Drive). Se crea una subcarpeta
por receta (`PLA-estandar`, `PETG`…); lo que dejes en una se lamina con esa receta. Con `watch.mode`:
- `upload` (por defecto): se lamina y se sube a la nube, sin imprimir.
- `print`: se imprime directamente. Úsalo solo si la cama suele estar libre.

Los modelos terminados pasan a `procesados/` o `fallidos/`.

**Línea de comandos:**

```
python k4server.py modelo.stl -r "PLA 0.4 estándar" --print
```

**Avisos en el móvil:** instala la app ntfy, suscríbete a un tema con un nombre difícil de adivinar y ponlo en
`ntfy_topic`.

## Recetas

Cada receta indica los perfiles por su nombre en el fork (o la ruta a un `.json` de perfil de usuario exportado):

| Campo | Qué es |
|---|---|
| `name` | Nombre que ves en el móvil |
| `folder` | Subcarpeta de la carpeta vigilada |
| `printer`, `process`, `filament` | Perfiles de impresora, proceso y filamento |
| `slot` | Ranura del ACE (1–8) que usar siempre, para piezas de un color |
| `color` | Color preferido (`#RRGGBB`): elige la ranura del material con el color más parecido |
| `sparse_infill_density`, `enable_support`, `support_type`, `brim_type` | Cambios sobre el perfil de proceso |
| `scale`, `orient` | Escala y orientación automática |
| `timelapse` | `true` para grabar timelapse |
| `auto_leveling` | `true` para que la impresora nivele la cama antes de imprimir (también se puede poner en la raíz de `config.json` para todas las recetas) |

Sin `slot` ni `color`, cada filamento va a una ranura cargada con el mismo material. Si no hay ninguna, el trabajo
falla y te dice qué ranuras hay cargadas.

## Seguridad

- La página solo debería verse en la red de casa. Para usarla fuera, mejor una VPN como Tailscale que abrir puertos
  en el router.
- `config.json` guarda tu token de Anycubic: no lo compartas ni lo subas a GitHub (ya está en `.gitignore`).
- Antes de imprimir, el servidor comprueba que la impresora está conectada y libre, pero no puede saber si la cama
  está vacía.

## Limitaciones

- Solo se lamina la placa 1, con la colocación automática.
- La nube tarda unos segundos en leer cada archivo; el servidor reintenta solo.
- No se ha confirmado todavía que un archivo subido sin imprimir (`upload`) aparezca en la app para lanzarlo; si no
  aparece, usa la opción de imprimir ya.

## Tests

```
python test_k4server.py
```
