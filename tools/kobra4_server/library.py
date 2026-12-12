"""Sliced prints kept on the PC, to print them again without slicing, and what their filament costs.

Every sliced job is copied to the library folder (G-code, picture and what is needed to print it). The newest ones
are kept (`keep`), plus the ones pinned on the phone. Prices are per kilo and per material type (filament_type of
OrcaSlicer: PLA, PETG…). What each month cost comes from the printer's history in the cloud, whoever sent the prints
(this server, Slicer Next, the app or the printer's USB).
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
from datetime import datetime

MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU", "PLA-CF", "PETG-CF", "PA", "PC", "PVA"]
# g/cm³, to turn the millimetres of 1.75 mm filament the printer reports into grams
DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "PA": 1.14, "PC": 1.20, "PVA": 1.23,
           "PLA-CF": 1.29, "PETG-CF": 1.30}
FILAMENT_AREA_CM2 = 3.14159265 * 0.0875 ** 2


def project_usage(project: dict):
    """{"t", "name", "usage": [{"type", "grams"}]} for a job of the printer's history (/work/project/getProjects),
    whoever sent it. The printer reports the millimetres of filament it really used (`material`, also for cancelled
    jobs and ones started from its USB); the slicer's grams per ACE slot (`slice_result`) split them between
    materials. None for a job that used nothing (yet)."""
    if not isinstance(project, dict):
        return None

    def parsed(key):
        value = project.get(key)
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return {}
        return value if isinstance(value, dict) else {}

    result, param = parsed("slice_result"), parsed("slice_param")
    sliced = [_float(g) for g in (result.get("filament used [g]") or [])] if isinstance(
        result.get("filament used [g]"), list) else []
    types = [t.strip() for t in str(param.get("filament_type") or "").split(";")]
    split = [(types[i] if i < len(types) and types[i] else "PLA", g) for i, g in enumerate(sliced) if g > 0]
    if not split:
        split = [((types[0] if types and types[0] else "PLA"), 1.0)]
    total = sum(g for _, g in split)
    mm = _float(project.get("material"))
    status = int(_float(project.get("print_status")))
    if mm > 0:
        grams_per_mm = sum(DENSITY.get(t.upper(), DENSITY.get(t.upper().split("-")[0], 1.24)) * g for t, g in split) \
            / total * FILAMENT_AREA_CM2 / 10
        grams = mm * grams_per_mm
    elif status == 2 and sliced:  # finished, but the printer did not report what it used
        grams = sum(sliced)
    else:
        return None
    usage = {}
    for t, g in split:
        usage[t] = usage.get(t, 0.0) + grams * g / total
    when = int(_float(project.get("end_time")) or _float(project.get("create_time")))
    name = str(project.get("gcode_name") or project.get("name") or "")
    return {"t": when, "name": name, "usage": [{"type": t, "grams": round(g, 2)} for t, g in usage.items()]}


def filament_usage(gcode_lines) -> list:
    """[{"type", "grams"}] for each filament of a sliced G-code that is actually used."""
    grams, types, total = [], [], None
    for line in gcode_lines:
        if line.startswith("; filament used [g] = "):
            grams = [_float(g) for g in line.split("=", 1)[1].split(",")]
        elif line.startswith("; total filament used [g] = "):
            total = _float(line.split("=", 1)[1])
        elif line.startswith("; filament_type = "):
            types = [t.strip() for t in line.split("=", 1)[1].split(";")]
    if not grams and total:
        grams = [total]
    out = []
    for i, g in enumerate(grams):
        if g > 0:
            out.append({"type": (types[i] if i < len(types) else types[0] if types else "") or "PLA",
                        "grams": round(g, 2)})
    return out


def _float(text) -> float:
    try:
        return float(str(text).strip())
    except ValueError:
        return 0.0


def price_for(prices: dict, material: str):
    """€/kg for a material type: its own price, or that of its base material (PLA for "PLA Silk")."""
    material = (material or "").upper().strip()
    for key in (material, material.split()[0] if material else "", material.split("-")[0]):
        value = prices.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return float(value)
    return None


def cost(usage: list, prices: dict):
    """What the filament of a print costs, or None when some material it uses has no price."""
    total = 0.0
    for u in usage:
        price = price_for(prices, u["type"])
        if price is None:
            return None
        total += u["grams"] * price / 1000
    return round(total, 2) if usage else None


def money(value) -> str:
    return f"{value:.2f} €".replace(".", ",")


class Library:
    def __init__(self, folder: str, keep: int = 30):
        self.folder, self.keep = folder, max(1, int(keep))
        self.prices_path = os.path.join(folder, "precios.json")
        self.lock = threading.Lock()
        self.on_remove = None  # called with the info of each saved print removed (its cloud copy goes too)

    # ---- Saved prints ----

    def _dir(self, entry_id: str) -> str:
        if not entry_id or not entry_id.replace(".", "").isdigit():
            raise ValueError("Esa impresión guardada no existe")
        return os.path.join(self.folder, entry_id)

    def get(self, entry_id: str) -> dict:
        try:
            with open(os.path.join(self._dir(entry_id), "info.json"), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            raise ValueError("Esa impresión guardada ya no está")
        info["_dir"] = self._dir(entry_id)
        return info

    def gcode_path(self, info: dict) -> str:
        return os.path.join(info["_dir"], info["gcode"])

    def preview_path(self, entry_id: str) -> str:
        return os.path.join(self._dir(entry_id), "vista.png")

    def add(self, name: str, gcode: str, preview: str, recipe: dict, label: str, summary: str, usage: list,
            paint: list) -> str:
        os.makedirs(self.folder, exist_ok=True)
        stamp = time.time()
        while True:  # two prints saved within the same millisecond get different folders
            entry_id = f"{stamp:.3f}"
            folder = self._dir(entry_id)
            try:
                os.mkdir(folder)
                break
            except FileExistsError:
                stamp += 0.001
        shutil.copyfile(gcode, os.path.join(folder, os.path.basename(gcode)))
        has_preview = bool(preview) and os.path.isfile(preview)
        if has_preview:
            shutil.copyfile(preview, os.path.join(folder, "vista.png"))
        info = {"id": entry_id, "name": os.path.splitext(name)[0], "date": int(time.time()), "gcode": os.path.basename(gcode),
                "label": label, "summary": summary, "usage": usage, "paint": paint, "recipe": recipe,
                "preview": has_preview, "pinned": False, "printed": 0}
        info["printed"] = self._replace_older(info)
        self._write(info)
        self.prune()
        return entry_id

    def _replace_older(self, info: dict) -> int:
        """Slicing the same model again replaces its earlier unpinned copy (same name and same G-code file, so the
        same bed of a multi-bed model) instead of keeping one more; its cloud copy goes too. Returns how many times
        the replaced copies had been printed, to keep the count."""
        printed = 0
        with self.lock:
            for old in self.entries():
                if old["id"] == info["id"] or old.get("pinned") or old.get("name") != info["name"] \
                        or old.get("gcode") != info["gcode"]:
                    continue
                printed += int(old.get("printed") or 0)
                shutil.rmtree(old["_dir"], ignore_errors=True)
                self._removed(old)
        return printed

    def _write(self, info: dict):
        data = {k: v for k, v in info.items() if not k.startswith("_")}
        path = os.path.join(self._dir(info["id"]), "info.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)

    def entries(self) -> list:
        """Every saved print, newest first."""
        try:
            names = sorted((n for n in os.listdir(self.folder) if n.replace(".", "").isdigit()), key=float, reverse=True)
        except OSError:
            return []
        out = []
        for name in names:
            try:
                out.append(self.get(name))
            except ValueError:
                continue
        return out

    def prune(self):
        with self.lock:
            unpinned = [e for e in self.entries() if not e.get("pinned")]
            for old in unpinned[self.keep:]:
                shutil.rmtree(old["_dir"], ignore_errors=True)
                self._removed(old)

    def pin(self, entry_id: str, pinned: bool):
        info = self.get(entry_id)
        info["pinned"] = bool(pinned)
        self._write(info)
        if not pinned:
            self.prune()

    def delete(self, entry_id: str):
        info = self.get(entry_id)
        shutil.rmtree(info["_dir"], ignore_errors=True)
        self._removed(info)

    def _removed(self, info: dict):
        if self.on_remove:
            try:
                self.on_remove(info)
            except Exception:
                pass

    def set_cloud(self, entry_id: str, cloud_id):
        """The id of its copy in the user's Anycubic cloud (to print it from the app with the PC off)."""
        info = self.get(entry_id)
        info["cloud_id"] = int(cloud_id)
        self._write(info)

    def mark_printed(self, entry_id: str):
        try:
            info = self.get(entry_id)
        except ValueError:
            return
        info["printed"] = int(info.get("printed") or 0) + 1
        info["last_printed"] = int(time.time())
        self._write(info)

    def listing(self) -> list:
        """The saved prints as the phone shows them, with their cost at today's prices."""
        prices = self.prices()
        out = []
        for e in self.entries():
            item = {k: e.get(k) for k in ("id", "name", "date", "label", "summary", "preview", "pinned", "printed",
                                          "last_printed", "paint", "usage", "gcode")}
            item["cloud"] = e.get("cloud_id") or 0
            item["grams"] = round(sum(u["grams"] for u in e.get("usage") or []), 1)
            c = cost(e.get("usage") or [], prices)
            item["cost"] = money(c) if c is not None else ""
            out.append(item)
        return out

    # ---- Prices and spending ----

    def prices(self) -> dict:
        try:
            with open(self.prices_path, encoding="utf-8") as f:
                data = json.load(f)
            return {str(k).upper(): float(v) for k, v in data.items() if isinstance(v, (int, float)) and v > 0}
        except (OSError, ValueError, AttributeError):
            return {}

    def set_prices(self, prices: dict) -> dict:
        clean = {}
        for k, v in (prices or {}).items():
            k = str(k).upper().strip()[:20]
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                continue
            if k and 0 < v < 10000:
                clean[k] = round(v, 2)
        os.makedirs(self.folder, exist_ok=True)
        with open(self.prices_path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False, indent=1)
        os.replace(self.prices_path + ".tmp", self.prices_path)
        return clean

    def spending(self, prints: list, months: int = 6) -> list:
        """[{"month": "2026-11", "prints", "grams", "cost", "unpriced"}], newest first, for the last months with prints.
        prints: [{"t", "usage"}] (project_usage of the printer's history), costed at today's prices."""
        prices, by_month = self.prices(), {}
        for x in prints:
            usage = x.get("usage") or []
            if not usage:
                continue
            month = datetime.fromtimestamp(int(x.get("t") or 0)).strftime("%Y-%m")
            m = by_month.setdefault(month, {"month": month, "prints": 0, "grams": 0.0, "cost": 0.0, "unpriced": 0})
            m["prints"] += 1
            m["grams"] += sum(_float(u.get("grams")) for u in usage)
            c = cost(usage, prices)
            if c is None:
                m["unpriced"] += 1
            else:
                m["cost"] += c
        out = sorted(by_month.values(), key=lambda m: m["month"], reverse=True)[:months]
        for m in out:
            m["grams"] = round(m["grams"], 1)
            m["cost"] = money(m["cost"])
        return out
