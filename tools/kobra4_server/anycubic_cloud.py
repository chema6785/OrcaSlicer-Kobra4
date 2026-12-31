"""Minimal Anycubic Cloud client for the Kobra 4 server mode.

This is a Python port of src/slic3r/Utils/AnycubicCloud.cpp. The Anycubic Cloud API is undocumented; the endpoints,
the request signature and the public client constants follow the GPL-3.0-or-later anycubic-cloud-api project
(https://github.com/Nino6689/anycubic-cloud-api), as the C++ client does. Only the standard library is used.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field

API_ROOT = "https://cloud-universe.anycubic.com/p/p/workbench/api"
AUTH_ORIGIN = "https://uc.makeronline.com"

APP_ID = "f9b3528877c94d5c9c5af32245db46ef"
APP_SECRET = "0cf75926606049a3937f56b0373b99fb"
APP_VERSION_SLICER = "V3.0.0"
APP_VERSION_WEB = "1.0.0"
WEB_USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/125.0.0.0 Safari/537.36")

SLOT_EDIT_STATUS_EMPTY = 2
FILE_READ_POLL_S = 3
FILE_READ_ATTEMPTS = 40


class CloudError(Exception):
    pass


# ---- Pure helpers (tested without a network) ----

def request_headers(web: bool, user_token: str, timestamp_ms: int, nonce: str) -> dict:
    version = APP_VERSION_WEB if web else APP_VERSION_SLICER
    ts = str(timestamp_ms)
    signature = hashlib.md5((APP_ID + ts + version + APP_SECRET + nonce + APP_ID).encode()).hexdigest()
    headers = {
        "Xx-Device-Type": "web" if web else "pcf",
        "Xx-Is-Cn": "1",
        "Xx-Nonce": nonce,
        "Xx-Signature": signature,
        "Xx-Timestamp": ts,
        "Xx-Version": version,
        "Content-Type": "application/json",
        "XX-LANGUAGE": "US",
    }
    if user_token:
        headers["XX-Token"] = user_token
    if web:
        headers["User-Agent"] = WEB_USER_AGENT
        headers["Origin"] = AUTH_ORIGIN
    return headers


def parse_response(body: str):
    try:
        answer = json.loads(body)
    except ValueError:
        raise CloudError("Respuesta no válida de Anycubic Cloud")
    if not isinstance(answer, dict):
        raise CloudError("Respuesta no válida de Anycubic Cloud")
    if answer.get("data") is None:
        raise CloudError(answer.get("msg") or "Anycubic Cloud rechazó la petición")
    return answer["data"]


def id_value(value):
    text = str(value)
    return int(text) if text.isdigit() else text


@dataclass
class Printer:
    id: str
    name: str
    model: str
    device_status: int = 0  # 1 online, 2 offline
    is_printing: int = 0    # 1 idle, 2 busy

    @property
    def online(self) -> bool:
        return self.device_status == 1

    @property
    def busy(self) -> bool:
        return self.is_printing == 2


@dataclass
class AceSlot:
    index: int  # 0-based across all ACE units: unit * 4 + slot
    loaded: bool
    material_type: str
    rgb: list = field(default_factory=lambda: [0, 0, 0])


def _int(value, fallback=0):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return fallback


def parse_printers(data) -> list:
    printers = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict) and item.get("id") is not None:
            printers.append(Printer(str(item["id"]), str(item.get("name") or ""), str(item.get("model") or ""),
                                    _int(item.get("device_status")), _int(item.get("is_printing"))))
    return printers


def choose_printer(printers: list, wanted: str):
    for p in printers:
        if wanted and wanted in (p.name, p.id):
            return p
    return printers[0] if len(printers) == 1 else None


def parse_ace_slots(printer_info) -> list:
    if not isinstance(printer_info, dict):
        return []
    boxes = printer_info.get("multi_color_box")
    if boxes is None:
        return []
    if not isinstance(boxes, list):
        boxes = [boxes]
    slots = []
    for unit, box in enumerate(boxes):
        if not isinstance(box, dict) or not isinstance(box.get("slots"), list):
            continue
        for item in box["slots"]:
            if not isinstance(item, dict):
                continue
            colour = item.get("color")
            rgb = [max(0, min(255, _int(c))) for c in colour[:3]] if isinstance(colour, list) and len(colour) >= 3 else [0, 0, 0]
            slots.append(AceSlot(unit * 4 + _int(item.get("index")),
                                 _int(item.get("edit_status"), SLOT_EDIT_STATUS_EMPTY) != SLOT_EDIT_STATUS_EMPTY,
                                 str(item.get("type") or ""), rgb))
    return slots


def rgb_from_hex(colour: str) -> list:
    text = (colour or "").lstrip("#")
    try:
        return [int(text[i:i + 2], 16) for i in (0, 2, 4)] if len(text) >= 6 else [0, 0, 0]
    except ValueError:
        return [0, 0, 0]


def start_print_order(printer_id: str, file_id: int, mapping: list, timelapse: bool = False,
                      auto_leveling: bool = False, delete_after: bool = True, vibration_compensation: bool = False,
                      flow_calibration: bool = False) -> dict:
    """mapping: list of dicts with paint_index, ams_index, material_type, paint_color, ams_color."""
    data = {
        "filetype": 0, "file_key": "", "file_name": "",
        "task_settings": {"ai_detect": 0, "camera_timelapse": 1 if timelapse else 0,
                          "auto_leveling": 1 if auto_leveling else 0,
                          "vibration_compensation": 1 if vibration_compensation else 0,
                          "flow_calibration": 1 if flow_calibration else 0},
        "file_id": file_id, "hollow_param": None,
        # A temporary cloud file is removed once printed; one from the user's cloud files stays
        "is_delete_file": 1 if delete_after else 0,
        "matrix": "", "project_type": 1, "punching_param": None, "slice_param": None, "slice_size": None,
        "template_id": 0,
    }
    ams_info = None
    if mapping:
        ams_info = {"ams_box_mapping": [{
            "ams_color": m["ams_color"], "ams_index": m["ams_index"], "filament_used": 0.0,
            "material_type": m["material_type"], "paint_color": m["paint_color"], "paint_index": m["paint_index"],
        } for m in mapping], "use_ams": True}
    return {"order_id": 1, "printer_id": id_value(printer_id), "project_id": 0, "data": data,
            "ams_info": ams_info, "settings": None}


def parse_ace_units(printer_info, online: bool = True) -> list:
    """Each ACE unit's temperature, humidity and drying state. Port of AnycubicCloud::parse_ace_units.
    With the printer off the cloud keeps its last readings (even "drying"), so they are blanked and marked offline."""
    boxes = printer_info.get("multi_color_box") if isinstance(printer_info, dict) else None
    if boxes is None:
        return []
    units = []
    for i, box in enumerate(boxes if isinstance(boxes, list) else [boxes]):
        if not isinstance(box, dict):
            continue
        drying = box.get("drying_status") if isinstance(box.get("drying_status"), dict) else {}
        if not online:
            box, drying = {"id": box.get("id")}, {}
        units.append({"id": _int(box.get("id"), i), "index": i, "temp": _int(box.get("temp"), -1),
                      "humidity": _int(box.get("humidity"), -1), "drying": _int(drying.get("status")) == 1,
                      "dry_temp": _int(drying.get("target_temp")), "dry_minutes": _int(drying.get("duration")),
                      "dry_remain": _int(drying.get("remain_time")), "offline": not online})
    return units


def ace_drying_order(printer_id: str, box_id: int, temp: int, minutes: int) -> dict:
    """Starts drying unit `box_id` at `temp` degrees for `minutes`, or stops it when `minutes` is 0."""
    on = minutes > 0
    return {"order_id": 1207, "printer_id": id_value(printer_id), "project_id": 0,
            "data": {"multi_color_box": [{"id": box_id, "drying_status": {
                "duration": minutes if on else 0, "remain_time": None, "status": 1 if on else 0,
                "target_temp": temp if on else 0}}]}}


def ace_slot_order(printer_id: str, box_id: int, slot: int, material_type: str, rgb) -> dict:
    """Sets the material and colour of slot `slot` (0-3) of unit `box_id`, as the printer's screen does."""
    return {"order_id": 1211, "printer_id": id_value(printer_id), "project_id": 0,
            "data": {"multi_color_box": [{"id": box_id, "slots": [{"index": slot, "type": material_type,
                                                                  "color": [int(c) for c in rgb[:3]]}]}]}}


def camera_open_order(printer_id: str) -> dict:
    # Without shengwang_rtc_support the cloud answers with older credentials the printer no longer streams to
    return {"order_id": 1001, "printer_id": id_value(printer_id), "shengwang_rtc_support": True}


def camera_session(order_answer):
    """The Agora credentials of one viewing session in the answer to camera_open_order(), or None."""
    agora = order_answer.get("shengwang") if isinstance(order_answer, dict) else None
    if not isinstance(agora, dict):
        return None
    keys = ("appid", "channel", "rtc_token", "client_uid", "encryption_mode", "encryption_key", "encryption_kdf_salt")
    if any(agora.get(k) is None for k in keys):
        return None
    return {k: agora[k] for k in keys}


BY_HAND = "a mano"
CANCEL_REASONS = (  # how the printer's `reason` for a cancelled job starts (always in English) -> what the user reads
    ("user initiated", BY_HAND),
    ("foreign object detected", "la impresora vio algo en la cama: comprueba que está limpia y sin piezas"),
    ("nozzle size mismatch", "la boquilla que tiene puesta la impresora no es la del archivo: revisa su tamaño"),
)


def cancel_reason(project: dict) -> str:
    """Why a job of the history was cancelled ("" when it was not, or the printer did not say). A reason that is not in
    CANCEL_REASONS goes as the printer wrote it. Same table in Cloud.java."""
    reason = str(project.get("reason") or "").strip()
    if _int(project.get("print_status")) != 3 or reason in ("", "0"):
        return ""
    return next((text for start, text in CANCEL_REASONS if reason.lower().startswith(start)), reason)


def project_summary(project: dict) -> dict:
    """A finished or running job for the history list. Only the fields the cloud sent are filled in."""
    name = str(project.get("gcode_name") or project.get("name") or "")
    out = {"name": name[:-6] if name.lower().endswith(".gcode") else name, "status": _int(project.get("print_status")),
           "progress": _int(project.get("progress"), -1)}
    for key in ("create_time", "start_time", "end_time"):
        if _int(project.get(key)) > 0:
            out[key] = _int(project.get(key))
    for key in ("print_time", "total_time"):
        if _int(project.get(key)) > 0:
            out["minutes"] = _int(project.get(key))
            break
    if isinstance(project.get("img"), str) and project["img"].startswith("https://"):
        out["img"] = project["img"]
    if cancel_reason(project):
        out["reason"] = cancel_reason(project)
    return out


JOB_ACTIVE = {1: "imprimiendo", 4: "descargando", 5: "comprobando", 6: "precalentando"}
JOB_DONE = (2, 3)  # finished, cancelled. Any other status is a job under way: there is at least one more, not
#                    documented, for some minutes before preheating (the printer levels and calibrates)
JOB_ORDERS = {"pause": 2, "resume": 3, "stop": 4}


def latest_job(projects, printer_id: str):
    """The printer's newest job in /work/project/getProjects (newest first). Port of AnycubicCloud::latest_job."""
    for project in projects if isinstance(projects, list) else []:
        if not isinstance(project, dict) or str(project.get("printer_id")) != str(printer_id):
            continue
        job = {"id": str(project.get("id") or ""), "name": str(project.get("gcode_name") or ""),
               "status": _int(project.get("print_status")), "paused": _int(project.get("pause")) != 0,
               "progress": _int(project.get("progress"), -1), "remain_minutes": _int(project.get("remain_time"), -1),
               "layer": -1, "total_layers": -1, "reason": cancel_reason(project)}
        settings = project.get("settings")
        if isinstance(settings, str):
            try:
                settings = json.loads(settings)
            except ValueError:
                settings = None
        if isinstance(settings, dict):
            job["layer"] = _int(settings.get("curr_layer"), -1)
            job["total_layers"] = _int(settings.get("total_layers"), -1)
        return job
    return None


def job_state(job: dict) -> str:
    """The state of a latest_job in words, or "" when it is over."""
    if job["status"] in JOB_DONE:
        return ""
    return "en pausa" if job["paused"] else JOB_ACTIVE.get(job["status"], "preparando")


def temperatures(printer_info):
    parameter = printer_info.get("parameter") if isinstance(printer_info, dict) else None
    if not isinstance(parameter, dict):
        return None, None
    return _int(parameter.get("curr_nozzle_temp"), -1), _int(parameter.get("curr_hotbed_temp"), -1)


def job_order(printer_id: str, project_id: str, action: str) -> dict:
    return {"order_id": JOB_ORDERS[action], "printer_id": id_value(printer_id), "project_id": id_value(project_id),
            "data": None, "ams_info": None, "settings": None}


def file_summary(d: dict) -> dict:
    """A file in the user's Anycubic cloud (/work/index/files), as the phone lists it."""
    name = str(d.get("old_filename") or d.get("filename") or "")
    out = {"id": _int(d.get("id")), "name": name, "size": _int(d.get("size")), "time": _int(d.get("time")),
           "printable": name.lower().endswith((".gcode", ".pwmb")) or bool(d.get("gcode_id"))}
    for key in ("thumbnail", "url"):
        if isinstance(d.get(key), str) and d[key].startswith("https://"):
            out[key] = d[key]
    for key in ("material_name", "layer_height", "supplies_usage", "estimate"):
        if d.get(key) not in (None, "", 0, "0"):
            out[key] = d[key]
    return out


def file_not_ready(error: str) -> bool:
    return error in ("No slicer found", "No file found")


def statistics_block(gcode_lines) -> str:
    """The statistics block Anycubic Slicer Next ends its G-code with (the cloud reads print time and model size
    from it). Empty when the G-code already has one or has no print time. Port of AnycubicCloud::statistics_block."""
    def after(line, prefix):
        return line[len(prefix):].rstrip("\r ") if line.startswith(prefix) else None

    def axis(line, letter):
        for i in range(3, len(line)):
            if line[i] == ";":
                break
            if line[i] == letter and line[i - 1] == " ":
                j = i + 1
                while j < len(line) and (line[j].isdigit() or line[j] in ".-+eE"):
                    j += 1
                try:
                    return float(line[i + 1:j])
                except ValueError:
                    return math.nan
        return math.nan

    print_time = layers = filament = max_z = None
    min_x = min_y = 1e9
    max_x = max_y = -1e9
    x = y = 0.0
    absolute_e = False
    for raw in gcode_lines:
        line = raw.rstrip("\n")
        if not line:
            continue
        if line[0] == ";":
            if line.startswith("; statistics = begin"):
                return ""
            for prefix, key in (("; estimated printing time (normal mode) = ", "t"), ("; total layers count = ", "l"),
                                ("; total filament used [g] = ", "f"), ("; max_z_height: ", "z")):
                value = after(line, prefix)
                if value is not None:
                    if key == "t":
                        print_time = value
                    elif key == "l":
                        layers = value
                    elif key == "f":
                        filament = value
                    else:
                        max_z = value
                    break
            continue
        if line.startswith("M82"):
            absolute_e = True
        elif line.startswith("M83"):
            absolute_e = False
        if not (line.startswith("G1 ") or line.startswith("G0 ")):
            continue
        nx, ny, e = axis(line, "X"), axis(line, "Y"), axis(line, "E")
        if not math.isnan(nx):
            x = nx
        if not math.isnan(ny):
            y = ny
        if not absolute_e and not math.isnan(e) and e > 0 and (not math.isnan(nx) or not math.isnan(ny)):
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)
    if not print_time:
        return ""
    out = ["", "; statistics = begin"]
    if filament:
        out.append(f"; used_filament = {filament}")
    out.append(f"; print_time = {print_time}")
    if max_x >= min_x:
        out.append(f"; model_size = {max_x - min_x:.2f},{max_y - min_y:.2f},{max_z or '0'}")
    if layers:
        out.append(f"; total_layers = {layers}")
    out.append("; statistics = end")
    return "\n".join(out) + "\n"


def read_paint_info(gcode_lines) -> list:
    """The project filaments from the ACE header the fork writes (`; paint_info = [...]`)."""
    for line in gcode_lines:
        if line.startswith("; paint_info = "):
            try:
                return json.loads(line[len("; paint_info = "):])
            except ValueError:
                return []
    return []


def _colour_distance(a, b) -> float:
    return sum((int(p) - int(q)) ** 2 for p, q in zip(a, b))


def auto_slot_mapping(paint_info: list, slots: list, prefer_slot=None, prefer_colour=None) -> list:
    """Pairs each project filament with a loaded ACE slot holding the same material.

    A filament goes to `prefer_slot` (0-based) when given, otherwise to the free slot of the same material whose colour
    is closest to `prefer_colour` (or to the filament's own colour). Raises CloudError when no slot fits."""
    loaded = [s for s in slots if s.loaded]
    used = set()
    mapping = []
    for paint in paint_info:
        material = str(paint.get("material_type") or "").upper()
        colour = paint.get("paint_color") or [0, 0, 0]
        same = [s for s in loaded if s.material_type.upper() == material and s.index not in used]
        if not same:  # "PLA Silk" in the ACE still feeds a "PLA" preset
            same = [s for s in loaded if s.material_type.upper().split()[0:1] == material.split()[0:1] and s.index not in used]
        choice = None
        if prefer_slot is not None and len(paint_info) == 1:
            choice = next((s for s in loaded if s.index == prefer_slot), None)
            if choice is None:
                raise CloudError(f"La ranura {prefer_slot + 1} del ACE está vacía")
        elif same:
            target = prefer_colour if (prefer_colour and len(paint_info) == 1) else colour
            choice = min(same, key=lambda s: _colour_distance(s.rgb, target))
        if choice is None:
            have = ", ".join(f"{s.index + 1}:{s.material_type}" for s in loaded) or "ninguna"
            raise CloudError(f"No hay ninguna ranura del ACE con {material}. Ranuras cargadas: {have}")
        used.add(choice.index)
        mapping.append({"paint_index": int(paint.get("paint_index", 0)), "ams_index": choice.index,
                        "material_type": choice.material_type or material, "paint_color": list(colour),
                        "ams_color": list(choice.rgb)})
    return mapping


# ---- HTTP client ----

class Client:
    def __init__(self, token: str):
        self.pasted_token = "".join(c for c in token if not c.isspace() and c != '"')
        self.user_token = ""
        self.web = False

    def _request(self, method: str, endpoint: str, body=None):
        headers = request_headers(self.web, self.user_token, int(time.time() * 1000), str(uuid.uuid4()))
        data = json.dumps(body if body is not None else {}).encode() if method == "POST" else None
        req = urllib.request.Request(API_ROOT + endpoint, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return parse_response(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode("utf-8", "replace")).get("msg")
            except Exception:
                msg = None
            raise CloudError(msg or f"HTTP {e.code}")
        except urllib.error.URLError as e:
            raise CloudError(f"No se puede conectar con Anycubic Cloud: {e.reason}")

    def login(self):
        if self.user_token:
            return
        if not self.pasted_token:
            raise CloudError("Falta el token de Anycubic en la configuración")
        # A web token is tried first, so that it is never sent to the exchange (which only takes Slicer Next tokens)
        self.web, self.user_token = True, self.pasted_token
        try:
            self._request("GET", "/user/profile/userInfo")
            return
        except CloudError as web_error:
            self.user_token = ""
            first_error = web_error
        self.web = False
        try:
            data = self._request("POST", "/v3/public/loginWithAccessToken",
                                 {"device_type": "pcf", "access_token": self.pasted_token})
        except CloudError:
            raise CloudError(f"Anycubic rechazó el token ({first_error}). Vuelve a iniciar sesión en el fork y copia "
                             "el token nuevo.")
        if not isinstance(data, dict) or not isinstance(data.get("token"), str):
            raise CloudError("Anycubic no devolvió un token de usuario")
        self.user_token = data["token"]

    def call(self, method, endpoint, body=None):
        self.login()
        try:
            return self._request(method, endpoint, body)
        except CloudError:
            self.user_token = ""  # the session may have ended; the next call checks the token again
            raise

    def list_printers(self) -> list:
        return parse_printers(self.call("GET", "/work/printer/getPrinters"))

    def printer_info(self, printer_id: str):
        return self.call("GET", "/v2/printer/info?id=" + urllib.parse.quote(printer_id))

    def upload_file(self, path: str, name: str, temporary: bool = True) -> int:
        size = os.path.getsize(path)
        if size == 0:
            raise CloudError("El G-code está vacío")
        lock = self.call("POST", "/v2/cloud_storage/lockStorageSpace",
                         {"size": size, "name": name, "is_temp_file": 1 if temporary else 0})
        lock_id, url = str(lock.get("id") or ""), str(lock.get("preSignUrl") or "")
        if not lock_id or not url:
            raise CloudError("Anycubic Cloud no dio dirección de subida")
        registered = False
        try:
            _put_file(url, path, size)
            info = self.call("POST", "/v2/profile/newUploadFile", {"user_lock_space_id": id_value(lock_id)})
            if not isinstance(info, dict) or not isinstance(info.get("id"), int):
                raise CloudError("Anycubic Cloud no aceptó la subida")
            registered = True
            return info["id"]
        finally:
            try:
                self.call("POST", "/v2/cloud_storage/unlockStorageSpace",
                          {"id": id_value(lock_id), "is_delete_cos": 0 if registered else 1})
            except CloudError:
                pass

    def list_projects(self, page: int = 1, limit: int = 10):
        return self.call("GET", f"/work/project/getProjects?page={int(page)}&limit={int(limit)}")

    def list_files(self, page: int = 1, limit: int = 20) -> list:
        data = self.call("POST", "/work/index/files", {"page": page, "limit": limit})
        return [file_summary(d) for d in (data if isinstance(data, list) else []) if isinstance(d, dict)]

    def delete_files(self, ids: list):
        return self.call("POST", "/work/index/delFiles", {"idArr": [int(i) for i in ids]})

    def user_store(self) -> dict:
        data = self.call("POST", "/work/index/getUserStore", {})
        return {"used": str(data.get("used") or ""), "total": str(data.get("total") or "")} if isinstance(data, dict) else {}

    def send_order(self, order: dict):
        return self.call("POST", "/work/operation/sendOrder", order)

    def start_print(self, printer_id: str, file_id: int, mapping: list, timelapse: bool = False,
                    auto_leveling: bool = False, delete_after: bool = True, vibration_compensation: bool = False,
                    flow_calibration: bool = False):
        order = start_print_order(printer_id, file_id, mapping, timelapse, auto_leveling, delete_after,
                                  vibration_compensation, flow_calibration)
        for attempt in range(1, FILE_READ_ATTEMPTS + 1):
            try:
                return self.send_order(order)
            except CloudError as e:
                if not file_not_ready(str(e)) or attempt == FILE_READ_ATTEMPTS:
                    raise
                time.sleep(FILE_READ_POLL_S)


def _put_file(url: str, path: str, size: int):
    """PUT to the pre-signed storage address without a Content-Type, as the C++ client (libcurl) sends it."""
    parts = urllib.parse.urlsplit(url)
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(parts.netloc, timeout=300)
    target = parts.path + ("?" + parts.query if parts.query else "")
    try:
        with open(path, "rb") as f:
            conn.request("PUT", target, body=f, headers={"Content-Length": str(size)})
            resp = conn.getresponse()
            resp.read()
            if resp.status // 100 != 2:
                raise CloudError(f"La subida falló (HTTP {resp.status})")
    finally:
        conn.close()


def remote_paint_info(url: str) -> list:
    """The ACE header of a G-code in the cloud, read from its first bytes only."""
    try:
        req = urllib.request.Request(url, headers={"Range": "bytes=0-262143"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            head = resp.read(262144).decode("utf-8", "replace")
    except Exception:
        return []
    return read_paint_info(head.splitlines())
