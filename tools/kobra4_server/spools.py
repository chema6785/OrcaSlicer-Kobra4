"""Filament left on each ACE spool.

The user says how many grams a spool had when it was loaded; every print afterwards takes its grams off. The cloud's
print history has the grams each filament of a job used (`slice_result`, scaled by the millimetres the printer really
used), but not which ACE slot fed it. So the prints this server or the app send note their filament → slot mapping
(`remember`); for prints sent from elsewhere (Slicer Next, the printer's screen) the slot is the loaded one with the
same material and the closest colour.

With Spoolman (Home Assistant add-on), each slot can be linked to a Spoolman spool (`link`): the grams of that slot
are then queued in `pending` and sent to Spoolman (`flush`, `PUT /spool/{id}/use`), retried while it is unreachable.
Without Spoolman, the grams typed in the page are used as before."""

import json
import os
import threading
import time

import library

KEEP_SEEN = 300
MAP_AGE = 3 * 86400  # s a remembered mapping is valid for (a job is matched by its G-code name)


def _hex_rgb(colour: str) -> list:
    text = (colour or "").lstrip("#")
    try:
        return [int(text[i:i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return [0, 0, 0]


def _parsed(project: dict, key: str) -> dict:
    value = project.get(key)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def per_filament(project: dict) -> list:
    """Grams really used by each filament (index = paint index) of a finished or stopped job, or []."""
    sliced = _parsed(project, "slice_result").get("filament used [g]")
    sliced = [library._float(g) for g in sliced] if isinstance(sliced, list) else []
    usage = library.project_usage(project)
    if not usage or not sliced or sum(sliced) <= 0:
        return []
    total = sum(u["grams"] for u in usage["usage"])
    return [g * total / sum(sliced) for g in sliced]


def gcode_grams(path: str) -> list:
    """Grams of each filament (paint index) of a sliced G-code, from Orca's `; filament used [g]` line."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("; filament used [g] = "):
                    return [library._float(g) for g in line.split("=", 1)[1].split(",")]
    except OSError:
        pass
    return []


def name_of(gcode_name: str) -> str:
    name = os.path.basename(str(gcode_name or ""))
    return name[:-6] if name.lower().endswith(".gcode") else name


class Spools:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.Lock()

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("slots", {})
                data.setdefault("seen", [])
                data.setdefault("maps", {})
                data.setdefault("spoolman", {})
                data.setdefault("pending", [])
                return data
        except (OSError, ValueError):
            pass
        return {"slots": {}, "seen": [], "maps": {}, "spoolman": {}, "pending": []}

    def _save(self, data: dict):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(self.path + ".tmp", self.path)

    def set(self, slot: int, grams) -> dict:
        """A spool of `grams` loaded in `slot` (1-8) now; 0 or empty forgets it."""
        if not 1 <= int(slot) <= 16:
            raise ValueError("Ranura no válida")
        try:
            grams = float(str(grams or 0).replace(",", "."))
        except ValueError:
            raise ValueError("Escribe los gramos de la bobina, por ejemplo 1000")
        if not 0 <= grams <= 10000:
            raise ValueError("Entre 0 y 10000 g")
        with self.lock:
            data = self._load()
            if grams:
                data["slots"][str(int(slot))] = {"grams": grams, "used": 0.0, "set": int(time.time())}
            else:
                data["slots"].pop(str(int(slot)), None)
            self._save(data)
        return self.remaining()

    def link(self, slot: int, spool_id) -> dict:
        """The Spoolman spool loaded in `slot` (1-16) from now on; 0 or empty unlinks it."""
        if not 1 <= int(slot) <= 16:
            raise ValueError("Ranura no válida")
        spool_id = int(spool_id or 0)
        with self.lock:
            data = self._load()
            if spool_id:
                for k, v in list(data["spoolman"].items()):  # a spool is only in one slot
                    if v.get("id") == spool_id:
                        data["spoolman"].pop(k)
                data["spoolman"][str(int(slot))] = {"id": spool_id, "set": int(time.time())}
            else:
                data["spoolman"].pop(str(int(slot)), None)
            self._save(data)
        return self.links()

    def links(self) -> dict:
        """{slot (text): Spoolman spool id}."""
        return {k: v["id"] for k, v in self._load()["spoolman"].items()}

    def pending(self) -> list:
        return list(self._load()["pending"])

    def ace_seen(self) -> dict:
        """What each ACE slot held at the last look (ace_watch.slot_states), {} before the first."""
        return dict(self._load().get("ace", {}))

    def set_ace_seen(self, states: dict):
        with self.lock:
            data = self._load()
            data["ace"] = states
            self._save(data)

    def flush(self, use) -> int:
        """Sends the queued grams: use(spool id, grams) for each (raising when Spoolman is unreachable). How many
        were sent; the others stay queued."""
        items = self.pending()
        done = []
        for item in items:
            try:
                use(int(item["spool"]), float(item["grams"]))
            except Exception:
                break  # keep the order; try again later
            done.append(item)
        if done:
            with self.lock:
                data = self._load()
                for item in done:
                    if item in data["pending"]:
                        data["pending"].remove(item)
                self._save(data)
        return len(done)

    def remaining(self) -> dict:
        """{slot (1-based, as text): grams left (never below 0)}."""
        data = self._load()
        return {k: round(max(0.0, v["grams"] - v.get("used", 0.0))) for k, v in data["slots"].items()}

    def state(self) -> dict:
        data = self._load()
        return {"left": self.remaining(), "slots": data["slots"]}

    def remember(self, gcode_name: str, mapping: list):
        """The filament → slot mapping of a print being sent (mapping: dicts with paint_index and ams_index 0-based)."""
        name = name_of(gcode_name)
        if not name or not mapping:
            return
        now = int(time.time())
        with self.lock:
            data = self._load()
            data["maps"][name] = {"t": now, "map": {str(int(m["paint_index"])): int(m["ams_index"]) + 1 for m in mapping}}
            data["maps"] = {k: v for k, v in data["maps"].items() if now - v.get("t", 0) < MAP_AGE}
            self._save(data)

    def remember_many(self, items: list):
        """Mappings of prints the app sent with the PC off: [{"name", "t", "map": {paint_index: slot}}]."""
        with self.lock:
            data = self._load()
            for item in items if isinstance(items, list) else []:
                name = name_of(item.get("name"))
                if name and isinstance(item.get("map"), dict):
                    data["maps"][name] = {"t": int(item.get("t") or time.time()),
                                          "map": {str(int(k)): int(v) for k, v in item["map"].items()}}
            self._save(data)

    def account(self, projects, ace_slots=None) -> bool:
        """Takes the grams of the finished or stopped jobs in `projects` (the cloud history, newest first) off the
        spools. `ace_slots`: a callable giving the printer's slots ([{"slot", "loaded", "type", "color"}]), only asked
        when a job has no remembered mapping. True when something changed."""
        changed = False
        with self.lock:
            data = self._load()
            if not data["slots"] and not data["spoolman"]:
                return False
            since = min(v.get("set", 0) for v in list(data["slots"].values()) + list(data["spoolman"].values()))
            seen = set(data["seen"])
            slots_now = None
            for project in projects if isinstance(projects, list) else []:
                if not isinstance(project, dict) or project.get("id") is None:
                    continue
                pid = str(project["id"])
                status = int(library._float(project.get("print_status")))
                if pid in seen or status in (0, 1, 4, 5, 6):  # already counted, or still running
                    continue
                seen.add(pid)
                data["seen"].append(pid)
                changed = True
                when = int(library._float(project.get("end_time")) or library._float(project.get("create_time")))
                if when < since:
                    continue
                grams = per_filament(project)
                if not grams:
                    continue
                remembered = data["maps"].get(name_of(project.get("gcode_name")), {}).get("map") or {}
                param = _parsed(project, "slice_param")
                types = [t.strip() for t in str(param.get("filament_type") or "").split(";")]
                colours = param.get("extruder_colour") if isinstance(param.get("extruder_colour"), list) else []
                for i, g in enumerate(grams):
                    if g <= 0:
                        continue
                    slot = remembered.get(str(i))
                    if slot is None:
                        if slots_now is None:
                            try:
                                slots_now = ace_slots() if ace_slots else []
                            except Exception:
                                slots_now = []
                        slot = self._guess(types[i] if i < len(types) else "", colours[i] if i < len(colours) else None,
                                           slots_now)
                    entry = data["slots"].get(str(slot)) if slot else None
                    if entry and when >= entry.get("set", 0):
                        entry["used"] = round(entry.get("used", 0.0) + g, 2)
                    linked = data["spoolman"].get(str(slot)) if slot else None
                    if linked and when >= linked.get("set", 0):
                        data["pending"].append({"spool": linked["id"], "grams": round(g, 2), "job": pid})
            data["seen"] = data["seen"][-KEEP_SEEN:]
            if changed:
                self._save(data)
        return changed

    @staticmethod
    def _guess(material: str, colour, slots: list):
        """The loaded slot with the same material and the closest colour (a print sent from somewhere else)."""
        material = (material or "").upper().split(" ")[0]
        rgb = [int(c) for c in colour[:3]] if isinstance(colour, list) and len(colour) >= 3 else None
        same = [s for s in slots if s.get("loaded") and str(s.get("type") or "").upper().split(" ")[0] == material]
        if not same:
            return None
        if rgb is None or len(same) == 1:
            return same[0]["slot"]
        return min(same, key=lambda s: sum((a - b) ** 2 for a, b in zip(_hex_rgb(s.get("color")), rgb)))["slot"]

    @staticmethod
    def need(grams: list, mapping: list) -> dict:
        """{slot (text): grams a print takes from it} (grams per paint index; mapping as in remember)."""
        need = {}
        for m in mapping or []:
            i = int(m["paint_index"])
            if i < len(grams) and grams[i] > 0:
                slot = str(int(m["ams_index"]) + 1)
                need[slot] = need.get(slot, 0.0) + grams[i]
        return need

    def shortage(self, grams: list, mapping: list, left: dict = None, spare=None) -> tuple:
        """(problems, notes) for a print. problems: the slots that do not have enough left (it cannot finish);
        notes: slots that run out but have a spare of the same material and colour (on the shelf or in another
        slot) to swap in. left: {slot: grams} (default: the typed grams); spare(slot) → [(text, grams)]."""
        left = self.remaining() if left is None else left
        need = self.need(grams, mapping)
        problems, notes = [], []
        for s in sorted(need):
            if s not in left or need[s] <= left[s]:
                continue
            text = f"la ranura {s} necesita ~{need[s]:.0f} g y le quedan ~{left[s]} g"
            extra = spare(s) if spare else []
            if extra and left[s] + sum(g for _, g in extra) >= need[s]:
                notes.append(text + "; ten a mano " + ", ".join(f"{t} (~{g:.0f} g)" for t, g in extra[:2]) +
                             " para cambiarla cuando se acabe")
            elif extra:
                problems.append(text + f" (ni con {', '.join(t for t, _ in extra[:2])} llega)")
            else:
                problems.append(text)
        return problems, notes
