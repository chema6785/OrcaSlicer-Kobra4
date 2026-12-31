"""Bridge for OrcaSlicer on this PC: the fork's print dialog asks this server about the spools before sending a print
to the Kobra 4 (grams left per ACE slot, Spoolman, what the month cost) and tells it which slots a print uses.

Orca finds the server through orca_bridge.json next to the work folder (%LOCALAPPDATA%\\Kobra4Server): the port and a
token made fresh at every start. Only requests from this PC (loopback) with that token in X-Kobra4-Token are let in, so
the password of the phone page never has to be typed into Orca. The file goes away when the server closes.
"""

from __future__ import annotations

import glob
import json
import os
import secrets
import tempfile

import library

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


def gcode_files() -> list:
    """The G-code OrcaSlicer keeps of the sliced plates of its open projects (PartPlate::get_tmp_gcode_path)."""
    return glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), "orcaslicer_model", "*", "*", "Metadata",
                                  ".*.gcode"))


def total_grams(path: str) -> float:
    """The filament a G-code takes: Orca writes it near the end, so only the tail is read."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 400_000))
        lines = f.read().decode("utf-8", errors="replace").splitlines()
    return sum(u["grams"] for u in library.filament_usage(lines))


def pick_gcode(paths: list, grams: float) -> str:
    """Which of the G-codes is the print Orca just sent: the one that takes the grams its print dialog told (the newest,
    if several do). "" when in doubt: another plate saved under this print's name would print the wrong thing."""
    found = []
    for path in {os.path.normcase(os.path.abspath(p)): p for p in paths}.values():
        try:
            takes = total_grams(path)
            if takes > 0:
                found.append((abs(takes - grams), os.path.getmtime(path), path))
        except OSError:
            continue
    close = [f for f in found if f[0] <= max(0.05, grams * 0.005)]
    if close:
        best = min(f[0] for f in close)
        return max((f for f in close if f[0] <= best + 0.02), key=lambda f: f[1])[2]
    # Several filaments: the dialog's total may leave out part of the purge. Only safe with a single sliced plate.
    return found[0][2] if len(found) == 1 and found[0][0] <= grams * 0.25 else ""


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
