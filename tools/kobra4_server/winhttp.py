"""HTTPS and WebSocket through Windows' own HTTP stack (WinHTTP, which uses Schannel), with ctypes only.

Why: from chema6785's PC, Python's TLS (OpenSSL) handshakes to the Nabu Casa address of Home Assistant fail in bursts
(SSLEOFError / ConnectionResetError, up to 29 of 30), while Windows' TLS (Schannel: curl, browsers) gets through at
the same moments. homeassist.py switches to this module when an OpenSSL handshake fails.

Same interface as homeassist's own client: Session.request() for REST and WebSocket(url) with send(obj) / recv() /
close(). Every failure is a WinHttpError, an OSError, so the callers' retries work as with sockets."""

import ctypes
import json
import sys
import threading
import urllib.parse

WINHTTP_ACCESS_TYPE_DEFAULT_PROXY = 0
WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY = 4  # Windows 8.1+
WINHTTP_FLAG_SECURE = 0x00800000
WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET = 114
WINHTTP_QUERY_STATUS_CODE = 19
WINHTTP_QUERY_FLAG_NUMBER = 0x20000000
WS_BINARY_MESSAGE, WS_BINARY_FRAGMENT, WS_UTF8_MESSAGE, WS_UTF8_FRAGMENT, WS_CLOSE = 0, 1, 2, 3, 4

_dll = None
_dll_lock = threading.Lock()


class WinHttpError(OSError):
    pass


def available() -> bool:
    return _load() is not None


def _load():
    global _dll
    if sys.platform != "win32":
        return None
    with _dll_lock:
        if _dll is None:
            try:
                from ctypes import wintypes as w
                d = ctypes.WinDLL("winhttp", use_last_error=True)
                H = ctypes.c_void_p
                sig = {
                    "WinHttpOpen": (H, [w.LPCWSTR, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD]),
                    "WinHttpSetTimeouts": (w.BOOL, [H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]),
                    "WinHttpConnect": (H, [H, w.LPCWSTR, w.WORD, w.DWORD]),
                    "WinHttpOpenRequest": (H, [H, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, H, w.DWORD]),
                    "WinHttpSetOption": (w.BOOL, [H, w.DWORD, H, w.DWORD]),
                    "WinHttpSendRequest": (w.BOOL, [H, w.LPCWSTR, w.DWORD, H, w.DWORD, w.DWORD, ctypes.c_size_t]),
                    "WinHttpReceiveResponse": (w.BOOL, [H, H]),
                    "WinHttpQueryHeaders": (w.BOOL, [H, w.DWORD, w.LPCWSTR, H, ctypes.POINTER(w.DWORD), H]),
                    "WinHttpQueryDataAvailable": (w.BOOL, [H, ctypes.POINTER(w.DWORD)]),
                    "WinHttpReadData": (w.BOOL, [H, H, w.DWORD, ctypes.POINTER(w.DWORD)]),
                    "WinHttpCloseHandle": (w.BOOL, [H]),
                    "WinHttpWebSocketCompleteUpgrade": (H, [H, ctypes.c_size_t]),
                    "WinHttpWebSocketSend": (w.DWORD, [H, ctypes.c_int, H, w.DWORD]),
                    "WinHttpWebSocketReceive": (w.DWORD, [H, H, w.DWORD, ctypes.POINTER(w.DWORD),
                                                          ctypes.POINTER(ctypes.c_int)]),
                    "WinHttpWebSocketClose": (w.DWORD, [H, w.USHORT, H, w.DWORD]),
                }
                for name, (res, args) in sig.items():
                    f = getattr(d, name)
                    f.restype, f.argtypes = res, args
                _dll = d
            except (OSError, AttributeError):
                _dll = False
        return _dll or None


def _fail(what: str, code: int = 0):
    code = code or ctypes.get_last_error()
    raise WinHttpError(f"WinHTTP {what}: error {code}")


def _close(h):
    if h:
        _load().WinHttpCloseHandle(h)


class Session:
    """One WinHTTP session: it keeps connections open between requests, like a browser."""

    def __init__(self, timeout: float = 20):
        d = _load()
        if d is None:
            raise WinHttpError("WinHTTP no está disponible")
        self.h = d.WinHttpOpen("Kobra4Server", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, None, None, 0) or \
            d.WinHttpOpen("Kobra4Server", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, None, None, 0)
        if not self.h:
            _fail("open")
        ms = int(timeout * 1000)
        d.WinHttpSetTimeouts(self.h, ms, ms, ms, ms)

    def close(self):
        _close(self.h)
        self.h = None

    def _open(self, method: str, url: str, headers: dict, body: bytes = None, websocket: bool = False):
        """Sends the request; (connection handle, request handle, status)."""
        d = _load()
        parts = urllib.parse.urlsplit(url)
        secure = parts.scheme in ("https", "wss")
        port = parts.port or (443 if secure else 80)
        target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        conn = d.WinHttpConnect(self.h, parts.hostname, port, 0)
        if not conn:
            _fail("connect")
        req = None
        try:
            req = d.WinHttpOpenRequest(conn, method, target, None, None, None, WINHTTP_FLAG_SECURE if secure else 0)
            if not req:
                _fail("request")
            if websocket and not d.WinHttpSetOption(req, WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET, None, 0):
                _fail("websocket")
            head = "".join(f"{k}: {v}\r\n" for k, v in (headers or {}).items())
            buf = ctypes.create_string_buffer(body, len(body)) if body else None
            n = len(body) if body else 0
            if not d.WinHttpSendRequest(req, head or None, len(head) if head else 0, buf, n, n, 0):
                _fail("send")
            if not d.WinHttpReceiveResponse(req, None):
                _fail("response")
            status = ctypes.c_uint32(0)
            size = ctypes.c_uint32(4)
            if not d.WinHttpQueryHeaders(req, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, None,
                                         ctypes.byref(status), ctypes.byref(size), None):
                _fail("status")
            return conn, req, status.value
        except BaseException:
            _close(req)
            _close(conn)
            raise

    def request(self, method: str, url: str, headers: dict = None, body: bytes = None) -> tuple:
        """(status, body bytes)."""
        d = _load()
        conn, req, status = self._open(method, url, headers, body)
        try:
            out = bytearray()
            while True:
                avail = ctypes.c_uint32(0)
                if not d.WinHttpQueryDataAvailable(req, ctypes.byref(avail)):
                    _fail("read")
                if not avail.value:
                    return status, bytes(out)
                buf = ctypes.create_string_buffer(avail.value)
                got = ctypes.c_uint32(0)
                if not d.WinHttpReadData(req, buf, avail.value, ctypes.byref(got)):
                    _fail("read")
                out += buf.raw[:got.value]
        finally:
            _close(req)
            _close(conn)


class WebSocket:
    """A WebSocket over WinHTTP (it answers pings by itself): send(obj) / recv() as JSON text messages."""

    def __init__(self, url: str, timeout: float = 20):
        url = "https" + url[3:] if url.startswith("wss") else "http" + url[2:] if url.startswith("ws") else url
        self.session = Session(timeout)
        self.ws = None
        try:
            conn, req, status = self.session._open("GET", url, {}, websocket=True)
            try:
                if status != 101:
                    raise WinHttpError(f"Home Assistant no aceptó la conexión: {status}")
                self.ws = _load().WinHttpWebSocketCompleteUpgrade(req, 0)
                if not self.ws:
                    _fail("upgrade")
            finally:
                _close(req)
                self.conn = conn
        except BaseException:
            _close(getattr(self, "conn", None))
            self.session.close()
            raise

    def send(self, obj):
        data = json.dumps(obj).encode("utf-8")
        buf = ctypes.create_string_buffer(data, len(data))
        err = _load().WinHttpWebSocketSend(self.ws, WS_UTF8_MESSAGE, buf, len(data))
        if err:
            _fail("websocket send", err)

    def recv(self):
        d = _load()
        out = bytearray()
        buf = ctypes.create_string_buffer(65536)
        while True:
            got = ctypes.c_uint32(0)
            kind = ctypes.c_int(0)
            err = d.WinHttpWebSocketReceive(self.ws, buf, len(buf), ctypes.byref(got), ctypes.byref(kind))
            if err:
                _fail("websocket receive", err)
            if kind.value == WS_CLOSE:
                raise WinHttpError("Home Assistant cerró la conexión")
            out += buf.raw[:got.value]
            if kind.value in (WS_UTF8_MESSAGE, WS_BINARY_MESSAGE):
                return json.loads(out.decode("utf-8"))

    def close(self):
        if self.ws:
            try:
                _load().WinHttpWebSocketClose(self.ws, 1000, None, 0)
            finally:
                _close(self.ws)
                self.ws = None
        _close(getattr(self, "conn", None))
        self.conn = None
        self.session.close()
