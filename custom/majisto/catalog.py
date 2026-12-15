"""Part vocabulary from the repo's sets: writes parts.md and out/parts_<category>.png sheets.

Sources: ../../sets/drawn/*.io and the PRECEDENTS from ../../sets/omr (the OMR copy wins when a set is
in both; run ../../sets/fetch.py omr first).
Hand-written notes come from part_notes.txt ("id | note" per line).
"""

import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import ldr

HERE = Path(__file__).parent
REPO = HERE.parent.parent
OUT = HERE / "out"
NOTES = HERE / "part_notes.txt"
FIG_BODY = {"3626", "973", "3815", "3816", "3817", "3818", "3819", "3820", "970", "3626b", "3626c",
            "3626bp01", "3626cp01", "973c01", "970c00"}
PRECEDENTS = ["6043-1", "6049-1", "6054-1", "6059-1", "6061-1", "6062-1", "6066-1", "6067-1", "6071-1",
              "6073-1", "6074-1"]


def text_of(path):
    if path.suffix == ".io":
        z = zipfile.ZipFile(path)
        try:
            data = z.read("model.ldr")
        except RuntimeError:
            data = z.read("model.ldr", pwd=b"soho0909")
        return data.decode("utf-8", "ignore").lstrip("﻿")
    return path.read_text(encoding="utf-8", errors="ignore").lstrip("﻿")


def count_parts(text):
    files, order, cur = {"": []}, [""], ""
    for line in text.splitlines():
        if line.startswith("0 FILE "):
            cur = line[7:].strip().lower()
            files[cur] = []
            order.append(cur)
        else:
            files[cur].append(line)
    root = order[1] if len(order) > 1 and not any(l.startswith("1 ") for l in files[""]) else ""
    out = Counter()

    def is_geometry(name):
        return any(l[:1] in ("3", "4") for l in files[name])

    def walk(name, color):
        hose = False
        for l in files[name]:
            t = l.split()
            if len(t) < 15 or t[0] != "1":
                continue
            c = color if t[1] == "16" else int(t[1]) if t[1].isdigit() else color
            sub = " ".join(t[14:]).lower().replace("\\", "/")
            if sub in files and not is_geometry(sub):
                walk(sub, c)
                continue
            part = re.sub(r"\.dat$", "", sub)
            if sub in files or ldr._find(part + ".dat", {}) is None:
                continue                                   # custom geometry, primitives
            if "segment" in (ldr.title(part) or "").lower():
                hose = True
                continue
            if "/p/" in str(ldr._find(part + ".dat", {})):
                continue                                   # primitive
            out[(canonical(part), c)] += 1
        if hose:
            out[("hose", color)] += 1

    walk(root, 16)
    return out


def _target(part):
    """Follow '~Moved to' and '=' alias files to the part they stand for."""
    for _ in range(3):
        t = ldr.title(part) or ""
        m = re.match(r"~Moved to (\S+)", t)
        if m:
            part = m.group(1).lower()
            continue
        if t.startswith("="):
            refs = [l.split() for l in ldr._find(part + ".dat", {}).read_text(errors="ignore").splitlines()
                    if l.startswith("1 ")]
            if len(refs) == 1:
                part = re.sub(r"\.dat$", "", " ".join(refs[0][14:]).lower())
                continue
        break
    return part


_BY_TITLE = {}


def canonical(part):
    """One id per design: resolve aliases, then merge ids whose names are identical."""
    part = _target(part)
    key = re.sub(r"\s+", " ", (ldr.title(part) or part).lstrip("~=_")).lower()
    return _BY_TITLE.setdefault(key, part)


def sources():
    pre = [REPO / "sets" / "omr" / f"{s}.mpd" for s in PRECEDENTS]
    have = {p.name.split("-")[0] for p in pre}
    sets = [p for p in sorted((REPO / "sets" / "drawn").glob("*.io")) if p.name.split("_")[0] not in have]
    return sets + pre


def category(part, title):
    t = (title or "").lstrip("~=_")
    if part in FIG_BODY or re.match(r"Minifig (Head|Torso|Hips|Leg|Arm|Hand)", t):
        return "minifig figure"
    for key, cat in [("Minifig", "minifig accessory"), ("Animal", "animal"), ("Plant", "plant"),
                     ("Slope", "slope"), ("Wedge", "wedge"), ("Arch", "arch"), ("Panel", "panel"),
                     ("Tile", "tile"), ("Plate", "plate"), ("Baseplate", "baseplate"), ("Bracket", "bracket"),
                     ("Hinge", "hinge"), ("Technic", "technic"), ("Brick", "brick"), ("Cone", "round"),
                     ("Dish", "round"), ("Cylinder", "round"), ("Bar", "bar & clip"), ("Antenna", "bar & clip"),
                     ("Window", "window & door"), ("Door", "window & door"), ("Glass", "window & door"),
                     ("Fence", "window & door"), ("Ladder", "window & door"), ("Wheel", "wheel"),
                     ("Tyre", "wheel"), ("Rock", "rock"), ("Flag", "flag")]:
        if t.startswith(key):
            return cat
    return "other"


def dims(part):
    lo, hi = ldr.local_bbox(part + ".dat")
    w, d, h = (hi[0] - lo[0]) / 20, (hi[2] - lo[2]) / 20, (hi[1] - lo[1]) / 8
    stud_top = lo[1] < -2  # geometry above the origin, e.g. studs on top
    body_up = hi[1] <= 0.5  # nothing below the origin: origin sits at the bottom
    origin = "bottom" if body_up else "top"
    return f"{round(w, 1):g}x{round(d, 1):g}", round(h - (0.5 if stud_top else 0), 1), origin


def notes():
    out = {}
    if NOTES.exists():
        for line in NOTES.read_text().splitlines():
            if "|" in line and not line.startswith("#"):
                k, v = line.split("|", 1)
                out[k.strip()] = v.strip()
    return out


def main():
    total, per_set, colors = Counter(), defaultdict(Counter), defaultdict(Counter)
    srcs = sources()
    for p in srcs:
        label = p.stem.split("_")[0]
        for (part, c), n in count_parts(text_of(p)).items():
            total[part] += n
            per_set[part][label] += n
            colors[part][c] += n
    note = notes()

    rows = defaultdict(list)
    figs = 0
    for part, n in total.most_common():
        if part == "hose":
            rows["other"].append((part, "Flexible hose", n, per_set[part], colors[part], "-", "-", "-"))
            continue
        title = (ldr.title(part) or "?").lstrip("~=_")
        cat = category(part, title)
        if cat == "minifig figure":
            if "Torso" in title or part.startswith("973"):
                figs += n
            continue
        size, height, origin = dims(part)
        rows[cat].append((part, title, n, per_set[part], colors[part], size, height, origin))

    order = sorted(rows, key=lambda c: -sum(r[2] for r in rows[c]))
    md = ["# Part vocabulary", "",
          f"Counted from {len(srcs)} models: the `.io` sets in `sets/drawn/` and the LDraw precedents in "
          "`sets/omr/` (a set in both counts once). Generated by `catalog.py`; notes come from "
          "`part_notes.txt`. Sheets: `out/parts_<category>.png`.", "",
          f"{sum(total.values())} parts, {len(total)} designs. Minifigure bodies are left out "
          f"({figs} figures); their accessories are listed.", "",
          "Size is the footprint in studs (width x depth) and height in plates, studs excluded. "
          "Origin is where the LDraw origin sits: `top` for most bricks and plates.", ""]
    for cat in order:
        md += [f"## {cat}", "", "| part | name | n | sets | colors | size | h | origin | note |",
               "|---|---|---|---|---|---|---|---|---|"]
        for part, title, n, sets, cols, size, height, origin in rows[cat]:
            top_cols = ", ".join(f"{ldr.color_name(c)} {k}" for c, k in cols.most_common(3))
            top_sets = ", ".join(f"{s} {k}" for s, k in sets.most_common(3))
            md.append(f"| {part} | {title} | {n} | {len(sets)}: {top_sets} | {top_cols} | {size} | {height} "
                      f"| {origin} | {note.get(part, '')} |")
        md.append("")
    (HERE / "parts.md").write_text("\n".join(md))
    print(f"{len(srcs)} sources, {sum(total.values())} parts, {len(total)} designs -> parts.md")

    if "--sheets" in sys.argv:
        OUT.mkdir(exist_ok=True)
        for cat in order:
            sheet(cat, [r[0] for r in rows[cat] if r[0] != "hose"])


def sheet(cat, parts, cell=170, cols=8):
    if not parts:
        return
    tiles = []
    for part in parts:
        m = ldr.Model(part)
        m.put(part, 71, 0, 0)
        tmp = OUT / "_cell.png"
        m.render(tmp, yaw_deg=-35, pitch_deg=28, size=cell)
        tiles.append((part, Image.open(tmp).copy()))
    rows = (len(tiles) + cols - 1) // cols
    img = Image.new("RGB", (cols * cell, rows * (cell + 16)), (238, 242, 247))
    d = ImageDraw.Draw(img)
    for i, (part, t) in enumerate(tiles):
        x, y = (i % cols) * cell, (i // cols) * (cell + 16)
        img.paste(t, (x, y))
        d.text((x + 4, y + cell), part, fill=(20, 20, 20))
    name = re.sub(r"[^a-z]+", "_", cat)
    img.save(OUT / f"parts_{name}.png")
    (OUT / "_cell.png").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
