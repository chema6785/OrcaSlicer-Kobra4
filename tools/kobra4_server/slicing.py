"""Slicing with the fork's command line, for the Kobra 4 server mode.

The system presets in resources/profiles/Anycubic inherit from each other by name ("inherits"). The command line
wants complete presets, so they are flattened into a cache folder first.
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import tempfile

KINDS = ("machine", "process", "filament")


class SliceError(Exception):
    pass


def index_presets(vendor_dir: str) -> dict:
    """name -> path of every preset JSON in a vendor folder (machine, process and filament)."""
    index = {}
    for kind in KINDS:
        for path in glob.glob(os.path.join(vendor_dir, kind, "**", "*.json"), recursive=True):
            try:
                with open(path, encoding="utf-8") as f:
                    name = json.load(f).get("name")
            except (OSError, ValueError):
                continue
            if name:
                index.setdefault(name, path)
    return index


def flatten_preset(name_or_path: str, index: dict, _seen=None) -> dict:
    """The complete preset: its own keys over those of every preset it inherits from."""
    seen = _seen or set()
    if name_or_path.lower().endswith(".json") and os.path.isfile(name_or_path):
        path = name_or_path
    elif name_or_path in index:
        path = index[name_or_path]
    else:
        raise SliceError(f"No encuentro el perfil «{name_or_path}»")
    if path in seen:
        raise SliceError(f"Herencia circular en {path}")
    seen.add(path)
    with open(path, encoding="utf-8") as f:
        preset = json.load(f)
    parent = preset.get("inherits")
    merged = flatten_preset(parent, index, seen) if parent else {}
    merged.update(preset)
    merged.pop("inherits", None)
    return merged


def write_flat(preset: dict, folder: str, filename: str) -> str:
    path = os.path.join(folder, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(preset, f, indent=1, ensure_ascii=False)
    return path


def slice_model(orca_exe: str, vendor_dir: str, model: str, recipe: dict, out_dir: str, timeout_s: int = 1800) -> str:
    """Slices `model` (STL, 3MF, STEP, OBJ) with a recipe and returns the path of the G-code of plate 1."""
    if not os.path.isfile(orca_exe):
        raise SliceError(f"No encuentro OrcaSlicer en {orca_exe}")
    index = index_presets(vendor_dir)
    work = tempfile.mkdtemp(prefix="k4-slice-")
    try:
        machine = write_flat(flatten_preset(recipe["printer"], index), work, "machine.json")
        process = flatten_preset(recipe["process"], index)
        for key in ("sparse_infill_density", "enable_support", "support_type", "brim_type"):
            if key in recipe:
                process[key] = recipe[key]
        process = write_flat(process, work, "process.json")
        filament = flatten_preset(recipe["filament"], index)
        if recipe.get("color"):
            filament["filament_colour"] = [recipe["color"]]
        filament = write_flat(filament, work, "filament.json")

        cmd = [orca_exe, "--slice", "0", "--arrange", "1", "--orient", "1" if recipe.get("orient") else "0",
               "--load-settings", f"{machine};{process}", "--load-filaments", filament,
               "--outputdir", work]
        if recipe.get("scale"):
            cmd += ["--scale", str(recipe["scale"])]
        cmd.append(model)
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
        gcode = os.path.join(work, "plate_1.gcode")
        if not os.path.isfile(gcode):
            tail = "\n".join((run.stdout + "\n" + run.stderr).strip().splitlines()[-15:])
            raise SliceError(f"OrcaSlicer no generó G-code (código {run.returncode}).\n{tail}")
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(model))[0]
        final = os.path.join(out_dir, f"{base}.gcode")
        shutil.move(gcode, final)
        return final
    except subprocess.TimeoutExpired:
        raise SliceError("El laminado tardó demasiado")
    finally:
        shutil.rmtree(work, ignore_errors=True)
