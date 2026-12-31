"""Live video of the local camera (local_camera.py), with go2rtc. Standard library only.

go2rtc (MIT, github.com/AlexxIT/go2rtc) reads the camera's RTSP and repacks its H264 as fragmented MP4, without
re-encoding: almost no CPU while Orca slices. The page plays it with MSE, over the same connection, password and
address as everything else, so it works the same at home (HTTP) and away (HTTPS with Tailscale). WebRTC would be a bit
quicker, but its video goes straight from go2rtc to the phone: go2rtc would have to listen on the network.

- VERSION is fixed. The ZIP comes from the project's GitHub release and is used only if its SHA-256 is ZIP_SHA256; the
  program is checked again (EXE_SHA256) before every start.
- It runs only while somebody watches (and IDLE seconds more), listens on 127.0.0.1 on a free port, asks for a password
  made up each time, serves only /api/stream.mp4, and loads only the modules it needs (no WebRTC, web page or exec).
- The camera's address, which may carry its password, goes in an environment variable of go2rtc: never on disk or in its
  command line. Only the picture is asked for, never the sound.
- On Windows it belongs to a job object: if this program dies, Windows closes it too.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

import local_camera
from local_camera import CameraError

VERSION = "1.11.0"
URL = f"https://github.com/AlexxIT/go2rtc/releases/download/v{VERSION}/go2rtc_win64.zip"
ZIP_SHA256 = "581e7d4974df534c6412bde40b60feca5ac26f38a0491b5be879e8b680626668"
EXE_SHA256 = "f2a9ab0f10f6e2fc998e320fda15d01edf5b3c66a5f834371e683c1d9bc899ba"
EXE = "go2rtc_windows_amd64.exe"
MAX_ZIP = 40 * 1024 * 1024
START_TIMEOUT = 8   # seconds for go2rtc to listen
READ_TIMEOUT = 12   # seconds without video before giving up
IDLE = 30           # seconds it stays open after the last viewer
MAX_VIEWERS = 4


def folder_of(work_dir: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(work_dir)), "go2rtc")


def exe_path(folder: str) -> str:
    return os.path.join(folder, VERSION, EXE)


def _same(data: bytes, sha256: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(data).hexdigest(), sha256)


def installed(folder: str) -> bool:
    """The program is there and is exactly the expected one."""
    try:
        with open(exe_path(folder), "rb") as f:
            return _same(f.read(), EXE_SHA256)
    except OSError:
        return False


def install(folder: str):
    """Downloads go2rtc once, from its GitHub release. Nothing is written unless both fingerprints match."""
    if installed(folder):
        return
    if sys.platform != "win32":
        raise CameraError("El vídeo en directo de la cámara local solo funciona en Windows.")
    try:
        with urllib.request.urlopen(URL, timeout=30) as r:
            data = r.read(MAX_ZIP + 1)
    except OSError:
        raise CameraError("No he podido descargar go2rtc de GitHub: mira la conexión a internet.") from None
    if not _same(data, ZIP_SHA256):
        raise CameraError("Lo descargado no es el go2rtc esperado (la huella no coincide): no lo he guardado.")
    program = zipfile.ZipFile(io.BytesIO(data)).read(EXE)
    if not _same(program, EXE_SHA256):
        raise CameraError("El programa go2rtc descargado no es el esperado (la huella no coincide): no lo he guardado.")
    path = exe_path(folder)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(program)
        os.replace(path + ".tmp", path)
    except OSError as e:
        raise CameraError(f"No he podido guardar go2rtc ({type(e).__name__}).") from None


def close_with_us(proc) -> object:
    """Windows closes `proc` when this program ends, however it ends. The handle returned must be kept."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD),
                    ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    info = Extended()
    info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) or \
            not kernel.AssignProcessToJobObject(job, int(proc._handle)):
        return None
    return job


def _command(exe: str, config: str) -> list:
    return [exe, "-c", config]


def _reason(text: bytes) -> str:
    text = text.lower()
    if b"user/pass" in text:
        return "La cámara no acepta el usuario o la contraseña del vídeo."
    if b"codecs not matched" in text:
        return "La cámara no manda el vídeo en H264: cámbialo en sus ajustes."
    return "La cámara local no da vídeo ahora."


def probe(work_dir: str, settings: dict) -> str:
    """Asks the camera for real video, for the window. "" or a warning; CameraError when none arrives."""
    live = LiveVideo({"work_dir": work_dir, "local_camera": dict(settings, video=True)})
    try:
        response = live.open()
        try:
            if not response.read(1000):
                raise CameraError("La cámara local no da vídeo ahora.")
            if "avc1" not in (response.getheader("Content-Type") or ""):
                return "La cámara manda el vídeo en H265, que muchos móviles no saben enseñar: mejor ponla en H264."
            return ""
        except (OSError, http.client.HTTPException):
            raise CameraError("La cámara local no da vídeo ahora.") from None
        finally:
            live.release(response)
    finally:
        live.close()


class LiveVideo:
    """go2rtc for the server: open() for each viewer, release() when it leaves, close() with the server."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.folder = folder_of(cfg["work_dir"])
        self._lock = threading.Lock()
        self._proc = self._job = self._timer = None
        self._source, self._port, self._login = "", 0, ""
        self._viewers = 0
        self._closed = False

    @property
    def settings(self) -> dict:
        return self.cfg.get("local_camera") or {}

    @property
    def ready(self) -> bool:
        s = self.settings
        return local_camera.configured(s) and bool(s.get("video")) and os.path.isfile(exe_path(self.folder))

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self, source: str):
        if not installed(self.folder):
            raise CameraError("El go2rtc de este PC no es el esperado y no lo he abierto. Pulsa «Probar y guardar» en "
                              "Cámara local… para descargarlo otra vez.")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self._port = s.getsockname()[1]
        user, password = "kobra", secrets.token_urlsafe(24)
        self._login = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        config = {"app": {"modules": ["api", "streams", "rtsp", "mp4"]}, "log": {"level": "error"},
                  "api": {"listen": f"127.0.0.1:{self._port}", "username": user, "password": password, "local_auth": True,
                          "allow_paths": ["/api/stream.mp4"]},
                  "rtsp": {"listen": ""}, "webrtc": {"listen": ""}, "srtp": {"listen": ""}, "streams": {"camera": "${KOBRA4_CAMERA}"}}
        path = os.path.join(self.folder, f"go2rtc-{self._port}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f)
        try:
            self._proc = subprocess.Popen(_command(exe_path(self.folder), path), cwd=self.folder, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          env=dict(os.environ, KOBRA4_CAMERA=source),
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._job = close_with_us(self._proc)
            end = time.monotonic() + START_TIMEOUT
            while True:
                try:
                    socket.create_connection(("127.0.0.1", self._port), 0.5).close()
                    break
                except OSError:
                    if self._proc.poll() is not None or time.monotonic() > end:
                        self._stop()
                        raise CameraError("go2rtc no ha arrancado en el PC.") from None
                    time.sleep(0.05)
        except OSError as e:  # e.g. an antivirus
            self._stop()
            raise CameraError(f"No he podido abrir go2rtc en el PC ({type(e).__name__}).") from None
        finally:
            try:
                os.remove(path)  # it has been read: its password stays nowhere
            except OSError:
                pass
        self._source = source

    def _stop(self):
        proc, job = self._proc, self._job
        self._proc = self._job = None
        self._source = ""
        if proc is not None:
            try:
                proc.kill()
                proc.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if job:
            import ctypes
            from ctypes import wintypes
            close = ctypes.WinDLL("kernel32").CloseHandle
            close.argtypes = [wintypes.HANDLE]
            close(job)

    def open(self):
        """The video for one viewer: an http.client response to read from. Always release() it afterwards."""
        if not self.ready:
            raise CameraError("El vídeo en directo no está activado en el programa del PC.")
        source = local_camera.rtsp_source(self.settings)
        with self._lock:
            if self._closed:
                raise CameraError("El servidor se está cerrando.")
            if self._viewers >= MAX_VIEWERS:
                raise CameraError("Ya hay demasiados móviles viendo el vídeo.")
            if self._timer:
                self._timer.cancel()
                self._timer = None
            if not self.running or self._source != source:
                self._stop()
                self._start(source)
            port, login = self._port, self._login
            self._viewers += 1
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=READ_TIMEOUT)
        try:
            conn.request("GET", "/api/stream.mp4?src=camera&video=h264,h265", headers={"Authorization": login})
            response = conn.getresponse()
            if response.status == 500:  # go2rtc's reason: only recognized, never repeated (it may carry the address)
                raise CameraError(_reason(response.read(4000)))
            if response.status != 200 or not (response.getheader("Content-Type") or "").startswith("video/mp4"):
                raise CameraError("La cámara local no da vídeo ahora.")
            response.connection = conn  # its socket is closed in release()
            return response
        except (OSError, http.client.HTTPException, CameraError) as e:
            conn.close()
            self._leave()
            raise e if isinstance(e, CameraError) else CameraError("La cámara local no da vídeo ahora.") from None

    def release(self, response):
        try:
            response.close()
            response.connection.close()
        except OSError:
            pass
        self._leave()

    def _leave(self):
        with self._lock:
            self._viewers = max(0, self._viewers - 1)
            if not self._viewers and not self._closed:
                if self._timer:
                    self._timer.cancel()
                self._timer = threading.Timer(IDLE, self._idle)
                self._timer.daemon = True
                self._timer.start()

    def _idle(self):
        with self._lock:
            if not self._viewers:
                self._stop()

    def close(self):
        with self._lock:
            self._closed = True
            if self._timer:
                self._timer.cancel()
            self._stop()
