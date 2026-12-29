# Efectos: si cambias esto, abre estas fichas

Solo un índice: el detalle está en «Si cambias esto» de cada ficha.

## Contratos que cruzan lenguajes (el compilador no avisa)

| Cambias | Abre |
|---|---|
| El protocolo de Anycubic Cloud | [C++](../objects/kobra4-orca/nube-anycubic-cpp.md), [Python](../objects/kobra4-servidor/cliente-nube-python.md), [Java](../objects/kobra4-android/modo-sin-pc.md) |
| Una ruta o un campo de `/api/*` | [API](../objects/kobra4-servidor/api-http.md), [página](../objects/kobra4-servidor/pagina-movil.md), [app](../objects/kobra4-android/app-android.md), [widget](../objects/kobra4-android/servicio-y-widget.md) |
| `/api/orca/*` u `orca_bridge.json` | [servidor](../objects/kobra4-servidor/puente-servidor.md), [Orca](../objects/kobra4-orca/puente-orca-cpp.md), [plugin](../objects/kobra4-orca/plugin-orca.md) |
| La tabla de secado | [ACE](../objects/kobra4-servidor/ace-y-humedad.md), [sin PC](../objects/kobra4-android/modo-sin-pc.md) |
| Colores Anycubic o alta NFC | [servidor](../objects/kobra4-servidor/alta-nfc.md), [app](../objects/kobra4-android/spoolman-android.md) |
| Cómo se escriben `PrintConfig.cpp` o `Tab.cpp` | [esquema del móvil](../objects/kobra4-servidor/esquema-ajustes.md) |
| Opciones o códigos de error de la línea de comandos | [CLI](../objects/nucleo/linea-de-comandos.md), [laminado del servidor](../objects/kobra4-servidor/laminado-cli.md) |
| Etiquetas y cabecera del G-code | [exportar](../objects/nucleo/exportar-gcode.md), [lectura](../objects/nucleo/procesador-gcode.md), [cabecera ACE](../objects/kobra4-orca/cabecera-ace.md), [revisión](../objects/kobra4-servidor/revision-gcode.md) |
| Textos en inglés de la interfaz | [traducciones](../objects/plataforma/localizacion.md), [esquema del móvil](../objects/kobra4-servidor/esquema-ajustes.md) |

## Dentro de Orca

| Cambias | Abre |
|---|---|
| Un ajuste de impresión | [añadir un ajuste](../processes/anadir-un-ajuste.md) |
| Pasos de `Print` | [impresión](../objects/nucleo/impresion.md), [plugins](../objects/gui/sistema-plugins.md) |
| Un miembro de `Model` | [modelo](../objects/nucleo/modelo.md), [3MF](../objects/nucleo/proyecto-3mf.md), [deshacer](../objects/gui/deshacer.md) |
| `MoonrakerPrinterAgent` o `IPrinterAgent` | [agentes](../objects/gui/agentes-impresora.md), [agente Anycubic](../objects/kobra4-orca/agente-anycubic.md) |
| El diálogo de imprimir | [diálogo](../objects/kobra4-orca/dialogo-imprimir.md), [imprimir desde Orca](../processes/imprimir-desde-orca.md) |
| Un perfil de la Kobra 4 | [perfiles Kobra 4](../objects/kobra4-orca/perfiles-kobra4.md), [actualizador](../objects/gui/actualizador-perfiles.md) |
| Un workflow, o empujar a `main` | [entregas](../objects/plataforma/ci-kobra4.md), [entregar versión](../processes/entregar-version-kobra4.md) |

## Lo de fuera que apunta aquí

Copias que no se actualizan con el código:

- Orca, .exe y APK ya instalados: hablan con versiones distintas del servidor.
- `orca_bridge.json` en `%LOCALAPPDATA%\Kobra4Server`, y `config.json` en `%APPDATA%\Kobra4Server`.
- La copia suelta de `tools/kobra4_server/CLAUDE.md` y del README en el PC del dueño.
- La wiki del usuario y la incidencia «Vigilancia del fork» en GitHub (o el artefacto `kobra4-watch-state` si los issues están desactivados).
