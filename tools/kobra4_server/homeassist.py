"""Spoolman (the spools) and Home Assistant (the printer's sensors): two separate, optional things.

Spoolman is called at its own address (`spoolman_url`, or the one found on this PC: find_local). Home Assistant, at
home or through Nabu Casa, only gets the sensors: `POST /api/states/sensor.kobra4_*` with a long-lived token.

Only with `"spoolman_in_ha": true` in config.json (setups from before v31) Spoolman is used through Home Assistant.
There it runs as an HA add-on that only has ingress (no port of its own) and no login of its own, and HA is in another
house. So nothing opens a port: with an HA long-lived token,
  1. the HA WebSocket (`/api/websocket`) asks the Supervisor (`supervisor/api`) for the add-on's ingress entry
     (`/addons/<slug>/info`) and an ingress session (`/ingress/session`);
  2. Spoolman's REST API is then `https://<ha>/<ingress entry>/api/v1/...` with the cookie `ingress_session=<session>`.
The WebSocket client is a small standard-library one (RFC 6455: masked text frames out, plain frames in)."""

import base64
import http.client
import json
import os
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import winhttp

SPOOLMAN_ADDON = "2c829f0e_spoolman_ingress"
SPOOLMAN_PORT = 7912  # Spoolman's usual port when it runs on its own (Docker: -p 7912:8000)
CONNECT_TRIES = 3  # attempts to open a connection to Home Assistant before giving up
RETRY_WAIT = (2, 5)  # s before the 2nd and 3rd attempts: the Nabu Casa tunnel takes a few seconds to come back
SESSION_AGE = 600  # s an ingress session is reused (HA lets an unused one expire after 15 min)
LOW_STOCK = 250    # g: below this a material+colour goes on the shopping list
NATIVE_STICKY = 6 * 3600  # s Windows' own TLS (winhttp.py) stays in use after an OpenSSL handshake failed


class HAError(Exception):
    code = 0  # the HTTP status Spoolman answered with, when it is one

    def __init__(self, text: str = "", code: int = 0):
        super().__init__(text)
        self.code = code


class HAOffline(HAError):
    """Home Assistant could not be reached (not an answer from it): what failed can be tried again later."""


# ---- A tiny WebSocket client ----

def ws_frame(text: str, opcode: int = 1) -> bytes:
    """A masked client frame (every client frame must be masked)."""
    data = text.encode("utf-8") if isinstance(text, str) else text
    head = bytes([0x80 | opcode])
    n = len(data)
    if n < 126:
        head += bytes([0x80 | n])
    elif n < 65536:
        head += bytes([0x80 | 126]) + struct.pack(">H", n)
    else:
        head += bytes([0x80 | 127]) + struct.pack(">Q", n)
    mask = secrets.token_bytes(4)
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def ws_read(read) -> tuple:
    """(opcode, payload) of the next frame; `read(n)` returns exactly n bytes. Continuations are joined."""
    payload, first = b"", None
    while True:
        b1, b2 = read(2)
        opcode, n = b1 & 0x0F, b2 & 0x7F
        if n == 126:
            n = struct.unpack(">H", read(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", read(8))[0]
        mask = read(4) if b2 & 0x80 else b""
        data = read(n) if n else b""
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if opcode >= 8:  # control frames come whole, between fragments too
            return opcode, data
        first = opcode if first is None else first
        payload += data
        if b1 & 0x80:
            return first, payload


class WebSocket:
    def __init__(self, url: str, timeout: float = 20):
        parts = urllib.parse.urlsplit(url)
        secure = parts.scheme in ("wss", "https")
        host, port = parts.hostname, parts.port or (443 if secure else 80)
        sock = socket.create_connection((host, port), timeout=timeout)
        if secure:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        self.sock = sock
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        path = parts.path or "/"
        hostport = host if parts.port is None else f"{host}:{parts.port}"
        sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(1)
            if not chunk:
                raise HAError("Home Assistant cerró la conexión")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise HAError("Home Assistant no aceptó la conexión: " + head.split(b"\r\n", 1)[0].decode("latin-1"))

    def _read(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise HAError("Home Assistant cerró la conexión")
            out += chunk
        return out

    def send(self, obj):
        self.sock.sendall(ws_frame(json.dumps(obj)))

    def recv(self):
        while True:
            opcode, data = ws_read(self._read)
            if opcode == 8:
                raise HAError("Home Assistant cerró la conexión")
            if opcode == 9:  # ping → pong
                self.sock.sendall(ws_frame(data, 10))
                continue
            if opcode in (1, 2):
                return json.loads(data.decode("utf-8"))

    def close(self):
        try:
            self.sock.sendall(ws_frame(b"", 8))
        except OSError:
            pass
        self.sock.close()


# ---- Home Assistant ----

class HomeAssistant:
    """url: the HA address (the Nabu Casa one, https://xxxx.ui.nabu.casa); token: a long-lived access token of an
    administrator (the Supervisor calls need one)."""

    def __init__(self, url: str, token: str, addon: str = SPOOLMAN_ADDON, spoolman_url: str = "",
                 via_ha: bool = True):
        self.url = (url or "").strip().rstrip("/")
        self.spoolman_url = direct_url(spoolman_url)
        self.via_ha = via_ha  # without spoolman_url, Spoolman is HA's add-on
        self.token = (token or "").strip()
        self.addon = (addon or SPOOLMAN_ADDON).strip()
        self._ingress = ("", "", 0.0)  # (entry, session, when)
        self.lock = threading.Lock()
        self._conn, self._conn_lock = None, threading.Lock()  # one kept-alive HTTPS connection for the REST calls
        self._native_until, self._native = 0.0, None  # Windows' TLS instead of OpenSSL until then (winhttp.py)
        self.on_native = None  # called once when switching, for the log

    def _native_on(self) -> bool:
        return time.time() < self._native_until and winhttp.available()

    def _go_native(self, error) -> bool:
        """After an OpenSSL failure: Windows' own TLS from now on, if there is one (on Windows)."""
        if not winhttp.available():
            return False
        if not self._native_on() and self.on_native:
            self.on_native(error)
        self._native_until = time.time() + NATIVE_STICKY
        return True

    def _open_ws(self, url: str):
        if self._native_on():
            return winhttp.WebSocket(url)
        try:
            return WebSocket(url)
        except (OSError, ssl.SSLError) as e:
            if not self._go_native(e):
                raise
            return winhttp.WebSocket(url)

    @property
    def configured(self) -> bool:
        """Home Assistant itself is set up (the sensors need it)."""
        return bool(self.url.startswith(("http://", "https://")) and self.token)

    @property
    def spoolman_ready(self) -> bool:
        """Spoolman has an address (or, in setups from before v31, goes through Home Assistant)."""
        return bool(self.spoolman_url) or (self.via_ha and self.configured)

    def _spoolman_direct(self, method: str, path: str, body=None):
        """Spoolman at its own address (no HA, usually on the home network: plain HTTP, a new connection each
        time). Raises HAError / HAOffline like spoolman()."""
        req = urllib.request.Request(f"{_ipv4(self.spoolman_url)}/api/v1{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": "Kobra4Server"})
        for attempt in range(CONNECT_TRIES if method == "GET" else 1):
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = resp.read()
                return json.loads(data) if data.strip() else None
            except urllib.error.HTTPError as e:
                if e.code in (502, 503, 504):
                    raise HAOffline(f"Spoolman no responde ({e.code})")
                raise HAError(f"Spoolman respondió {e.code}", e.code)
            except ValueError as e:
                raise HAError(f"No se pudo hablar con Spoolman: {e}")
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                error = e
                if method != "GET" or attempt + 1 >= CONNECT_TRIES:
                    break
                time.sleep(RETRY_WAIT[attempt])
        raise HAOffline(f"Spoolman no responde en {self.spoolman_url} ({error})")

    def ws_calls(self, calls: list) -> list:
        """Runs several WebSocket commands in one connection; their results in order. Raises HAError."""
        ws_url = ("wss:" if self.url.startswith("https") else "ws:") + self.url.split(":", 1)[1] + "/api/websocket"
        for attempt in range(CONNECT_TRIES):
            try:
                ws = self._open_ws(ws_url)
                break
            except (OSError, ssl.SSLError) as e:  # Nabu Casa now and then drops a connection while it opens
                if attempt == CONNECT_TRIES - 1:
                    raise HAOffline(f"No se pudo conectar con Home Assistant: {e}")
                time.sleep(RETRY_WAIT[attempt])
        try:
            msg = ws.recv()
            if msg.get("type") == "auth_required":
                ws.send({"type": "auth", "access_token": self.token})
                msg = ws.recv()
            if msg.get("type") != "auth_ok":
                raise HAError("Home Assistant no aceptó el token (créalo en tu perfil → Seguridad → Tokens de "
                              "acceso de larga duración)")
            out = []
            for i, call in enumerate(calls, 1):
                ws.send(dict(call, id=i))
                while True:
                    msg = ws.recv()
                    if msg.get("id") == i and msg.get("type") == "result":
                        break
                if not msg.get("success"):
                    err = msg.get("error") or {}
                    raise HAError(f"Home Assistant: {err.get('message') or err.get('code') or 'error'}")
                out.append(msg.get("result"))
            return out
        except (OSError, ValueError) as e:
            raise HAOffline(f"Se cortó la conexión con Home Assistant: {e}")
        finally:
            ws.close()

    def ingress(self, fresh: bool = False) -> tuple:
        """(ingress entry path, session) of the Spoolman add-on."""
        with self.lock:
            entry, session, when = self._ingress
            if fresh or not session or time.time() - when > SESSION_AGE:
                info, sess = self.ws_calls([
                    {"type": "supervisor/api", "endpoint": f"/addons/{self.addon}/info", "method": "get"},
                    {"type": "supervisor/api", "endpoint": "/ingress/session", "method": "post"}])
                entry = (info or {}).get("ingress_entry") or (info or {}).get("ingress_url") or ""
                session = (sess or {}).get("session") or ""
                if not entry or not session:
                    raise HAError("El complemento Spoolman no tiene acceso por ingress (¿está instalado y en marcha?)")
                self._ingress = (entry.rstrip("/"), session, time.time())
            return self._ingress[0], self._ingress[1]

    def _http(self, req, timeout=20, repeat=False):
        """Sends a urllib Request over one connection kept open between calls: through Nabu Casa every new
        connection is a new TLS handshake through its tunnel, and those are what fail now and then. Raises
        urllib.error.HTTPError for an error status, OSError or http.client.HTTPException when the connection fails.
        repeat: applying the request twice does no harm, so it may be sent again like a GET."""
        if self._native_on():
            return self._http_native(req, timeout)
        parts = urllib.parse.urlsplit(req.full_url)
        target = parts.path + ("?" + parts.query if parts.query else "")
        with self._conn_lock:
            for fresh in (False, True):
                if self._conn is None or fresh:
                    if self._conn is not None:
                        self._conn.close()
                    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
                    self._conn = kind(parts.hostname, parts.port, timeout=timeout)
                conn = self._conn
                kept = conn.sock is not None
                sent = False
                try:
                    conn.request(req.get_method(), target, body=req.data, headers=dict(req.header_items()))
                    sent = True
                    resp = conn.getresponse()
                    data = resp.read()
                except (http.client.HTTPException, OSError):
                    conn.close()
                    self._conn = None
                    # A kept connection the server had closed meanwhile: once more on a new one, unless a change
                    # may have got there (it must never be applied twice)
                    if kept and not fresh and (not sent or repeat or req.get_method() == "GET"):
                        continue
                    if not sent and self._go_native(sys.exc_info()[1]):  # the TLS handshake failed: Windows' TLS
                        break
                    raise
                if resp.status >= 400:
                    raise urllib.error.HTTPError(req.full_url, resp.status, resp.reason, resp.headers, None)
                return json.loads(data) if data.strip() else None
        return self._http_native(req, timeout)

    def _http_native(self, req, timeout=20):
        """_http through winhttp.py (one session kept open, like the kept connection)."""
        with self._conn_lock:
            if self._native is None:
                self._native = winhttp.Session(timeout)
            session = self._native
        try:
            status, data = session.request(req.get_method(), req.full_url, dict(req.header_items()), req.data)
        except OSError:
            with self._conn_lock:
                if self._native is session:
                    self._native = None
            session.close()
            raise
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "", None, None)
        return json.loads(data) if data.strip() else None

    def spoolman(self, method: str, path: str, body=None):
        """Spoolman's REST API (path after /api/v1, e.g. "/spool"). Raises HAError."""
        if self.spoolman_url:
            return self._spoolman_direct(method, path, body)
        if not self.via_ha:
            raise HAError("Spoolman no está configurado")
        dropped = 0
        attempt = 0
        while True:
            entry, session = self.ingress(fresh=bool(attempt))
            req = urllib.request.Request(f"{self.url}{entry}/api/v1{path}", method=method,
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Cookie": f"ingress_session={session}",
                                                  "Content-Type": "application/json", "User-Agent": "Kobra4Server"})
            try:
                return self._http(req)
            except urllib.error.HTTPError as e:
                if e.code in (401, 403) and not attempt:
                    attempt = 1
                    continue  # the session expired: ask for a new one
                if e.code in (502, 503, 504):  # Nabu Casa or the add-on could not reach it: try later
                    raise HAOffline(f"Spoolman no responde ({e.code})")
                raise HAError(f"Spoolman respondió {e.code}", e.code)
            except ValueError as e:
                raise HAError(f"No se pudo hablar con Spoolman: {e}")
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                dropped += 1  # a dropped connection, as above: try again (a GET only, never a change twice)
                if method != "GET" or dropped >= CONNECT_TRIES:
                    raise HAOffline(f"No se pudo hablar con Spoolman: {e}")
                time.sleep(RETRY_WAIT[dropped - 1])

    def set_state(self, entity: str, state, attributes: dict = None):
        """Creates or updates an entity's state (it lives until HA restarts; the next update brings it back)."""
        req = urllib.request.Request(f"{self.url}/api/states/{entity}", method="POST",
                                     data=json.dumps({"state": state, "attributes": attributes or {}}).encode(),
                                     headers={"Authorization": f"Bearer {self.token}",
                                              "Content-Type": "application/json", "User-Agent": "Kobra4Server"})
        try:
            # With the printer idle this goes out every EVERY s, and by then the kept connection may be closed
            return self._http(req, repeat=True)
        except urllib.error.HTTPError as e:
            raise HAError(f"Home Assistant respondió {e.code}" + (" (¿token?)" if e.code == 401 else ""))
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
            raise HAOffline(f"No se pudo hablar con Home Assistant: {e}")


def direct_url(text: str) -> str:
    """The Spoolman address the user typed, cleaned: "localhost:7912", "192.168.1.20" or "http://x:7912/" →
    "http://localhost:7912"…; its own port when none is given; "" when empty."""
    text = (text or "").strip().rstrip("/")
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    parts = urllib.parse.urlsplit(text)
    if not parts.hostname:
        return ""
    path = parts.path.rstrip("/")
    for tail in ("/api/v1", "/api"):  # someone pasted the API address
        if path.endswith(tail):
            path = path[: -len(tail)]
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    port = parts.port or (None if parts.scheme == "https" or path else SPOOLMAN_PORT)
    return f"{parts.scheme}://{host}" + (f":{port}" if port else "") + path


def _ipv4(url: str) -> str:
    """"localhost" as 127.0.0.1: Spoolman listens on IPv4 only and Windows loses 2 s per call trying ::1 first."""
    return url.replace("://localhost", "://127.0.0.1", 1) if urllib.parse.urlsplit(url).hostname == "localhost" else url


def ha_address(text: str) -> str:
    """The Home Assistant address the user typed, with its scheme: https for a name on the internet (Nabu Casa), http
    for one at home ("homeassistant.local:8123", "192.168.1.10:8123")."""
    text = (text or "").strip().rstrip("/")
    if not text or "://" in text:
        return text
    host = urllib.parse.urlsplit("//" + text).hostname or ""
    home = host.endswith(".local") or "." not in host or host.replace(".", "").isdigit()
    return ("http://" if home else "https://") + text


def for_phone(spoolman_url: str, host: str) -> str:
    """The Spoolman address for the app: "localhost" is this PC, which the phone reaches by the name or address it
    used for this request (its Host header)."""
    url = direct_url(spoolman_url)
    parts = urllib.parse.urlsplit(url)
    if not url or parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        return url
    pc = urllib.parse.urlsplit("//" + (host or "")).hostname
    if not pc or pc in ("localhost", "127.0.0.1", "::1"):
        return url
    pc = f"[{pc}]" if ":" in pc else pc
    return f"{parts.scheme}://{pc}" + (f":{parts.port}" if parts.port else "") + parts.path


LOCAL_SPOOLMAN = f"http://localhost:{SPOOLMAN_PORT}"


def find_local(timeout: float = 1.5) -> str:
    """LOCAL_SPOOLMAN when Spoolman answers there (the Spoolman installer for Windows, or Docker on this PC), else ""."""
    try:
        with urllib.request.urlopen(_ipv4(LOCAL_SPOOLMAN) + "/api/v1/health", timeout=timeout) as r:
            return LOCAL_SPOOLMAN if json.loads(r.read() or b"{}").get("status") == "healthy" else ""
    except (OSError, ValueError, http.client.HTTPException):
        return ""


def from_config(cfg: dict) -> "HomeAssistant":
    return HomeAssistant(cfg.get("ha_url", ""), cfg.get("ha_token", ""),
                         cfg.get("spoolman_addon") or SPOOLMAN_ADDON, cfg.get("spoolman_url", ""),
                         via_ha=bool(cfg.get("spoolman_in_ha")))


# ---- Spoolman data ----

def _hex(colour) -> str:
    text = str(colour or "").lstrip("#")[:6]
    return "#" + text.upper() if len(text) == 6 else ""


def _rgb(colour) -> list:
    text = _hex(colour).lstrip("#")
    return [int(text[i:i + 2], 16) for i in (0, 2, 4)] if text else [0, 0, 0]


def colour_distance(a, b) -> float:
    """A rough perceptual distance between two #RRGGBB colours (weighted RGB, 0-~765)."""
    (r1, g1, b1), (r2, g2, b2) = _rgb(a), _rgb(b)
    mean = (r1 + r2) / 2
    return ((2 + mean / 256) * (r1 - r2) ** 2 + 4 * (g1 - g2) ** 2 + (2 + (255 - mean) / 256) * (b1 - b2) ** 2) ** 0.5


SAME_COLOUR = 60  # colour_distance under which two spools count as the same colour


def same_colour(a, b) -> bool:
    """Close enough to be one colour, unless both are Anycubic colours with different names (their Brown and Texture
    Grey are only ~55 apart)."""
    import nfc_spools  # it imports this module
    na, nb = nfc_spools.official_name(a), nfc_spools.official_name(b)
    if na and nb:
        return na == nb
    return colour_distance(a, b) < SAME_COLOUR


def material_key(material: str) -> str:
    """PLA, PLA+, "PLA Silk" → the family the printer and Spoolman agree on (upper case, first word)."""
    return (str(material or "").upper().split(" ")[0] or "PLA").replace("PLA+", "PLA")


def spool_view(spool: dict) -> dict:
    """The fields the page, the app and the checks need from a Spoolman spool."""
    fil = spool.get("filament") or {}
    vendor = (fil.get("vendor") or {}).get("name") or ""
    colour = _hex(fil.get("color_hex")) or _hex((str(fil.get("multi_color_hexes") or "").split(",") or [""])[0])
    left = spool.get("remaining_weight")
    if left is None and spool.get("initial_weight") is not None:
        left = float(spool["initial_weight"]) - float(spool.get("used_weight") or 0)
    return {"id": int(spool.get("id") or 0), "name": " ".join(x for x in (vendor, fil.get("name") or "") if x) or
            f"Bobina {spool.get('id')}", "material": str(fil.get("material") or "PLA"), "color": colour or "#FFFFFF",
            "left": round(max(0.0, float(left or 0))), "location": spool.get("location") or "",
            "archived": bool(spool.get("archived"))}


def stock_summary(spools: list, low: float = LOW_STOCK) -> dict:
    """Spools grouped by material + colour: {"groups": [{"material", "color", "grams", "spools", "low"}],
    "shopping": [the low groups], "spools": [spool_view...]}. Empty spools still count as a group (with 0 g), so a
    colour that ran out shows up on the shopping list."""
    views = [s if "left" in s and "filament" not in s else spool_view(s) for s in spools or []]
    views = [v for v in views if not v.get("archived")]
    groups = []
    for v in sorted(views, key=lambda x: -x["left"]):
        key = material_key(v["material"])
        for g in groups:
            if g["_key"] == key and same_colour(g["color"], v["color"]):
                g["grams"] += v["left"]
                g["spools"].append(v["id"])
                break
        else:
            groups.append({"_key": key, "material": v["material"], "color": v["color"], "name": v["name"],
                           "grams": v["left"], "spools": [v["id"]]})
    for g in groups:
        g["low"] = g["grams"] < low
        g.pop("_key")
    groups.sort(key=lambda g: (g["material"].upper(), g["color"]))
    return {"groups": groups, "shopping": [g for g in groups if g["low"]], "spools": views, "low": low,
            "t": int(time.time())}


def same_kind(spools: list, material: str, colour: str, exclude: set = frozenset()) -> list:
    """Views of the spools with the same material family and colour, fullest first."""
    key = material_key(material)
    return sorted((v for v in spools if v["id"] not in exclude and not v.get("archived") and
                   material_key(v["material"]) == key and same_colour(v["color"], colour)),
                  key=lambda v: -v["left"])


# ---- Home Assistant sensors ----

def sensor_states(status: dict, last_notice: str = "") -> list:
    """[(entity, state, attributes)] for the printer status of Jobs.printer_status (None: printer not reachable)."""
    if not status:
        return [("sensor.kobra4_estado", "desconectada", {"friendly_name": "Kobra 4 estado", "icon": "mdi:printer-3d"})]
    job = status.get("job") or {}
    state = job.get("state") or ("en línea" if status.get("online") else "desconectada")
    if status.get("online") and not job and not status.get("busy"):
        state = "libre"
    remaining = max(0, int(job.get("remain_minutes", 0) or 0))
    progress = max(0, int(job.get("progress", 0) or 0))
    out = [
        ("sensor.kobra4_estado", state, {"friendly_name": "Kobra 4 estado", "icon": "mdi:printer-3d",
                                         "archivo": job.get("name") or "", "en_pausa": bool(job.get("paused"))}),
        ("sensor.kobra4_progreso", progress, {"friendly_name": "Kobra 4 progreso",
                                                              "unit_of_measurement": "%", "icon": "mdi:progress-clock"}),
        ("sensor.kobra4_tiempo_restante", remaining,
         {"friendly_name": "Kobra 4 tiempo restante", "unit_of_measurement": "min", "device_class": "duration",
          "icon": "mdi:timer-sand"}),
        ("sensor.kobra4_boquilla", max(0, status.get("nozzle") or 0), {"friendly_name": "Kobra 4 boquilla",
                                                               "unit_of_measurement": "°C", "device_class": "temperature"}),
        ("sensor.kobra4_cama", max(0, status.get("bed") or 0), {"friendly_name": "Kobra 4 cama", "unit_of_measurement": "°C",
                                                        "device_class": "temperature"}),
        ("sensor.kobra4_archivo", job.get("name") or "—", {"friendly_name": "Kobra 4 archivo", "icon": "mdi:file"}),
        ("sensor.kobra4_ultimo_aviso", (last_notice or "—")[:250], {"friendly_name": "Kobra 4 último aviso",
                                                                   "icon": "mdi:bell"}),
    ]
    slots = status.get("slots") or []
    out.append(("sensor.kobra4_ace", sum(1 for s in slots if s.get("loaded")),
                {"friendly_name": "Kobra 4 ACE (ranuras cargadas)", "icon": "mdi:printer-3d-nozzle",
                 "ranuras": [{"ranura": s.get("slot"), "material": s.get("type") if s.get("loaded") else "vacía",
                              "color": s.get("color"), "gramos": s.get("left")} for s in slots]}))
    return out


class Publisher:
    """Sends the sensors when something changed (or every few minutes, so that they come back after HA restarts)."""
    EVERY = 300

    def __init__(self, ha: HomeAssistant):
        self.ha = ha
        self.sent = {}  # entity → (state, attributes, when)

    def publish(self, status: dict, last_notice: str = "") -> int:
        n = 0
        for entity, state, attrs in sensor_states(status, last_notice):
            old = self.sent.get(entity)
            if old and old[0] == state and old[1] == attrs and time.time() - old[2] < self.EVERY:
                continue
            self.ha.set_state(entity, state, attrs)
            self.sent[entity] = (state, attrs, time.time())
            n += 1
        return n


def save_json(path: str, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)
