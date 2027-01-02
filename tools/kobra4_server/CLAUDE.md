# Kobra 4 Server — instrucciones para Claude Code

Proyecto de **chema6785**. Responde y escribe la interfaz en **español**. El código y los commits, en inglés.

## Al empezar una sesión: este archivo al día

Este CLAUDE.md vive en GitHub (`tools/kobra4_server/CLAUDE.md`). chema6785 tiene una copia suelta en
`C:\Users\CHEMA\Documents\Kobra4-Server\CLAUDE.md`, que no es el repositorio y no se actualiza sola. Si la sesión
se abre en esa carpeta, lo primero es traer la versión de GitHub de este archivo y del `README.md` (la guía de uso)
de `main` y leerla:

```
[Console]::OutputEncoding = [Text.Encoding]::UTF8
gh api "repos/chema6785/OrcaSlicer-Kobra4/contents/tools/kobra4_server/CLAUDE.md?ref=main" -H "Accept: application/vnd.github.raw" | Set-Content -Encoding utf8 CLAUDE.md
gh api "repos/chema6785/OrcaSlicer-Kobra4/contents/tools/kobra4_server/README.md?ref=main" -H "Accept: application/vnd.github.raw" | Set-Content -Encoding utf8 README.md
```

Al acabar, lo aprendido se apunta en el CLAUDE.md del repositorio y se sube (no solo en la copia suelta),
para que la siguiente sesión, en la nube o en el PC, lo tenga.

## Qué es

Un servidor (Python, solo librería estándar) y un programa de Windows que permiten imprimir en la **Anycubic Kobra 4
con ACE 2 Pro** desde el móvil: la página del móvil manda modelos, el PC los lamina con el **fork OrcaSlicer-Kobra4**
(línea de comandos) y los envía por **Anycubic Cloud**. Vive en `tools/kobra4_server/` del fork
`chema6785/OrcaSlicer-Kobra4` (fork a su vez de `JeyciHouses1986/OrcaSlicer-Kobra4`). La guía de uso es `README.md`.

## Archivos

- `anycubic_cloud.py` — cliente de Anycubic Cloud: puerto en Python de `src/slic3r/Utils/AnycubicCloud.cpp` del fork
  y de llamadas de anycubic-cloud-api (GPL-3.0+). Firma de peticiones, subida, orden de impresión, ACE, cámara,
  historial, archivos de la nube.
- `slicing.py` — aplana los perfiles (herencia `inherits`), aplica cambios del móvil (`apply_overrides`), quita valores
  que la línea de comandos rechaza (`sanitize`) y llama a `orca-slicer --slice`. Catálogo de perfiles de la Kobra 4.
- `k4server.py` — trabajos (cola, laminar, subir, imprimir), página del móvil (`PAGE`, HTML+JS en una cadena), API
  HTTP, carpeta vigilada. `VERSION` y `CREATOR` arriba del archivo.
- `k4gui.py` + `autodetect.py` — programa de Windows (tkinter): encuentra Orca y el token, QR, Tailscale, bandeja,
  arrancar con Windows, cierra otras copias abiertas.
- `gcode_check.py` — revisión del G-code laminado antes de imprimir (caudal frente a la velocidad volumétrica máxima,
  perímetro externo en las bandas VFA 45–65 / 90–110 mm/s, vuelco por altura/primera capa, costura) y los ajustes que
  lo arreglan (botón "Arreglar y relaminar", acción `fix`). Escrito desde cero: LayerSpy no es MIT de verdad (su
  `LICENSE.txt` prohíbe traducirlo u obras derivadas), no copiar su código.
- `overhangs.py` — lee la malla (STL/OBJ/3MF, con las transformaciones del 3MF como `viewer.py`) y mide los voladizos
  sin apoyo: aviso "Parece necesitar soportes" en la revisión cuando se laminó sin soportes (arreglo: árbol auto).
- `../kobra4_android/.../Cloud.java` + `assets/sinpc.html` — modo "sin PC" de la app: Anycubic Cloud directo con el
  token que copia de `/api/cloud/token` (estado, ACE, cámara con la copia de `/camera`, imprimir G-code de la nube,
  widget, avisos de terminada/cancelada/pausa, historial, ACE, y "Mis impresiones" copiadas de `/api/saved` a
  `files/saved.json` con imagen pequeña). Es un puerto parcial de `anycubic_cloud.py`: si cambias uno, mira el otro.
  `WidgetAction.java`: botón ⏸️ del widget (PC o nube); ⏹️ abre MainActivity con `EXTRA_STOP`, que pide confirmación.
- `spools.py` — gramos por bobina (`guardados/bobinas.json`): resta lo usado según el historial de la nube; ranura por
  el reparto recordado (`remember`, también los que la app manda sin PC vía `POST /api/spools {items}`) o por
  material+color. `act(force)` avisa con "⚠️ Filamento justo" y la página pregunta.
- `homeassist.py` — Home Assistant por la URL de Nabu Casa con un token de larga duración (`ha_url`, `ha_token`,
  `spoolman_addon` en `config.json`; los pega chema6785 en la ventana, nunca los escribas tú). WebSocket propio
  (RFC 6455, sin librerías) → `supervisor/api` `/addons/<slug>/info` (`ingress_entry`) y `/ingress/session`; luego
  Spoolman en `<ha>/<ingress_entry>/api/v1/...` con la cookie `ingress_session` (se renueva sola si da 401). El PC y HA
  están en casas distintas (solo Nabu Casa, que corta a veces el saludo TLS): una conexión HTTPS que se mantiene
  abierta (`_http`), reintentos (`CONNECT_TRIES`, `RETRY_WAIT`; los cambios nunca se repiten) y `STOCK_GRACE` (una
  copia de menos de 30 min se usa sin avisar). Sensores
  `sensor.kobra4_*` por `POST /api/states` (`Publisher`, solo si cambian). **Spoolman sin HA** (v31): `spoolman_url`
  en `config.json` (`direct_url` la limpia; puerto 7912 por defecto) → `_spoolman_direct`, HTTP directo sin ingress;
  `spoolman_ready` (Spoolman) frente a `configured` (HA, solo sensores); `from_config` crea el cliente;
  `/api/ha/access` da `spoolman` con `for_phone` (localhost → la dirección del PC que usó el móvil).
  `Spoolman.java` hace lo mismo (`direct`, pref `spoolman_url`). Instalación para el usuario (desde la v31, decisión de chema6785 del 2026-12-12: Home Assistant se quita de la ventana, la guía y la wiki para que nadie se líe; el código de HA sigue para los `config.json` que ya lo tienen; desde la v35, a petición suya, la ventana vuelve a pedir `ha_url`, `ha_token` y la casilla `ha_sensors`, solo para los sensores): `Spoolman-Setup.exe` de `../spoolman_installer/` (Inno Setup por usuario, sin administrador: Python embebido 3.12 con `Lib\site-packages` y `..\app` en el `._pth`, `Spoolman.exe` = su `pythonw.exe` copiado para poder cerrarlo por nombre, `spoolman_launcher.pyw` cambia `alembic` por `python -m alembic` porque Spoolman lo lanza como programa; datos en `%LOCALAPPDATA%\Spoolman`; tarea opcional de cortafuegos del puerto 7912; lo compila `kobra4_spoolman_installer.yml`). `find_local` (health en `localhost:7912`) hace que el servidor lo use sin configurar nada, al arrancar y en `spoolman_tick`; los tests lo anulan (el PC de chema6785 tiene uno de verdad). `stock_summary` agrupa por material+color.
  En `spools.py`: `link` ranura→bobina de Spoolman, `pending` (gramos por mandar con `PUT /spool/{id}/use`) y `flush`.
  `Jobs.spoolman_tick` cada minuto (gasto + aviso 🛒 una vez por color); copia en `guardados/stock.json`
  (`/api/stock`; la app sin PC la guarda en `files/stock.json`). `--check` usa `ha_report`; los botones de la ventana, `spoolman_report` y `sensors_report`.
- `local_camera.py` — segunda cámara opcional (Xiaomi Dafang con Dafang-Hacks o cualquier RTSP, `local_camera` en `config.json`: `ip`, `user`,
  `secret` = contraseña con DPAPI, `cert` = huella SHA-256, `notify`). Se compara la huella ANTES de mandar la contraseña; el
  contexto TLS sin verificar solo vive en `_open` y solo para IPv4 privadas. `COMMANDS` es una lista cerrada. La contraseña
  no puede salir en errores, registros ni API (hay tests). Página `LOCAL_CAMERA_PAGE` (`/localcam`), rutas `/api/localcam/*`.
- `live_video.py` — vídeo de esa cámara con go2rtc (ver *Estado actual*). Para cambiar de versión, cambia `VERSION` y las dos huellas a la vez.
- `failwatch.py` — vigilancia de fallos: la página de la cámara manda, en la segunda línea del cuerpo de
  `/api/camera/frame`, una copia gris 64×36 (Python no decodifica JPEG). Recorta la cama (la cámara la ve de lado,
  arriba a la izquierda, moviéndose en horizontal), alinea con las `HISTORY` (6) últimas fotos normales, se queda con la más parecida y
  busca el bloque más cambiado / con más textura; avisa con 2 fotos seguidas en el mismo sitio (3 si solo es un cambio). Opciones `fail_watch` (foto cada `FAIL_EVERY`) y
  `fail_autopause` (solo pausa, nunca detiene). Botones de ntfy con clave de un uso (`/api/failwatch?t=`). Cada foto
  deja sus medidas en `trabajo/fotos/<job>/vigilancia.jsonl`: úsalas para reajustar con fallos reales.
- `nfc_spools.py` + `../kobra4_android/.../AceTag.java` — la app lee la etiqueta RFID de las bobinas Anycubic
  (`MainActivity.onTag`, modo lector NFC mientras está delante; páginas 4–31: material 15–18, color 20 en ABGR, temperaturas
  24/29, diámetro y metros 30, gramos 31; formato descrito por la comunidad, sin copiar código: ACE-RFID y
  anycubic-nfc-filament no tienen licencia) y llama a `window.k4Tag` de la página; `POST /api/spoolman/nfc` crea
  fabricante, filamento y bobina (marcada con "NFC <uid>" en el comentario y el campo extra `nfc`) o la encuentra, y la
  enlaza a la ranura elegida (`Jobs.add_nfc_spool`). Nombre del filamento: `ANYCUBIC_COLOURS` (hex exacto → nombre
  oficial, de las tablas de store.anycubic.com: pla-basic-refill, pla-plus-filament, petg-filament,
  pla-basic-special-color-filament; leídas con Chrome, la descarga por Python la bloquea el modo automático), si no
  `colour_name`; con nombre oficial el filamento se busca por hex exacto. SKU → `article_number`. La nube da el SKU
  de lo cargado en `multi_color_box[].slots[].sku` (sin nombre). `rename_filaments` (una vez por arranque en
  `spoolman_tick`) renombra los que aún tienen el nombre genérico. `Spoolman.java` lleva la misma tabla.
- `../kobra4_android/.../Spoolman.java` + `HaSocket.java` — "Spoolman sin el PC" (casilla de Ajustes, apagada por
  defecto): la app copia `ha_url`/`ha_token`/`spoolman_addon` de `GET /api/ha/access` (solo con la casilla; al
  quitarla los borra) y en `sinpc.html` da de alta bobinas NFC y lee el stock por la misma ingress que
  `homeassist.py`. Puerto de `homeassist.py` (WebSocket, sesión) y `nfc_spools.add`: si cambias uno, mira el otro.
- `ace_watch.py` — `DRY` (humedad máxima, °C y minutos de secado por material; las temperaturas son las de la
  página) y `humidity_warnings` (en `printer_status["humid"]`, `orca_check` y la pregunta de imprimir); `sinpc.html`
  lleva la misma tabla en JS. `auto_links` (desde `Jobs.ace_autolink` en `spoolman_tick`): ranura cargada → la única
  bobina de Spoolman de ese material+color libre; lo visto queda en `bobinas.json` (`ace`). La nube no da el UID de la
  etiqueta. Enlaces hechos en la app sin PC: `Spoolman.queueLink` → `POST /api/spoolman/link` al encontrar el PC.
- `orca_plugin/kobra4_review_any.py` — plugin de Orca (sistema de plugins en Python del fork, `src/slic3r/plugin/`,
  ejemplos en `sandboxes/`): en `on_lifecycle_event` (`GCodeExportFinished`, `ctx.msg` = ruta del G-code) manda el
  G-code a `POST /api/orca/review` (`Jobs.orca_review`: `gcode_check.review` con los ajustes del propio G-code),
  aviso con `orca.host.ui.push_notification`, panel con `create_dock_panel` y "Aplicar arreglos" con
  `orca.host.preset.process/filament.begin_update(...).set().commit()` desde un hilo (nunca desde el hilo de la UI).
  Permisos con `orca.request_permissions` al cargar. Botones de Spoolman (`orca_presets.py`, `POST /api/orca/spools` y
  `/api/orca/calibration`): escribe un paquete local `user/<preset_folder>/_local/kobra4_spoolman/`
  (`bundle_metadata.json` + `filament/*.json` que heredan `Anycubic <material> @Anycubic Kobra 4 <boquilla> nozzle`;
  el id del filamento de Spoolman va en `filament_notes`) y llama a `orca.host.preset.bundles.reload_local`; la
  calibración va en el campo extra `orca` del filamento ({perfil de impresora o "*": {clave: valor}}). Sin probar aún en el Orca real.
- `orca_bridge.py` — puente con el fork del PC: al arrancar se escribe `orca_bridge.json` junto a `trabajo`
  (`%LOCALAPPDATA%\Kobra4Server`) con puerto y clave nueva (`Jobs.orca_token`); se borra al cerrar. Solo desde
  127.0.0.1 con `X-Kobra4-Token`, y solo `/api/orca/*` (`check`: ranuras, faltas, repuestos, humedad, coste (`print_cost`), compra y gasto del mes;
  `sent`: `spools.remember` del reparto) y `/orca?t=` (cookie y `/#bobinas`). En C++: `src/slic3r/Utils/Kobra4Bridge.cpp`
  (lo llama `AnycubicPrinterAgent::print_uploaded_file`) y `SelectMachineDialog::update_kobra4_spools`.
- `model_links.py` — páginas de Printables (GraphQL público + `getDownloadLink`) y Thingiverse (API con
  `thingiverse_token` del usuario) → archivos; varios → ZIP (selector de modelos). MakerWorld: error claro (Compartir).
  Las dos webs están tras Cloudflare y desde este PC devuelven 403 a programas: **no intentes saltarlo** (ni
  cabeceras de navegador ni Edge oculto); el mensaje manda a descargar en el móvil.
- Cola (`guardados/cola.json`, `/api/queue`), álbum de fotos por impresión (`trabajo/fotos/<job>/`, `/api/camera/albums`)
  y subida de Mis impresiones a la nube (`sync_saved_to_cloud`, `cloud_id` en `info.json`; solo con `anycubic_token`).
- `motion.py` — simula la velocidad real (Klipper: `SQUARE_CORNER_VELOCITY`, aceleración por tipo de línea,
  `MINIMUM_CRUISE_RATIO`) para la revisión. Basado en pyGCodeDecode (MIT, FAST-LB at KIT): su aviso va en la
  cabecera y en el README. Bandas VFA del usuario en `revision.json` (`/api/review`). Su tiempo cuadra con Orca (~3 %).
  Revisiones de material (enfriamiento, primera capa, temperatura, hilos y techo) con la tabla `MATERIALS`;
  `slicing.EXTRA_OPTIONS` añade a los ajustes editables la retracción del filamento, que no sale en las páginas de Orca.
  Datos del fabricante por material (`materials` en `revision.json`) mandan sobre el perfil y la tabla.
  Ventilador, retracción, cama y rango de boquilla se comparan con el perfil de la Kobra 4 elegido
  (`Jobs.profile_reference`, con los cambios del móvil): chema6785 quiere que se respeten, no una tabla propia.
- `preview.py` — dibuja la vista previa del modelo desde el G-code y la mete como miniatura.
- `library.py` — impresiones guardadas (G-code + imagen + receta) para reimprimir sin laminar, precios por material
  y gasto mensual sacado del historial de la nube (`project_usage`). Guarda en `%LOCALAPPDATA%\Kobra4Server\guardados`.
- `viewer.py` — `VIEWER_JS`, el visor 3D WebGL de la página (STL/OBJ/3MF/ZIP), servido en `/viewer.js`. Compruébalo
  también con `node --check`.
- `gen_settings_schema.py` → `settings_schema.json` — los ~420 ajustes de Orca en español, sacados de
  `src/libslic3r/PrintConfig.cpp`, `src/slic3r/GUI/Tab.cpp` y `localization/i18n/es/OrcaSlicer_es.po`.
- `test_k4server.py` — tests (sin red).
- `../kobra4_android/` — app de Android (Java puro, sin AndroidX, sin Kotlin): WebView de la página con la cookie de
  la contraseña, "Compartir" (`/api/pending`), avisos (`/api/events`), progreso y widget (`/api/printer`), búsqueda
  del PC por UDP 8764 (`Discovery`). No hay SDK de Android en el PC: se compila solo en GitHub
  (`kobra4_android_apk.yml`, artefacto `Kobra4-apk`). Sube su `versionName` y `BuildConfigInfo.VERSION` con
  `VERSION`. La clave fija de firma (para que cada APK se instale encima de la anterior) está en los secretos de GitHub
  `KOBRA4_KEYSTORE` (base64 de un PKCS12, alias `kobra4`) y `KOBRA4_KEYSTORE_PASSWORD`; nunca se sube al repositorio.

## Estado actual: v43 (2027-01-01), subida a `main`, en pruebas

La v43 arregla avisos falsos de la vigilancia (4 el 2027-01-01, todos «pieza movida»): comparaba con una sola foto (la de hace 3)
y con una pieza grande y clara la cama parada en otro sitio parecía un cambio. Ahora, la más parecida de las 6 últimas. Repetido
con las 108 fotos grises guardadas de 5 impresiones: 0 avisos (antes 4); marañas simuladas, 111 de 117; pieza perdida
simulada, 3 de 9 (antes 4): el punto débil. Con 8 o más fotos la pieza perdida se parece a la cama vacía del principio. Ojo: las
fotos del álbum pueden ser de la Dafang; lo que juzga la vigilancia es el campo `gray` de `vigilancia.jsonl` (cámara de la impresora).

También en la v43, **plugin de Orca 1.1.2**: `fix_slots` aplica los arreglos solo a las ranuras de la pieza (`slots` en la respuesta de
`orca_review`, `gcode_check.used_slots`), porque cambiar de perfil con cambios sin guardar hace que Orca pregunte; `_state["stale"]` avisa de
que el G-code es de antes del arreglo.

También en la v43, **✂️ recorte de los avisos**: la zona se marca en `/localcam` (`cut`, `cutSave` → `POST /api/localcam/view`) y se
guarda en `guardados/camara_local_zona.json` en fracciones, con la cámara a la que pertenece (`LocalCamera.view`, `set_view`).
`Jobs.notice_photo` recorta con Pillow solo para `notify` (`camara_recorte.jpg`) y solo si la foto es de la cámara local; sin
zona, sin Pillow o con `moved` (una flecha), la foto entera.

**Vigilar también con la Dafang: probado y descartado (2027-01-01).** Mismo método, solo con la zona de la cama (polígono en
fracciones: .47,.60 .70,.56 1,.80 1,1 .27,1 .28,.69) y 121 fotos: nunca sospecha a la vez que la de la impresora en fotos normales,
pero con 5 ajustes vio 0 de 20 marañas dibujadas (blancas sobre una pieza blanca: el caso difícil) y 0–1 de 10 piezas perdidas
(la cama vacía de otra impresión; la cámara de la impresora, 7 de 11). Exigir las dos anularía la vigilancia. Haría falta otro
método (en color o con un modelo entrenado) y fotos de fallos reales.

### Antes: v42 (2026-12-31), en `main`

La v42 abre la cámara que hizo la foto al tocarla: `photo_from` → `photo_page` en `/api/printer` (página y widget) y
`camera_page(cfg)` en los avisos (`camera_page` del evento y botón de ntfy). El widget y los avisos necesitan la app v42.
Y los ajustes buenos de la Dafang (medido leyendo su RTP): **1280x720, 1500 kbps, 15 fps**. Con 5000 kbps perdía un 4–7 % de los
paquetes ella sola (cuadros rotos al moverse algo); 2000 → 1 %; 1500 → 0,3 %; 1000 → 0. A veces calla ~9 s tras cambiar ajustes.

También en la v42, **otras cámaras RTSP** (`local_camera.kind`: ausente o `dafang`, o `rtsp`). `rtsp_url` y `photo_url` van
cifradas con DPAPI (pueden llevar la contraseña dentro) y `rtsp` / `photo` son lo que enseña la ventana, con `•••`; si no se
toca, se conserva la guardada. `clean_url` solo admite IPv4 privadas y ni `#` ni `{` (go2rtc los interpretaría). `set_up_other`
prueba la foto (Basic o Digest propio `_digest`: el de urllib falla con una ñ) y `live_video.probe` el vídeo. go2rtc recibe la dirección por la
variable de entorno `KOBRA4_CAMERA` y solo se le pide la imagen (`video=h264,h265`, sin sonido). `gives_photos` / `moves`
deciden qué sale en la página (`__PHOTOS__`, `__MOVES__`). Probado con la Dafang como cámara RTSP cualquiera y con un filtro
que exige contraseña delante; con otras marcas, sin probar.

### Antes: v41 (2026-12-31)

La v41 es la v40 con vídeo en directo de la cámara local (`live_video.py`, casilla `video` de `local_camera`): go2rtc 1.11.0 fijado
(`ZIP_SHA256`, `EXE_SHA256`), en `%LOCALAPPDATA%\Kobra4Server\go2rtc`, solo en 127.0.0.1 con clave por arranque, abierto mientras
alguien mira (`IDLE`) y atado a un *job object*. `/api/localcam/video` pasa el MP4 fragmentado y la página lo pone con MSE
(`live()` en `LOCAL_CAMERA_PAGE`). WebRTC descartado: su vídeo no pasa por el servidor.
- **La lectura nunca espera al reproductor** (cola aparte): la primera versión leía al ritmo de `appendBuffer` y acumulaba 15 s sin
  notarse. `late` compara el reloj del vídeo con el del móvil: más de 2,5 s → conexión nueva; 3 en un minuto → fotos.
- Medido con la Dafang real (2026-12-31, en el PC): primera imagen 0,7 s; retraso ~1,7 s (reloj de la imagen contra el del PC, con
  el desfase de la cámara sacado de la cabecera `Date` del RTSP), con picos por su wifi; 22 fps; 4 Mbps; go2rtc 3 % de un núcleo.
  El RTSP de la cámara no pide contraseña. Falta medirlo en el móvil, en casa y con Tailscale.

### Antes: v40 (2026-12-31)

La v40 es la v39 con las flechas de la cámara local más separadas. La foto de la Dafang real y las
flechas van bien (2026-12-31). Y la casilla `photos` de `local_camera`: `Jobs.take_photo` saca las fotos de la impresión con la
Dafang (si falla, `camera_snapshot`); la vigilancia sigue con la de la impresora (`watch_only` → `camara_vigilancia.jpg`, no
toca `camara.jpg` ni el álbum). Pendiente: pasar la vigilancia a la Dafang (está fija) cuando haya álbumes suyos.

### Antes: v39 (2026-12-31)

La v39 es la v38 más «Así se imprimió» a pantalla completa con zoom (`albOpen`, `albZoom` en `PAGE`). El zoom es el mismo de la
cámara: `ZOOM_JS` (`makeZoom`), que se mete en `PAGE` y `CAMERA_PAGE` con `__ZOOM_JS__`; si lo tocas, prueba las dos páginas. Y MakerWorld: botón al
navegador (`mwCheck`; la app usa `CATEGORY_APP_BROWSER` para que no lo coja Bambu Handy) y `ShareActivity` abre también
modelos descargados (`ACTION_VIEW`, mira la extensión). Usar la sesión o las cookies del usuario: descartado (2026-12-31).
Por probar en el móvil: que el navegador ofrezca Kobra 4 al tocar un 3MF.
Y los perfiles «Spoolman · …» de bobinas Anycubic ya no llevan temperaturas (`orca_presets.keeps_profile_temps`): valen las del
perfil de la Kobra 4 (PLA 220), no la mitad del rango de la etiqueta (210). No hay que reinstalar el plugin, pero sí pulsar otra
vez «Crear perfiles de mis bobinas».
Y el aviso de primera capa lleva un recorte alrededor de la boquilla (`near()` en `CAMERA_PAGE` → `camara_cerca.jpg`; la cámara sube
con el cabezal: la boquilla sale siempre en x 0,53, y 0,2 de la foto) y tocar un aviso con foto la abre a pantalla completa
(`page` del evento → `/?foto=<impresión>/<hora>&cerca=1`, `openPhoto`; la app lo usa desde la v39).
Y la vigilancia ya no mira la habitación a la izquierda de la cama (`ROOM_TOP`, `ROOM_BOTTOM`, `watched_from` en `failwatch.py`):
con una pieza alta la cámara sube y enseña la mesa y a quien pasa (aviso falso del 2026-12-31, 14:45, bloque (12, 0)). Con las
fotos guardadas de 5 impresiones: 0 avisos; con marañas simuladas sobre ellas ve las mismas que antes (99 de 104; antes 98).
Y la cámara local (`local_camera.py`): TLS 1.2 comprobado con la Dafang real, sin contraseña (401); la foto y las flechas
solo con una cámara simulada, hasta que chema6785 escriba la contraseña en la ventana.

### Antes: v38 (2026-12-31), en `main`

La v38 es la v37 más un arreglo en `spools.mapping_of`: la nube añade «(1)» al nombre si ya tenía uno igual (visto con
`SKADIS BASKET 70X70X90(1)`), y el reparto de ranuras que manda Orca se guarda sin él; se perdía y la ranura salía del color.
Y `failwatch.block_texture` ya no cuenta los trozos de menos de medio bloque del límite de la zona vigilada: con una sola
fila, el borde metálico de la cama parecía una maraña (aviso falso con esa cesta). Repetido con las 229 fotos guardadas de
5 impresiones: 0 avisos (antes 1). Sigue sin probarse con un fallo real.

Incluye la #17779 de Orca (los filamentos 2, 3… usaban los ajustes del 1 en proyectos antiguos de varios colores), así que
hay que reinstalar el Orca compilado de este commit (`build_all.yml`, se lanza solo al tocar `src`). La #18413 (pressure
advance a 0 en el firmware de Anycubic) ya estaba en `main` y en el Orca d17f2da3, comprobado en un G-code real.

### Antes: v37 (2026-12-31)

La v37 es la v36 más los botones Play y Stop de «Así se imprimió» (`albPlay`, `albStop` en `PAGE`): ya no se reproduce
sola al abrir la página (chema6785, 2026-12-30). La app abre esa página, así que para eso basta con cambiar el .exe. Y además:
- **Primera capa:** `_first_layer_done` (desde `_watch_job`, cada minuto) salta una vez por impresión cuando `curr_layer`
  llega a 2, solo si antes se vio esa impresión en la primera; `first_layer_notice` manda la foto (`first_layer_photo` en
  `config.json`, encendido). `controls` en `/api/events` → la app añade «Pausar» (`WidgetAction.ONLY_PAUSE`) y «Detener».
- **Motivo de la cancelación:** campo `reason` del historial de la nube, en inglés (`ac.cancel_reason`; misma tabla en
  `Cloud.java`). Vistos en 110 trabajos: `User initiated` (20), `Foreign Object Detected…` (5), `Nozzle size mismatch…` (3).
- **Limpieza:** `clean_work` borra de `trabajo` (`entrada`, `gcode`, `previews`) lo que lleva `WORK_DAYS` sin tocarse.
- **Lo mandado desde Orca va a Mis impresiones:** Orca no dice qué archivo manda, solo nombre (`sent`) y gramos (`check`,
  justo antes). `orca_bridge.pick_gcode` busca el que gasta esos gramos entre los que Orca tiene laminados
  (`%TEMP%\orcaslicer_model\*\*\Metadata\.*.gcode`, `PartPlate::get_tmp_gcode_path`) y los que revisó el plugin; si duda, no
  guarda nada. En el historial, las de este fork y las del servidor salen con `source` `web`; `pcf` parece Slicer Next.
- **«Remote end closed connection» cada hora (HA):** Nabu Casa cierra la conexión guardada si está parada (medido
  2026-12-31: aguanta 100 s, a los 200 s ya no) y con la impresora parada `Publisher` manda cada 300 s. `set_state` repite
  en una conexión nueva (`_http(repeat=True)`); los `PUT` de gramos siguen sin repetirse nunca.
- **Zoom de la cámara:** en `CAMERA_PAGE` (`place`, `zoomTo`, eventos de puntero sobre `#video`), por CSS: la foto oculta
  (`grab`) sale del vídeo sin zoom. La app usa la página del PC (y la copia para «sin PC»): basta con cambiar el .exe.
- Sin probar aún con la impresora, con Orca ni con la app compilada.

### Antes: v36

La v36 es la v35 más el descuento de Spoolman arreglado (una impresión negra de 123 g no se restó). Eran dos fallos:
- `Spools.account` daba por terminado cualquier `print_status` que no conocía. Entre mandar y precalentar, la Kobra 4
  pasa ~4 min con uno sin documentar (nivelación o calibración; número sin apuntar) y el trabajo quedaba en `seen` con
  0 g. Ahora solo cuentan `JOB_DONE` (2 terminada, 3 cancelada; las 111 del historial son una de las dos) y cualquier
  otro sale como «preparando» (`ac.job_state`; `running`/`preparing` en `Cloud.java`), sin fotos hasta `JOB_ACTIVE`.
- Al cambiar de Spoolman (del de HA al del PC) quedaron enlaces y gramos de bobinas que ya no existen: el primer 404
  paraba toda la cola. Ahora `flush` se salta la bobina que falla, quita la que no está (`SpoolGone`, comprobado con la
  lista de Spoolman) y avisa; `auto_links` vuelve a enlazar la ranura cuya bobina ya no está (con la lista recién leída).

Y el enlace ranura ↔ bobina (`bobinas.json`):
- `waiting`: gramos de una ranura sin bobina (desde `watch`, la primera vez que hubo Spoolman). `news` los avisa una vez;
  `settle` los pasa a `pending` al enlazar: solo si coinciden material y color, o todos si se marca en la página
  (`waiting` en `/api/spoolman/link`). `weighed`: bobina nueva con los gramos escritos a mano, lo anterior ya no se resta.
- `past`: qué bobina tuvo cada ranura y hasta cuándo; `_spool_at` elige la de la hora en que acabó la impresión. `link`
  acepta `since` (la app sin PC manda `t`; la cola NFC también) y volver a guardar la misma no cambia su hora.
- `auto_links` no elige una bobina a 0 g si hay otra que encaja.
- Sin resolver: con el PC apagado, si cambias la bobina de una ranura e imprimes, y el PC cuenta esa impresión (al minuto
  de arrancar) antes de que la app le pase el enlace, se resta de la bobina anterior.
- Sin probar aún con la impresora ni con la app compilada (el Java solo se ha revisado con `javac`, sin SDK).

Rescatado de unos cambios del 2026-12-15 que se quedaron sin subir en el PC (carpeta `Kobra4-Server`, rama
`ccr-cc2e6432-068w3t`): la ventana de ajustes en tres apartados con su botón de prueba (`ha_options`,
`spoolman_report`, `sensors_report`; `ha_address` pone el `https://` o `http://`) y el aviso de fin de impresión antes que
los gramos, Spoolman y HA (`Jobs._watch_job`; si la cámara falla, sale con la imagen del modelo). También:
- `HomeAssistant.via_ha`: HA solo recibe los sensores; Spoolman va por su dirección o `find_local`, y por HA únicamente
  con `"spoolman_in_ha": true` en `config.json`. `/api/ha/access` ya no da al móvil el token de HA si no hace falta.
- `_ipv4`: `localhost` se llama como `127.0.0.1` (en Windows perdía ~2 s por consulta probando antes `::1`).
- README: humedad del ACE, enlace solo y ejemplos de automatizaciones de HA. De esa carpeta ya está todo pasado.

### Antes: v35 (2026-12-29)

La v35 es la v34 más los campos de Home Assistant (dirección, token y casilla de sensores) otra vez en la ventana
«Spoolman, Home Assistant y Thingiverse…», y «Probar conexión» comprueba HA aunque no haya Spoolman.

### Antes: v34 (2026-12-29)

La v34 es la v33 más, en Orca: el avance de presión llega a la Kobra 4 (arreglo de OrcaSlicer 2.5.5: el Klipper de
Anycubic leía `ADVANCE=0.04;` como 0 si el `;` iba pegado) y las órdenes de la página Dispositivo van en cola, un
segundo entre una y otra. En la página del móvil y en la app sin PC, «Mis impresiones» y el historial se pliegan
(cerrados de serie; cada uno recuerda cómo lo dejaste). El resto de la 2.5.5 queda para la próxima fusión por `orca-upstream-fixes`.

### Antes: v33 (2026-12-24)

La v33 es la v32 más: casillas «Compensar la resonancia» y «Calibrar el flujo» en la página del móvil y en la app sin PC
(como en el diálogo de Orca; apagadas de serie, sin probar aún con la impresora), y el mapa del proyecto en `docs/map/`
(empieza por su `AGENTS.md`). Falta añadir las casillas a la wiki.

### Antes: v32 (2026-12-23)

La v32 es la v31 (ya en `main`) más: con la impresora apagada el ACE sale «sin datos» (la nube guarda la última
lectura, incluso «secando») y no se puede mandar secar; y el instalador de Spoolman con la app precompilada.

### Antes: v31 (2026-12-12)

La v31 es la v30 más Spoolman en el PC (`Spoolman-Setup.exe`, sin Home Assistant ni Docker), «Mis impresiones» que reemplaza la copia anterior del mismo modelo y los enlaces de descarga a las Releases (v30 publicada como pre-release con el Orca, el .exe, la app y el plugin).

### Antes: v30

La v30 es la v29 más el plugin de Orca 1.1 (perfiles de filamento desde Spoolman y calibración). chema6785 quiere
que **cada entrega suba el número** (`VERSION`, `versionName`, `BuildConfigInfo.VERSION`, README), también en la
rama de pruebas: nada de v29b, v29c… (dentro del programa todas decían «29»). Wiki de usuario en español:
https://github.com/chema6785/OrcaSlicer-Kobra4/wiki (repositorio `OrcaSlicer-Kobra4.wiki.git`): actualízala con
cada función nueva. No hay ninguna release publicada aunque el README principal las menciona.

Se probó en la rama `ccr-cc2e6432-068w3t` y ya está en `main`. chema6785 quiere probar cada entrega antes (también el
Orca compilado) y solo entonces pasarla a `main`.

- **Qué trae la v29:** las 4 opciones del diálogo de imprimir de Orca (nivelación, compensación de resonancia,
  time-lapse, calibración de flujo; el texto ya no se corta), puente Orca ↔ servidor (`orca_bridge.py`,
  `Kobra4Bridge.cpp`: gramos por ranura, faltas, coste de la impresión, humedad, compra y gasto del mes), alta de
  bobinas por NFC (`nfc_spools.py`, `AceTag.java`), "Spoolman sin el PC" en la app (`Spoolman.java`, `HaSocket.java`),
  ranura elegida sin PC que llega al PC después, aviso de humedad del ACE y enlace solo de bobinas (`ace_watch.py`), y
  la conexión a Home Assistant que se mantiene abierta con reintentos.
- **Compilado desde la rama** (`workflow_dispatch`, descargar con `gh run download <id> -n <artefacto>`):
  `Kobra4Server.exe` run 48271728940 y `Kobra4.apk` run 48271733312 (commit 8f79f6d3, los últimos). Orca entero
  (`build_all.yml`) run 48261173285 sobre el commit 1e44dc13 (incluye todo el C++; lo posterior solo tocó Python y
  Java): estaba en marcha; si falla, `gh run view <id> --log-failed | tail -80`. El C++ nunca se compiló en local.
- **Probado con lo real (2026-12-09):** Orca `build_all.yml` run 48333052460 (commit ba750f57, portátil en
  Descargas): recuadro de bobinas en el diálogo, token compartido, ACE como Anycubic PLA, nivelación/resonancia/flujo;
  una impresión de 34 min sin huecos en los sensores de HA, fotos cada 6 min y aviso final con foto; 15 bobinas
  dadas de alta por NFC con su nombre oficial. Arreglado después: ranuras vistas antes de existir su bobina en
  Spoolman no se enlazaban (`auto_links` reintenta las cargadas sin enlace) y Brown / Texture Grey se sumaban como
  un color (`homeassist.same_colour`). Lo impreso antes de enlazar no se resta (a propósito).
- **Por probar con lo real:** lectura NFC de una bobina del ACE 2 Pro (el formato es el de la comunidad, del ACE Pro;
  si sale mal, comparar con los bytes leídos), el campo extra `nfc` de Spoolman (`/field/spool/nfc`; si falla, queda
  la marca en el comentario), "Spoolman sin el PC" en el móvil, el enlace solo al cargar una bobina, el aviso de
  humedad y el diálogo de Orca con el servidor abierto.
- **Fallos SSL con Home Assistant:** el PC y HA están en casas distintas, solo por Nabu Casa
  (`https://osnf4ofbizvqtpw82m3ohya17ojw9y6k.ui.nabu.casa`, servidor eu-1). Medido en el historial de
  `sensor.kobra4_tiempo_restante` (se manda cada minuto): ~4 % de envíos perdidos desde el PC (con la versión
  anterior, una conexión nueva por llamada). Desde fuera, 60/60 conexiones nuevas bien y una conexión mantenida sirvió
  60 llamadas: los cortes parecen del lado del PC (su internet o un antivirus que revisa HTTPS). Para comprobar el
  arreglo: tras una hora imprimiendo con la versión nueva, mirar huecos de más de ~2 min en ese sensor (descontando
  reinicios de HA) y el registro del programa ("Spoolman: … sigo con la copia").
- **Navegador oculto que no se cerraba (arreglado):** cada foto dejaba abierto el navegador (el `taskkill /T` del
  primer proceso no alcanza a los que Chrome/Edge lanzan aparte): 60 copias, 16 GB, Windows sin memoria. Ahora
  `kill_snapshot_browsers` cierra todo proceso con el perfil `k4foto-` tras cada foto y al arrancar.
- **Fallos SSL medidos en el PC (2026-12-09), sin resolver:** a Nabu Casa, el SSL de Python (OpenSSL, el del .exe)
  falla a rachas (`SSLEOFError`/`ConnectionResetError` en el saludo; 1–29 de 30 en ráfaga cada 0,3 s), también con
  la memoria ya libre, mientras `curl` (Schannel de Windows) va 30/30 a la vez y otras webs van bien. No hay proxy
  ni antivirus aparte de Defender. Con 1 s entre conexiones, 10/10. Los 3 reintentos en ~7 s no cubren una racha.
  Arreglo: `winhttp.py` (WinHTTP/Schannel por ctypes: `Session.request`, `WebSocket`); `HomeAssistant._go_native`
  lo activa 6 h (`NATIVE_STICKY`) en cuanto falla un saludo de OpenSSL (en `_open_ws` y en `_http` si no se llegó a
  enviar). Probado con el HA real: 30/30 REST y 10/10 WebSocket. Los fallos de conexión son `HAOffline` (también
  502/503/504): la bobina NFC va a `guardados/nfc_pendientes.json` y `Jobs.nfc_flush` la añade en `spoolman_tick`.
- La sesión en la nube no pudo usar el ASUS (Remote Control no ofrece sus carpetas a sesiones en la nube); por eso se
  sigue en una sesión en el propio PC.

## Reglas importantes (aprendidas probando con el Orca real)

- La línea de comandos de Orca es más estricta que su ventana: no le pases `"nil"` ni valores fuera de rango
  (`sanitize` lo resuelve). La placa por defecto es `Textured PEI Plate` (con la fría el ABS no lamina).
- Las instalaciones del fork traen los perfiles empaquetados (`Anycubic.opc`), no en JSON: el .exe lleva su propia
  copia de `resources/profiles/Anycubic` (`find_profiles_dir`).
- En Windows el servidor **no** reutiliza el puerto (`_Server.allow_reuse_address`): dos copias abiertas hacían que el
  móvil siguiera hablando con la vieja.
- La página del móvil es una cadena dentro de `k4server.py`: tras tocarla, comprueba el JavaScript (por ejemplo
  extrayendo el `<script>` y pasando `node --check`).
- Nunca se imprime sin confirmar en el móvil que la cama está libre.
- La Kobra 4 **sí obedece** `SET_PRESSURE_ADVANCE` de Orca (prueba de líneas de Dinámica de flujo, 2026-12-12: las líneas
  cambian con K y la mejor sale ~0,035, como el 0,034 del perfil). No hace falta convertir a `M900`/`M204` (KobraOrcaFix,
  GCODEAdapterForKobraOS): eso es para otras Anycubic con KobraOS.
- **Token de Anycubic:** iniciar sesión en un Orca ("Log in to Anycubic" en Conexión, icono de señal junto a «Impresora»)
  caduca el token de los demás (el servidor y el otro Orca). Se guarda en `printhost_apikey` del perfil de impresora
  solo al guardar el perfil; un Orca portátil lo guarda en su `data_dir` (`autodetect.find_token(orca_path)`).
  En la práctica "Leer del fork" falla: el token nuevo se queda en memoria (perfil modificado sin guardar, o
  guardado como copia sin él) y en disco sigue el caducado. Por eso Orca lo manda por el puente
  (`Kobra4Bridge::share_token` en `connect_printer` → `POST /api/orca/token` → `Jobs.orca_login`, que lo prueba
  antes de tomarlo y lo guarda con `on_token`). "Leer del fork" y "Pegar token" lo aplican al servidor en marcha.
- **3MF de Bambu Studio / MakerWorld** (`slice_model` reintenta solo): siempre `--allow-newer-file` (si no, error -24
  con 3MF de un Bambu Studio más nuevo); "Unknown label object id!" → se relamina con `gcode_label_objects=0` y
  `exclude_object=0`; "`clave: valor not in range`" → se lamina una copia del 3MF sin esa clave en
  `Metadata/project_settings.config` (`project_without_keys`). Probado con 8 3MF reales.
- Los códigos de salida de Orca en Windows salen como 4294967xxx = -n (2³² − n); la lista está en
  `src/libslic3r/Utils.hpp` (`CLI_…`) y los textos en `src/OrcaSlicer.cpp` (`cli_errors`). La salida de la línea de
  comandos solo dice "found error": para ver la causa, reproduce con el Orca real (`C:\Program Files\OrcaSlicer`).
- El historial de la nube no permite reimprimir: lo impreso desde Slicer Next, la app o "Imprimir" es un archivo
  **temporal** que se borra al terminar (`gcode_id` ya no existe). Por eso existe "Mis impresiones" (`library.py`).
- En cada trabajo del historial, `material` son los mm de filamento gastados de verdad (también canceladas y USB) y
  `slice_result` los gramos previstos por ranura: el gasto sale de ahí (`library.project_usage`).
- La cámara es WebRTC de Agora: solo un navegador con el vídeo abierto ve un fotograma. Las fotos (`Jobs.camera_snapshot`)
  las saca un Chrome oculto (Edge si no hay; en el PC de chema6785 Edge daba fallos) que abre `http://127.0.0.1:<puerto>/camera?snap=<token de un uso>` (127.0.0.1 es contexto
  seguro); la página manda el fotograma a `/api/camera/frame` y se sirve en `/api/camera/photo.jpg`. Cada 5 min
  imprimiendo y al terminar (aviso con la foto real); `/api/printer` lleva `photo` (hora) para la página y el widget. Los avisos
  llevan la imagen del modelo y un botón para abrir la cámara (necesita HTTPS: Tailscale).

## Cómo trabajar

En el PC de chema6785 (Windows) Python se llama con **`py`**, no con `python` (por ejemplo `py test_k4server.py`,
`py k4gui.py`, `py -m pip install …`).

1. Cambios en esta carpeta. Sube `VERSION` en `k4server.py` en cada versión que se entregue, y actualiza `README.md`
   (versión arriba y la función nueva en su sitio).
2. Tests: `py test_k4server.py` y `py -3.12 test_k4server.py` (con `pip install pillow qrcode` también corren los
   de la vista previa).
3. Si cambias ajustes de Orca o su traducción: `py gen_settings_schema.py` (necesita el código del fork).
4. **Antes de hacer commit y push, pregunta a chema6785** si quiere más cambios en esta versión (el push compila el
   .exe y la app). Con su sí: commit y push a `main` de `chema6785/OrcaSlicer-Kobra4`. El workflow `.github/workflows/kobra4_server_exe.yml`
   compila `Kobra4Server.exe` (unos 3 min) y `kobra4_android_apk.yml` la app. Vigílalos con `gh` (ver *GitHub
   Actions*) y comprueba que la ejecución es la de **tu** commit antes de descargarla.
5. **Nada se manda a JeyciHouses1986** (decisión de chema6785, 2026-12-11): ni push, ni PR, ni issues. El
   proyecto es solo suyo. En GitHub el repositorio sigue marcado como fork del de Jeyci: `gh pr create` iría a
   Jeyci por defecto, así que el repositorio por defecto de `gh` es `chema6785/OrcaSlicer-Kobra4` (`gh repo
   set-default`) y cualquier PR lleva `-R chema6785/OrcaSlicer-Kobra4 --base main`.
6. Al entregar, chema6785 quiere el resultado en su carpeta Descargas como `Kobra4Server-vN.exe` (y la app como
   `Kobra4-vN.apk`): se descarga con `gh run download` y se renombra (ver *GitHub Actions*), sin Chrome.

### GitHub Actions

- **Los workflows de Kobra 4 no pueden llamarse `build_*.yml`**: "Build all" (OrcaSlicer entero, horas) se lanza con
  cualquier cambio en `.github/workflows/build_*.yml`. Por eso son `kobra4_server_exe.yml` y `kobra4_android_apk.yml`.
  Si alguna vez hay que borrar o renombrar un `build_*.yml`, el commit lleva `[skip ci]`.
- Para todo lo de Actions se usa **`gh`** (GitHub CLI, instalado y con la sesión de chema6785), no `curl` ni Chrome.
  Si una sesión no lo encuentra en el PATH (por ejemplo, abierta antes de instalarlo), está en
  `C:\Program Files\GitHub CLI\gh.exe`.
  - **Vigilar el build del commit recién subido:** `gh run list --workflow=kobra4_server_exe.yml` (o
    `kobra4_android_apk.yml`); coge el `<run-id>` de la fila de tu commit y espera con
    `gh run watch <run-id> --exit-status` (en segundo plano: tarda unos minutos; el código de salida dice si falló).
  - **Si falla un job:** el log completo en la terminal con `gh run view <run-id> --log-failed`.
  - **Descargar a Descargas:** `gh` ya descomprime el ZIP, pero **no sobrescribe**: si en Descargas ya hay un
    `Kobra4Server.exe` suelto falla con "file exists". Por eso se baja a una subcarpeta de Descargas y se mueve con el
    nombre de la versión (PowerShell, ejemplo para la v18):
    ```
    gh run download <run-id> -n Kobra4Server -D "$env:USERPROFILE\Downloads\kobra4-v18"
    Move-Item "$env:USERPROFILE\Downloads\kobra4-v18\Kobra4Server.exe" "$env:USERPROFILE\Downloads\Kobra4Server-v18.exe"
    Remove-Item "$env:USERPROFILE\Downloads\kobra4-v18"
    ```
    Para la app, igual con `-n Kobra4-apk` y `Kobra4.apk` → `Kobra4-v18.apk`.
- Los tests corren en GitHub con **Python 3.12, consola cp1252 y una máquina rápida**: antes de subir, pasa también
  `py -3.12 test_k4server.py` (ya fallaron por un emoji en `print` y por dos ids iguales en el mismo milisegundo).

### Trampas del entorno

- El repositorio es un clon parcial (`blob:none`) con sparse checkout: `git grep` sobre `src` descarga blobs y tarda
  minutos (no lo uses; `git show HEAD:ruta` de un archivo suelto sí va bien). Para añadir carpetas o workflows nuevos:
  `git sparse-checkout add <ruta>`.
- Los archivos tienen finales CRLF, y los heredocs del Bash de Claude Code estropean las barras invertidas (`\x03`,
  `\n` dentro de cadenas): para cambios con barras usa la herramienta Edit o un script `.py` aparte.
- Para probar con la cuenta real (solo lectura): `config.json` está en `%APPDATA%\Kobra4Server`. Usa un `work_dir`
  temporal para no tocar sus precios, guardados ni trabajos.

## Probar

- Para probar el servidor sin impresora, `Client` de `anycubic_cloud.py` se puede sustituir por uno falso (lista de
  impresoras, `printer_info`, `upload_file`, `start_print`…) y `orca_path` por un script que escriba un G-code.
- `py k4gui.py` abre el programa sin compilar (QR y bandeja con `pip install qrcode pillow pystray`).
- `py k4server.py --check` comprueba token, impresora, ranuras y recetas con `config.json`.

## Pendiente para la próxima release (chema6785 lo pidió el 2026-12-23)

- El `Spoolman-Setup.exe` de la v31 es anterior a `c6fe2acf` (app sin precompilar: el primer arranque tarda minutos).
  La próxima release debe llevar el de una compilación de `main` con ese commit (arranca en segundos).
- La rama `ccr-cc2e6432-068w3t` no tiene `c6fe2acf`: fusiona `main` en ella antes de sacar nada de ahí.
- Las sesiones de Claude no pueden crear ni editar releases (403): chema6785 las publica y sube los ficheros a mano;
  dale los enlaces a las compilaciones.
- Cuando esté hecho, borra esta sección.

## Mantener el fork

chema6785 decidió (2026-12-08) mantener el fork por su cuenta, sin esperar a JeyciHouses1986:

- `main` es la versión estable que instala. Cada 1–2 meses (o cuando salga una OrcaSlicer nueva), una rama que fusiona
  `OrcaSlicer/OrcaSlicer` main (remoto `upstream`) — como `orca-upstream-fixes` (commits escogidos) u `orca-full-merge`
  (todo) —, compilada con `build_all.yml` por `workflow_dispatch`, y comparada laminando sus modelos reales con el Orca
  instalado antes de que la instale. Solo pasa a `main` si él lo dice.
- Del fork de JeyciHouses1986 solo se puede **leer** (si acaso, traer a mano algún arreglo de la Kobra 4); nunca
  devolverle nada. Lo que se trae es del proyecto (chema6785, 2026-12-29): commit con autor chema6785 y mensaje
  propio, sin nombrar a Jeyci ni el commit de origen.
- PR 17532 de OrcaSlicer (perfil de la Kobra 4): si se fusiona, conservar los perfiles del fork
  (`printer_agent: anycubic`) y quedarse con sus correcciones.
- Aviso semanal: `.github/workflows/kobra4_upstream_watch.yml` (lunes 06:17 UTC; también `workflow_dispatch`) corre
  `upstream_watch.py`: release y nightly de OrcaSlicer, commits/releases de Jeyci y estado de la PR 17532. Guarda lo
  visto en el issue "Vigilancia del fork" y comenta lo nuevo (GitHub avisa); con el secreto `KOBRA4_NTFY_TOPIC`,
  también por ntfy. El fork tiene los issues desactivados (410) y Claude no puede activarlos: entonces guarda lo visto en
  el artefacto `kobra4-watch-state` y deja las novedades en el resumen de la ejecución y en ntfy. Action y no tarea de Windows: funciona con el PC apagado y ya tiene token de GitHub.
- Anycubic Slicer Next (2.0.0.7, basado en OrcaSlicer 2.3.1-alpha) trae casi los mismos perfiles de la Kobra 4. Su
  purga es fija (280 mm³ ×1) frente a la de Orca por colores (×0,3): con un modelo pintado gasta unas 3 veces más
  filamento. Sus perfiles se sacan del .deb de su repositorio apt oficial sin instalar nada.

## Gastar pocos tokens (chema6785 lo pide)

- **Nunca leas `k4server.py` entero** (más de 3.200 líneas, la página del móvil dentro). Localiza con
  `grep -n` y lee solo ese trozo con `offset`/`limit`. Anclas: `^class Jobs` (trabajos), `^PAGE = ` (HTML+JS de la
  página, hasta `^MANIFEST`), `^CAMERA_PAGE`, `^def make_handler` (rutas HTTP: busca `self.path ==`), `^def main`.
  Igual con `viewer.py` (una sola cadena JS) y `slicing.py`.
- **Mapa (`docs/map/`), solo donde ahorra** (chema6785, 2026-12-27): úsalo para orientarte en partes poco conocidas
  (motor, ventana, perfiles) o para ver qué rompe un cambio (`effects/`); si ya sabes el archivo, `grep` directo.
  Corrige una ficha solo si tu cambio la deja mal, y pasa `cites.py`/`links.py` mirando solo la última línea.
- **Recorta las salidas:** tests con `py test_k4server.py 2>&1 | tail -3` (solo hace falta el `OK`/`FAILED`; si falla,
  entonces el detalle); logs de Actions con `gh run view <id> --log-failed | tail -80`; Orca con `tail`/`grep`.
- **Esperas largas en segundo plano** (`gh run watch`, laminados) y sin consultar el progreso mientras tanto.
- **Sin capturas de pantalla** salvo para comprobar algo visual; para leer páginas, texto.
- No repitas comprobaciones que ya están en este archivo (versión de Orca, sitio de `gh`, rutas, finales de línea).
- Una **sesión nueva para cada tarea grande**: todo lo necesario está aquí y en la memoria del proyecto.
- Respuestas cortas: qué se ha hecho, qué falta y la pregunta si la hay, sin repetir lo que ya se dijo.
