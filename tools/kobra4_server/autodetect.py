"""Finds what the Kobra 4 server needs on this computer, so the window can set itself up."""

from __future__ import annotations

import glob
import json
import os
import socket
import sys

APP_NAME = "Kobra4Server"

DEFAULT_RECIPES = [
    {"name": "PLA 0.4 estándar", "folder": "PLA-estandar", "printer": "Anycubic Kobra 4 0.4 nozzle",
     "process": "0.20mm Standard @Anycubic Kobra 4 0.4 nozzle", "filament": "Anycubic PLA @Anycubic Kobra 4 0.4 nozzle"},
    {"name": "PLA 0.4 rápido", "folder": "PLA-rapido", "printer": "Anycubic Kobra 4 0.4 nozzle",
     "process": "0.28mm Standard @Anycubic Kobra 4 0.4 nozzle", "filament": "Anycubic PLA @Anycubic Kobra 4 0.4 nozzle"},
    {"name": "PLA 0.4 con soportes", "folder": "PLA-soportes", "printer": "Anycubic Kobra 4 0.4 nozzle",
     "process": "0.20mm Standard @Anycubic Kobra 4 0.4 nozzle", "filament": "Anycubic PLA @Anycubic Kobra 4 0.4 nozzle",
     "enable_support": "1", "support_type": "tree(auto)"},
    {"name": "PETG 0.4 resistente", "folder": "PETG", "printer": "Anycubic Kobra 4 0.4 nozzle",
     "process": "0.20mm Standard @Anycubic Kobra 4 0.4 nozzle", "filament": "Anycubic PETG @Anycubic Kobra 4 0.4 nozzle",
     "sparse_infill_density": "40%"},
]


def config_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_NAME)


def work_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.cache")
    return os.path.join(base, APP_NAME, "trabajo")


def orca_data_dir() -> str:
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "OrcaSlicer")


def find_orca() -> str:
    """The OrcaSlicer executable: the install location Windows records, then the usual folders."""
    candidates = []
    if sys.platform == "win32":
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        key = winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\OrcaSlicer",
                                             0, winreg.KEY_READ | view)
                        location = winreg.QueryValueEx(key, "InstallLocation")[0]
                        candidates.append(os.path.join(location, "orca-slicer.exe"))
                    except OSError:
                        pass
        except ImportError:
            pass
    for env in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if os.environ.get(env):
            candidates.append(os.path.join(os.environ[env], "OrcaSlicer", "orca-slicer.exe"))
    if os.environ.get("LOCALAPPDATA"):
        candidates.append(os.path.join(os.environ["LOCALAPPDATA"], "Programs", "OrcaSlicer", "orca-slicer.exe"))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


def token_from_presets(*user_dirs: str):
    """The Anycubic token the fork keeps in the API key of the Kobra 4 printer preset, and that preset's host.

    Several presets may have one (also in several Orca data folders); the most recently saved Kobra 4 one wins."""
    best = None
    paths = [p for d in user_dirs if d for p in glob.glob(os.path.join(d, "*", "machine", "*.json"))]
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                preset = json.load(f)
        except (OSError, ValueError):
            continue
        token = str(preset.get("printhost_apikey") or "").strip()
        if len(token) < 20:
            continue
        kobra4 = "kobra 4" in " ".join(str(preset.get(k) or "") for k in ("inherits", "printer_model", "name")).lower()
        rank = (kobra4, os.path.getmtime(path))
        if best is None or rank > best[0]:
            best = (rank, token, str(preset.get("print_host") or ""))
    return (best[1], best[2]) if best else ("", "")


def portable_data_dir(orca_path: str) -> str:
    """The data folder of a portable Orca: "data_dir" next to its orca-slicer.exe, if there is one."""
    folder = os.path.join(os.path.dirname(orca_path or ""), "data_dir")
    return folder if orca_path and os.path.isdir(folder) else ""


def find_token(orca_path: str = ""):
    """The token of the installed Orca and, when orca_path is a portable Orca, of its own data folder: logging in
    again in one of them gives a new token and the old one stops working, so the newest wins."""
    portable = portable_data_dir(orca_path)
    return token_from_presets(os.path.join(orca_data_dir(), "user"), portable and os.path.join(portable, "user"))


def local_ip() -> str:
    """The address other devices on the home network reach this computer at (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.1.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---- Start with Windows ----

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pythonw if os.path.isfile(pythonw) else sys.executable}" "{os.path.abspath(sys.argv[0])}" --minimized'


def refresh_autostart():
    """When starting with Windows is on, point it at this copy of the program (the newest one opened)."""
    if get_autostart():
        set_autostart(True)


def get_autostart() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool):
    if sys.platform != "win32":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except OSError:
                pass


# ---- Access from outside home: Tailscale ----

def find_tailscale() -> str:
    import shutil
    found = shutil.which("tailscale")
    if found:
        return found
    for env in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        path = os.path.join(os.environ.get(env, ""), "Tailscale", "tailscale.exe")
        if os.environ.get(env) and os.path.isfile(path):
            return path
    return ""


def _run(args, timeout=30):
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=flags)


def tailscale_url(exe: str) -> str:
    """https://<this computer>.<tailnet>.ts.net, or "" when Tailscale is not connected."""
    try:
        status = json.loads(_run([exe, "status", "--json"]).stdout or "{}")
    except (OSError, ValueError, Exception):
        return ""
    name = str((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
    return f"https://{name}" if name and status.get("BackendState") == "Running" else ""


def tailscale_serve(port: int, enable: bool):
    """Publishes the page on the tailnet over HTTPS (tailscale serve). Returns (url or "", message)."""
    exe = find_tailscale()
    if not exe:
        return "", "Tailscale no está instalado: descárgalo de tailscale.com e inicia sesión en el PC y en el móvil."
    try:
        if not enable:
            _run([exe, "serve", "--https=443", "off"])
            return "", "Acceso por Tailscale desactivado"
        url = tailscale_url(exe)
        if not url:
            return "", "Tailscale no está conectado en este PC: ábrelo e inicia sesión."
        run = _run([exe, "serve", "--bg", "--https=443", f"http://127.0.0.1:{port}"], timeout=60)
        if run.returncode != 0:
            out = (run.stdout + run.stderr).strip()
            return "", ("Tailscale no pudo publicar la página. Si dice que HTTPS no está activado, actívalo en "
                        "login.tailscale.com/admin/dns («HTTPS Certificates») y vuelve a probar.\n" + out[-400:])
        return url, f"Accesible desde fuera de casa en {url}"
    except Exception as e:
        return "", f"Tailscale falló: {e}"


# ---- Only one copy running ----

def other_instances() -> list:
    """(name, pid) of other Kobra 4 Server programs running on Windows, whatever their file is called
    (Kobra4Server.exe, Kobra4Server-v7.exe...). This program's own processes (the .exe starts two) are left out."""
    if sys.platform != "win32":
        return []
    import csv
    import io
    mine = {os.getpid(), os.getppid()}
    try:
        out = _run(["tasklist", "/FO", "CSV", "/NH"]).stdout
    except Exception:
        return []
    found = []
    for row in csv.reader(io.StringIO(out)):
        if len(row) >= 2 and row[0].lower().startswith("kobra4server") and row[1].isdigit() and int(row[1]) not in mine:
            found.append((row[0], int(row[1])))
    return found


def close_instances(instances: list):
    for _, pid in instances:
        try:
            _run(["taskkill", "/F", "/PID", str(pid)])
        except Exception:
            pass
