"""Failure ("spaghetti") watch on the camera photos, standard library only.

The hidden Edge that takes the photos also sends a small grey copy of the frame (GRID_W x GRID_H, 0-255, computed by
the camera page's canvas: Python has no JPEG decoder). The Kobra 4 camera sees the bed from the side, top left of the
picture, travelling left-right. Each frame is cropped to that region, normalised (mean 0, deviation 1: the lights and
the exposure change), lined up with each of the print's last HISTORY normal frames (shifted until they match
best: the bed and the head move) and cut into blocks of BLOCK x BLOCK cells:

- lasting change: the most changed block against the recent frame that looks most like this one (the bed stops in
  very different places: against a single frame, a big pale print only carried by the bed looked like a moved piece,
  4 false warnings on 2027-01-01), compared with what this print usually shows. A tangle of filament, a piece
  knocked over or moved, or a blob on the nozzle changes one area and stays changed;
- chaotic blob: the block with the finest texture (mean gradient: spaghetti is a tangle of thin edges) grows well
  above this print's usual level.

One odd frame is not enough: a suspicion needs SUSPECT_STREAK (or CHANGE_STREAK) frames in a row (the head passing or a light switched
on does not last) and nothing is judged before WARMUP frames. Thresholds follow the print's own history (median), so
a busy-looking model is not a failure. It is a heuristic, not a trained model: it misses slow failures, and a hand in
the printer can look like one."""

import base64
import json
import os
import time

GRID_W, GRID_H = 64, 36
REGION = (0.0, 0.22, 0.8, 0.72)  # x0, y0, x1, y1 (fractions of the picture): the bed and the print
# Left of this line (from the region's top to its bottom, fractions of the picture) is the room, not the bed: the camera
# climbs with the head, and with a tall piece the table and whoever walks by come into view (false warning, 2026-12-31).
ROOM_TOP, ROOM_BOTTOM = 0.33, 0.22
BLOCK = 4             # cells per block side (a block is ~80 px of the 1280 x 720 photo)
WARMUP = 4            # frames of a print before judging
HISTORY = 6           # compared with this many recent normal frames (more, and a lost piece looks like the empty bed)
SUSPECT_STREAK = 2    # suspicious frames in a row to warn
CHANGE_STREAK = 3     # the same when it is only a change, without the texture of a tangle
CHANGE_K, CHANGE_MIN = 2.2, 1.3   # lasting change: most changed block above CHANGE_K x usual and CHANGE_MIN
TEX_K, TEX_MIN = 1.5, 0.35        # chaotic blob: finest block above TEX_K x usual and usual + TEX_MIN
MAX_SHIFT_X, MAX_SHIFT_Y = 12, 2  # cells; the bed travels left-right in the picture


def parse_gray(text) -> list:
    """"64x36:<base64 of w*h bytes>" (from the camera page) → rows of 0-255, or []."""
    try:
        text = text.decode("ascii") if isinstance(text, bytes) else str(text)
        size, _, data = text.strip().partition(":")
        w, h = (int(x) for x in size.lower().split("x"))
        raw = base64.b64decode(data, validate=True)
        if not (8 <= w <= 256 and 8 <= h <= 256) or len(raw) != w * h:
            return []
        return [list(raw[y * w:(y + 1) * w]) for y in range(h)]
    except (ValueError, TypeError):
        return []


def format_gray(grid: list) -> str:
    h, w = len(grid), len(grid[0]) if grid else 0
    return f"{w}x{h}:" + base64.b64encode(bytes(v for row in grid for v in row)).decode("ascii")


def gray_from_jpeg(path: str, w: int = GRID_W, h: int = GRID_H) -> list:
    """The same grey grid from a JPEG on disk, with Pillow when it is installed (tests and tuning); [] without it."""
    try:
        from PIL import Image
    except ImportError:
        return []
    with Image.open(path) as img:
        small = img.convert("L").resize((w, h), Image.BILINEAR)
        data = list(small.getdata())
    return [data[y * w:(y + 1) * w] for y in range(h)]


def crop(grid: list, region=REGION) -> list:
    h, w = len(grid), len(grid[0])
    x0, y0, x1, y1 = int(region[0] * w), int(region[1] * h), max(int(region[2] * w), 1), max(int(region[3] * h), 1)
    return [row[x0:x1] for row in grid[y0:y1]]


def watched_from(h: int, w: int, region=REGION) -> list:
    """For each row of a cropped grid, its first column that is watched (see ROOM_TOP)."""
    span = region[2] - region[0]
    return [max(0, min(w, round((ROOM_TOP + (ROOM_BOTTOM - ROOM_TOP) * (y + 0.5) / h - region[0]) / span * w)))
            for y in range(h)]


def normalise(grid: list) -> list:
    values = [v for row in grid for v in row]
    mean = sum(values) / len(values)
    dev = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5 or 1.0
    return [[(v - mean) / dev for v in row] for row in grid]


def block_texture(grid: list, block: int = BLOCK, first: list = None) -> tuple:
    """(largest mean absolute gradient of a block of a normalised grid, that block's (y, x) cell).
    Slivers at the region's border (less than half a block) do not count: with a single row of gradients, the bright
    metal edge of the bed against the black plate looked like a tangle (false warning, 2026-12-31).
    first: the first watched column of each row (watched_from); None: all."""
    h, w = len(grid), len(grid[0])
    first = first or [0] * h
    best, where = 0.0, (0, 0)
    for by in range(0, h - 1, block):
        for bx in range(0, w - 1, block):
            total, n = 0.0, 0
            for y in range(by, min(by + block, h - 1)):
                row, below = grid[y], grid[y + 1]
                for x in range(max(bx, first[y]), min(bx + block, w - 1)):
                    total += abs(row[x + 1] - row[x]) + abs(below[x] - row[x])
                    n += 1
            if n * 2 >= block * block and total / n > best:
                best, where = total / n, (by, bx)
    return best, where


def aligned_change(ref: list, cur: list, block: int = BLOCK, max_x: int = MAX_SHIFT_X, max_y: int = MAX_SHIFT_Y,
                   first: list = None):
    """(mean difference, most changed block's difference, its (y, x) cell in `ref`, (dy, dx)) between two
    normalised grids, after shifting `cur` by up to max_x / max_y cells to match `ref` best (only overlaps of at
    least half the grid count). A cell (y, x) of `cur` is (y + dy, x + dx) in `ref`.
    first: as in block_texture, for the blocks; the matching uses the whole region."""
    h, w = len(ref), len(ref[0])
    first = first or [0] * h
    best = None
    for dy in range(-max_y, max_y + 1):
        for dx in range(-max_x, max_x + 1):
            y0, y1, x0, x1 = max(0, dy), min(h, h + dy), max(0, dx), min(w, w + dx)
            n = (y1 - y0) * (x1 - x0)
            if n * 2 < w * h:
                continue
            total = 0.0
            for y in range(y0, y1):
                ra, rb = ref[y], cur[y - dy]
                total += sum(abs(ra[x] - rb[x - dx]) for x in range(x0, x1))
            if best is None or total / n < best[0]:
                best = (total / n, dy, dx)
    if best is None:
        return 0.0, 0.0, (0, 0), (0, 0)
    mean, dy, dx = best
    y0, y1, x0, x1 = max(0, dy), min(h, h + dy), max(0, dx), min(w, w + dx)
    worst, where = 0.0, (0, 0)
    for by in range(y0, y1, block):
        for bx in range(x0, x1, block):
            # the bed moved by (dy, dx) but the printer around it did not: a cell counts as changed only if it
            # matches neither the moved nor the unmoved reference
            cells = [min(abs(ref[y][x] - cur[y - dy][x - dx]), abs(ref[y][x] - cur[y][x]))
                     for y in range(by, min(by + block, y1)) for x in range(max(bx, first[y]), min(bx + block, x1))]
            if len(cells) * 2 >= block * block and sum(cells) / len(cells) > worst:
                worst, where = sum(cells) / len(cells), (by, bx)
    return mean, worst, where, (dy, dx)


def _median(values: list) -> float:
    s = sorted(values)
    return s[len(s) // 2] if s else 0.0


class Watcher:
    """The state of one print. add() each frame; reset() when another print starts."""

    def __init__(self, sensitivity: float = 1.0, region=REGION):
        self.sensitivity = max(0.3, min(3.0, float(sensitivity or 1.0)))
        self.region = region
        self.reset("")

    def reset(self, job_id: str):
        self.job_id = job_id
        self.frames = []    # normal frames (normalised), newest last
        self.changes, self.textures = [], []
        self.streak = 0
        self.spot = None    # where on the bed (cells of the reference) the last suspicious frame changed
        self.relax = 1.0    # raised each time the user says "Ignorar"
        self.warned = False

    def ignore(self):
        self.relax *= 1.5
        self.streak = 0
        self.warned = False

    def add(self, grid: list) -> dict:
        """{"score", "diff", "change", "texture", "reasons": [..], "suspect": bool}; suspect once per run of
        suspicious frames."""
        frame = normalise(crop(grid, self.region))
        first = watched_from(len(frame), len(frame[0]), self.region)
        tex, tex_at = block_texture(frame, first=first)
        diff = change = None
        change_at, shift = (0, 0), (0, 0)
        seen = [aligned_change(ref, frame, first=first) for ref in self.frames if len(ref) == len(frame)]
        if seen:  # a failure looks like none of them
            diff, change, change_at, shift = min(seen, key=lambda s: s[1])
        k = self.relax / self.sensitivity
        reasons, score = [], 0.0
        if len(self.frames) >= WARMUP:
            usual = _median(self.textures)
            tex_limit = max(usual * (1 + (TEX_K - 1) * k), usual + TEX_MIN * k)
            score = tex / tex_limit if tex_limit else 0
            if tex > tex_limit:
                reasons.append("maraña de hilos")
            if change is not None and len(self.changes) >= WARMUP - 1:
                change_limit = max(_median(self.changes) * (1 + (CHANGE_K - 1) * k), CHANGE_MIN * k)
                score = max(score, change / change_limit)
                if change > change_limit and "maraña de hilos" not in reasons:
                    reasons.append("pieza movida o cambio grande en la cama")
        # a failure stays where it is on the bed; the head, a reflection or the bed's edge do not
        spot = None
        if reasons:
            spot = change_at if "maraña de hilos" not in reasons else (tex_at[0] + shift[0], tex_at[1] + shift[1])
        same = self.spot is not None and spot is not None and \
            abs(spot[0] - self.spot[0]) <= BLOCK and abs(spot[1] - self.spot[1]) <= BLOCK
        self.streak = (self.streak + 1 if same else 1) if reasons else 0
        self.spot = spot
        needed = SUSPECT_STREAK if "maraña de hilos" in reasons else CHANGE_STREAK
        suspect = self.streak >= needed and not self.warned
        if suspect:
            self.warned = True
        elif not reasons:
            self.warned = False
        if not reasons:  # suspicious frames become neither the reference nor the "usual"
            self.frames = (self.frames + [frame])[-HISTORY:]
            self.textures = (self.textures + [tex])[-12:]
            if change is not None:
                self.changes = (self.changes + [change])[-12:]
        return {"score": round(score, 3), "diff": None if diff is None else round(diff, 3),
                "change": None if change is None else round(change, 3), "texture": round(tex, 3),
                "reasons": reasons, "suspect": suspect}


def log_frame(folder: str, grid: list, result: dict):
    """Keeps the grey frame and its scores next to the album's photos (to tune the thresholds with real prints)."""
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "vigilancia.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(result, t=int(time.time()), gray=format_gray(grid))) + "\n")
    except OSError:
        pass
