"""Spools added to Spoolman from the RFID tag of an Anycubic spool, read by the Android app (AceTag.java).

The tag gives the material, colour, temperatures, diameter and weight. Spoolman gets the vendor "Anycubic", a filament
of that material and colour (reused when one is already there) and a spool marked with the tag's id, so the same tag
held again finds its spool instead of adding a second one. The id goes in the spool's comment ("NFC <uid>"), which
every Spoolman has, and also in an extra field "nfc" when Spoolman lets it be made.
"""

from __future__ import annotations

import colorsys
import json
import re

import homeassist

VENDOR = "Anycubic"
EXTRA_KEY = "nfc"
DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "PA": 1.14, "PC": 1.20}

# Anycubic's own colour names, by the exact colour its tags carry (the colour tables of store.anycubic.com for PLA
# Basic, PLA Basic special colours, PLA+ and PETG, read 2026-12-09). A colour not here gets colour_name.
ANYCUBIC_COLOURS = {
    "212721": "Black", "EFF0F1": "White", "FFFFFF": "White", "B1B3B3": "Grey", "97999B": "Grey",
    "7E868A": "Dark Grey", "75787B": "Texture Grey", "8A8D8F": "Texture Silver", "CE3845": "Red", "C8102E": "Red",
    "E10600": "Bright Red", "F3E500": "Yellow", "FFC196": "Peach Pink", "FF7F32": "Orange", "FF8DA1": "Pink",
    "FB637E": "Pink", "CF4F80": "Magenta", "6A6DCD": "Purple", "5B618F": "Interstellar Violet", "23A3C7": "Cyan",
    "009CBD": "Tropical Turquoise", "003594": "Blue", "0084D4": "Lake Blue", "89A84F": "Spring Leaf",
    "009639": "Green", "75CB5D": "Green Flash", "43523B": "Forest Green", "78D64B": "Lime Green", "D4B996": "Beige",
    "927968": "Brown", "A9754F": "Peanut Brown", "F9DFB9": "Cream",
}

# Hue (degrees) where each colour name starts, for a filament's name
HUES = [(0, "Rojo"), (15, "Naranja"), (45, "Amarillo"), (70, "Verde"), (170, "Azul claro"), (200, "Azul"),
        (255, "Morado"), (310, "Rosa"), (345, "Rojo")]


def tag_of(body: dict) -> dict:
    """The tag the app sent, checked: {"uid", "sku", "material", "color", "nozzle", "bed", "diameter", "weight"}."""
    uid = re.sub(r"[^0-9A-F]", "", str(body.get("uid") or "").upper())
    material = re.sub(r"[^\w+\- ]", "", str(body.get("material") or "")).strip()[:16]
    if not uid or not material:
        raise ValueError("La etiqueta no trae el material o su número")
    colour = homeassist._hex(body.get("color")) or "#FFFFFF"

    def pair(key):
        try:
            low, high = (int(x) for x in (body.get(key) or [0, 0])[:2])
            return [low, high] if 0 < low <= high <= 500 else None
        except (TypeError, ValueError):
            return None

    try:
        diameter = float(body.get("diameter") or 1.75)
    except (TypeError, ValueError):
        diameter = 1.75
    try:
        weight = int(body.get("weight") or 1000)
    except (TypeError, ValueError):
        weight = 1000
    sku = re.sub(r"[^\w\-]", "", str(body.get("sku") or ""))[:24]
    return {"uid": uid, "sku": sku, "material": material, "color": colour, "nozzle": pair("nozzle"), "bed": pair("bed"),
            "diameter": diameter if 1.0 <= diameter <= 3.0 else 1.75, "weight": weight if 0 < weight <= 5000 else 1000}


def official_name(colour: str) -> str:
    """Anycubic's name for a tag's colour, or "" when it is not one of theirs."""
    return ANYCUBIC_COLOURS.get(str(colour or "").lstrip("#").upper(), "")


def filament_name(material: str, colour: str) -> str:
    return f"{material} {official_name(colour) or colour_name(colour)}"


def colour_name(colour: str) -> str:
    """A Spanish name for a #RRGGBB colour, by hue, lightness and saturation."""
    r, g, b = (c / 255 for c in homeassist._rgb(colour))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    if sat < 0.15 or light < 0.08 or light > 0.94:
        return "Negro" if light < 0.2 else "Blanco" if light > 0.85 else "Gris"
    name = [n for start, n in HUES if hue * 360 >= start][-1]
    if name == "Naranja" and light < 0.35:
        return "Marrón"
    return name


def marker(uid: str) -> str:
    return f"NFC {uid}"


def spool_with_tag(spools: list, uid: str):
    """The Spoolman spool (raw) that already carries this tag, or None."""
    for s in spools or []:
        extra = (s.get("extra") or {}).get(EXTRA_KEY)
        try:
            extra = json.loads(extra) if isinstance(extra, str) else extra
        except ValueError:
            pass
        if extra == uid or marker(uid) in str(s.get("comment") or ""):
            return s
    return None


def matching_filament(filaments: list, tag: dict):
    """An Anycubic filament of the same material and colour already in Spoolman, or None. A colour of Anycubic's
    list must be the very same (two of their oranges are different filaments); another one, just close."""
    exact = bool(official_name(tag["color"]))
    for f in filaments or []:
        vendor = ((f.get("vendor") or {}).get("name") or "").strip().lower()
        if vendor != VENDOR.lower() or str(f.get("material") or "").strip().upper() != tag["material"].upper():
            continue
        if homeassist._hex(f.get("color_hex")) == tag["color"] if exact else \
                homeassist.colour_distance(f.get("color_hex"), tag["color"]) < homeassist.SAME_COLOUR / 2:
            return f
    return None


def filament_body(tag: dict, vendor_id: int) -> dict:
    body = {"name": filament_name(tag["material"], tag["color"]), "vendor_id": vendor_id,
            "material": tag["material"], "color_hex": tag["color"].lstrip("#"),
            "density": DENSITY.get(homeassist.material_key(tag["material"]), 1.24),
            "diameter": tag["diameter"], "weight": tag["weight"]}
    if tag.get("sku"):
        body["article_number"] = tag["sku"]
    if tag["nozzle"]:
        body["settings_extruder_temp"] = sum(tag["nozzle"]) // 2
    if tag["bed"]:
        body["settings_bed_temp"] = sum(tag["bed"]) // 2
    return body


def spool_body(tag: dict, filament_id: int, left, extra_field: bool) -> dict:
    body = {"filament_id": filament_id, "initial_weight": tag["weight"], "comment": marker(tag["uid"])}
    if left is not None:
        body["remaining_weight"] = max(0.0, min(float(left), float(tag["weight"])))
    if extra_field:
        body["extra"] = {EXTRA_KEY: json.dumps(tag["uid"])}  # Spoolman keeps extra values as JSON text
    return body


def add(spoolman, body: dict) -> dict:
    """Adds the spool of the tag in `body` to Spoolman, or finds it when the tag was added before.
    spoolman(method, path, body=None) is HomeAssistant.spoolman. body may carry "left" (grams left; empty: full).
    Returns {"spool": spool_view, "created": bool}."""
    tag = tag_of(body)
    found = spool_with_tag(spoolman("GET", "/spool?allow_archived=true"), tag["uid"])
    if found:
        return {"spool": homeassist.spool_view(found), "created": False}

    vendors = spoolman("GET", "/vendor") or []
    vendor = next((v for v in vendors if str(v.get("name") or "").strip().lower() == VENDOR.lower()), None)
    vendor = vendor or spoolman("POST", "/vendor", {"name": VENDOR})
    filament = matching_filament(spoolman("GET", "/filament") or [], tag)
    filament = filament or spoolman("POST", "/filament", filament_body(tag, int(vendor["id"])))

    extra_field = False
    try:
        fields = spoolman("GET", "/field/spool") or []
        extra_field = any(f.get("key") == EXTRA_KEY for f in fields)
        if not extra_field:
            spoolman("POST", f"/field/spool/{EXTRA_KEY}", {"name": "Etiqueta NFC", "field_type": "text"})
            extra_field = True
    except homeassist.HAError:
        pass  # an older Spoolman: the comment is enough
    left = body.get("left")
    try:
        left = float(str(left).replace(",", ".")) if left not in (None, "") else None
    except ValueError:
        raise ValueError("Escribe los gramos que le quedan, por ejemplo 1000")
    spool = spoolman("POST", "/spool", spool_body(tag, int(filament["id"]), left, extra_field))
    return {"spool": homeassist.spool_view(spool), "created": True}


def rename_filaments(spoolman) -> int:
    """Gives Anycubic's own names to the filaments added from tags before they were known ("PLA Naranja" becomes
    "PLA Orange"): only the ones still named as this module named them, never one the user renamed."""
    done = 0
    for f in spoolman("GET", "/filament") or []:
        vendor = ((f.get("vendor") or {}).get("name") or "").strip().lower()
        material, colour = str(f.get("material") or "").strip(), homeassist._hex(f.get("color_hex"))
        if vendor != VENDOR.lower() or not material or not official_name(colour):
            continue
        if str(f.get("name") or "").strip() == f"{material} {colour_name(colour)}":
            spoolman("PATCH", f"/filament/{int(f['id'])}", {"name": filament_name(material, colour)})
            done += 1
    return done
