#!/usr/bin/env python3
"""Check that every citation in the map still points at the code it names. Exit 1 if one does not.

    python -I docs/map/_tools/cites.py [--fix]

A citation is a path from the repository root, a line, and a piece of that line:
    `src/libslic3r/Print.cpp:3445` (`void Print::process`)
It holds when the cited line contains the text. Upstream merges move lines, so --fix rewrites the line number to the
nearest line that contains the text; a citation whose text is gone is reported either way and needs a person.
Backticked paths under a top-level folder of the repository must exist too. Standard library only.
"""
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

MAP = Path(__file__).resolve().parent.parent
REPO = MAP.parent.parent
CITE = re.compile(r"`([^`:]+):(\d+)` \(`([^`]+)`\)")
TOP = "src|tools|tests|resources|docs|scripts|localization|deps|deps_src|cmake|sandboxes|\\.github|\\.claude"
PATH = re.compile(rf"`((?:{TOP})/[^`{{}}<>*]+?)(?::\d+)?`")
_files = {}


def lines_of(path):
    if path not in _files:
        file = REPO / path
        _files[path] = file.read_text(encoding="utf-8", errors="replace").splitlines() if file.is_file() else None
    return _files[path]


def main():
    fix = "--fix" in sys.argv[1:]
    cites, moved, broken = 0, 0, []
    for card in sorted(MAP.rglob("*.md")):
        rel = card.relative_to(MAP)
        if rel.parts[0] in ("_templates", "_meta"):
            continue
        with card.open(encoding="utf-8", newline="") as f:
            text = f.read()

        def check(m):
            nonlocal cites, moved
            cites += 1
            path, line, needle = m.group(1), int(m.group(2)), m.group(3)
            lines = lines_of(path)
            if lines is None:
                broken.append(f"{rel}: no such file {path}")
                return m.group(0)
            if 0 < line <= len(lines) and needle in lines[line - 1]:
                return m.group(0)
            found = [n for n, l in enumerate(lines, 1) if needle in l]
            if not found:
                broken.append(f"{rel}: {path} no longer has `{needle}`")
                return m.group(0)
            now = min(found, key=lambda n: abs(n - line))
            moved += 1
            if not fix:
                broken.append(f"{rel}: {path}:{line} `{needle}` is now at line {now}")
            return f"`{path}:{now}` (`{needle}`)"

        new = CITE.sub(check, text)
        for m in PATH.finditer(text):
            if not (REPO / m.group(1)).exists():
                broken.append(f"{rel}: no such path {m.group(1)}")
        if fix and new != text:
            with card.open("w", encoding="utf-8", newline="") as f:
                f.write(new)
    for b in broken:
        print(b)
    print(f"{cites} citations checked, {moved} moved{' (fixed)' if fix and moved else ''}, {len(broken)} broken")
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()
