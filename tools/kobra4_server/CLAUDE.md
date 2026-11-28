# Kobra 4 Server — instrucciones para Claude Code

Proyecto de **chema6785**. Responde y escribe la interfaz en **español**. El código y los commits, en inglés.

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
- `preview.py` — dibuja la vista previa del modelo desde el G-code y la mete como miniatura.
- `library.py` — impresiones guardadas (G-code + imagen + receta) para reimprimir sin laminar, precios por material
  y gasto mensual (sale del historial de la nube: `material` = mm de filamento gastados de verdad, `project_usage`) (`%LOCALAPPDATA%\Kobra4Server\guardados`).
- `viewer.py` — `VIEWER_JS`, el visor 3D WebGL de la página (STL/OBJ/3MF/ZIP), servido en `/viewer.js`. Compruébalo
  también con `node --check`.
- `gen_settings_schema.py` → `settings_schema.json` — los ~420 ajustes de Orca en español, sacados de
  `src/libslic3r/PrintConfig.cpp`, `src/slic3r/GUI/Tab.cpp` y `localization/i18n/es/OrcaSlicer_es.po`.
- `test_k4server.py` — tests (sin red).
- `../kobra4_android/` — app de Android (Java puro, sin AndroidX, sin Kotlin): WebView de la página con la cookie de
  la contraseña, "Compartir" (`/api/pending`), avisos (`/api/events`), progreso y widget (`/api/printer`), búsqueda
  del PC por UDP 8764 (`Discovery`). No hay SDK de Android en el PC: se compila solo en GitHub
  (`build_kobra4_android.yml`, artefacto `Kobra4-apk`). Sube su `versionName` y `BuildConfigInfo.VERSION` con
  `VERSION`. La clave fija de firma (para que cada APK se instale encima de la anterior) está en los secretos de GitHub
  `KOBRA4_KEYSTORE` (base64 de un PKCS12, alias `kobra4`) y `KOBRA4_KEYSTORE_PASSWORD`; nunca se sube al repositorio.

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

## Cómo trabajar

En el PC de chema6785 (Windows) Python se llama con **`py`**, no con `python` (por ejemplo `py test_k4server.py`,
`py k4gui.py`, `py -m pip install …`).

1. Cambios en esta carpeta. Sube `VERSION` en `k4server.py` en cada versión que se entregue, y actualiza `README.md`
   (versión arriba y la función nueva en su sitio).
2. Tests: `python test_k4server.py` (con `pip install pillow qrcode` también corren los de la vista previa).
3. Si cambias ajustes de Orca o su traducción: `python gen_settings_schema.py` (necesita el código del fork).
4. Commit y push a `main` de `chema6785/OrcaSlicer-Kobra4`. El workflow `.github/workflows/build_kobra4_server.yml`
   compila `Kobra4Server.exe` (unos 3 min): Actions → *Build Kobra 4 Server* → Artifacts. Comprueba que la ejecución
   es la de **tu** commit antes de descargarla.
5. Los cambios para el fork de JeyciHouses1986 van por PR desde la rama `feature/kobra4-server-mode`, cuyo README
   principal está en inglés (el de `main` de chema6785 está en español).

## Probar

- Para probar el servidor sin impresora, `Client` de `anycubic_cloud.py` se puede sustituir por uno falso (lista de
  impresoras, `printer_info`, `upload_file`, `start_print`…) y `orca_path` por un script que escriba un G-code.
- `python k4gui.py` abre el programa sin compilar (QR y bandeja con `pip install qrcode pillow pystray`).
- `python k4server.py --check` comprueba token, impresora, ranuras y recetas con `config.json`.
