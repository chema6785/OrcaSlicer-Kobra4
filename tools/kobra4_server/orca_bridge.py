"""Bridge for OrcaSlicer on this PC: the fork's print dialog asks this server about the spools before sending a print
to the Kobra 4 (grams left per ACE slot, Spoolman, what the month cost) and tells it which slots a print uses.

Orca finds the server through orca_bridge.json next to the work folder (%LOCALAPPDATA%\\Kobra4Server): the port and a
token made fresh at every start. Only requests from this PC (loopback) with that token in X-Kobra4-Token are let in, so
the password of the phone page never has to be typed into Orca. The file goes away when the server closes.
"""

from __future__ import annotations

import json
import os
import secrets

FILE_NAME = "orca_bridge.json"
HEADER = "X-Kobra4-Token"


def path_for(cfg: dict) -> str:
    return os.path.join(os.path.dirname(cfg["work_dir"]), FILE_NAME)


def new_token() -> str:
    return secrets.token_urlsafe(24)


def write_token(cfg: dict, token: str):
    """Writes the bridge file with the server's port and `token`."""
    path = path_for(cfg)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"port": int(cfg["web"]["port"]), "token": token}, f)
    os.replace(path + ".tmp", path)


def remove(cfg: dict, token: str):
    """Removes the bridge file if it is still this server's (a newer copy may have written its own)."""
    path = path_for(cfg)
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f).get("token") != token:
                return
        os.remove(path)
    except (OSError, ValueError, AttributeError):
        pass


def is_local(address: str) -> bool:
    return address in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def mapping_of(body: dict) -> list:
    """[{"paint_index", "ams_index"}] (0-based, as Orca sends them) from a request body; bad entries are left out."""
    out = []
    for m in body.get("map") or []:
        try:
            out.append({"paint_index": int(m["paint_index"]), "ams_index": int(m["ams_index"])})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def grams_of(body: dict) -> list:
    """Grams per paint index (index 0 = the project's first filament)."""
    out = []
    for g in body.get("grams") or []:
        try:
            out.append(max(0.0, float(g)))
        except (TypeError, ValueError):
            out.append(0.0)
    return out


def slot_lines(slots: list, need: dict) -> list:
    """[{"slot", "type", "color", "left", "need", "short"}] for the slots the print uses, in slot order. left is None
    when nobody told the server what that spool holds."""
    out = []
    for s in slots:
        key = str(s["slot"])
        if key not in need:
            continue
        left = s.get("left")
        out.append({"slot": s["slot"], "type": s.get("type") or "", "color": s.get("color") or "",
                    "left": left, "need": round(need[key]), "short": left is not None and need[key] > left})
    return out
