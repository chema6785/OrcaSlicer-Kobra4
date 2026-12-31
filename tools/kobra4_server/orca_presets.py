"""Spoolman ↔ OrcaSlicer filament presets, for the Orca plugin (orca_plugin/kobra4_review_any.py).

- `filament_entries`: the Spoolman filaments that have spools in stock, with what an Orca filament preset needs
  (material, colour, temperatures, cost per kg, density, diameter) and the calibration saved for the printer. The
  plugin turns each into a preset of a local bundle ("Spoolman · Anycubic PLA Black") inheriting the Kobra 4 system
  preset of its material.
- Calibration (flow ratio, pressure advance, max volumetric speed) lives in the filament's extra field "orca" in
  Spoolman, one section per Orca printer preset plus "*" for every printer: {"<printer>": {key: value}, "*": {...}}.
"""
from __future__ import annotations

import json

import homeassist

EXTRA_KEY = "orca"
CAL_KEYS = ("filament_flow_ratio", "pressure_advance", "enable_pressure_advance", "filament_max_volumetric_speed")

# Materials with an Anycubic preset for the Kobra 4 (resources/profiles/Anycubic/filament)
ANYCUBIC_BASES = {"ABS", "ASA", "PETG", "PETG-CF", "PLA", "PLA-CF", "PVA", "TPU"}


def keeps_profile_temps(vendor: str, material: str) -> bool:
    """An Anycubic spool uses the temperatures of its Kobra 4 preset: the ones in Spoolman are the middle of the range
    in the RFID tag (nfc_spools: PLA 190-230 -> 210), not the printer's (220)."""
    words = str(material or "PLA").upper().split()
    return str(vendor or "").strip().lower().startswith("anycubic") and bool(words) \
        and words[0].rstrip("+") in ANYCUBIC_BASES


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def read_calibration(filament: dict) -> dict:
    """The filament's "orca" extra field as {printer: {key: value}} ({} when missing or not JSON)."""
    raw = (filament.get("extra") or {}).get(EXTRA_KEY)
    for _ in range(2):  # Spoolman keeps a text field as JSON text, so the dict comes encoded twice
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                return {}
    return {str(k): {kk: str(vv) for kk, vv in v.items() if kk in CAL_KEYS}
            for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def calibration_for(calibration: dict, printer: str) -> dict:
    """The values for `printer`: its own section over the "*" one."""
    return {**calibration.get("*", {}), **calibration.get(printer or "", {})}


def with_calibration(filament: dict, printer: str, values: dict) -> str:
    """The new "orca" extra value (as Spoolman wants it: JSON text of the text) with `values` saved for `printer`."""
    calibration = read_calibration(filament)
    section = calibration.setdefault(printer or "*", {})
    section.update({k: str(v) for k, v in values.items() if k in CAL_KEYS and str(v).strip() != ""})
    return json.dumps(json.dumps(calibration, ensure_ascii=False, sort_keys=True))


def filament_entries(spools: list, prices: dict = None, printer: str = "") -> list:
    """One entry per Spoolman filament with spools in stock, fullest stock first."""
    out = {}
    for spool in spools or []:
        if spool.get("archived"):
            continue
        filament = spool.get("filament") or {}
        if not filament.get("id"):
            continue
        view = homeassist.spool_view(spool)
        entry = out.get(filament["id"])
        if entry is None:
            vendor = (filament.get("vendor") or {}).get("name") or ""
            weight, price = _number(filament.get("weight")), _number(filament.get("price"))
            material = str(filament.get("material") or "PLA")
            cost = round(price / weight * 1000, 2) if price and weight else \
                (prices or {}).get(material.upper()) or (prices or {}).get(homeassist.material_key(material))
            own = keeps_profile_temps(vendor, material)  # None: the preset keeps the ones it inherits
            entry = out[filament["id"]] = {
                "filament_id": int(filament["id"]), "vendor": vendor, "name": str(filament.get("name") or ""),
                "material": material, "color": view["color"], "spools": [], "grams": 0,
                "nozzle": None if own else _number(filament.get("settings_extruder_temp")),
                "bed": None if own else _number(filament.get("settings_bed_temp")), "cost_kg": cost,
                "density": _number(filament.get("density")), "diameter": _number(filament.get("diameter")),
                "calibration": calibration_for(read_calibration(filament), printer)}
        entry["spools"].append(view["id"])
        entry["grams"] += view["left"]
    return sorted(out.values(), key=lambda e: -e["grams"])


def ensure_field(spoolman) -> bool:
    """Makes the filament extra field "orca" in Spoolman when missing; False when this Spoolman cannot."""
    try:
        fields = spoolman("GET", "/field/filament") or []
        if not any(f.get("key") == EXTRA_KEY for f in fields):
            spoolman("POST", f"/field/filament/{EXTRA_KEY}", {"name": "Ajustes de Orca", "field_type": "text"})
        return True
    except homeassist.HAError:
        return False
