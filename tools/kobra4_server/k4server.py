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
import http.client
import json
import os
import queue
import re
import secrets
import shutil
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anycubic_cloud as ac  # noqa: E402
import ace_watch  # noqa: E402
import failwatch  # noqa: E402
import gcode_check  # noqa: E402
import homeassist  # noqa: E402
import model_links  # noqa: E402
import overhangs  # noqa: E402
import spools  # noqa: E402
import library  # noqa: E402
import live_video  # noqa: E402
import local_camera  # noqa: E402
import nfc_spools  # noqa: E402
import orca_bridge  # noqa: E402
import orca_presets  # noqa: E402
import preview  # noqa: E402
import slicing  # noqa: E402
from viewer import VIEWER_JS  # noqa: E402

VERSION = "43"
CREATOR = "chema6785"

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_EXTENSIONS = slicing.MODEL_EXTENSIONS
UPLOAD_EXTENSIONS = MODEL_EXTENSIONS + (".zip",)


class NeedChoice(Exception):
    """A ZIP with several models: the phone has to say which one to print."""

    def __init__(self, path: str, names: list):
        super().__init__("Elige qué modelo del ZIP imprimir")
        self.path, self.names = path, names


def model_from(path: str, pick: str = "") -> str:
    """The model to slice: the file itself, or the one model in a ZIP (or the one picked)."""
    if not path.lower().endswith(".zip"):
        return path
    names = slicing.models_in_zip(path)
    if not names:
        raise ValueError("El ZIP no tiene ningún STL, 3MF, OBJ o STEP")
    if pick or len(names) == 1:
        return slicing.extract_from_zip(path, pick or names[0])
    raise NeedChoice(path, names)
MAX_UPLOAD = 300 * 1024 * 1024


# ---- Configuration ----

def normalize_config(cfg: dict, work_dir: str = "") -> dict:
    """Fills in the defaults. Raises ValueError when something essential is missing."""
    orca = cfg.get("orca_path") or r"C:\Program Files\OrcaSlicer\orca-slicer.exe"
    cfg["orca_path"] = orca
    cfg["profiles_dir"] = slicing.find_profiles_dir(orca, cfg.get("profiles_dir", ""))
    cfg.setdefault("work_dir", work_dir or os.path.join(HERE, "trabajo"))
    global ERROR_LOG
    ERROR_LOG = os.path.join(cfg["work_dir"], "errores.log")
    cfg.setdefault("user_recipes_path", os.path.join(os.path.dirname(cfg["work_dir"]), "atajos.json"))
    cfg.setdefault("saved_dir", os.path.join(os.path.dirname(cfg["work_dir"]), "guardados"))
    cfg.setdefault("review_path", os.path.join(os.path.dirname(cfg["work_dir"]), "revision.json"))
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


def load_user_recipes(cfg: dict) -> list:
    """Shortcuts saved from the phone page, kept in their own file so the window never overwrites them."""
    try:
        with open(cfg.get("user_recipes_path", ""), encoding="utf-8") as f:
            data = json.load(f)
        return [r for r in data if isinstance(r, dict) and r.get("name") and isinstance(r.get("options"), dict)]
    except (OSError, ValueError, TypeError):
        return []


def save_user_recipe(cfg: dict, name: str, options: dict, delete: bool = False) -> list:
    name = (name or "").strip()[:40]
    if not name:
        raise ValueError("Ponle un nombre al atajo")
    if not delete and any(r.get("name") == name for r in cfg["recipes"]):
        raise ValueError("Ya hay un atajo de serie con ese nombre")
    keep = {k: options.get(k) for k in ("printer", "process", "filament", "slot", "supports", "infill", "brim", "bed", "scale",
                                        "level", "vibration", "flow", "timelapse",
                                        "overrides") if options.get(k) not in (None, "", {})}
    recipes = [r for r in load_user_recipes(cfg) if r["name"] != name]
    if not delete:
        if keep.get("slot") == "auto":
            keep.pop("slot")
        resolve_recipe(cfg, keep)  # refuse choices that would not slice
        recipes.append({"name": name, "options": keep})
    path = cfg["user_recipes_path"]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(recipes, f, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    return recipes


def find_recipe(cfg: dict, name: str) -> dict:
    for recipe in load_user_recipes(cfg):
        if recipe["name"] == name:
            return resolve_recipe(cfg, recipe["options"])
    for recipe in cfg["recipes"]:
        if name in (recipe.get("name"), recipe.get("folder")):
            return recipe
    raise ValueError(f"No hay ninguna receta llamada «{name}»")


# ---- Jobs ----

DEFAULT_PRINTER = "Anycubic Kobra 4 0.4 nozzle"
SUPPORTS = {"no": {"enable_support": "0"}, "tree": {"enable_support": "1", "support_type": "tree(auto)"},
            "normal": {"enable_support": "1", "support_type": "normal(auto)"}}
BRIMS = {"no": "no_brim", "auto": "auto_brim", "outer": "outer_only"}
BED_TYPES = ["Textured PEI Plate", "High Temp Plate", "Cool Plate", "Engineering Plate", "Textured Cool Plate",
             "Supertack Plate"]


def resolve_recipe(cfg: dict, options: dict) -> dict:
    """The slicing recipe for a job: a saved recipe (a shortcut) with the choices made on the phone on top.

    options: recipe, printer, process, filament ("auto" = from the chosen ACE slot), slot (1-8), supports
    (no/tree/normal), infill (%), brim (no/auto/outer), scale (%), level, vibration, flow, timelapse. Empty values keep the
    recipe's."""
    recipe = dict(find_recipe(cfg, options["recipe"])) if options.get("recipe") else {}
    for key in ("printer", "process", "filament"):
        if options.get(key):
            recipe[key] = options[key]
    recipe.setdefault("printer", DEFAULT_PRINTER)
    if not recipe.get("process"):
        recipe["process"] = f"0.20mm Standard @{recipe['printer']}"
    if not recipe.get("filament"):
        recipe["filament"] = "auto"
    if options.get("slot") not in (None, "", "auto"):
        recipe["slot"] = int(options["slot"])
    if options.get("supports") in SUPPORTS:
        recipe.update(SUPPORTS[options["supports"]])
    if str(options.get("infill") or "").strip():
        recipe["sparse_infill_density"] = f"{int(float(options['infill']))}%"
    if options.get("bed") in BED_TYPES:
        recipe["curr_bed_type"] = options["bed"]
    recipe.setdefault("curr_bed_type", cfg.get("bed_type") if cfg.get("bed_type") in BED_TYPES else BED_TYPES[0])
    if options.get("brim") in BRIMS:
        recipe["brim_type"] = BRIMS[options["brim"]]
    if str(options.get("scale") or "").strip() and float(options["scale"]) != 100:
        recipe["scale"] = float(options["scale"]) / 100
    for key, cfg_key in (("level", "auto_leveling"), ("vibration", "vibration_compensation"),
                         ("flow", "flow_calibration"), ("timelapse", "timelapse")):
        if options.get(key) is not None:
            recipe[cfg_key] = bool(options[key])
    recipe.setdefault("auto_leveling", bool(cfg.get("auto_leveling")))
    overrides = options.get("overrides")
    if overrides:
        if not isinstance(overrides, dict):
            raise ValueError("Ajustes no válidos")
        known = slicing.settings_schema()["options"]
        clean = {str(k): str(v) for k, v in overrides.items() if k in known and len(str(v)) <= 5000}
        recipe["overrides"] = {**recipe.get("overrides", {}), **clean}
    return recipe


def duration_seconds(text: str) -> int:
    """Orca's "1h 50m 54s" (also with days) in seconds."""
    total = 0
    for value, unit in re.findall(r"(\d+)\s*([dhms])", text or ""):
        total += int(value) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
    return total


def compare_estimates(before: dict, now: dict) -> str:
    """How a re-slice changed time, filament and cost, e.g. "+4 min · +1,2 g · +0,02 €"."""
    parts = []
    secs = now.get("seconds", 0) - before.get("seconds", 0)
    if before.get("seconds") and now.get("seconds"):
        sign = "+" if secs >= 0 else "−"
        parts.append(f"{sign}{abs(secs) // 60} min" if abs(secs) >= 60 else f"{sign}{abs(secs)} s")
    if before.get("grams") is not None and now.get("grams") is not None:
        g = now["grams"] - before["grams"]
        parts.append(("+" if g >= 0 else "−") + f"{abs(g):.1f} g".replace(".", ","))
    if before.get("price") is not None and now.get("price") is not None:
        p = now["price"] - before["price"]
        parts.append(("+" if p >= 0 else "−") + library.money(abs(p)))
    return " · ".join(parts)


def recipe_label(recipe: dict) -> str:
    parts = [recipe["process"].split(" @")[0], recipe["filament"].split(" @")[0] if recipe["filament"] != "auto"
             else "filamento de la ranura"]
    if recipe.get("slot"):
        parts.append(f"ranura {recipe['slot']}")
    if recipe.get("overrides"):
        parts.append(f"{len(recipe['overrides'])} ajustes cambiados")
    nozzle = recipe["printer"].replace("Anycubic Kobra 4", "").replace("nozzle", "").strip()
    if nozzle:
        parts.insert(0, f"boquilla {nozzle}")
    return " · ".join(parts)


class Jobs:
    """Jobs run one at a time. action: "print" (slice and print), "upload" (slice and leave in the cloud) or
    "preview" (slice and wait: the phone then shows time and filament and offers to print, upload or discard)."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.cloud = ac.Client(cfg.get("anycubic_token", ""))
        self.library = library.Library(cfg["saved_dir"], cfg.get("saved_keep", 30))
        self.library.on_remove = self._forget_cloud_copy
        self.spools = spools.Spools(os.path.join(cfg["saved_dir"], "bobinas.json"))
        self.orca_token = orca_bridge.new_token()  # OrcaSlicer on this PC asks with it (orca_bridge)
        self.ha = homeassist.from_config(cfg)
        if not self.ha.spoolman_ready:  # the Spoolman installer for Windows: nothing to configure
            self.ha.spoolman_url = homeassist.find_local()
        self.ha.on_native = lambda e: log(f"🔒 Home Assistant: el SSL de Python falló ({e}); uso el de Windows")
        self.ha_sensors = homeassist.Publisher(self.ha)
        self.watcher = failwatch.Watcher(cfg.get("fail_sensitivity", 1.0))
        self.local_camera = local_camera.LocalCamera(cfg)
        self.live_video = live_video.LiveVideo(cfg)
        self.fail_alert = None  # {"token", "job", "name", "t", "reasons"} while a failure suspicion is open
        self._layer_wait = self._layer_told = None  # the job whose first layer is going down / was already told
        self._orca_gcodes: list = []  # the G-codes Orca sliced lately, newest first (its plugin asks to review them)
        self._orca_want = (0.0, 0.0)  # when Orca's print dialog last asked, and the grams of the print it shows
        self._stock_cache = (0.0, None)
        self.queue: queue.Queue = queue.Queue()
        self.history: list = []
        self.lock = threading.Lock()
        self._printer_cache = (0.0, None)
        self._history_cache = (0.0, None)
        self.closed = threading.Event()
        threading.Thread(target=self._worker, daemon=True).start()
        threading.Thread(target=self._monitor, daemon=True).start()
        threading.Thread(target=self._housekeeping, daemon=True).start()

    def close(self):
        """Stops watching the printer (the window calls it when the server stops)."""
        self.closed.set()
        self.live_video.close()

    # ---- Photos of the printer's camera ----
    # The camera is Agora WebRTC: only a browser with the video open can see a frame. A hidden Edge opens the camera
    # page on http://127.0.0.1 (a secure context) with a one-time token instead of the password, and the page posts one
    # frame back. About 10 s per photo; one every PHOTO_EVERY seconds while printing, and one when the print ends.

    def snap_ok(self, token: str, ip: str) -> bool:
        wanted = getattr(self, "_snap_token", "")
        return bool(wanted) and ip in ("127.0.0.1", "::1") and hmac.compare_digest(token.encode(), wanted.encode())

    def save_frame(self, data_url: bytes) -> dict:
        # the camera page adds a grey copy for the failure watch and a close-up around the nozzle
        data_url, gray, near = (data_url.split(b"\n") + [b"", b""])[:3]
        self._last_gray = failwatch.parse_gray(gray) if gray.strip() else []

        def jpeg_of(url: bytes) -> bytes:
            head, _, b64 = url.partition(b",")
            try:
                jpeg = base64.b64decode(b64, validate=True)
            except ValueError:
                raise ValueError("Foto no válida")
            if not head.startswith(b"data:image/jpeg") or not jpeg.startswith(b"\xff\xd8"):
                raise ValueError("Foto no válida")
            return jpeg

        if getattr(self, "_watch_only", False):  # the print's photos are the local camera's: this one is only judged
            with open(self.watch_path(), "wb") as f:
                f.write(jpeg_of(data_url))
            if getattr(self, "_snap_got", None):
                self._snap_got.set()
            return {"ok": True}
        path = self.photo_path()
        for file, data in ((path, jpeg_of(data_url)), (self.near_path(), jpeg_of(near) if near.strip() else b"")):
            if data:
                with open(file + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(file + ".tmp", file)
            elif os.path.isfile(file):  # never the close-up of an older photo
                os.remove(file)
        self.photo_time, self.photo_from = int(time.time()), "/camera"
        got = getattr(self, "_snap_got", None)
        if got:
            got.set()
        return {"ok": True}

    def photo_path(self) -> str:
        return os.path.join(self.cfg["work_dir"], "camara.jpg")

    def watch_path(self) -> str:
        """The printer camera's last photo taken only for the failure watch."""
        return os.path.join(self.cfg["work_dir"], "camara_vigilancia.jpg")

    def notice_photo(self, picture: str) -> str:
        """What a notice shows of a photo: only the printer, when it is the local camera's and the user marked it."""
        if not picture or picture != self.photo_path() or getattr(self, "photo_from", "") != "/localcam":
            return picture
        return self.local_camera.crop(picture, os.path.join(self.cfg["work_dir"], "camara_recorte.jpg"))

    def near_path(self) -> str:
        """The last photo's close-up around the nozzle (small prints are a few pixels in the whole picture)."""
        return os.path.join(self.cfg["work_dir"], "camara_cerca.jpg")

    def photo_page(self, job_id, near: bool = False) -> str:
        """The page that opens the last photo of this print full screen, with zoom ("" without one)."""
        album, _, stamp = getattr(self, "_last_album", "").partition("/")
        if not stamp or album != self._album_id(job_id) or time.time() - int(stamp) > 300:
            return ""
        return f"/?foto={album}/{stamp}" + ("&cerca=1" if near else "")

    def photo(self, max_age: int = 0) -> int:
        """When the last photo was taken (0: none, or older than max_age seconds; PHOTO_FRESH by default)."""
        max_age = max_age or PHOTO_FRESH
        when = getattr(self, "photo_time", 0)
        return when if when and time.time() - when < max_age and os.path.isfile(self.photo_path()) else 0

    def take_photo(self, album=None, watch: bool = False) -> str:
        """A photo of the print: the local camera's when the user chose it, else (or if it fails) the printer's.
        watch: also look for failures, always with the printer's camera (failwatch.py knows only its view)."""
        if not self.local_camera.takes_photos:
            return self.camera_snapshot(album)
        try:
            data = self.local_camera.photo()
            os.makedirs(self.cfg["work_dir"], exist_ok=True)
            with open(self.photo_path() + ".tmp", "wb") as f:
                f.write(data)
            os.replace(self.photo_path() + ".tmp", self.photo_path())
            if os.path.isfile(self.near_path()):  # the close-up is of a printer's photo
                os.remove(self.near_path())
        except (local_camera.CameraError, OSError) as e:
            if not getattr(self, "_local_failed", False):  # once, not at every photo
                log(f"📹 {e} Uso la cámara de la impresora para las fotos.")
            self._local_failed = True
            return self.camera_snapshot(album)
        self._local_failed = False
        self.photo_time, self.photo_from = int(time.time()), "/localcam"
        if album:
            self._album_add(album, self.photo_path())
            if watch and self.cfg.get("fail_watch"):
                self.camera_snapshot(album, watch_only=True)
        return self.photo_path()

    def camera_snapshot(self, album=None, watch_only: bool = False) -> str:
        """Takes a photo with the hidden browser (Chrome or Edge, find_edge). Its path, or "" (no Edge, camera off, another photo running...).
        album: (job id, name) to also keep it in that print's photos. watch_only: just for the failure watch."""
        edge = find_edge()
        lock = self.__dict__.setdefault("_snap_lock", threading.Lock())
        if not edge or not lock.acquire(blocking=False):
            return ""
        import subprocess
        import tempfile
        profile = tempfile.mkdtemp(prefix=SNAP_PREFIX)
        proc = None
        try:
            self._watch_only = watch_only
            self._snap_got = threading.Event()
            self._snap_token = secrets.token_urlsafe(18)
            url = f"http://127.0.0.1:{int(self.cfg['web']['port'])}/camera?snap={self._snap_token}"
            proc = subprocess.Popen([edge, "--headless=new", "--disable-gpu", "--mute-audio", "--no-first-run",
                                     "--no-default-browser-check", f"--user-data-dir={profile}", "--window-size=1280,720",
                                     "--autoplay-policy=no-user-gesture-required", url],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._last_gray = []
            ok = self._snap_got.wait(PHOTO_TIMEOUT)
            if ok and album:
                if not watch_only:
                    self._album_add(album, self.photo_path())
                if self.cfg.get("fail_watch"):
                    self.watch_frame(album)
            return (self.watch_path() if watch_only else self.photo_path()) if ok else ""
        except Exception as e:
            log_exception("foto de la cámara", e)
            return ""
        finally:
            self._snap_token = ""
            self._watch_only = False
            if proc is not None:  # Edge starts several processes: close the whole tree
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                else:
                    proc.kill()
                try:
                    proc.wait(10)
                except Exception:
                    pass
            kill_snapshot_browsers(os.path.basename(profile))  # the processes it handed over to
            time.sleep(1)
            shutil.rmtree(profile, ignore_errors=True)
            lock.release()

    def _photo_later(self, album=None):
        threading.Thread(target=self.take_photo, args=(album, True), daemon=True).start()

    def _albums_dir(self) -> str:
        return os.path.join(self.cfg["work_dir"], "fotos")

    @staticmethod
    def _album_id(job_id) -> str:
        return re.sub(r"[^0-9A-Za-z_-]", "", str(job_id)) or "trabajo"

    def _album_add(self, album, photo: str):
        """Keeps the photo with the others of the same print (the last ALBUMS prints)."""
        try:
            job_id, name = album
            root = self._albums_dir()
            folder, stamp = os.path.join(root, self._album_id(job_id)), int(time.time())
            os.makedirs(folder, exist_ok=True)
            shutil.copyfile(photo, os.path.join(folder, f"{stamp}.jpg"))
            self._last_album = f"{self._album_id(job_id)}/{stamp}"
            with open(os.path.join(folder, "nombre.txt"), "w", encoding="utf-8") as f:
                f.write(str(name or ""))
            folders = sorted((os.path.join(root, d) for d in os.listdir(root)), key=os.path.getmtime, reverse=True)
            for old in folders[ALBUMS:]:
                shutil.rmtree(old, ignore_errors=True)
        except Exception as e:
            log_exception("álbum de fotos", e)

    def albums(self) -> list:
        """The photos of the last prints, newest first: [{"id", "name", "photos": [unix time...]}]."""
        root = self._albums_dir()
        try:
            folders = sorted((d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))),
                             key=lambda d: os.path.getmtime(os.path.join(root, d)), reverse=True)
        except OSError:
            return []
        out = []
        for d in folders[:ALBUMS]:
            photos = sorted(int(n[:-4]) for n in os.listdir(os.path.join(root, d)) if re.fullmatch(r"\d+\.jpg", n))
            try:
                with open(os.path.join(root, d, "nombre.txt"), encoding="utf-8") as f:
                    name = f.read().strip()
            except OSError:
                name = ""
            if photos:
                out.append({"id": d, "name": name, "photos": photos})
        return out

    def album_photo(self, album_id: str, stamp: str) -> str:
        if not re.fullmatch(r"[0-9A-Za-z_-]+", album_id or "") or not re.fullmatch(r"\d+", stamp or ""):
            raise ValueError("Foto no válida")
        path = os.path.join(self._albums_dir(), album_id, f"{stamp}.jpg")
        if not os.path.isfile(path):
            raise ValueError("Esa foto ya no está")
        return path

    # ---- Mis impresiones in the Anycubic cloud (to print them from the app with the PC off) ----

    def sync_saved_to_cloud(self):
        """Uploads the saved prints that are not in the user's Anycubic cloud yet (kept there, not temporary)."""
        if not self.cfg.get("anycubic_token") or not self.cfg.get("saved_to_cloud", True):
            return
        lock = self.__dict__.setdefault("_sync_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return
        try:
            for entry in self.library.entries():
                if entry.get("cloud_id"):
                    continue
                path = self.library.gcode_path(entry)
                if not os.path.isfile(path):
                    continue
                try:
                    file_id = self.cloud.upload_file(path, os.path.basename(path), temporary=False)
                except ac.CloudError as e:
                    log(f"☁️ No se pudo subir «{entry['name']}» a tu nube de Anycubic: {e}")
                    break
                self.library.set_cloud(entry["id"], file_id)
                log(f"☁️ «{entry['name']}» guardada también en tu nube de Anycubic")
        except Exception as e:
            log_exception("subir Mis impresiones a la nube", e)
        finally:
            lock.release()

    def _sync_later(self, delay: float = 0):
        def run():
            if not self.closed.wait(delay):
                self.sync_saved_to_cloud()
        threading.Thread(target=run, daemon=True).start()

    def _forget_cloud_copy(self, info: dict):
        """A saved print removed (by the user or because it is old): its copy in the cloud goes too."""
        if info.get("cloud_id"):
            def run():
                try:
                    self.cloud.delete_files([int(info["cloud_id"])])
                except Exception:
                    pass
            threading.Thread(target=run, daemon=True).start()

    # ---- Print queue (saved prints, printed one by one, each after confirming the bed is clear) ----

    def _queue_path(self) -> str:
        return os.path.join(self.cfg["saved_dir"], "cola.json")

    def queue_items(self) -> list:
        try:
            with open(self._queue_path(), encoding="utf-8") as f:
                ids = json.load(f)
        except (OSError, ValueError):
            ids = []
        out = []
        for entry_id in ids if isinstance(ids, list) else []:
            try:
                info = self.library.get(str(entry_id))
            except ValueError:
                continue
            out.append({"id": info["id"], "name": info["name"], "preview": bool(info.get("preview")),
                        "summary": info.get("summary") or ""})
        return out

    def queue_change(self, op: str, entry_id: str = "") -> list:
        with self.lock:
            ids = [x["id"] for x in self.queue_items()]
            if op == "add":
                self.library.get(entry_id)  # it must exist
                if entry_id not in ids:
                    ids.append(entry_id)
            elif op == "remove":
                ids = [x for x in ids if x != entry_id]
            elif op == "up" and entry_id in ids:
                i = ids.index(entry_id)
                if i > 0:
                    ids[i - 1], ids[i] = ids[i], ids[i - 1]
            elif op == "clear":
                ids = []
            else:
                raise ValueError("Acción desconocida")
            with open(self._queue_path() + ".tmp", "w", encoding="utf-8") as f:
                json.dump(ids, f)
            os.replace(self._queue_path() + ".tmp", self._queue_path())
        return self.queue_items()

    def queue_next(self, force: bool = False) -> dict:
        """Prints the first print of the queue (the phone has already confirmed that the bed is clear)."""
        items = self.queue_items()
        if not items:
            raise ValueError("La cola está vacía")
        check_printer_free(self.printer_status(max_age=0))
        job = self.add_saved(items[0]["id"])
        self.act(job["id"], "print", force=force)
        self.queue_change("remove", items[0]["id"])
        return job

    # ---- Spools ----

    # ---- Failure watch (failwatch.py) ----

    def watch_frame(self, album):
        """Checks the photo just taken of a running print; on a suspicion, a notice with the photo and the buttons
        "Pausar" / "Ignorar" (or a pause, if the user turned the automatic pause on)."""
        try:
            job_id, name = album
            grid = getattr(self, "_last_gray", []) or failwatch.gray_from_jpeg(
                self.watch_path() if getattr(self, "_watch_only", False) else self.photo_path())
            if not grid:
                return None
            if self.watcher.job_id != job_id:
                self.watcher.reset(job_id)
                self.fail_alert = None
            result = self.watcher.add(grid)
            folder = os.path.join(self._albums_dir(), re.sub(r"[^0-9A-Za-z_-]", "", str(job_id)) or "trabajo")
            failwatch.log_frame(folder, grid, result)
            if not result["suspect"]:
                return result
            why = " y ".join(result["reasons"])
            self.fail_alert = {"token": secrets.token_urlsafe(18), "job": job_id, "name": name, "t": int(time.time()),
                               "reasons": result["reasons"], "paused": False}
            if self.cfg.get("fail_autopause"):
                try:
                    self.control("pause")
                    self.fail_alert["paused"] = True
                    notify(self.cfg, f"⏸️ Pausada sola: posible fallo ({why}) en {name}. Mira la foto; reanúdala desde "
                                     "el móvil si está bien.", self.notice_photo(self.photo_path()), camera=True,
                           page=self.photo_page(job_id))
                    return result
                except Exception as e:
                    log_exception("pausa automática", e)
            base = (self.cfg.get("public_url") or "").rstrip("/")
            actions = []
            if base:
                link = f"{base}/api/failwatch?t={self.fail_alert['token']}&op="
                actions = [("⏸️ Pausar", link + "pause"), ("Ignorar", link + "ignore")]
            notify(self.cfg, f"🍝 ¿Fallo en la impresión? Parece una {why} en {name}. Mira la foto: pausa o ignora.",
                   self.notice_photo(self.photo_path()), camera=True, actions=actions, page=self.photo_page(job_id))
            return result
        except Exception as e:
            log_exception("vigilancia de fallos", e)
            return None

    def fail_token_ok(self, token: str) -> bool:
        alert = self.fail_alert
        return bool(alert and token) and hmac.compare_digest(token.encode(), alert["token"].encode())

    def fail_answer(self, op: str) -> dict:
        """The answer to a failure notice: "pause" (never stop) or "ignore"."""
        alert = self.fail_alert
        if not alert:
            raise ValueError("No hay ningún aviso de fallo abierto")
        if op == "pause":
            if not alert.get("paused"):
                self.control("pause")
            alert["paused"] = True
        elif op == "ignore":
            self.watcher.ignore()
        else:
            raise ValueError("Acción desconocida")
        self.fail_alert = None
        log("🍝 Aviso de fallo: " + ("impresión en pausa" if op == "pause" else "ignorado (vigilaré menos estricto)"))
        return {"ok": True}

    def fail_state(self):
        alert = self.fail_alert
        return {k: v for k, v in alert.items() if k != "token"} if alert else None

    # ---- Spoolman and Home Assistant (homeassist.py) ----

    def stock(self, max_age: float = 120) -> dict:
        """Spoolman's spools grouped by material + colour (homeassist.stock_summary) plus the slot links, or None
        without Spoolman. When Spoolman cannot be reached, the last copy (guardados/stock.json) with "offline"."""
        if not self.ha.spoolman_ready:
            return None
        stamp, cached = self._stock_cache
        if cached is not None and time.time() - stamp < max_age:
            return cached
        path = os.path.join(self.cfg["saved_dir"], "stock.json")
        try:
            summary = homeassist.stock_summary(self.ha.spoolman("GET", "/spool?allow_archived=false"),
                                               float(self.cfg.get("low_stock_grams") or homeassist.LOW_STOCK))
            summary["links"] = self.spools.links()
            homeassist.save_json(path, summary)
        except homeassist.HAError as e:
            last = cached if cached is not None else {}
            if not last.get("offline") and time.time() - float(last.get("t") or 0) < STOCK_GRACE:
                # One dropped connection is common through Nabu Casa: keep the fresh copy, try again in a minute
                self._stock_cache = (time.time() - max(0.0, max_age - 60), last)
                log(f"  (Spoolman: {e}; sigo con la copia de hace {int((time.time() - float(last.get('t') or 0)) / 60)} min)")
                return last
            try:
                with open(path, encoding="utf-8") as f:
                    summary = json.load(f)
            except (OSError, ValueError):
                summary = {"groups": [], "shopping": [], "spools": [], "t": 0}
            summary.update(offline=True, error=str(e), links=self.spools.links())
        self._stock_cache = (time.time(), summary)
        return summary

    def stock_view(self, spool_id) -> dict:
        stock = self._stock_cache[1] or {}
        return next((v for v in stock.get("spools") or [] if v["id"] == int(spool_id or 0)), None)

    def link_spool(self, slot: int, spool_id, since=None, waiting=None, weighed: bool = False) -> dict:
        """Links an ACE slot to a Spoolman spool and sets the slot's material and colour to the spool's. since: when it
        was loaded, if not now (Spools.link). waiting: what to do with the grams the slot used without a spool: True
        takes them off this one, False forgets them, None takes only those of its material and colour. weighed: the
        user typed what the spool had left at `since`."""
        if int(spool_id or 0):
            self.stock(max_age=30)
            if not self.stock_view(spool_id):  # added a moment ago, perhaps by the app
                self.stock(max_age=0)
            view = self.stock_view(spool_id)
            if not view:
                raise ValueError("Spoolman no responde ahora" if (self.stock() or {}).get("offline") else
                                 "Esa bobina no está en Spoolman")
            links = self.spools.link(slot, spool_id, since)
            if waiting is False:
                self.spools.settle(slot)
            else:
                self._settle(slot, view, bool(waiting), (int(since or 0) or int(time.time())) if weighed else None)
            if links.get(str(int(slot))) == int(spool_id):
                try:
                    self.set_slot(slot, view["material"], view["color"])
                except Exception as e:
                    log(f"  (no se pudo cambiar la ranura {slot} en el ACE: {e})")
        else:
            self.spools.link(slot, 0, since)
            if waiting is False:
                self.spools.settle(slot)
        self._printer_cache = (0.0, None)
        return {"links": self.spools.links()}

    def _settle(self, slot: int, view: dict, every: bool = False, weighed=None):
        """The grams that waited in `slot` go to its spool (`every`: also those of another material or colour)."""
        went = self.spools.settle(slot, view["id"], None if every else view, weighed)
        if went:
            names = ", ".join(dict.fromkeys(w["name"] for w in went))
            notify(self.cfg, f"🧵 {sum(w['grams'] for w in went):.0f} g que esperaban en la ranura {slot} se restan de la "
                             f"bobina {view['name']}: {names}.")

    def add_nfc_spool(self, body: dict) -> dict:
        """The app read an Anycubic spool's RFID tag: the spool goes into Spoolman (or is found there) and, with
        "slot", is linked to that ACE slot."""
        if not self.ha.spoolman_ready:
            raise ValueError("Para dar de alta bobinas, conecta Spoolman en la ventana del programa")
        nfc_spools.tag_of(body)  # a bad tag is an error now, not in the queue
        try:
            return self._add_nfc_now(body)
        except homeassist.HAOffline as e:
            # Home Assistant out of reach (Nabu Casa drops connections in bursts): it goes in when it comes back
            self._nfc_queue_put(body)
            log(f"🏷️ Bobina NFC en espera: {e}")
            return {"queued": True, "error": str(e), "slot": int(body.get("slot") or 0)}
        except homeassist.HAError as e:
            raise ValueError(str(e))

    def _add_nfc_now(self, body: dict) -> dict:
        result = nfc_spools.add(self.ha.spoolman, body)
        self._stock_cache = (0.0, None)
        slot = int(body.get("slot") or 0)
        if slot:
            # A new spool with less than its tag says: the user has weighed it, what it used before is off already
            weighed = result["created"] and abs(result["spool"]["left"] - nfc_spools.tag_of(body)["weight"]) > 1
            self.link_spool(slot, result["spool"]["id"], since=body.get("t"), weighed=weighed)
            result["slot"] = slot
        return result

    def _nfc_queue_path(self) -> str:
        return os.path.join(self.cfg["saved_dir"], "nfc_pendientes.json")

    def nfc_queue(self) -> list:
        try:
            with open(self._nfc_queue_path(), encoding="utf-8") as f:
                return json.load(f) or []
        except (OSError, ValueError):
            return []

    def _nfc_queue_put(self, body: dict):
        with self.__dict__.setdefault("_nfc_lock", threading.Lock()):
            uid = nfc_spools.tag_of(body)["uid"]
            body = {"t": int(time.time()), **body}  # it is in its slot since now, not since Spoolman answers
            queue = [b for b in self.nfc_queue() if nfc_spools.tag_of(b)["uid"] != uid] + [body]
            homeassist.save_json(self._nfc_queue_path(), queue)

    def nfc_flush(self) -> int:
        """Adds the NFC spools that waited for Home Assistant; stops at the first one it still cannot reach."""
        with self.__dict__.setdefault("_nfc_lock", threading.Lock()):
            queue = self.nfc_queue()
            done = 0
            while queue:
                body = queue[0]
                try:
                    result = self._add_nfc_now(body)
                    spool = result["spool"]
                    text = f"🏷️ Bobina añadida a Spoolman (estaba en espera): {spool['name']} (~{spool['left']} g)" + \
                        (f", en la ranura {result['slot']}" if result.get("slot") else "")
                    notify(self.cfg, text)
                    log(text)
                except homeassist.HAOffline:
                    break
                except Exception as e:  # Spoolman refused it: it would never go in
                    log(f"🏷️ Bobina NFC descartada de la espera: {e}")
                queue.pop(0)
                done += 1
                homeassist.save_json(self._nfc_queue_path(), queue)
            return done

    def spoolman_tick(self):
        """Once a minute: the grams of finished prints to Spoolman, and the low-stock notice per colour."""
        if not self.ha.spoolman_ready:
            self.ha.spoolman_url = homeassist.find_local()  # installed after the server started
            if not self.ha.spoolman_url:
                return
            log(f"🧵 Spoolman encontrado en {self.ha.spoolman_url}")
        if self.nfc_queue():
            self.nfc_flush()
        if not getattr(self, "_names_done", False):  # once per run: Anycubic's own names for older NFC filaments
            try:
                renamed = nfc_spools.rename_filaments(self.ha.spoolman)
                self._names_done = True
                if renamed:
                    self._stock_cache = (0.0, None)
                    log(f"🏷️ Spoolman: {renamed} filamento(s) con el nombre de color de Anycubic")
            except homeassist.HAError:
                pass
        sent, gone = self.spools.flush(self._use_spool) if self.spools.pending() else (0, [])
        if sent:
            log(f"🧵 Spoolman: gasto de {sent} bobina(s) anotado")
        if gone:
            grams = "; ".join(f"{g['grams']:.0f} g de la bobina {g['spool']}" for g in gone)
            notify(self.cfg, f"⚠️ Sin restar en Spoolman: {grams} (ya no está en Spoolman). Réstalos a mano a la "
                             "bobina que corresponda.")
        stock = self.stock(max_age=0 if sent else 600)
        if not stock or stock.get("offline"):
            return
        if self.cfg.get("spoolman_autolink", True):
            self.ace_autolink(stock)
        self._tell_waiting()
        alerted = set(getattr(self, "_low_alerted", None) or stock.get("alerted") or [])
        low = {f"{g['material']} {g['color']}": g for g in stock["shopping"]}
        new = [k for k in low if k not in alerted]
        if new:
            names = "; ".join(f"{low[k]['material']} {low[k]['name']} {low[k]['color']} (~{low[k]['grams']} g)"
                              for k in new)
            notify(self.cfg, f"🛒 Queda poco filamento: {names}. Mira la lista de la compra en el móvil (ACE → Stock).")
        self._low_alerted = sorted(k for k in alerted | set(new) if k in low)  # a colour that got stock again leaves
        if stock.get("alerted") != self._low_alerted:
            stock["alerted"] = self._low_alerted
            homeassist.save_json(os.path.join(self.cfg["saved_dir"], "stock.json"), stock)

    def _tell_waiting(self):
        """Once: the grams of a finished print that could not be taken off any spool."""
        news = self.spools.news()
        known = "; ".join(f"{w['grams']:.0f} g de la ranura {w['slot']} ({w['name']})" for w in news if w["slot"])
        lost = "; ".join(f"{w['grams']:.0f} g de {w['type'] or 'filamento'} ({w['name']})" for w in news if not w["slot"])
        if known:
            notify(self.cfg, f"⏳ Sin restar en Spoolman, porque la ranura no tenía bobina enlazada: {known}. Elígela en "
                             "la página (✏️ Editar ranuras) y se restan.")
        if lost:
            notify(self.cfg, f"⚠️ Sin restar en Spoolman, porque no sé de qué ranura salieron: {lost}. Réstalos a mano.")

    def _use_spool(self, spool_id: int, grams: float):
        """Takes the grams off the spool in Spoolman. SpoolGone when it is not there, checked against its list: a 404
        alone could also be a wrong address."""
        try:
            self.ha.spoolman("PUT", f"/spool/{spool_id}/use", {"use_weight": grams})
        except homeassist.HAError as e:
            if e.code == 404:
                every = self.ha.spoolman("GET", "/spool?allow_archived=true")
                if isinstance(every, list) and all(s.get("id") != spool_id for s in every):
                    raise spools.SpoolGone(str(e))
            raise

    def ace_autolink(self, stock: dict):
        """A spool loaded in (or taken out of) an ACE slot gets linked to its Spoolman spool on its own."""
        try:
            status = self.printer_status(max_age=60)
        except Exception:
            return
        if not status.get("online") or not status.get("slots"):
            return
        if set(self.spools.links().values()) - {v["id"] for v in stock.get("spools") or []}:
            # A linked spool is missing: deleted, or just added and this copy is older. Only a fresh list can tell.
            stock = self.stock(max_age=0)
            if stock.get("offline") or time.time() - float(stock.get("t") or 0) > 60:
                return
        seen = self.spools.ace_seen()
        for slot, spool_id, text in ace_watch.auto_links(status, seen, self.spools.links(), stock.get("spools") or []):
            if spool_id is not None:
                self.spools.link(int(slot), spool_id)
                view = next((v for v in stock["spools"] if v["id"] == spool_id), None)
                if view:
                    self._settle(int(slot), view)
                self._printer_cache = (0.0, None)
            if text and seen:  # the first look only links: what was loaded before is not news
                notify(self.cfg, text + ".")
            if text:
                log(text)
        self.spools.set_ace_seen(ace_watch.slot_states(status))

    def publish_sensors(self):
        if not (self.ha.configured and self.cfg.get("ha_sensors", True)):
            return
        try:
            status = self.printer_status(max_age=30)
        except Exception:
            status = None
        with EVENTS_LOCK:
            last = EVENTS[-1]["text"] if EVENTS else ""
        try:
            self.ha_sensors.publish(status, last)
        except homeassist.HAError as e:
            if time.time() - getattr(self, "_ha_error_t", 0) > 3600:  # once an hour in the log, not every minute
                self._ha_error_t = time.time()
                log(f"  (Home Assistant: {e})")

    def _slot_left(self) -> dict:
        """{slot: grams left}: Spoolman's for linked slots, the typed grams for the others."""
        left = self.spools.remaining()
        links = self.spools.links()
        if links and self.stock(max_age=300):
            for slot, spool_id in links.items():
                view = self.stock_view(spool_id)
                if view:
                    left[slot] = view["left"]
        return left

    def _spares(self, slot: str, ace_slots: list) -> list:
        """[(text, grams)] spools of the same material and colour as `slot` that are not in it (Spoolman)."""
        stock = self.stock(max_age=300)
        if not stock:
            return []
        links = self.spools.links()
        view = self.stock_view(links.get(slot)) if slot in links else None
        ace = next((s for s in ace_slots if str(s["slot"]) == slot), None)
        material = view["material"] if view else (ace or {}).get("type", "")
        colour = view["color"] if view else (ace or {}).get("color", "")
        if not material or not colour:
            return []
        where = {v: k for k, v in links.items()}
        out = []
        for v in homeassist.same_kind(stock["spools"], material, colour, {links.get(slot)}):
            if v["left"] > 0:
                place = f"en la ranura {where[v['id']]}" if v["id"] in where else "de la estantería"
                out.append((f"la bobina {v['name']} {place}", v["left"]))
        return out

    def spool_shortage(self, job) -> list:
        """What the spools lack for this print (only for spools whose grams are known: typed or Spoolman). Spares of
        the same material and colour make it a note (sent as a notice) instead of a problem."""
        try:
            left = self._slot_left()
            if not left or not job.get("_gcode"):
                return []
            grams = spools.gcode_grams(job["_gcode"])
            status = self.printer_status(max_age=30)
            ace = [ac.AceSlot(s["slot"] - 1, s["loaded"], s["type"], ac.rgb_from_hex(s["color"])) for s in status["slots"]]
            if job.get("_chosen_slots") and job.get("_paint") and ace:
                mapping = self.chosen_mapping(job, ace)
            elif job.get("_mapping"):
                mapping = job["_mapping"]
            elif job.get("_paint") and ace:
                slot = job["_recipe"].get("slot")
                mapping = ac.auto_slot_mapping(job["_paint"], ace, prefer_slot=int(slot) - 1 if slot else None)
            else:
                return []
            problems, notes = self.spools.shortage(grams, mapping, left, lambda s: self._spares(s, status["slots"]))
            for note in notes:
                notify(self.cfg, f"🧵 {job.get('file', '')}: {note}.")
            return problems
        except Exception:
            return []

    def orca_check(self, body: dict) -> dict:
        """For Orca's print dialog (orca_bridge): the slots a print uses with the grams it takes and what they hold,
        the problems (a slot runs out) and notes (a spare of the same colour to swap in), Spoolman's shopping list
        and what this month cost so far."""
        grams, mapping = orca_bridge.grams_of(body), orca_bridge.mapping_of(body)
        self._orca_want = (time.time(), sum(grams))
        try:
            status = self.printer_status(max_age=30)
        except Exception as e:  # an expired token or the cloud down: still the cost and this month, with the reason
            status, failed = {"slots": []}, str(e)
        else:
            failed = ""
        left = self._slot_left()
        for s in status["slots"]:
            s["left"] = left.get(str(s["slot"]))
        problems, notes = self.spools.shortage(grams, mapping, left, lambda s: self._spares(s, status["slots"]))
        humid = ace_watch.humidity_warnings(status, {m["ams_index"] + 1 for m in mapping})
        notes += [h["text"] for h in humid]
        if failed:
            notes.insert(0, "⚠️ " + failed)
        stock = self.stock(max_age=300) or {}
        return {"cost": self.print_cost(grams, mapping, status["slots"]), "humid": bool(humid),
                "slots": orca_bridge.slot_lines(status["slots"], self.spools.need(grams, mapping)),
                "problems": problems, "notes": notes,
                "shopping": [f"{g['material']} {g['name']} (~{g['grams']:.0f} g)" for g in stock.get("shopping") or []],
                "spoolman": bool(stock) and not stock.get("offline"), "month": self.month_spending()}

    def print_cost(self, grams: list, mapping: list, slots: list):
        """What a print's filament costs with the prices per material (text such as "1,70 €"), or None when a
        filament has no slot or its material no price."""
        types = {s["slot"]: s.get("type") or "" for s in slots}
        slot_of = {m["paint_index"]: m["ams_index"] + 1 for m in mapping}
        usage = []
        for i, g in enumerate(grams):
            if g > 0:
                if not types.get(slot_of.get(i)):
                    return None
                usage.append({"type": types[slot_of[i]], "grams": g})
        price = library.cost(usage, self.library.prices())
        return library.money(price) if price is not None else None

    def month_spending(self):
        """This month's line of printer_spending once it was worked out (it reads many pages of the history), or None
        while a thread works it out for the next time."""
        stamp, cached = getattr(self, "_spending_cache", (0.0, None))
        if cached is None or time.time() - stamp >= 300:
            if not getattr(self, "_spending_busy", False):
                self._spending_busy = True

                def work():
                    try:
                        self.printer_spending()
                    except Exception as e:
                        log(f"  (gasto del mes para Orca: {e})")
                    finally:
                        self._spending_busy = False
                threading.Thread(target=work, daemon=True).start()
            if cached is None:
                return None
        month = datetime.now().strftime("%Y-%m")
        return next((m for m in self.library.spending(cached, 1) if m["month"] == month),
                    {"month": month, "prints": 0, "grams": 0.0, "cost": library.money(0.0), "unpriced": 0})

    on_token = None  # the window sets it to save a token Orca handed over

    def set_token(self, token: str):
        """Uses this Anycubic token from now on (no restart needed)."""
        self.cfg["anycubic_token"] = token
        self.cloud = ac.Client(token)
        self._printer_cache = (0.0, None)

    def orca_login(self, body: dict) -> dict:
        """Orca's Anycubic token (it holds it in memory until its printer preset is saved, and a new login there
        expires this server's): taken when it works and is not the one in use."""
        token = str(body.get("token") or "").strip()
        if len(token) < 20 or token == self.cfg.get("anycubic_token"):
            return {"ok": True, "changed": False}
        try:
            ac.Client(token).list_printers()
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self.set_token(token)
        log("🔑 Token de Anycubic tomado de Orca")
        if self.on_token:
            self.on_token(token)
        return {"ok": True, "changed": True}

    def orca_review(self, body: dict) -> dict:
        """For the Orca plugin (orca_plugin/kobra4_review_any.py): the same review as before a print from the phone, of
        the G-code Orca just sliced. The G-code carries Orca's edited settings, which are the reference here."""
        path = str(body.get("gcode") or "")
        if not path.lower().endswith(".gcode") or not os.path.isfile(path):
            return {"ok": False, "error": "No encuentro el G-code laminado"}
        self._orca_gcodes = [path] + [p for p in self._orca_gcodes if p != path][:19]
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        settings = self.review_settings()
        checks = gcode_check.review(lines, settings["vfa_bands"], settings["materials"], {})
        fix = {k: str(v) for k, v in gcode_check.fixes(checks).items()}
        return {"ok": True, "checks": [{k: c.get(k) for k in ("level", "title", "detail", "fix_label")} for c in checks],
                "fix": fix, "warns": sum(c["level"] == "warn" for c in checks), "slots": gcode_check.used_slots(lines)}

    def orca_spools(self, body: dict) -> dict:
        """For the Orca plugin: Spoolman's filaments in stock with what a filament preset needs and the calibration
        saved for the printer preset `body["printer"]` (orca_presets)."""
        if not self.ha.spoolman_ready:
            return {"ok": False, "error": "Spoolman no está configurado en Kobra4Server."}
        try:
            spools = self.ha.spoolman("GET", "/spool?allow_archived=false") or []
        except homeassist.HAError as e:
            return {"ok": False, "error": f"No llego a Spoolman: {e}"}
        return {"ok": True, "filaments": orca_presets.filament_entries(spools, self.library.prices(),
                                                                       str(body.get("printer") or ""))}

    def orca_calibration(self, body: dict) -> dict:
        """For the Orca plugin: saves the calibration of a filament preset (flow ratio, pressure advance, max volumetric
        speed) to its Spoolman filament, in the section of the printer preset it was calibrated on."""
        if not self.ha.spoolman_ready:
            return {"ok": False, "error": "Spoolman no está configurado en Kobra4Server."}
        try:
            filament_id = int(body.get("filament_id"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "Elige un perfil de filamento «Spoolman · …» para guardar su calibración."}
        values = {k: v for k, v in (body.get("values") or {}).items() if k in orca_presets.CAL_KEYS}
        if not values:
            return {"ok": False, "error": "No hay valores de calibración que guardar."}
        try:
            filament = self.ha.spoolman("GET", f"/filament/{filament_id}")
            if not orca_presets.ensure_field(self.ha.spoolman):
                return {"ok": False, "error": "Este Spoolman no deja crear el campo «Ajustes de Orca»."}
            extra = orca_presets.with_calibration(filament, str(body.get("printer") or "*"), values)
            self.ha.spoolman("PATCH", f"/filament/{filament_id}", {"extra": {orca_presets.EXTRA_KEY: extra}})
        except homeassist.HAError as e:
            return {"ok": False, "error": f"No llego a Spoolman: {e}"}
        log(f"🎯 Calibración de Orca guardada en Spoolman (filamento {filament_id})")
        return {"ok": True, "saved": sorted(values)}

    def orca_sent(self, body: dict) -> dict:
        """Orca sent a print to the Kobra 4: remember its slots, so its grams come off the right spools, and keep its
        G-code in Mis impresiones."""
        name = str(body.get("name") or "")
        self.spools.remember(name, orca_bridge.mapping_of(body))
        self._printer_cache = (0.0, None)
        (asked, grams), self._orca_want = self._orca_want, (0.0, 0.0)
        if time.time() - asked < ORCA_FRESH:
            threading.Thread(target=self.save_from_orca, args=(name, grams), daemon=True).start()
        return {"ok": True}

    def save_from_orca(self, name: str, grams: float):
        """A copy in Mis impresiones of the print Orca just sent, to print it again from the phone. Orca only tells its
        name and its grams (in the print dialog, just before), so its G-code is looked for among the sliced ones."""
        name = re.sub(r'[\\/:*?"<>|]', "_", name[:-6] if name.lower().endswith(".gcode") else name).strip(" .")
        if not name or grams <= 0 or "calib" in name.lower():  # nobody prints a calibration again
            return
        job = {}
        try:
            source = orca_bridge.pick_gcode(self._orca_gcodes + orca_bridge.gcode_files(), grams)
            if not source:
                log(f"⭐ {name}: no encuentro su G-code en Orca, así que no queda en Mis impresiones")
                return
            folder = new_folder(os.path.join(self.cfg["work_dir"], "gcode"))
            gcode = os.path.join(folder, name + ".gcode")
            shutil.copyfile(source, gcode)
            job.update(id=os.path.basename(folder), file=name + ".gcode", _model="",
                       _recipe={"auto_leveling": bool(self.cfg.get("auto_leveling"))})
            summary = self.read_sliced(job, gcode)
            quality = str(self.gcode_config(job).get("print_settings_id") or "").strip('"').split(" @")[0]
            job["recipe"] = " · ".join(x for x in ("OrcaSlicer", quality) if x)
            self.save_to_library(job, summary)
            if job.get("_saved"):
                self.library.mark_printed(job["_saved"])
                log(f"⭐ {name}, mandada desde Orca, guardada en Mis impresiones")
        except Exception as e:  # the print is already on its way: this copy is only an extra
            log_exception(f"guardar {name} de Orca", e)
        finally:
            self._drop_gcode(job)

    def _monitor(self):
        """Watches the printer once a minute: the "finished" notification (with a camera photo and what is next in
        the queue), the camera photos while printing, and the grams taken off the spools."""
        last = None  # (job id, status) seen while the job was running
        while not self.closed.wait(60):
            try:
                printer = resolve_printer(self.cloud, self.cfg)
                projects = self.cloud.list_projects()
                job = ac.latest_job(projects, printer.id)
            except Exception:
                continue
            if job:  # first: the notice must not wait for a Home Assistant or Spoolman that does not answer
                try:
                    last = self._watch_job(job, last)
                except Exception as e:
                    last = None if job["status"] in ac.JOB_DONE else last
                    log_exception("aviso", e)
            try:
                if self.spools.account(projects, lambda: self.printer_status(max_age=300)["slots"],
                                       self.ha.spoolman_ready):
                    self._printer_cache = (0.0, None)
            except Exception as e:
                log_exception("bobinas", e)
            for task in (self.spoolman_tick, self.publish_sensors):
                try:
                    task()
                except Exception as e:
                    log_exception(task.__name__, e)

    def _watch_job(self, job: dict, last):
        """The photos while it prints and the notice when it ends. last: the job seen running; returns the new one."""
        seen = last
        if job["status"] not in ac.JOB_DONE:
            seen = (job["id"], job["status"])
            every = FAIL_EVERY if self.cfg.get("fail_watch") else PHOTO_EVERY
            if self._first_layer_done(job) and self.cfg.get("first_layer_photo", True):
                threading.Thread(target=self.first_layer_notice, args=(job,), daemon=True).start()
            elif job["status"] in ac.JOB_ACTIVE and time.time() - getattr(self, "photo_time", 0) >= every:
                self._photo_later((job["id"], job["name"]))
        elif last and last[0] == job["id"]:
            seen = None
            self._history_cache = (0.0, None)
            self.fail_alert = None
            try:  # the real piece, if the camera answers
                picture = self.take_photo((job["id"], job["name"]))
            except Exception as e:
                picture = ""
                log_exception("foto final", e)
            page = self.photo_page(job["id"]) if picture else ""
            picture = self.notice_photo(picture) or self.picture_of(job["name"])
            nxt = self.queue_items()[:1]
            after = (f" Siguiente en la cola: {nxt[0]['name']}. Cuando la cama esté libre, imprímela desde el "
                     "móvil (Mis impresiones → Cola).") if nxt else ""
            if job["status"] == 2:
                notify(self.cfg, f"🎉 Impresión terminada: {job['name']}.{after}", picture, camera=True, page=page)
            else:
                reason = job.get("reason") or ""
                how = "cancelada a mano" if reason == ac.BY_HAND else "cancelada" if reason else "cancelada o fallida"
                why = f" Motivo: {reason}." if reason and reason != ac.BY_HAND else ""
                notify(self.cfg, f"⏹️ Impresión {how}: {job['name']}.{why}{after}", picture, camera=True,
                       page=page)
            # after the notice, never before; with its photos on, that notice already had this one
            if self.local_camera.gives_photos and self.local_camera.settings.get("notify") and not self.local_camera.takes_photos:
                threading.Thread(target=self.local_camera_notice, args=(job["name"],), daemon=True).start()
        return seen

    def local_camera_notice(self, name: str):
        """The local camera's photo when a print ends, in a notification of its own (ntfy takes one picture each)."""
        try:
            picture = os.path.join(self.cfg["work_dir"], "camara_local.jpg")
            os.makedirs(self.cfg["work_dir"], exist_ok=True)
            data = self.local_camera.photo()
            with open(picture + ".tmp", "wb") as f:
                f.write(data)
            os.replace(picture + ".tmp", picture)
            picture = self.local_camera.crop(picture, os.path.join(self.cfg["work_dir"], "camara_local_recorte.jpg"))
        except local_camera.CameraError as e:
            return log(f"📹 Aviso sin la foto de la cámara local: {e}")
        except Exception as e:
            return log_exception("foto de la cámara local", e)
        notify(self.cfg, f"📹 Cámara local al terminar: {name}.", picture, page="/localcam")

    def _first_layer_done(self, job: dict) -> bool:
        """True once per print, when the printer starts the second layer. Never for a print whose first layer was not
        seen (the server started later)."""
        if job.get("layer", -1) < 2:
            if job["id"] != self._layer_told and job.get("progress", -1) < 5:
                self._layer_wait = job["id"]
            return False
        if self._layer_wait != job["id"]:
            return False
        self._layer_wait, self._layer_told = None, job["id"]
        return True

    def first_layer_notice(self, job: dict):
        """A photo of the first layer, where most prints that go wrong are stopped, with the buttons to do it."""
        album = (job["id"], job["name"])
        picture = self.take_photo(album)
        if not picture and not self.closed.wait(20):  # another photo was being taken, or the camera did not answer
            picture = self.take_photo(album) or (self.photo_path() if self.photo(60) else "")
        page = self.photo_page(job["id"], near=os.path.isfile(self.near_path())) if picture else ""
        if picture and os.path.isfile(self.near_path()):
            picture = self.near_path()
        picture = self.notice_photo(picture)
        what = "Mira la foto (tócala para ampliarla): si no ha pegado bien, páusala o detenla." if picture else \
            "No he podido sacar la foto: mírala en la cámara."
        notify(self.cfg, f"🧱 Primera capa terminada: {job['name']}. {what}", picture, camera=True, controls=True,
               page=page)

    # ---- Working copies ----

    def _housekeeping(self):
        while True:
            try:
                freed = self.clean_work()
                if freed:
                    log(f"🧹 Borradas las copias de trabajo de más de {WORK_DAYS} días: {freed / 1e6:.0f} MB")
            except Exception as e:
                log_exception("limpieza", e)
            if self.closed.wait(86400):
                return

    def clean_work(self) -> int:
        """Deletes the working copies untouched for WORK_DAYS: the models received (entrada) and the G-code and pictures
        of old jobs. Never what a job of the list still uses, Mis impresiones or the user's own files (they are
        elsewhere). Returns the bytes freed."""
        limit, freed = time.time() - WORK_DAYS * 86400, 0
        with self.lock:
            used = [os.path.abspath(p) for j in self.history for p in (j.get("_model"), j.get("_gcode"), j.get("_preview"))
                    if p]
        for kind in ("entrada", "previews") if self.cfg.get("keep_gcode") else ("entrada", "gcode", "previews"):
            base = os.path.abspath(os.path.join(self.cfg["work_dir"], kind))
            for name in os.listdir(base) if os.path.isdir(base) else ():
                path = os.path.join(base, name)
                if any(u == path or u.startswith(path + os.sep) for u in used):
                    continue
                try:
                    files = [os.path.join(d, f) for d, _, names in os.walk(path) for f in names] or [path]
                    if max(os.path.getmtime(p) for p in files + [path]) >= limit:
                        continue
                    size = sum(os.path.getsize(p) for p in files)
                    if os.path.isdir(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                    freed += size
                except OSError:  # open in another program: next time
                    continue
        return freed

    def picture_of(self, gcode_name: str) -> str:
        """The picture of the printer's job when this server sent it (the model as sliced), for the notification."""
        printing = getattr(self, "_printing", None) or {}
        name = gcode_name[:-6] if gcode_name.lower().endswith(".gcode") else gcode_name
        if printing.get("preview") and os.path.isfile(printing["preview"]) and printing.get("name") == name:
            return printing["preview"]
        for entry in self.library.entries()[:10]:
            if os.path.splitext(entry.get("gcode") or "")[0] == name and entry.get("preview"):
                return self.library.preview_path(entry["id"])
        return ""

    def add(self, model_path: str, options, action: str, source: str) -> dict:
        """options: a recipe name, or a dict of phone choices (see resolve_recipe)."""
        options = {"recipe": options} if isinstance(options, str) else dict(options)
        recipe = resolve_recipe(self.cfg, options)
        job = {"id": f"{time.time():.3f}", "file": os.path.basename(model_path),
               "recipe": options.get("recipe") or recipe_label(recipe), "action": action, "source": source,
               "state": "En cola", "detail": "", "time": datetime.now().strftime("%H:%M"), "ready": False,
               "_recipe": recipe, "_model": model_path, "_gcode": "", "_named": bool(options.get("recipe")),
               "_options": options,
               "own_recipe": options.get("recipe") if any(r["name"] == options.get("recipe")
                                                          for r in load_user_recipes(self.cfg)) else ""}
        with self.lock:
            self.history.insert(0, job)
            for old in self.history[30:]:
                self._drop_gcode(old)
            del self.history[30:]
        self.queue.put(("run", job))
        return job

    def find(self, job_id: str):
        with self.lock:
            return next((j for j in self.history if j["id"] == job_id), None)

    def act(self, job_id: str, action: str, slots: dict = None, values: dict = None, pick: list = None,
            name: str = "", force: bool = False):
        """The phone's answer to a sliced preview: print, upload or discard. `slots` maps each of the model's colours
        (paint index) to the ACE slot (1-8) to print it with, as chosen on the phone."""
        job = self.find(job_id)
        if job is None or not job["ready"]:
            raise ValueError("Ese trabajo ya no está esperando")
        if action == "keep":
            self.keep_in_recipe(job, name)
            return job
        if action == "print" and slots:
            job["_chosen_slots"] = {int(k): int(v) for k, v in slots.items() if str(v).isdigit()}
            status = self.printer_status(max_age=10)
            ace = [ac.AceSlot(x["slot"] - 1, x["loaded"], x["type"], ac.rgb_from_hex(x["color"])) for x in status["slots"]]
            if ace:
                self.chosen_mapping(job, ace)  # refuse a wrong choice now, while the job still waits
        if action == "print" and not force:
            short = self.spool_shortage(job)
            if short:
                raise ValueError(f"{SHORT}: " + "; ".join(short) + ".")
        with self.lock:
            job["ready"] = False
        if action in ("fix", "retune"):
            try:
                if action == "retune":
                    return self.fix_and_reslice(job, values or {})
                return self.fix_and_reslice(job, None, [int(i) for i in pick] if isinstance(pick, list) else None)
            except ValueError:
                with self.lock:
                    job["ready"] = True
                raise
        if action == "discard":
            self._drop_gcode(job)
            self._set(job, "Descartado")
            return job
        if action not in ("print", "upload"):
            raise ValueError("Acción desconocida")
        job["action"] = action
        self._set(job, "En cola")
        self.queue.put(("send", job))
        return job

    def _set(self, job, state, detail=None):
        with self.lock:
            job["state"] = state
            if detail is not None:
                job["detail"] = detail

    def _drop_gcode(self, job):
        if job.get("_gcode") and not self.cfg.get("keep_gcode", False):
            try:
                os.remove(job["_gcode"])
            except OSError:
                pass
        job["_gcode"] = ""

    def _worker(self):
        while True:
            kind, job = self.queue.get()
            try:
                if kind == "run":
                    self.run(job)
                else:
                    self.send(job)
            except Exception as e:  # keep the worker alive whatever happens
                self._set(job, "Error", str(e))
                notify(self.cfg, f"❌ {job['file']}: {e}")
                if not isinstance(e, (ac.CloudError, slicing.SliceError, ValueError)):
                    log_exception(f"trabajo {job['file']}", e)
                self._drop_gcode(job)
                move_done(self.cfg, job["_model"], ok=False)

    def printer_status(self, max_age: float = 8.0) -> dict:
        """The printer and its ACE slots, cached briefly so that the phone page can poll it."""
        stamp, cached = self._printer_cache
        if cached is not None and time.time() - stamp < max_age:
            return cached
        printer = resolve_printer(self.cloud, self.cfg)
        info = self.cloud.printer_info(printer.id)
        slots = ac.parse_ace_slots(info)
        nozzle, bed = ac.temperatures(info)
        status = {"id": printer.id, "name": printer.name, "online": printer.online, "busy": printer.busy,
                  "nozzle": nozzle, "bed": bed, "job": None, "ace": ac.parse_ace_units(info, printer.online),
                  "slots": [{"slot": s.index + 1, "loaded": s.loaded, "type": s.material_type,
                             "color": "#" + "".join(f"{c:02X}" for c in s.rgb)} for s in slots]}
        left = self._slot_left()
        links = self.spools.links()
        for s in status["slots"]:
            s["left"] = left.get(str(s["slot"]))
            s["spool"] = links.get(str(s["slot"]))
        status["fail"] = self.fail_state()
        status["humid"] = ace_watch.humidity_warnings(status)
        if printer.busy:
            try:
                job = ac.latest_job(self.cloud.list_projects(), printer.id)
            except ac.CloudError:
                job = None
            if job and ac.job_state(job):
                job["state"] = ac.job_state(job)
                status["job"] = job
        self._printer_cache = (time.time(), status)
        return status

    def control(self, action: str) -> dict:
        """Pause, resume or stop the printer's current job."""
        if action not in ac.JOB_ORDERS:
            raise ValueError("Acción desconocida")
        status = self.printer_status(max_age=0)
        if not status.get("job"):
            raise ValueError("La impresora no tiene ningún trabajo en marcha")
        self.cloud.send_order(ac.job_order(status["id"], status["job"]["id"], action))
        self._printer_cache = (0.0, None)
        log({"pause": "⏸️ Impresión en pausa", "resume": "▶️ Impresión reanudada",
             "stop": "⏹️ Impresión detenida"}[action] + f": {status['job']['name']}")
        return {"ok": True}

    def printer_history(self, page: int = 1) -> dict:
        """The printer's jobs, newest first, 20 at a time (all the way back, including ones sent from Slicer Next or
        the app)."""
        stamp, cached = self._history_cache
        if page == 1 and cached is not None and time.time() - stamp < 30:
            return cached
        printer = resolve_printer(self.cloud, self.cfg)
        projects = self.cloud.list_projects(page, 20)
        projects = projects if isinstance(projects, list) else []
        prices, items = self.library.prices(), []
        for p in projects:
            if not isinstance(p, dict) or str(p.get("printer_id")) != printer.id:
                continue
            item = ac.project_summary(p)
            used = library.project_usage(p)
            if used:
                item["grams"] = round(sum(u["grams"] for u in used["usage"]), 1)
                price = library.cost(used["usage"], prices)
                if price is not None:
                    item["cost"] = library.money(price)
            items.append(item)
        result = {"items": items, "more": len(projects) == 20}
        if page == 1:
            self._history_cache = (time.time(), result)
        return result

    def printer_spending(self, months: int = 6) -> list:
        """What the filament of each of the last months cost, from the printer's whole history (prints sent from here,
        Slicer Next, the app or the printer's USB). Cached for five minutes: it reads many pages of the history."""
        stamp, cached = getattr(self, "_spending_cache", (0.0, None))
        if cached is not None and time.time() - stamp < 300:
            return self.library.spending(cached, months)
        printer = resolve_printer(self.cloud, self.cfg)
        year, month = datetime.now().year, datetime.now().month - (months - 1)
        while month <= 0:
            month, year = month + 12, year - 1
        first = datetime(year, month, 1).timestamp()  # the first day of the oldest month shown
        prints = []
        for page in range(1, 31):
            projects = self.cloud.list_projects(page, 20)
            projects = projects if isinstance(projects, list) else []
            for p in projects:
                if isinstance(p, dict) and str(p.get("printer_id")) == printer.id:
                    used = library.project_usage(p)
                    if used:
                        prints.append(used)
            oldest = min((int(p.get("create_time") or 0) for p in projects if isinstance(p, dict)), default=0)
            if len(projects) < 20 or oldest < first:
                break
        self._spending_cache = (time.time(), prints)
        return self.library.spending(prints, months)

    def _unit(self, status: dict, index: int) -> dict:
        unit = next((u for u in status["ace"] if u["index"] == index), None)
        if unit is None:
            raise ValueError("Esa unidad ACE no existe")
        return unit

    def dry(self, unit_index: int, temp: int, minutes: int) -> dict:
        status = self.printer_status(max_age=0)
        if not status["online"]:
            raise ValueError("La impresora está apagada o sin conexión")
        unit = self._unit(status, unit_index)
        if minutes and not (35 <= temp <= 70 and 30 <= minutes <= 24 * 60):
            raise ValueError("Temperatura entre 35 y 70 °C y tiempo entre 30 min y 24 h")
        self.cloud.send_order(ac.ace_drying_order(status["id"], unit["id"], temp, minutes))
        self._printer_cache = (0.0, None)
        log(f"♨️ Secado del ACE {unit_index + 1}: " + (f"{temp} °C durante {minutes // 60} h {minutes % 60} min"
                                                        if minutes else "parado"))
        return {"ok": True}

    def set_slot(self, slot: int, material: str, colour: str) -> dict:
        """slot: 1-based across all ACE units."""
        material = (material or "").strip()
        if not material or len(material) > 20:
            raise ValueError("Material no válido")
        status = self.printer_status(max_age=0)
        unit = self._unit(status, (slot - 1) // 4)
        self.cloud.send_order(ac.ace_slot_order(status["id"], unit["id"], (slot - 1) % 4, material,
                                                ac.rgb_from_hex(colour)))
        self._printer_cache = (0.0, None)
        log(f"🎨 Ranura {slot}: {material} {colour}")
        return {"ok": True}

    def cloud_files(self, page: int = 1) -> dict:
        files = self.cloud.list_files(page, 20)
        with self.lock:
            self._cloud_files = {**getattr(self, "_cloud_files", {}), **{f["id"]: f for f in files}}
        store = {}
        if page == 1:
            try:
                store = self.cloud.user_store()
            except ac.CloudError:
                pass
        return {"files": files, "store": store, "more": len(files) == 20}

    def cloud_delete(self, file_id: int) -> dict:
        self.cloud.delete_files([file_id])
        name = getattr(self, "_cloud_files", {}).get(file_id, {}).get("name", file_id)
        log(f"🗑️ Borrado de la nube: {name}")
        return {"ok": True}

    def cloud_print(self, file_id: int, options: dict) -> dict:
        """Prints a G-code that is already in the user's cloud, keeping it there."""
        info = getattr(self, "_cloud_files", {}).get(file_id)
        if not info:
            raise ValueError("Vuelve a cargar la lista de la nube")
        if not info["printable"]:
            raise ValueError("Ese archivo no está laminado: usa «Laminar» para prepararlo")
        status = self.printer_status(max_age=0)
        check_printer_free(status)
        slots = [ac.AceSlot(s["slot"] - 1, s["loaded"], s["type"], ac.rgb_from_hex(s["color"])) for s in status["slots"]]
        slot = options.get("slot")
        slot = int(slot) if slot not in (None, "", "auto") else None
        mapping = []
        if slots:
            paint = ac.remote_paint_info(info["url"]) if info.get("url") else []
            if paint:
                mapping = ac.auto_slot_mapping(paint, slots, prefer_slot=slot - 1 if slot else None)
            elif slot:
                chosen = next((s for s in slots if s.index == slot - 1 and s.loaded), None)
                if chosen is None:
                    raise ValueError(f"La ranura {slot} del ACE está vacía")
                mapping = [{"paint_index": 0, "ams_index": chosen.index, "material_type": chosen.material_type,
                            "paint_color": list(chosen.rgb), "ams_color": list(chosen.rgb)}]
        self.cloud.start_print(status["id"], file_id, mapping, timelapse=bool(options.get("timelapse")),
                               auto_leveling=bool(options.get("level")), delete_after=False,
                               vibration_compensation=bool(options.get("vibration")),
                               flow_calibration=bool(options.get("flow")))
        self.spools.remember(info["name"], mapping)
        self._printer_cache = (0.0, None)
        slots_text = ", ".join(f"ranura {m['ams_index'] + 1}" for m in mapping) or "sin ACE"
        notify(self.cfg, f"🖨️ {info['name']} (de la nube) imprimiéndose en {status['name']} ({slots_text})")
        return {"ok": True, "slots": slots_text}

    def cloud_model(self, file_id: int) -> str:
        """Downloads a model (STL, 3MF…) kept in the cloud, to slice it like an uploaded one."""
        info = getattr(self, "_cloud_files", {}).get(file_id)
        if not info or not info.get("url"):
            raise ValueError("Vuelve a cargar la lista de la nube")
        name = os.path.basename(info["name"]) or "modelo.stl"
        if not name.lower().endswith(UPLOAD_EXTENSIONS):
            raise ValueError("Ese archivo no es un modelo que se pueda laminar")
        folder = new_folder(os.path.join(self.cfg["work_dir"], "entrada"))
        path = os.path.join(folder, name)
        with urllib.request.urlopen(info["url"], timeout=120) as resp, open(path, "wb") as f:
            shutil.copyfileobj(resp, f)
        return path

    def camera(self) -> dict:
        status = self.printer_status(max_age=30)
        answer = self.cloud.send_order(ac.camera_open_order(status["id"]))
        session = ac.camera_session(answer)
        if session is None:
            raise ac.CloudError("La nube no dio acceso a la cámara")
        return session

    def run(self, job):
        cfg, recipe = self.cfg, job["_recipe"]
        slots = None
        if job["action"] == "print" or recipe.get("filament") == "auto" or recipe.get("slot"):
            self._set(job, "Comprobando impresora")
            status = self.printer_status(max_age=0)
            slots = status["slots"]
            if job["action"] == "print":
                check_printer_free(status)
        project = slicing.project_filaments(job["_model"])
        if len(project) > 1:
            if slots is None:
                self._set(job, "Comprobando impresora")
                slots = self.printer_status(max_age=0)["slots"]
            self.plan_multicolour(job, project, slots)
        elif recipe.get("filament") == "auto":
            loaded = [s for s in (slots or []) if s["loaded"]]
            chosen = next((s for s in loaded if s["slot"] == recipe.get("slot")), None) if recipe.get("slot") else \
                (loaded[0] if loaded else None)
            if chosen is None:
                raise ValueError("Elige un filamento: no hay ninguna ranura del ACE cargada" if not recipe.get("slot")
                                 else f"La ranura {recipe['slot']} del ACE está vacía")
            catalog = slicing.kobra4_catalog(cfg["profiles_dir"])
            recipe["filament"] = slicing.pick_filament(catalog, recipe["printer"], chosen["type"])
            recipe["slot"] = chosen["slot"]
            recipe["color"] = chosen["color"]
            if not job.get("_named"):
                with self.lock:
                    job["recipe"] = recipe_label(recipe)

        self._set(job, "Laminando")
        gcodes = slicing.slice_model(cfg["orca_path"], cfg["profiles_dir"], job["_model"], recipe,
                                     os.path.join(cfg["work_dir"], "gcode", job["id"]), all_beds=True)
        move_done(cfg, job["_model"], ok=True)
        beds = [job]
        if len(gcodes) > 1:
            # The parts do not fit on one bed: one job per bed. Only the first one prints straight away; the next ones
            # wait on the phone until the bed is cleared.
            name = job["file"]
            with self.lock:
                job["file"] = f"{name} · cama 1 de {len(gcodes)}"
                at = self.history.index(job) if job in self.history else 0
                for n in range(2, len(gcodes) + 1):
                    extra = dict(job, id=f"{job['id']}-{n}", file=f"{name} · cama {n} de {len(gcodes)}",
                                 state="En cola", detail="", ready=False, preview=False, _preview="",
                                 action="upload" if job["action"] == "upload" else "preview",
                                 _mapping=list(job.get("_mapping") or []))
                    self.history.insert(at + n - 1, extra)
                    beds.append(extra)
        failed = None
        for bed, gcode in zip(beds, gcodes):
            try:
                self.finish_slice(bed, gcode, of=len(gcodes))
            except Exception as e:  # the other beds still get ready
                if bed is job:
                    failed = e
                else:
                    self._set(bed, "Error", str(e))
        if failed:
            raise failed
        if len(gcodes) > 1 and job["action"] == "print":
            notify(cfg, f"🛏️ {name}: las piezas no caben juntas. Se imprime la cama 1; las otras "
                        f"{len(gcodes) - 1} esperan en el móvil para cuando retires las piezas.")

    def finish_slice(self, job, gcode: str, of: int = 1):
        """A sliced G-code: estimates, picture, saved copy; then it waits on the phone (preview) or is sent."""
        cfg = self.cfg
        summary = self.read_sliced(job, gcode)
        if job.get("_before"):
            job["delta"] = compare_estimates(job["_before"], job["_est"])
        self.save_to_library(job, summary)
        warns = [c["title"] for c in job.get("checks") or [] if c.get("level") == "warn"]
        if job["action"] == "print" and warns:
            # "Imprimir ya" stops when the review finds something: the phone decides (print, fix, discard)
            with self.lock:
                job["action"] = "preview"
            self.propose_colours(job)
            with self.lock:
                job["ready"] = True
            self._set(job, "Listo", f"{summary} · no se ha impreso: revisa los avisos")
            notify(cfg, f"⚠️ {job['file']} laminado, pero no se imprime: la revisión del G-code ha encontrado "
                        f"{'; '.join(warns)}. Decide en el móvil: imprimir igual, arreglar y relaminar o descartar.",
                   job.get("_preview"))
            return
        if job["action"] == "preview":
            self.propose_colours(job)
            with self.lock:
                job["ready"] = True
            self._set(job, "Listo", summary)
            if of > 1 and not job["id"].count("-"):
                notify(cfg, f"✅ {job['file']} laminado ({summary}). Las piezas no caben juntas: van en {of} camas, "
                            "cada una es un trabajo en el móvil.", job.get("_preview"))
            elif of > 1:
                pass  # one notification for the whole model is enough
            elif job.get("changes"):
                left = f"quedan {len(warns)} aviso(s): {'; '.join(warns)}" if warns else "sin avisos"
                done = "; ".join(f"{c['label']} {c['old']} → {c['new']} {c['unit']}".strip()
                                 for c in job["changes"].values() if c["new"] != c["old"]) or "todo como el original"
                delta = f" ({job['delta']} frente a antes)" if job.get("delta") else ""
                notify(cfg, f"🔧 {job['file']} relaminado ({summary}{delta}). Cambiado: {done}. "
                            f"Revisión: {left}. Elige en el móvil si imprimirlo.", job.get("_preview"))
            else:
                notify(cfg, f"✅ {job['file']} laminado ({summary}). Elige en el móvil si imprimirlo.",
                       job.get("_preview"))
            return
        self._set(job, "Laminado", summary)
        self.send(job)

    def read_sliced(self, job, gcode: str) -> str:
        """Fills in the job from its G-code (review, picture, filament, colours) and adds what the cloud needs to it.
        Returns its line for the phone: time, grams and cost."""
        job["_gcode"] = gcode
        with open(gcode, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        block = ac.statistics_block(lines)
        if block:
            with open(gcode, "a", encoding="utf-8") as f:
                f.write(block)
        est = slicing.gcode_estimates(lines)
        self.review_gcode(job, lines)
        self.make_preview(job, gcode, lines)
        job["_usage"] = library.filament_usage(lines)
        price = library.cost(job["_usage"], self.library.prices())
        job["_paint"] = ac.read_paint_info(lines)
        grams = gcode_check._first_number(est.get("grams"))
        job["_est"] = {"seconds": duration_seconds(est.get("time", "")), "grams": grams, "price": price}
        return " · ".join(x for x in (est.get("time"), f"{est['grams']} g" if est.get("grams") else "",
                                      library.money(price) if price is not None else "") if x)

    def review_gcode(self, job, lines=None):
        """Checks the G-code before printing (flow, outer wall speed, tipping, seam); the phone shows the findings."""
        try:
            if lines is None:
                with open(job["_gcode"], encoding="utf-8", errors="replace") as f:
                    lines = f.readlines()
            settings = self.review_settings()
            checks = gcode_check.review(lines, settings["vfa_bands"], settings["materials"],
                                        self.profile_reference(job.get("_recipe") or {}))
            checks += overhangs.check(job.get("_model") or "", gcode_check._config(lines))
        except Exception as e:  # a review never stops a print
            log_exception(f"revisar {job['file']}", e)
            checks = []
        fix = gcode_check.fixes(checks)
        with self.lock:
            job["checks"] = checks
            job["can_fix"] = bool(fix) and bool(job.get("_model")) and os.path.isfile(job["_model"])
        warns = [c["title"] for c in checks if c["level"] == "warn"]
        if warns:
            log(f"⚠️ {job['file']}: {'; '.join(warns)}")

    def profile_reference(self, recipe: dict) -> dict:
        """The Kobra 4 printer and filament profiles chosen for a job, with the phone's changes: the review compares
        the G-code with them (a badly sliced 3MF shows up as a difference)."""
        try:
            if getattr(self, "_preset_index", None) is None:
                self._preset_index = slicing.index_presets(self.cfg["profiles_dir"])
            names = [f[0] for f in recipe.get("filaments") or []] or [recipe.get("filament")]
            out = {}
            if recipe.get("printer"):
                out.update(slicing.flatten_preset(recipe["printer"], self._preset_index))
            if names[0] and names[0] != "auto":
                out.update(slicing.flatten_preset(names[0], self._preset_index))
            out.update(recipe.get("overrides") or {})
            return {k: v for k, v in out.items() if k in gcode_check.PROFILE_KEYS}
        except Exception:  # no profiles (a saved print from another version...): the G-code's own settings
            return {}

    def review_settings(self) -> dict:
        return gcode_check.load_settings(self.cfg.get("review_path") or "")

    def set_review_settings(self, data: dict) -> dict:
        """Saves the user's VFA bands and reviews again the jobs waiting on the phone (in the background)."""
        clean = gcode_check.save_settings(self.cfg["review_path"], data)
        with self.lock:
            waiting = [j for j in self.history if j.get("ready") and j.get("_gcode") and os.path.isfile(j["_gcode"])]

        def again():
            for job in waiting:
                self.review_gcode(job)
        threading.Thread(target=again, daemon=True).start()
        return clean

    def fix_and_reslice(self, job, values: dict = None, pick: list = None):
        """Slices the model again with the settings the review suggests (they stay in the job's recipe). With
        `values` ({setting: value}), only for settings already changed this way: the phone's own value, or None to go
        back to the original. `pick`: the indices of the review's findings to fix (None = all). `changes` keeps, per
        setting, the original and the current value for the card."""
        if not job.get("_model") or not os.path.isfile(job["_model"]):
            raise ValueError("El modelo ya no está: vuelve a mandarlo")
        known = slicing.settings_schema()["options"]
        recipe = job["_recipe"]
        overrides = dict(recipe.get("overrides") or {})
        changes, orig = job.get("changes") or {}, job.get("_orig_override") or {}
        if values is None:
            checks = [c for i, c in enumerate(job.get("checks") or []) if pick is None or i in set(pick)]
            fix = {k: str(v) for k, v in gcode_check.fixes(checks).items() if k in known}
            if not fix:
                raise ValueError("No hay nada que arreglar")
            before = self.gcode_config(job)
            for k, v in fix.items():
                if k not in changes:
                    orig[k] = overrides.get(k)
                    changes[k] = {"label": known[k].get("label", k), "unit": known[k].get("sidetext", ""),
                                  "old": str(overrides.get(k, before.get(k, "")))}
                changes[k]["new"] = overrides[k] = v
        else:
            values = {k: v for k, v in values.items() if k in changes}
            if not values:
                raise ValueError("Nada que cambiar")
            for k, v in values.items():
                v = "" if v is None else str(v).strip()
                if not v:  # back to the original
                    if orig.get(k) is None:
                        overrides.pop(k, None)
                    else:
                        overrides[k] = orig[k]
                    changes[k]["new"] = changes[k]["old"]
                    continue
                low, high, num = known[k].get("min"), known[k].get("max"), gcode_check._first_number(v)
                numeric = known[k].get("type", "") in ("coFloat", "coFloats", "coInt", "coInts", "coPercent",
                                                         "coPercents", "coFloatOrPercent")
                if len(v) > 60 or (numeric and num is None) or (num is not None and (
                        (low is not None and num < low) or (high is not None and num > high))):
                    rng = f" (de {low if low is not None else '…'} a {high if high is not None else '…'})"
                    raise ValueError(f"{changes[k]['label']}: «{v}» no vale" + (rng if low is not None or high is not None else ""))
                changes[k]["new"] = overrides[k] = v
        recipe["overrides"] = overrides
        job["changes"], job["_orig_override"] = changes, orig
        job.setdefault("_before", job.get("_est"))  # to say how much the changes cost: against the first slice
        with self.lock:
            for other in [j for j in self.history if j["id"].startswith(job["id"] + "-")]:
                self._drop_gcode(other)  # the other beds of this model are sliced again too
                self.history.remove(other)
            job["file"] = job["file"].split(" · cama ")[0]
            job["recipe"] = job["recipe"] if job.get("_named") else recipe_label(recipe)
            job["checks"], job["can_fix"], job["action"] = [], False, "preview"
        self._drop_gcode(job)
        self._set(job, "En cola", "Relaminando con los ajustes " + ("corregidos" if values is None else "que has puesto"))
        self.queue.put(("run", job))
        return job

    def keep_in_recipe(self, job, name: str = "") -> str:
        """Keeps the settings changed on this job (review fixes or the phone's own values) in a shortcut, so the next
        models come out right: the shortcut the job came from, or a new one (`name`) with all of this job's choices."""
        changed = {k: c["new"] for k, c in (job.get("changes") or {}).items() if c["new"] != c["old"]}
        if not changed:
            raise ValueError("No hay ajustes cambiados que guardar")
        name = name.strip() or job.get("own_recipe") or ""
        own = next((r for r in load_user_recipes(self.cfg) if r["name"] == name), None)
        if own:
            options = dict(own["options"])
            options["overrides"] = {**(options.get("overrides") or {}), **changed}
        else:
            if not name:
                raise ValueError("Ponle un nombre al atajo")
            recipe, known = job["_recipe"], slicing.settings_schema()["options"]
            options = {k: recipe[k] for k in ("printer", "process", "filament", "slot") if recipe.get(k)}
            options["bed"] = recipe.get("curr_bed_type")
            options["level"], options["timelapse"] = recipe.get("auto_leveling"), recipe.get("timelapse")
            options["vibration"], options["flow"] = recipe.get("vibration_compensation"), recipe.get("flow_calibration")
            options["overrides"] = {**{k: str(v) for k, v in recipe.items() if k in known and k != "curr_bed_type"},
                                    **(recipe.get("overrides") or {})}
        save_user_recipe(self.cfg, name, options)
        with self.lock:
            job["kept"] = name
        return name

    @staticmethod
    def gcode_config(job) -> dict:
        """The settings the job's G-code was sliced with (its `; key = value` block)."""
        try:
            with open(job["_gcode"], encoding="utf-8", errors="replace") as f:
                return gcode_check._config(f)
        except (OSError, KeyError, TypeError):
            return {}

    def save_to_library(self, job, summary: str):
        """Keeps a copy of the sliced job, to print it again from the phone without slicing (and from the app with the
        PC off: it also goes to the user's Anycubic cloud)."""
        try:
            job["_saved"] = self.library.add(job["file"], job["_gcode"], job.get("_preview", ""), job["_recipe"],
                                             job["recipe"], summary, job.get("_usage") or [], job.get("_paint") or [])
            self._sync_later(5)
        except Exception as e:  # a full disk never stops a print
            log_exception(f"guardar {job['file']}", e)

    def add_saved(self, entry_id: str) -> dict:
        """A saved print, back in the jobs list ready to print (or send to the cloud) as if it had just been sliced."""
        info = self.library.get(entry_id)
        source = self.library.gcode_path(info)
        if not os.path.isfile(source):
            raise ValueError("Falta el G-code de esa impresión guardada")
        job_id = f"{time.time():.3f}"
        folder = os.path.join(self.cfg["work_dir"], "gcode", job_id)
        os.makedirs(folder, exist_ok=True)
        gcode = os.path.join(folder, os.path.basename(source))
        shutil.copyfile(source, gcode)
        preview_png = self.library.preview_path(entry_id)
        job = {"id": job_id, "file": info["name"], "recipe": info.get("label") or "", "action": "preview",
               "source": "guardado", "state": "Listo", "detail": info.get("summary") or "",
               "time": datetime.now().strftime("%H:%M"), "ready": False, "_recipe": dict(info.get("recipe") or {}),
               "_model": "", "_gcode": gcode, "_named": True, "_paint": info.get("paint") or [],
               "_usage": info.get("usage") or [], "_saved": entry_id}
        if os.path.isfile(preview_png):
            job["_preview"], job["preview"] = preview_png, True
        self.propose_colours(job)
        self.review_gcode(job)
        with self.lock:
            job["ready"] = True
            self.history.insert(0, job)
            for old in self.history[30:]:
                self._drop_gcode(old)
            del self.history[30:]
        log(f"🔁 {info['name']} listo para imprimir otra vez")
        return job

    def make_preview(self, job, gcode: str, lines):
        """A picture for the phone, and the same as the G-code's thumbnail for the Anycubic app and the printer."""
        try:
            image = preview.render(lines, 600, 400)
            if image is None:
                return
            folder = os.path.join(self.cfg["work_dir"], "previews")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"{job['id']}.png")
            image.save(path, "PNG", optimize=True)
            job["_preview"] = path
            with self.lock:
                job["preview"] = True
            preview.add_to_gcode(gcode, lines)
        except Exception as e:  # a missing picture never stops a print
            log_exception(f"vista previa de {job['file']}", e)

    def propose_colours(self, job):
        """For the phone: each colour of the sliced model with the ACE slot it would print from, which the phone can
        change before printing."""
        paint = job.get("_paint") or []
        if not paint:
            return
        proposal = {m["paint_index"]: m["ams_index"] + 1 for m in (job.get("_mapping") or [])}
        if not proposal:
            try:
                status = self.printer_status(max_age=30)
                slots = [ac.AceSlot(s["slot"] - 1, s["loaded"], s["type"], ac.rgb_from_hex(s["color"]))
                         for s in status["slots"]]
                recipe = job["_recipe"]
                slot = recipe.get("slot")
                mapping = ac.auto_slot_mapping(paint, slots, prefer_slot=int(slot) - 1 if slot else None,
                                               prefer_colour=ac.rgb_from_hex(recipe["color"]) if recipe.get("color") else None)
                proposal = {m["paint_index"]: m["ams_index"] + 1 for m in mapping}
            except Exception:
                proposal = {}
        colours = [{"i": int(p.get("paint_index", n)), "material": str(p.get("material_type") or ""),
                    "color": "#" + "".join(f"{int(c):02X}" for c in (p.get("paint_color") or [0, 0, 0])[:3]),
                    "slot": proposal.get(int(p.get("paint_index", n)))} for n, p in enumerate(paint)]
        with self.lock:
            job["colors"] = colours

    def chosen_mapping(self, job, slots: list) -> list:
        """The slot mapping the phone chose for a previewed job, checked against what is loaded in the ACE."""
        chosen = job.get("_chosen_slots") or {}
        mapping = []
        for p in job.get("_paint") or []:
            index = int(p.get("paint_index", 0))
            number = chosen.get(index)
            if not number:
                raise ValueError("Elige una ranura para cada color")
            slot = next((s for s in slots if s.index == number - 1), None)
            if slot is None or not slot.loaded:
                raise ValueError(f"La ranura {number} del ACE está vacía")
            want, have = str(p.get("material_type") or "").upper(), slot.material_type.upper()
            if want and have and want.split()[0].split("-")[0] != have.split()[0].split("-")[0]:
                raise ValueError(f"El modelo se laminó con {want} y la ranura {number} tiene {have}: "
                                 "lamínalo de nuevo con ese filamento")
            mapping.append({"paint_index": index, "ams_index": slot.index, "material_type": slot.material_type or want,
                            "paint_color": list(p.get("paint_color") or [0, 0, 0]), "ams_color": list(slot.rgb)})
        return mapping

    def plan_multicolour(self, job, project: list, slots: list):
        """A 3MF painted with several filaments: each one goes to the free ACE slot of its material with the closest
        colour, and is sliced with the filament preset for that material in the project's colour."""
        recipe = job["_recipe"]
        ace = [ac.AceSlot(s["slot"] - 1, s["loaded"], s["type"], ac.rgb_from_hex(s["color"])) for s in slots or []]
        loaded = [s for s in ace if s.loaded]
        catalog = slicing.kobra4_catalog(self.cfg["profiles_dir"])
        chosen = recipe.get("filament") if recipe.get("filament") not in (None, "", "auto") else None
        if chosen:
            # The material chosen on the phone wins over the one the 3MF names: every colour is sliced with it
            ctype = next((f["type"] for f in catalog.get("filament", {}).get(recipe["printer"], [])
                          if f["name"] == chosen), "")
            for f in project:
                f["type"] = ctype
        elif not loaded:
            raise ValueError("Este 3MF tiene varios colores y el ACE no tiene ranuras cargadas: elige un filamento")
        family = lambda t: str(t or "").upper().split()[0:1]  # noqa: E731  "PLA Silk" feeds a "PLA" preset
        swapped = []
        paint = []
        for i, f in enumerate(project):
            material = f["type"]
            if not chosen and not any(family(s.material_type) == family(material) for s in loaded):
                # Downloaded 3MFs often name a material that is not in the ACE (PETG in a PLA-only ACE): print that
                # colour with the loaded material of the closest colour, sliced with that material's preset.
                closest = min(loaded, key=lambda s: ac._colour_distance(s.rgb, ac.rgb_from_hex(f["colour"])))
                swapped.append(f"{material or '?'}→{closest.material_type}")
                material = closest.material_type
                f["type"] = material
            paint.append({"paint_index": i, "paint_color": ac.rgb_from_hex(f["colour"]), "material_type": material})
        try:
            mapping = ac.auto_slot_mapping(paint, ace)
        except ac.CloudError:
            if job["action"] == "print" or not chosen:
                raise
            mapping = []  # sliced anyway: the slots are chosen on the phone before printing
        if chosen:
            recipe["filaments"] = [(chosen, f["colour"]) for f in project]
        else:
            recipe["filaments"] = [(slicing.pick_filament(catalog, recipe["printer"], m["material_type"]), f["colour"])
                                   for m, f in zip(mapping, project)]
        recipe["filament"] = recipe["filaments"][0][0]
        job["_mapping"] = mapping
        where = ("ranuras " + ", ".join(str(m["ams_index"] + 1) for m in mapping)) if mapping else "elige las ranuras"
        with self.lock:
            job["recipe"] = (recipe_label(recipe).split(" · ")[0] + " · " + recipe["process"].split(" @")[0] +
                             (" · " + chosen.split(" @")[0] if chosen else "") +
                             f" · {len(project)} colores → {where}" +
                             (" · " + ", ".join(sorted(set(swapped))) if swapped else ""))

    def send(self, job):
        cfg, recipe = self.cfg, job["_recipe"]
        printing = job["action"] == "print"
        printer, mapping = None, []
        if printing:
            self._set(job, "Comprobando impresora")
            status = self.printer_status(max_age=0)
            check_printer_free(status)
            printer = status
            slots = [ac.AceSlot(s["slot"] - 1, s["loaded"], s["type"], ac.rgb_from_hex(s["color"])) for s in status["slots"]]
            if job.get("_chosen_slots") and job.get("_paint") and slots:
                mapping = self.chosen_mapping(job, slots)
            elif job.get("_mapping"):
                mapping = job["_mapping"]
            elif job.get("_paint") and slots:
                slot = recipe.get("slot")
                mapping = ac.auto_slot_mapping(job["_paint"], slots, prefer_slot=int(slot) - 1 if slot else None,
                                               prefer_colour=ac.rgb_from_hex(recipe["color"]) if recipe.get("color") else None)
        self._set(job, "Subiendo a Anycubic Cloud")
        gcode = job["_gcode"]
        file_id = self.cloud.upload_file(gcode, os.path.basename(gcode), temporary=printing)
        summary = job["detail"]
        if printing:
            self._set(job, "Enviando a la impresora")
            self.cloud.start_print(printer["id"], file_id, mapping, timelapse=bool(recipe.get("timelapse")),
                                   auto_leveling=bool(recipe.get("auto_leveling")),
                                   vibration_compensation=bool(recipe.get("vibration_compensation")),
                                   flow_calibration=bool(recipe.get("flow_calibration")))
            self.spools.remember(os.path.basename(gcode), mapping)
            slots_text = ", ".join(f"ranura {m['ams_index'] + 1}" for m in mapping) or "sin ACE"
            self._set(job, "Imprimiendo", " · ".join(x for x in (summary, slots_text) if x))
            self._printing = {"name": os.path.splitext(os.path.basename(gcode))[0], "preview": job.get("_preview", "")}
            try:
                if job.get("_saved"):
                    self.library.mark_printed(job["_saved"])
            except Exception as e:
                log_exception(f"gasto de {job['file']}", e)
            notify(cfg, f"🖨️ {job['file']} imprimiéndose en {printer['name']} ({slots_text})", job.get("_preview"),
                   camera=True)
        else:
            self._set(job, "En la nube", " · ".join(x for x in (summary, "lánzalo desde la app de Anycubic") if x))
            notify(cfg, f"☁️ {job['file']} laminado y subido a Anycubic Cloud")
        self._drop_gcode(job)


PHOTO_EVERY = 300     # s between camera photos while printing
STOCK_GRACE = 1800    # s a copy of the Spoolman stock still counts as fresh when Home Assistant does not answer
FAIL_EVERY = 90       # s between them with the failure watch on
PHOTO_FRESH = 1200    # s a photo is shown for
PHOTO_TIMEOUT = 45    # s to wait for the camera to send a frame
ALBUMS = 5            # prints whose photos are kept
WORK_DAYS = 30        # days the working copies (models received, G-code of old jobs) are kept
ORCA_FRESH = 900      # s between Orca's print dialog and the print it sends
SHORT = "⚠️ Filamento justo"  # start of the error the phone answers with "print anyway?"


def new_folder(parent: str) -> str:
    """A new folder in parent named by the time (ms), unique even for two in the same millisecond."""
    os.makedirs(parent, exist_ok=True)
    stamp = f"{time.time():.3f}"
    for i in range(1000):
        path = os.path.join(parent, stamp if not i else f"{stamp}-{i}")
        try:
            os.mkdir(path)
            return path
        except FileExistsError:
            continue
    raise OSError(f"No se pudo crear una carpeta en {parent}")


def find_edge() -> str:
    """The hidden browser that takes the camera photos: Google Chrome if installed (Edge gave errors on
    chema6785's PC), else Microsoft Edge (comes with Windows)."""
    bases = (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.environ.get("LOCALAPPDATA", ""))
    for rel in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe")):
        for base in bases:
            path = os.path.join(base, *rel)
            if base and os.path.isfile(path):
                return path
    return shutil.which("chrome") or shutil.which("msedge") or ""


SNAP_PREFIX = "k4foto-"  # temporary profile of the hidden browser: also how its processes are found to close them


def kill_snapshot_browsers(marker: str = SNAP_PREFIX):
    """Closes every hidden-browser process whose command line has marker (its profile folder). Closing the first
    process's tree is not enough: Chrome and Edge hand over to other processes, which stayed open after each photo
    (60 copies, 16 GB, until Windows ran out of memory)."""
    if sys.platform != "win32" or not marker or "'" in marker:
        return
    import subprocess
    find = ("Get-CimInstance Win32_Process -Filter \"(Name='chrome.exe' or Name='msedge.exe') and CommandLine like "
            f"'%{marker}%'\"")
    # Several rounds: the main process can survive the first one while its children are closing
    query = (f"for ($i = 0; $i -lt 6; $i++) {{ $p = @({find}); if ($p.Count -eq 0) {{ break }}; "
             "$p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "
             "Start-Sleep -Milliseconds 700 }")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", query], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


def clean_snapshot_leftovers():
    """At start: closes hidden browsers left by an earlier run and deletes their temporary profiles."""
    import tempfile
    kill_snapshot_browsers()
    try:
        for name in os.listdir(tempfile.gettempdir()):
            if name.startswith(SNAP_PREFIX):
                shutil.rmtree(os.path.join(tempfile.gettempdir(), name), ignore_errors=True)
    except OSError:
        pass


def check_printer_free(status: dict):
    if not status["online"]:
        raise ac.CloudError(f"La impresora «{status['name']}» no está conectada")
    if status["busy"]:
        raise ac.CloudError(f"La impresora «{status['name']}» está ocupada con otra impresión")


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
        try:
            print(line, flush=True)
        except UnicodeEncodeError:  # a Windows console that cannot show emojis
            encoding = getattr(sys.stdout, "encoding", None) or "ascii"
            print(line.encode(encoding, "replace").decode(encoding), flush=True)
        except (OSError, ValueError):
            pass
    for hook in list(LOG_HOOKS):
        try:
            hook(line)
        except Exception:
            pass


ERROR_LOG = ""  # set by normalize_config: a file where unexpected errors are written with their traceback


def log_exception(where: str, error: Exception):
    """An unexpected error: a short line in the activity log, and the whole traceback in the error log file."""
    log(f"⚠️ Error inesperado en {where}: {type(error).__name__}: {error}")
    if ERROR_LOG:
        try:
            os.makedirs(os.path.dirname(ERROR_LOG), exist_ok=True)
            with open(ERROR_LOG, "a", encoding="utf-8") as f:
                f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n{traceback.format_exc()}")
        except OSError:
            pass


def camera_page(cfg: dict) -> str:
    """The camera that takes the print's photos: what "Ver cámara" opens."""
    return "/localcam" if local_camera.LocalCamera(cfg).takes_photos else "/camera"


def ntfy_request(cfg: dict, text: str, picture: str = "", camera: bool = False, actions: list = None, page: str = ""):
    """The ntfy request for a notification: the text, the model's picture attached when there is one, and buttons that
    open the phone page and, over HTTPS (Tailscale), the camera. ntfy takes every option as a query parameter, which
    keeps the accents and emojis of the text intact (headers only take ASCII)."""
    params = {"title": "Kobra 4"}
    extra = [a for a in actions or [] if a[1].startswith(("https://", "http://"))]
    base = (cfg.get("public_url") or "").rstrip("/")
    if base:
        params["click"] = base + "/"
        actions = ["view, Abrir Kobra 4, " + base + "/"]
        if camera and base.startswith("https://"):
            actions.insert(0, "view, 📷 Ver cámara, " + base + camera_page(cfg))
            params["click"] = base + camera_page(cfg)
        if page:  # the photo, full screen and with zoom
            params["click"] = base + page
        params["actions"] = "; ".join(actions)
    if extra:  # buttons that call the server (ntfy allows 3 buttons)
        params["actions"] = "; ".join([f"http, {label}, {link}, method=POST, clear=true" for label, link in extra] +
                                      params.get("actions", "").split("; ")[:1])
    url = f"https://ntfy.sh/{urllib.parse.quote(cfg['ntfy_topic'])}"
    if picture and os.path.isfile(picture):
        params.update({"message": text, "filename": "kobra4.jpg" if picture.lower().endswith(".jpg") else "kobra4.png"})
        with open(picture, "rb") as f:
            data = f.read()
        method = "PUT"
    else:
        data, method = text.encode("utf-8"), "POST"
    return urllib.request.Request(url + "?" + urllib.parse.urlencode(params), data=data, method=method)


EVENTS: list = []  # the notifications, for the Android app to show them itself: {"id", "t", "text", "_picture"}
EVENTS_LOCK = threading.Lock()


def add_event(text: str, picture: str = "", camera: bool = False, controls: bool = False, page: str = "",
              camera_at: str = "/camera") -> dict:
    with EVENTS_LOCK:
        event = {"id": (EVENTS[-1]["id"] + 1) if EVENTS else 1, "t": int(time.time()), "text": text,
                 "camera": bool(camera), "controls": bool(controls), "page": page or "/",
                 "camera_page": camera_at,
                 "_picture": picture if picture and os.path.isfile(picture) else ""}
        EVENTS.append(event)
        del EVENTS[:-50]
    return event


def events_since(since: int) -> dict:
    """The notifications after `since` (-1: none, just the newest id, for an app that has just started)."""
    with EVENTS_LOCK:
        last = EVENTS[-1]["id"] if EVENTS else 0
        items = [] if since < 0 else [{k: v for k, v in e.items() if not k.startswith("_")} | {"picture": bool(e["_picture"])}
                                      for e in EVENTS if e["id"] > since]
    return {"last": last, "events": items}


def notify(cfg: dict, text: str, picture: str = "", camera: bool = False, actions: list = None, controls: bool = False,
           page: str = ""):
    """controls: the app's notification also carries the buttons to pause and stop the print. page: what a tap opens."""
    log(text)
    add_event(text, picture, camera, controls, page, camera_page(cfg))
    if not cfg.get("ntfy_topic"):
        return
    try:
        urllib.request.urlopen(ntfy_request(cfg, text, picture, camera, actions, page), timeout=20).read()
    except Exception as e:
        if picture:  # e.g. a server without attachments: the text alone still gets there
            try:
                urllib.request.urlopen(ntfy_request(cfg, text, "", camera, actions, page), timeout=10).read()
                return
            except Exception:
                pass
        log(f"  (no se pudo enviar el aviso: {e})")


# ---- Watched folder ----

def watch_folder(cfg: dict, jobs: Jobs, stop: threading.Event = None):
    """Each recipe has a subfolder (its "folder"); a model dropped in it is sliced with that recipe."""
    base = cfg["watch"]["folder"]
    action = "print" if cfg["watch"]["mode"] == "print" else "upload"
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
                jobs.add(path, recipe["name"], action, "carpeta")
        stop.wait(5)


# ---- Web page ----

# Shared by the camera page and "Así se imprimió": zoom of the picture inside `box` (as big as the window).
ZOOM_JS = r"""
// Zoom: two fingers, double tap, the buttons or the mouse wheel; one finger moves the enlarged picture.
// ratio() is the picture's width / height; label shows the zoom. Returns {to(z,x,y), by(f,x,y), place()}
function makeZoom(box,ratio,label){const ZMAX=8,fingers=new Map();let Z=1,X=0,Y=0,moved=0,lastTap=null;
function place(){const W=innerWidth,H=innerHeight,r=ratio()||16/9;
 const w=Math.min(W,H*r),h=w/r;  // the picture without its black bars: its edges never come inside the screen
 const lim=(p,size,full)=>{const bar=(full-size)/2*Z,s=size*Z;return s<=full?(full-s)/2-bar:Math.min(-bar,Math.max(full-s-bar,p))};
 X=lim(X,w,W);Y=lim(Y,h,H);box.style.transform=`translate(${X}px,${Y}px) scale(${Z})`;
 label.textContent=(Math.round(Z*10)/10+'').replace('.',',')+'×'}
function to(z,x=innerWidth/2,y=innerHeight/2){z=Math.min(ZMAX,Math.max(1,z));X=x-(x-X)*z/Z;Y=y-(y-Y)*z/Z;Z=z;place()}
function by(f,x,y){to(Z*f,x,y)}
function grip(){const p=[...fingers.values()],n=p.length,x=p.reduce((s,q)=>s+q.x,0)/n,y=p.reduce((s,q)=>s+q.y,0)/n;
 return {x,y,d:n>1?Math.hypot(p[0].x-p[1].x,p[0].y-p[1].y):0}}
box.addEventListener('pointerdown',e=>{if(!fingers.size)moved=0;try{box.setPointerCapture(e.pointerId)}catch(x){}fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});if(fingers.size>1)moved=99});
box.addEventListener('pointermove',e=>{if(!fingers.has(e.pointerId))return;const a=grip();fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});const b=grip();
 moved+=Math.hypot(b.x-a.x,b.y-a.y);X+=b.x-a.x;Y+=b.y-a.y;if(a.d>10&&b.d>10)to(Z*b.d/a.d,b.x,b.y);else place()});
box.addEventListener('pointerup',e=>{if(!fingers.delete(e.pointerId)||fingers.size)return;const t={x:e.clientX,y:e.clientY,t:Date.now()};
 if(moved>12){lastTap=null;return}
 if(lastTap&&t.t-lastTap.t<350&&Math.hypot(t.x-lastTap.x,t.y-lastTap.y)<40){lastTap=null;to(Z>1.05?1:3,t.x,t.y)}else lastTap=t});
box.addEventListener('pointercancel',e=>{fingers.delete(e.pointerId);lastTap=null});
box.addEventListener('wheel',e=>by(e.deltaY<0?1.2:1/1.2,e.clientX,e.clientY),{passive:true});addEventListener('resize',place);
return {to,by,place}}
"""

PAGE = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover"><title>Kobra 4</title>
<link rel="manifest" href="/manifest.json"><link rel="icon" href="/icon.svg"><meta name="theme-color" content="#2563eb">
<style>
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%;text-size-adjust:100%;overflow-x:hidden}img,video,canvas,select,input,textarea,pre,table{max-width:100%}b,span,div{overflow-wrap:break-word}body{overflow-x:hidden;touch-action:manipulation;font-family:system-ui,sans-serif;margin:0 auto;padding:12px;background:#f4f4f6;color:#222;max-width:560px}
h1{font-size:1.25em;margin:4px 0 12px}.card{background:#fff;border-radius:14px;padding:14px;margin-bottom:12px;box-shadow:0 1px 3px #0002}
label{display:block;margin:10px 0 4px;font-weight:600;font-size:.95em}
select,input[type=file],input[type=url],input[type=number]{width:100%;font-size:1em;padding:9px;border:1px solid #ccc;border-radius:8px;background:#fff}
.row{display:flex;gap:8px}.row>div{flex:1}.chk{display:flex;align-items:center;gap:8px;margin-top:10px;font-weight:500}
.chk input{width:20px;height:20px}
button{padding:13px;font-size:1em;border:0;border-radius:10px;background:#2563eb;color:#fff;font-weight:600}
button.sec{background:#e5e7eb;color:#111}button.ok{background:#15803d}button.bad{background:#b91c1c}button:disabled{opacity:.5}
.btns{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}.btns button{flex:1;min-width:max-content}
.slots{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.slot{border:2px solid #ddd;border-radius:10px;padding:6px 8px;text-align:center;min-width:62px;cursor:pointer;font-size:.85em;background:#fff}
.slot.sel{border-color:#2563eb;box-shadow:0 0 0 2px #2563eb55}.slot.empty{opacity:.4;cursor:default}
.dot{width:26px;height:26px;border-radius:50%;margin:0 auto 3px;border:1px solid #0003}
.st{font-size:.9em;color:#555}.err{color:#b91c1c}.okc{color:#15803d}
details summary{cursor:pointer;font-weight:600;margin-top:10px}
.ace{border-top:1px solid #eee;margin-top:10px;padding-top:8px}.ace select,.ace input,#slotedit select,#slotedit input{width:auto;padding:6px}
.form{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:8px}.form button{padding:8px 12px}
.hist{display:flex;gap:8px;align-items:center;border-top:1px solid #eee;padding:6px 0}.hist img,.hist .noimg{width:44px;height:44px;flex:none;object-fit:cover;border-radius:6px;background:#eee}.hist .noimg{display:flex;align-items:center;justify-content:center;font-size:20px}.hist>div{flex:1;min-width:0}.card{overflow-wrap:break-word}.hist b,.job>b{overflow-wrap:anywhere}
.tabs{display:flex;gap:6px;overflow-x:auto;padding:8px 0}.tabs button{padding:8px 12px;white-space:nowrap;background:#e5e7eb;color:#111;font-weight:500}
.tabs button.on{background:#2563eb;color:#fff}h4{margin:14px 0 4px;font-size:.95em;color:#2563eb}
.opt{border-top:1px solid #eee;padding:8px 4px}.opt.chg{background:#fff7ed}.opt.chg .ol{color:#c2410c}.ol{font-weight:500;cursor:pointer}
.oi{display:flex;gap:6px;align-items:center;margin-top:4px}.oi input[type=text],.oi select,.oi textarea{flex:1;width:auto;padding:7px;font-size:.95em}
.oi input[type=checkbox]{width:22px;height:22px}.oi .u{color:#666;font-size:.9em}.rs{padding:4px 9px!important;background:#e5e7eb!important;color:#111!important}
.tip{display:none;font-size:.85em;color:#555;margin-top:4px;white-space:pre-line}.tip.show{display:block}
.bar{height:10px;background:#e5e7eb;border-radius:6px;overflow:hidden;margin:6px 0}.bar>i{display:block;height:100%;background:#2563eb}
.gck{margin:8px 0;padding:8px;background:#f8fafc;border-radius:10px}.gck summary{font-weight:600}
.ck{font-size:.9em;margin:6px 0;color:#444}.ck.warn{color:#b45309}.ck b{display:inline!important;margin-right:4px}.gck button{margin-top:6px}
.job{border-top:1px solid #eee;padding:9px 0}.job>b{display:block;overflow-wrap:anywhere}.job b{display:block}
.job .btns button{padding:9px;min-width:max-content}button{overflow-wrap:normal}
#v3d{display:none;margin-top:10px}#cv{width:100%;height:300px;display:block;background:#1f2937;border-radius:10px;touch-action:none}
.vbar{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}.vbar button{padding:6px 10px;font-size:.85em}
.pin{color:#c2410c;font-weight:600}.price{width:80px!important;padding:6px!important}
#albw{position:relative;max-width:420px;margin-top:8px}#albw img{width:100%;border-radius:10px;display:block;cursor:zoom-in}
#albw button{position:absolute;right:8px;bottom:8px;padding:8px 12px;background:#fffd;color:#111}
#albbig{position:fixed;inset:0;z-index:60;background:#000;display:none;overflow:hidden}#albbig.on{display:block}
#albbox{position:absolute;inset:0;transform-origin:0 0;touch-action:none}#albbox img{width:100%;height:100%;object-fit:contain;display:block;pointer-events:none}
#albbig button{background:#fffd;color:#111;border-radius:22px;min-width:44px;height:44px;padding:0 10px}
#albtop,#albbar{position:absolute;left:12px;right:12px;display:flex;align-items:center;gap:8px;pointer-events:none}#albtop button,#albbar button{pointer-events:auto}
#albtop{top:calc(12px + env(safe-area-inset-top));color:#fff;font-size:.9em;text-shadow:0 0 4px #000}#albbar{bottom:calc(16px + env(safe-area-inset-bottom));gap:6px}
</style></head><body>
<h1>🖨️ Kobra 4</h1>
<div class="card"><div id="pst" class="st">Consultando impresora…</div><div id="pjob"></div>
<div id="pfail"></div><div class="slots" id="slots"></div><div id="slotedit"></div><div id="ace"></div><div id="stock"></div>
<div class="btns"><button class="sec" onclick="location.href='/camera'">📷 Cámara</button>__LOCALCAM__
<button class="sec" id="bedit" onclick="toggleEdit()">✏️ Editar ranuras</button></div></div>
<div class="card" id="shared" style="display:none"></div>
<div class="card">
<label>Modelo (STL, 3MF, OBJ, STEP o ZIP)</label><input type="file" id="file" accept=".stl,.3mf,.obj,.step,.stp,.zip">
<div id="v3d"><canvas id="cv"></canvas><div class="vbar"><button class="sec" onclick="K4View.view('iso')">🧊 3D</button>
<button class="sec" onclick="K4View.view('front')">Frente</button><button class="sec" onclick="K4View.view('side')">Lado</button>
<button class="sec" onclick="K4View.view('top')">Arriba</button></div><div id="vinfo" class="st" style="margin-top:4px"></div></div>
<label>…o enlace directo al archivo</label><input type="url" id="url" placeholder="https://…/modelo.stl" oninput="mwCheck()">
<div id="mw" style="display:none;margin-top:8px;padding:10px;border-radius:10px;background:#fef3c7;color:#111"><div>MakerWorld solo deja descargar desde su web. Baja ahí el 3MF o el STL y, al terminar, <b>toca el archivo y elige Kobra 4</b> (o Compartir → Kobra 4). Desde un ordenador, elígelo arriba en «Modelo».</div>
<a id="mwa" target="_blank" rel="noopener" style="display:block;margin-top:8px;padding:12px;border-radius:10px;background:#15803d;color:#fff;font-weight:600;text-align:center;text-decoration:none">🌐 Abrir en el navegador para descargarlo</a></div>
<label>Atajo</label><select id="recipe"><option value="">Personalizado</option>__OPTIONS__</select>
<div class="form"><button class="sec" onclick="saveRecipe()">💾 Guardar como atajo</button>
<button class="sec" id="bdel" style="display:none" onclick="delRecipe()">🗑️ Borrar atajo</button></div>
<div class="row"><div><label>Boquilla</label><select id="printer"></select></div>
<div><label>Calidad</label><select id="process"></select></div></div>
<label>Filamento</label><select id="filament"></select>
<details><summary>Más opciones</summary>
<div class="row"><div><label>Soportes</label><select id="supports"><option value="">Del perfil</option>
<option value="no">Sin soportes</option><option value="tree">Árbol (auto)</option><option value="normal">Normales (auto)</option></select></div>
<div><label>Borde (brim)</label><select id="brim"><option value="">Del perfil</option><option value="no">Sin borde</option>
<option value="auto">Automático</option><option value="outer">Exterior</option></select></div></div>
<label>Placa de la cama</label><select id="bed"><option value="Textured PEI Plate">PEI texturizada</option>
<option value="High Temp Plate">PEI lisa / alta temperatura</option><option value="Cool Plate">Placa fría (Cool Plate)</option>
<option value="Engineering Plate">Placa de ingeniería</option><option value="Textured Cool Plate">Placa fría texturizada</option>
<option value="Supertack Plate">Supertack</option></select>
<div class="row"><div><label>Relleno %</label><input type="number" id="infill" min="0" max="100" placeholder="Del perfil"></div>
<div><label>Escala %</label><input type="number" id="scale" min="1" max="1000" value="100"></div></div>
<label class="chk"><input type="checkbox" id="timelapse">Grabar timelapse</label>
</details>
<details id="alld"><summary>⚙️ Todos los ajustes de OrcaSlicer <span id="allcount" class="okc"></span></summary>
<input type="search" id="sq" placeholder="Buscar ajuste (p. ej. costura, retracción, ventilador)…" style="width:100%;margin-top:8px;padding:9px;border:1px solid #ccc;border-radius:8px">
<div class="tabs" id="tabs"></div><div id="allset" class="st">Cargando…</div>
<button class="sec" id="allreset" style="display:none;margin-top:8px" onclick="ovr={};drawAll()">↺ Restablecer todos los ajustes</button></details>
<label class="chk"><input type="checkbox" id="level" __LEVEL__>Nivelar la cama antes de imprimir</label>
<label class="chk"><input type="checkbox" id="vibration">Compensar la resonancia antes de imprimir</label>
<label class="chk"><input type="checkbox" id="flow">Calibrar el flujo antes de imprimir</label>
<div class="btns"><button id="bprev">Laminar y ver</button><button class="ok" id="bprint">Imprimir ya</button>
<button class="sec" id="bup">Solo subir a la nube</button></div>
<div id="msg" class="st" style="margin-top:8px"></div></div>
<div class="card"><b>Trabajos</b><div id="jobs">—</div></div>
<div class="card"><div id="queue"></div><details id="savedd" class="keep"><summary><b>⭐ Mis impresiones</b> <span id="savedn" class="st"></span></summary><div class="st" style="margin-top:4px">Lo que ya has laminado aquí o mandado desde OrcaSlicer, para imprimirlo otra vez sin volver a laminar. Se guardan las últimas; las fijadas (📌) no se borran nunca.</div>
<input id="ssearch" placeholder="🔎 Buscar por nombre" oninput="drawSaved()" style="margin-top:8px;width:100%;box-sizing:border-box">
<div id="saved" class="st">—</div></details></div>
<div class="card" id="albumc" style="display:none"><b>🎞️ Así se imprimió</b><div class="st">Las fotos de la cámara (cada 5 min) de las últimas impresiones.</div>
<select id="albsel" onchange="showAlbum()" style="margin-top:6px"></select>
<div id="albw"><img id="albimg" alt="" onclick="albOpen()"><button onclick="albOpen()">🔍 Ver de cerca</button></div><div id="albn" class="st"></div>
<div class="btns" id="albbtns" style="margin-top:8px;max-width:420px"><button id="albplay" onclick="albPlay()">▶️ Play</button><button class="sec" id="albstop" onclick="albStop()" disabled>⏹️ Stop</button></div></div>
<div id="albbig"><div id="albbox"><img id="albbigimg" alt=""></div>
<div id="albtop"><button onclick="history.back()">← Volver</button><span id="albbign"></span></div>
<div id="albbar"><button class="albs" onclick="albStep(-1)" aria-label="Foto anterior">‹</button><button class="albs" id="albpp" onclick="albTimer?albStop():albPlay()" aria-label="Play o Stop">▶️</button><button class="albs" onclick="albStep(1)" aria-label="Foto siguiente">›</button><span style="flex:1"></span>
<button onclick="albZoom.by(1/1.5)" aria-label="Alejar">−</button><button id="albzn" onclick="albZoom.to(1)" aria-label="Quitar el zoom">1×</button><button onclick="albZoom.by(1.5)" aria-label="Acercar">+</button></div></div>
<div class="card"><details id="spendd"><summary><b>💶 Filamento y gasto</b> <span id="spendnow" class="st"></span></summary>
<div id="spend" class="st" style="margin-top:6px">—</div>
<div class="st" style="margin-top:10px">Precio de cada material, en € por kilo (lo que te costó la bobina de 1 kg):</div>
<div id="prices" class="form"></div><button class="sec" style="margin-top:8px" onclick="savePrices()">💾 Guardar precios</button>
<div class="st" style="margin-top:6px">Sale del historial de la impresora: cuenta todo lo que imprime, la mande Kobra 4 Server, Slicer Next, la app o el USB. Usa el filamento que la impresora dice haber gastado (en las canceladas, solo lo que llegó a usar), al precio de hoy.</div></details></div>
<div class="card"><details id="revd"><summary><b>🔍 Revisión del G-code</b> <span id="revnow" class="st"></span></summary>
<div class="st" style="margin-top:6px">Antes de imprimir se revisa el G-code laminado con la velocidad que la impresora alcanza de verdad (con su aceleración y sus esquinas): caudal, perímetro externo, riesgo de vuelco y costura. Las <b>bandas de rayas (VFA)</b> son las velocidades a las que tu impresora deja rayas verticales finas en las paredes; cada impresora tiene las suyas.</div>
<label class=st style="margin-top:8px;display:block">Tus bandas, en mm/s <input id="vfab" placeholder="45-65, 90-110" inputmode="text"></label>
<button class="sec" style="margin-top:8px" onclick="saveBands()">💾 Guardar bandas</button> <button class="sec" style="margin-top:8px" onclick="saveBands(window._defBands)">Las de fábrica</button>
<div class="st" style="margin-top:8px"><b>Cómo encontrar las tuyas:</b> en OrcaSlicer del PC, <i>Calibración → VFA</i> imprime una torre que sube de velocidad a medida que crece. Mírala con luz de lado, apunta a qué velocidades salen rayas (<a href="https://www.orcaslicer.com/wiki/calibration/vfa_calib" target="_blank" rel="noopener">guía de Orca</a>) y escríbelas aquí, por ejemplo <i>50-70, 95-105</i>. Déjalo vacío para no revisarlo.</div>
<div class="st" style="margin-top:12px"><b>🧵 Datos del fabricante</b>: las temperaturas que pone la etiqueta de la bobina (o su web). Si las escribes, mandan sobre el perfil del filamento. Vacío: se usa el perfil (el rango de la boquilla y la temperatura de la cama para tu placa).</div>
<div id="mats" style="margin-top:6px"></div>
<div class="form"><input id="matnew" placeholder="Otro material, p. ej. PLA+ o PETG-HF" style="flex:1"><button class="sec" onclick="addMat()">➕</button></div>
<button class="sec" style="margin-top:8px" onclick="saveMats()">💾 Guardar datos del fabricante</button></details></div>
<div class="card"><details id="cloudd"><summary><b>☁️ Mi nube de Anycubic</b> <span id="cloudstore" class="st"></span></summary>
<div class="st" style="margin-top:6px">Al imprimir se usan la ranura elegida arriba y las casillas de nivelar, resonancia, flujo y timelapse.</div>
<div id="cloudlist" class="st">Cargando…</div><button class="sec" id="cloudmore" style="display:none;margin-top:8px;width:100%" onclick="loadCloud(cloudPage+1)">Ver más</button></details></div>
<div class="card"><details id="histd" class="keep"><summary><b>📜 Historial de la impresora</b></summary><div id="hist" class="st">—</div>
<button class="sec" id="histmore" style="display:none;margin-top:8px;width:100%" onclick="loadHist(histPage+1)">Ver más</button></details></div>
<div class="st" style="text-align:center;padding:6px 0 18px">Kobra 4 Server v__VERSION__ · creado por <b>__CREATOR__</b>
<div id="appset" style="display:none;margin-top:8px"><button class="sec" onclick="Kobra4App.settings()">⚙️ Ajustes de la app</button></div></div>
<script src="/viewer.js"></script>
<script>
const $=id=>document.getElementById(id);
async function jget(r){const t=await r.text();try{return JSON.parse(t)}catch(e){throw new Error(r.status==401?'Vuelve a entrar con la contraseña':'Sin respuesta del PC: comprueba que Kobra 4 Server está abierto y vuelve a intentarlo')}}let cat=null,slot='auto',slotsData=[];
const LS={get(k){try{return JSON.parse(localStorage.getItem('k4_'+k))}catch(e){return null}},set(k,v){try{localStorage.setItem('k4_'+k,JSON.stringify(v))}catch(e){}}};
// Long lists start folded; each remembers whether it was left open
document.querySelectorAll('details.keep').forEach(d=>{d.open=!!LS.get('open_'+d.id);d.addEventListener('toggle',()=>LS.set('open_'+d.id,d.open))});
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function opts(sel,items,val){sel.innerHTML=items.map(([v,t])=>`<option value="${esc(v)}">${esc(t)}</option>`).join('');if(val&&items.some(i=>i[0]==val))sel.value=val}
function fillPrinter(){const p=$('printer').value;
 opts($('process'),cat.process[p].map(n=>[n,n.split(' @')[0]]),LS.get('process')||'0.20mm Standard @'+p);
 const fl=[['auto','Según la ranura elegida']].concat(cat.filament[p].map(f=>[f.name,f.name.split(' @')[0]]));
 opts($('filament'),fl,LS.get('filament')||'auto')}
async function loadCat(){cat=await jget(await fetch('/api/catalog'));
 opts($('printer'),cat.printers.map(p=>[p.name,p.nozzle+' mm']),LS.get('printer')||'Anycubic Kobra 4 0.4 nozzle');fillPrinter();
 for(const k of ['supports','brim','infill','bed']){const v=LS.get(k);if(v!==null)$(k).value=v}}
$('printer').onchange=()=>{LS.set('printer',$('printer').value);fillPrinter()};
for(const k of ['process','filament','supports','brim','infill','bed'])$(k).onchange=()=>LS.set(k,$(k).value);
function curOpts(){return {printer:$('printer').value,process:$('process').value,filament:$('filament').value,slot:slot,
 supports:$('supports').value,brim:$('brim').value,bed:$('bed').value,infill:$('infill').value,scale:$('scale').value,level:$('level').checked,
 vibration:$('vibration').checked,flow:$('flow').checked,timelapse:$('timelapse').checked,
 overrides:Object.assign({},ovr)}}
async function saveRecipe(){const n=prompt('Nombre del atajo (guarda boquilla, calidad, filamento, ranura y opciones):');if(!n)return;
 const r=await fetch('/api/recipes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:n,options:curOpts()})});
 const t=await jget(r);if(!r.ok){alert(t.error);return}location.href='/?atajo='+encodeURIComponent(n)}
async function delRecipe(){const n=$('recipe').value;if(!n||!USER[n]||!confirm('¿Borrar el atajo «'+n+'»?'))return;
 const r=await fetch('/api/recipes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:n,delete:true})});
 if(!r.ok){alert((await jget(r)).error);return}location.href='/'}
function applyUser(o){if(o.printer){$('printer').value=o.printer;fillPrinter()}if(o.process)$('process').value=o.process;if(o.filament)$('filament').value=o.filament;
 for(const k of ['supports','brim','infill','scale'])$(k).value=o[k]||(k=='scale'?'100':'');if(o.bed)$('bed').value=o.bed;$('level').checked=!!o.level;
 $('vibration').checked=!!o.vibration;$('flow').checked=!!o.flow;$('timelapse').checked=!!o.timelapse;
 slot=o.slot?String(o.slot):'auto';drawSlots();ovr=Object.assign({},o.overrides||{});refreshAll()}
$('recipe').onchange=()=>{$('bdel').style.display=USER[$('recipe').value]?'':'none';const u=USER[$('recipe').value];if(u){applyUser(u);return}
 const r=RECIPES[$('recipe').value];if(!r)return;
 if(r.printer){$('printer').value=r.printer;fillPrinter()}if(r.process)$('process').value=r.process;if(r.filament)$('filament').value=r.filament;
 $('supports').value=r.enable_support==='1'?(String(r.support_type||'').startsWith('tree')?'tree':'normal'):(r.enable_support==='0'?'no':'');
 $('infill').value=r.sparse_infill_density?parseInt(r.sparse_infill_density):''};
function drawSlots(){$('slots').innerHTML=[`<div class="slot ${slot=='auto'?'sel':''}" data-s="auto"><div class="dot" style="background:conic-gradient(red,orange,yellow,lime,cyan,blue,magenta,red)"></div>Auto</div>`]
 .concat(slotsData.map(s=>`<div class="slot ${s.loaded?'':'empty'} ${slot==s.slot?'sel':''}" data-s="${s.slot}"><div class="dot" style="background:${s.loaded?esc(s.color):'#eee'}"></div>${s.slot}: ${s.loaded?esc(s.type):'vacía'}${s.left!=null?`<br><span class="st ${s.left<100?'err':''}">~${s.left} g</span>`:''}</div>`)).join('');
 document.querySelectorAll('.slot').forEach(el=>el.onclick=()=>{const v=el.dataset.s;const s=slotsData.find(x=>x.slot==v);
 if(editing){if(s)editSlot(s);return}if(s&&!s.loaded)return;slot=v;drawSlots();K4View.setColour(slotColour())})}
// The app read an Anycubic spool's RFID tag (AceTag.java): add it to Spoolman and, if chosen, put it in a slot
function k4Tag(t){tagNow=t;const o=$('tagcard')||document.body.appendChild(Object.assign(document.createElement('div'),{id:'tagcard'}));
 o.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:50;background:#fff;box-shadow:0 -4px 18px #0003;padding:14px 16px 18px;border-radius:14px 14px 0 0';
 const temp=a=>a&&a[0]?`${a[0]}–${a[1]} °C`:'—';
 o.innerHTML=`<b>🏷️ Bobina ${esc(t.brand=='AC'?'Anycubic':t.brand||'Anycubic')} ${esc(t.material)}</b> <span class="dot" style="display:inline-block;vertical-align:middle;width:18px;height:18px;border-radius:50%;border:1px solid #ccc;background:${esc(t.color)}"></span> <span class=st>${esc(t.color)}</span>
 <div class=st>${t.weight} g · boquilla ${temp(t.nozzle)} · cama ${temp(t.bed)} · ${t.diameter} mm</div>
 <label class=st style="display:block;margin-top:8px">Gramos que le quedan <input id=tagleft inputmode=decimal value="${t.weight}" style="width:90px"></label>
 <label class=st style="display:block;margin-top:6px">Ponerla en la ranura <select id=tagslot><option value="">— ninguna —</option>${(slotsData||[]).map(s=>`<option value="${s.slot}">${s.slot}${s.loaded?' ('+esc(s.type)+')':' (vacía)'}</option>`).join('')}</select></label>
 <div class=btns style="margin-top:10px"><button onclick="addTag()">➕ Añadir a Spoolman</button> <button class=sec onclick="$('tagcard').remove()">Cerrar</button></div><div id=tagmsg class=st></div>`}
let tagNow=null;
async function addTag(){$('tagmsg').textContent='Guardando…';try{const r=await fetch('/api/spoolman/nfc',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify(Object.assign({},tagNow,{left:$('tagleft').value,slot:$('tagslot').value}))});const d=await jget(r);if(!r.ok)throw new Error(d.error);
 if(d.queued){$('tagmsg').textContent='⏳ Spoolman no responde ahora: la bobina se añadirá sola en cuanto conecte'+(d.slot?' (y irá a la ranura '+d.slot+')':'')+'. Te aviso.';return}
 $('tagmsg').innerHTML=(d.created?'✔ Añadida a Spoolman: ':'Ya estaba en Spoolman: ')+'<b>'+esc(d.spool.name)+'</b> (~'+d.spool.left+' g)'+(d.slot?' · en la ranura '+d.slot:'');
 loadPrinter();loadStock(true)}catch(e){$('tagmsg').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}}
let editing=false;const MATS=['PLA','PLA+','PLA Silk','PLA Matte','PLA High Speed','PLA-CF','PETG','PETG-CF','ABS','ASA','TPU','PVA'];
function toggleEdit(){editing=!editing;$('bedit').textContent=editing?'✔ Terminar de editar':'✏️ Editar ranuras';
 $('slotedit').innerHTML=editing?'<div class=st style="margin-top:6px">Toca una ranura para cambiar su material y color.</div>':''}
function editSlot(s){if(stock&&(stock.spools||[]).length){const linked=(stock.links||{})[s.slot];
  const w=(stock.waiting||[]).filter(x=>x.slot==s.slot);
  $('slotedit').innerHTML=`<div class=form><b>Ranura ${s.slot} — bobina de Spoolman:</b><select id=espool><option value="0">(ninguna)</option>${stock.spools.filter(v=>v.left>0||v.id==linked).map(v=>`<option value="${v.id}" ${v.id==linked?'selected':''}>${esc(v.material)} · ${esc(v.name)} · ${esc(v.color)} · ${v.left} g${v.location?' · '+esc(v.location):''}</option>`).join('')}</select>
  <button onclick="linkSpool(${s.slot})">Guardar</button></div>${w.length?`<label class=st style="display:block;margin:6px 0"><input type=checkbox id=ewait checked> ⏳ Restarle también los ${grams(w)} g que gastó esta ranura sin bobina enlazada (${esc(w.map(x=>x.name).join(', '))}). Quítalo si eran de otra bobina: se olvidan.</label>`:''}<div class=st>Solo salen los colores que tienes. El material y el color de la ranura se ponen solos; lo que gaste cada impresión se resta en Spoolman.</div>`;return}
 $('slotedit').innerHTML=`<div class=form><b>Ranura ${s.slot}:</b><select id=emat>${MATS.map(m=>`<option ${m==s.type?'selected':''}>${m}</option>`).join('')}</select>
 <input type=color id=ecol value="${s.loaded?esc(s.color).toLowerCase():'#ffffff'}"><button onclick="saveSlot(${s.slot})">Guardar</button></div>`+
 `<div class=form><b>Gramos en la bobina:</b><input id=egr type=number min=0 max=10000 step=10 style="width:90px" placeholder="1000" value="${s.left!=null?s.left:''}"><button class=sec onclick="saveSpool(${s.slot})">Guardar gramos</button></div>`+
 `<div class=st>Pon los gramos al cargar una bobina nueva (1 kg = 1000); cada impresión los irá restando. 0 = no contar.</div>`}
async function saveSpool(n){const r=await fetch('/api/spools',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slot:n,grams:$('egr').value})});
 if(!r.ok){alert((await jget(r)).error);return}$('slotedit').innerHTML='<div class="st okc" style="margin-top:6px">Gramos guardados ✔</div>';loadPrinter()}
async function saveSlot(n){const r=await fetch('/api/ace/slot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slot:n,type:$('emat').value,color:$('ecol').value})});
 if(!r.ok){alert((await jget(r)).error);return}$('slotedit').innerHTML='<div class="st okc" style="margin-top:6px">Guardado ✔ (tarda unos segundos en verse)</div>';setTimeout(loadPrinter,4000)}
function drawAce(units){$('ace').innerHTML=units.map(u=>{const h=humid.find(x=>x.unit==u.index);return `<div class=ace><b>ACE ${u.index+1}</b>`+(u.offline?' · <span class=st>sin datos: la impresora está apagada</span></div>':
 ` · 💧 ${u.humidity>=0?u.humidity+' %':'—'}${u.temp>=0?' · '+u.temp+' °C':''}<br>`+
 (h&&!u.drying?`<div class=err>${esc(h.text)}</div>`:'')+
 (u.drying?`<span class=okc>Secando a ${u.dry_temp} °C${u.dry_remain>0?' · quedan '+hm(u.dry_remain):''}</span> <button class=bad style="padding:6px 10px" onclick="dry(${u.index},0)">Parar</button>`:
 `<div class=form><select id=dt${u.index}><option value=45>PLA 45 °C</option><option value=50>TPU 50 °C</option><option value=55>PETG 55 °C</option><option value=60>ABS/ASA 60 °C</option></select>
 <select id=dh${u.index}>${[2,4,6,8,12].map(n=>`<option value=${n} ${n==(h?Math.round(h.minutes/60):4)?'selected':''}>${n} h</option>`).join('')}</select><button class=sec onclick="dry(${u.index},1)">♨️ Secar</button></div>`)+'</div>')}).join('');
 units.forEach(u=>{const h=humid.find(x=>x.unit==u.index),t=$('dt'+u.index);if(h&&t)t.value=String(h.temp)})}
async function dry(i,on){const body=on?{unit:i,temp:+$('dt'+i).value,minutes:+$('dh'+i).value*60}:{unit:i,temp:0,minutes:0};
 const r=await fetch('/api/ace/dry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(!r.ok)alert((await jget(r)).error);setTimeout(loadPrinter,3000)}
const ST={1:'⏳ imprimiendo',2:'✅ terminada',3:'⏹️ cancelada',4:'⏳ descargando',5:'⏳ comprobando',6:'⏳ precalentando'};
let histPage=1,histItems=[];
async function loadHist(p){p=p||1;try{const r=await fetch('/api/history?page='+p);const res=await jget(r);if(!r.ok)throw new Error(res.error);
 if(p==1&&histPage>1)return;histPage=p;histItems=p==1?res.items:histItems.concat(res.items);$('histmore').style.display=res.more?'':'none';const h=histItems;
 $('hist').innerHTML=h.length?h.map(x=>`<div class=hist>${x.img?`<img src="${esc(x.img)}" loading=lazy>`:'<span class=noimg>🖨️</span>'}<div><b>${esc(x.name)}</b><br>${ST[x.status]||'⏳ preparando'}${x.reason?(x.reason=='a mano'?' ':': ')+esc(x.reason):''}`+
 `${x.end_time||x.create_time?' · '+new Date((x.end_time||x.create_time)*1000).toLocaleString('es-ES',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):''}${x.minutes?' · '+hm(x.minutes):''}${x.grams?' · '+String(x.grams).replace('.',',')+' g':''}${x.cost?' · '+esc(x.cost):''}</div></div>`).join(''):'Sin impresiones'}
 catch(e){$('hist').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}}
const hm=m=>m<0?'':(m>=60?Math.floor(m/60)+' h '+(m%60)+' min':m+' min');
let humid=[];
function bedOk(t){return confirm(t+(humid.length?'\n\n'+humid.map(h=>h.text).join('\n'):''))}
async function loadPrinter(){try{const r=await fetch('/api/printer');const p=await jget(r);
 if(!r.ok)throw new Error(p.error);slotsData=p.slots;
 const t=(p.nozzle>=0?` · 🔥 ${p.nozzle}° / ${p.bed}°`:'');
 $('pst').innerHTML=`<b>${esc(p.name)}</b> · `+(p.online?(p.busy?'<span class=err>ocupada</span>':'<span class=okc>libre</span>'):'<span class=err>desconectada</span>')+t;
 const j=p.job;$('pjob').innerHTML=j?`<div class=st style="margin-top:8px"><b>${esc(j.name)}</b> — ${esc(j.state)}</div>`+
  (j.progress>=0?`<div class=bar><i style="width:${j.progress}%"></i></div>`:'')+
  `<div class=st>${j.progress>=0?j.progress+' %':''}${j.remain_minutes>=0?' · quedan '+hm(j.remain_minutes):''}${j.layer>=0?' · capa '+j.layer+'/'+j.total_layers:''}</div>`+
  (p.photo?`<img src="/api/camera/photo.jpg?t=${p.photo}" alt="Foto de la cámara" onclick="location.href='${p.photo_page==='/localcam'?'/localcam':'/camera'}'" style="width:100%;max-width:420px;border-radius:10px;margin-top:8px;display:block">`+
   `<div class=st>📷 Foto de la cámara de las ${new Date(p.photo*1000).toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit'})} (cada 5 min; tócala para verla en directo)</div>`:'')+
  `<div class=btns>${j.paused?'<button class=ok onclick="ctl(\'resume\')">Reanudar</button>':'<button class=sec onclick="ctl(\'pause\')">Pausar</button>'}<button class=bad onclick="ctl(\'stop\')">Detener</button></div>`:'';
 const f=p.fail;$('pfail').innerHTML=f?`<div class=form style="background:#fef2f2;border-radius:10px;padding:8px;margin-top:8px"><b>🍝 ¿Fallo en la impresión?</b> <span class=st>${esc(f.reasons.join(' y '))} (${new Date(f.t*1000).toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit'})})</span>
  <div class=btns>${f.paused?'<span class=st>Ya está en pausa.</span>':'<button class=bad onclick="failAns(\'pause\')">⏸️ Pausar</button>'}<button class=sec onclick="failAns('ignore')">Ignorar</button></div></div>`:'';
 humid=p.humid||[];drawSlots();drawAce(p.ace||[]);loadStock()}catch(e){$('pst').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}}
async function failAns(op){const r=await fetch('/api/failwatch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op})});
 if(!r.ok)alert((await jget(r)).error);setTimeout(loadPrinter,1500)}
let stock=null,stockOpen=false;
async function loadStock(fresh){try{const r=await fetch('/api/stock'+(fresh?'?fresh=1':''));const d=await jget(r);stock=d.none?null:d}catch(e){stock=null}drawStock()}
function dotc(c){return `<span class=dot style="display:inline-block;width:16px;height:16px;margin:0 4px -3px 0;background:${esc(c)}"></span>`}
const grams=l=>Math.round(l.reduce((t,x)=>t+x.grams,0));
function drawStock(){if(!stock){$('stock').innerHTML='';return}
 const low=stock.shopping||[],wait=stock.waiting||[],ws=[...new Set(wait.map(x=>x.slot))];
 $('stock').innerHTML=ws.map(n=>`<div class=st style="margin:4px 0">⏳ Ranura ${n}: ${grams(wait.filter(x=>x.slot==n))} g sin restar en Spoolman, no tenía bobina enlazada. Elígela en ✏️ Editar ranuras.</div>`).join('')+`<div class=btns><button class=sec onclick="stockOpen=!stockOpen;drawStock()">📦 Stock${low.length?` · 🛒 ${low.length} por comprar`:''}</button></div>`+(stockOpen?
  `<div class=st>${stock.offline?'⚠️ Spoolman no responde ('+esc(stock.error||'')+'); copia del '+new Date((stock.t||0)*1000).toLocaleString('es-ES'):'De Spoolman'} · aviso por debajo de ${stock.low||250} g · <a href="#" onclick="loadStock(1);return false">actualizar</a></div>`+
  (stock.groups||[]).map(g=>`<div class=st style="margin:3px 0">${dotc(g.color)}<b>${esc(g.material)}</b> ${esc(g.name)} · <span class="${g.low?'err':''}">${g.grams} g</span> (${g.spools.length} bobina${g.spools.length>1?'s':''})</div>`).join('')+
  (low.length?`<div style="margin-top:6px"><b>🛒 Lista de la compra</b>`+low.map(g=>`<div class=st>${dotc(g.color)}${esc(g.material)} ${esc(g.name)} (${esc(g.color)}) — quedan ${g.grams} g</div>`).join('')+'</div>':''):'')}
function stockNear(material,color){if(!stock||!stock.spools)return [];const m=String(material||'').toUpperCase().split(' ')[0].replace('PLA+','PLA');
 const rgb=h=>{h=String(h||'').replace('#','');return [0,2,4].map(i=>parseInt(h.substr(i,2),16)||0)},a=rgb(color);
 return stock.spools.filter(v=>v.left>0&&String(v.material).toUpperCase().split(' ')[0].replace('PLA+','PLA')==m)
  .map(v=>[v,rgb(v.color).reduce((t,x,i)=>t+(x-a[i])**2,0)]).sort((x,y)=>x[1]-y[1]).slice(0,3).map(x=>x[0])}
async function linkSpool(n){const b={slot:n,spool:$('espool').value};if($('ewait'))b.waiting=$('ewait').checked;
 const r=await fetch('/api/spoolman/link',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
 if(!r.ok){alert((await jget(r)).error);return}$('slotedit').innerHTML='<div class="st okc" style="margin-top:6px">Bobina guardada ✔ (la ranura cambia en unos segundos)</div>';setTimeout(loadPrinter,4000)}
async function ctl(a){if(a=='stop'&&!confirm('¿Detener la impresión? No se puede reanudar.'))return;
 const r=await fetch('/api/printer/'+a,{method:'POST'});if(!r.ok)alert((await jget(r)).error);setTimeout(loadPrinter,1500)}
const qs=new URLSearchParams(location.search);let pending=qs.get('pending')||'';
if(pending){$('shared').style.display='';$('shared').innerHTML='📎 Archivo compartido: <b>'+esc(qs.get('name')||'')+'</b><br><span class=st>Elige las opciones y pulsa un botón.</span>'}
if(qs.get('url'))$('url').value=qs.get('url');
// MakerWorld refuses programs: instead of an error, a button to its page (the app opens it in the phone's browser)
function mwCheck(){let u=null;try{u=new URL($('url').value.trim())}catch(e){}
 const mw=!!u&&/^https?:$/.test(u.protocol)&&/(^|\.)makerworld\.com(\.cn)?$/i.test(u.hostname);
 $('mw').style.display=mw?'':'none';if(mw)$('mwa').href=u.href;return mw}
mwCheck();
if(location.hash=='#bobinas'){stockOpen=true;$('spendd').open=true;setTimeout(()=>$('slots').scrollIntoView(),800)}
function slotColour(){const s=slotsData.find(x=>x.slot==slot);return s&&s.loaded?s.color:'#f2754e'}
function show3d(){const f=$('file').files[0];if(f)K4View.showFile(f,$('scale').value,slotColour());
 else if(pending)K4View.showUrl('/api/pending/'+encodeURIComponent(pending),qs.get('name')||'',$('scale').value,slotColour());else K4View.hide()}
$('file').addEventListener('change',show3d);$('scale').addEventListener('input',()=>K4View.setScale($('scale').value));
if(pending)setTimeout(show3d,300);
let zipToken='',lastAction='';
async function send(action,pick){const f=pick?null:$('file').files[0],url=pick?'':$('url').value.trim();if(!f&&!pick&&mwCheck()){$('mw').scrollIntoView({block:'center'});return}
 if(!pick&&!f&&!url&&!pending){$('msg').textContent='Elige un archivo o pega un enlace';return}
 const o=Object.assign({recipe:$('recipe').value},curOpts());
 if(!pick&&action=='print'&&!bedOk('¿Imprimir ya? Comprueba que la cama está libre.'))return;
 document.querySelectorAll('.btns button').forEach(b=>b.disabled=true);$('msg').textContent='Enviando…';
 const h={'X-Options':encodeURIComponent(JSON.stringify(o)),'X-Action':action};let r;
 try{if(pick){h['X-Pending']=zipToken;h['X-Pick']=encodeURIComponent(pick);r=await fetch('/api/upload',{method:'POST',headers:h})}
  else if(pending&&!f&&!url){h['X-Pending']=pending;r=await fetch('/api/upload',{method:'POST',headers:h})}
  else if(f){h['X-Filename']=encodeURIComponent(f.name);r=await fetch('/api/upload',{method:'POST',headers:h,body:f})}
  else{h['X-Url']=encodeURIComponent(url);r=await fetch('/api/upload',{method:'POST',headers:h})}
  const t=await jget(r);
  if(r.status==409&&t.choose){zipToken=t.pending;lastAction=action;window._zipNames=t.choose;
   zipList(t.choose);
   if(pending){pending='';$('shared').style.display='none';history.replaceState(null,'','/')}$('file').value='';$('url').value='';
   document.querySelectorAll('.btns button').forEach(b=>b.disabled=false);return}
  $('msg').innerHTML=r.ok?'<span class=okc>Recibido ✔'+(t.count>1?` · ${t.count} modelos, cada uno en su cama. Cuando estén laminados, elige abajo cuál imprimir`:'')+'</span>':'<span class=err>'+esc(t.error)+'</span>';
  if(r.ok){$('file').value='';$('url').value='';K4View.hide();if(pending){pending='';$('shared').style.display='none';history.replaceState(null,'','/')}}}catch(e){$('msg').innerHTML='<span class=err>'+esc(e)+'</span>'}
 document.querySelectorAll('.btns button').forEach(b=>b.disabled=false);loadJobs()}
function pickZip(i){send(lastAction,window._zipNames[i])}
// A ZIP with several models: all of them, ticked, each one can be looked at; the ticked ones are sliced one bed each
function zipList(names){window._zipNames=names;
 $('msg').innerHTML=`<b>El ZIP tiene ${names.length} modelos.</b> <span class=st>Cada uno se lamina en su propia cama. Toca 👁 para verlo; quita los que no quieras.</span>`+
  names.map((n,i)=>`<div style="display:flex;gap:8px;align-items:center;margin-top:6px"><label class=chk style="flex:1;margin:0;min-width:0;overflow-wrap:anywhere"><input type=checkbox class=zpick data-i=${i} checked onchange="zipCount()"> 📦 ${esc(n.split('/').pop())}</label><button class=sec style="width:auto;flex:none" onclick="zipLook(${i})">👁</button></div>`).join('')+
  `<div class=btns style="margin-top:8px"><button id=zgo onclick="zipGo()"></button></div>`;zipCount();zipLook(0)}
function zipPicked(){return [...document.querySelectorAll('.zpick')].filter(c=>c.checked).map(c=>window._zipNames[+c.dataset.i])}
function zipCount(){const n=zipPicked().length;$('zgo').textContent=n>1?`⚙️ Laminar los ${n} marcados`:n?'⚙️ Laminar el marcado':'Marca algún modelo';$('zgo').disabled=!n}
function zipLook(i){const n=window._zipNames[i];K4View.showUrl('/api/pending/'+encodeURIComponent(zipToken)+'?m='+encodeURIComponent(n),n.split('/').pop(),$('scale').value,slotColour())}
function zipGo(){const sel=zipPicked();if(!sel.length)return;if(lastAction=='print'&&sel.length>1)lastAction='preview';
 if(lastAction=='print'&&!bedOk('¿Imprimir ya? Comprueba que la cama está libre.'))return;send(lastAction,JSON.stringify(sel))}
$('bprev').onclick=()=>send('preview');$('bprint').onclick=()=>send('print');$('bup').onclick=()=>send('upload');
const chosen={};
function colorPicker(x){const sel=chosen[x.id]||(chosen[x.id]={});const loaded=slotsData.filter(s=>s.loaded);
 return `<div style="margin:8px 0;padding:8px;background:#f8fafc;border-radius:10px"><b>🎨 Colores del modelo → ranura del ACE</b>`+x.colors.map(c=>{
  const cur=sel[c.i]??c.slot;const s=slotsData.find(z=>z.slot==cur);
  return `<div class=form><span class=dot style="display:inline-block;width:22px;height:22px;margin:0;background:${esc(c.color)}"></span><span>${esc(c.material)}</span> →
  <span class=dot style="display:inline-block;width:22px;height:22px;margin:0;background:${s?esc(s.color):'#fff'}"></span>
  <select onchange="chosen['${x.id}'][${c.i}]=this.value;loadJobs()">${cur?'':'<option value="">Elige ranura</option>'}${loaded.map(z=>`<option value="${z.slot}" ${z.slot==cur?'selected':''}>Ranura ${z.slot}: ${esc(z.type)}</option>`).join('')}</select></div>`+
  (stock?`<div class=st style="margin:-4px 0 4px 30px">En stock: ${stockNear(c.material,c.color).map(v=>dotc(v.color)+esc(v.name)+' '+v.left+' g'+(Object.values(stock.links||{}).includes(v.id)?'':' (estantería)')).join(' · ')||'nada de ese material'}</div>`:'')}).join('')+'</div>'}
function chartSvg(c){const W=300,H=70,sv=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="display:block;width:100%;height:70px;margin-top:4px;background:#fff;border-radius:6px">`;
 if(c.kind=='flow'&&c.points.length){const p=c.points,zx=p[p.length-1][0]||1,ym=Math.max(c.limit*1.15,...p.map(q=>q[2]));
  const X=z=>(z/zx*W).toFixed(1),Y=v=>(H-v/ym*H).toFixed(1),line=(k,col)=>`<polyline fill="none" stroke="${col}" stroke-width="1.5" points="${p.map(q=>X(q[0])+','+Y(q[k])).join(' ')}"/>`;
  return sv+`<line x1="0" x2="${W}" y1="${Y(c.limit)}" y2="${Y(c.limit)}" stroke="#b91c1c" stroke-dasharray="4 3"/>${line(1,'#2563eb')}${line(2,'#f59e0b')}</svg><div class=st>Caudal según la altura (0 a ${zx} mm): <span style="color:#f59e0b">pico</span>, <span style="color:#2563eb">media</span> y <span style="color:#b91c1c">límite (${c.limit} mm³/s)</span></div>`}
 if(c.kind=='speed'&&c.bars.length){const b=c.bars,vm=Math.max(b[b.length-1][0]+c.bin,...c.bands.map(q=>q[1]))+5,sm=Math.max(...b.map(q=>q[1])),X=v=>v/vm*W;
  return sv+c.bands.map(q=>`<rect x="${X(q[0]).toFixed(1)}" width="${X(q[1]-q[0]).toFixed(1)}" y="0" height="${H}" fill="#fde68a"/>`).join('')+
   b.map(q=>`<rect x="${X(q[0]).toFixed(1)}" width="${Math.max(1,X(c.bin)-1).toFixed(1)}" y="${(H-q[1]/sm*(H-12)).toFixed(1)}" height="${(q[1]/sm*(H-12)).toFixed(1)}" fill="#2563eb"/>`).join('')+
   `<text x="2" y="9" font-size="9" fill="#555">0</text><text x="${W-2}" y="9" font-size="9" fill="#555" text-anchor="end">${Math.round(vm)} mm/s</text></svg><div class=st>Velocidad real del perímetro externo (en amarillo, tus bandas de rayas)</div>`}
 return ''}
function matRow(m,v,def){const n=(r,i)=>r&&r[i]!=null?r[i]:'',ph=(i,t)=>def&&def.bed?def.bed[i]:t,
  inp=(k,i,val,p)=>`<input type=number inputmode=numeric data-k=${k} value="${val}" placeholder="${p}" style="width:100%;min-width:0;padding:6px;box-sizing:border-box">`;
 return `<div class=mrow data-m="${esc(m)}" style="display:contents"><b style="display:block;overflow-wrap:anywhere;align-self:center">${esc(m)}</b>`+
  inp('nozzle',0,n(v.nozzle,0),'mín')+inp('nozzle',1,n(v.nozzle,1),'máx')+inp('bed',0,n(v.bed,0),ph(0,'mín'))+inp('bed',1,n(v.bed,1),ph(1,'máx'))+'</div>'}
function drawMats(d){const names=[...new Set(Object.keys(d.material_defaults||{}).concat(Object.keys(d.materials||{})))];
 $('mats').innerHTML=`<div id=mgrid style="display:grid;grid-template-columns:minmax(3em,auto) repeat(4,minmax(0,1fr));gap:5px;align-items:center"><span></span><span class=st style="grid-column:span 2;margin:0;text-align:center">Boquilla °C</span><span class=st style="grid-column:span 2;margin:0;text-align:center">Cama °C</span>`+
  names.map(m=>matRow(m,(d.materials||{})[m]||{},(d.material_defaults||{})[m])).join('')+'</div>'}
function addMat(){const m=$('matnew').value.trim().toUpperCase();if(!m)return;if(!document.querySelector(`#mats [data-m="${CSS.escape(m)}"]`))$('mgrid').insertAdjacentHTML('beforeend',matRow(m,{},null));$('matnew').value=''}
async function saveMats(){const materials={};document.querySelectorAll('#mats .mrow').forEach(r=>{const v={};
  for(const k of ['nozzle','bed']){const x=[...r.querySelectorAll(`[data-k=${k}]`)].map(i=>i.value);if(x[0]||x[1])v[k]=x}
  if(Object.keys(v).length)materials[r.dataset.m]=v});
 const r=await fetch('/api/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({materials})});
 const t=await jget(r);if(!r.ok){alert(t.error);return}document.activeElement.blur();await loadBands();alert('Datos guardados ✔ Los trabajos que esperan se revisan otra vez.');setTimeout(loadJobs,4000)}
async function loadBands(){try{const d=await jget(await fetch('/api/review'));window._defBands=d.default;drawMats(d);
 $('vfab').value=d.vfa_bands.map(b=>b[0]+'-'+b[1]).join(', ');$('revnow').textContent=$('vfab').value?'· rayas a '+$('vfab').value+' mm/s':'· sin bandas'}catch(e){}}
async function saveBands(v){const r=await fetch('/api/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({vfa_bands:v??$('vfab').value})});
 const t=await jget(r);if(!r.ok){alert(t.error);return}document.activeElement.blur();await loadBands();alert('Bandas guardadas ✔ Los trabajos que esperan se revisan otra vez.');setTimeout(loadJobs,4000)}
function checksBox(x){const bad=x.checks.filter(c=>c.level!='ok'),ic={warn:'⚠️',info:'ℹ️',ok:'✅'},skip=(window._skip||{})[x.id]||{};
 const fixes=x.checks.map((c,i)=>c.level!='ok'&&c.fix&&c.fix_label?`<label class=st style="display:block;margin:4px 0"><input type=checkbox ${skip[i]?'':'checked'} onchange="((window._skip=window._skip||{})['${x.id}']=window._skip['${x.id}']||{})[${i}]=!this.checked"> ${esc(c.fix_label)}</label>`:'').filter(Boolean);
 const o=(window._ckOpen||{})[x.id]??x.checks.some(c=>c.level=='warn');
 return `<details class=gck data-id="${esc(x.id)}" ontoggle="(window._ckOpen=window._ckOpen||{})[this.dataset.id]=this.open" ${o?'open':''}><summary>${bad.some(c=>c.level=='warn')?'⚠️ Revisión del G-code: '+bad.filter(c=>c.level=='warn').length+' aviso(s)':'✅ Revisión del G-code: sin avisos'}</summary>`+
  x.checks.map(c=>`<div class="ck ${c.level}">${ic[c.level]||''} <b>${esc(c.title)}</b> ${esc(c.detail)}${c.chart?chartSvg(c.chart):''}</div>`).join('')+
  (x.ready&&x.can_fix&&fixes.length?`<div class=st style="margin-top:8px">Marca lo que quieres cambiar:</div>${fixes.join('')}<button class=sec onclick="fixJob('${x.id}')">🔧 Arreglar y relaminar</button>`:'')+'</details>'}
async function fixJob(id){const j=(window._jobs||[]).find(z=>z.id==id),skip=(window._skip||{})[id]||{};if(!j)return;
 const pick=j.checks.map((c,i)=>i).filter(i=>{const c=j.checks[i];return c.level!='ok'&&c.fix&&!skip[i]});
 if(!pick.length){alert('No has marcado ningún arreglo');return}
 const r=await fetch('/api/jobs/'+encodeURIComponent(id)+'/fix',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pick})});
 if(!r.ok){alert((await jget(r)).error);return}if(window._skip)delete window._skip[id];loadJobs()}
function changesBox(x){const ed=(window._chg||{})[x.id]||{},can=x.ready;
 return `<div class="ck info">🔧 <b>Cambiado al relaminar</b>`+Object.entries(x.changes).map(([k,c])=>{const v=ed[k]??c.new,same=v==c.old;
  return `<div style="margin:6px 0">${esc(c.label)}: <s>${esc(c.old)}</s> → `+(can?`<input class=price data-job="${esc(x.id)}" data-k="${esc(k)}" value="${esc(v)}" oninput="chg(this)" style="width:5.5em">`:`<b>${esc(c.new)}</b>`)+
  ` ${esc(c.unit||'')}${same?' <i>(original)</i>':''}${can&&!same?` <button class=sec style="padding:2px 8px" onclick="chg(this.parentNode.querySelector('input'),null,1)">↩️ Original</button>`:''}</div>`}).join('')+
  (x.delta?`<div style="margin:6px 0">⏱ <b>Frente a antes:</b> ${esc(x.delta)}</div>`:'')+
  (can?`<div class=btns><button class=sec onclick="retune('${x.id}')">🔁 Relaminar con estos valores</button><button class=sec onclick="retune('${x.id}',1)">↩️ Todo al original</button></div>
  <button class=sec style="margin-top:6px" onclick="keepRecipe('${x.id}')">💾 Usar siempre ${x.own_recipe?'en «'+esc(x.own_recipe)+'»':'(nuevo atajo)'}</button>
  ${x.kept?`<div class=st>✔ Guardado en el atajo «${esc(x.kept)}»: los próximos modelos con él salen ya así.</div>`:''}
  <div class=st>Si algún ajuste no te cuadra, vuelve al original o escribe el tuyo.</div>`:'')+'</div>'}
async function keepRecipe(id){const j=(window._jobs||[]).find(z=>z.id==id);if(!j)return;let name='';
 if(!j.own_recipe){name=prompt('Nombre del atajo nuevo (con estos ajustes y los de este trabajo):',(j.file||'').replace(/\.[^.]*$/,'').slice(0,30));if(!name)return}
 const r=await fetch('/api/jobs/'+encodeURIComponent(id)+'/keep',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});
 if(!r.ok){alert((await jget(r)).error);return}loadJobs();if(!j.own_recipe)alert('Atajo «'+name+'» guardado ✔ Sale en la lista de atajos al volver a abrir la página.')}
function chg(i,_,orig){const j=(window._jobs||[]).find(z=>z.id==i.dataset.job);if(orig&&j)i.value=j.changes[i.dataset.k].old;
 ((window._chg=window._chg||{})[i.dataset.job]=window._chg[i.dataset.job]||{})[i.dataset.k]=i.value;if(orig)loadJobs()}
async function retune(id,all){const j=(window._jobs||[]).find(z=>z.id==id);if(!j)return;const ed=(window._chg||{})[id]||{},values={};
 if(all){if(!confirm('¿Volver todos los ajustes al original y relaminar?'))return;for(const [k,c] of Object.entries(j.changes))if(c.new!=c.old)values[k]=null}
 else for(const [k,c] of Object.entries(j.changes)){const v=String(ed[k]??c.new).trim();if(v!=c.new)values[k]=v==c.old?null:v}
 if(!Object.keys(values).length){alert('No has cambiado nada');return}
 const r=await fetch('/api/jobs/'+encodeURIComponent(id)+'/retune',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({values})});
 if(!r.ok){alert((await jget(r)).error);return}if(window._chg)delete window._chg[id];loadJobs()}
const SHORT='⚠️ Filamento justo';
async function act(id,a){if(a=='print'&&!bedOk('¿Imprimir ya? Comprueba que la cama está libre.'))return;
 const body={};const j=(window._jobs||[]).find(z=>z.id==id);
 if(a=='print'&&j&&j.colors){const sl={};for(const c of j.colors)sl[c.i]=(chosen[id]||{})[c.i]??c.slot;body.slots=sl}
 const send=()=>fetch('/api/jobs/'+encodeURIComponent(id)+'/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 let r=await send();if(!r.ok){const e=(await jget(r)).error||'';
  if(e.startsWith(SHORT)&&confirm(e+'\n\n¿Imprimir de todas formas?')){body.force=true;r=await send();if(!r.ok)alert((await jget(r)).error)}
  else if(!e.startsWith(SHORT))alert(e)}loadJobs()}
async function loadJobs(){try{const f=document.activeElement;if(f&&f.tagName=='INPUT'&&f.type!='checkbox'&&f.closest('#jobs'))return;const j=await jget(await fetch('/api/jobs'));window._jobs=j;
 $('jobs').innerHTML=j.length?j.map(x=>`<div class=job><b>${x.file}</b>${x.preview?`<img src="/api/jobs/${encodeURIComponent(x.id)}/preview.png" style="display:block;width:100%;max-height:240px;object-fit:contain;margin:6px 0;background:#f4f4f6;border-radius:10px">`:''}<span class="st ${x.state=='Error'?'err':''}">${x.time} · ${x.recipe}<br>${x.state}${x.detail?' — '+x.detail:''}</span>`+
 (x.changes&&Object.keys(x.changes).length?changesBox(x):'')+
 (x.checks&&x.checks.length&&(x.ready||x.state=='Listo')?checksBox(x):'')+
 (x.ready&&x.colors&&x.colors.length?colorPicker(x):'')+
 (x.ready?`<div class=btns><button class=ok onclick="act('${x.id}','print')">Imprimir</button><button class=sec onclick="act('${x.id}','upload')">A la nube</button><button class=bad onclick="act('${x.id}','discard')">Descartar</button></div>`:'')+'</div>').join(''):'Ninguno todavía'}catch(e){}}
let savedData=null;
async function loadSaved(){try{const r=await fetch('/api/saved');const d=await jget(r);if(!r.ok)throw new Error(d.error);savedData=d;drawSaved();drawSpend()}
 catch(e){$('saved').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}}
const day=t=>new Date(t*1000).toLocaleDateString('es-ES',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
function drawSaved(){drawQueue();$('savedn').textContent=savedData.items.length?'('+savedData.items.length+')':'';const q=($('ssearch').value||'').trim().toLowerCase();
 const it=savedData.items.filter(x=>!q||(x.name+' '+(x.label||'')).toLowerCase().includes(q));$('saved').innerHTML=it.length?it.map(x=>`<div class=hist>${x.preview?`<img src="/api/saved/${encodeURIComponent(x.id)}/preview.png" loading=lazy>`:'<img alt="">'}`+
 `<div style="flex:1"><b>${x.pinned?'<span class=pin>📌</span> ':''}${esc(x.name)}</b><br>${esc(x.summary||'')}${x.cost&&!(x.summary||'').includes('€')?' · '+esc(x.cost):''}<br>`+
 `${esc(x.label||'')}<br>${day(x.date)}${x.printed?' · impresa '+x.printed+(x.printed>1?' veces':' vez'):''}`+
 `<div class=form><button class=ok onclick="reprint('${x.id}')">🔁 Imprimir otra vez</button><button class=sec onclick="pinSaved('${x.id}',${!x.pinned})">${x.pinned?'Soltar':'📌 Fijar'}</button>`+
 `<button class=sec onclick="qOp('add','${x.id}')">➕ Cola</button><button class=bad onclick="delSaved('${x.id}')">🗑️</button></div>`+
 `${x.cloud?'<div class=st>☁️ También en tu nube de Anycubic (se puede imprimir desde la app sin el PC)</div>':''}</div></div>`).join(''):
 (savedData.items.length?'Nada coincide con la búsqueda.':'Todavía no hay nada: lo que lamines aparecerá aquí.')}
function drawQueue(){const q=savedData.queue||[];$('queue').innerHTML=q.length?`<div class=job><b>🧾 Cola (${q.length})</b><div class=st>Se imprimen de una en una: cuando acabe una, retira la pieza y pulsa el botón.</div>`+
 q.map((x,i)=>`<div class=st>${i+1}. ${esc(x.name)} ${i?`<a href="#" onclick="qOp('up','${x.id}');return false">⬆️</a>`:''} <a href="#" onclick="qOp('remove','${x.id}');return false">✖️</a></div>`).join('')+
 `<div class=btns><button class=ok onclick="qNext()">Cama libre → imprimir la siguiente</button></div></div>`:''}
async function qPost(b){const r=await fetch('/api/queue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});const d=await jget(r);if(!r.ok)throw new Error(d.error);return d}
async function qOp(op,id){try{const d=await qPost({op,id});savedData.queue=d.queue;drawQueue();if(op=='add')$('queue').scrollIntoView({behavior:'smooth'})}catch(e){alert(e.message||e)}}
async function qNext(){const x=(savedData.queue||[])[0];if(!x||!bedOk('¿Imprimir «'+x.name+'»? Comprueba que la cama está libre.'))return;
 try{await qPost({op:'next'})}catch(e){const m=e.message||String(e);if(!m.startsWith(SHORT)||!confirm(m+'\n\n¿Imprimir de todas formas?')){if(!m.startsWith(SHORT))alert(m);return}
  try{await qPost({op:'next',force:true})}catch(e2){alert(e2.message||e2);return}}
 loadSaved();loadJobs();setTimeout(loadPrinter,3000)}
let albums=[],albTimer=null;
async function loadAlbums(){try{albums=(await jget(await fetch('/api/camera/albums'))).albums||[]}catch(e){albums=[]}
 $('albumc').style.display=albums.length?'':'none';if(!albums.length)return;const cur=$('albsel').value;
 $('albsel').innerHTML=albums.map(a=>`<option value="${esc(a.id)}">${esc(a.name||a.id)} · ${a.photos.length} fotos · ${day(a.photos[a.photos.length-1])}</option>`).join('');
 if(cur&&albums.some(a=>a.id==cur))$('albsel').value=cur;showAlbum()}
// Never plays by itself: it opens on the last photo (the finished print). Stop keeps the photo on screen, Play goes on
// from it, and from the first one when it was the last.
let albPos=0;const albCur=()=>albums.find(z=>z.id==$('albsel').value);
function showAlbum(){albStop();const a=albCur();if(!a)return;$('albbtns').style.display=a.photos.length>1?'':'none';albDraw(a.photos.length-1)}
function albDraw(i){const a=albCur(),ts=a.photos[albPos=i];$('albimg').src='/api/camera/albums/'+encodeURIComponent(a.id)+'/'+ts+'.jpg';
 if(albBig())$('albbigimg').src=$('albimg').src;
 $('albn').textContent=$('albbign').textContent=`${i+1}/${a.photos.length} · ${new Date(ts*1000).toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit'})}`}
function albPlay(){const a=albCur(),last=a.photos.length-1;albStop();$('albplay').disabled=true;$('albstop').disabled=false;$('albpp').textContent='⏹️';
 albDraw(albPos>=last?0:albPos+1);albTimer=setInterval(()=>{if(albPos<last)albDraw(albPos+1);if(albPos>=last)albStop()},1200)}
function albStop(){clearInterval(albTimer);albTimer=null;$('albplay').disabled=false;$('albstop').disabled=true;$('albpp').textContent='▶️'}
// Full screen, with the camera's zoom: it stays while the photos go by. The phone's back button closes it.
__ZOOM_JS__
const albBig=()=>$('albbig').classList.contains('on');
const albZoom=makeZoom($('albbox'),()=>{const i=$('albbigimg');return i.naturalWidth?i.naturalWidth/i.naturalHeight:0},$('albzn'));
function albOpen(){const a=albCur();if(!a||albBig())return;document.querySelectorAll('.albs').forEach(b=>b.style.display=a.photos.length>1?'':'none');
 $('albbigimg').src=$('albimg').src;$('albbig').classList.add('on');document.body.style.overflow='hidden';albZoom.to(1);history.pushState({alb:1},'')}
function albClose(){if(!albBig())return;albStop();$('albbig').classList.remove('on');document.body.style.overflow=''}
function albStep(d){const n=albCur().photos.length;albStop();albDraw((albPos+d+n)%n)}
addEventListener('popstate',albClose);
// ?foto=<print>/<time>: a notification was tapped. &cerca=1: already enlarged around the nozzle
async function openPhoto(){const [id,ts]=(qs.get('foto')||'').split('/');const a=albums.find(x=>x.id==id);if(!a)return;
 $('albsel').value=id;const i=a.photos.indexOf(+ts);albStop();albDraw(i<0?a.photos.length-1:i);history.replaceState(null,'','/');albOpen();
 if(qs.get('cerca')){const w=Math.min(innerWidth,innerHeight*16/9),h=w*9/16;albZoom.to(4,(innerWidth-w)/2+w*.53,(innerHeight-h)/2+h*.25)}}
async function savedPost(id,a){const r=await fetch('/api/saved/'+encodeURIComponent(id)+'/'+a,{method:'POST'});const t=await jget(r);if(!r.ok)throw new Error(t.error);return t}
async function reprint(id){try{await savedPost(id,'reprint');await loadJobs();$('jobs').scrollIntoView({behavior:'smooth'})}catch(e){alert(e.message||e)}}
async function pinSaved(id,on){try{await savedPost(id,on?'pin':'unpin');loadSaved()}catch(e){alert(e.message||e)}}
async function delSaved(id){const x=savedData.items.find(z=>z.id==id);if(!confirm('¿Borrar «'+x.name+'» de Mis impresiones? Para volver a imprimirla habrá que laminarla otra vez.'))return;
 try{await savedPost(id,'delete');loadSaved()}catch(e){alert(e.message||e)}}
const MONTHS=['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
let spendData=null;
async function loadSpend(){try{const r=await fetch('/api/spending');const d=await jget(r);if(!r.ok)throw new Error(d.error);spendData=d.spending;drawMonths()}
 catch(e){$('spend').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}}
function drawMonths(){const sp=spendData||[],n=new Date(),now=n.getFullYear()+'-'+String(n.getMonth()+1).padStart(2,'0');
 const cur=sp.find(m=>m.month==now);$('spendnow').textContent=cur?`(este mes: ${cur.cost})`:'';
 $('spend').innerHTML=sp.length?sp.map(m=>{const [y,mo]=m.month.split('-');return `<div class=hist><div style="flex:1"><b>${MONTHS[+mo-1]} ${y}</b>: ${m.cost} · ${m.grams} g · ${m.prints} impresi${m.prints>1?'ones':'ón'}`+
  `${m.unpriced?` <span class=err>(${m.unpriced} sin precio)</span>`:''}</div></div>`}).join(''):'La impresora no tiene impresiones en los últimos meses.'}
function drawSpend(){const d=savedData;
 if(document.activeElement&&document.activeElement.dataset&&document.activeElement.dataset.m)return;
 const mats=d.materials.concat(Object.keys(d.prices).filter(k=>!d.materials.includes(k)));
 $('prices').innerHTML=mats.map(m=>`<label class=st style="margin:0;font-weight:500">${esc(m)} <input class=price type=number inputmode=decimal min=0 step=0.5 data-m="${esc(m)}" value="${d.prices[m]??''}" placeholder="€/kg"></label>`).join('')}
async function savePrices(){const p={};document.querySelectorAll('#prices [data-m]').forEach(el=>{if(el.value)p[el.dataset.m]=el.value});
 const r=await fetch('/api/prices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prices:p})});const t=await jget(r);
 if(!r.ok){alert(t.error);return}document.activeElement.blur();await loadSaved();loadSpend();loadHist();alert('Precios guardados ✔')}
const RECIPES=__RECIPES__;const USER=__USER__;
let schema=null,vals={},ovr={},curPage=0;
$('alld').addEventListener('toggle',async()=>{if(!$('alld').open)return;try{if(!schema)schema=await jget(await fetch('/api/schema'));await loadVals();drawAll()}
 catch(e){$('allset').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}});
async function loadVals(){const q=new URLSearchParams({printer:$('printer').value,process:$('process').value,filament:$('filament').value});
 vals=await jget(await fetch('/api/settings?'+q))}
async function refreshAll(){if(schema&&$('alld').open){try{await loadVals()}catch(e){}drawAll()}else countAll()}
for(const k of ['printer','process','filament'])$(k).addEventListener('change',()=>setTimeout(refreshAll,50));
function countAll(){const n=Object.keys(ovr).length;$('allcount').textContent=n?`(${n} cambiado${n>1?'s':''})`:'';$('allreset').style.display=n?'':'none'}
const isNum=t=>/Float|Int|Percent/.test(t);
function inputFor(k,o){const v=k in ovr?ovr[k]:(vals[k]??'');
 if(o.type=='coBool'||o.type=='coBools')return `<input type=checkbox data-k="${k}" ${v=='1'||v=='true'?'checked':''}>`;
 if(o.enum&&!/open/.test(o.gui_type||'')){const has=o.enum.some(e=>e[0]==v);
  return `<select data-k="${k}">${has?'':`<option value="${esc(v)}">${esc(v)}</option>`}${o.enum.map(e=>`<option value="${esc(e[0])}" ${e[0]==v?'selected':''}>${esc(e[1])}</option>`).join('')}</select>`}
 if(o.multiline||/gcode|post_process|notes/.test(k))return `<textarea rows=4 data-k="${k}">${esc(v)}</textarea>`;
 return `<input type=text ${isNum(o.type)?'inputmode=decimal':''} data-k="${k}" value="${esc(v)}">`}
function row(k,prefix){const o=schema.options[k];if(!o)return '';const chg=k in ovr;
 return `<div class="opt ${chg?'chg':''}"><div class=ol onclick="this.parentNode.querySelector('.tip').classList.toggle('show')">${prefix?'<span class=st>'+esc(prefix)+' › </span>':''}${esc(o.label)} ${o.tooltip?'ⓘ':''}</div>`+
 `<div class=oi>${inputFor(k,o)}${o.sidetext?`<span class=u>${esc(o.sidetext)}</span>`:''}${chg?`<button class=rs onclick="delete ovr['${k}'];drawAll()">↺</button>`:''}</div>`+
 `<div class=tip>${esc(o.tooltip||'')}${chg&&k in vals?'\nValor del perfil: '+esc(vals[k]):''}</div></div>`}
function drawAll(){if(!schema)return;const q=$('sq').value.trim().toLowerCase();let h='';
 $('tabs').style.display=q?'none':'';$('tabs').innerHTML=schema.pages.map((p,i)=>`<button class="${i==curPage?'on':''}" onclick="curPage=${i};drawAll()">${esc(p.name)}</button>`).join('');
 if(q){let n=0;for(const p of schema.pages)for(const g of p.groups)for(const k of g.keys){const o=schema.options[k];
   if(n<80&&(o.label.toLowerCase().includes(q)||(o.tooltip||'').toLowerCase().includes(q)||k.includes(q))){h+=row(k,p.name+' › '+g.name);n++}}
  h=h||'<div class=st>Ningún ajuste coincide</div>'}
 else{const p=schema.pages[curPage];for(const g of p.groups)h+=`<h4>${esc(g.name)}</h4>`+g.keys.map(k=>row(k)).join('')}
 $('allset').innerHTML=h;$('allset').querySelectorAll('[data-k]').forEach(el=>el.onchange=()=>{const k=el.dataset.k;
  const v=el.type=='checkbox'?(el.checked?'1':'0'):el.value;const base=vals[k]??'';
  const same=el.type=='checkbox'?((base=='1'||base=='true')==(v=='1')):v===base;if(same)delete ovr[k];else ovr[k]=v;drawAll()});countAll()}
$('sq').addEventListener('input',()=>drawAll());
let cloudPage=1,cloudFiles=[];
$('cloudd').addEventListener('toggle',()=>{if($('cloudd').open&&!cloudFiles.length)loadCloud(1)});
const fsize=b=>b>1048576?(b/1048576).toFixed(1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
async function loadCloud(p){try{const r=await jget(await fetch('/api/cloud?page='+p));cloudPage=p;
 if(p==1){cloudFiles=[];if(r.store&&r.store.total)$('cloudstore').textContent=`(${r.store.used} de ${r.store.total})`}
 cloudFiles=cloudFiles.concat(r.files);$('cloudmore').style.display=r.more?'':'none';drawCloud()}
 catch(e){$('cloudlist').innerHTML='<span class=err>'+esc(e.message||e)+'</span>'}}
function drawCloud(){$('cloudlist').innerHTML=cloudFiles.length?cloudFiles.map(f=>`<div class=hist>${f.thumbnail?`<img src="${esc(f.thumbnail)}" loading=lazy>`:'<img alt="">'}`+
 `<div style="flex:1"><b>${esc(f.name)}</b><br>${f.time?new Date(f.time*1000).toLocaleDateString('es-ES',{day:'numeric',month:'short',year:'2-digit'})+' · ':''}${fsize(f.size)}${f.material_name?' · '+esc(f.material_name):''}`+
 `<div class=form>${f.printable?`<button class=ok onclick="cloudPrint(${f.id})">🖨️ Imprimir</button>`:/\.(stl|3mf|obj|step|stp|zip)$/i.test(f.name)?`<button onclick="cloudSlice(${f.id})">⚙️ Laminar y ver</button>`:''}<button class=bad onclick="cloudDel(${f.id})">🗑️</button></div></div></div>`).join(''):'No hay archivos en tu nube'}
async function cloudSlice(id){const r=await fetch('/api/cloud/slice',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,options:Object.assign({recipe:$('recipe').value},curOpts())})});
 const t=await jget(r);if(r.status==409&&t.choose){zipToken=t.pending;lastAction='preview';window._zipNames=t.choose;
  zipList(t.choose);$('msg').scrollIntoView();return}
 if(!r.ok){alert(t.error);return}loadJobs();$('jobs').scrollIntoView()}
async function cloudPrint(id){const f=cloudFiles.find(x=>x.id==id);if(!bedOk('¿Imprimir «'+f.name+'»? Comprueba que la cama está libre.'))return;
 const r=await fetch('/api/cloud/print',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,slot,level:$('level').checked,
  vibration:$('vibration').checked,flow:$('flow').checked,timelapse:$('timelapse').checked})});
 const t=await jget(r);if(!r.ok){alert(t.error);return}alert('Imprimiendo ('+t.slots+')');setTimeout(loadPrinter,3000)}
async function cloudDel(id){const f=cloudFiles.find(x=>x.id==id);if(!confirm('¿Borrar «'+f.name+'» de tu nube de Anycubic? No se puede deshacer.'))return;
 const r=await fetch('/api/cloud/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});
 if(!r.ok){alert((await jget(r)).error);return}cloudFiles=cloudFiles.filter(x=>x.id!=id);drawCloud()}
if(qs.get('ajustes')!==null)setTimeout(()=>{$('alld').open=true},600);
if(window.Kobra4App)$('appset').style.display='';
if('serviceWorker' in navigator&&isSecureContext)navigator.serviceWorker.register('/sw.js').catch(()=>{});
loadCat().then(()=>{const a=qs.get('atajo');if(a&&USER[a]){$('recipe').value=a;$('recipe').onchange()}});loadPrinter();loadJobs();loadHist();loadSaved();loadSpend();loadAlbums().then(openPhoto);loadBands();setInterval(loadSaved,20000);setInterval(loadSpend,300000);setInterval(loadJobs,4000);setInterval(loadPrinter,15000);setInterval(loadHist,60000);
</script></body></html>""".replace("__ZOOM_JS__", ZOOM_JS)

MANIFEST = {"name": "Kobra 4", "short_name": "Kobra 4", "start_url": "/", "display": "standalone",
            "background_color": "#f4f4f6", "theme_color": "#2563eb",
            "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}],
            # Android lists the installed app in "Share" (needs HTTPS, e.g. through Tailscale)
            "share_target": {"action": "/share", "method": "POST", "enctype": "multipart/form-data",
                             "params": {"title": "title", "text": "text", "url": "url",
                                        "files": [{"name": "file", "accept": [
                                            ".stl", ".3mf", ".obj", ".step", ".stp", "model/stl", "model/3mf",
                                            "application/sla", "application/vnd.ms-pki.stl",
                                            "application/octet-stream"]}]}}}
LOCAL_CAMERA_BUTTON = '''<button class="sec" onclick="location.href='/localcam'">📹 Cámara local</button>'''
LOCAL_CAMERA_PAGE = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover"><title>Cámara local · Kobra 4</title>
<style>html,body{margin:0;height:100%;background:#000;overflow:hidden;font-family:system-ui,sans-serif}
#box{position:absolute;inset:0;transform-origin:0 0;touch-action:none}#box img,#box video{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;background:#000}
#info{position:absolute;z-index:4;left:12px;right:12px;bottom:calc(128px + env(safe-area-inset-bottom));text-align:center;color:#ddd;font-size:.85em;text-shadow:0 0 5px #000;pointer-events:none}#info button{pointer-events:auto;height:36px;font-size:1em}
button{background:#fffd;color:#111;border:0;border-radius:22px;min-width:44px;height:44px;padding:0 12px;font-size:1.1em;font-weight:600}button:disabled{opacity:.45}
.b{position:absolute;z-index:5;display:flex;gap:8px}
#top{top:calc(12px + env(safe-area-inset-top));left:12px;right:12px;justify-content:space-between}#top span{display:flex;gap:8px}
#zoom{right:12px;bottom:calc(16px + env(safe-area-inset-bottom))}
#move{left:12px;bottom:calc(16px + env(safe-area-inset-bottom));display:grid;grid-template-columns:repeat(3,44px);gap:14px}
#msg{position:absolute;z-index:4;left:16px;right:16px;top:calc(70px + env(safe-area-inset-top));text-align:center;color:#fff;line-height:1.45;text-shadow:0 0 5px #000}
#msg.err{background:#7f1d1de6;border-radius:10px;padding:10px}
#cut{position:absolute;inset:0;z-index:6;display:none;touch-action:none;overflow:hidden;color:#fff;text-align:center}
#frame{position:absolute;display:none;border:2px solid #facc15;box-shadow:0 0 0 4000px #0009;pointer-events:none}
#cut p{position:absolute;z-index:1;left:16px;right:16px;top:calc(12px + env(safe-area-inset-top));margin:0;padding:10px;border-radius:10px;background:#000c;line-height:1.4;pointer-events:none}
.cutting>.b,.cutting>#info{display:none!important}
#cut div.b{left:0;right:0;justify-content:center;bottom:calc(16px + env(safe-area-inset-bottom))}</style></head><body>
<div id="box"><img id="pic" alt=""><video id="vid" muted playsinline autoplay style="display:none"></video></div><div id="msg">Conectando con la cámara local…</div>
<div id="info"><span id="mode"></span> <button id="again" style="display:none" onclick="live()">↻ Vídeo</button></div>
<div id="top" class="b"><button onclick="location.href='/'">← Volver</button><span><button class="cmd" onclick="cmd('night_on')" aria-label="Activar la visión nocturna">🌙 Sí</button><button class="cmd" onclick="cmd('night_off')" aria-label="Quitar la visión nocturna">🌙 No</button><button id="cutb" onclick="cut()" aria-label="Recortar la foto de los avisos">✂️</button></span></div>
<div id="cut"><div id="frame"></div><p>Arrastra el dedo para dejar la impresora dentro de un recuadro. Los avisos llevarán solo esa parte.</p>
<div class="b"><button id="cutok" onclick="cutSave()">Guardar</button><button id="cutall" onclick="cutSave(true)">Foto entera</button><button onclick="cutEnd()">Cancelar</button></div></div>
<div id="move" class="b"><i></i><button class="cmd" onclick="cmd('up')" aria-label="Arriba">▲</button><i></i><button class="cmd" onclick="cmd('left')" aria-label="Izquierda">◀</button><button class="cmd" onclick="cmd('down')" aria-label="Abajo">▼</button><button class="cmd" onclick="cmd('right')" aria-label="Derecha">▶</button></div>
<div id="zoom" class="b"><button onclick="zoom.by(1/1.5)" aria-label="Alejar">−</button><button id="zoomn" onclick="zoom.to(1)" aria-label="Quitar el zoom">1×</button><button onclick="zoom.by(1.5)" aria-label="Acercar">+</button></div>
<script>
__ZOOM_JS__
const $=i=>document.getElementById(i),pic=$('pic'),vid=$('vid');
const zoom=makeZoom($('box'),()=>vid.videoWidth?vid.videoWidth/vid.videoHeight:pic.naturalWidth?pic.naturalWidth/pic.naturalHeight:0,$('zoomn'));
let timer=null,busy=null,open=false,told=0,film=null,playing=false,late=0,slow=[];
const LIVE=__LIVE__,PHOTOS=__PHOTOS__;  // not every camera gives photos, or moves
if(!__MOVES__)document.querySelectorAll('.cmd').forEach(b=>b.style.display='none');
function say(t,err){$('msg').textContent=t||'';$('msg').className=err?'err':'';$('msg').style.display=t?'':'none'}
function mode(t,retry){$('mode').textContent=t;$('again').style.display=retry?'':'none'}
async function fail(r){let t={};try{t=await r.json()}catch(e){}return new Error(r.status==401?'Vuelve a entrar con la contraseña de la página.':t.error||'Sin respuesta del PC.')}
// Photos: one at a time, the next is asked for 1 s after the last one has arrived (5 s after an error). They are also
// what is seen while the video starts, and when it fails
async function look(){if(!PHOTOS||!open||busy||playing)return;const me=busy=new AbortController();let wait=1000;
 try{const r=await fetch('/api/localcam/photo.jpg',{signal:me.signal,cache:'no-store'});if(!r.ok)throw await fail(r);
  const old=pic.src,url=URL.createObjectURL(await r.blob());pic.src=url;await pic.decode().catch(()=>{});if(old)URL.revokeObjectURL(old);
  if(Date.now()>told)say('')}
 catch(e){wait=5000;if(!me.signal.aborted&&!playing)say(e instanceof TypeError?'Sin conexión con el PC.':e.message,true)}
 if(busy==me)busy=null;if(open&&!busy&&!playing){clearTimeout(timer);timer=setTimeout(look,wait)}}
// Live video: MP4 fragments from the PC into a MediaSource (MSE), over the page's own connection and password
async function live(){if(!LIVE||!open||film)return;const me=film=new AbortController(),gone=()=>me.signal.aborted;let why='',url='',dog=null;
 const wait=(o,ev)=>new Promise((ok,no)=>{o.addEventListener(ev,ok,{once:true});me.signal.addEventListener('abort',()=>no(new Error('')),{once:true})});
 mode('Conectando el vídeo…');
 try{const MS=window.ManagedMediaSource||window.MediaSource;if(!MS)throw new Error('este navegador no puede');
  let last=Date.now(),seen=-1;
  dog=setInterval(()=>{if(vid.currentTime!=seen&&vid.readyState>1){seen=vid.currentTime;last=Date.now()}
   else if(Date.now()-last>(playing?8000:12000)){why='no llega imagen';me.abort()}},500);
  const r=await fetch('/api/localcam/video',{signal:me.signal,cache:'no-store'});if(!r.ok)throw await fail(r);
  const type=r.headers.get('Content-Type');if(!MS.isTypeSupported(type))throw new Error('este navegador no puede con su formato');
  const ms=new MS();vid.disableRemotePlayback=true;vid.src=url=URL.createObjectURL(ms);if(ms.readyState!='open')await wait(ms,'sourceopen');
  // Reading never waits for the player: what piled up is given to it in one go
  const sb=ms.addSourceBuffer(type),read=r.body.getReader();let queue=[],ended=false,wake=()=>{},base=Infinity;
  me.signal.addEventListener('abort',()=>wake(),{once:true});
  (async()=>{try{for(;;){const {done,value}=await read.read();if(done)break;queue.push(value);wake()}}catch(e){}ended=true;wake()})();
  while(!gone()){if(!queue.length){if(ended)break;await new Promise(ok=>wake=ok);continue}
   const all=new Uint8Array(queue.reduce((n,q)=>n+q.length,0));let at=0;for(const q of queue){all.set(q,at);at+=q.length}queue=[];
   sb.appendBuffer(all);if(sb.updating)await wait(sb,'updateend');
   const b=vid.buffered;if(!b.length)continue;const end=b.end(b.length-1),lag=end-vid.currentTime;
   // The video's clock against the phone's: if it falls behind, it is piling up on the way and only a new start helps
   const behind=performance.now()/1000-end;base=Math.min(base,behind);late=behind-base;
   if(late>2.5){const now=Date.now();slow=slow.filter(t=>now-t<60000).concat(now);why=slow.length>2?'la conexión no da para tanto':'retraso';me.abort();break}
   if(lag>1.5||vid.currentTime<b.start(b.length-1))vid.currentTime=Math.max(b.start(b.length-1),end-.15);  // back to live
   vid.playbackRate=lag>.35?1.1:1;if(vid.paused)vid.play().catch(()=>{});
   if(!playing&&vid.readyState>2){playing=true;clearTimeout(timer);if(busy){busy.abort();busy=null}
    vid.style.display='';zoom.place();mode('● En directo');if(Date.now()>told)say('')}
   if(vid.currentTime-b.start(0)>30){sb.remove(0,vid.currentTime-10);if(sb.updating)await wait(sb,'updateend')}}
  if(!gone())why='se ha cortado'}
 catch(e){if(!gone())why=e instanceof TypeError?'se ha cortado':e.message}
 clearInterval(dog);me.abort();vid.removeAttribute('src');vid.load();if(url)URL.revokeObjectURL(url);vid.style.display='none';playing=false;
 if(film==me)film=null;if(open&&why=='retraso'){look();return live()}
 if(open&&!film){mode((PHOTOS?'Fotos · vídeo: ':'Sin vídeo: ')+(why||'se ha cortado'),true);if(!PHOTOS)say('');look()}}
function start(){if(open)return;open=true;look();live()}
function stop(){open=false;clearTimeout(timer);if(busy){busy.abort();busy=null}if(film){film.abort();film=null}}
document.addEventListener('visibilitychange',()=>document.hidden?stop():start());addEventListener('pagehide',stop);addEventListener('pageshow',()=>{if(!document.hidden)start()});
async function cmd(name){const all=document.querySelectorAll('.cmd');all.forEach(b=>b.disabled=true);
 try{const r=await fetch('/api/localcam/cmd',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:name})});if(!r.ok)throw await fail(r);
  if((await r.json()).moved&&!view.moved){view.moved=true;tell('Has movido la cámara: los avisos llevarán la foto entera hasta que marques otra vez la impresora con ✂️.')}}
 catch(e){told=Date.now()+4000;say(e instanceof TypeError?'Sin conexión con el PC.':e.message,true)}
 all.forEach(b=>b.disabled=false)}
// ✂️ The part of the photo with the printer, for the notices: a box dragged over the whole picture (fractions of it)
let view=__VIEW__,box4=null,from=null;
if(!PHOTOS)$('cutb').style.display='none';
function seen(){const W=innerWidth,H=innerHeight,r=pic.naturalWidth?pic.naturalWidth/pic.naturalHeight:16/9,w=Math.min(W,H*r),h=w/r;return {x:(W-w)/2,y:(H-h)/2,w,h}}
function drawCut(){const s=seen(),f=$('frame').style,b=box4;f.display=b?'block':'none';if(b){f.left=s.x+b[0]*s.w+'px';f.top=s.y+b[1]*s.h+'px';f.width=(b[2]-b[0])*s.w+'px';f.height=(b[3]-b[1])*s.h+'px'}
 $('cutok').disabled=!b||b[2]-b[0]<.1||b[3]-b[1]<.1}
function cut(){zoom.to(1);box4=view.view||null;$('cutall').style.display=view.view?'':'none';$('cut').style.display='block';document.body.className='cutting';drawCut()}
function cutEnd(){$('cut').style.display='none';document.body.className=''}
function spot(e){const s=seen(),c=v=>Math.min(1,Math.max(0,v));return [c((e.clientX-s.x)/s.w),c((e.clientY-s.y)/s.h)]}
$('cut').addEventListener('pointerdown',e=>{if(e.target.tagName=='BUTTON')return;from=spot(e);$('cut').setPointerCapture(e.pointerId)});
$('cut').addEventListener('pointermove',e=>{if(!from)return;const p=spot(e);box4=[Math.min(from[0],p[0]),Math.min(from[1],p[1]),Math.max(from[0],p[0]),Math.max(from[1],p[1])];drawCut()});
for(const n of ['pointerup','pointercancel'])$('cut').addEventListener(n,()=>from=null);
addEventListener('resize',()=>{if($('cut').style.display=='block')drawCut()});
function tell(t,err){told=Date.now()+6000;say(t,err);setTimeout(()=>{if(Date.now()>=told)say('')},6100)}
async function cutSave(all){try{const r=await fetch('/api/localcam/view',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({view:all?null:box4})});
  if(!r.ok)throw await fail(r);view=await r.json();cutEnd();tell(all?'Los avisos llevarán la foto entera.':'Guardado ✔ Los avisos llevarán solo ese recuadro.')}
 catch(e){cutEnd();tell(e instanceof TypeError?'Sin conexión con el PC.':e.message,true)}}
if(!document.hidden)start();
</script></body></html>""".replace("__ZOOM_JS__", ZOOM_JS)

CAMERA_PAGE = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover"><title>Cámara · Kobra 4</title>
<style>html,body{margin:0;height:100%;background:#000;overflow:hidden;font-family:system-ui,sans-serif}
#video{position:absolute;inset:0;transform-origin:0 0;touch-action:none}#video video{object-fit:contain!important}
#zoom{position:absolute;right:12px;bottom:calc(16px + env(safe-area-inset-bottom));z-index:5;display:none;gap:8px}
#zoom button{background:#fffd;color:#111;border:0;border-radius:22px;min-width:44px;height:44px;padding:0 12px;font-size:1.1em;font-weight:600}
#status{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:20px;color:#ddd;text-align:center;line-height:1.5}
#back{position:absolute;top:12px;left:12px;z-index:5;background:#fffd;color:#111;border:0;border-radius:20px;padding:10px 16px;font-size:1em;font-weight:600}
.spinner{width:28px;height:28px;border:3px solid #555;border-top-color:#ddd;border-radius:50%;animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}</style></head><body>
<button id="back" onclick="location.href='/'">← Volver</button>
<div id="video"></div><div id="status"><div class="spinner"></div></div>
<div id="zoom"><button onclick="zoomBy(1/1.5)" aria-label="Alejar">−</button><button id="zoomn" onclick="zoomTo(1)" aria-label="Quitar el zoom">1×</button><button onclick="zoomBy(1.5)" aria-label="Acercar">+</button></div>
<script>
// The printer streams through Agora's WebRTC service; its web SDK (MIT) comes from a CDN, as in the fork's camera page
const SDK=["https://cdn.jsdelivr.net/npm/agora-rtc-sdk-ng@4.24.4/AgoraRTC_N-production.js","https://unpkg.com/agora-rtc-sdk-ng@4.24.4/AgoraRTC_N-production.js"];
const box=document.getElementById('status');let client=null;
function show(t){box.textContent=t||'';box.style.display=t?'flex':'none';document.getElementById('zoom').style.display=t?'none':'flex'}
__ZOOM_JS__
const vbox=document.getElementById('video'),zoom=makeZoom(vbox,()=>{const v=vbox.querySelector('video');return v&&v.videoWidth?v.videoWidth/v.videoHeight:0},document.getElementById('zoomn'));
const zoomBy=zoom.by,zoomTo=zoom.to,place=zoom.place;
function sdk(i){return new Promise((ok,ko)=>{if(window.AgoraRTC)return ok(window.AgoraRTC);if(i>=SDK.length)return ko();
 const s=document.createElement('script');s.src=SDK[i];s.onload=()=>ok(window.AgoraRTC);s.onerror=()=>sdk(i+1).then(ok,ko);document.head.appendChild(s)})}
function b64(v){const b=atob(v),a=new Uint8Array(b.length);for(let i=0;i<b.length;i++)a[i]=b.charCodeAt(i);return a}
async function play(u){const t=await client.subscribe(u,'video');t.play(document.getElementById('video'),{fit:'contain'});show('');if(SNAP)grab()}
// ?snap=…: the PC's hidden Edge taking a photo. Once the video moves, one frame goes back to the PC
const SNAP=new URLSearchParams(location.search).get('snap');
function grab(){const v=document.querySelector('#video video');
 if(!v||v.readyState<2||!v.videoWidth)return setTimeout(grab,500);
 setTimeout(()=>{const c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;
  c.getContext('2d').drawImage(v,0,0);fetch('/api/camera/frame?snap='+encodeURIComponent(SNAP),{method:'POST',body:c.toDataURL('image/jpeg',0.85)+'\n'+gray(v)+'\n'+near(v)})},1500)}
// a close-up around the nozzle, always in the same place of the picture (the camera goes up with it), as wide as a notification
function near(v){const c=document.createElement('canvas'),W=v.videoWidth,H=v.videoHeight;c.width=1024;c.height=512;const x=c.getContext('2d');
 x.imageSmoothingQuality='high';x.drawImage(v,W*.35,H*.09,W*.36,H*.32,0,0,1024,512);return c.toDataURL('image/jpeg',0.88)}
// a small grey copy (64x36) for the PC's failure watch: Python has no JPEG decoder
function gray(v){const W=64,H=36,c=document.createElement('canvas');c.width=W;c.height=H;const x=c.getContext('2d');x.drawImage(v,0,0,W,H);
 const d=x.getImageData(0,0,W,H).data;let s='';for(let i=0;i<W*H;i++)s+=String.fromCharCode(Math.round(0.299*d[4*i]+0.587*d[4*i+1]+0.114*d[4*i+2]));return W+'x'+H+':'+btoa(s)}
async function start(){
 if(!isSecureContext){show('En el navegador, la cámara solo funciona por HTTPS: ábrela con la app Kobra 4, o desde la dirección https://…ts.net de Tailscale (o en el propio PC).');return}
 let A;try{A=await sdk(0)}catch(e){show('No se pudo cargar el reproductor de vídeo. Comprueba la conexión a internet.');return}
 let s;try{const r=await fetch('/api/camera'+(SNAP?'?snap='+encodeURIComponent(SNAP):''),{method:'POST'});const t=await r.text();try{s=JSON.parse(t)}catch(x){throw new Error('sin respuesta del PC')}if(!r.ok)throw new Error(s.error)}catch(e){show('No se pudo abrir la cámara: '+(e.message||e));return}
 A.setLogLevel(3);client=A.createClient({mode:'live',codec:'h264',role:'host'});
 client.on('user-published',(u,m)=>{if(m==='video')play(u)});const end=()=>show('La emisión ha terminado. Vuelve a abrir la cámara.');
 client.on('user-unpublished',end);client.on('user-left',end);client.on('token-privilege-did-expire',end);
 client.on('connection-state-change',st=>{if(st==='DISCONNECTED')end()});
 try{client.setEncryptionConfig(String(s.encryption_mode).toLowerCase().replace(/_/g,'-'),s.encryption_key,b64(s.encryption_kdf_salt));
  await client.join(s.appid,s.channel,s.rtc_token||null,s.client_uid||null);show('Esperando la imagen de la impresora…');
  for(const u of client.remoteUsers)if(u.hasVideo)await play(u)}catch(e){console.error(e);show('No se pudo conectar con la cámara.')}}
addEventListener('pagehide',()=>{if(client)client.leave()});start();
</script></body></html>""".replace("__ZOOM_JS__", ZOOM_JS)
SERVICE_WORKER = "self.addEventListener('fetch', () => {});"
LOGIN_PAGE = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover"><title>Kobra 4</title><link rel="manifest" href="/manifest.json">
<style>body{font-family:system-ui,sans-serif;background:#f4f4f6;display:flex;justify-content:center;padding-top:15vh;margin:0}
form{background:#fff;padding:24px;border-radius:14px;box-shadow:0 1px 3px #0002;width:300px}
input,button{width:100%;font-size:1.1em;padding:12px;margin-top:10px;border-radius:10px;box-sizing:border-box}
input{border:1px solid #ccc}button{border:0;background:#2563eb;color:#fff;font-weight:600}.e{color:#b91c1c}</style></head>
<body><form method="post" action="/login"><b>🖨️ Kobra 4</b><input type="hidden" name="next" value="__NEXT__">
<input type="password" name="password" placeholder="Contraseña" autofocus>__ERR__<button>Entrar</button></form></body></html>"""
COOKIE = "k4auth"


def auth_cookie_value(password: str) -> str:
    return hmac.new(password.encode(), b"kobra4-server", "sha256").hexdigest()


def parse_multipart(content_type: str, body: bytes) -> dict:
    """name -> (filename, bytes) or text, for the share target's form."""
    from email.parser import BytesParser
    from email.policy import HTTP
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
    out = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        data = part.get_payload(decode=True) or b""
        if filename:
            out.setdefault(name, (filename, data))
        else:
            out[name] = data.decode("utf-8", "replace")
    return out
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect x="4" y="4" width="56" height="56" rx="12" '
        'fill="#2563eb"/><rect x="18" y="18" width="28" height="12" fill="#fff"/><rect x="14" y="34" width="36" '
        'height="14" fill="#fff"/></svg>')


def escape_job(job: dict) -> dict:
    return {k: html.escape(str(v)) if isinstance(v, str) else v for k, v in job.items() if not k.startswith("_")}


def make_handler(cfg: dict, jobs: Jobs):
    password = cfg["web"].get("password", "")
    shared: dict = {}  # token -> path of a file shared from the phone, until the page sends it
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _has_auth(self) -> bool:
            parts = urllib.parse.urlsplit(self.path)
            snap = (urllib.parse.parse_qs(parts.query).get("snap") or [""])[0]
            if snap and parts.path in ("/camera", "/api/camera", "/api/camera/frame") and \
                    jobs.snap_ok(snap, self.client_address[0]):  # the hidden Edge taking a photo
                self.path, self.snap = parts.path, True
                return True
            token = (urllib.parse.parse_qs(parts.query).get("t") or [""])[0]
            if token and parts.path == "/api/failwatch" and jobs.fail_token_ok(token):  # the ntfy buttons
                self.path = parts.path + "?" + parts.query
                return True
            given = self.headers.get(orca_bridge.HEADER, "")
            if given and parts.path.startswith("/api/orca/") and orca_bridge.is_local(self.client_address[0]) and \
                    hmac.compare_digest(given.encode(), jobs.orca_token.encode()):  # OrcaSlicer on this PC
                return True
            if not password:
                return True
            for item in self.headers.get("Cookie", "").split(";"):
                key, _, value = item.strip().partition("=")
                if key == COOKIE and hmac.compare_digest(value.encode(), auth_cookie_value(password).encode()):
                    return True
            header = self.headers.get("Authorization", "")
            if header.startswith("Basic "):
                try:
                    _, _, given = base64.b64decode(header[6:]).decode("utf-8").partition(":")
                except Exception:
                    given = ""
                if hmac.compare_digest(given.encode(), password.encode()):
                    return True
            return False

        def _authorized(self) -> bool:
            if self._has_auth():
                return True
            if self.path.startswith("/api/"):
                self._json(401, {"error": "Vuelve a abrir la página y entra con la contraseña"})
            else:
                self._login_page(self.path)
            return False

        def _login_page(self, next_path: str, error: str = ""):
            next_path = next_path if next_path.startswith("/") and not next_path.startswith("//") else "/"
            self._send(401 if error else 200, LOGIN_PAGE.replace("__NEXT__", html.escape(next_path))
                       .replace("__ERR__", f'<div class="e">{html.escape(error)}</div>' if error else ""),
                       "text/html; charset=utf-8")

        def _redirect(self, location: str, cookie: str = ""):
            self.send_response(303)
            self.send_header("Location", location)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _read_body(self, limit: int) -> bytes:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= limit:
                raise ValueError("Demasiado grande")
            return self.rfile.read(length)

        def _send(self, status, body, ctype="application/json; charset=utf-8"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _live_video(self):
            """The local camera's video, as it comes, until the phone leaves."""
            video = jobs.live_video.open()
            try:
                self.send_response(200)
                self.send_header("Content-Type", video.getheader("Content-Type"))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")  # no length: it ends when it ends
                self.end_headers()
                self.close_connection = True
                self.connection.settimeout(15)  # a phone that stopped listening
                while not jobs.closed.is_set():
                    data = video.read1(65536)
                    if not data:
                        break
                    self.wfile.write(data)
            except (OSError, http.client.HTTPException):  # the phone left, or the camera stopped: the page goes to photos
                pass
            finally:
                jobs.live_video.release(video)

        def _json(self, status, obj):
            self._send(status, json.dumps(obj, ensure_ascii=False))

        def do_GET(self):
            if self.path == "/manifest.json":  # the browser fetches these without credentials
                return self._send(200, json.dumps(MANIFEST), "application/manifest+json")
            if self.path == "/icon.svg":
                return self._send(200, ICON, "image/svg+xml")
            if self.path == "/sw.js":
                return self._send(200, SERVICE_WORKER, "text/javascript")
            if self.path == "/viewer.js":
                return self._send(200, VIEWER_JS, "text/javascript; charset=utf-8")
            if self.path.startswith("/orca?"):  # Orca's "Spools and spending" link: in without the password
                token = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("t") or [""])[0]
                if token and orca_bridge.is_local(self.client_address[0]) and \
                        hmac.compare_digest(token.encode(), jobs.orca_token.encode()):
                    return self._redirect("/#bobinas", f"{COOKIE}={auth_cookie_value(password)}; Path=/; "
                                                       "Max-Age=31536000; HttpOnly; SameSite=Lax")
                return self._login_page("/#bobinas")
            if not self._authorized():
                return
            try:
                if self.path.startswith("/api/saved/") and self.path.endswith("/preview.png"):
                    path = jobs.library.preview_path(urllib.parse.unquote(self.path.split("/")[3]))
                    if not os.path.isfile(path):
                        return self._json(404, {"error": "Sin vista previa"})
                    with open(path, "rb") as f:
                        return self._send(200, f.read(), "image/png")
                if self.path.startswith("/api/pending/"):
                    parts = urllib.parse.urlsplit(self.path)
                    with lock:
                        path = shared.get(urllib.parse.unquote(parts.path.split("/")[3]), "")
                    if not path or not os.path.isfile(path):
                        return self._json(404, {"error": "El archivo compartido ya no está"})
                    member = (urllib.parse.parse_qs(parts.query).get("m") or [""])[0]
                    if member:  # one model of a ZIP, to look at it before choosing
                        return self._send(200, slicing.read_from_zip(path, member), "application/octet-stream")
                    with open(path, "rb") as f:
                        return self._send(200, f.read(), "application/octet-stream")
                if self.path.startswith("/api/events?"):
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    return self._json(200, events_since(int((q.get("since") or ["-1"])[0])))
                if self.path.startswith("/api/events/") and self.path.endswith(".png"):
                    wanted = self.path.split("/")[3][:-4]
                    with EVENTS_LOCK:
                        picture = next((e["_picture"] for e in EVENTS if str(e["id"]) == wanted), "")
                    if not picture or not os.path.isfile(picture):
                        return self._json(404, {"error": "Sin imagen"})
                    with open(picture, "rb") as f:
                        return self._send(200, f.read(), "image/png")
                if self.path == "/api/review":
                    return self._json(200, {**jobs.review_settings(), "default": gcode_check.DEFAULT_BANDS,
                                            "material_defaults": {k: {} for k in gcode_check.MATERIALS}})
                if self.path == "/api/saved":
                    return self._json(200, {"items": jobs.library.listing(), "prices": jobs.library.prices(),
                                            "materials": library.MATERIALS, "queue": jobs.queue_items()})
                if self.path == "/api/spools":
                    return self._json(200, jobs.spools.state())
                if self.path.split("?")[0] == "/api/stock":
                    fresh = "fresh=1" in self.path
                    stock = jobs.stock(max_age=0 if fresh else 120)
                    return self._json(200, {**stock, "links": jobs.spools.links(), "waiting": jobs.spools.waiting()}
                                      if stock else {"none": True})
                if self.path == "/api/camera/albums":
                    return self._json(200, {"albums": jobs.albums()})
                if self.path.startswith("/api/camera/albums/") and self.path.endswith(".jpg"):
                    bits = self.path.split("/")
                    with open(jobs.album_photo(bits[4], bits[5][:-4]), "rb") as f:
                        return self._send(200, f.read(), "image/jpeg")
                if self.path == "/api/spending":
                    return self._json(200, {"spending": jobs.printer_spending()})
                if self.path.startswith("/api/jobs/") and self.path.endswith("/preview.png"):
                    job = jobs.find(urllib.parse.unquote(self.path.split("/")[3]))
                    if not job or not job.get("_preview") or not os.path.isfile(job["_preview"]):
                        return self._json(404, {"error": "Sin vista previa"})
                    with open(job["_preview"], "rb") as f:
                        return self._send(200, f.read(), "image/png")
                if self.path == "/api/jobs":
                    with jobs.lock:
                        data = [escape_job(j) for j in jobs.history]
                    self._json(200, data)
                elif self.path == "/api/catalog":
                    self._json(200, slicing.kobra4_catalog(cfg["profiles_dir"]))
                elif self.path == "/api/printer":
                    self._json(200, dict(jobs.printer_status(), photo=jobs.photo(),
                                         photo_page=getattr(jobs, "photo_from", "/camera")))
                elif self.path.startswith("/api/camera/photo.jpg"):
                    if not jobs.photo(max_age=7 * 86400):
                        return self._json(404, {"error": "Aún no hay foto de la cámara"})
                    with open(jobs.photo_path(), "rb") as f:
                        return self._send(200, f.read(), "image/jpeg")
                elif self.path == "/api/cloud/token":  # the app keeps it to print from the cloud with the PC off
                    self._json(200, {"token": cfg.get("anycubic_token", ""), "printer": cfg.get("printer", "")})
                elif self.path == "/api/ha/access":  # the app keeps it only if "Spoolman sin el PC" is on
                    via_ha = jobs.ha.via_ha and not jobs.ha.spoolman_url  # else the phone has no use for HA's token
                    self._json(200, {"url": cfg.get("ha_url", "") if via_ha else "",
                                     "token": cfg.get("ha_token", "") if via_ha else "",
                                     "addon": cfg.get("spoolman_addon") or homeassist.SPOOLMAN_ADDON,
                                     "spoolman": homeassist.for_phone(jobs.ha.spoolman_url,
                                                                      self.headers.get("Host", ""))})
                elif self.path == "/api/schema":
                    self._json(200, slicing.settings_schema())
                elif self.path.startswith("/api/settings?"):
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    printer = (q.get("printer") or [DEFAULT_PRINTER])[0]
                    filament = (q.get("filament") or ["auto"])[0]
                    if filament == "auto":
                        filament = f"Anycubic PLA @{printer}"
                    self._json(200, slicing.preset_values(cfg["profiles_dir"], {
                        "process": (q.get("process") or [f"0.20mm Standard @{printer}"])[0], "filament": filament}))
                elif self.path.startswith("/api/cloud?"):
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    self._json(200, jobs.cloud_files(int((q.get("page") or ["1"])[0])))
                elif self.path == "/api/history" or self.path.startswith("/api/history?"):
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    self._json(200, jobs.printer_history(int((q.get("page") or ["1"])[0])))
                elif self.path == "/localcam":
                    camera, page = jobs.local_camera, LOCAL_CAMERA_PAGE
                    for mark, on in (("__LIVE__", jobs.live_video.ready), ("__PHOTOS__", camera.gives_photos or not camera.ready),
                                     ("__MOVES__", camera.moves)):
                        page = page.replace(mark, "true" if on else "false")
                    page = page.replace("__VIEW__", json.dumps(camera.view))
                    self._send(200, page, "text/html; charset=utf-8")
                elif self.path == "/api/localcam/video":
                    self._live_video()
                elif self.path == "/api/localcam/photo.jpg":
                    self._send(200, jobs.local_camera.photo(), "image/jpeg")
                elif self.path == "/camera":
                    self._send(200, CAMERA_PAGE, "text/html; charset=utf-8")
                elif self.path in ("/", "/index.html") or self.path.startswith("/?"):
                    user = load_user_recipes(cfg)
                    options = "".join(f'<option>{html.escape(r["name"])}</option>' for r in cfg["recipes"])
                    if user:
                        options += '<optgroup label="Mis atajos">' + "".join(
                            f'<option>{html.escape(r["name"])}</option>' for r in user) + "</optgroup>"
                    recipes = json.dumps({r["name"]: r for r in cfg["recipes"]}, ensure_ascii=False).replace("</", "<\\/")
                    users = json.dumps({r["name"]: r["options"] for r in user}, ensure_ascii=False).replace("</", "<\\/")
                    page = (PAGE.replace("__OPTIONS__", options).replace("__RECIPES__", recipes).replace("__USER__", users)
                            .replace("__LOCALCAM__", LOCAL_CAMERA_BUTTON if jobs.local_camera.ready else "")
                            .replace("__LEVEL__", "checked" if cfg.get("auto_leveling") else "")
                            .replace("__VERSION__", VERSION).replace("__CREATOR__", CREATOR))
                    self._send(200, page, "text/html; charset=utf-8")
                else:
                    self._json(404, {"error": "no existe"})
            except (ac.CloudError, slicing.SliceError, local_camera.CameraError, ValueError) as e:
                self._json(502, {"error": str(e)})
            except Exception as e:  # never leave the phone with an empty answer
                log_exception(self.path, e)
                self._json(500, {"error": f"Error inesperado ({type(e).__name__}: {e}). Detalles en errores.log"})

        def do_POST(self):
            if self.path == "/login":
                form = urllib.parse.parse_qs(self._read_body(10000).decode("utf-8", "replace"))
                given = (form.get("password") or [""])[0]
                next_path = (form.get("next") or ["/"])[0]
                if password and not hmac.compare_digest(given.encode(), password.encode()):
                    return self._login_page(next_path, "Contraseña incorrecta")
                return self._redirect(next_path if next_path.startswith("/") and not next_path.startswith("//") else "/",
                                      f"{COOKIE}={auth_cookie_value(password)}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax")
            if not self._authorized():
                return
            try:
                if self.path == "/share":
                    return self._share()
                if self.path == "/api/pending":  # the Android app's "Share": keep the file, the page then opens it
                    name = os.path.basename(urllib.parse.unquote_plus(self.headers.get("X-Filename", ""))) or "modelo.stl"
                    data = self._read_body(MAX_UPLOAD)
                    if not data:
                        raise ValueError("Archivo vacío")
                    if not name.lower().endswith(UPLOAD_EXTENSIONS):
                        name += ".zip" if data[:4] == b"PK\x03\x04" else ".stl"
                    folder = new_folder(os.path.join(cfg["work_dir"], "entrada"))
                    path = os.path.join(folder, name)
                    with open(path, "wb") as f:
                        f.write(data)
                    token = secrets.token_urlsafe(12)
                    with lock:
                        shared[token] = path
                    return self._json(200, {"pending": token, "name": name})
                parts = self.path.strip("/").split("/")
                if len(parts) == 3 and parts[:2] == ["api", "printer"]:
                    return self._json(200, jobs.control(parts[2]))
                if self.path == "/api/recipes":
                    body = json.loads(self._read_body(20000) or b"{}")
                    save_user_recipe(cfg, str(body.get("name") or ""), body.get("options") or {}, bool(body.get("delete")))
                    return self._json(200, {"ok": True})
                if self.path == "/api/cloud/slice":
                    body = json.loads(self._read_body(50000) or b"{}")
                    options = body.get("options") or {}
                    resolve_recipe(cfg, options)
                    try:
                        name = model_from(jobs.cloud_model(int(body["id"])))
                    except NeedChoice as choice:
                        token = secrets.token_urlsafe(12)
                        with lock:
                            shared[token] = choice.path
                        return self._json(409, {"error": str(choice), "choose": choice.names, "pending": token})
                    return self._json(200, escape_job(jobs.add(name, options, "preview", "nube")))
                if self.path in ("/api/cloud/print", "/api/cloud/delete"):
                    body = json.loads(self._read_body(20000) or b"{}")
                    if self.path == "/api/cloud/delete":
                        return self._json(200, jobs.cloud_delete(int(body["id"])))
                    return self._json(200, jobs.cloud_print(int(body["id"]), body))
                if self.path == "/api/localcam/cmd":
                    body = json.loads(self._read_body(200) or b"{}")
                    return self._json(200, jobs.local_camera.command(body.get("cmd") if isinstance(body, dict) else None))
                if self.path == "/api/localcam/view":
                    body = json.loads(self._read_body(500) or b"{}")
                    return self._json(200, jobs.local_camera.set_view(body["view"] if isinstance(body, dict) else 0))
                if self.path == "/api/camera":
                    return self._json(200, jobs.camera())
                if self.path == "/api/camera/frame":
                    if not getattr(self, "snap", False):
                        return self._json(403, {"error": "Solo para la foto automática"})
                    return self._json(200, jobs.save_frame(self._read_body(8 * 1024 * 1024)))
                if self.path.split("?")[0] == "/api/failwatch":
                    query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    body = json.loads(self._read_body(2000) or b"{}")
                    return self._json(200, jobs.fail_answer(body.get("op") or (query.get("op") or [""])[0]))
                if self.path in ("/api/orca/spools", "/api/orca/calibration"):
                    body = json.loads(self._read_body(10000) or b"{}")
                    return self._json(200, jobs.orca_spools(body) if self.path.endswith("spools")
                                      else jobs.orca_calibration(body))
                if self.path == "/api/orca/review":
                    return self._json(200, jobs.orca_review(json.loads(self._read_body(10000) or b"{}")))
                if self.path == "/api/orca/token":
                    return self._json(200, jobs.orca_login(json.loads(self._read_body(10000) or b"{}")))
                if self.path in ("/api/orca/check", "/api/orca/sent"):
                    body = json.loads(self._read_body(100000) or b"{}")
                    return self._json(200, jobs.orca_check(body) if self.path.endswith("check") else jobs.orca_sent(body))
                if self.path == "/api/spoolman/nfc":
                    return self._json(200, jobs.add_nfc_spool(json.loads(self._read_body(10000) or b"{}")))
                if self.path == "/api/spoolman/link":
                    body = json.loads(self._read_body(2000) or b"{}")
                    return self._json(200, jobs.link_spool(int(body["slot"]), body.get("spool"), body.get("t"),
                                                           body.get("waiting"), bool(body.get("weighed"))))
                if self.path == "/api/review":
                    body = json.loads(self._read_body(10000) or b"{}")
                    return self._json(200, jobs.set_review_settings(body))
                if self.path == "/api/prices":
                    body = json.loads(self._read_body(10000) or b"{}")
                    jobs._history_cache = (0.0, None)  # its costs are worked out with the prices
                    return self._json(200, {"prices": jobs.library.set_prices(body.get("prices") or {})})
                if len(parts) == 4 and parts[:2] == ["api", "saved"]:
                    entry_id = urllib.parse.unquote(parts[2])
                    if parts[3] == "reprint":
                        return self._json(200, escape_job(jobs.add_saved(entry_id)))
                    if parts[3] in ("pin", "unpin"):
                        jobs.library.pin(entry_id, parts[3] == "pin")
                    elif parts[3] == "delete":
                        jobs.library.delete(entry_id)
                    else:
                        return self._json(404, {"error": "no existe"})
                    return self._json(200, {"ok": True})
                if self.path == "/api/queue":
                    body = json.loads(self._read_body(10000) or b"{}")
                    if body.get("op") == "next":
                        return self._json(200, escape_job(jobs.queue_next(bool(body.get("force")))))
                    return self._json(200, {"queue": jobs.queue_change(str(body.get("op") or ""), str(body.get("id") or ""))})
                if self.path == "/api/spools":
                    body = json.loads(self._read_body(10000) or b"{}")
                    if "items" in body:  # mappings of prints the app sent with the PC off
                        jobs.spools.remember_many(body["items"])
                        return self._json(200, {"ok": True})
                    state = jobs.spools.set(int(body["slot"]), body.get("grams"))
                    jobs._printer_cache = (0.0, None)
                    return self._json(200, {"left": state})
                if self.path in ("/api/ace/dry", "/api/ace/slot"):
                    body = json.loads(self._read_body(10000) or b"{}")
                    if self.path == "/api/ace/dry":
                        return self._json(200, jobs.dry(int(body["unit"]), int(body.get("temp") or 0),
                                                        int(body.get("minutes") or 0)))
                    return self._json(200, jobs.set_slot(int(body["slot"]), str(body["type"]), str(body["color"])))
                if len(parts) == 4 and parts[:2] == ["api", "jobs"]:
                    body = self._read_body(20000)
                    data = json.loads(body) if body.strip() else {}
                    job = jobs.act(urllib.parse.unquote(parts[2]), parts[3], data.get("slots"), data.get("values"),
                                   data.get("pick"), str(data.get("name") or ""), force=bool(data.get("force")))
                    return self._json(200, escape_job(job))
                if self.path != "/api/upload":
                    return self._json(404, {"error": "no existe"})
                options = json.loads(urllib.parse.unquote(self.headers.get("X-Options", "")) or "{}")
                if not isinstance(options, dict):
                    raise ValueError("Opciones no válidas")
                if "X-Recipe" in self.headers:  # older page
                    options["recipe"] = urllib.parse.unquote(self.headers["X-Recipe"])
                action = self.headers.get("X-Action") or ("print" if self.headers.get("X-Print") == "1" else "upload")
                if action not in ("print", "upload", "preview"):
                    raise ValueError("Acción desconocida")
                resolve_recipe(cfg, options)  # reject bad choices before receiving the file
                inbox = os.path.join(cfg["work_dir"], "entrada")
                os.makedirs(inbox, exist_ok=True)
                url = urllib.parse.unquote(self.headers.get("X-Url", ""))
                pending = self.headers.get("X-Pending", "")
                if pending:
                    with lock:
                        name = shared.pop(pending, "")
                    if not name or not os.path.isfile(name):
                        raise ValueError("El archivo compartido ya no está; compártelo otra vez")
                elif url:
                    name = download(url, inbox, cfg.get("thingiverse_token", ""))
                else:
                    name = os.path.basename(urllib.parse.unquote(self.headers.get("X-Filename", "modelo.stl")))
                    length = int(self.headers.get("Content-Length", "0"))
                    if not name.lower().endswith(UPLOAD_EXTENSIONS):
                        raise ValueError("Formato no admitido: usa STL, 3MF, OBJ, STEP o un ZIP con ellos")
                    if not 0 < length <= MAX_UPLOAD:
                        raise ValueError("Archivo vacío o demasiado grande")
                    folder = new_folder(inbox)
                    name = os.path.join(folder, name)
                    with open(name, "wb") as f:
                        remaining = length
                        while remaining:
                            chunk = self.rfile.read(min(remaining, 1 << 20))
                            if not chunk:
                                raise ValueError("La subida se cortó")
                            f.write(chunk)
                            remaining -= len(chunk)
                pick = urllib.parse.unquote(self.headers.get("X-Pick", ""))
                if pick.startswith("[") and name.lower().endswith(".zip"):  # several models of the ZIP, one bed each
                    inside = slicing.models_in_zip(name)
                    picked = [m for m in json.loads(pick) if m in inside]
                    if not picked:
                        raise ValueError("Marca al menos un modelo del ZIP")
                    if action == "print" and len(picked) > 1:
                        action = "preview"  # one printer: look at the beds, then print one
                    added = [jobs.add(slicing.extract_from_zip(name, m), dict(options), action, "web") for m in picked]
                    return self._json(200, dict(escape_job(added[0]), count=len(added)))
                try:
                    name = model_from(name, pick)
                except NeedChoice as choice:
                    token = secrets.token_urlsafe(12)
                    with lock:
                        shared[token] = choice.path
                    return self._json(409, {"error": str(choice), "choose": choice.names, "pending": token})
                job = jobs.add(name, options, action, "web")
                self._json(200, escape_job(job))
            except (ac.CloudError, slicing.SliceError, local_camera.CameraError, ValueError, KeyError) as e:
                self._json(400, {"error": str(e)})
            except Exception as e:
                log_exception(self.path, e)
                self._json(500, {"error": f"Error inesperado ({type(e).__name__}: {e}). Detalles en errores.log"})

        def _share(self):
            """Android's "Share" with the installed page: keep the file and open the page to choose the options."""
            form = parse_multipart(self.headers.get("Content-Type", ""), self._read_body(MAX_UPLOAD))
            item = form.get("file")
            if isinstance(item, tuple) and item[1]:
                filename = os.path.basename(item[0]) or "modelo.stl"
                if not filename.lower().endswith(UPLOAD_EXTENSIONS):
                    filename += ".zip" if item[1][:4] == b"PK\x03\x04" else ".stl" if item[1][:5].lower() == b"solid" or len(item[1]) > 84 else ""
                folder = new_folder(os.path.join(cfg["work_dir"], "entrada"))
                path = os.path.join(folder, filename)
                with open(path, "wb") as f:
                    f.write(item[1])
                token = secrets.token_urlsafe(12)
                with lock:
                    shared[token] = path
                return self._redirect("/?" + urllib.parse.urlencode({"pending": token, "name": filename}))
            text = " ".join(str(form.get(k) or "") for k in ("url", "text"))
            link = next((w for w in text.split() if w.startswith(("http://", "https://"))), "")
            return self._redirect("/?" + urllib.parse.urlencode({"url": link}) if link else "/")

    return Handler


def _fetch(url: str, path: str, headers: dict = None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0"})
    resp = urllib.request.urlopen(req, timeout=60)
    name = os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(resp.geturl()).path))
    disposition = resp.headers.get("Content-Disposition", "")
    if "filename=" in disposition:
        name = disposition.split("filename=")[-1].strip('"; ')
    if path is None:  # a plain link: its own name decides; the caller closes it
        return resp, name
    with resp, open(path, "wb") as f:
        _copy(resp, f)
    return None, name


def _copy(resp, f):
    total = 0
    while chunk := resp.read(1 << 20):
        total += len(chunk)
        if total > MAX_UPLOAD:
            raise ValueError("Archivo demasiado grande")
        f.write(chunk)


def safe_name(name: str, default: str = "modelo") -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(str(name or ""))).strip(" .")
    return name[:120] or default


def download(url: str, folder: str, thingiverse_token: str = "", resolver=None) -> str:
    """Downloads a model: a direct file link, or a Printables / Thingiverse model page (several files → a ZIP, so the
    phone shows the model picker). MakerWorld pages get a clear error."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise ValueError("El enlace debe empezar por http:// o https://")
    model_exts = tuple(e for e in UPLOAD_EXTENSIONS if e != ".zip")
    page = (resolver or model_links.resolve)(url, model_exts, thingiverse_token)
    folder = new_folder(folder)
    if page:
        title, files, headers = page
        if len(files) == 1:
            path = os.path.join(folder, safe_name(files[0][0]))
            _fetch(files[0][1], path, headers)
            return path
        path = os.path.join(folder, safe_name(title) + ".zip")
        seen = set()
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, link in files:
                name = safe_name(name)
                while name.lower() in seen:
                    name = "_" + name
                seen.add(name.lower())
                part = os.path.join(folder, name)
                _fetch(link, part, headers)
                z.write(part, name)
                os.remove(part)
        return path
    resp, name = _fetch(url, None)
    with resp:
        if not name.lower().endswith(UPLOAD_EXTENSIONS):
            raise ValueError("El enlace no lleva a un STL/3MF/OBJ/STEP/ZIP. Pega el enlace de la página del modelo "
                             "(Printables o Thingiverse) o el de descarga del archivo.")
        path = os.path.join(folder, safe_name(name))
        with open(path, "wb") as f:
            _copy(resp, f)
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
    out.extend(ha_report(cfg))
    return out


def ha_report(cfg: dict) -> list:
    return (sensors_report(cfg) if homeassist.from_config(cfg).configured else []) + spoolman_report(cfg)


def sensors_report(cfg: dict) -> list:
    """Lines checking Home Assistant (optional: only the sensor.kobra4_* sensors) with the options."""
    ha = homeassist.from_config(cfg)
    if not ha.configured:
        return ["Home Assistant: sin configurar (opcional, solo para los sensores)"]
    if not cfg.get("ha_sensors", True):
        return ["Home Assistant: sensores apagados"]
    try:
        ha.set_state("sensor.kobra4_prueba", "ok", {"friendly_name": "Kobra 4 prueba de conexión"})
        return ["Home Assistant: token correcto ✔"]
    except homeassist.HAOffline as e:
        return [f"Home Assistant no responde ahora; los sensores volverán solos cuando conecte ({e})"]
    except homeassist.HAError as e:
        return [f"Home Assistant: {e}"]


def spoolman_report(cfg: dict) -> list:
    """Lines checking Spoolman (its own address, or with "spoolman_in_ha" HA's ingress) with the options."""
    ha = homeassist.from_config(cfg)
    if not ha.spoolman_ready:
        ha.spoolman_url = homeassist.find_local()
    if not ha.spoolman_ready:
        return ["Spoolman: no lo encuentro en este PC (instálalo con Spoolman-Setup.exe, mira la wiki «Bobinas"
                " y Spoolman»); sin él, Kobra 4 Server sigue contando los gramos"]
    out = [f"Spoolman en {ha.spoolman_url or 'Home Assistant'}"]
    try:
        health = ha.spoolman("GET", "/health")
        spools_now = ha.spoolman("GET", "/spool?allow_archived=false") or []
        out.append(f"Spoolman: {(health or {}).get('status', 'ok')} ✔, {len(spools_now)} bobina(s)")
    except homeassist.HAError as e:
        out.append(f"Spoolman: {e}")
    return out


def check(cfg: dict):
    for line in check_report(cfg):
        print(line)


DISCOVERY_PORT = 8764  # UDP: the Android app asks "KOBRA4?" by broadcast and each server on the network answers
DISCOVERY_ASK = b"KOBRA4?"


def discovery_answer(cfg: dict) -> bytes:
    base = (cfg.get("public_url") or "").rstrip("/")
    return json.dumps({"kobra4": True, "name": socket.gethostname(), "port": int(cfg["web"]["port"]),
                       "version": VERSION, "remote": base if base.startswith("https://") else ""}).encode("utf-8")


class Discovery:
    """Answers the Android app's broadcast on the home network, so it finds this PC without typing its address."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", DISCOVERY_PORT))
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                data, sender = self.sock.recvfrom(256)
            except OSError:
                return  # closed
            if data.strip() == DISCOVERY_ASK:
                try:
                    self.sock.sendto(discovery_answer(self.cfg), sender)
                except OSError:
                    pass

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second program listen on a port already in use, and the phone may then keep
    # talking to an older copy of this server. Without it, starting fails clearly instead.
    allow_reuse_address = sys.platform != "win32"
    discovery = None
    orca_link = None  # (cfg, token) of the bridge file for Orca

    def server_close(self):
        super().server_close()
        if self.discovery:
            self.discovery.close()
        if self.orca_link:
            orca_bridge.remove(*self.orca_link)


def make_server(cfg: dict, jobs: Jobs) -> ThreadingHTTPServer:
    jobs._sync_later(30)  # saved prints not yet in the user's Anycubic cloud
    threading.Thread(target=clean_snapshot_leftovers, daemon=True).start()
    try:
        server = _Server((cfg["web"].get("host", "0.0.0.0"), int(cfg["web"]["port"])), make_handler(cfg, jobs))
    except OSError as e:
        if getattr(e, "winerror", None) == 10048 or e.errno in (98, 48, 10048):
            raise OSError(f"El puerto {cfg['web']['port']} ya lo usa otro programa (¿otro Kobra 4 Server abierto?)")
        raise
    try:
        server.orca_link = (cfg, jobs.orca_token)
        orca_bridge.write_token(cfg, jobs.orca_token)
    except OSError as e:  # Orca then just does not show the spools
        log(f"Orca no podrá preguntar por las bobinas ({e})")
    if cfg["web"].get("host", "0.0.0.0") in ("", "0.0.0.0"):
        try:
            server.discovery = Discovery(cfg)
        except OSError as e:  # the app can still be given the address by hand
            log(f"La app de Android no podrá encontrar este PC sola (puerto UDP {DISCOVERY_PORT}: {e})")
    return server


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
        job = {"id": "cli", "file": os.path.basename(args.model), "recipe": recipe,
               "action": "print" if args.print else "upload", "state": "", "detail": "", "ready": False,
               "_recipe": resolve_recipe(cfg, {"recipe": recipe}), "_model": os.path.abspath(args.model), "_gcode": ""}
        try:
            jobs.run(job)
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
