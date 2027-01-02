# /// script
# requires-python = ">=3.12"
#
# [tool.orcaslicer.plugin]
# name = "Kobra 4 - Revisión del G-code"
# description = "Revisa cada laminado con Kobra4Server (caudal, bandas VFA, vuelco, costura, material), aplica los arreglos y crea perfiles de filamento desde Spoolman con su calibración."
# author = "chema6785"
# version = "1.1.2"
# ///
"""Kobra 4 G-code review inside OrcaSlicer.

After every slice (LifecycleEvent.GCodeExportFinished, whose ctx.msg is the G-code path) the G-code is sent to the
running Kobra4Server through the local bridge (orca_bridge.json in %LOCALAPPDATA%\\Kobra4Server: port + token, header
X-Kobra4-Token, POST /api/orca/review). Its findings come back as an Orca notification; "Ver revisión" (or running the
plugin from the Plugins menu) opens a docked panel with every check and an "Aplicar arreglos" button that writes the
suggested settings into the edited process/filament presets (unsaved, like editing them by hand), to slice again.

The review itself lives in the server (gcode_check.py), so the plugin needs no copy of it; with the server closed the
notification says so.
"""
import json
import os
import threading
import time
import urllib.request

import orca

BRIDGE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.cache"), "Kobra4Server",
                      "orca_bridge.json")
TITLE = "Kobra 4 - Revisión"

_state = {"result": None, "gcode": "", "last": ("", 0.0, 0.0), "capability": None,
          "stale": False}  # stale: a fix was applied after the reviewed G-code was sliced
STALE = "Este G-code es de antes del arreglo: vuelve a laminar para ver el cambio."


def _bridge():
    with open(BRIDGE, encoding="utf-8") as f:
        data = json.load(f)
    return int(data["port"]), str(data["token"])


def ask(route: str, body: dict, timeout: float = 120) -> dict:
    """POSTs `body` to the server's /api/orca/<route>; its answer, or {"ok": False, "error": ...}."""
    try:
        port, token = _bridge()
    except (OSError, ValueError, KeyError):
        return {"ok": False, "error": "Kobra4Server no está abierto: ábrelo y vuelve a probar."}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/orca/{route}", method="POST",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Kobra4-Token": token})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return json.loads(answer.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001 - never blocks slicing
        return {"ok": False, "error": f"Kobra4Server no contesta ({e})."}


def ask_server(gcode: str) -> dict:
    """The server's review of `gcode`, or {"ok": False, "error": ...}."""
    return ask("review", {"gcode": gcode})


# ---- Filament presets from Spoolman (a local preset bundle) ----

BUNDLE_ID = "kobra4_spoolman"
PREFIX = "Spoolman · "
CAL_KEYS = ("filament_flow_ratio", "pressure_advance", "enable_pressure_advance", "filament_max_volumetric_speed")
NOTE = "spoolman_filament="
PRESET_VERSION = "2.6.0.0"  # Orca refuses a user preset without a version it can parse


def orca_data_dir() -> str:
    """Orca's data folder: the plugin is installed below its orca_plugins folder."""
    path = os.path.dirname(os.path.abspath(__file__))
    while True:
        parent = os.path.dirname(path)
        if os.path.basename(path) == "orca_plugins":
            return parent
        if parent == path:
            return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "OrcaSlicer")
        path = parent


def preset_folder(data_dir: str) -> str:
    """The active user's preset folder name (OrcaSlicer.conf "preset_folder"; "default" when not logged in)."""
    try:
        with open(os.path.join(data_dir, "OrcaSlicer.conf"), encoding="utf-8") as f:
            conf, _ = json.JSONDecoder().raw_decode(f.read())  # a checksum line follows the JSON
        folder = str((conf.get("app") or {}).get("preset_folder") or "")
    except (OSError, ValueError):
        folder = ""
    return folder if folder and os.path.basename(folder) == folder else "default"


def bundle_dir(data_dir: str) -> str:
    return os.path.join(data_dir, "user", preset_folder(data_dir), "_local", BUNDLE_ID)


def safe_name(text: str) -> str:
    return "".join("-" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in text).strip(" .")[:120]


def base_candidates(material: str, nozzle: str) -> list:
    """System presets a Spoolman filament can inherit from, best first."""
    material = (material or "PLA").strip()
    names = ["TPU for ACE"] if material.upper().startswith("TPU") else []
    names += [material, material.split()[0], material.split()[0].rstrip("+")]
    out = []
    for vendor in ("Anycubic", "Generic"):
        for name in names:
            candidate = f"{vendor} {name} @Anycubic Kobra 4 {nozzle} nozzle"
            if candidate not in out:
                out.append(candidate)
    return out


def preset_json(entry: dict, base: str) -> dict:
    """The JSON of an Orca user filament preset for a Spoolman filament (filament options are lists of strings)."""
    name = PREFIX + " ".join(x for x in (entry.get("vendor"), entry.get("name")) if x)
    data = {"from": "User", "inherits": base, "name": name, "version": PRESET_VERSION, "filament_settings_id": [name],
            "filament_colour": [entry.get("color") or "#FFFFFF"],
            "filament_notes": [f"{NOTE}{entry['filament_id']} (Kobra4Server: creado desde Spoolman)"]}
    if entry.get("vendor"):
        data["filament_vendor"] = [entry["vendor"]]
    nozzle = entry.get("nozzle")
    if nozzle and 150 <= nozzle <= 350:
        data["nozzle_temperature"] = data["nozzle_temperature_initial_layer"] = [str(int(nozzle))]
    bed = entry.get("bed")
    if bed and 0 < bed <= 120:
        for key in ("textured_plate_temp", "textured_plate_temp_initial_layer", "hot_plate_temp",
                    "hot_plate_temp_initial_layer"):
            data[key] = [str(int(bed))]
    if entry.get("cost_kg"):
        data["filament_cost"] = [f"{float(entry['cost_kg']):g}"]
    if entry.get("density") and 0.5 < entry["density"] < 3:
        data["filament_density"] = [f"{float(entry['density']):g}"]
    for key, value in (entry.get("calibration") or {}).items():
        if key in CAL_KEYS and str(value).strip():
            data[key] = [str(value)]
    return data


def write_bundle(directory: str, presets: list):
    """Writes the local bundle (metadata + one filament JSON per preset), replacing the presets it had."""
    filament_dir = os.path.join(directory, "filament")
    os.makedirs(filament_dir, exist_ok=True)
    keep = set()
    for data in presets:
        file_name = safe_name(data["name"]) + ".json"
        keep.add(file_name)
        with open(os.path.join(filament_dir, file_name), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    for old in os.listdir(filament_dir):
        if old.endswith((".json", ".info")) and os.path.splitext(old)[0] + ".json" not in keep:
            os.remove(os.path.join(filament_dir, old))
    with open(os.path.join(directory, "bundle_metadata.json"), "w", encoding="utf-8") as f:
        json.dump({"id": BUNDLE_ID, "name": "Bobinas de Spoolman (Kobra 4)", "version": "1",
                   "author": "Kobra4Server", "description": "Un perfil por filamento de Spoolman con bobinas.",
                   "updated_time": int(time.time())}, f, ensure_ascii=False, indent=4)


def filament_id_of(notes: str):
    """The Spoolman filament id written in a generated preset's notes, or None."""
    start = str(notes or "").find(NOTE)
    if start < 0:
        return None
    digits = ""
    for c in str(notes)[start + len(NOTE):]:
        if not c.isdigit():
            break
        digits += c
    return int(digits) if digits else None


def summary(result: dict) -> str:
    if not result:
        return "Lamina para revisar."
    if not result.get("ok"):
        return result.get("error") or "No se pudo revisar."
    warns = [c["title"] for c in result.get("checks") or [] if c.get("level") == "warn"]
    if not warns:
        return "Revisión Kobra 4: todo bien."
    return f"Revisión Kobra 4: {len(warns)} aviso(s): " + "; ".join(warns)


def split_fix(fix: dict, process_keys, filament_keys) -> tuple:
    """The fix settings split by the preset they belong to: ({process}, {filament}, [unknown keys])."""
    process, filament, unknown = {}, {}, []
    for key, value in (fix or {}).items():
        if key in process_keys:
            process[key] = str(value)
        elif key in filament_keys:
            filament[key] = str(value)
        else:
            unknown.append(key)
    return process, filament, unknown


def fix_slots(names, used) -> list:
    """The slots (1-based) whose filament preset a fix edits: one per preset among the slots the piece uses. Editing the
    others would switch presets for nothing, and Orca asks about the unsaved change each time. A server that does not
    tell the used slots (before v43) leaves them all."""
    wanted = {slot for slot in used or [] if 1 <= slot <= len(names)} or set(range(1, len(names) + 1))
    slots, seen = [], set()
    for slot, name in enumerate(names, 1):
        if slot in wanted and name not in seen:  # one transaction edits the shared preset of every slot using it
            seen.add(name)
            slots.append(slot)
    return slots


PAGE = """
<style>
  body { margin: 0; padding: 12px; font-size: 13px; }
  h3 { margin: 0 0 8px; font-size: 14px; }
  .c { border-left: 4px solid var(--orca-border); padding: 4px 8px; margin: 0 0 8px; }
  .warn { border-color: #e67e22; }
  .ok { border-color: #009688; }
  .info { border-color: #7f8c8d; }
  .t { font-weight: 600; }
  .d { color: var(--orca-muted); font-size: 12px; white-space: pre-wrap; }
  .actions { display: flex; gap: 6px; margin: 8px 0 12px; }
  #status { color: var(--orca-muted); font-size: 12px; }
</style>
<h3>Revisión del G-code (Kobra 4)</h3>
<div class="actions">
  <button type="button" id="fix">Aplicar arreglos</button>
  <button type="button" id="again">Revisar otra vez</button>
</div>
<p id="status">Lamina para revisar.</p>
<div id="list"></div>
<h3 style="margin-top:16px">Bobinas de Spoolman</h3>
<div class="actions">
  <button type="button" id="presets">Crear perfiles de mis bobinas</button>
  <button type="button" id="calib">Guardar calibración</button>
</div>
<p id="spool_status" class="d">Un perfil «Spoolman · …» por filamento con bobinas: color, temperaturas, precio y la calibración guardada. «Guardar calibración» manda a Spoolman el flujo, el pressure advance y la velocidad volumétrica máxima del perfil de filamento que estás editando.</p>
<script>
(function () {
  function esc(v) { var s = document.createElement("span"); s.textContent = v == null ? "" : String(v); return s.innerHTML; }
  function render(m) {
    var r = m.result || {};
    document.getElementById("fix").disabled = !(r.fix && Object.keys(r.fix).length);
    document.getElementById("status").textContent = m.status || "";
    document.getElementById("list").innerHTML = (r.checks || []).map(function (c) {
      return '<div class="c ' + esc(c.level) + '"><div class="t">' + esc(c.title) + '</div><div class="d">' +
             esc(c.detail) + (c.fix_label ? "<br>Arreglo: " + esc(c.fix_label) : "") + "</div></div>";
    }).join("");
  }
  orca.onMessage(function (m) {
    if (m && m.command === "review") render(m);
    if (m && m.command === "spools") document.getElementById("spool_status").textContent = m.status || "";
  });
  document.getElementById("presets").addEventListener("click", function () { orca.postMessage({ command: "presets" }); });
  document.getElementById("calib").addEventListener("click", function () { orca.postMessage({ command: "calib" }); });
  document.getElementById("fix").addEventListener("click", function () { orca.postMessage({ command: "fix" }); });
  document.getElementById("again").addEventListener("click", function () { orca.postMessage({ command: "again" }); });
  orca.postMessage({ command: "show" });
})();
</script>
"""


class Kobra4Review(orca.script.ScriptPluginCapabilityBase):
    panel = None

    def get_name(self):
        return TITLE

    def on_load(self):
        _state["capability"] = self

    # Run from the Plugins menu: open the panel with the last review.
    def execute(self):
        self.open_panel()
        return orca.ExecutionResult.success("Panel de revisión abierto.")

    def open_panel(self):
        if self.panel is not None and self.panel.is_open():
            self.panel.show()
            self.post()
            return
        self.panel = orca.host.ui.create_dock_panel(html=PAGE, title=TITLE, width=340, height=520,
                                                    on_message=self.on_message, on_close=self.on_close, dock="right")

    def post(self, status=None):
        if self.panel is not None and self.panel.is_open():
            result = _state["result"] or {}
            self.panel.post({"command": "review", "result": result, "status": status or self.status(result)})

    @staticmethod
    def status(result):
        return STALE + " " + summary(result) if _state["stale"] else summary(result)

    def on_message(self, message):
        command = (message or {}).get("command")
        if command == "show":
            self.post()
        elif command == "again" and _state["gcode"]:
            self.post("Revisando…")
            threading.Thread(target=self.review, args=(_state["gcode"], False), daemon=True).start()
        elif command == "fix":
            self.post("Aplicando arreglos…")
            threading.Thread(target=self.apply_fix, daemon=True).start()
        elif command == "presets":
            self.spool_status("Pidiendo las bobinas a Kobra4Server…")
            threading.Thread(target=self.make_presets, daemon=True).start()
        elif command == "calib":
            self.spool_status("Guardando la calibración en Spoolman…")
            threading.Thread(target=self.save_calibration, daemon=True).start()

    def spool_status(self, text):
        if self.panel is not None and self.panel.is_open():
            self.panel.post({"command": "spools", "status": text})

    @staticmethod
    def printer_name(bundle):
        return bundle.printers.get_edited_preset().name

    def make_presets(self):
        """A filament preset for each Spoolman filament with spools, in the local bundle kobra4_spoolman."""
        try:
            bundle = orca.host.preset_bundle()
            printer = self.printer_name(bundle)
            nozzle = (bundle.full_config_value("nozzle_diameter") or "0.4").split(",")[0].strip()
            answer = ask("spools", {"printer": printer})
            if not answer.get("ok"):
                return self.spool_status(answer.get("error") or "No se pudieron leer las bobinas.")
            presets, skipped = [], []
            for entry in answer.get("filaments") or []:
                base = next((b for b in base_candidates(entry.get("material"), nozzle)
                             if bundle.filaments.find_preset(b) is not None), None)
                if base is None:
                    skipped.append(entry.get("name") or str(entry.get("filament_id")))
                    continue
                presets.append(preset_json(entry, base))
            if not presets:
                return self.spool_status("No hay bobinas en Spoolman con un material que conozca la Kobra 4.")
            write_bundle(bundle_dir(orca_data_dir()), presets)
            orca.host.preset.bundles.reload_local(BUNDLE_ID)
            self.spool_status(f"Creados {len(presets)} perfiles «{PREFIX}…»: están en la lista de filamentos."
                              + (f" Sin perfil base: {', '.join(skipped)}." if skipped else ""))
        except Exception as e:  # noqa: BLE001
            self.spool_status(f"No se pudieron crear los perfiles: {e}")

    def save_calibration(self):
        """Sends the edited filament preset's calibration to its Spoolman filament, for this printer preset."""
        try:
            bundle = orca.host.preset_bundle()
            preset = bundle.filaments.get_edited_preset()
            filament_id = filament_id_of(preset.config_value("filament_notes"))
            if filament_id is None:
                return self.spool_status("Elige en el filamento un perfil «Spoolman · …» (créalos con el botón de "
                                         "al lado), calibra y luego guarda.")
            values = {}
            for key in CAL_KEYS:
                try:
                    value = str(preset.config_value(key) or "").split(",")[0].strip().strip('"')
                except Exception:  # noqa: BLE001 - a key this Orca does not have
                    continue
                if value:
                    values[key] = value
            answer = ask("calibration", {"filament_id": filament_id, "printer": self.printer_name(bundle),
                                         "values": values})
            self.spool_status("Calibración guardada en Spoolman: " + ", ".join(answer.get("saved") or [])
                              if answer.get("ok") else answer.get("error") or "No se pudo guardar.")
        except Exception as e:  # noqa: BLE001
            self.spool_status(f"No se pudo guardar la calibración: {e}")

    def on_close(self):
        self.panel = None

    def on_lifecycle_event(self, event, ctx):
        if event != orca.LifecycleEvent.GCodeExportFinished or ctx.code != orca.LifecycleEvtCode.Ok:
            return
        path = (ctx.msg or "").strip()
        if not path.lower().endswith(".gcode"):
            return
        try:
            stamp = (path, os.path.getsize(path), os.path.getmtime(path))
        except OSError:
            return
        if stamp == _state["last"]:  # the same file exported again (export, then send)
            return
        _state["last"], _state["stale"] = stamp, False
        threading.Thread(target=self.review, args=(path, True), daemon=True).start()

    def review(self, path, notify):
        result = ask_server(path)
        _state["result"], _state["gcode"] = result, path
        self.post()
        if not notify:
            return
        ui = orca.host.ui
        level = ui.NotificationLevel.WarningNotificationLevel if result.get("warns") or not result.get("ok") \
            else ui.NotificationLevel.RegularNotificationLevel
        try:
            ui.push_notification(level, summary(result), "Ver revisión" if result.get("ok") else "",
                                 self.open_from_notification if result.get("ok") else None)
        except Exception:  # noqa: BLE001
            pass

    def open_from_notification(self):
        try:
            self.open_panel()
        except Exception:  # noqa: BLE001 - no panel from here: show the text
            orca.host.ui.message(summary(_state["result"] or {}), TITLE, "ok", "warning")
        return True

    def apply_fix(self):
        """Writes the suggested settings into the edited presets (not saved), then asks to slice again."""
        fix = (_state["result"] or {}).get("fix") or {}
        if not fix:
            return self.post("No hay arreglos que aplicar.")
        bundle = orca.host.preset_bundle()
        process_keys = set(bundle.prints.get_edited_preset().config_keys())
        filament_keys = set(bundle.filaments.get_edited_preset().config_keys())
        process, filament, unknown = split_fix(fix, process_keys, filament_keys)
        done, failed = [], []
        if process:
            try:
                transaction = orca.host.preset.process.begin_update()
                for key, value in process.items():
                    transaction.set(key, value)
                transaction.commit()
                done += list(process)
            except Exception as e:  # noqa: BLE001
                failed.append(f"proceso ({e})")
        if filament:
            used = (_state["result"] or {}).get("slots")
            for slot in fix_slots(list(bundle.current_filament_preset_names()), used):
                try:
                    transaction = orca.host.preset.filament.begin_update(slot)
                    for key, value in filament.items():
                        transaction.set(key, value)
                    transaction.commit()
                    done += [k for k in filament if k not in done]
                except Exception as e:  # noqa: BLE001
                    failed.append(f"filamento {slot} ({e})")
        _state["stale"] = _state["stale"] or bool(done)
        text = (f"Cambiados {len(done)} ajustes ({', '.join(done)}). Vuelve a laminar." if done else "") + \
               (f" No se pudo: {'; '.join(failed)}." if failed else "") + \
               (f" Sin sitio en Orca: {', '.join(unknown)}." if unknown else "")
        self.post(text.strip() or "Nada que cambiar.")


@orca.plugin
class Kobra4ReviewPlugin(orca.base):
    def register_capabilities(self):
        try:
            data_dir = orca_data_dir()
            user = os.path.join(data_dir, "user", preset_folder(data_dir))
            mine = bundle_dir(data_dir)
            orca.request_permissions(fs_read=[BRIDGE, os.path.join(data_dir, "OrcaSlicer.conf")],
                                     fs_readwrite=[mine + "/*"], fs_create=[user + "/*"], fs_delete=[mine + "/*"],
                                     network=["http://127.0.0.1"], threading=True)
        except Exception:  # noqa: BLE001 - older hosts: asked at run time instead
            pass
        orca.register_capability(Kobra4Review)
