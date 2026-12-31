"""Optional second camera on the home network: a Xiaomi Dafang with Dafang-Hacks. Standard library only.

The PC stands in between: the phone only ever talks to Kobra 4 Server, which asks the camera for a JPEG
(/cgi-bin/currentpic.cgi) or sends one of COMMANDS (/cgi-bin/action.cgi?cmd=...), with basic authentication over HTTPS.

- The certificate is self-signed, so it cannot be verified as usual: it is pinned instead. Its fingerprint is saved when
  the camera is set up in the window, and every connection compares it BEFORE sending the password. Only connections
  made here, to that private IPv4 address, use this; nothing else in the program changes.
- The password is kept encrypted with Windows' DPAPI (only the same Windows user can read it) and never appears in an
  error, the log or the page.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import ipaddress
import socket
import ssl
import sys
import threading
import time

PORT = 443
TIMEOUT = 5            # seconds without an answer
TOTAL = 10             # seconds for a whole request
MAX_PHOTO = 4 * 1024 * 1024
FRESH = 0.8            # several phones looking share a photo this new
PHOTO_PATH = "/cgi-bin/currentpic.cgi"
COMMANDS = {"left": "motor_left", "right": "motor_right", "up": "motor_up", "down": "motor_down",
            "night_on": "night_mode_on", "night_off": "night_mode_off"}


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


def _open(ip: str) -> tuple:
    """(connection already open, the certificate's fingerprint). Nothing has been sent to the camera yet."""
    context = ssl.create_default_context()  # Python's usual TLS versions and ciphers
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE     # self-signed: whoever calls compares the fingerprint
    conn = http.client.HTTPSConnection(clean_ip(ip), PORT, timeout=TIMEOUT, context=context)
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
    except (socket.timeout, TimeoutError):
        raise CameraError("La cámara local tarda demasiado en responder.") from None
    except (OSError, http.client.HTTPException):
        raise CameraError("La cámara local ha cortado la conexión. Prueba otra vez.") from None
    finally:
        conn.close()


def photo_with(settings: dict) -> bytes:
    data = _get(settings, PHOTO_PATH, MAX_PHOTO)
    if not data.startswith(b"\xff\xd8\xff"):
        raise CameraError("La cámara local no ha mandado una foto.")
    return data


def set_up(old: dict, ip: str, user: str, password: str, accept_certificate: bool = False) -> dict:
    """The settings to save, once a photo has been taken with them. An empty password keeps the saved one, never for
    another address. CertificateChanged: the same address shows another certificate (ask the user, then accept)."""
    old = old or {}
    ip = clean_ip(ip)
    same = old.get("ip") == ip
    if not password and not (same and old.get("secret")):
        raise CameraError("Escribe la contraseña de la cámara.")
    conn, cert = _open(ip)
    conn.close()
    if same and old.get("cert") and old["cert"] != cert and not accept_certificate:
        raise CertificateChanged("La cámara tiene un certificado distinto del guardado.")
    settings = {"ip": ip, "user": user.strip(), "secret": protect(password) if password else old["secret"], "cert": cert,
                "notify": bool(old.get("notify")), "photos": bool(old.get("photos")),
                "video": bool(old.get("video"))}
    photo_with(settings)
    return settings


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
        s = self.settings
        return bool(s.get("ip") and s.get("secret") and s.get("cert"))

    @property
    def takes_photos(self) -> bool:
        """The user wants the print's photos from this camera instead of the printer's."""
        return self.ready and bool(self.settings.get("photos"))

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

    def command(self, name: str) -> dict:
        """Moves the camera or switches night vision: only COMMANDS, and never sent twice."""
        action = COMMANDS.get(name) if isinstance(name, str) else None
        if action is None:
            raise CameraError("Orden no permitida para la cámara local.")
        self._run(lambda settings: _get(settings, "/cgi-bin/action.cgi?cmd=" + action, 65536))
        return {"ok": True}
