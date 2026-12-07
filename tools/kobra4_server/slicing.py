"""Slicing with the fork's command line, for the Kobra 4 server mode.

The system presets in resources/profiles/Anycubic inherit from each other by name ("inherits"). The command line
wants complete presets, so they are flattened into a cache folder first.
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile

KINDS = ("machine", "process", "filament")
MODEL_EXTENSIONS = (".stl", ".3mf", ".obj", ".step", ".stp")
_SCHEMA = None


def settings_schema() -> dict:
    """OrcaSlicer's print and filament settings for the phone page (settings_schema.json, see gen_settings_schema.py)."""
    global _SCHEMA
    if _SCHEMA is None:
        import sys
        here = os.path.dirname(os.path.abspath(__file__))
        for folder in (getattr(sys, "_MEIPASS", here), here):
            try:
                with open(os.path.join(folder, "settings_schema.json"), encoding="utf-8") as f:
                    _SCHEMA = json.load(f)
                break
            except OSError:
                continue
        else:
            _SCHEMA = {"pages": [], "options": {}}
        for key, opt in EXTRA_OPTIONS.items():  # not on Orca's pages, but the G-code review can fix them
            _SCHEMA["options"].setdefault(key, opt)
    return _SCHEMA


# Filament overrides of the printer's retraction ("nil" in the profiles means: use the printer's value).
EXTRA_OPTIONS = {
    "filament_retraction_length": {"kind": "filament", "type": "coFloats", "label": "Longitud de retracción (filamento)",
                                   "sidetext": "mm", "min": 0.0, "max": 10.0},
    "filament_retraction_speed": {"kind": "filament", "type": "coFloats", "label": "Velocidad de retracción (filamento)",
                                  "sidetext": "mm/s", "min": 1.0, "max": 200.0},
}


def apply_overrides(preset: dict, overrides: dict, kind: str):
    """Sets the phone's changed settings of one kind (process or filament) in a flattened preset, keeping the shape
    OrcaSlicer's JSON uses: a list stays a list (one value per extruder or filament), anything else a string."""
    options = settings_schema()["options"]
    for key, value in (overrides or {}).items():
        opt = options.get(key)
        if not opt or opt["kind"] != kind:
            continue
        current = preset.get(key)
        if isinstance(current, list):
            preset[key] = [str(value)] * max(1, len(current))
        elif current is None and opt["type"].endswith("s") and opt["type"] != "coPoints":
            preset[key] = [str(value)]
        else:
            preset[key] = str(value)


def _out_of_range(value, limits) -> bool:
    low, high = limits
    for item in value if isinstance(value, list) else [value]:
        text = str(item).strip()
        if text.endswith("%"):
            continue
        try:
            number = float(text)
        except ValueError:
            continue
        if (low is not None and number < low) or (high is not None and number > high):
            return True
    return False


def sanitize(preset: dict) -> list:
    """Leaves out the values OrcaSlicer's command line refuses but its window tolerates: "nil" (meaning "use the
    printer's value", which the window fills in) and values outside the option's limits in options the profile does
    not use (such as cut retractions on the Kobra 4). The command line then uses the option's default. Returns the
    keys left out."""
    ranges = settings_schema().get("ranges", {})
    dropped = []
    for key in list(preset):
        value = preset[key]
        if value == "nil" or (isinstance(value, list) and value and all(v == "nil" for v in value)):
            dropped.append(key)
        elif isinstance(value, list) and "nil" in value:
            fill = next(v for v in value if v != "nil")
            preset[key] = [fill if v == "nil" else v for v in value]
            continue
        elif key in ranges and _out_of_range(value, ranges[key]):
            dropped.append(key)
        else:
            continue
        del preset[key]
    return dropped


def preset_values(vendor_dir: str, names: dict) -> dict:
    """The current value of every phone setting for the chosen process and filament presets, as text."""
    index = index_presets(vendor_dir)
    presets = {}
    for kind, name in names.items():
        try:
            presets[kind] = flatten_preset(name, index)
        except (SliceError, OSError, ValueError):
            presets[kind] = {}
    values = {}
    for key, opt in settings_schema()["options"].items():
        value = presets.get(opt["kind"], {}).get(key)
        if isinstance(value, list):
            value = value[0] if value else ""
        if value is not None:
            values[key] = str(value)
    return values


def models_in_zip(path: str) -> list:
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            return [n for n in z.namelist() if n.lower().endswith(MODEL_EXTENSIONS) and not n.startswith("__MACOSX")
                    and not os.path.basename(n).startswith(".")]
    except (OSError, zipfile.BadZipFile):
        raise SliceError("El ZIP está dañado o no es un ZIP")


def read_from_zip(path: str, member: str) -> bytes:
    """The bytes of one model in the ZIP (to look at it on the phone before choosing)."""
    import zipfile
    if member not in models_in_zip(path):
        raise SliceError("Ese archivo no está en el ZIP")
    with zipfile.ZipFile(path) as z:
        return z.read(member)


def extract_from_zip(path: str, member: str) -> str:
    """Extracts one model next to the ZIP and returns its path (two models with the same name in different folders
    of the ZIP get different files)."""
    import zipfile
    if member not in models_in_zip(path):
        raise SliceError("Ese archivo no está en el ZIP")
    target = os.path.join(os.path.dirname(path), os.path.basename(member))
    stem, ext = os.path.splitext(target)
    n = 2
    while os.path.exists(target):
        target = f"{stem} ({n}){ext}"
        n += 1
    with zipfile.ZipFile(path) as z, z.open(member) as src, open(target, "wb") as dst:
        shutil.copyfileobj(src, dst)
    return target


class SliceError(Exception):
    pass


def has_json_presets(vendor_dir: str) -> bool:
    return bool(vendor_dir) and bool(glob.glob(os.path.join(vendor_dir, "machine", "*.json")))


def find_profiles_dir(orca_exe: str, configured: str = "") -> str:
    """The Anycubic profiles as JSON files. Recent builds of the fork ship them only packed into a binary cache
    (resources/profiles/Anycubic.opc), which the command line still reads but this tool cannot list, so it falls back
    to the copy bundled with Kobra4Server.exe, or to the repository's when run from a checkout."""
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [configured,
                  os.path.join(os.path.dirname(orca_exe or ""), "resources", "profiles", "Anycubic"),
                  os.path.join(getattr(sys, "_MEIPASS", here), "profiles", "Anycubic"),
                  os.path.join(here, "..", "..", "resources", "profiles", "Anycubic")]
    for path in candidates:
        if path and has_json_presets(path):
            return os.path.normpath(path)
    return configured or candidates[1]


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


def invalid_project_keys(output: str) -> set:
    """The settings the command line found out of range in a 3MF ("key: value not in range [a, b]")."""
    import re
    return set(re.findall(r"^\s*(\w+): .* not in range", output or "", re.M))


def project_without_keys(model: str, keys: set, folder: str) -> str:
    """A copy of a 3MF project (same file name, in `folder`) whose own settings lack `keys`."""
    import zipfile
    target = os.path.join(folder, "sin-ajustes", os.path.basename(model))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with zipfile.ZipFile(model) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename.lower() == "metadata/project_settings.config":
                try:
                    settings = json.loads(data.decode("utf-8"))
                    for key in keys:
                        settings.pop(key, None)
                    data = json.dumps(settings, indent=4, ensure_ascii=False).encode("utf-8")
                except (ValueError, AttributeError):
                    pass
            dst.writestr(item, data)
    return target


def single_plate_project(model: str, folder: str) -> str:
    """A 3MF with several plates (common on MakerWorld: one part per plate) as a copy with every part on plate 1, so
    that --arrange lays them all out on the one bed. Other models, and 3MFs with one plate, are returned as they are."""
    import zipfile
    if not model.lower().endswith(".3mf"):
        return model
    name = "Metadata/model_settings.config"
    try:
        with zipfile.ZipFile(model) as src:
            text = src.read(name).decode("utf-8")
    except (KeyError, OSError, zipfile.BadZipFile, UnicodeDecodeError):
        return model
    plates = re.findall(r"<plate>.*?</plate>", text, re.S)
    if len(plates) < 2:
        return model
    instances = "".join(m for p in plates[1:] for m in re.findall(r"[ \t]*<model_instance>.*?</model_instance>\s*", p, re.S))
    first = plates[0].replace("</plate>", instances + "</plate>")
    first = re.sub(r'(<metadata key="locked" value=")true', r"\1false", first)
    merged = text.replace(plates[0], first, 1)
    for p in plates[1:]:
        merged = re.sub(r"[ \t]*" + re.escape(p) + r"\s*", "", merged, count=1)
    target = os.path.join(folder, "una-placa", os.path.basename(model))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with zipfile.ZipFile(model) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, merged.encode("utf-8") if item.filename == name else src.read(item))
    return target


def slice_model(orca_exe: str, vendor_dir: str, model: str, recipe: dict, out_dir: str, timeout_s: int = 1800,
                all_beds: bool = False):
    """Slices `model` (STL, 3MF, STEP, OBJ) with a recipe and returns the path of the G-code of the first bed, or with
    `all_beds` the list of one G-code per bed (more than one when the parts do not fit together)."""
    if not os.path.isfile(orca_exe):
        raise SliceError(f"No encuentro OrcaSlicer en {orca_exe}")
    index = index_presets(vendor_dir)
    work = tempfile.mkdtemp(prefix="k4-slice-")
    try:
        machine = flatten_preset(recipe["printer"], index)
        sanitize(machine)
        machine = write_flat(machine, work, "machine.json")
        process = flatten_preset(recipe["process"], index)
        for key in ("sparse_infill_density", "enable_support", "support_type", "brim_type", "curr_bed_type"):
            if key in recipe:
                process[key] = recipe[key]
        apply_overrides(process, recipe.get("overrides"), "process")
        sanitize(process)
        process = write_flat(process, work, "process.json")
        filaments = []
        for i, (name, colour) in enumerate(recipe.get("filaments") or [(recipe["filament"], recipe.get("color"))]):
            preset = flatten_preset(name, index)
            sanitize(preset)
            apply_overrides(preset, recipe.get("overrides"), "filament")
            if colour:
                preset["filament_colour"] = [colour]
            filaments.append(write_flat(preset, work, f"filament{i}.json"))
        filament = ";".join(filaments)

        def run_orca(process_json, model_file):
            # --allow-newer-file: 3MF projects saved by a newer Bambu Studio than the fork's version are refused
            # otherwise (error -24); the presets loaded here replace the project's settings anyway
            cmd = [orca_exe, "--allow-newer-file", "--slice", "0", "--arrange", "1", "--allow-rotations",
                   "--orient", "1" if recipe.get("orient") else "0",
                   "--load-settings", f"{machine};{process_json}", "--load-filaments", filament, "--outputdir", work]
            if recipe.get("scale"):
                cmd += ["--scale", str(recipe["scale"])]
            cmd.append(model_file)
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)

        gcode = os.path.join(work, "plate_1.gcode")
        base_model = single_plate_project(model, work)
        process_json, model_file, dropped = process, base_model, set()
        for _ in range(4):
            run = run_orca(process_json, model_file)
            if os.path.isfile(gcode):
                break
            output = (run.stdout or "") + "\n" + (run.stderr or "")
            if "Unknown label object id" in output and process_json == process:
                # Some Bambu Studio projects (e.g. made for the P2S) carry object ids the command line cannot label
                # in the G-code; without the labels (only used to skip one object mid-print) they slice fine
                with open(process, encoding="utf-8") as f:
                    unlabelled = json.load(f)
                unlabelled["gcode_label_objects"] = "0"
                unlabelled["exclude_object"] = "0"
                process_json = write_flat(unlabelled, work, "process_unlabelled.json")
                continue
            bad = invalid_project_keys(output) - dropped
            if bad and model.lower().endswith(".3mf"):
                # A value of the project's own settings out of the command line's range (e.g. a Bambu printer's
                # retraction_distances_when_cut = 0): the Kobra 4 presets replace them anyway, so drop them
                dropped |= bad
                model_file = project_without_keys(base_model, dropped, work)
                continue
            break
        if not os.path.isfile(gcode):
            output = (run.stdout + "\n" + run.stderr).strip()
            tail = "\n".join(output.splitlines()[-15:])
            if "Loading of a model file failed" in output:
                raise SliceError("OrcaSlicer no pudo abrir el modelo: el archivo está dañado o no es un modelo válido.")
            if run.returncode in (-24, 2**32 - 24):
                raise SliceError("Este 3MF es de una versión de Bambu Studio más nueva que OrcaSlicer y no se puede "
                                 "abrir. Exporta el modelo como STL desde Bambu Studio y envía ese.")
            if "does not support filament" in output:
                raise SliceError("La placa elegida no admite ese filamento: cambia la placa en «Más opciones».")
            raise SliceError(f"OrcaSlicer no generó G-code (código {run.returncode}).\n{tail}")
        # When the parts do not fit on one bed Orca spreads them over plate_1, plate_2…: one G-code per bed
        plates = sorted(glob.glob(os.path.join(work, "plate_*.gcode")),
                        key=lambda p: int(re.sub(r"\D", "", os.path.basename(p)) or 0))
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(model))[0]
        finals = []
        for n, path in enumerate(plates, 1):
            name = f"{base}.gcode" if len(plates) == 1 else f"{base} (cama {n} de {len(plates)}).gcode"
            final = os.path.join(out_dir, name)
            shutil.move(path, final)
            finals.append(final)
        return finals if all_beds else finals[0]
    except subprocess.TimeoutExpired:
        raise SliceError("El laminado tardó demasiado")
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---- Catalogue of the Kobra 4 presets, for the phone page ----

_CATALOG_CACHE: dict = {}


def _layer(name: str) -> float:
    try:
        return float(name.split("mm")[0])
    except ValueError:
        return 9.0


def kobra4_catalog(vendor_dir: str) -> dict:
    """The Kobra 4 printer presets (one per nozzle) with the process and filament presets made for each.

    {"printers": [{"name", "nozzle"}], "process": {printer: [names]}, "filament": {printer: [{"name", "type"}]}}"""
    if vendor_dir in _CATALOG_CACHE:
        return _CATALOG_CACHE[vendor_dir]
    index = index_presets(vendor_dir)
    flat = {}
    for name, path in index.items():
        try:
            flat[name] = (os.path.basename(os.path.dirname(path)), flatten_preset(name, index))
        except (SliceError, OSError, ValueError):
            continue
    printers = []
    for name, (kind, p) in flat.items():
        if kind == "machine" and p.get("printer_model") == "Anycubic Kobra 4" and str(p.get("instantiation")) == "true":
            nozzle = (p.get("nozzle_diameter") or [""])[0]
            printers.append({"name": name, "nozzle": str(nozzle)})
    printers.sort(key=lambda p: float(p["nozzle"] or 0))
    process, filament = {}, {}
    for printer in printers:
        pname = printer["name"]
        process[pname] = sorted((n for n, (k, p) in flat.items() if k == "process" and str(p.get("instantiation")) == "true"
                                 and pname in (p.get("compatible_printers") or [])),
                                key=lambda n: (_layer(n), "Standard" not in n, n))
        filament[pname] = sorted(({"name": n, "type": str((p.get("filament_type") or [""])[0])}
                                  for n, (k, p) in flat.items() if k == "filament" and str(p.get("instantiation")) == "true"
                                  and pname in (p.get("compatible_printers") or [])),
                                 key=lambda f: (not f["name"].startswith("Anycubic"), f["type"], f["name"]))
    catalog = {"printers": printers, "process": process, "filament": filament}
    _CATALOG_CACHE[vendor_dir] = catalog
    return catalog


def pick_filament(catalog: dict, printer: str, material: str) -> str:
    """The filament preset for an ACE slot's material: Anycubic's own, then the generic one, then any of that type."""
    material = (material or "").strip()
    options = catalog.get("filament", {}).get(printer, [])
    suffix = f" @{printer}"
    for name in (f"Anycubic {material}{suffix}", f"Generic {material}{suffix}"):
        if any(f["name"] == name for f in options):
            return name
    same = [f["name"] for f in options if f["type"].upper() == material.upper()]
    if not same and material:
        base = material.upper().split()[0].split("+")[0]
        same = [f["name"] for f in options if f["type"].upper() == base]
    if not same:
        raise SliceError(f"No hay ningún perfil de filamento {material} para {printer}")
    return same[0]


def project_filaments(model: str) -> list:
    """The filaments (type and colour) of an OrcaSlicer or Bambu Studio 3MF project, from its project settings.
    Empty for other files, or when the project has none."""
    if not model.lower().endswith(".3mf"):
        return []
    import zipfile
    try:
        with zipfile.ZipFile(model) as z:
            with z.open("Metadata/project_settings.config") as f:
                settings = json.load(f)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return []
    colours = settings.get("filament_colour") or []
    types = settings.get("filament_type") or []
    if not isinstance(colours, list) or not isinstance(types, list):
        return []
    return [{"type": str(types[i] if i < len(types) else "PLA"), "colour": str(c)} for i, c in enumerate(colours)]


def gcode_estimates(lines) -> dict:
    """Print time and filament weight from the G-code comments, for showing before printing."""
    out = {}
    for line in lines:
        if line.startswith("; estimated printing time (normal mode) = "):
            out["time"] = line.split("=", 1)[1].strip()
        elif line.startswith("; total filament used [g] = "):
            out["grams"] = line.split("=", 1)[1].strip()
    return out
