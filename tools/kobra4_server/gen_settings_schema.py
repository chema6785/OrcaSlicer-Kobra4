#!/usr/bin/env python3
"""Generates settings_schema.json: OrcaSlicer's print (process) and filament settings, laid out in the same pages and
groups as OrcaSlicer's own tabs, with their names, help texts and choices in Spanish, for the phone page.

Everything comes from the fork's sources, so it follows OrcaSlicer when the fork is updated:
- src/slic3r/GUI/Tab.cpp: TabPrint::build() and TabFilament::build() give the pages, groups and options in order.
- src/libslic3r/PrintConfig.cpp: each option's type, label, tooltip, unit, limits and enum choices.
- localization/i18n/es/OrcaSlicer_es.po: the Spanish translation of those texts.

    python gen_settings_schema.py [repo root] [output]
"""

from __future__ import annotations

import json
import os
import re
import sys

STRING = r'"((?:[^"\\]|\\.)*)"'


def unescape(text: str) -> str:
    return (text.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\"))


def read_po(path: str) -> dict:
    """msgid -> msgstr (plain entries, no plurals or contexts)."""
    out, msgid, msgstr, state, ctx = {}, None, None, None, False

    def flush():
        if msgid and msgstr and not ctx:
            out.setdefault(msgid, msgstr)

    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if line.startswith("msgctxt"):
                flush()
                msgid = msgstr = None
                ctx, state = True, None
            elif line.startswith("msgid_plural"):
                state = None
            elif line.startswith("msgid "):
                if not ctx:
                    flush()
                    msgid = msgstr = None
                msgid, state = unescape(line[7:-1]), "id"
            elif line.startswith("msgstr "):
                msgstr, state = unescape(line[8:-1]), "str"
            elif line.startswith("msgstr["):
                state = None
            elif line.startswith('"') and state:
                if state == "id":
                    msgid += unescape(line[1:-1])
                else:
                    msgstr += unescape(line[1:-1])
            elif not line:
                flush()
                msgid = msgstr = None
                state, ctx = None, False
    flush()
    return out


def strip_comment(line: str) -> str:
    """The code part of a C++ line (a // outside a string literal starts a comment)."""
    in_str, i = False, 0
    while i < len(line):
        c = line[i]
        if c == "\\" and in_str:
            i += 2
            continue
        if c == '"':
            in_str = not in_str
        elif not in_str and line.startswith("//", i):
            return line[:i]
        i += 1
    return line


def parse_layout(tab_cpp: str, function: str) -> list:
    """[{"name": page, "groups": [{"name": group, "keys": [...]}]}] from a Tab*::build() function."""
    text = open(tab_cpp, encoding="utf-8").read()
    start = text.index(f"void {function}()")
    end = text.index("\n}\n", start)
    pages = []
    for raw in text[start:end].splitlines():
        line = strip_comment(raw)
        m = re.search(r'add_options_page\(L\(' + STRING, line)
        if m:
            pages.append({"name": unescape(m.group(1)), "groups": []})
            continue
        m = re.search(r'new_optgroup\(L\(' + STRING, line)
        if m and pages:
            pages[-1]["groups"].append({"name": unescape(m.group(1)), "keys": []})
            continue
        for key in re.findall(r'(?:append_single_option_line|get_option)\("([a-z0-9_]+)"', line):
            if pages and pages[-1]["groups"] and key not in pages[-1]["groups"][-1]["keys"]:
                pages[-1]["groups"][-1]["keys"].append(key)
    for page in pages:
        page["groups"] = [g for g in page["groups"] if g["keys"]]
    return [p for p in pages if p["groups"]]


def l_strings(expr: str) -> str:
    """The text of an L("...") / _L("...") expression, joining adjacent literals."""
    m = re.search(r'_?L\(\s*((?:' + STRING + r'\s*)+)\)', expr, re.S)
    if not m:
        m2 = re.match(r'\s*((?:' + STRING + r'\s*)+)', expr, re.S)
        if not m2:
            return ""
        return "".join(unescape(s) for s in re.findall(STRING, m2.group(1)))
    return "".join(unescape(s) for s in re.findall(STRING, m.group(1)))


def parse_definitions(print_config_cpp: str) -> dict:
    text = open(print_config_cpp, encoding="utf-8").read()
    defs = {}
    starts = [m for m in re.finditer(r'def = this->add(?:_nullable)?\("([a-z0-9_]+)",\s*(co[A-Za-z]+)\)', text)]
    for i, m in enumerate(starts):
        body = text[m.end(): starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        body = "\n".join(strip_comment(l) for l in body.splitlines())
        d = {"type": m.group(2)}

        def field(name):
            f = re.search(r'def->' + name + r'\s*=\s*(.*?);\s*\n', body, re.S)
            return f.group(1) if f else None

        for name in ("label", "full_label", "category", "tooltip", "sidetext"):
            value = field(name)
            if value:
                text_value = l_strings(value)
                if text_value:
                    d[name] = text_value
        for name in ("min", "max"):
            value = field(name)
            if value:
                try:
                    d[name] = float(value.strip().rstrip("f"))
                except ValueError:
                    pass
        mode = field("mode")
        if mode:
            d["mode"] = mode.strip()
        gui = field("gui_type")
        if gui:
            d["gui_type"] = gui.strip()
        if "def->multiline = true" in body or re.search(r"def->height\s*=", body):
            d["multiline"] = True
        values = re.findall(r'def->enum_values\.(?:push|emplace)_back\(' + STRING + r'\)', body)
        labels = [l_strings(x) for x in re.findall(r'def->enum_labels\.(?:push|emplace)_back\((.*?)\);', body)]
        block = re.search(r'def->enum_values\s*=\s*\{(.*?)\};', body, re.S)
        if block:
            values = [unescape(s) for s in re.findall(STRING, block.group(1))]
        block = re.search(r'def->enum_labels\s*=\s*\{(.*?)\};', body, re.S)
        if block:
            labels = [l_strings(x) for x in re.findall(r'_?L\((?:' + STRING + r'\s*)+\)', block.group(1))] or \
                     [l_strings("L(" + x + ")") for x in re.findall(r'_?L\(([^)]*)\)', block.group(1))]
        if values:
            d["enum"] = [[v, labels[j] if j < len(labels) and labels[j] else v] for j, v in enumerate(values)]
        defs.setdefault(m.group(1), d)
    return defs


def build(root: str) -> dict:
    po = read_po(os.path.join(root, "localization", "i18n", "es", "OrcaSlicer_es.po"))
    tr = lambda s: po.get(s, s) if s else s  # noqa: E731
    defs = parse_definitions(os.path.join(root, "src", "libslic3r", "PrintConfig.cpp"))
    tab = os.path.join(root, "src", "slic3r", "GUI", "Tab.cpp")
    tabs = {"process": parse_layout(tab, "TabPrint::build"), "filament": parse_layout(tab, "TabFilament::build")}
    options, pages = {}, []
    for kind, layout in tabs.items():
        for page in layout:
            if kind == "filament" and page["name"] in ("Dependencies", "Notes"):
                continue
            groups = []
            for group in page["groups"]:
                keys = [k for k in group["keys"] if k in defs and defs[k].get("mode") != "comDevelop"]
                if not keys:
                    continue
                groups.append({"name": tr(group["name"]), "keys": keys})
                for k in keys:
                    d = defs[k]
                    opt = {"kind": kind, "type": d["type"], "label": tr(d.get("label") or d.get("full_label") or k)}
                    for name in ("tooltip", "sidetext"):
                        if d.get(name):
                            opt[name] = tr(d[name])
                    for name in ("min", "max", "multiline", "gui_type"):
                        if name in d:
                            opt[name] = d[name]
                    if d.get("mode") == "comAdvanced":
                        opt["advanced"] = True
                    if d.get("enum"):
                        opt["enum"] = [[v, tr(l)] for v, l in d["enum"]]
                    options[k] = opt
            if groups:
                name = tr(page["name"])
                pages.append({"kind": kind, "name": name if kind == "process" else f"Filamento: {name}",
                              "groups": groups})
    # Limits of every option (also printer ones), so values the command line would refuse can be left out
    ranges = {k: [d.get("min"), d.get("max")] for k, d in defs.items() if "min" in d or "max" in d}
    return {"pages": pages, "options": options, "ranges": ranges}


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "..")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "settings_schema.json")
    schema = build(root)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(schema, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(schema['options'])} ajustes en {len(schema['pages'])} páginas -> {out}")


if __name__ == "__main__":
    main()
