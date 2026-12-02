"""Review of a sliced G-code before printing: peak volumetric flow against the filament limit, outer wall speeds in
the bands that show vertical fine artifacts (VFA), risk of a tall part tipping over on a small first layer, and where
the seam lands. Each finding can carry the Orca settings that fix it, to slice again from the phone.

Written for this project from the G-code itself (Orca's comments and moves); standard library only."""
import math

VFA_BANDS = ((45.0, 65.0), (90.0, 110.0))  # mm/s where the outer wall shows fine vertical ripples
VFA_SHARE = 0.25          # warn when this share of the outer wall length is printed inside a band
FLOW_NEAR = 0.9           # "near the limit" from this fraction of the filament's max volumetric speed
MIN_MOVE_MM = 2.0         # shorter moves never reach their speed: left out of the peak flow
TIP_WARN, TIP_HIGH = 3.0, 6.0  # part height / narrowest width of its first layer
FALLBACK_LIMITS = {"PLA": 21, "PETG": 12, "ABS": 18, "ASA": 18, "TPU": 4, "PA": 10, "PC": 12}

SPEED_KEYS = {"Outer wall": "outer_wall_speed", "Inner wall": "inner_wall_speed",
              "Sparse infill": "sparse_infill_speed",
              "Internal solid infill": "internal_solid_infill_speed", "Top surface": "top_surface_speed",
              "Gap infill": "gap_infill_speed", "Bridge": "bridge_speed", "Internal Bridge": "internal_bridge_speed",
              "Overhang wall": "overhang_1_4_speed", "Support": "support_speed",
              "Bottom surface": "initial_layer_speed"}
FEATURE_ES = {"Outer wall": "perímetro externo", "Inner wall": "perímetro interno", "Sparse infill": "relleno",
              "Internal solid infill": "relleno sólido", "Top surface": "superficie superior",
              "Gap infill": "relleno de huecos", "Bridge": "puentes", "Internal Bridge": "puentes internos",
              "Overhang wall": "voladizos", "Support": "soportes", "Bottom surface": "superficie inferior"}
NOT_PART = ("Skirt", "Brim", "Custom", "Prime tower", "Wipe tower")


def _config(lines) -> dict:
    """The `; key = value` settings Orca writes at the end (and start) of the G-code."""
    out = {}
    for line in lines:
        if line.startswith("; ") and " = " in line:
            key, _, value = line[2:].partition(" = ")
            if key and " " not in key:
                out[key] = value.strip()
    return out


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


def scan(lines) -> dict:
    """One pass over the moves: flow per feature, outer wall length per speed, first layer and height per part, and
    where each outer wall loop starts (the seam)."""
    cfg = _config(lines)
    diameter = _first_number(cfg.get("filament_diameter"), 1.75)
    relative = cfg.get("use_relative_e_distances") == "1"
    x = y = z = e = 0.0
    feed = 0.0
    tool, feature, part, layer = 0, "", "", 0
    first_z = None
    tools = set()
    peak = {}           # feature -> (mm³/s, tool)
    outer = []          # (speed mm/s, length mm) of outer wall moves above the first layer
    parts = {}          # name -> {"first": [(x, y)], "top": z}
    seams = []          # (part, x, y)
    seam_pending = False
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
                seam_pending = feature == "Outer wall"
            elif line.startswith("; printing object "):
                part = part or line[18:].strip()
            elif line.startswith("; stop printing object"):
                part = ""
            continue
        word = line.split(";", 1)[0].split()
        if not word:
            continue
        cmd = word[0].upper()
        if cmd.startswith("EXCLUDE_OBJECT_START"):
            name = next((w[5:] for w in word if w.upper().startswith("NAME=")), "")
            part = name or part
            continue
        if cmd.startswith("EXCLUDE_OBJECT_END"):
            part = ""
            continue
        if cmd in ("M82",):
            relative = False
        elif cmd == "M83":
            relative = True
        elif cmd == "G92":
            for w in word[1:]:
                if w[0] in "Ee":
                    e = _first_number(w[1:], 0.0)
        elif len(cmd) > 1 and cmd[0] == "T" and cmd[1:].isdigit():
            tool = int(cmd[1:])
        elif cmd in ("G0", "G1"):
            nx, ny, nz, de = x, y, z, 0.0
            for w in word[1:]:
                key, val = w[0].upper(), w[1:]
                try:
                    num = float(val)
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
            if de > 0 and dist > 0:
                if first_z is None:
                    first_z = nz
                tools.add(tool)
                on_first = abs(nz - first_z) < 1e-6
                speed = feed / 60.0
                if speed > 0 and dist >= MIN_MOVE_MM and feature:
                    flow = de * math.pi * diameter * diameter / 4 * speed / dist
                    if flow > peak.get(feature, (0, 0))[0]:
                        peak[feature] = (flow, tool)
                if feature == "Outer wall" and not on_first and speed > 0:
                    outer.append((speed, dist))
                if feature == "Outer wall" and seam_pending:
                    seams.append((part or "modelo", x, y))
                    seam_pending = False
                if feature not in NOT_PART:
                    p = parts.setdefault(part or "modelo", {"first": [], "top": 0.0})
                    p["top"] = max(p["top"], nz)
                    if on_first:
                        p["first"] += [(round(x, 2), round(y, 2)), (round(nx, 2), round(ny, 2))]
            elif de <= 0 and dist > 0 and feature == "Outer wall" and not seam_pending:
                seam_pending = True  # a travel inside the outer wall starts a new loop
            x, y, z = nx, ny, nz
    return {"cfg": cfg, "peak": peak, "outer": outer, "parts": parts, "seams": seams, "tools": tools or {0},
            "first_z": first_z or 0.0}


def _limit(cfg: dict, tool: int):
    limit = _per_tool(cfg.get("filament_max_volumetric_speed"), tool)
    if limit:
        return limit, False
    kind = (str(cfg.get("filament_type") or "PLA").split(";")[tool:tool + 1] or ["PLA"])[0].upper()
    return FALLBACK_LIMITS.get(kind, FALLBACK_LIMITS["PLA"]), True


def _fmt(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def check_flow(data: dict) -> list:
    cfg, out = data["cfg"], []
    worst = None
    for feature, (flow, tool) in data["peak"].items():
        limit, guessed = _limit(cfg, tool)
        ratio = flow / limit
        if worst is None or ratio > worst[0]:
            worst = (ratio, feature, flow, limit, guessed)
    if worst is None:
        return out
    ratio, feature, flow, limit, guessed = worst
    name = FEATURE_ES.get(feature, feature.lower())
    where = f"(en {name}) frente al límite de {_fmt(limit)} mm³/s del filamento" + \
            (" (típico del material: el perfil no lo dice)" if guessed else "")
    if ratio > 1.02:
        key = SPEED_KEYS.get(feature)
        current = _first_number(cfg.get(key)) if key else None
        fix = {key: str(max(10, int(current * limit / flow * 0.95)))} if key and current else None
        out.append({"level": "warn", "title": "Caudal por encima del límite del filamento",
                    "detail": f"Pico de {_fmt(flow)} mm³/s {where}. El hotend no funde tanto: subextrusión y capas "
                              "débiles.", "fix": fix,
                    "fix_label": f"Bajar velocidad de {name} a {fix[key]} mm/s" if fix else ""})
    elif ratio >= FLOW_NEAR:
        out.append({"level": "info", "title": "Caudal cerca del límite",
                    "detail": f"Pico de {_fmt(flow)} mm³/s {where} ({ratio:.0%}).", "fix": None})
    else:
        out.append({"level": "ok", "title": "Caudal correcto",
                    "detail": f"Pico de {_fmt(flow)} mm³/s {where}.", "fix": None})
    return out


def _safe_speed(cfg: dict, band: tuple, data: dict) -> int:
    """A speed outside both VFA bands that the hotend can still melt: above the band if the flow allows it."""
    width = _first_number(cfg.get("outer_wall_line_width"), 0.42) or 0.42
    height = _first_number(cfg.get("layer_height"), 0.2) or 0.2
    limit = min(_limit(cfg, t)[0] for t in data["tools"])
    above = int(band[1]) + 10
    return above if above * width * height <= limit * 0.9 else int(band[0]) - 5


def check_vfa(data: dict) -> list:
    total = sum(length for _, length in data["outer"])
    if not total:
        return []
    cfg = data["cfg"]
    out = []
    for low, high in VFA_BANDS:
        inside = sum(length for speed, length in data["outer"] if low <= speed <= high)
        share = inside / total
        if share >= VFA_SHARE:
            speed = _safe_speed(cfg, (low, high), data)
            out.append({"level": "warn", "title": f"Perímetro externo a {int(low)}–{int(high)} mm/s",
                        "detail": f"El {share:.0%} del perímetro externo se imprime en esa banda, donde suelen salir "
                                  "rayas verticales finas (VFA).", "fix": {"outer_wall_speed": str(speed)},
                        "fix_label": f"Perímetro externo a {speed} mm/s"})
    if not out:
        speeds = sorted({round(s) for s, _ in data["outer"]})
        shown = f"{speeds[0]}–{speeds[-1]}" if len(speeds) > 1 else str(speeds[0])
        out.append({"level": "ok", "title": "Velocidad del perímetro externo",
                    "detail": f"{shown} mm/s, fuera de las bandas de rayas (45–65 y 90–110).", "fix": None})
    return out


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
    # Which side of each part the seam starts on, from the part's first-layer centre.
    sides = {}
    for name, sx, sy in seams:
        pts = data["parts"].get(name, {}).get("first") or []
        if not pts:
            continue
        cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        dx, dy = sx - cx, sy - cy
        side = ("delante" if dy < 0 else "detrás") if abs(dy) >= abs(dx) else ("a la derecha" if dx > 0 else
                                                                               "a la izquierda")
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


def review(lines) -> list:
    """All the checks of a G-code (list of lines), each {level: ok|info|warn, title, detail, fix, fix_label}."""
    data = scan(lines)
    out = []
    for check in (check_flow, check_vfa, check_tipping, check_seam):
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
