# Kobra 4 Server: imprime desde el móvil

*Versión 43 · creado por **chema6785**.*

Manda modelos desde el móvil (o desde una carpeta sincronizada) y deja que el PC los lamine con este fork y los envíe a
la Kobra 4 por Anycubic Cloud. También puedes seguir la impresión, pausarla o detenerla desde el móvil.

```
Móvil ──(página web, "Compartir" de Android o carpeta)──▶ PC con el fork ──(laminado)──▶ G-code
      ──▶ Anycubic Cloud ──▶ Kobra 4 (imprime ya, o queda en la nube para lanzarlo desde la app)
```

El PC tiene que estar encendido con Kobra 4 Server abierto: es quien lamina y habla con la nube.

## Instalación (Windows, lo más fácil)

1. Instala este fork y, en la impresora física de la Kobra 4, inicia sesión con **Log in to Anycubic** (ver el
   README principal).
2. Descarga **`Kobra4Server.exe`** de [Releases](https://github.com/chema6785/OrcaSlicer-Kobra4/releases) (sin cuenta de GitHub). No hace falta instalar Python ni
   nada más.
3. Ábrelo. Windows puede avisar porque no está firmado: "Más información → Ejecutar de todas formas".
4. El programa encuentra solo OrcaSlicer y tu token de Anycubic, y arranca el servidor.
5. En el móvil, conectado al mismo wifi, escanea el **código QR** de la ventana y entra con la **contraseña** que
   muestra (no es la de Anycubic: solo protege la página; puedes cambiarla).
6. En el menú del navegador, **"Añadir a pantalla de inicio"** la deja como una app.

### La ventana del programa

- **Iniciar / Detener** el servidor y **Comprobar impresora** (token, estado, ranuras del ACE y recetas).
- **Conexión:** lo normal es no tocar nada: con el programa abierto, al entrar en la pestaña **Dispositivo** (o en
  **Imprimir**) del fork v29, Orca le pasa su token al servidor (se guarda solo y el registro dice "🔑 Token de
  Anycubic tomado de Orca"). "Leer del fork" lee el token que el fork guardó en disco (solo lo guarda al guardar el
  perfil de la impresora) y lo prueba con Anycubic antes de usarlo: si ha caducado, no lo toma y te lo dice. "Pegar
  token…" permite ponerlo a mano; los dos valen al momento, sin detener el servidor. "Cambiar…" busca
  `orca-slicer.exe` si está en otro sitio.
- **Móvil:** la dirección, el QR, la contraseña y el acceso desde fuera de casa con Tailscale.
- **Opciones:** nivelar la cama antes de cada impresión, carpeta vigilada, avisos de ntfy, arrancar con Windows,
  iniciar el servidor al abrir, vigilar fallos y avisar con una foto de la primera capa.
- **Actividad:** lo que va pasando con cada trabajo.

Si cierras la ventana con el servidor en marcha, sigue funcionando junto al reloj (clic derecho → Salir para cerrarlo).
La configuración se guarda en `%APPDATA%\Kobra4Server`.

**Limpieza (desde la v37):** los modelos que mandas y el G-code de cada trabajo son copias que se guardan en
`%LOCALAPPDATA%\Kobra4Server\trabajo`. Al abrir el programa, y una vez al día, se borran las de más de 30 días. No toca
*Mis impresiones*, las fotos ni tus archivos originales.

## La página del móvil

**Impresora:** arriba ves si está libre, ocupada o desconectada, con las temperaturas. Con una impresión en marcha
aparecen el modelo, el progreso, el tiempo que queda y la capa, con botones para **pausar, reanudar y detener**.

**Ranuras del ACE:** se ven con su color y material. Toca la que quieras usar, o deja **Auto**. Con **✏️ Editar
ranuras** cambias el material y el color de una ranura, como en la pantalla de la impresora.

**Secador del ACE:** debajo de las ranuras se ve la humedad y la temperatura de cada ACE. Elige el material (PLA 45 °C,
TPU 50 °C, PETG 55 °C, ABS/ASA 60 °C) y las horas y pulsa **♨️ Secar**; mientras seca, verás el tiempo que queda y un
botón para **parar**.

**📷 Cámara:** abre el vídeo en directo de la impresora. Va por la nube de Anycubic, así que necesita internet, y el
navegador solo lo permite por **HTTPS**. En la app funciona siempre (en casa y fuera): la app la abre como página segura
aunque el PC vaya por `http`. En el navegador, ábrela desde la dirección `https://….ts.net` de Tailscale (en la
dirección `http://192.168…` de casa la página avisa de ello). **Zoom (desde la v37):** acerca con dos dedos, con doble
toque o con los botones **−** y **+** (hasta 8×); con un dedo mueves la imagen, y el botón del medio (**1×**) la deja entera.

**☁️ Mi nube de Anycubic:** los archivos que tienes en tu nube (los subidos desde aquí con "Solo subir a la nube",
desde Slicer Next o desde la app), con su miniatura, fecha, tamaño y el espacio usado. Los G-code se imprimen con
**🖨️ Imprimir** (con la ranura elegida arriba y las casillas de nivelar, resonancia, flujo y timelapse; el archivo se queda en la nube),
los modelos (STL, 3MF…) se laminan con **⚙️ Laminar y ver**, y cualquiera se borra con **🗑️**.

**⭐ Mis impresiones:** todo lo que laminas se guarda en el PC (el G-code, su imagen, el tiempo, los gramos y las
opciones), así que **🔁 Imprimir otra vez** lo vuelve a poner en *Trabajos* listo para imprimir, sin volver a laminar:
eliges la ranura de cada color si hace falta y pulsas *Imprimir* (o *A la nube*). Se guardan las 30 últimas; las que
fijes con **📌 Fijar** no se borran nunca, y **🗑️** borra una. También ves cuántas veces la has impreso y lo que cuesta.
Están en `%LOCALAPPDATA%\Kobra4Server\guardados`. Arriba hay un **🔎 buscador**. Si tienes cuenta de Anycubic, cada
una se sube también a tu nube (☁️), para imprimirla desde la app con el PC apagado; al borrarla se borra de la nube.
Desde la v37 también queda aquí **lo que mandas a imprimir desde OrcaSlicer**, con el servidor abierto en ese PC (salen
como «OrcaSlicer · …» y cuentan para las 30). Al repetirlas se nivela la cama o no según la casilla
de *Opciones*. No se guardan las calibraciones, ni lo que mandes desde Slicer Next.

**🧾 Cola:** con **➕ Cola** vas apuntando impresiones guardadas. Cuando acaba una, el aviso dice cuál es la siguiente;
retira la pieza y pulsa **Cama libre → imprimir la siguiente** (nunca empieza sola).

**🧵 Gramos de cada bobina:** en *✏️ Editar ranuras*, toca una ranura y pon los gramos de la bobina al cargarla (1 kg
= 1000). Cada impresión los va restando (también las mandadas desde Slicer Next o la pantalla: se asignan a la ranura
con el mismo material y el color más parecido), se ven como "~X g" en cada ranura, y antes de imprimir te avisa si
alguna ranura no tiene bastante.

**📦 Spoolman (opcional, desde la v28):** si tienes [Spoolman](https://github.com/Donkie/Spoolman) (desde la v31, con
su instalador para este PC), el inventario vive allí (con la tara de cada bobina vacía, si pesas las bobinas) y Kobra 4 Server lo
usa en vez de los gramos escritos a mano (ver *Spoolman en el PC*):
- En *✏️ Editar ranuras*, cada ranura se asocia a **una bobina de Spoolman**: solo salen las bobinas que tienes, y el
  material y el color de la ranura del ACE se ponen solos.
- Al terminar cada impresión, los **gramos reales** (del historial de la nube, repartidos por ranura) se restan de esa
  bobina en Spoolman. Si Spoolman no responde, se guardan y se mandan después. Si la bobina ya no existe en
  Spoolman (la borraste o cambiaste de Spoolman), te avisa con los gramos, y la ranura se enlaza sola a la que toque.
  De una impresión cancelada solo se resta lo gastado.
- **Cómo se enlaza una ranura:** sola, al cargar la bobina en el ACE, si en Spoolman solo hay una libre de ese material
  y color (las que están a 0 g no cuentan); leyendo su etiqueta con la app (NFC), lo mejor si tienes dos iguales; o a
  mano en *✏️ Editar ranuras*.
- Si imprimes con una **ranura sin bobina enlazada**, los gramos quedan **en espera** (⏳) y te llega un aviso: se restan
  en cuanto la ranura se enlace a una bobina de ese material y color. Si la eliges a mano, una casilla pregunta si
  quieres restarlos de ella; sin marcar, se olvidan.
- **📦 Stock**: lo que te queda por material y color, y la **🛒 lista de la compra** con los colores por debajo del
  límite (250 g por defecto). Cuando un color baja del límite te llega un aviso (una vez).
- **Filamento justo** cuenta también las bobinas de la estantería del mismo material y color: si con ellas llega,
  solo avisa de que la tengas a mano para cambiarla; si ni con ellas llega, pregunta antes de imprimir.
- Al elegir la ranura de cada color de un modelo pintado se ven las **bobinas en stock** más parecidas.
- La app guarda una copia del stock y la lista de la compra para verlas con el PC apagado.
- Sin Spoolman todo sigue como antes.

**🎞️ Así se imprimió:** las fotos de la cámara (cada 5 min) de las 5 últimas impresiones. Se abre
en la última foto; con **▶️ Play** pasan como un vídeo y con **⏹️ Stop** se queda en la que estés viendo.
Toca la foto o **🔍 Ver de cerca** para verla a pantalla completa con zoom (dos dedos, doble toque o los botones, hasta 8×):
el zoom se mantiene al pasar las fotos con ‹ › o Play. **← Volver** o el botón atrás del móvil la cierran.

**💶 Filamento y gasto:** pon el precio por kilo de cada material (PLA, PETG, ABS…) y verás lo que cuesta cada pieza
al laminarla, en *Trabajos* y en *Mis impresiones*. Arriba sale lo que llevas gastado este mes, y debajo los meses
anteriores con los gramos y el número de impresiones. Si un material no tiene precio propio se usa el de su base (el
PLA-CF usa el del PLA si no le pones uno). El gasto sale del **historial de la impresora**, así que cuenta todo lo que
imprime, lo mande Kobra 4 Server, Slicer Next, la app o el USB: la impresora dice cuántos milímetros de filamento gastó
de verdad (en las canceladas, solo lo que llegó a usar), y el servidor los pasa a gramos según el material. Se calcula
con los precios de hoy.

**Historial de la impresora:** todas las impresiones de la impresora, desde la más reciente, con su resultado
(terminada o cancelada), la fecha, la duración y el filamento que gastó (con su coste, si has puesto precios), también
las mandadas desde Slicer Next o la app. **Ver más** carga las anteriores de 20 en 20. Desde aquí no se pueden volver a
imprimir: ver el aviso de abajo.

Ojo: el historial y **Mi nube** son cosas distintas. Lo que se imprime desde Slicer Next, la app o "Imprimir" se sube
a la nube como archivo **temporal**, que la impresora borra al terminar; por eso sale en el historial pero no en Mi
nube. Para guardar un modelo en Mi nube y reimprimirlo cuando quieras, usa "Solo subir a la nube" o "A la nube".

**Enviar un modelo:**
- Elige el archivo (STL, 3MF, OBJ o STEP) o pega un **enlace**: directo al archivo, o la **página del modelo** en
  **Printables** o **Thingiverse**. El PC baja sus archivos (con varios, salen todos marcados para elegir, como con
  un ZIP). Thingiverse necesita tu clave de app gratuita (thingiverse.com/developers → crear app → *App Token*) en
  *Spoolman, Home Assistant y Thingiverse…* del programa. **MakerWorld** no deja descargar desde otros programas:
  sale el botón **🌐 Abrir en el navegador para descargarlo**; baja ahí el 3MF o el STL, **toca el archivo** y elige
  **Kobra 4** (o Compartir → Kobra 4). Si Printables o Thingiverse rechazan al PC (a veces bloquean
  programas), el aviso te dice que hagas lo mismo.
- **Visor 3D:** al elegir un STL, OBJ o 3MF (o un ZIP con ellos, o un archivo compartido desde Android) se ve el modelo
  en 3D sobre la cama de la Kobra 4, antes de laminar. Gira con un dedo, acerca con dos, o usa los botones *Frente*,
  *Lado* y *Arriba*. Debajo salen las **medidas** con la escala elegida y un aviso si no cabe en la cama (260 × 260 ×
  260 mm) o si es tan pequeño que el archivo parece estar en otra unidad. El color es el de la ranura elegida. Los STEP
  y los enlaces no se pueden ver antes de laminar. También vale un **ZIP** (como los
  de Thingiverse): si tiene un solo modelo se usa ese, y si tiene varios salen **todos, marcados**, con un botón 👁
  para ver cada uno en 3D antes de laminar. Quita los que no quieras y pulsa **"Laminar los marcados"**: cada uno se
  lamina en su propia cama y luego eliges cuál imprimir.
- **Boquilla, calidad y filamento**, con los perfiles de la Kobra 4 del fork. "Según la ranura elegida" pone el perfil
  del material de esa ranura (PLA, PETG, Silk…).
- **Más opciones:** soportes (árbol o normales), borde, **placa de la cama** (PEI texturizada por defecto; el ABS, por
  ejemplo, no se puede laminar con la placa fría), relleno, escala y timelapse.
- **⚙️ Todos los ajustes de OrcaSlicer:** más de 400 ajustes de impresión y de filamento, en las mismas pestañas que en
  Orca (Calidad, Fuerza, Velocidad, Soportes, Multimaterial, Otros y las de Filamento), con sus nombres y su ayuda (ⓘ)
  en español y el valor del perfil elegido. Arriba hay un **buscador** ("costura", "retracción", "ventilador"…). Lo
  que cambies se marca en naranja, se puede deshacer (↺) y se guarda en tus atajos. La lista sale del propio código
  del fork, así que se actualiza sola con él.
- **Nivelar la cama**, **compensar la resonancia** y **calibrar el flujo** antes de imprimir, como en el diálogo de Orca
  (cada una alarga el arranque).
- **Atajos:** rellenan todo de una vez. Además de los cuatro de serie, con **💾 Guardar como atajo** guardas lo que
  tengas elegido (boquilla, calidad, filamento, ranura y opciones) con el nombre que quieras; aparece en "Mis atajos" y
  se puede borrar con **🗑️ Borrar atajo**. Se guardan en `%LOCALAPPDATA%\Kobra4Server\atajos.json`.

Y luego:
- **Laminar y ver:** lamina y enseña una **imagen del modelo laminado**, el **tiempo y los gramos**; después eliges
  *Imprimir*, *A la nube* o *Descartar*. El laminado se hace por debajo, sin abrir ninguna ventana en el PC; lo que
  pasa se ve en *Actividad*. La misma imagen va dentro del G-code como miniatura, para la app de Anycubic y la
  pantalla de la impresora.
  En ese momento también aparece **🎨 Colores del modelo → ranura del ACE**: cada color del modelo con la ranura que
  se usará, que puedes cambiar antes de imprimir (por ejemplo, imprimir en azul y blanco un modelo pensado en rojo y
  negro). No hace falta volver a laminar mientras el material sea el mismo; si eliges una ranura con otro material,
  avisa.
  Encima de los botones sale la **revisión del G-code**, que mira lo que de verdad se va a imprimir (no solo el
  perfil). Usa la **velocidad real**: simula la impresora (Klipper) con la aceleración de cada tipo de línea, la
  velocidad en las esquinas y la parte mínima de cada tramo a velocidad constante, así que en tramos cortos y curvas
  la velocidad sale más baja que la `F` del G-code (el tiempo que calcula se parece al de Orca en un 3 %).
  - **Soportes:** si se ha laminado sin soportes, mira la pieza tal como está orientada y mide lo que cuelga en el aire
    (caras hacia abajo más planas que la "pendiente máxima" del perfil, 30° de fábrica, que no apoyan en la cama). Si
    es mucho, avisa de que **parece necesitar soportes** y ofrece **"Añadir soportes en árbol"**. Los STEP no se miran.
  - **Caudal:** el pico real de mm³/s frente a la velocidad volumétrica máxima del filamento (si la supera,
    subextrusión), con un gráfico del caudal (pico y media) según la altura y las alturas en las que va al límite.
  - **Perímetro externo:** cuánto se imprime de verdad dentro de tus **bandas de rayas (VFA)** (de fábrica, 45–65 y
    90–110 mm/s), con un gráfico de las velocidades. Si es mucho, prueba varias velocidades simulando cada una y
    propone la más parecida a la tuya que deja menos en las bandas.
  - **Enfriamiento:** capas que tardan menos que el tiempo mínimo de capa del filamento (se deforman o quedan
    blandas) y el ventilador para el material (flojo en PLA, demasiado en ABS/ASA o PETG).
  - **Primera capa:** velocidad real de perímetros y relleno, altura y ancho de línea frente a la boquilla,
    temperatura de la cama para el material y ventilador encendido en la primera capa.
  - **Temperatura:** dentro del rango del filamento y suficiente para el caudal medio de las capas (a más caudal,
    más temperatura para fundir bien).
  - **Hilos y techo:** retracción para el material con extrusor directo, demasiadas retracciones por capa y techos
    demasiado finos para el relleno (huecos o almohadillado).
  - **Vuelco:** la altura de cada pieza frente al lado más estrecho de su primera capa; a partir de 3:1 avisa.
  - **Costura:** el modo y hacia qué lado de la pieza queda (aleatoria o delante, avisa).

  Si hay algo que corregir, marca los arreglos que quieras y **🔧 Arreglar y relaminar** vuelve a laminar con ellos (por ejemplo,
  perímetro externo a 70 mm/s o un borde de adherencia de 8 mm) y los deja en la receta del trabajo. Al terminar, la
  tarjeta y el aviso dicen qué se ha cambiado (valor original → nuevo) y qué avisos quedan. Si algún ajuste no te
  cuadra, en la tarjeta puedes volver al original (**↩️ Original**, o **↩️ Todo al original**) o escribir tu valor, y
  **🔁 Relaminar con estos valores**. También dice cuánto cambian el tiempo, el filamento y el coste frente al primer
  laminado (p. ej. "+4 min · +1,2 g · +0,02 €"). **💾 Usar siempre** guarda los ajustes cambiados en el atajo del
  trabajo (o en uno nuevo con todo lo de este trabajo), para que los próximos modelos salgan ya bien. La revisión se queda abierta o cerrada como la
  dejes (antes se cerraba sola al refrescar la lista). Con modelos de
  la carpeta vigilada o impresiones guardadas no se puede (el modelo ya no está): ahí solo avisa.

  Se respetan los **perfiles de la Kobra 4** que elegiste (con tus cambios del móvil): el G-code se compara con
  ellos en el ventilador, la retracción, la temperatura de la cama para tu placa, el rango de la boquilla y el
  ventilador de la primera capa, y avisa cuando no los sigue (lo típico de un 3MF mal procesado); el arreglo vuelve a
  poner el valor del perfil. Solo lo que los perfiles no dicen usa valores orientativos por material (la velocidad
  máxima de la primera capa y la temperatura que pide el caudal). Si escribes en **🧵 Datos del fabricante** (dentro de *🔍 Revisión del G-code*) lo que
  pone la etiqueta de tu bobina, la boquilla mín–máx y la cama mín–máx, eso manda sobre el perfil. Puedes añadir materiales como PLA+ o PETG-HF; sirve el nombre del tipo de filamento del perfil.

  **Tus propias bandas de rayas:** en *🔍 Revisión del G-code* (abajo en la página) se escriben como `50-70, 95-105`
  (vacío para no revisarlas); al guardarlas se vuelven a revisar los trabajos que esperan. Para encontrarlas,
  imprime la prueba VFA de OrcaSlicer en el PC (*Calibración → VFA*,
  [guía](https://www.orcaslicer.com/wiki/calibration/vfa_calib)) y apunta a qué velocidades salen rayas. Se guardan
  en `revision.json`, junto a `atajos.json`.
- **Imprimir ya:** lamina e imprime (pide confirmar que la cama está libre).
  Si la revisión del G-code encuentra algún aviso (⚠️), **no imprime**: el trabajo se queda en *Trabajos* con los
  avisos y te llega una notificación; decides tú si imprimir igual, arreglar y relaminar o descartar.
- **Solo subir a la nube:** lamina y lo deja en tu nube de Anycubic.

**3MF multicolor:** si el 3MF es un proyecto de OrcaSlicer o Bambu Studio con varios filamentos pintados, cada color va
solo a la ranura del ACE con el mismo material y el color más parecido. El trabajo lo indica ("3 colores → ranuras 1,
4, 2"). **Manda el filamento que elijas:** si eliges uno (por ejemplo PLA), todos los colores se laminan con él y con
su temperatura, diga lo que diga el 3MF. Con "automático", si el 3MF pide un material que no está en el ACE (PETG con
solo PLA cargado), se usa el cargado y el trabajo lo indica ("PETG→PLA").

**Varias piezas y varias placas:** todas las piezas del modelo (también las de otras placas del 3MF) se ponen en una
sola cama y OrcaSlicer las coloca y gira para que quepan. Si no caben, cada cama sale como un trabajo aparte en el móvil
("cama 1 de 2", "cama 2 de 2") con su foto, tiempo y filamento: imprime una, retira las piezas e imprime la siguiente.

**3MF de Bambu Studio y MakerWorld:** se laminan aunque los haya guardado una versión de Bambu Studio más nueva que
OrcaSlicer, o para otra impresora (P1S, P2S, A1…). Se usan siempre los perfiles de la Kobra 4, no los del proyecto. Si
el proyecto trae algún ajuste que OrcaSlicer no acepta, el servidor lo quita y vuelve a intentarlo solo; y si un
proyecto no deja etiquetar los objetos en el G-code, se lamina sin etiquetas (lo único que se pierde es poder saltarse
un objeto a mitad de impresión).

La página recuerda tus últimas elecciones.

**📷 Foto de la cámara (desde la v26):** mientras imprime, el PC saca una foto de la cámara cada 5 minutos con un
Google Chrome oculto (o Microsoft Edge si no hay Chrome; tarda unos 10 s) y la página la enseña bajo el progreso. Tras
cada foto cierra todos los procesos de ese navegador oculto (desde la v29; antes quedaban abiertos y llenaban la
memoria), y al arrancar cierra los que quedaran de antes. Al terminar saca otra:
el aviso de "terminada" lleva la **foto de la pieza de verdad** en vez de la imagen del modelo. Si no hay navegador o la
cámara no contesta, todo sigue igual, sin foto.

## Cámara local (opcional, desde la v39)

Una segunda cámara de tu red, además de la de la impresora: una **Xiaomi Dafang con Dafang-Hacks** o, desde la v42,
**cualquier cámara RTSP** (ver *Otra cámara RTSP*, más abajo). Con la Dafang, en el programa,
**Cámara local…**: escribe su IP (mejor fija), el usuario y la contraseña, y pulsa **Probar y guardar**. Solo se guarda si
la cámara responde con una foto. Al recargar la página del móvil aparece **📹 Cámara local**:

- **Vídeo en directo** (desde la v41): marca la casilla en **Cámara local…** y pulsa **Probar y guardar**. La primera vez
  descarga go2rtc (8 MB) de su GitHub. Va unos 2 s por detrás y gasta unos 30 MB por minuto: tenlo en cuenta con datos
  móviles. Si falla, se ven las fotos y el botón **↻ Vídeo** lo vuelve a intentar.
- Sin esa casilla, una foto que se renueva 1 s después de llegar la anterior. Las dos, solo mientras la tienes abierta.
- Flechas para moverla, **🌙 Sí / No** para la visión nocturna y zoom con dos dedos o los botones.
- **Mandar una foto suya al terminar cada impresión** (apagado al principio): llega en un aviso aparte, en la app y en
  ntfy. Con ntfy, la foto pasa por los servidores de ntfy.sh; con la app va directa desde tu PC.

- **Usar esta cámara para las fotos de la impresión** (desde la v40, apagado al principio): la foto de cada 5 minutos, la de
  la primera capa, la de "terminada" y **Así se imprimió** las hace esta cámara, y al tocarlas se abre ella (v42; en el
  widget y en los avisos, con la app v42). Si no responde, se usa la de la impresora.
  Déjala bien colocada y no la muevas mientras imprime; a oscuras, activa su visión nocturna. La **vigilancia de fallos**
  sigue siempre con la cámara de la impresora.

- **✂️ Solo la impresora en los avisos** (desde la v43): en **📹 Cámara local** toca **✂️**, arrastra el dedo para dejar la
  impresora dentro de un recuadro y pulsa **Guardar**. Las fotos de esta cámara en los avisos (app y ntfy) llevan solo esa
  parte: se ve más grande y no se manda el resto de la habitación. La página, el álbum y la foto que se abre al tocar el aviso
  siguen enteras. Se marca una vez; si mueves la cámara con las flechas, los avisos vuelven a la foto entera hasta que marques
  otra vez. Si la mueves con la mano, márcala tú de nuevo.

El móvil nunca habla con la cámara: lo hace el PC, que tiene que estar encendido y en su misma red. La contraseña se
guarda cifrada con tu usuario de Windows (si copias la configuración a otro PC, escríbela otra vez) y no sale en los
registros ni en la página. El certificado de la cámara es autofirmado: el programa recuerda el de la primera vez y, si
cambia, no le manda la contraseña hasta que lo aceptes. Si la cámara no responde, lo dice y todo lo demás sigue igual.

### Otra cámara RTSP (v42)

En **Cámara local…** elige **Otra cámara RTSP** y escribe:

- **La dirección del vídeo**, por ejemplo `rtsp://192.168.0.60:554/stream1`. Viene en el manual o la app de la cámara. Tiene que
  llevar su IP en tu red local, y el vídeo tiene que ser **H264** (con H265 te avisa: muchos móviles no lo enseñan).
- **Usuario y contraseña**, si los pide. También valen dentro de la dirección. Se guardan cifrados y no se vuelven a enseñar.
- **La dirección de una foto suya** (`http://…` o `https://…`), si la tiene. Con ella puede hacer las fotos de la impresión y
  los avisos; sin ella, las sigue haciendo la cámara de la impresora.

**Probar y guardar** pide vídeo de verdad y dice qué falla. Las flechas y la visión nocturna solo salen con la Dafang: cada
marca lo hace a su manera. Muchas cámaras reciben la contraseña sin cifrar por tu red; no abras su puerto en el router.

Con la Dafang también se puede cambiar la dirección del vídeo, por si le has cambiado el puerto o puesto contraseña
(`rtsp://usuario:contraseña@…`). Si el vídeo sale con cuadros rotos al moverse algo, bájale el bitrate en su página: con
1280x720, 15 imágenes por segundo y 1500 kbps va bien; con 5000 perdía datos.

## La app de Android (opcional)

Es una segunda forma de usarlo, además del navegador: la misma página dentro de una app, con cinco cosas más.
Para laminar sigue haciendo falta el PC con Kobra 4 Server, igual que con el navegador.

- **Encuentra el PC sola** en el wifi de casa, sin escanear el QR.
- **"Compartir" desde cualquier app** (Drive, Descargas, el navegador…), también en casa sin Tailscale: el archivo va
  al PC y la página se abre con él para elegir las opciones. Compartir un enlace lo pone en "enlace directo".
- **Tocar un modelo descargado** (3MF, STL, OBJ, STEP o ZIP): el móvil ofrece **Kobra 4** para abrirlo, sin Compartir. Si
  tu navegador no lo ofrece, usa Compartir.
- **Avisos propios** (laminado, imprimiendo, terminada, errores), con la imagen del modelo y el botón **📷 Ver
  cámara**, sin instalar ntfy.
- **El progreso siempre a la vista:** una notificación fija con el porcentaje, el tiempo que queda y la capa, y un
  **widget** para la pantalla de inicio con lo mismo. Mientras imprime, el widget lleva además una **foto de la
  cámara** (la saca el PC cada 5 minutos); tocarla abre la cámara en directo.
- **Sin el PC (desde la v26):** cada vez que conecta con el PC, la app guarda el token de Anycubic y la página de la
  cámara. Si luego no encuentra el PC, abre **"Kobra 4 · sin PC"**, que habla directamente con Anycubic Cloud: la
  impresora (estado, temperaturas, progreso con pausa, reanudar y detener), las ranuras del ACE, la **cámara** y tus
  **G-code de la nube de Anycubic** para imprimirlos (ranura automática o la que elijas, con
  nivelado, resonancia o flujo antes, y la
  confirmación de cama libre). También **⭐ Mis impresiones** (las que están en tu nube, con su imagen y buscador; la
  app las copia del PC cada vez que lo encuentra), el **historial**, el **ACE** (secar y cambiar material y color de
  una ranura) y los gramos que quedan en cada bobina. La notificación fija y el widget siguen funcionando, y avisa
  cuando termina, se cancela o se pausa (¿filamento acabado?). Para laminar algo nuevo hace falta el PC.
- El widget lleva **⏸️ Pausa / ▶️ Reanudar** y **⏹️ Detener** (este pide confirmación en la app).
- **🏷️ Bobinas Anycubic por NFC (desde la v29):** con la app abierta, acerca la parte de atrás del móvil a la
  etiqueta de la bobina (en el lateral del carrete). Sale una tarjeta con el material, el color, el peso y las
  temperaturas; escribe los gramos que le quedan si no está nueva, elige una ranura si la vas a cargar ya, y
  **➕ Añadir a Spoolman**: el servidor crea la bobina (y, la primera vez, el fabricante Anycubic y ese filamento). La
  misma etiqueta otra vez encuentra su bobina en vez de repetirla, así que también sirve para decir "esta va en la
  ranura 3". Necesita el PC y Spoolman (ver *Spoolman en el PC*) y un móvil con NFC encendido. El formato de
  la etiqueta es el que la comunidad sacó de las del ACE Pro; si una del ACE 2 Pro sale mal leída, avísame.
  El filamento se llama con el **nombre de color de Anycubic** (Orange, Peach Pink, Beige, Spring Leaf…, sacados
  de las tablas de colores de su tienda para PLA, PLA+ y PETG) y guarda el código de la bobina (SKU, p. ej.
  `AHPLRR-108`) como referencia; dos colores distintos de Anycubic son siempre filamentos distintos. Los añadidos
  antes con un nombre genérico ("PLA Naranja") se renombran solos al abrir el programa, salvo los que hayas
  cambiado tú.
  Si en ese momento Spoolman no responde, la bobina queda **en espera** (⏳) y se añade sola en cuanto vuelva
  la conexión, con su ranura; te llega un aviso.

  **Sin el PC:** en ⚙️ Ajustes de la app, marca *Spoolman sin el PC* (viene apagado). La próxima vez que la app
  encuentre el PC copia la dirección de Spoolman, y desde entonces la pantalla "sin PC" da de alta
  las bobinas leídas directamente en Spoolman y muestra el stock al momento en vez de la última copia. Si eliges una
  ranura, el enlace se le pasa al PC la próxima vez que la app lo encuentre, con la hora a la que la pusiste, para que
  también cuente lo impreso mientras tanto (si en 3 días no lo encuentra, se olvida). Con el PC encendido todo sigue pasando por el PC. Al desmarcar la
  opción la app olvida la dirección.

La página no se amplía con los dedos ni con la letra grande del sistema: se ve siempre ajustada al ancho del móvil,
entre la barra de arriba y los botones de abajo de Android.

**Instalarla:**
1. Descarga **`Kobra4.apk`** de [Releases](https://github.com/chema6785/OrcaSlicer-Kobra4/releases) desde el móvil.
2. Ábrela en el móvil. Android pedirá permiso para instalar apps de ese origen (el navegador o Archivos): acéptalo.
   Como no viene de Google Play, puede avisar de que es de un desarrollador desconocido: "Instalar de todas formas".
3. Al abrirla busca el PC en casa. Pon la **contraseña** de la página, y, si usas Tailscale, la dirección
   `https://….ts.net` en "fuera de casa" (si Tailscale ya estaba activo en el PC, la rellena sola).
4. Acepta los **avisos**. Para el widget: mantén pulsada la pantalla de inicio → Widgets → Kobra 4.

Las versiones nuevas se instalan encima de la anterior, sin perder los ajustes. **⚙️ Ajustes de la app**, abajo del
todo en la página, cambia las direcciones, la contraseña o apaga los avisos. La notificación fija es la que mantiene
la app al tanto de la impresora: si te molesta, en los ajustes de Android puedes silenciar el canal "Estado de la
impresora", o apagar los avisos en la app.

La **cámara** se ve desde la app en casa y fuera, con cualquier dirección (desde la v25). Si ya usas ntfy, puedes dejar de usarlo o mantener los dos.

## Desde fuera de casa y "Compartir" de Android (Tailscale)

[Tailscale](https://tailscale.com) es una VPN gratuita para uso personal que conecta tu móvil con tu PC estés donde
estés, sin abrir puertos en el router. Con ella, la página funciona fuera de casa y aparece en el menú "Compartir" de
Android.

**1. En el PC**
- Descarga Tailscale de **tailscale.com/download** (Windows) e instálalo.
- Inicia sesión (vale tu cuenta de Google). Su icono junto al reloj debe poner "Connected".

**2. En el móvil**
- Instala **Tailscale** desde Google Play.
- Inicia sesión **con la misma cuenta** que en el PC y acepta crear la VPN.

**3. Activa HTTPS en Tailscale (imprescindible, una sola vez)**

Sin esto, el programa se queda en "Configurando Tailscale…" y no llega a dar la dirección.
- Entra en **login.tailscale.com/admin/dns** (o, en la ventana de Tailscale del PC, **Open admin console → DNS**).
- Comprueba que **MagicDNS** está activado.
- Más abajo, en **HTTPS Certificates**, pulsa **Enable HTTPS** y confirma.

**4. En Kobra 4 Server**
- Con el servidor en marcha, marca **"Acceso desde fuera de casa (Tailscale, HTTPS)"**. La primera vez puede tardar
  hasta un minuto.
- En *Actividad* debe salir "Accesible desde fuera de casa en https://….ts.net", y el QR cambia a esa dirección.
- Si se queda en "Configurando Tailscale…" o sale un aviso de HTTPS, revisa el paso 3, desmarca la casilla y vuelve
  a marcarla.

**5. En el móvil, una sola vez**
- Abre la dirección `https://….ts.net` en **Chrome** (escaneando el QR). La primera vez puede tardar unos segundos
  mientras se crea el certificado.
- Entra con la contraseña y, en el menú ⋮, pulsa **"Añadir a pantalla de inicio"** o **"Instalar app"**.

Desde entonces:
- La app **Kobra 4** funciona en casa y fuera, siempre que Tailscale esté activo en el móvil y el PC encendido.
- Al **compartir** un STL o 3MF desde Drive, Descargas o el navegador, aparece **Kobra 4** en la lista y el archivo
  llega directo a la página para elegir las opciones. Compartir un enlace lo pone en "enlace directo".

No abras puertos en el router para esto: la página quedaría expuesta a todo internet.

## Carpeta vigilada

Elige una carpeta (por ejemplo, dentro de Google Drive). Se crea una subcarpeta por receta (`PLA-estandar`,
`PLA-rapido`, `PLA-soportes`, `PETG`); lo que dejes en una se lamina con esa receta. Puedes elegir:
- **Solo subir a la nube** (por defecto): se lamina y se sube, sin imprimir.
- **Imprimir directamente:** úsalo solo si la cama suele estar libre.

Los modelos terminados pasan a `procesados/` o `fallidos/`.

## Avisos en el móvil (ntfy)

Te llega una notificación cuando un modelo termina de laminar, empieza a imprimirse, se sube a la nube o falla, y
cuando **la impresión termina** o se cancela (lo comprueba cada minuto, también con impresiones lanzadas desde otro
sitio). Si se cancela, el aviso y el historial dicen **el motivo** que da la impresora: cancelada a mano, algo en la
cama, la boquilla no es la del archivo…

**🧱 Primera capa (desde la v37):** cuando la impresora empieza la segunda capa te llega una **foto de la primera**,
para ver si ha pegado bien sin levantarte. En la app, el aviso trae los botones **⏸️ Pausar** y **⏹️ Detener** (este
pregunta antes). Desde la v39 la foto viene **acercada a la boquilla**, y al tocar el aviso se abre a pantalla completa con zoom. Tarda hasta un minuto, y la foto lo que tarde la cámara (unos
10 s). Se quita en *Opciones* → *Avisar con una foto al terminar la primera capa*.

Funciona también fuera de casa, sin Tailscale.

Los avisos de "laminado", "imprimiéndose" y "terminada" llevan la **imagen del modelo**, y tocarlos abre la página.
Con Tailscale activado, los de impresión traen además el botón **📷 Ver cámara**, que abre el vídeo en directo.
Los de primera capa y "terminada" llevan la foto de la cámara (ver *Foto de la cámara*).

1. Instala la app **ntfy** desde Google Play (es gratis).
2. En la app, pulsa **+** y escribe un **tema** con un nombre que nadie pueda adivinar, por ejemplo
   `kobra4-chema-x7k29q` (quien lo sepa podría leer tus avisos). Deja el servidor por defecto (ntfy.sh) y pulsa
   **Suscribirse**.
3. En Kobra 4 Server, en *Opciones*, escribe ese mismo nombre en **"Avisos en el móvil (tema de ntfy)"** (o en
   `ntfy_topic` de `config.json`).
4. Reinicia el servidor (**Detener → Iniciar**) para que lo use.

En la app de ntfy puedes cambiar el sonido y la prioridad de ese tema.

## Vigilancia de fallos (cámara)

Con **"Vigilar fallos con la cámara"** en las opciones, mientras imprime el PC saca una foto cada 90 s (en vez de cada
5 min) y la compara con las anteriores de la misma impresión. Si ve **una maraña de hilos** (dos fotos seguidas) o **un cambio grande que
se queda en el mismo sitio de la cama** (pieza despegada o movida; tres fotos seguidas) te avisa con la foto y los
botones **⏸️ Pausar** e **Ignorar** (en ntfy, con Tailscale activado; en la página, en la tarjeta de la impresora).
*Ignorar* lo hace menos estricto para el resto de esa impresión. Con **"Pausar sola si ve un fallo"** pausa sin
preguntar (nunca detiene: decides tú al ver la foto).

**Experimental.** Probada solo con la foto real de tu cámara transformada (cama movida, cabezal, luz) y fallos
dibujados encima: en esa simulación avisó en ~1 de cada 3 fallos y dio una falsa alarma en ~1 de cada 10 tramos de 12
fotos normales. No había fotos de fallos reales para ajustarla. Desde la v39 no mira la
habitación que se ve junto a la cama con piezas altas (daba falsas alarmas). Desde la v43 compara con las 6 últimas fotos
normales y no con una sola: con piezas grandes y claras, el ir y venir de la cama parecía una pieza movida. Una pieza que
se suelta entera puede escapársele. Por eso por defecto solo avisa y no pausa.

Es una comparación de imágenes sencilla, sin inteligencia artificial: mira solo la zona de la cama (arriba a la
izquierda de la imagen de la Kobra 4), ignora los primeros minutos y no avisa por una sola foto rara. Puede fallar:
no ve los fallos lentos, y una mano dentro de la impresora o un cambio de luz fuerte pueden parecer un fallo.
Guarda lo que mide de cada foto en `trabajo\fotos\<impresión>\vigilancia.jsonl` para ajustarlo con impresiones reales.

## Spoolman en el PC

[Spoolman](https://github.com/Donkie/Spoolman) guarda tus bobinas (fabricante, color, gramos que quedan, precio).
Desde la v31 se instala en el mismo PC que Kobra 4 Server, sin Docker ni Home Assistant:

1. Descarga **`Spoolman-Setup.exe`** de las
   [Releases](https://github.com/chema6785/OrcaSlicer-Kobra4/releases) y ábrelo (no pide ser administrador; lleva
   su propio Python).
2. Deja marcada la casilla del cortafuegos para que el móvil llegue a Spoolman en casa (Windows pedirá permiso).
3. Ya está: Spoolman arranca solo con Windows, sin ventana, en `http://localhost:7912` (en el menú Inicio,
   **Spoolman** lo abre en el navegador). Kobra 4 Server lo encuentra solo, también si lo instalas con el
   servidor abierto; en el registro sale "🧵 Spoolman encontrado".

Tus bobinas se guardan en `%LOCALAPPDATA%\Spoolman` (con una copia de seguridad cada noche en `data\backups`) y se
conservan si desinstalas Spoolman. Si ya tienes Spoolman en otro equipo de casa (un NAS, una Raspberry Pi, Docker),
escribe su dirección en **Spoolman, Home Assistant y Thingiverse…** del programa y pulsa **Probar Spoolman**.

Con *Spoolman sin el PC* la app usa la dirección de este PC en tu red (o la de Tailscale): como Spoolman vive en el
PC, sirve con Kobra 4 Server cerrado pero no con el PC apagado.

### Humedad del ACE y bobinas que se enlazan solas (desde la v29)

- **💧 Humedad:** cada material tiene un límite (PLA 45 %, PETG 35 %, ABS/ASA 40 %, TPU 30 %, PA 25 %, PC 30 %,
  PVA 25 %). Si un ACE lo pasa para algo que tiene cargado, la tarjeta del ACE lo dice en rojo con la temperatura y
  las horas ya puestas en ♨️ Secar, y al pulsar Imprimir la pregunta de la cama lo recuerda. Igual en la pantalla
  "sin PC" de la app y en el Orca del PC.
- **🔗 Enlace solo:** con Spoolman conectado, cada minuto el servidor mira las ranuras. Cuando cargas una bobina, si
  en Spoolman hay **una sola** de ese material y color que no está en otra ranura, la enlaza a la ranura y te avisa;
  si hay varias, te avisa para que elijas tú (las que están a 0 g no cuentan si hay otra). Al sacar una bobina, la
  ranura se desenlaza, y si su bobina ya no existe en Spoolman, se busca otra. (La nube solo dice material
  y color, no el número de la etiqueta.) Para apagarlo: `"spoolman_autolink": false` en `config.json`.

## Home Assistant: sensores de la impresora (opcional)

Si usas Home Assistant, Kobra 4 Server puede publicar en él el estado de la impresora para verlo en tus paneles y
usarlo en automatizaciones. Es independiente de Spoolman: si Home Assistant se cae, las bobinas siguen igual.

1. En Home Assistant, en tu perfil → **Seguridad** → **Tokens de acceso de larga duración** → *Crear token* (de un
   usuario administrador). Cópialo.
2. En el programa, **Spoolman, Home Assistant y Thingiverse…**, apartado *Home Assistant*: pega su dirección (la de
   Nabu Casa, `https://….ui.nabu.casa`, o la de casa, `http://192.168.1.10:8123`) y el token, deja marcada *Publicar los
   sensores* y pulsa **Probar Home Assistant** (debe decir "token correcto ✔"). El token se queda solo en `config.json` de este PC.
3. Reinicia el servidor.

Si el SSL de Python falla con Nabu Casa (pasa a rachas en algunos PC), el programa cambia solo al **SSL de Windows**
durante 6 horas; en el registro sale "🔒 … uso el de Windows".

Quien tenga Spoolman como complemento de Home Assistant (antes de la v31) puede seguir usándolo con
`"spoolman_in_ha": true` en `config.json`.

**Sensores:** cada minuto (solo si algo cambió, y cada 5 min para que vuelvan tras reiniciar HA) se publican
`sensor.kobra4_estado` (libre, preparando, precalentando, imprimiendo, en pausa, desconectada…; atributos `archivo` y `en_pausa`),
`sensor.kobra4_progreso` (%), `sensor.kobra4_tiempo_restante` (min), `sensor.kobra4_boquilla` y `sensor.kobra4_cama`
(°C), `sensor.kobra4_archivo`, `sensor.kobra4_ultimo_aviso` y `sensor.kobra4_ace` (ranuras cargadas; el atributo
`ranuras` lleva material, color y gramos de cada una). Se apagan en la misma ventana.

Ejemplos de automatizaciones (en *Ajustes → Automatizaciones → YAML*):

```yaml
- alias: Kobra 4 terminada
  triggers:
    - trigger: state
      entity_id: sensor.kobra4_estado
      from: imprimiendo
      to: libre
  actions:
    - action: notify.notify
      data:
        message: "La Kobra 4 ha terminado {{ trigger.from_state.attributes.archivo }}"

- alias: Kobra 4 posible fallo
  triggers:
    - trigger: state
      entity_id: sensor.kobra4_ultimo_aviso
  conditions:
    - condition: template
      value_template: "{{ '🍝' in trigger.to_state.state }}"
  actions:
    - action: light.turn_on
      target:
        entity_id: light.taller
      data:
        color_name: red

- alias: Kobra 4 quedan 10 minutos
  triggers:
    - trigger: numeric_state
      entity_id: sensor.kobra4_tiempo_restante
      below: 10
  conditions:
    - condition: state
      entity_id: sensor.kobra4_estado
      state: imprimiendo
  actions:
    - action: notify.notify
      data:
        message: "A la Kobra 4 le quedan menos de 10 minutos"
```

## OrcaSlicer del PC: bobinas y gasto (desde la v29)

Con Kobra 4 Server abierto en el mismo PC, el fork lo usa de puente al mandar una impresión a la Kobra 4 desde su
propia ventana (*Imprimir placa*):

- Debajo de las opciones (nivelación, compensación de resonancia, time-lapse y calibración de flujo) sale qué gasta la
  impresión de cada ranura del ACE y cuánto le queda (los gramos escritos a mano o los de Spoolman). Si no llega, la
  línea sale en naranja; si tienes otra bobina del mismo color (en otra ranura o en la estantería), te lo dice.
- Lo que cuesta el filamento de esa impresión (con tus precios por material de *💶 Filamento y gasto*).
- Si un ACE que usa la impresión tiene más humedad de la que aguanta el material cargado, sale en naranja con la
  temperatura y las horas para secarlo.
- También la lista de la compra de Spoolman y lo gastado este mes (el mismo cálculo que *💶 Filamento y gasto*).
- El enlace **Bobinas y gasto** abre esta página en el navegador del PC, ya dentro (sin escribir la contraseña), en
  las ranuras y el gasto.
- Al imprimir, el fork le dice al servidor qué ranuras usa: cuando termina, los gramos se restan de las bobinas
  correctas (y se mandan a Spoolman) aunque haya dos ranuras del mismo material y color.

Sin Kobra 4 Server abierto, el fork imprime igual y simplemente no muestra nada de esto. Se encuentran por el archivo
`%LOCALAPPDATA%\Kobra4Server\orca_bridge.json`, que el servidor escribe al arrancar (con una clave nueva cada vez) y
borra al cerrarse.

### Revisión del G-code dentro de Orca (plugin, desde la v29)

El fork trae el sistema de plugins de OrcaSlicer (en Python). El plugin `orca_plugin/kobra4_review_any.py` hace en Orca la
misma revisión que la página del móvil antes de imprimir: caudal frente al máximo del filamento, perímetro externo en
tus bandas VFA, capas sin tiempo para enfriar, primera capa, temperatura, hilos y techo, vuelco y costura.

- **Instalarlo:** en Orca, menú de plugins → instalar desde archivo → `kobra4_review_any.py`. Al cargarlo pide permiso
  para leer `orca_bridge.json`, hablar con `http://127.0.0.1` (Kobra 4 Server en este PC) y usar un hilo: acéptalo.
- **Uso:** cada vez que laminas sale un aviso de Orca («Revisión Kobra 4: todo bien» o los avisos). **Ver revisión**
  (o lanzar el plugin desde el menú) abre un panel a la derecha con todas las revisiones.
- **Aplicar arreglos:** escribe los ajustes propuestos en el perfil de proceso o de filamento que estás editando (sin
  guardarlo, como si lo cambiaras a mano); vuelve a laminar para ver el resultado. Desde la versión 1.1.2 del plugin (con
  Kobra 4 Server v43) solo cambia los filamentos que usa la pieza. Si usa varios con perfiles distintos, Orca pregunta
  al pasar de uno a otro: **Guardar** conserva el arreglo en el primero; **Transferir** lo quita de ahí.
- **Revisar otra vez** mira el mismo G-code: si es de antes de aplicar un arreglo, el panel avisa de que hay que laminar.
- La revisión la hace Kobra 4 Server (`POST /api/orca/review` del puente): con el servidor cerrado, el aviso lo dice.
  Toma como referencia los ajustes con los que Orca laminó (van dentro del G-code), y tus bandas VFA y datos de
  material de la página. No mira los soportes que faltan (eso necesita el modelo, no el G-code).
- **Perfiles de tus bobinas (desde la versión 1.1 del plugin):** en el panel, **Crear perfiles de mis bobinas**
  hace un perfil de filamento «Spoolman · Fabricante Nombre» por cada filamento de Spoolman con bobinas. Cada perfil
  hereda el de la Kobra 4 de su material y lleva el color, las temperaturas, el precio por kg (o el de la página si
  Spoolman no lo tiene) y la calibración guardada. Salen en la lista de filamentos de Orca (paquete local «Bobinas
  de Spoolman»). Pulsa otra vez cuando des de alta bobinas nuevas: se rehacen todos.
  Las bobinas **Anycubic** usan las temperaturas de su perfil de la Kobra 4 (desde la v39); las de otras marcas, las de Spoolman.
- **Guardar calibración:** con un perfil «Spoolman · …» elegido y calibrado (ratio de flujo, pressure advance,
  velocidad volumétrica máxima), el botón lo guarda en Spoolman, en el filamento (campo «Ajustes de Orca»), aparte
  para cada perfil de impresora. La próxima vez que crees los perfiles ya vienen con esos valores.

## Recetas (atajos)

Vienen cuatro: "PLA 0.4 estándar", "PLA 0.4 rápido", "PLA 0.4 con soportes" y "PETG 0.4 resistente". Se pueden
cambiar en `config.json`. Cada receta indica los perfiles por su nombre en el fork (o la ruta a un `.json` de perfil de
usuario exportado):

| Campo | Qué es |
|---|---|
| `name` | Nombre que ves en el móvil |
| `folder` | Subcarpeta de la carpeta vigilada |
| `printer`, `process`, `filament` | Perfiles de impresora, proceso y filamento |
| `slot` | Ranura del ACE (1–8) que usar siempre, para piezas de un color |
| `color` | Color preferido (`#RRGGBB`): elige la ranura del material con el color más parecido |
| `sparse_infill_density`, `enable_support`, `support_type`, `brim_type` | Cambios sobre el perfil de proceso |
| `scale`, `orient` | Escala (1 = 100 %) y orientación automática |
| `timelapse` | `true` para grabar timelapse |
| `auto_leveling` | `true` para nivelar la cama antes de imprimir (en la raíz de `config.json` vale para todo) |
| `vibration_compensation`, `flow_calibration` | `true` para compensar la resonancia o calibrar el flujo antes de imprimir |

Sin `slot` ni `color`, cada filamento va a una ranura cargada con el mismo material. Si no hay ninguna, el trabajo
falla y dice qué ranuras hay cargadas.

## Sin el programa: con Python y la línea de comandos

Para Linux, Mac o si prefieres no usar el .exe. Solo necesita Python 3.9 o superior, sin librerías extra.

1. Copia `config.example.json` a `config.json` en esta carpeta.
2. Pon tu token en `anycubic_token`: es el valor del campo *API key* de la impresora física en el fork, tras
   "Log in to Anycubic". Si tienes varias impresoras en la cuenta, pon en `printer` su nombre de la app.
3. Pon una contraseña en `web.password`. Si OrcaSlicer no está en `C:\Program Files\OrcaSlicer`, indica `orca_path`.
4. Comprueba que todo está bien: `python k4server.py --check`
5. Arranca el servidor: `python k4server.py`, y abre en el móvil `http://IP-del-PC:8765` (la IP sale con `ipconfig`).

Un solo modelo, sin servidor: `python k4server.py modelo.stl -r "PLA 0.4 estándar" --print`

El programa de Windows es `k4gui.py` con esto mismo por debajo; también se puede abrir con `python k4gui.py`
(el QR y el icono junto al reloj necesitan `pip install qrcode pillow pystray`).

## Si algo falla

Solo debe haber **un Kobra 4 Server abierto**. Al abrir una versión nueva, el programa busca otras copias abiertas
(aunque estén ocultas junto al reloj) y las cierra solo, sin preguntar; si no, el móvil podría seguir viendo la
versión antigua.
"Arrancar con Windows" pasa a abrir siempre la última copia que hayas abierto.

La página muestra el motivo del error. Si dice "Sin respuesta del PC", comprueba que Kobra 4 Server está abierto (por
ejemplo, tras reiniciarlo). Los errores inesperados salen en *Actividad* y se guardan con todos los detalles en
`%LOCALAPPDATA%\Kobra4Server\trabajo\errores.log`, que es lo que hay que mirar para arreglarlos.

## Seguridad

- La contraseña protege la página; elígela tú si la vas a usar fuera de casa.
- `config.json` guarda tu token de Anycubic (y, si los pones, el de Home Assistant y la clave de Thingiverse): no lo
  compartas ni lo subas a GitHub (ya está en `.gitignore`). El token de Home Assistant da acceso a toda tu casa:
  si dejas de usarlo, bórralo en tu perfil de HA.
- El fork del PC entra con la clave de `orca_bridge.json`, que cambia cada vez que se abre el servidor y solo vale
  desde el mismo PC (y solo para las bobinas, no para el resto de la página).
- Los botones *Pausar* / *Ignorar* del aviso de fallo llevan una clave de un solo aviso, que solo sirve para eso.
- Antes de imprimir, el servidor comprueba que la impresora está conectada y libre, pero no puede saber si la cama
  está vacía.

## Limitaciones

- Las piezas se colocan siempre automáticamente: no se respeta la colocación del 3MF original.
- El multicolor automático solo funciona con proyectos 3MF de OrcaSlicer o Bambu Studio; el resto se imprime con un
  filamento.
- La nube tarda unos segundos en leer cada archivo; el servidor reintenta solo.
- No está confirmado que un archivo subido sin imprimir aparezca en la app de Anycubic para lanzarlo; si no aparece,
  usa "Laminar y ver" y luego *Imprimir*.

## Cómo está hecho

- `anycubic_cloud.py`: puerto en Python del cliente de Anycubic Cloud del fork (`src/slic3r/Utils/AnycubicCloud.cpp`),
  con el mismo protocolo, la misma firma y el mismo bloque de estadísticas.
- `slicing.py`: lamina con la línea de comandos del fork (con su cabecera del ACE) y lista sus perfiles de la Kobra 4.
- `gen_settings_schema.py`: genera `settings_schema.json` (todos los ajustes, en español) a partir de
  `PrintConfig.cpp`, `Tab.cpp` y la traducción de OrcaSlicer.
- `k4server.py`: los trabajos, la página del móvil y la carpeta vigilada (la versión está en `VERSION`).
- `gcode_check.py`: la revisión del G-code antes de imprimir (caudal, perímetro externo, vuelco y costura) con los
  ajustes que lo arreglan y tus bandas de VFA.
- `overhangs.py`: lee la malla del modelo (STL, OBJ, 3MF) y mide los voladizos sin apoyo, para el aviso de soportes.
- `motion.py`: simula la velocidad real de cada movimiento como Klipper (esquinas, aceleración, frenado a tiempo).
  Sigue el planteamiento de [pyGCodeDecode](https://github.com/FAST-LB/pyGCodeDecode), reescrito sin librerías.
- `preview.py`: dibuja la imagen del modelo a partir del G-code y la mete como miniatura.
- `library.py`: las impresiones guardadas para reimprimir, los precios del filamento y el gasto de cada mes.
- `homeassist.py`: Spoolman (stock, lista de la compra, gasto por bobina) en su dirección o en este PC
  (`find_local`) y, aparte, los sensores de la impresora en Home Assistant (`ha_url`, `ha_token`).
- `../spoolman_installer/`: `Spoolman-Setup.exe` (Inno Setup) con Python embebido, la release de Spoolman y
  `spoolman_launcher.pyw`; lo compila `kobra4_spoolman_installer.yml`.
- `winhttp.py`: HTTPS y WebSocket con el SSL de Windows (WinHTTP por ctypes), de respaldo cuando falla el de Python.
- `local_camera.py`: la cámara local (Dafang-Hacks): certificado fijado, contraseña cifrada y lista cerrada de órdenes.
- `live_video.py`: el vídeo de la cámara local con [go2rtc](https://github.com/AlexxIT/go2rtc) (MIT, de AlexxIT), en una
  versión fija y con su huella comprobada. No recodifica, solo escucha en este PC y se cierra cuando nadie mira.
- `failwatch.py`: la vigilancia de fallos con las fotos de la cámara (sin librerías: la página de la cámara manda una
  copia pequeña en gris).
- `nfc_spools.py`: alta en Spoolman de una bobina leída por NFC en la app (`AceTag.java` lee la etiqueta).
- `ace_watch.py`: humedad del ACE frente al material cargado y enlace solo de las bobinas de Spoolman al cargarlas.
- `orca_bridge.py`: el puente con el fork del PC (archivo `orca_bridge.json`, rutas `/api/orca/check` y
  `/api/orca/sent`, enlace `/orca`). En el fork, `src/slic3r/Utils/Kobra4Bridge.cpp` y el diálogo de imprimir.
- `model_links.py`: enlaces de Printables (su API pública) y Thingiverse (su API, con tu clave) a los archivos.
- `upstream_watch.py` + `.github/workflows/kobra4_upstream_watch.yml`: cada lunes mira OrcaSlicer, el fork de
  JeyciHouses1986 y la PR 17532, y apunta las novedades en el issue "Vigilancia del fork" (con los issues
  desactivados, en el resumen de la ejecución y en ntfy).
- `viewer.py`: el visor 3D de la página (WebGL, sin librerías), que lee STL, OBJ, 3MF y ZIP en el propio móvil.
- `k4gui.py` y `autodetect.py`: el programa de Windows. El workflow `kobra4_server_exe.yml` lo compila en
  `Kobra4Server.exe` con PyInstaller cada vez que cambia esta carpeta.
- `../kobra4_android`: la app de Android (Java, sin librerías). Usa la página del servidor, `/api/pending` para
  "Compartir", `/api/events` para los avisos, `/api/printer` para el progreso y el puerto UDP 8764 para encontrar el
  PC. El workflow `kobra4_android_apk.yml` la compila en `Kobra4.apk`, firmada con la clave del
  secreto `KOBRA4_KEYSTORE` de GitHub (nunca está en el repositorio).
- Tests: `python test_k4server.py`

### Aviso de licencia de pyGCodeDecode

`motion.py` se basa en el planteamiento de pyGCodeDecode, que se distribuye con esta licencia:

```
MIT License

Copyright (c) 2024 FAST-LB at KIT

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```
