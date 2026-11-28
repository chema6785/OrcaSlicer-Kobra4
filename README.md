# OrcaSlicer para la Anycubic Kobra 4 y el ACE 2 Pro

> [!NOTE]
> Este es un fork no oficial de [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer). No está afiliado ni respaldado por OrcaSlicer ni por Anycubic. Para el propio OrcaSlicer, su documentación y cómo contribuir, consulta el [repositorio oficial](https://github.com/OrcaSlicer/OrcaSlicer).

Este fork permite a OrcaSlicer laminar para la **Anycubic Kobra 4** con la unidad multicolor **ACE 2 Pro** y enviarle las impresiones a través de **Anycubic Cloud**, igual que hace Anycubic Slicer Next, sin poner la impresora en modo LAN.

## Qué añade

- **Perfiles de la Kobra 4** para las boquillas de 0,25, 0,4, 0,6 y 0,8 mm, con sus perfiles de proceso y de filamento.
- **La cabecera del ACE** que el firmware de la Kobra 4 lee del G-code, para saber qué ranura del ACE alimenta cada filamento.
- **Impresión por la nube:** el diálogo de impresión sube el G-code a tu cuenta de Anycubic y lo lanza en la impresora, con la asignación de filamentos a ranuras del ACE que elijas, timelapse opcional y nivelación de la cama opcional antes de empezar.
- **Página de dispositivo:** estado de la impresora, progreso del trabajo, capas, tiempo restante y temperaturas; el filamento cargado en cada ranura del ACE, que puedes cambiar (material, color y perfil) y sincronizar con la pestaña Preparar; y la cámara de la impresora.
- **Control de la impresora:** temperatura de la cama y de la boquilla, ventilador, luz, movimiento de ejes y homing en cualquier momento; pausar, reanudar y detener durante un trabajo.
- **Secador del ACE 2 Pro:** muestra la humedad de cada unidad y permite iniciar o detener el secado desde la página de dispositivo.
- **Imprimir desde el móvil** con [Kobra 4 Server](tools/kobra4_server/README.md) (ver más abajo).

## Configuración

1. Instala una versión de este fork (ver *Descargas* más abajo) y añade la impresora **Anycubic Kobra 4** desde la selección de impresoras.
2. Abre la ventana de la impresora física (el icono de conexión junto a la impresora), pulsa **Log in to Anycubic** e inicia sesión con tu cuenta de Anycubic. El token de sesión se guarda en la configuración local de OrcaSlicer, en tu ordenador.
3. En **Host**, escribe el nombre de la impresora tal como aparece en tu cuenta de Anycubic. Si solo tienes una impresora en la cuenta, vale cualquier texto, pero no lo dejes vacío.
4. **Activa los agentes de impresora (imprescindible):** abre **Preferencias**, activa el **Modo desarrollador** en la pestaña *General* y, en la pestaña *Desarrollador*, dentro de *Funciones experimentales*, marca **Use printer agents instead of print hosts** ("Usar agentes de impresora en lugar de hosts de impresión").
5. La pestaña **Dispositivo** muestra entonces la impresora, e **Imprimir placa** le envía los trabajos. En el diálogo de impresión, **Nivelación de cama** hace que la impresora nivele antes de empezar.

<img width="958" height="566" alt="Captura de pantalla 2026-11-25 084915" src="https://github.com/user-attachments/assets/eda27c98-c6f7-4c78-a6ff-74c05b8eb4f5" />

> [!IMPORTANT]
> **Si la pestaña Dispositivo dice "No se puede obtener acceso a esta página" / "No se encontró la dirección IP del servidor de anycubic" (`ERR_NAME_NOT_RESOLVED`), te falta el paso 4.** Sin los agentes de impresora activados, la pestaña Dispositivo intenta abrir `http://<host>` como si la impresora fuera un OctoPrint de tu red local, y "Enviar"/"Imprimir" suben el archivo por ese mismo camino en lugar de por la nube. El fork puede estar conectado a la nube por detrás y aun así no mostrar nada.
>
> **No uses el botón "Test"** de la ventana de la impresora física: comprueba una conexión OctoPrint, no Anycubic Cloud, así que siempre falla aunque todo esté bien.
>
> La impresora debe tener el **Modo LAN desactivado** (Ajustes → Red → Modo LAN en su pantalla), porque con el modo LAN activado se desconecta de la nube.

## Imprimir desde el móvil: Kobra 4 Server

[Kobra 4 Server](tools/kobra4_server/README.md) es un pequeño programa de Windows que funciona junto a este fork. Abre su página en el móvil (escaneando el código QR que muestra) y podrás:

- **Enviar modelos** STL, 3MF, OBJ, STEP o ZIP (subiéndolos, con un enlace o con *Compartir* de Android) y laminarlos en el PC, también los **proyectos 3MF de Bambu Studio y MakerWorld**.
- **Ver el modelo en 3D** sobre la cama antes de laminar, con sus medidas y un aviso si no cabe.
- Elegir **boquilla, calidad, filamento, placa y ranura del ACE**, y tocar **cualquiera de los más de 400 ajustes de OrcaSlicer**, en español y con buscador; guardar tus combinaciones como **atajos**.
- **Laminar y ver** la imagen del modelo, el tiempo, los gramos y lo que cuesta, y **elegir qué ranura del ACE imprime cada color** antes de imprimir.
- **Volver a imprimir** lo que ya laminaste sin laminarlo otra vez (*Mis impresiones*).
- Seguir la impresión (progreso, capas, temperaturas), **pausarla o detenerla** y ver la **cámara** en directo.
- Ver la **humedad del ACE y secarlo**, y cambiar el material y color de sus ranuras.
- Ver **tus archivos de la nube de Anycubic** (imprimirlos, laminarlos o borrarlos) y **todo el historial** de la impresora, con el filamento que gastó cada impresión.
- Saber **cuánto gastas en filamento** cada mes, con todo lo que imprime la Kobra 4 (también lo mandado desde Slicer Next o la app).
- Recibir **avisos en el móvil** con la imagen del modelo (ntfy o la app de Android) y usarlo **fuera de casa** con Tailscale.

Descarga `Kobra4Server.exe` de los *Artifacts* del workflow [Build Kobra 4 Server](../../actions/workflows/kobra4_server_exe.yml); encuentra solo OrcaSlicer y tu sesión de Anycubic. Su [README](tools/kobra4_server/README.md) lo explica todo, incluido cómo usarlo con Python en Linux o macOS.

**App de Android (opcional):** además del navegador, puedes usar Kobra 4 Server desde una app que encuentra el PC sola en el wifi de casa, recibe archivos con *Compartir* desde cualquier app (también sin Tailscale), muestra los avisos sin necesitar ntfy y tiene una notificación fija y un widget con el progreso de la impresión. Descarga `Kobra4.apk` de los *Artifacts* del workflow [Build Kobra 4 Android app](../../actions/workflows/kobra4_android_apk.yml) e instálala en el móvil; [aquí](tools/kobra4_server/README.md#la-app-de-android-opcional) se explica cómo.

## Limitaciones

- Todo pasa por Anycubic Cloud, así que la impresora y el ordenador necesitan internet. El modo LAN no está soportado.
- La nube se consulta cada 15 segundos, así que la página de dispositivo puede ir hasta ese tiempo por detrás de la impresora.
- Los movimientos de ejes van en milímetros enteros, y extruir o retraer desde la página de dispositivo y otros G-code manuales no están disponibles a través de la nube.
- Los timelapses grabados por la impresora no se pueden descargar desde OrcaSlicer; sácalos del USB de la impresora.
- La cámara necesita internet para cargar el reproductor web de Agora, a través del que emite la impresora.

## Descargas

Descarga el instalador o la versión portable para Windows desde la página de [Releases](../../releases). No hace falta cuenta de GitHub.

Las versiones de cada cambio, Linux incluido, las genera el workflow [Build all](../../actions/workflows/build_all.yml) y se pueden descargar desde los *Artifacts* de una ejecución correcta (para descargarlas hace falta cuenta de GitHub).

## Instalación en Windows

Ejecuta el instalador, o descomprime la versión portable y abre `orca-slicer.exe`. OrcaSlicer necesita [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), que las versiones recientes de Windows ya incluyen. El instalador usa la misma carpeta que el OrcaSlicer oficial y lo sustituye, y ambos comparten la misma configuración.

Las versiones compiladas en este fork no están firmadas: si Windows avisa al instalarlas, pulsa "Más información → Ejecutar de todas formas".

## Compilar desde el código fuente

Se compila igual que OrcaSlicer: consulta [How to build](https://www.orcaslicer.com/wiki/how_to_build) en la wiki de OrcaSlicer.

## Licencia

Como OrcaSlicer, este fork tiene licencia GNU Affero General Public License, versión 3: ver [LICENSE.txt](LICENSE.txt). OrcaSlicer incluye un patrón de calibración de pressure advance adaptado del generador de Andrew Ellis, con licencia GNU General Public License, versión 3. El cliente de Anycubic Cloud sigue el protocolo documentado por el proyecto [anycubic-cloud-api](https://pypi.org/project/anycubic-cloud-api/) (GPL-3.0-or-later).
