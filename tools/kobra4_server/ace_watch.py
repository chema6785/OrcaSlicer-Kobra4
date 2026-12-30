"""What the ACE says about the spools in it, beyond grams: humidity too high for the material loaded (dry it before
printing) and Spoolman spools linked to a slot on their own when a spool is loaded.

The ACE 2 Pro reads each spool's RFID tag and the cloud reports the slot's material and colour (not the tag's number),
so a loaded spool is matched to Spoolman by material + colour: only when exactly one spool there fits.
"""

from __future__ import annotations

import homeassist

# Material family -> (highest humidity in % that still prints well, drying temperature in °C, drying minutes).
# Humidity limits are usual values from filament makers; the temperatures are the phone page's drying presets.
DRY = {"PLA": (45, 45, 240), "PETG": (35, 55, 360), "ABS": (40, 60, 240), "ASA": (40, 60, 240),
       "TPU": (30, 50, 360), "PA": (25, 60, 480), "PC": (30, 60, 360), "PVA": (25, 45, 480)}


def unit_of(slot: int) -> int:
    """The 0-based ACE unit of a 1-based slot (4 slots per unit)."""
    return (int(slot) - 1) // 4


def humidity_warnings(status: dict, slots=None) -> list:
    """[{"unit", "humidity", "material", "limit", "temp", "minutes", "text"}] for ACE units (not drying) whose
    humidity is above the limit of a material loaded in them; `slots` limits it to those slot numbers (a print's)."""
    units = {u["index"]: u for u in status.get("ace") or []}
    out = []
    for index, unit in sorted(units.items()):
        if unit.get("humidity", -1) < 0 or unit.get("drying"):
            continue
        worst = None
        for s in status.get("slots") or []:
            if not s.get("loaded") or unit_of(s["slot"]) != index or (slots is not None and s["slot"] not in slots):
                continue
            key = homeassist.material_key(s.get("type") or "").split("-")[0]  # PETG-CF dries as PETG
            if key in DRY and unit["humidity"] > DRY[key][0] and (worst is None or DRY[key][0] < DRY[worst][0]):
                worst = key
        if worst:
            limit, temp, minutes = DRY[worst]
            out.append({"unit": index, "humidity": unit["humidity"], "material": worst, "limit": limit, "temp": temp,
                        "minutes": minutes,
                        "text": f"💧 ACE {index + 1} al {unit['humidity']} % de humedad: mucha para {worst} (más de "
                                f"{limit} %). Sécalo a {temp} °C {minutes // 60} h antes de imprimir."})
    return out


def slot_states(status: dict) -> dict:
    """{slot (text): "material #COLOUR" or ""} to notice a spool being loaded or taken out."""
    return {str(s["slot"]): f"{s.get('type') or ''} {s.get('color') or ''}" if s.get("loaded") else ""
            for s in status.get("slots") or []}


def auto_links(status: dict, seen: dict, links: dict, spools: list) -> list:
    """[(slot text, spool id or 0 or None, notice or "")] link changes for the slots that changed since `seen` (all of
    them when nothing was seen yet) or whose spool is no longer in `spools` (deleted, archived, or of another Spoolman):
    an emptied slot is unlinked; a loaded one keeps its spool if it still fits, else
    is linked to the only Spoolman spool of its material and colour that is not in another slot, else unlinked. None:
    only a notice (several spools fit)."""
    now = slot_states(status)
    known = {v["id"] for v in spools}
    changed = [s for s in status.get("slots") or [] if not seen or seen.get(str(s["slot"])) != now[str(s["slot"])] or
               links.get(str(s["slot"]), 0) not in known | {0}]
    # A loaded slot still without a spool is tried again (its spool may have been added to Spoolman since), quietly
    retry = [s for s in status.get("slots") or [] if s not in changed and s.get("loaded") and str(s["slot"]) not in links]

    def fitting(s, exclude):
        return homeassist.same_kind(spools, s.get("type") or "", s.get("color") or "", exclude) if s.get("loaded") else []

    # First free the changed slots whose spool is no longer there, so that a spool moved to another slot can follow
    taken = dict(links)
    for s in changed:
        key = str(s["slot"])
        if key in taken and not any(v["id"] == taken[key] for v in fitting(s, set())):
            taken.pop(key)
    out = [(str(s["slot"]), 0, "") for s in changed if str(s["slot"]) in links and str(s["slot"]) not in taken]
    for s in changed + retry:
        key = str(s["slot"])
        if not s.get("loaded") or key in taken:
            continue
        fits = fitting(s, {v for k, v in taken.items() if k != key})
        fits = [v for v in fits if v["left"] > 0] or fits  # a used-up spool still in Spoolman is not the one just loaded
        if len(fits) == 1:
            taken[key] = fits[0]["id"]
            out = [o for o in out if o[0] != key] + [
                (key, fits[0]["id"], f"🔗 Ranura {key}: enlazada a la bobina {fits[0]['name']} de Spoolman "
                                     f"(~{fits[0]['left']:.0f} g)")]
        elif len(fits) > 1 and s in changed:
            out.append((key, None, f"🔗 Ranura {key}: hay {len(fits)} bobinas de {s.get('type')} de ese color en "
                                   f"Spoolman; elige cuál es en la página (ACE → toca la ranura)"))
    return out
