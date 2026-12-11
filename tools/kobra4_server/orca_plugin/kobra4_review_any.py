# /// script
# requires-python = ">=3.12"
#
# [tool.orcaslicer.plugin]
# name = "Kobra 4 - Revisión del G-code"
# description = "Revisa cada laminado con Kobra4Server (caudal, bandas VFA, vuelco, costura, material) y aplica los arreglos."
# author = "chema6785"
# version = "1.0.0"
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

_state = {"result": None, "gcode": "", "last": ("", 0.0, 0.0), "capability": None}


def _bridge():
    with open(BRIDGE, encoding="utf-8") as f:
        data = json.load(f)
    return int(data["port"]), str(data["token"])


def ask_server(gcode: str) -> dict:
    """The server's review of `gcode`, or {"ok": False, "error": ...}."""
    try:
        port, token = _bridge()
    except (OSError, ValueError, KeyError):
        return {"ok": False, "error": "Kobra4Server no está abierto: ábrelo para revisar el G-code."}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/orca/review", method="POST",
                                     data=json.dumps({"gcode": gcode}).encode(),
                                     headers={"Content-Type": "application/json", "X-Kobra4-Token": token})
    try:
        with urllib.request.urlopen(request, timeout=120) as answer:
            return json.loads(answer.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001 - a review never blocks slicing
        return {"ok": False, "error": f"Kobra4Server no contesta ({e})."}


def summary(result: dict) -> str:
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
  orca.onMessage(function (m) { if (m && m.command === "review") render(m); });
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
            self.panel.post({"command": "review", "result": result, "status": status or summary(result)})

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
        _state["last"] = stamp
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
            slots = range(1, len(bundle.current_filament_preset_names()) + 1)
            seen = set()
            for slot, name in zip(slots, bundle.current_filament_preset_names()):
                if name in seen:  # one transaction edits the shared preset of every slot using it
                    continue
                seen.add(name)
                try:
                    transaction = orca.host.preset.filament.begin_update(slot)
                    for key, value in filament.items():
                        transaction.set(key, value)
                    transaction.commit()
                    done += [k for k in filament if k not in done]
                except Exception as e:  # noqa: BLE001
                    failed.append(f"filamento {slot} ({e})")
        text = (f"Cambiados {len(done)} ajustes ({', '.join(done)}). Vuelve a laminar." if done else "") + \
               (f" No se pudo: {'; '.join(failed)}." if failed else "") + \
               (f" Sin sitio en Orca: {', '.join(unknown)}." if unknown else "")
        self.post(text.strip() or "Nada que cambiar.")


@orca.plugin
class Kobra4ReviewPlugin(orca.base):
    def register_capabilities(self):
        try:
            orca.request_permissions(fs_read=[BRIDGE], network=["http://127.0.0.1"], threading=True)
        except Exception:  # noqa: BLE001 - older hosts: asked at run time instead
            pass
        orca.register_capability(Kobra4Review)
