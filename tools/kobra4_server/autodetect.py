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


def token_from_presets(user_dir: str):
    """The Anycubic token the fork keeps in the API key of the Kobra 4 printer preset, and that preset's host.

    Several presets may have one; the most recently saved Kobra 4 one wins."""
    best = None
    for path in glob.glob(os.path.join(user_dir, "*", "machine", "*.json")):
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


def find_token():
    return token_from_presets(os.path.join(orca_data_dir(), "user"))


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
