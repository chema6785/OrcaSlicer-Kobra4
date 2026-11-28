"""A picture of a sliced model, drawn from its G-code: the extrusion moves seen from the front-left, coloured with the
filaments' colours and shaded by height. The command line does not render OrcaSlicer's own thumbnails, so this is
what the phone shows before printing, and what goes into the G-code as its thumbnail (the format OrcaSlicer writes),
for the Anycubic app and the printer's screen. Needs Pillow; without it there is simply no picture.
"""

from __future__ import annotations

import base64
import io
import math

MAX_SEGMENTS = 400_000


def _colours(lines) -> list:
    for line in reversed(lines):
        if line.startswith("; filament_colour = "):
            out = []
            for c in line.split("=", 1)[1].strip().split(";"):
                c = c.strip().lstrip("#")
                try:
                    out.append(tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)))
                except ValueError:
                    out.append((242, 117, 78))
            return out
    return [(242, 117, 78)]


def _segments(lines):
    """[(tool, z, x0, y0, x1, y1)], keeping every n-th move when there are very many."""
    x = y = z = 0.0
    e_abs, e_last, tool = False, 0.0, 0
    segs, step, count = [], 1, 0
    for line in lines:
        if not line or line[0] == ";":
            continue
        c = line[:3]
        if line[0] == "T" and line[1:].strip().isdigit():
            tool = int(line[1:])
            continue
        if c == "M82":
            e_abs = True
            continue
        if c == "M83":
            e_abs = False
            continue
        if line.startswith("G92"):
            for word in line.split(";")[0].split()[1:]:
                if word[0] == "E":
                    e_last = float(word[1:] or 0)
            continue
        if c not in ("G0 ", "G1 ", "G2 ", "G3 "):
            continue
        nx, ny, nz, e = x, y, z, None
        for word in line.split(";")[0].split()[1:]:
            k = word[0]
            try:
                v = float(word[1:])
            except ValueError:
                continue
            if k == "X":
                nx = v
            elif k == "Y":
                ny = v
            elif k == "Z":
                nz = v
            elif k == "E":
                e = v
        extruding = False
        if e is not None:
            if e_abs:
                extruding, e_last = e > e_last, e
            else:
                extruding = e > 0
        if extruding and (nx != x or ny != y):
            count += 1
            if count % step == 0:
                segs.append((tool, nz, x, y, nx, ny))
                if len(segs) > MAX_SEGMENTS:
                    segs = segs[::2]
                    step *= 2
        x, y, z = nx, ny, nz
    return segs


def render(lines, width: int, height: int, background=(0, 0, 0, 0)):
    """A PIL image of the model, or None when there is nothing to draw or Pillow is missing."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    segs = _segments(lines)
    if not segs:
        return None
    colours = _colours(lines)
    cos30, sin30 = math.cos(math.radians(30)), 0.5

    def project(px, py, pz):
        return (px - py) * cos30, (px + py) * sin30 - pz

    us, vs = [], []
    for _, z, x0, y0, x1, y1 in segs[:: max(1, len(segs) // 20000)]:
        for px, py in ((x0, y0), (x1, y1)):
            u, v = project(px, py, z)
            us.append(u)
            vs.append(v)
    umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
    zmax = max(s[1] for s in segs) or 1.0
    margin = 0.06
    scale = min(width * (1 - 2 * margin) / max(umax - umin, 1e-6), height * (1 - 2 * margin) / max(vmax - vmin, 1e-6))
    offx = (width - (umax - umin) * scale) / 2
    offy = (height - (vmax - vmin) * scale) / 2

    # Drawn at twice the size and scaled down, for smoother lines
    ss = 2
    img = Image.new("RGBA", (width * ss, height * ss), background)
    draw = ImageDraw.Draw(img)
    line_w = max(1, int(round(0.45 * scale * ss)))
    for tool, z, x0, y0, x1, y1 in segs:
        base = colours[tool] if tool < len(colours) else colours[0]
        shade = 0.55 + 0.45 * (z / zmax)
        # Moves facing the light (along +X) a little brighter, as a hint of the shape
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        shade *= 0.88 + 0.12 * abs(dx / length)
        col = tuple(min(255, int(c * shade)) for c in base) + (255,)
        u0, v0 = project(x0, y0, z)
        u1, v1 = project(x1, y1, z)
        draw.line((((u0 - umin) * scale + offx) * ss, ((v0 - vmin) * scale + offy) * ss,
                   ((u1 - umin) * scale + offx) * ss, ((v1 - vmin) * scale + offy) * ss), fill=col, width=line_w)
    return img.resize((width, height), Image.LANCZOS)


def png_bytes(image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def thumbnail_block(png: bytes, width: int, height: int) -> str:
    """The thumbnail block OrcaSlicer writes after the G-code header (GCode/Thumbnails.hpp)."""
    encoded = base64.b64encode(png).decode()
    rows = [encoded[i:i + 78] for i in range(0, len(encoded), 78)]
    return ("; THUMBNAIL_BLOCK_START\n\n;\n; thumbnail begin %dx%d %d\n" % (width, height, len(encoded)) +
            "".join(f"; {r}\n" for r in rows) + "; thumbnail end\n; THUMBNAIL_BLOCK_END\n\n")


def add_to_gcode(path: str, lines, size=(230, 110)) -> bool:
    """Inserts a thumbnail after the header when the G-code has none. Returns whether it did."""
    if any(l.startswith("; thumbnail begin") for l in lines[:400]):
        return False
    image = render(lines, *size)
    if image is None:
        return False
    block = thumbnail_block(png_bytes(image), *size)
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    marker = "; HEADER_BLOCK_END\n"
    at = text.find(marker)
    if at < 0:
        return False
    at += len(marker)
    if text[at:at + 1] == "\n":
        at += 1
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text[:at] + block + text[at:])
    return True
