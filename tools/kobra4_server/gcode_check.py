"""Review of a sliced G-code before printing: volumetric flow (peak and per layer) against the filament limit, outer
wall speeds inside the bands that show vertical fine artifacts (VFA), risk of a tall part tipping over on a small
first layer, and where the seam lands. Speeds are the ones the printer really reaches (motion.py simulates Klipper's
acceleration and corners), not just the G-code's F. Each finding can carry the Orca settings that fix it.

Written for this project from the G-code itself (Orca's comments and moves); standard library only."""
import json
import math
import os
import re

import motion

DEFAULT_BANDS = [[45.0, 65.0], [90.0, 110.0]]  # mm/s where the outer wall tends to show fine vertical ripples
VFA_SHARE = 0.25          # warn when this share of the outer wall length is printed inside a band
FLOW_NEAR = 0.9           # "near the limit" from this fraction of the filament's max volumetric speed
MIN_MOVE_MM = 0.5         # shorter moves: their E is rounded too much to measure flow
TIP_WARN, TIP_HIGH = 3.0, 6.0  # part height / narrowest width of its first layer
FALLBACK_LIMITS = {"PLA": 21, "PETG": 12, "ABS": 18, "ASA": 18, "TPU": 4, "PA": 10, "PC": 12}
BIN = 5.0                 # mm/s per bar of the outer wall speed chart
CHART_POINTS = 80

SPEED_KEYS = {"Outer wall": "outer_wall_speed", "Inner wall": "inner_wall_speed",
              "Sparse infill": "sparse_infill_speed", "Internal solid infill": "internal_solid_infill_speed",
              "Top surface": "top_surface_speed", "Gap infill": "gap_infill_speed", "Bridge": "bridge_speed",
              "Internal Bridge": "internal_bridge_speed", "Overhang wall": "overhang_1_4_speed",
              "Support": "support_speed", "Bottom surface": "initial_layer_speed"}
FEATURE_ES = {"Outer wall": "perímetro externo", "Inner wall": "perímetro interno", "Sparse infill": "relleno",
              "Internal solid infill": "relleno sólido", "Top surface": "superficie superior",
              "Gap infill": "relleno de huecos", "Bridge": "puentes", "Internal Bridge": "puentes internos",
              "Overhang wall": "voladizos", "Support": "soportes", "Bottom surface": "superficie inferior"}
NOT_PART = ("Skirt", "Brim", "Custom", "Prime tower", "Wipe tower")
STOPS = ("G4", "G28", "M400", "G29", "BED_MESH_CALIBRATE")


# ---------------------------------------------------------------- settings (the user's own VFA bands)

def parse_bands(value) -> list:
    """`"45-65, 90-110"` or `[[45, 65], [90, 110]]` → sorted bands; raises ValueError on nonsense."""
    if isinstance(value, str):
        pairs = []
        for chunk in value.replace(";", ",").split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            lo, sep, hi = chunk.replace("–", "-").partition("-")
            if not sep:
                raise ValueError(f"«{chunk}» no es una banda: escríbela como 45-65")
            pairs.append((lo, hi))
    else:
        pairs = list(value or [])
    bands = []
    for pair in pairs:
        try:
            lo, hi = (float(str(x).replace(",", ".").strip()) for x in pair)
        except (TypeError, ValueError):
            raise ValueError("Las bandas son números en mm/s, por ejemplo 45-65, 90-110") from None
        if not 0 < lo < hi <= 1000:
            raise ValueError(f"La banda {lo:g}-{hi:g} no vale: la primera velocidad tiene que ser menor")
        bands.append([lo, hi])
    if len(bands) > 6:
        raise ValueError("Como mucho 6 bandas")
    return sorted(bands)


LIMITS = {"nozzle": (150.0, 400.0), "bed": (0.0, 150.0)}  # sensible °C for the manufacturer's ranges


def parse_materials(value) -> dict:
    """{"PLA": {"nozzle": [190, 220], "bed": [50, 60]}} from the phone: what the spool's label says. A range left
    empty is dropped; a material with nothing left is dropped."""
    out = {}
    for name, ranges in (value or {}).items():
        name = str(name).strip().upper()[:20]
        if not name or not isinstance(ranges, dict):
            continue
        clean = {}
        for key, (low, high) in LIMITS.items():
            pair = ranges.get(key)
            if not pair or all(str(x).strip() in ("", "None") for x in pair):
                continue
            try:
                lo, hi = (float(str(x).replace(",", ".").strip()) for x in pair)
            except (TypeError, ValueError):
                raise ValueError(f"{name}: escribe las dos temperaturas, la mínima y la máxima") from None
            if not low <= lo <= hi <= high:
                what = "la boquilla" if key == "nozzle" else "la cama"
                raise ValueError(f"{name}: el rango de {what} ({lo:g}–{hi:g} °C) no vale")
            clean[key] = [lo, hi]
        if clean:
            out[name] = clean
    return out


def load_settings(path: str) -> dict:
    out = {"vfa_bands": [list(b) for b in DEFAULT_BANDS], "materials": {}}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return out
    for key, parse in (("vfa_bands", parse_bands), ("materials", parse_materials)):
        try:
            if key in data:
                out[key] = parse(data[key])
        except (ValueError, AttributeError, TypeError):
            pass
    return out


def save_settings(path: str, data: dict) -> dict:
    """Saves what the phone sends (bands, materials or both), keeping the rest."""
    clean = load_settings(path)
    if "vfa_bands" in data:
        clean["vfa_bands"] = parse_bands(data["vfa_bands"])
    if "materials" in data:
        clean["materials"] = parse_materials(data["materials"])
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=1)
    return clean


def bands_text(bands) -> str:
    return " y ".join(f"{_fmt(lo)}–{_fmt(hi)}" for lo, hi in bands) or "ninguna"


# ---------------------------------------------------------------- reading the G-code

def _config(lines) -> dict:
    """The `; key = value` settings Orca writes at the end (and start) of the G-code."""
    out = {}
    for line in lines:
        if line.startswith("; ") and " = " in line:
            key, _, value = line[2:].partition(" = ")
            if key and " " not in key:
                out[key] = value.strip()
    return out


def used_slots(lines) -> list:
    """The filament slots (1-based) the G-code prints with: Orca's "; filament: 1,3" header, else its tool changes."""
    for line in lines[:200]:
        if line.startswith("; filament:"):
            slots = sorted({int(n) for n in line.split(":", 1)[1].split(",") if n.strip().isdigit()} - {0})
            if slots:
                return slots
    return sorted({int(m.group(1)) + 1 for m in (re.match(r"T(\d+)\s*(?:;|$)", line) for line in lines) if m}) or [1]


def _first_number(value, default=None):
    try:
        return float(str(value).replace(";", ",").split(",")[0].rstrip("%"))
    except (TypeError, ValueError):
        return default


def _per_tool(value, tool: int, default=None):
    parts = str(value or "").replace(";", ",").split(",") if value else []
    try:
        return float(parts[tool] if tool < len(parts) else parts[0])
    except (ValueError, IndexError):
        return default


def _hull(points):
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def min_width(points) -> float:
    """Narrowest width of a set of points (rotating calipers on their convex hull)."""
    hull = _hull(points)
    if len(hull) < 3:
        return 0.0
    best = math.inf
    for i in range(len(hull)):
        (x1, y1), (x2, y2) = hull[i], hull[(i + 1) % len(hull)]
        edge = math.hypot(x2 - x1, y2 - y1)
        if edge == 0:
            continue
        far = max(abs((x2 - x1) * (y1 - py) - (x1 - px) * (y2 - y1)) / edge for px, py in hull)
        best = min(best, far)
    return 0.0 if best is math.inf else best


def _letter(words, letter: str):
    """The number after a letter parameter (S255, P1) of a G-code command."""
    for w in words[1:]:
        if w[0].upper() == letter:
            return _first_number(w[1:])
    return None


def _param(words, key: str):
    key = key.upper() + "="
    for w in words:
        if w.upper().startswith(key):
            return _first_number(w[len(key):])
    return None


def scan(lines) -> dict:
    """One pass over the G-code: every move (for the motion simulation) with its feature, layer and flow per mm, plus
    the first layer and height of each part and where each outer wall loop starts (the seam)."""
    cfg = _config(lines)
    diameter = _first_number(cfg.get("filament_diameter"), 1.75)
    area = math.pi * diameter * diameter / 4
    relative = cfg.get("use_relative_e_distances") == "1"
    acc = _first_number(cfg.get("default_acceleration"), 0) or 2000.0
    scv, mcr = 5.0, 0.5  # Klipper's defaults
    x = y = z = e = 0.0
    feed = 0.0
    tool, feature, part, layer = 0, "", "", 0
    layer_z = [0.0]
    moves = motion.Moves()
    feat, epm, lay, tools_of = [], [], [], []
    tools = set()
    parts, seams = {}, []
    seam_pending = False
    fan, retracted = 0.0, False
    layer_fan, retracts, nozzle_temps, bed_temps = {}, {}, [], []

    def stop():
        moves.stop()
        feat.append(None)
        epm.append(0.0)
        lay.append(layer)
        tools_of.append(tool)

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line[0] == ";":
            if line.startswith(";TYPE:"):
                feature = line[6:].strip()
                seam_pending = feature == "Outer wall"
            elif line.startswith(";LAYER_CHANGE"):
                layer += 1
                layer_z.append(layer_z[-1])
                seam_pending = feature == "Outer wall"
            elif line.startswith(";Z:") and layer:
                layer_z[layer] = _first_number(line[3:], layer_z[layer])
            elif line.startswith("; printing object "):
                part = part or line[18:].strip()
            elif line.startswith("; stop printing object"):
                part = ""
            continue
        words = line.split(";", 1)[0].split()
        if not words:
            continue
        cmd = words[0].upper()
        if cmd == "SET_VELOCITY_LIMIT":
            acc = _param(words, "ACCEL") or acc
            corner = _param(words, "SQUARE_CORNER_VELOCITY")
            scv = corner if corner is not None else scv
            ratio, to_decel = _param(words, "MINIMUM_CRUISE_RATIO"), _param(words, "ACCEL_TO_DECEL")
            if ratio is not None:
                mcr = min(max(ratio, 0.0), 0.99)
            elif to_decel:
                mcr = min(max(1 - to_decel / acc, 0.0), 0.99)
        elif cmd in ("M106", "M107"):
            port = _letter(words, "P")
            if port is None or port in (0, 1):  # P2 / P3: auxiliary and chamber fans
                fan = 0.0 if cmd == "M107" else min(max((_letter(words, "S") or 0.0) / 255 * 100, 0.0), 100.0)
        elif cmd in ("M104", "M109", "M140", "M190"):
            temp = _letter(words, "S")
            if temp:
                (nozzle_temps if cmd in ("M104", "M109") else bed_temps).append((layer, temp))
        elif cmd == "G9111":  # Anycubic's start: heats the bed and the nozzle
            for key, out in (("BEDTEMP", bed_temps), ("EXTRUDERTEMP", nozzle_temps)):
                if _param(words, key):
                    out.append((layer, _param(words, key)))
        elif cmd == "M204":
            acc = next((_first_number(w[1:]) for w in words[1:] if w[0] in "SPsp" and _first_number(w[1:])), acc)
        elif cmd.startswith("EXCLUDE_OBJECT_START"):
            part = next((w[5:] for w in words if w.upper().startswith("NAME=")), "") or part
        elif cmd.startswith("EXCLUDE_OBJECT_END"):
            part = ""
        elif cmd == "M82":
            relative = False
        elif cmd == "M83":
            relative = True
        elif cmd == "G92":
            for w in words[1:]:
                if w[0] in "Ee":
                    e = _first_number(w[1:], 0.0)
        elif len(cmd) > 1 and cmd[0] == "T" and cmd[1:].isdigit():
            tool = int(cmd[1:])
        elif cmd in STOPS:
            stop()
        elif cmd in ("G0", "G1", "G2", "G3"):  # arcs: as their chord
            nx, ny, nz, de = x, y, z, 0.0
            for w in words[1:]:
                key = w[0].upper()
                try:
                    num = float(w[1:])
                except ValueError:
                    continue
                if key == "X":
                    nx = num
                elif key == "Y":
                    ny = num
                elif key == "Z":
                    nz = num
                elif key == "F":
                    feed = num
                elif key == "E":
                    de = num if relative else num - e
                    if not relative:
                        e = num
            dist = math.hypot(nx - x, ny - y)
            if dist > 0:
                moves.add(nx - x, ny - y, feed / 60.0, acc, scv, mcr)
                feat.append(feature if de > 0 else None)
                epm.append(de * area / dist if de > 0 else 0.0)
                lay.append(layer)
                tools_of.append(tool)
            else:
                stop()  # Z-only or extrude-only: the head stops
            if de < 0 and not retracted:  # a wipe retracts over several moves: one retraction
                retracts[layer] = retracts.get(layer, 0) + 1
            if de:
                retracted = de < 0
            if de > 0 and dist > 0:
                tools.add(tool)
                if layer not in layer_fan and feature not in NOT_PART:
                    layer_fan[layer] = fan
                if feature == "Outer wall" and seam_pending:
                    seams.append((part or "modelo", x, y))
                    seam_pending = False
                if feature not in NOT_PART:
                    p = parts.setdefault(part or "modelo", {"first": [], "top": 0.0})
                    p["top"] = max(p["top"], nz)
                    if layer <= 1:
                        p["first"] += [(round(x, 2), round(y, 2)), (round(nx, 2), round(ny, 2))]
            elif dist > 0 and feature == "Outer wall" and not seam_pending:
                seam_pending = True  # a travel inside the outer wall starts a new loop
            x, y, z = nx, ny, nz
    return {"cfg": cfg, "moves": moves, "feat": feat, "epm": epm, "layer": lay, "tool": tools_of,
            "layer_z": layer_z, "parts": parts, "seams": seams, "tools": tools or {0}, "layer_fan": layer_fan,
            "retracts": retracts, "nozzle_temps": nozzle_temps, "bed_temps": bed_temps}


def simulate(data: dict) -> dict:
    """Real speeds of every move, then per feature peak flow, per layer flow and the outer wall moves."""
    m = data["moves"]
    start, peak, end = motion.plan(m)
    data["plan"] = (start, peak, end)
    feat, epm, lay, tool = data["feat"], data["epm"], data["layer"], data["tool"]
    peaks = {}                     # feature -> (mm³/s, tool)
    layers = {}                    # layer -> [volume, seconds, peak]
    outer = []                     # outer wall moves above the first layer
    layer_time, volume_by_tool = {}, {}
    first_speed = {"walls": 0.0, "infill": 0.0}  # fastest real speeds printing the part on the first layer
    for i in range(len(m.d)):      # every move, travels too: how long each layer takes
        if m.d[i]:
            layer_time[lay[i]] = layer_time.get(lay[i], 0.0) + motion.move_time(m.d[i], start[i], peak[i], end[i],
                                                                                 m.a[i])
    for i, f in enumerate(feat):
        if f is None or f == "Custom":
            continue
        d = m.d[i]
        flow_peak = epm[i] * math.sqrt(peak[i])
        if f not in NOT_PART and d >= MIN_MOVE_MM and flow_peak > peaks.get(f, (0, 0))[0]:
            peaks[f] = (flow_peak, tool[i])
        row = layers.setdefault(lay[i], [0.0, 0.0, 0.0])
        row[0] += epm[i] * d
        row[1] += motion.move_time(d, start[i], peak[i], end[i], m.a[i])
        if d >= MIN_MOVE_MM:
            row[2] = max(row[2], flow_peak)
        if f == "Outer wall" and lay[i] > 1:
            outer.append(i)
        volume_by_tool[tool[i]] = volume_by_tool.get(tool[i], 0.0) + epm[i] * d
        if lay[i] <= 1 and f not in NOT_PART and d >= 5:
            kind = "walls" if "wall" in f.lower() else "infill"
            first_speed[kind] = max(first_speed[kind], math.sqrt(peak[i]))
    main_tool = max(volume_by_tool, key=volume_by_tool.get) if volume_by_tool else 0
    data.update(peaks=peaks, layers=layers, outer=outer, layer_time=layer_time, main_tool=main_tool,
                first_speed=first_speed)
    return data


# ---------------------------------------------------------------- checks

def _limit(cfg: dict, tool: int):
    limit = _per_tool(cfg.get("filament_max_volumetric_speed"), tool)
    if limit:
        return limit, False
    kind = (str(cfg.get("filament_type") or "PLA").split(";")[tool:tool + 1] or ["PLA"])[0].upper()
    return FALLBACK_LIMITS.get(kind, FALLBACK_LIMITS["PLA"]), True


def _fmt(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _flow_chart(data: dict, limit: float) -> dict:
    """Per layer average and peak flow, at most CHART_POINTS points (each the worst of the layers it covers)."""
    rows = sorted((n, v) for n, v in data["layers"].items() if n >= 1 and v[1] > 0)
    if not rows:
        return {}
    step = max(1, math.ceil(len(rows) / CHART_POINTS))
    points = []
    for k in range(0, len(rows), step):
        chunk = rows[k:k + step]
        n = chunk[-1][0]
        z = data["layer_z"][n] if n < len(data["layer_z"]) else 0.0
        points.append([round(z, 2), round(max(v[0] / v[1] for _, v in chunk), 2),
                       round(max(v[2] for _, v in chunk), 2)])
    return {"limit": limit, "points": points}


def check_flow(data: dict) -> list:
    cfg = data["cfg"]
    worst = None
    for feature, (flow, tool) in data["peaks"].items():
        limit, guessed = _limit(cfg, tool)
        if worst is None or flow / limit > worst[0]:
            worst = (flow / limit, feature, flow, limit, guessed)
    if worst is None:
        return []
    ratio, feature, flow, limit, guessed = worst
    name = FEATURE_ES.get(feature, feature.lower())
    chart = _flow_chart(data, limit)
    busy = [p[0] for p in chart.get("points", []) if p[2] >= limit * 0.95]
    where = f"(en {name}) frente al límite de {_fmt(limit)} mm³/s del filamento" + \
            (" (típico del material: el perfil no lo dice)" if guessed else "")
    at_limit = f" Va al límite entre {_fmt(busy[0])} y {_fmt(busy[-1])} mm de altura." if busy else ""
    if ratio > 1.02:
        key = SPEED_KEYS.get(feature)
        current = _first_number(cfg.get(key)) if key else None
        fix = {key: str(max(10, int(current * limit / flow * 0.95)))} if key and current else None
        out = {"level": "warn", "title": "Caudal por encima del límite del filamento",
               "detail": f"Pico real de {_fmt(flow)} mm³/s {where}. El hotend no funde tanto: subextrusión y capas "
                         "débiles." + at_limit, "fix": fix,
               "fix_label": f"Bajar velocidad de {name} a {fix[key]} mm/s" if fix else ""}
    elif ratio >= FLOW_NEAR:
        out = {"level": "info", "title": "Caudal cerca del límite",
               "detail": f"Pico real de {_fmt(flow)} mm³/s {where} ({ratio:.0%}).{at_limit}", "fix": None}
    else:
        out = {"level": "ok", "title": "Caudal correcto", "detail": f"Pico real de {_fmt(flow)} mm³/s {where}.",
               "fix": None}
    if chart:
        out["chart"] = {"kind": "flow", **chart}
    return [out]


def _outer_spread(m, indices, plan_result) -> dict:
    """Length of outer wall printed at each real speed: {bar start (mm/s): mm}."""
    start, peak, end = plan_result
    bins = {}
    for i in indices:
        d, a = m.d[i], m.a[i]
        b = math.floor(math.sqrt(min(start[i], end[i])) / BIN) * BIN
        top = math.sqrt(peak[i])
        while b <= top:
            length = motion.length_in_band(d, start[i], peak[i], end[i], a, b, b + BIN)
            if length > 0:
                bins[b] = bins.get(b, 0.0) + length
            b += BIN
    return bins


def _share(spread: dict, band) -> float:
    """Share of the outer wall inside a band (bars count for the part of them that overlaps it)."""
    total = sum(spread.values()) or 1.0
    lo, hi = band
    inside = 0.0
    for b, length in spread.items():
        overlap = min(b + BIN, hi) - max(b, lo)
        if overlap > 0:
            inside += length * overlap / BIN
    return inside / total


def _try_speeds(data: dict, bands, current: float):
    """Outer wall speed (mm/s) that leaves the least of the outer wall inside the bands, and that share. Each speed is
    simulated on the outer wall loops alone (they start and end stopped, after a travel or a retraction)."""
    m, idx = data["moves"], data["outer"]
    if not idx or not current:
        return None, 1.0
    cfg = data["cfg"]
    width = _first_number(cfg.get("outer_wall_line_width"), 0.42) or 0.42
    height = _first_number(cfg.get("layer_height"), 0.2) or 0.2
    limit = min(_limit(cfg, t)[0] for t in data["tools"])
    sub, scale, prev = motion.Moves(), [], None
    for i in idx:
        if prev is not None and i != prev + 1:
            sub.stop()
            scale.append(0.0)
        sub.add(m.ux[i] * m.d[i], m.uy[i] * m.d[i], m.v[i], m.a[i], m.scv[i], m.mcr[i])
        scale.append(m.v[i] / current)  # slowed-down layers (cooling) keep their proportion
        prev = i
    real = [k for k in range(len(sub)) if sub.d[k]]
    total = sum(sub.d[k] for k in real) or 1.0
    candidates = {round(b[1]) + 10 for b in bands} | {round(b[0]) - 5 for b in bands} | {30, 40, 70, 80, 120, 150}
    best = None
    for speed in sorted(candidates):
        if speed < 25 or speed * width * height > limit * 0.9:
            continue
        share = motion.length_in_bands(sub, real, motion.plan(sub, [s * speed for s in scale]), bands) / total
        key = (round(share / 0.05), abs(speed - current))  # within 5 %, the speed closest to the current one
        if best is None or key < best[0]:
            best = (key, speed, share)
    return (best[1], best[2]) if best else (None, 1.0)


def check_vfa(data: dict, bands) -> list:
    spread = _outer_spread(data["moves"], data["outer"], data["plan"])
    total = sum(spread.values())
    if not total:
        return []
    cfg = data["cfg"]
    chart = {"kind": "speed", "bin": BIN, "bands": bands,
             "bars": [[b, round(length / total, 3)] for b, length in sorted(spread.items())]}
    ordered = sorted(spread.items())
    run, lo_v, hi_v = 0.0, ordered[0][0], ordered[-1][0] + BIN
    for b, length in ordered:  # where the middle 80 % of the outer wall is printed
        if run <= 0.1 * total:
            lo_v = b
        run += length
        if run >= 0.9 * total:
            hi_v = b + BIN
            break
    spread_txt = f"la mayor parte entre {_fmt(lo_v)} y {_fmt(hi_v)} mm/s"
    hits = [(b, s) for b, s in ((b, _share(spread, b)) for b in bands) if s >= VFA_SHARE]
    if not hits:
        return [{"level": "ok", "title": "Velocidad del perímetro externo",
                 "detail": f"Velocidad real: {spread_txt}, fuera de tus bandas de rayas ({bands_text(bands)} mm/s).",
                 "fix": None, "chart": chart}]
    current = _first_number(cfg.get("outer_wall_speed")) or max(data["moves"].v[i] for i in data["outer"])
    speed, after = _try_speeds(data, bands, current)
    band_txt = ", ".join(f"el {s:.0%} a {_fmt(b[0])}–{_fmt(b[1])} mm/s" for b, s in hits)
    fix = {"outer_wall_speed": str(speed)} if speed and speed != round(current) else None
    return [{"level": "warn", "title": "Perímetro externo en una banda de rayas (VFA)",
             "detail": f"Velocidad real del perímetro externo: {band_txt} ({spread_txt}). Ahí suelen salir rayas "
                       "verticales finas." + (f" A {speed} mm/s quedaría el {after:.0%} en tus bandas." if fix else ""),
             "fix": fix, "fix_label": f"Perímetro externo a {speed} mm/s" if fix else "", "chart": chart}]


def check_tipping(data: dict) -> list:
    cfg, worst = data["cfg"], None
    for name, p in data["parts"].items():
        if len(p["first"]) < 3:
            continue
        width = min_width(p["first"])
        height = p["top"]
        ratio = height / max(width, 0.1)
        if worst is None or ratio > worst[0]:
            worst = (ratio, name, height, width)
    if worst is None:
        return []
    ratio, name, height, width = worst
    label = "" if len(data["parts"]) == 1 else f" ({name.replace('_', ' ')})"
    detail = f"Mide {_fmt(height)} mm de alto sobre una primera capa de {_fmt(width)} mm en su lado más estrecho " \
             f"(relación {_fmt(ratio)}:1){label}."
    if ratio < TIP_WARN:
        return [{"level": "ok", "title": "Estable en la cama", "detail": detail, "fix": None}]
    brim = cfg.get("brim_type", "no_brim")
    has_brim = brim not in ("no_brim", "", "painted")
    level = "warn" if ratio >= TIP_HIGH or not has_brim else "info"
    if has_brim:
        fix = {"brim_width": "10"} if (_first_number(cfg.get("brim_width"), 0) or 0) < 10 else None
        advice = " Ya lleva borde de adherencia; si puedes, túmbalo para que apoye más."
    else:
        fix = {"brim_type": "outer_only", "brim_width": "8"}
        advice = " Un borde de adherencia lo sujeta; tumbarlo es aún mejor."
    return [{"level": level, "title": "Riesgo de vuelco", "detail": detail + " La boquilla puede tumbarlo o hacerlo "
             "vibrar al subir." + advice, "fix": fix,
             "fix_label": ("Borde de adherencia de 10 mm" if has_brim else "Añadir borde de adherencia de 8 mm")
             if fix else ""}]


SEAM_ES = {"nearest": "la más cercana", "aligned": "alineada", "aligned_back": "alineada atrás", "back": "atrás",
           "random": "aleatoria"}


def check_seam(data: dict) -> list:
    cfg, seams = data["cfg"], data["seams"]
    mode = cfg.get("seam_position", "")
    if not seams:
        return []
    centres = {name: (sum(q[0] for q in p["first"]) / len(p["first"]), sum(q[1] for q in p["first"]) / len(p["first"]))
               for name, p in data["parts"].items() if p["first"]}
    sides = {}  # which side of each part the seam starts on, from the part's first-layer centre
    for name, sx, sy in seams:
        if name not in centres:
            continue
        cx, cy = centres[name]
        dx, dy = sx - cx, sy - cy
        side = ("delante" if dy < 0 else "detrás") if abs(dy) >= abs(dx) else \
            ("a la derecha" if dx > 0 else "a la izquierda")
        sides[side] = sides.get(side, 0) + 1
    total = sum(sides.values()) or 1
    side, count = max(sides.items(), key=lambda kv: kv[1]) if sides else ("", 0)
    where = f", sobre todo {side} ({count / total:.0%} de las capas)" if side and count / total >= 0.5 else \
        ", repartida alrededor de la pieza"
    detail = f"Costura {SEAM_ES.get(mode, mode or 'sin indicar')}{where}."
    if mode == "random":
        return [{"level": "warn", "title": "Costura aleatoria", "detail": detail + " Deja granitos por toda la "
                 "superficie.", "fix": {"seam_position": "aligned_back"}, "fix_label": "Costura alineada atrás"}]
    if side == "delante" and count / total >= 0.5:
        return [{"level": "info", "title": "Costura delante", "detail": detail + " Se verá de frente.",
                 "fix": {"seam_position": "aligned_back"}, "fix_label": "Costura alineada atrás"}]
    return [{"level": "ok", "title": "Costura", "detail": detail, "fix": None}]


# ---------------------------------------------------------------- material rules of thumb (orientative)

# what the Kobra 4 profiles do not say: part fan % (lowest that cools well, highest it stands), retraction mm for a direct drive like the Kobra 4,
# retraction to suggest, fastest first layer mm/s, and the nozzle °C a flow needs: base + per_flow × mm³/s.
MATERIALS = {
    "PLA": {"first": (60, 120),
            "melt": (190, 2.5)},
    "PETG": {"first": (40, 80),
             "melt": (215, 2.5)},
    "ABS": {"first": (40, 80),
            "melt": (230, 2.0)},
    "ASA": {"first": (40, 80),
            "melt": (235, 2.0)},
    "TPU": {"first": (25, 30),
            "melt": (205, 4.0)},
}
PLATE_KEYS = {"Textured PEI Plate": "textured_plate_temp", "High Temp Plate": "hot_plate_temp",
              "Cool Plate": "cool_plate_temp", "Engineering Plate": "eng_plate_temp",
              "Cool Plate (SuperTack)": "supertack_plate_temp", "Supertack Plate": "supertack_plate_temp"}


def material(data: dict):
    """(type, rules) of the filament that prints most of the part; rules is {} for materials without a table."""
    kinds = str(data["cfg"].get("filament_type") or "PLA").split(";")
    tool = data.get("main_tool", 0)
    kind = (kinds[tool] if tool < len(kinds) else kinds[0]).strip().upper() or "PLA"
    family = next((name for name in ("TPU", "PETG", "ASA", "ABS", "PLA")  # PLA+, PLA-CF, PETG-HF, ABS-GF...
                   if kind.startswith(name) or (name == "PETG" and kind.startswith("PET"))), "")
    rules = dict(MATERIALS.get(family, {}))
    mine = data.get("user_materials") or {}
    own = mine.get(kind) or mine.get(family) or {}
    for key in ("nozzle", "bed"):
        if own.get(key):
            rules[key] = tuple(own[key])
            rules["own_" + key] = True
    return kind, rules


PROFILE_KEYS = ("fan_min_speed", "fan_max_speed", "close_fan_the_first_x_layers", "filament_retraction_length",
                "retraction_length", "nozzle_temperature_range_low", "nozzle_temperature_range_high") + \
    tuple(k + s for k in PLATE_KEYS.values() for s in ("", "_initial_layer"))


def _ref(data: dict, key: str, tool: int = 0):
    """A setting of the Kobra 4 profile chosen on the phone (with the phone's changes); without it, of the G-code."""
    profile = data.get("profile") or {}
    return _per_tool(profile[key] if key in profile else data["cfg"].get(key), tool)


def _from_profile(data: dict, key: str, tool: int = 0):
    """The profile's value when it differs from the G-code's (then slicing again fixes it), else None."""
    profile = data.get("profile") or {}
    if key not in profile:
        return None
    want, have = _per_tool(profile[key], tool), _per_tool(data["cfg"].get(key), tool)
    return want if want is not None and (have is None or abs(want - have) > 1e-6) else None


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(round(v, 3))


def _round5(v: float) -> int:
    return int(math.floor(v / 5.0 + 0.5) * 5)  # 202.5 -> 205 (round() would give 200)


def _ok(title: str, detail: str) -> dict:
    return {"level": "ok", "title": title, "detail": detail, "fix": None}


def _issue(level: str, title: str, detail: str, fix=None, label: str = "") -> dict:
    return {"level": level, "title": title, "detail": detail, "fix": fix or None, "fix_label": label if fix else ""}


def check_cooling(data: dict) -> list:
    """Layers too quick to cool, and the part fan for the material."""
    if not data["layer_time"]:
        return []
    cfg, tool = data["cfg"], data.get("main_tool", 0)
    kind, rules = material(data)
    out = []
    target = _per_tool(cfg.get("slow_down_layer_time"), tool) or 5.0
    times = {n: t for n, t in data["layer_time"].items() if n >= 2}
    quick = sorted(n for n, t in times.items() if t < target * 0.85)
    if quick:
        fastest = min(times[n] for n in quick)
        z = [data["layer_z"][n] for n in quick if n < len(data["layer_z"])]
        where = f"{len(quick)} capa(s) de menos de {_fmt(target)} s (la más rápida, {_fmt(fastest)} s)" + \
                (f", entre {_fmt(z[0])} y {_fmt(z[-1])} mm de altura" if z else "")
        level = "warn" if fastest < target * 0.6 else "info"
        if cfg.get("slow_down_for_layer_cooling", "1").split(",")[0] in ("0", "false"):
            out.append(_issue(level, "Capas sin tiempo para enfriar",
                              f"{where}, y no se frena para enfriar: se deforman o quedan blandas.",
                              {"slow_down_for_layer_cooling": "1"}, "Frenar las capas rápidas para enfriar"))
        else:
            low = _per_tool(cfg.get("slow_down_min_speed"), tool)
            fix = {"slow_down_min_speed": "10"} if low is None or low > 10 else None
            out.append(_issue(level, "Capas sin tiempo para enfriar",
                              f"{where}, aun frenando hasta la velocidad mínima. Imprimir dos copias a la vez da "
                              "tiempo a cada capa para enfriar.", fix, "Dejar frenar hasta 10 mm/s"))
    first_on = int(_per_tool(cfg.get("close_fan_the_first_x_layers"), tool) or 0)
    fans = sorted(f for n, f in data["layer_fan"].items() if n > first_on + 1)
    low, high = _ref(data, "fan_min_speed", tool), _ref(data, "fan_max_speed", tool)
    if fans and low is not None and high is not None:
        median = fans[len(fans) // 2]
        low, high = min(low, high), max(low, high)
        if not low - 10 <= median <= high + 10:
            fix = {k: _num(v) for k in ("fan_min_speed", "fan_max_speed")
                   if (v := _from_profile(data, k, tool)) is not None}
            why = "voladizos caídos y detalles blandos" if median < low else "grietas entre capas o esquinas levantadas"
            out.append(_issue("warn", "El ventilador no sigue el perfil",
                              f"Capa a capa va al {median:.0f} % y el perfil del {kind} dice entre {_fmt(low)} y "
                              f"{_fmt(high)} %: {why}.", fix, f"Ventilador del perfil ({_fmt(low)}–{_fmt(high)} %)"))
    if not out:
        out.append(_ok("Enfriamiento", f"Ninguna capa baja de {_fmt(target)} s" +
                       (f"; ventilador al {fans[len(fans) // 2]:.0f} %." if fans else ".")))
    return out


def _width(value, nozzle: float):
    text = str(value or "").split(",")[0].strip()
    if text.endswith("%"):
        num = _first_number(text[:-1])
        return num * nozzle / 100 if num else None
    return _first_number(text)


def check_first_layer(data: dict) -> list:
    if not data["layer_time"]:
        return []
    cfg, tool = data["cfg"], data.get("main_tool", 0)
    kind, rules = material(data)
    nozzle = _per_tool(cfg.get("nozzle_diameter"), 0) or 0.4
    out = []
    speeds = data.get("first_speed") or {"walls": 0.0, "infill": 0.0}
    for (part, key, name), limit in zip((("walls", "initial_layer_speed", "los perímetros"),
                                         ("infill", "initial_layer_infill_speed", "el relleno")),
                                        rules.get("first", (60, 120))):
        if speeds[part] > limit * 1.05:
            slower = _round5(limit * 0.8)
            out.append(_issue("warn", "Primera capa rápida",
                              f"En la primera capa {name} llegan a {_fmt(speeds[part])} mm/s de verdad; para {kind} "
                              f"conviene no pasar de {limit} mm/s o no se pega bien.", {key: str(slower)},
                              f"Primera capa: {name} a {slower} mm/s"))
    speed = max(speeds.values())
    height = _first_number(cfg.get("initial_layer_print_height"))
    good = round(nozzle * 0.5, 2)
    if height and (height < nozzle * 0.375 or height > nozzle * 0.75):
        why = "tan fina, cualquier desnivel de la cama la estropea" if height < nozzle * 0.375 else \
            "tan gruesa, se pega mal"
        out.append(_issue("warn", "Altura de la primera capa",
                          f"{_fmt(height)} mm con boquilla de {_fmt(nozzle)} mm: {why}.",
                          {"initial_layer_print_height": str(good)}, f"Primera capa de {_fmt(good)} mm"))
    width = _width(cfg.get("initial_layer_line_width"), nozzle)
    if width and width < nozzle:
        wide = round(nozzle * 1.25, 2)
        out.append(_issue("info", "Primera capa estrecha",
                          f"Líneas de {_fmt(width)} mm: más anchas ({_fmt(wide)} mm) apoyan más y se pegan mejor.",
                          {"initial_layer_line_width": str(wide)}, f"Líneas de {_fmt(wide)} mm en la primera capa"))
    beds = [t for n, t in data["bed_temps"] if n <= 1] or [t for _, t in data["bed_temps"]]
    key = PLATE_KEYS.get(cfg.get("curr_bed_type", ""), "textured_plate_temp")
    profile_bed = _ref(data, key + "_initial_layer", tool) or _ref(data, key, tool)
    if beds and rules.get("bed"):  # the manufacturer's range, written on the phone
        bed, (lo, hi) = beds[-1], rules["bed"]
        if not lo <= bed <= hi:
            good_bed = _round5((lo + hi) / 2)
            out.append(_issue("warn", "Temperatura de la cama",
                              f"La cama a {_fmt(bed)} °C; para {kind} el fabricante dice de {_fmt(lo)} a {_fmt(hi)} °C" +
                              (": se despega." if bed < lo else ": se ablanda la base (pie de elefante)."),
                              {key + "_initial_layer": str(good_bed), key: str(good_bed)},
                              f"Cama a {good_bed} °C"))
    elif beds and profile_bed and abs(beds[-1] - profile_bed) > 5:  # otherwise the filament profile decides
        bed = beds[-1]
        out.append(_issue("warn", "Temperatura de la cama",
                          f"La cama a {_fmt(bed)} °C y el perfil del filamento pide {_fmt(profile_bed)} °C para esta "
                          "placa: el G-code no sigue el perfil.",
                          {key + "_initial_layer": str(int(profile_bed))}, f"Cama a {_fmt(profile_bed)} °C"))
    off = _ref(data, "close_fan_the_first_x_layers", tool)
    if off and off >= 1 and data["layer_fan"].get(1, 0) > 0:
        fix = {"close_fan_the_first_x_layers": _num(off)} if _from_profile(data, "close_fan_the_first_x_layers",
                                                                           tool) else None
        out.append(_issue("info", "Ventilador en la primera capa",
                          f"Va al {data['layer_fan'][1]:.0f} % en la primera capa y el perfil lo quiere apagado: enfría "
                          "la base y se pega peor.", fix, "Ventilador apagado en la primera capa"))
    if not out:
        out.append(_ok("Primera capa", f"{_fmt(height or 0)} mm de alto, hasta {_fmt(speed)} mm/s" +
                       (f", cama a {_fmt(beds[-1])} °C." if beds else ".")))
    return out


def check_temperature(data: dict) -> list:
    if not data["layer_time"]:
        return []
    cfg, tool = data["cfg"], data.get("main_tool", 0)
    kind, rules = material(data)
    printing = [t for n, t in data["nozzle_temps"] if n >= 2] or [t for _, t in data["nozzle_temps"]]
    temp = printing[-1] if printing else _per_tool(cfg.get("nozzle_temperature"), tool)
    if not temp:
        return []
    if rules.get("own_nozzle"):
        (low, high), source = rules["nozzle"], "el fabricante dice"
    else:
        low = _ref(data, "nozzle_temperature_range_low", tool)
        high = _ref(data, "nozzle_temperature_range_high", tool)
        source = "el perfil dice"
    if low and high and not low <= temp <= high:
        good = _round5((low + high) / 2)
        return [_issue("warn", "Temperatura fuera del rango del filamento",
                       f"La boquilla a {_fmt(temp)} °C y para el {kind} {source} de {_fmt(low)} a {_fmt(high)} °C.",
                       {"nozzle_temperature": str(good), "nozzle_temperature_initial_layer": str(good)},
                       f"Boquilla a {good} °C")]
    sustained = max((v[0] / v[1] for n, v in data["layers"].items() if n >= 2 and v[1] > 0), default=0.0)
    if not rules.get("melt") or not sustained:
        return [_ok("Temperatura", f"Boquilla a {_fmt(temp)} °C.")]
    base, per_flow = rules["melt"]
    needed = base + per_flow * sustained
    detail = f"Capas a {_fmt(sustained)} mm³/s de media con la boquilla a {_fmt(temp)} °C"
    if needed <= temp + 5:
        return [_ok("Temperatura para el caudal", detail + ": funde bien.")]
    level = "warn" if needed > temp + 15 else "info"
    if high and needed > high:
        return [_issue(level, "Poca temperatura para el caudal",
                       detail + f"; haría falta unos {_round5(needed)} °C, más de lo que aguanta el {kind} "
                       f"({_fmt(high)} °C). Baja la velocidad o la velocidad volumétrica máxima.")]
    hotter = min(_round5(needed + 2.5), int(high)) if high else _round5(needed + 2.5)
    return [_issue(level, "Poca temperatura para el caudal",
                   detail + f": a ese ritmo el {kind} funde mejor a unos {hotter} °C (si no, capas débiles y "
                   "superficies mates).", {"nozzle_temperature": str(hotter)}, f"Boquilla a {hotter} °C")]


def check_strings_and_top(data: dict) -> list:
    if not data["layer_time"]:
        return []
    cfg, tool = data["cfg"], data.get("main_tool", 0)
    kind, rules = material(data)
    out = []
    own = _per_tool(cfg.get("filament_retraction_length"), tool)
    retract = own if own is not None else _first_number(cfg.get("retraction_length"))
    if data.get("profile") and retract is not None:
        want = _ref(data, "filament_retraction_length", tool)
        want = want if want is not None else _ref(data, "retraction_length", 0)
        if want is not None and abs(want - retract) > 0.05:
            why = "más hilos" if retract < want else "tira más del filamento caliente y puede atascar"
            out.append(_issue("warn", "La retracción no sigue el perfil",
                              f"{_fmt(retract)} mm y el perfil del {kind} dice {_fmt(want)} mm: {why}.",
                              {"filament_retraction_length": _num(want)}, f"Retracción del perfil ({_fmt(want)} mm)"))
    layers = max(len(data["layer_time"]), 1)
    per_layer = sum(data["retracts"].values()) / layers
    if per_layer > 40 and cfg.get("reduce_crossing_wall", "0") in ("0", "false"):
        out.append(_issue("info", "Muchas retracciones", f"Unas {per_layer:.0f} por capa: más hilos y más tiempo.",
                          {"reduce_crossing_wall": "1"}, "Evitar cruzar perímetros"))
    lh = _first_number(cfg.get("layer_height"), 0.2) or 0.2
    layers_top = int(_first_number(cfg.get("top_shell_layers"), 0) or 0)
    thick = _first_number(cfg.get("top_shell_thickness"), 0) or 0
    top = max(layers_top, math.ceil(thick / lh - 1e-6) if thick else 0) * lh
    infill = _first_number(cfg.get("sparse_infill_density"), 15) or 0
    if top and (top < 0.6 or (top < 0.8 and infill < 20)):
        need = math.ceil(0.9 / lh - 1e-6)
        out.append(_issue("warn", "Techo fino", f"{layers_top} capas superiores ({_fmt(top)} mm) sobre un relleno del "
                          f"{_fmt(infill)} %: puede quedar con huecos o almohadillado.",
                          {"top_shell_layers": str(need)}, f"{need} capas superiores"))
    if not out:
        out.append(_ok("Hilos y techo", (f"Retracción de {_fmt(retract)} mm; " if retract is not None else "") +
                       f"techo de {_fmt(top)} mm."))
    return out


def review(lines, bands=None, materials=None, profile=None) -> list:
    """All the checks of a G-code (list of lines), each {level: ok|info|warn, title, detail, fix, fix_label}; flow and
    outer wall speed also carry a small chart. `bands`: the user's VFA bands in mm/s."""
    bands = parse_bands(bands) if bands is not None else [list(b) for b in DEFAULT_BANDS]
    data = simulate(scan(lines))
    data["user_materials"] = parse_materials(materials) if materials else {}
    data["profile"] = {k: ",".join(str(x) for x in v) if isinstance(v, list) else str(v)
                       for k, v in (profile or {}).items() if k in PROFILE_KEYS}
    out = []
    for check in (check_flow, lambda d: check_vfa(d, bands), check_cooling, check_first_layer, check_temperature,
                  check_strings_and_top, check_tipping, check_seam):
        try:
            out += check(data)
        except Exception:  # a strange G-code never stops a print
            pass
    return out


def fixes(checks: list) -> dict:
    """The Orca settings that fix the findings, merged (later ones win)."""
    out = {}
    for c in checks or []:
        if c.get("level") != "ok" and c.get("fix"):
            out.update(c["fix"])
    return out
