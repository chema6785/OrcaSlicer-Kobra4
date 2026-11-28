#!/usr/bin/env python3
"""Kobra 4 server mode: send models from a phone and have them sliced and sent to the printer.

Runs on the computer where the fork is installed. Models arrive through a small web page (open it on the phone) or
through a watched folder (e.g. synced with Google Drive). Each one is sliced with the fork's command line using a
"recipe" (printer, process and filament presets), uploaded to Anycubic Cloud and either printed straight away or left
in the cloud. Only the Python standard library is needed.

    python k4server.py                 # web page + watched folder, as config.json says
    python k4server.py --check         # checks the token and lists the printers and ACE slots
    python k4server.py modelo.stl -r "PLA 0.4 estándar" --print   # one model, from the command line
"""

from __future__ import annotations

import argparse
import base64
import hmac
import html
import json
import os
import queue
import shutil
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anycubic_cloud as ac  # noqa: E402
import slicing  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_EXTENSIONS = (".stl", ".3mf", ".obj", ".step", ".stp")
MAX_UPLOAD = 300 * 1024 * 1024


# ---- Configuration ----

def normalize_config(cfg: dict, work_dir: str = "") -> dict:
    """Fills in the defaults. Raises ValueError when something essential is missing."""
    orca = cfg.get("orca_path") or r"C:\Program Files\OrcaSlicer\orca-slicer.exe"
    cfg["orca_path"] = orca
    if not cfg.get("profiles_dir"):
        cfg["profiles_dir"] = os.path.join(os.path.dirname(orca), "resources", "profiles", "Anycubic")
    cfg.setdefault("work_dir", work_dir or os.path.join(HERE, "trabajo"))
    cfg.setdefault("web", {})
    cfg["web"].setdefault("port", 8765)
    cfg.setdefault("watch", {})
    cfg["watch"].setdefault("mode", "upload")
    if not cfg.get("recipes"):
        raise ValueError("La configuración no tiene ninguna receta en \"recipes\".")
    return cfg


def load_config(path: str) -> dict:
    if not os.path.isfile(path):
        sys.exit(f"Falta {path}. Copia config.example.json a config.json y rellénalo.")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    try:
        return normalize_config(cfg)
    except ValueError as e:
        sys.exit(str(e))


def find_recipe(cfg: dict, name: str) -> dict:
    for recipe in cfg["recipes"]:
        if name in (recipe.get("name"), recipe.get("folder")):
            return recipe
    raise ValueError(f"No hay ninguna receta llamada «{name}»")


# ---- Jobs ----

class Jobs:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.cloud = ac.Client(cfg.get("anycubic_token", ""))
        self.queue: queue.Queue = queue.Queue()
        self.history: list = []
        self.lock = threading.Lock()
        threading.Thread(target=self._worker, daemon=True).start()

    def add(self, model_path: str, recipe_name: str, print_now: bool, source: str) -> dict:
        job = {"id": f"{time.time():.3f}", "file": os.path.basename(model_path), "recipe": recipe_name,
               "print": print_now, "source": source, "state": "En cola", "detail": "",
               "time": datetime.now().strftime("%H:%M")}
        with self.lock:
            self.history.insert(0, job)
            del self.history[30:]
        self.queue.put((job, model_path))
        return job

    def _set(self, job, state, detail=""):
        with self.lock:
            job["state"], job["detail"] = state, detail

    def _worker(self):
        while True:
            job, model = self.queue.get()
            try:
                self.process(job, model)
            except Exception as e:  # keep the worker alive whatever happens
                self._set(job, "Error", str(e))
                notify(self.cfg, f"❌ {job['file']}: {e}")
                if not isinstance(e, (ac.CloudError, slicing.SliceError, ValueError)):
                    traceback.print_exc()
                move_done(self.cfg, model, ok=False)

    def process(self, job, model):
        cfg = self.cfg
        recipe = find_recipe(cfg, job["recipe"])

        printer = None
        if job["print"]:
            self._set(job, "Comprobando impresora")
            printer = resolve_printer(self.cloud, cfg)
            if not printer.online:
                raise ac.CloudError(f"La impresora «{printer.name}» no está conectada")
            if printer.busy:
                raise ac.CloudError(f"La impresora «{printer.name}» está ocupada con otra impresión")

        self._set(job, "Laminando")
        gcode = slicing.slice_model(cfg["orca_path"], cfg["profiles_dir"], model, recipe,
                                    os.path.join(cfg["work_dir"], "gcode"))

        with open(gcode, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        block = ac.statistics_block(lines)
        if block:
            with open(gcode, "a", encoding="utf-8") as f:
                f.write(block)
        paint_info = ac.read_paint_info(lines)

        mapping = []
        if job["print"] and paint_info:
            info = self.cloud.printer_info(printer.id)
            slots = ac.parse_ace_slots(info)
            if slots:
                slot = recipe.get("slot")
                mapping = ac.auto_slot_mapping(paint_info, slots,
                                               prefer_slot=int(slot) - 1 if slot else None,
                                               prefer_colour=ac.rgb_from_hex(recipe["color"]) if recipe.get("color") else None)

        self._set(job, "Subiendo a Anycubic Cloud")
        name = os.path.basename(gcode)
        file_id = self.cloud.upload_file(gcode, name, temporary=job["print"])

        if job["print"]:
            self._set(job, "Enviando a la impresora")
            self.cloud.start_print(printer.id, file_id, mapping, timelapse=bool(recipe.get("timelapse")),
                                   auto_leveling=bool(recipe.get("auto_leveling", cfg.get("auto_leveling"))))
            slots_text = ", ".join(f"ranura {m['ams_index'] + 1}" for m in mapping) or "sin ACE"
            self._set(job, "Imprimiendo", f"En {printer.name} ({slots_text})")
            notify(cfg, f"🖨️ {job['file']} imprimiéndose en {printer.name} ({slots_text})")
        else:
            self._set(job, "En la nube", "Lánzalo desde la app de Anycubic")
            notify(cfg, f"☁️ {job['file']} laminado y subido a Anycubic Cloud")
        move_done(cfg, model, ok=True)
        if not cfg.get("keep_gcode", False):
            try:
                os.remove(gcode)
            except OSError:
                pass


def resolve_printer(cloud: ac.Client, cfg: dict) -> ac.Printer:
    printers = cloud.list_printers()
    printer = ac.choose_printer(printers, cfg.get("printer", ""))
    if printer is None:
        names = ", ".join(p.name for p in printers) or "ninguna"
        raise ac.CloudError(f"Indica en \"printer\" cuál usar. Impresoras de la cuenta: {names}")
    return printer


def move_done(cfg: dict, model: str, ok: bool):
    """Watched-folder models go to procesados/ or fallidos/ so they are not sliced twice."""
    watch_dir = cfg["watch"].get("folder")
    if not watch_dir or not os.path.abspath(model).startswith(os.path.abspath(watch_dir)):
        return
    target = os.path.join(watch_dir, "procesados" if ok else "fallidos")
    os.makedirs(target, exist_ok=True)
    try:
        shutil.move(model, os.path.join(target, f"{datetime.now():%Y%m%d-%H%M%S}-{os.path.basename(model)}"))
    except OSError:
        pass


LOG_HOOKS: list = []  # the window adds a function here to show the messages


def log(text: str):
    line = f"[{datetime.now():%H:%M:%S}] {text}"
    if sys.stdout:
        print(line, flush=True)
    for hook in list(LOG_HOOKS):
        try:
            hook(line)
        except Exception:
            pass


def notify(cfg: dict, text: str):
    log(text)
    topic = cfg.get("ntfy_topic")
    if not topic:
        return
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{urllib.parse.quote(topic)}", data=text.encode("utf-8"),
                                     headers={"Title": "Kobra 4"}, method="POST")
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:
        log(f"  (no se pudo enviar el aviso: {e})")


# ---- Watched folder ----

def watch_folder(cfg: dict, jobs: Jobs, stop: threading.Event = None):
    """Each recipe has a subfolder (its "folder"); a model dropped in it is sliced with that recipe."""
    base = cfg["watch"]["folder"]
    print_now = cfg["watch"]["mode"] == "print"
    for recipe in cfg["recipes"]:
        os.makedirs(os.path.join(base, recipe.get("folder") or recipe["name"]), exist_ok=True)
    sizes: dict = {}
    seen: set = set()
    stop = stop or threading.Event()
    while not stop.is_set():
        for recipe in cfg["recipes"]:
            folder = os.path.join(base, recipe.get("folder") or recipe["name"])
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                path = os.path.join(folder, name)
                if not name.lower().endswith(MODEL_EXTENSIONS) or path in seen or not os.path.isfile(path):
                    continue
                size = os.path.getsize(path)
                if sizes.get(path) != size:  # still being copied or synced: wait until the size settles
                    sizes[path] = size
                    continue
                seen.add(path)
                sizes.pop(path, None)
                jobs.add(path, recipe["name"], print_now, "carpeta")
        stop.wait(5)


# ---- Web page ----

PAGE = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Kobra 4</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#f4f4f6;color:#222;max-width:560px;margin:auto}
h1{font-size:1.3em}.card{background:#fff;border-radius:12px;padding:16px;margin-bottom:14px;box-shadow:0 1px 3px #0002}
label{display:block;margin:10px 0 4px;font-weight:600}select,input[type=file],input[type=url]{width:100%;font-size:1em;padding:8px;box-sizing:border-box}
button{width:100%;padding:14px;font-size:1.1em;border:0;border-radius:10px;background:#2563eb;color:#fff;margin-top:14px}
button:disabled{background:#999}.row{display:flex;gap:8px;align-items:center;margin-top:10px}
.job{border-top:1px solid #eee;padding:8px 0}.job b{display:block}.st{font-size:.9em;color:#555}
.err{color:#b91c1c}.ok{color:#15803d}#msg{margin-top:10px}
</style></head><body>
<h1>🖨️ Kobra 4</h1>
<div class="card">
<label>Modelo (STL, 3MF, OBJ, STEP)</label><input type="file" id="file" accept=".stl,.3mf,.obj,.step,.stp">
<label>…o enlace directo al archivo</label><input type="url" id="url" placeholder="https://…/modelo.stl">
<label>Receta</label><select id="recipe">__OPTIONS__</select>
<div class="row"><input type="checkbox" id="print" checked><label for="print" style="margin:0">Imprimir ahora (la cama debe estar libre)</label></div>
<button id="go">Enviar</button><div id="msg"></div></div>
<div class="card"><b>Trabajos</b><div id="jobs">—</div></div>
<script>
const $=id=>document.getElementById(id);
$('go').onclick=async()=>{
  const f=$('file').files[0],url=$('url').value.trim();
  if(!f&&!url){$('msg').textContent='Elige un archivo o pega un enlace';return}
  $('go').disabled=true;$('msg').textContent='Enviando…';
  const h={'X-Recipe':encodeURIComponent($('recipe').value),'X-Print':$('print').checked?'1':'0'};
  let r;
  try{
    if(f){h['X-Filename']=encodeURIComponent(f.name);r=await fetch('/api/upload',{method:'POST',headers:h,body:f})}
    else{h['X-Url']=encodeURIComponent(url);r=await fetch('/api/upload',{method:'POST',headers:h})}
    const t=await r.json();$('msg').innerHTML=r.ok?'<span class=ok>Recibido ✔</span>':'<span class=err>'+t.error+'</span>';
    if(r.ok){$('file').value='';$('url').value=''}
  }catch(e){$('msg').innerHTML='<span class=err>'+e+'</span>'}
  $('go').disabled=false;load();
};
async function load(){
  try{const j=await (await fetch('/api/jobs')).json();
  $('jobs').innerHTML=j.length?j.map(x=>`<div class=job><b>${x.file}</b><span class="st ${x.state=='Error'?'err':''}">${x.time} · ${x.recipe} · ${x.state}${x.detail?' — '+x.detail:''}</span></div>`).join(''):'Ninguno todavía'}catch(e){}
}
load();setInterval(load,4000);
</script></body></html>"""


def escape_job(job: dict) -> dict:
    return {k: html.escape(str(v)) if isinstance(v, str) else v for k, v in job.items()}


def make_handler(cfg: dict, jobs: Jobs):
    password = cfg["web"].get("password", "")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _authorized(self) -> bool:
            if not password:
                return True
            header = self.headers.get("Authorization", "")
            if header.startswith("Basic "):
                try:
                    _, _, given = base64.b64decode(header[6:]).decode("utf-8").partition(":")
                except Exception:
                    given = ""
                if hmac.compare_digest(given.encode(), password.encode()):
                    return True
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Kobra 4"')
            self.end_headers()
            return False

        def _send(self, status, body, ctype="application/json; charset=utf-8"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self._authorized():
                return
            if self.path == "/api/jobs":
                with jobs.lock:
                    data = [escape_job(j) for j in jobs.history]
                self._send(200, json.dumps(data, ensure_ascii=False))
            elif self.path in ("/", "/index.html"):
                options = "".join(f'<option>{html.escape(r["name"])}</option>' for r in cfg["recipes"])
                self._send(200, PAGE.replace("__OPTIONS__", options), "text/html; charset=utf-8")
            else:
                self._send(404, json.dumps({"error": "no existe"}))

        def do_POST(self):
            if not self._authorized():
                return
            if self.path != "/api/upload":
                return self._send(404, json.dumps({"error": "no existe"}))
            try:
                recipe = urllib.parse.unquote(self.headers.get("X-Recipe", ""))
                find_recipe(cfg, recipe)
                print_now = self.headers.get("X-Print") == "1"
                inbox = os.path.join(cfg["work_dir"], "entrada")
                os.makedirs(inbox, exist_ok=True)
                url = urllib.parse.unquote(self.headers.get("X-Url", ""))
                if url:
                    name = download(url, inbox)
                else:
                    name = os.path.basename(urllib.parse.unquote(self.headers.get("X-Filename", "modelo.stl")))
                    length = int(self.headers.get("Content-Length", "0"))
                    if not name.lower().endswith(MODEL_EXTENSIONS):
                        raise ValueError("Formato no admitido: usa STL, 3MF, OBJ o STEP")
                    if not 0 < length <= MAX_UPLOAD:
                        raise ValueError("Archivo vacío o demasiado grande")
                    folder = os.path.join(inbox, f"{time.time():.3f}")
                    os.makedirs(folder)
                    name = os.path.join(folder, name)
                    with open(name, "wb") as f:
                        remaining = length
                        while remaining:
                            chunk = self.rfile.read(min(remaining, 1 << 20))
                            if not chunk:
                                raise ValueError("La subida se cortó")
                            f.write(chunk)
                            remaining -= len(chunk)
                job = jobs.add(name, recipe, print_now, "web")
                self._send(200, json.dumps(escape_job(job), ensure_ascii=False))
            except Exception as e:
                self._send(400, json.dumps({"error": html.escape(str(e))}, ensure_ascii=False))

    return Handler


def download(url: str, folder: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise ValueError("El enlace debe empezar por http:// o https://")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        name = os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(resp.geturl()).path))
        disposition = resp.headers.get("Content-Disposition", "")
        if "filename=" in disposition:
            name = disposition.split("filename=")[-1].strip('"; ')
        if not name.lower().endswith(MODEL_EXTENSIONS):
            raise ValueError("El enlace no lleva a un STL/3MF/OBJ/STEP. Abre la página del modelo y copia el enlace "
                             "de descarga del archivo.")
        folder = os.path.join(folder, f"{time.time():.3f}")
        os.makedirs(folder)
        path = os.path.join(folder, os.path.basename(name))
        with open(path, "wb") as f:
            total = 0
            while chunk := resp.read(1 << 20):
                total += len(chunk)
                if total > MAX_UPLOAD:
                    raise ValueError("Archivo demasiado grande")
                f.write(chunk)
    return path


# ---- Entry point ----

def check_report(cfg: dict) -> list:
    """Lines describing the token, the printers with their ACE slots and the recipes. Raises CloudError."""
    out = []
    cloud = ac.Client(cfg.get("anycubic_token", ""))
    cloud.login()
    out.append("Token correcto ✔")
    for p in cloud.list_printers():
        state = ("conectada" if p.online else "desconectada") + (", imprimiendo" if p.busy else "")
        out.append(f"{p.name} ({p.model}): {state}")
        for s in ac.parse_ace_slots(cloud.printer_info(p.id)):
            out.append(f"    ranura {s.index + 1}: " + (f"{s.material_type} #{''.join(f'{c:02X}' for c in s.rgb)}" if s.loaded else "vacía"))
    index = slicing.index_presets(cfg["profiles_dir"])
    if not index:
        out.append(f"No encuentro los perfiles del fork en {cfg['profiles_dir']}")
    for r in cfg["recipes"]:
        missing = [r[k] for k in ("printer", "process", "filament") if r[k] not in index and not os.path.isfile(r[k])]
        out.append(f"Receta «{r['name']}»: " + ("OK" if not missing else "no encuentro " + ", ".join(missing)))
    return out


def check(cfg: dict):
    for line in check_report(cfg):
        print(line)


def make_server(cfg: dict, jobs: Jobs) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((cfg["web"].get("host", "0.0.0.0"), int(cfg["web"]["port"])), make_handler(cfg, jobs))


def main():
    parser = argparse.ArgumentParser(description="Modo servidor de OrcaSlicer para la Kobra 4")
    parser.add_argument("model", nargs="?", help="laminar y enviar un solo modelo y salir")
    parser.add_argument("-c", "--config", default=os.path.join(HERE, "config.json"))
    parser.add_argument("-r", "--recipe", help="receta para el modelo (por defecto, la primera)")
    parser.add_argument("--print", action="store_true", help="imprimir el modelo en vez de solo subirlo")
    parser.add_argument("--check", action="store_true", help="comprobar token, impresoras, ranuras y recetas")
    args = parser.parse_args()
    cfg = load_config(args.config)

    if args.check:
        try:
            check(cfg)
        except ac.CloudError as e:
            sys.exit(f"Error: {e}")
        return

    jobs = Jobs(cfg)
    if args.model:
        recipe = args.recipe or cfg["recipes"][0]["name"]
        job = {"id": "cli", "file": os.path.basename(args.model), "recipe": recipe, "print": args.print,
               "source": "cli", "state": "", "detail": "", "time": ""}
        try:
            jobs.process(job, os.path.abspath(args.model))
        except (ac.CloudError, slicing.SliceError, ValueError) as e:
            sys.exit(f"Error: {e}")
        print(f"{job['state']}. {job['detail']}")
        return

    if cfg["watch"].get("folder"):
        threading.Thread(target=watch_folder, args=(cfg, jobs), daemon=True).start()
        print(f"Vigilando {cfg['watch']['folder']} (modo: {cfg['watch']['mode']})")
    port = int(cfg["web"]["port"])
    if not cfg["web"].get("password"):
        print("Aviso: la página web no tiene contraseña; pon una en web.password")
    server = make_server(cfg, jobs)
    print(f"Página para el móvil: http://<IP de este PC>:{port}  (Ctrl+C para salir)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
