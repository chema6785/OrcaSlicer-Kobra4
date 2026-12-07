"""Does the model need supports? Reads the mesh (STL, OBJ, 3MF) as it will be printed and measures the surface that
faces down more steeply than Orca's support threshold without resting on the bed. The review uses it when the G-code
was sliced without supports, and offers to reslice with tree supports.

Written from scratch (standard library only). The 3MF reading follows the same rules as viewer.py: build items,
components (also in other .model files, as Bambu Studio writes them) and their transforms."""

import math
import os
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

MAX_TRIANGLES = 3_000_000   # bigger meshes are not measured (time)
BED_GAP = 0.3               # mm above the lowest point that still counts as resting on the bed
WARN_AREA = 150.0           # mm² of unsupported overhang that deserves a warning
INFO_AREA = 40.0
WARN_SHARE = 0.03           # ...and this share of the downward-facing area of the model

_ID = (1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)


def _stl(data: bytes) -> list:
    """Triangles of an STL, binary or text: one object."""
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + n * 50 == len(data):
            if n > MAX_TRIANGLES:
                raise ValueError("demasiado grande")
            return [[v[3:12] for v in struct.iter_unpack("<12fH", data[84:84 + n * 50])]]
    text = data.decode("utf-8", "replace")
    nums = [float(x) for v in re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text) for x in v]
    return [[tuple(nums[i:i + 9]) for i in range(0, len(nums) - 8, 9)]]


def _obj(data: bytes) -> list:
    verts, tris = [], []
    for line in data.decode("utf-8", "replace").splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v" and len(parts) >= 4:
            verts.append(tuple(float(x) for x in parts[1:4]))
        elif parts[0] == "f" and len(parts) >= 4:
            idx = [int(p.split("/")[0]) for p in parts[1:]]
            idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
            for k in range(1, len(idx) - 1):  # a fan for polygons
                a, b, c = verts[idx[0]], verts[idx[k]], verts[idx[k + 1]]
                tris.append(a + b + c)
    return [tris]


def _matrix(text) -> tuple:
    try:
        m = tuple(float(x) for x in str(text or "").split())
        return m if len(m) == 12 else _ID
    except ValueError:
        return _ID


def _mul(a, b):
    """a then b (3MF row-vector matrices, as viewer.py)."""
    r = [0.0] * 12
    for i in range(3):
        for j in range(3):
            r[i * 3 + j] = a[i * 3] * b[j] + a[i * 3 + 1] * b[3 + j] + a[i * 3 + 2] * b[6 + j]
    for j in range(3):
        r[9 + j] = a[9] * b[j] + a[10] * b[3 + j] + a[11] * b[6 + j] + b[9 + j]
    return tuple(r)


def _3mf(path: str) -> list:
    """One triangle list per build item (each object is dropped onto the bed by Orca on its own)."""
    docs = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.lower().endswith(".model"):
                docs["/" + name.lstrip("/").lower()] = ET.fromstring(z.read(name))
    if not docs:
        return []
    main = "/3d/3dmodel.model" if "/3d/3dmodel.model" in docs else next(iter(docs))

    def children(el, tag):  # by tag in the element's own namespace (fast: done in C)
        return el.iter(el.tag[:el.tag.find("}") + 1] + tag if el.tag.startswith("{") else tag)

    objects = {}
    for path_key, root in docs.items():
        for o in children(root, "object"):
            objects[(path_key, o.get("id"))] = o

    def path_of(el, default):
        for k, v in el.attrib.items():
            if k.endswith("}path") or k == "p:path":
                return "/" + v.lstrip("/").lower()
        return default

    count = [0]

    def emit(o, path_key, m, out, depth):
        if o is None or depth > 8:
            return
        mesh = next(iter(o.findall(o.tag[:o.tag.find("}") + 1] + "mesh")), None)
        if mesh is not None:
            a, b, c, d, e, f, g, h, i, j, k, l = m
            vs = []
            for v in children(mesh, "vertex"):
                x, y, z = float(v.get("x")), float(v.get("y")), float(v.get("z"))
                vs.append((x * a + y * d + z * g + j, x * b + y * e + z * h + k, x * c + y * f + z * i + l))
            out.extend(vs[int(t.get("v1"))] + vs[int(t.get("v2"))] + vs[int(t.get("v3"))]
                       for t in children(mesh, "triangle"))
            count[0] += len(out)
            if count[0] > MAX_TRIANGLES:
                raise ValueError("demasiado grande")
            return
        for c in children(o, "component"):
            p = path_of(c, path_key)
            emit(objects.get((p, c.get("objectid"))), p, _mul(_matrix(c.get("transform")), m), out, depth + 1)

    parts = []
    for item in children(docs[main], "item"):
        p = path_of(item, main)
        out = []
        emit(objects.get((p, item.get("objectid"))), p, _matrix(item.get("transform")), out, 0)
        if out:
            parts.append(out)
    return parts


def load(path: str) -> list:
    """Lists of triangles (x1,y1,z1,x2,...,z3), one per object. [] for formats it cannot read (STEP)."""
    low = path.lower()
    if low.endswith(".3mf"):
        return _3mf(path)
    if low.endswith((".stl", ".obj")):
        if os.path.getsize(path) > MAX_TRIANGLES * 50 + 84:
            raise ValueError("demasiado grande")
        with open(path, "rb") as f:
            data = f.read()
        return _stl(data) if low.endswith(".stl") else _obj(data)
    return []


def measure(parts: list, threshold_deg: float) -> dict:
    """mm² facing down more steeply than `threshold_deg` (Orca: angle from the horizontal below which a surface gets
    supports) and not resting on the bed, the lowest such point, and the whole downward area for comparison."""
    limit = math.cos(math.radians(threshold_deg))  # |normal z| above this: flatter than the threshold
    hanging = down = 0.0
    lowest = None
    for tris in parts:
        if not tris:
            continue
        floor = min(min(t[2], t[5], t[8]) for t in tris)
        for t in tris:
            ux, uy, uz = t[3] - t[0], t[4] - t[1], t[5] - t[2]
            vx, vy, vz = t[6] - t[0], t[7] - t[1], t[8] - t[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            length = math.sqrt(nx * nx + ny * ny + nz * nz)
            if length == 0 or nz >= 0:
                continue
            area = length / 2
            down += area
            zmin = min(t[2], t[5], t[8])
            if -nz / length > limit and zmin > floor + BED_GAP:
                hanging += area
                height = zmin - floor
                lowest = height if lowest is None else min(lowest, height)
    return {"area": hanging, "down": down, "lowest": lowest}


def check(model_path: str, cfg: dict) -> list:
    """The review's finding about supports, in gcode_check's format ([] when it does not apply)."""
    if not model_path or not os.path.isfile(model_path):
        return []
    if str(cfg.get("enable_support", "0")).strip() == "1":
        kind = "en árbol" if str(cfg.get("support_type", "")).startswith("tree") else "normales"
        return [{"level": "ok", "title": "Lleva soportes", "detail": f"Laminado con soportes {kind}.", "fix": None}]
    try:
        angle = float(str(cfg.get("support_threshold_angle") or "30").split(",")[0]) or 30.0
    except ValueError:
        angle = 30.0
    try:
        m = measure(load(model_path), angle)
    except Exception:  # unreadable or huge mesh: say nothing
        return []
    area, down = m["area"], m["down"]
    fix = {"enable_support": "1", "support_type": "tree(auto)"}
    if area >= WARN_AREA and area >= WARN_SHARE * down:
        level = "warn"
    elif area >= INFO_AREA:
        level = "info"
    else:
        return [{"level": "ok", "title": "Sin voladizos que necesiten soportes",
                 "detail": f"Nada cuelga con menos de {angle:g}° sobre la horizontal fuera de la cama.", "fix": None}]
    where = f" (el más bajo, a {m['lowest']:.0f} mm de la cama)" if m["lowest"] is not None else ""
    return [{"level": level, "title": "Parece necesitar soportes",
             "detail": f"Unos {area:.0f} mm² de la pieza cuelgan en el aire con menos de {angle:g}° sobre la "
                       f"horizontal{where}, y está laminada sin soportes: esas zonas pueden caerse o salir con "
                       "hilos. Si son puentes cortos, puede que salgan bien; si no, añade soportes o gira la pieza.",
             "fix": fix, "fix_label": "Añadir soportes en árbol"}]
