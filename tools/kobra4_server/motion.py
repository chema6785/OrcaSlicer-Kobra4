"""The speed a Klipper printer really reaches on each move, which is lower than the G-code's F on short moves and
corners: junction speed from square corner velocity, look-ahead so it can always stop in time, and trapezoid (or
triangle) speed profiles with Klipper's minimum cruise ratio.

The approach (junction velocity, backward and forward look-ahead passes, trapezoid / triangle blocks) follows
pyGCodeDecode, rewritten here for the standard library and for Klipper's junction and cruise rules.

pyGCodeDecode — https://github.com/FAST-LB/pyGCodeDecode
MIT License, Copyright (c) 2024 FAST-LB at KIT

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""
import math

SQRT2_1 = math.sqrt(2.0) - 1.0


class Moves:
    """Moves as parallel lists (fast in pure Python). A move with d == 0 is a stop: the head halts there (extrude-only,
    Z-only, dwell), as Klipper does between a kinematic and a non-kinematic move."""

    __slots__ = ("d", "ux", "uy", "v", "a", "scv", "mcr")

    def __init__(self):
        self.d, self.ux, self.uy, self.v, self.a, self.scv, self.mcr = [], [], [], [], [], [], []

    def add(self, dx: float, dy: float, v: float, a: float, scv: float, mcr: float):
        d = math.hypot(dx, dy)
        self.d.append(d)
        self.ux.append(dx / d if d else 0.0)
        self.uy.append(dy / d if d else 0.0)
        self.v.append(v)
        self.a.append(a)
        self.scv.append(scv)
        self.mcr.append(mcr)

    def stop(self):
        self.add(0.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    def __len__(self):
        return len(self.d)


def plan(m: Moves, speeds=None):
    """Squared start, peak and end speed of every move (mm²/s²). `speeds` replaces the target speeds."""
    d, ux, uy, a, scv, mcr = m.d, m.ux, m.uy, m.a, m.scv, m.mcr
    v = speeds if speeds is not None else m.v
    n = len(d)
    junction = [0.0] * n  # the most each move can start with, from the corner with the previous move
    for i in range(1, n):
        if not d[i] or not d[i - 1] or not v[i]:
            continue
        cos_t = -(ux[i - 1] * ux[i] + uy[i - 1] * uy[i])
        if cos_t > 0.999999:
            continue  # turning back: it has to stop
        cos_t = max(cos_t, -0.999999)
        sin_h = math.sqrt(0.5 * (1.0 - cos_t))
        r_jd = sin_h / (1.0 - sin_h)
        tan_h = sin_h / math.sqrt(0.5 * (1.0 + cos_t))
        corner = min(scv[i], scv[i - 1])
        junction[i] = min(r_jd * corner * corner * SQRT2_1,          # square corner velocity
                          0.5 * d[i] * tan_h * a[i], 0.5 * d[i - 1] * tan_h * a[i - 1],  # centripetal
                          v[i] * v[i], v[i - 1] * v[i - 1])
    start = [0.0] * n
    end = [0.0] * n
    nxt = 0.0  # backward: every move must be able to slow down to what the next one starts with
    for i in range(n - 1, -1, -1):
        end[i] = nxt
        start[i] = min(junction[i], nxt + 2.0 * a[i] * d[i])
        nxt = start[i]
    prev = 0.0  # forward: and to speed up from what the previous one ended with
    for i in range(n):
        start[i] = min(start[i], prev)
        end[i] = min(end[i], start[i] + 2.0 * a[i] * d[i])
        prev = end[i]
    peak = [0.0] * n
    for i in range(n):
        if not d[i]:
            continue
        cruise_a = a[i] * (1.0 - mcr[i])  # Klipper keeps at least mcr of the move at its peak speed
        peak[i] = max(start[i], end[i], min(v[i] * v[i], 0.5 * (start[i] + end[i]) + cruise_a * d[i]))
    return start, peak, end


def _ramp_in_band(v0_2: float, vp_2: float, acc: float, lo: float, hi: float) -> float:
    """Length of a ramp between v0 and vp (squared speeds) spent between lo and hi mm/s: v² grows by 2·a per mm."""
    if vp_2 <= v0_2 or acc <= 0:
        return 0.0
    length = (vp_2 - v0_2) / (2.0 * acc)

    def at(speed):
        return min(max((speed * speed - v0_2) / (2.0 * acc), 0.0), length)
    return at(hi) - at(lo)


def length_in_band(d: float, s2: float, p2: float, e2: float, acc: float, lo: float, hi: float) -> float:
    """Length of one planned move printed between lo and hi mm/s."""
    up = _ramp_in_band(s2, p2, acc, lo, hi)
    down = _ramp_in_band(e2, p2, acc, lo, hi)
    ramps = max(p2 - s2, 0.0) / (2.0 * acc) + max(p2 - e2, 0.0) / (2.0 * acc) if acc > 0 else 0.0
    cruise = max(d - ramps, 0.0)
    return up + down + (cruise if lo <= math.sqrt(p2) <= hi else 0.0)


def move_time(d: float, s2: float, p2: float, e2: float, acc: float) -> float:
    """Seconds for one planned move."""
    if not d:
        return 0.0
    vs, vp, ve = math.sqrt(s2), math.sqrt(p2), math.sqrt(e2)
    if vp <= 0:
        return 0.0
    ramps = (p2 - s2) / (2.0 * acc) + (p2 - e2) / (2.0 * acc)
    return (vp - vs) / acc + (vp - ve) / acc + max(d - ramps, 0.0) / vp


def length_in_bands(m: Moves, indices, plan_result, bands) -> float:
    """Total length of the given moves printed inside any of the bands (the same as length_in_band, inlined: it runs
    for every outer wall move and every speed tried)."""
    start, peak, end = plan_result
    d, a = m.d, m.a
    total = 0.0
    for i in indices:
        s2, p2, e2, acc, di = start[i], peak[i], end[i], a[i], d[i]
        if acc <= 0:
            continue
        k = 0.5 / acc
        up, down = (p2 - s2) * k, (p2 - e2) * k
        cruise = di - up - down
        vp = p2 ** 0.5
        for lo, hi in bands:
            lo2, hi2 = lo * lo, hi * hi
            if cruise > 0 and lo <= vp <= hi:
                total += cruise
            if up > 0:
                total += min(max((hi2 - s2) * k, 0.0), up) - min(max((lo2 - s2) * k, 0.0), up)
            if down > 0:
                total += min(max((hi2 - e2) * k, 0.0), down) - min(max((lo2 - e2) * k, 0.0), down)
    return total
