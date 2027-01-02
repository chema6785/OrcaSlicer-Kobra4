"""Optional second camera on the home network: a Xiaomi Dafang with Dafang-Hacks, or any RTSP camera. Standard library only.

The PC stands in between: the phone only ever talks to Kobra 4 Server, which asks the camera for a JPEG
(/cgi-bin/currentpic.cgi) or sends one of COMMANDS (/cgi-bin/action.cgi?cmd=...), with basic authentication over HTTPS.

- The certificate is self-signed, so it cannot be verified as usual: it is pinned instead. Its fingerprint is saved when
  the camera is set up in the window, and every connection compares it BEFORE sending the password. Only connections
  made here, to that private IPv4 address, use this; nothing else in the program changes.
- The password is kept encrypted with Windows' DPAPI (only the same Windows user can read it) and never appears in an
  error, the log or the page.
- Any other camera (settings["kind"] == "rtsp") is its RTSP address, read by live_video.py, and optionally the address
  of a JPEG for the print's photos (http or https, basic or digest authentication; https is pinned like the Dafang's).
  Addresses may carry a password, so they are kept encrypted too; what is shown again (`shown`) hides it.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

PORT = 443
RTSP_PORT, RTSP_PATH = 8554, "/unicast"  # Dafang-Hacks'
TIMEOUT = 5            # seconds without an answer
TOTAL = 10             # seconds for a whole request
MAX_PHOTO = 4 * 1024 * 1024
FRESH = 0.8            # several phones looking share a photo this new
PHOTO_PATH = "/cgi-bin/currentpic.cgi"
COMMANDS = {"left": "motor_left", "right": "motor_right", "up": "motor_up", "down": "motor_down",
            "night_on": "night_mode_on", "night_off": "night_mode_off"}
MOVES = ("left", "right", "up", "down")


class CameraError(Exception):
    """A message for the user. Never carries the password."""


class CertificateChanged(CameraError):
    pass


# ---- Password (DPAPI) ----

def _dpapi(name: str, data: bytes) -> bytes:
    if sys.platform != "win32":
        raise CameraError("La contraseña de la cámara local solo se puede guardar en Windows.")
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    def blob(raw: bytes) -> Blob:
        return Blob(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))

    function = getattr(ctypes.WinDLL("crypt32", use_last_error=True), name)
    function.restype = wintypes.BOOL
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         wintypes.DWORD, ctypes.POINTER(Blob)]
    source, entropy, out = blob(data), blob(b"Kobra4Server local camera"), Blob()
    if not function(ctypes.byref(source), None, ctypes.byref(entropy), None, None, 1, ctypes.byref(out)):  # 1: no dialogs
        raise CameraError("No puedo leer la contraseña guardada de la cámara local: escríbela otra vez en el programa.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(out.data)


def protect(password: str) -> str:
    return base64.b64encode(_dpapi("CryptProtectData", password.encode("utf-8"))).decode("ascii")


def unprotect(secret: str) -> str:
    try:
        raw = base64.b64decode(secret, validate=True)
    except (ValueError, TypeError):
        raise CameraError("La contraseña guardada de la cámara local no vale: escríbela otra vez en el programa.") from None
    return _dpapi("CryptUnprotectData", raw).decode("utf-8")


# ---- Connection ----

def clean_ip(text: str) -> str:
    """A private IPv4 address, the only thing the relaxed certificate check may be used with."""
    try:
        ip = ipaddress.IPv4Address(str(text or "").strip())
    except ValueError:
        raise CameraError("Escribe la IP de la cámara, por ejemplo 192.168.0.55.") from None
    if not ip.is_private or ip.is_unspecified or ip.is_multicast:
        raise CameraError("La IP de la cámara tiene que ser de tu red local (192.168.…, 10.… o 172.16–31.…).")
    return str(ip)


# ---- Addresses ----

HIDDEN = "•••"


def clean_url(text: str, schemes: tuple) -> urllib.parse.SplitResult:
    """An address of the home network with one of `schemes`, ready to use. Its errors never repeat what was typed."""
    example = "rtsp://192.168.0.60:554/stream1" if "rtsp" in schemes else "http://192.168.0.60/snapshot.jpg"
    text = str(text or "").strip()
    if HIDDEN in text:
        raise CameraError("Escribe la dirección entera, con su contraseña en lugar de los puntos.")
    try:
        if re.search(r"[\s\x00-\x1f\x7f#\\]", text):
            raise ValueError
        url = urllib.parse.urlsplit(text)
        port = url.port
        if url.scheme not in schemes or not url.hostname or port == 0:
            raise ValueError
    except ValueError:
        raise CameraError(f"Esa dirección no vale. Tiene que ser como {example}. Si la contraseña tiene signos raros, "
                          "ponla en su casilla.") from None
    try:
        host = clean_ip(url.hostname)
    except CameraError:
        raise CameraError(f"La dirección tiene que llevar la IP de la cámara en tu red local, como {example}.") from None
    login = url.netloc.rpartition("@")[0]
    if login:
        login = _login_text(urllib.parse.unquote(url.username or ""), urllib.parse.unquote(url.password or ""))
    safe = "/%:@!$&'()*+,;=~?"
    return urllib.parse.SplitResult(url.scheme, login + host + (f":{port}" if port else ""),
                                    urllib.parse.quote(url.path, safe=safe), urllib.parse.quote(url.query, safe=safe), "")


def _login_text(user: str, password: str) -> str:
    quote = lambda t: urllib.parse.quote(t, safe="")
    return quote(user) + (":" + quote(password) if password else "") + "@" if user or password else ""


def shown(url: urllib.parse.SplitResult) -> str:
    """The address for the window, without its password."""
    login, _, host = url.netloc.rpartition("@")
    text = url._replace(netloc=(login.partition(":")[0] + "@" if login else "") + host).geturl()
    return re.sub(r"(?i)((?:password|passwd|pass|pwd|psw|token|auth)=)[^&/]+", r"\1" + HIDDEN, text)


def dafang_rtsp(ip: str) -> str:
    return f"rtsp://{ip}:{RTSP_PORT}{RTSP_PATH}"


def is_dafang(settings: dict) -> bool:
    return settings.get("kind", "dafang") == "dafang"


def configured(settings: dict) -> bool:
    return bool(settings.get("ip") and settings.get("secret") and settings.get("cert")) if is_dafang(settings) \
        else bool(settings.get("rtsp_url"))


def gives_photos(settings: dict) -> bool:
    return configured(settings) and (is_dafang(settings) or bool(settings.get("photo_url")))


def rtsp_source(settings: dict) -> str:
    """The camera's RTSP address with its password, for go2rtc only."""
    if not settings.get("rtsp_url"):
        return dafang_rtsp(clean_ip(settings.get("ip")))
    url = clean_url(unprotect(settings["rtsp_url"]), ("rtsp",))
    if not is_dafang(settings) and settings.get("secret"):
        url = url._replace(netloc=_login_text(settings.get("user") or "", unprotect(settings["secret"])) +
                           url.netloc.rpartition("@")[2])
    elif not is_dafang(settings) and settings.get("user"):
        url = url._replace(netloc=_login_text(settings["user"], "") + url.netloc.rpartition("@")[2])
    return url.geturl()


# ---- Requests ----

def _open(ip: str, port: int = 0, secure: bool = True) -> tuple:
    """(connection already open, the certificate's fingerprint). Nothing has been sent to the camera yet."""
    if not secure:
        conn = http.client.HTTPConnection(clean_ip(ip), port or 80, timeout=TIMEOUT)
        try:
            conn.connect()
            return conn, ""
        except OSError:
            conn.close()
            raise CameraError("No llego a la dirección de la foto: mira que la cámara esté encendida y que sea esa.") from None
    context = ssl.create_default_context()  # Python's usual TLS versions and ciphers
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE     # self-signed: whoever calls compares the fingerprint
    conn = http.client.HTTPSConnection(clean_ip(ip), port or PORT, timeout=TIMEOUT, context=context)
    try:
        conn.connect()
        return conn, hashlib.sha256(conn.sock.getpeercert(True)).hexdigest()
    except ssl.SSLError as e:
        conn.close()
        raise CameraError(f"La cámara local no acepta una conexión segura ({e.reason or 'error de TLS'}).") from None
    except (socket.timeout, TimeoutError):
        conn.close()
        raise CameraError("La cámara local no responde: mira que esté encendida y en la misma red que el PC.") from None
    except OSError:
        conn.close()
        raise CameraError("No llego a la cámara local: mira que esté encendida y que la IP sea esa.") from None


def _get(settings: dict, path: str, limit: int) -> bytes:
    """GET with the password, once the certificate is known to be the saved one. Redirects are not followed."""
    pinned = str(settings.get("cert") or "")
    if not pinned:
        raise CameraError("Falta terminar de configurar la cámara local en el programa del PC.")
    password = unprotect(settings.get("secret") or "")
    end = time.monotonic() + TOTAL
    conn, found = _open(settings.get("ip"))
    try:
        if not hmac.compare_digest(found, pinned):
            raise CertificateChanged("El certificado de la cámara local ha cambiado y no le he mandado la contraseña. Si la "
                                     "has reinstalado, acéptalo en el programa del PC (Cámara local…).")
        login = base64.b64encode(f"{settings.get('user') or ''}:{password}".encode("utf-8")).decode("ascii")
        conn.request("GET", path, headers={"Authorization": "Basic " + login, "Connection": "close"})
        response = conn.getresponse()
        if response.status in (401, 403):
            raise CameraError("La cámara local no acepta el usuario o la contraseña: cámbialos en el programa del PC.")
        if response.status != 200:
            raise CameraError(f"La cámara local ha respondido con un error ({response.status}).")
        return _read(response, limit, end)
    except (socket.timeout, TimeoutError):
        raise CameraError("La cámara local tarda demasiado en responder.") from None
    except (OSError, http.client.HTTPException):
        raise CameraError("La cámara local ha cortado la conexión. Prueba otra vez.") from None
    finally:
        conn.close()


def _read(response, limit: int, end: float) -> bytes:
    body = bytearray()
    while True:
        part = response.read1(65536)
        if not part:
            return bytes(body)
        body += part
        if len(body) > limit:
            raise CameraError("La cámara local ha mandado algo demasiado grande.")
        if time.monotonic() > end:
            raise CameraError("La cámara local tarda demasiado en responder.")


def _digest(asked: dict, target: str, user: str, password: str) -> str:
    """RFC 7616 for a GET ("" if it asks for something else). urllib's own fails with an ñ in the password."""
    algorithm = asked.get("algorithm", "MD5").upper()
    make = {"MD5": hashlib.md5, "SHA-256": hashlib.sha256}.get(algorithm)
    qop = [q.strip() for q in asked.get("qop", "").split(",") if q.strip()]
    if not make or "nonce" not in asked or qop and "auth" not in qop:
        return ""
    h = lambda text: make(text.encode("utf-8")).hexdigest()
    realm, nonce, mine = asked.get("realm", ""), asked["nonce"], secrets.token_hex(8)
    parts = [h(f"{user}:{realm}:{password}"), nonce] + (["00000001", mine, "auth"] if qop else []) + [h("GET:" + target)]
    text = f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{target}", response="{h(":".join(parts))}"'
    text += f', algorithm={algorithm}' if "algorithm" in asked else ""
    text += f', opaque="{asked["opaque"]}"' if "opaque" in asked else ""
    text += f', qop=auth, nc=00000001, cnonce="{mine}"' if qop else ""
    return text.encode("utf-8").decode("latin-1")  # http.client writes headers in latin-1


def _answer(challenges: list, target: str, user: str, password: str) -> str:
    """The Authorization header the camera asks for: digest if it can, which does not send the password, else basic."""
    for scheme in ("digest", "basic"):
        for challenge in challenges:
            kind, _, rest = challenge.strip().partition(" ")
            if kind.lower() != scheme:
                continue
            if scheme == "basic":
                return "Basic " + base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
            fields = urllib.request.parse_keqv_list(urllib.request.parse_http_list(rest))
            made = _digest(fields, target, user, password)
            if made:
                return made
    raise CameraError("La cámara pide la contraseña de una forma que no conozco.")


def _get_photo(settings: dict) -> bytes:
    """The JPEG of another camera. The password is only sent if the camera asks for it, never to another certificate."""
    url = clean_url(unprotect(settings["photo_url"]), ("http", "https"))
    login = _login_of(url)
    user, password = settings.get("user") or login[0], unprotect(settings["secret"]) if settings.get("secret") else login[1]
    target = (url.path or "/") + ("?" + url.query if url.query else "")
    end, headers = time.monotonic() + TOTAL, {"Connection": "close"}
    try:
        for last in (False, True):
            conn, found = _open(url.hostname, url.port or (443 if url.scheme == "https" else 80), url.scheme == "https")
            try:
                if url.scheme == "https" and not hmac.compare_digest(found, str(settings.get("cert") or "")):
                    raise CertificateChanged("El certificado de la cámara local ha cambiado y no le he mandado nada. Si la has "
                                             "reinstalado, acéptalo en el programa del PC (Cámara local…).")
                conn.request("GET", target, headers=headers)
                response = conn.getresponse()
                if response.status == 401 and not last and user:
                    headers["Authorization"] = _answer(response.headers.get_all("WWW-Authenticate") or [],
                                                       target, user, password)
                    continue
                if response.status in (401, 403):
                    raise CameraError("La cámara local no acepta el usuario o la contraseña de la foto.")
                if response.status != 200:
                    raise CameraError(f"La dirección de la foto ha respondido con un error ({response.status}).")
                return _read(response, MAX_PHOTO, end)
            finally:
                conn.close()
    except (socket.timeout, TimeoutError):
        raise CameraError("La cámara local tarda demasiado en responder.") from None
    except (OSError, http.client.HTTPException):
        raise CameraError("La cámara local ha cortado la conexión. Prueba otra vez.") from None


def _login_of(url: urllib.parse.SplitResult) -> tuple:
    return urllib.parse.unquote(url.username or ""), urllib.parse.unquote(url.password or "")


def photo_with(settings: dict) -> bytes:
    if not gives_photos(settings) and not is_dafang(settings):
        raise CameraError("Esta cámara no tiene puesta la dirección de la foto.")
    data = _get(settings, PHOTO_PATH, MAX_PHOTO) if is_dafang(settings) else _get_photo(settings)
    if not data.startswith(b"\xff\xd8\xff"):
        raise CameraError("La cámara local no ha mandado una foto.")
    return data


def _boxes(old: dict) -> dict:
    return {name: bool(old.get(name)) for name in ("notify", "photos", "video")}


def _address(old: dict, name: str, typed: str, schemes: tuple) -> dict:
    """{name: what is shown, name_url: the address, encrypted}. What was shown, unchanged, keeps the saved one."""
    if old.get(name + "_url") and typed.strip() == old.get(name):
        return {name: old[name], name + "_url": old[name + "_url"]}
    url = clean_url(typed, schemes)
    return {name: shown(url), name + "_url": protect(url.geturl())}


def set_up_other(old: dict, rtsp: str, photo: str, user: str, password: str, accept_certificate: bool = False) -> dict:
    """The settings of any RTSP camera, once its photo (if it has an address) has arrived. The video is tried apart
    (live_video.probe). An empty password keeps the saved one, for the same user and addresses of the same camera."""
    old = old if old and not is_dafang(old) else {}
    if not rtsp.strip():
        raise CameraError("Escribe la dirección RTSP de la cámara.")
    settings = {"kind": "rtsp", **_address(old, "rtsp", rtsp, ("rtsp",))}
    if photo.strip():
        settings.update(_address(old, "photo", photo, ("http", "https")))
    hosts = lambda s: {urllib.parse.urlsplit(s[k]).hostname for k in ("rtsp", "photo") if s.get(k)}
    settings["user"] = user.strip()
    if password:
        settings["secret"] = protect(password)
    elif old.get("secret") and settings["user"] == old.get("user") and hosts(settings) <= hosts(old):
        settings["secret"] = old["secret"]
    settings.update(_boxes(old))
    if settings.get("photo_url"):
        url = clean_url(unprotect(settings["photo_url"]), ("http", "https"))
        if url.scheme == "https":
            conn, settings["cert"] = _open(url.hostname, url.port or 443)
            conn.close()
            if old.get("cert") and old.get("photo") and urllib.parse.urlsplit(old["photo"]).hostname == url.hostname and \
                    old["cert"] != settings["cert"] and not accept_certificate:
                raise CertificateChanged("La cámara tiene un certificado distinto del guardado.")
        photo_with(settings)
    return settings


def set_up(old: dict, ip: str, user: str, password: str, accept_certificate: bool = False, rtsp: str = "") -> dict:
    """The settings to save, once a photo has been taken with them. An empty password keeps the saved one, never for
    another address. CertificateChanged: the same address shows another certificate (ask the user, then accept).
    rtsp: the video's address, only if it is not the usual one."""
    old = old if old and is_dafang(old) else {}
    ip = clean_ip(ip)
    same = old.get("ip") == ip
    if not password and not (same and old.get("secret")):
        raise CameraError("Escribe la contraseña de la cámara.")
    conn, cert = _open(ip)
    conn.close()
    if same and old.get("cert") and old["cert"] != cert and not accept_certificate:
        raise CertificateChanged("La cámara tiene un certificado distinto del guardado.")
    settings = {"ip": ip, "user": user.strip(), "secret": protect(password) if password else old["secret"], "cert": cert,
                **_boxes(old)}
    if rtsp.strip() and rtsp.strip() not in (dafang_rtsp(ip), dafang_rtsp(old.get("ip"))):
        settings.update(_address(old, "rtsp", rtsp, ("rtsp",)))
    photo_with(settings)
    return settings


def clean_view(view) -> list:
    """Four fractions of the picture, [left, top, right, bottom], a tenth of it at least."""
    if not isinstance(view, list) or len(view) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                                           or not 0 <= v <= 1 for v in view):
        raise CameraError("Recuadro no válido.")
    x0, y0, x1, y1 = (round(float(v), 4) for v in view)
    if x1 - x0 < 0.1 or y1 - y0 < 0.1:
        raise CameraError("El recuadro es demasiado pequeño.")
    return [x0, y0, x1, y1]


class LocalCamera:
    """The camera for the server. cfg["local_camera"] is read every time: the window can change it while running."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._lock = threading.Lock()  # one request at a time: the camera is slow
        self._photo, self._time = b"", 0.0

    @property
    def settings(self) -> dict:
        return self.cfg.get("local_camera") or {}

    @property
    def ready(self) -> bool:
        return configured(self.settings)

    @property
    def gives_photos(self) -> bool:
        return gives_photos(self.settings)

    @property
    def moves(self) -> bool:
        """Arrows and night vision: only the Dafang's are known."""
        return self.ready and is_dafang(self.settings)

    @property
    def takes_photos(self) -> bool:
        """The user wants the print's photos from this camera instead of the printer's."""
        return self.gives_photos and bool(self.settings.get("photos"))

    def _run(self, work):
        if not self.ready:
            raise CameraError("La cámara local no está configurada en el programa del PC.")
        if not self._lock.acquire(timeout=TOTAL):
            raise CameraError("La cámara local está ocupada. Prueba otra vez.")
        try:
            return work(dict(self.settings))
        finally:
            self._lock.release()

    def photo(self) -> bytes:
        def work(settings):
            if not self._photo or time.monotonic() - self._time > FRESH or self._of != settings:
                self._photo = b""
                self._photo, self._of = photo_with(settings), settings
                self._time = time.monotonic()
            return self._photo
        return self._run(work)

    _of: dict = {}

    # ---- The printer's part of the picture, for the notices ----
    # Marked once by the user on the camera page: fractions of the picture, kept with the camera they were marked on.

    def _view_path(self) -> str:
        return os.path.join(self.cfg["saved_dir"], "camara_local_zona.json")

    def _view_of(self) -> list:
        return [str(self.settings.get(k) or "") for k in ("kind", "ip", "photo")]

    @property
    def view(self) -> dict:
        """{"view": [x0, y0, x1, y1], "moved": bool}, or {} when none was marked for this camera."""
        try:
            with open(self._view_path(), encoding="utf-8") as f:
                saved = json.load(f)
            if saved["camera"] != self._view_of():
                return {}
            return {"view": clean_view(saved["view"]), "moved": bool(saved.get("moved"))}
        except (OSError, ValueError, KeyError, TypeError, CameraError):
            return {}

    def set_view(self, view, moved: bool = False) -> dict:
        """view None: the notices carry the whole photo."""
        path = self._view_path()
        if view is None:
            if os.path.isfile(path):
                os.remove(path)
            return {}
        if not self.gives_photos:
            raise CameraError("La cámara local no da fotos.")
        view = clean_view(view)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"camera": self._view_of(), "view": view, "moved": moved}, f)
        os.replace(path + ".tmp", path)
        return {"view": view, "moved": moved}

    def crop(self, source: str, target: str) -> str:
        """Writes the marked part of a photo of this camera to target. The path to show: source itself when nothing is
        marked, the camera was moved since, or there is no Pillow."""
        marked = self.view
        if not marked or marked["moved"]:
            return source
        try:
            from PIL import Image
            with Image.open(source) as img:
                w, h = img.size
                x0, y0, x1, y1 = marked["view"]
                part = img.convert("RGB").crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))
            part.save(target + ".tmp", "JPEG", quality=90)
            os.replace(target + ".tmp", target)
            return target
        except (ImportError, OSError, ValueError):
            return source

    def command(self, name: str) -> dict:
        """Moves the camera or switches night vision: only COMMANDS, and never sent twice."""
        action = COMMANDS.get(name) if isinstance(name, str) else None
        if action is None:
            raise CameraError("Orden no permitida para la cámara local.")
        if self.ready and not self.moves:
            raise CameraError("Esta cámara no se puede mover desde aquí.")
        marked = self.view if name in MOVES else {}
        if marked and not marked["moved"]:  # first: an order with no answer may have moved it too
            self.set_view(marked["view"], moved=True)
        self._run(lambda settings: _get(settings, "/cgi-bin/action.cgi?cmd=" + action, 65536))
        return {"ok": True, "moved": bool(marked)}
