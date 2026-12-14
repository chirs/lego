"""Tiny LDraw toolkit: place parts, check them against Studio's catalog, render previews.

Units: LDraw LDU internally (1 stud = 20, 1 plate = 8, 1 brick = 24, -Y is up).
The placement API uses studs for x/z and plates for y, with +y up.
"""

import json
import math
import re
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image

STUDIO = Path("/Applications/Studio 2.0")
LIB = STUDIO / "ldraw"
DATA = STUDIO / "data"
STUD, PLATE, BRICK = 20, 8, 24
SEARCH = [LIB / "parts", LIB / "p", LIB / "UnOfficial/parts", LIB / "UnOfficial/p"]


# ---------------------------------------------------------------- geometry

def yaw(deg):
    r = math.radians(deg)
    c, s = round(math.cos(r), 6), round(math.sin(r), 6)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=float)


def rot_x(deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def rot_z(deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def _find(name, local):
    n = name.lower().replace("\\", "/")
    if n in local:
        return local[n]
    for d in SEARCH:
        if d.name == "p":
            low = n[3:] if n.startswith("48/") else n
            if (d / "8" / low).exists():
                return d / "8" / low
        if (d / n).exists():
            return d / n
    return None


def _read(path):
    text = path.read_text(encoding="utf-8", errors="ignore").lstrip("﻿")
    if "0 FILE " not in text:
        return text.splitlines(), {}
    files, cur, order = {}, None, []
    for line in text.splitlines():
        if line.startswith("0 FILE "):
            cur = line[7:].strip().lower()
            files[cur] = []
            order.append(cur)
        elif cur is not None:
            files[cur].append(line)
    return files[order[0]], {k: files[k] for k in order[1:]}


def _fn(part):
    return part if part.lower().endswith(".dat") else part + ".dat"


@cache
def geometry(name):
    """Flattened geometry of a part file: (tris (N,3,3), tri_colors (N,), lines (M,2,3), line_colors (M,)).

    Color 16 = inherit, 24 = edge.
    """
    path = _find(_fn(name), {})
    if path is None:
        raise FileNotFoundError(name)
    lines, local = _read(path)
    return _flatten(lines, local, str(path))


_LOCAL = {}


@cache
def _local_geometry(key, name):
    local = _LOCAL[key][1]
    return _flatten(local[name], local, key)


def _sub(name, local, key):
    n = name.lower().replace("\\", "/")
    if n in local:
        _LOCAL[key] = (None, local)
        return _local_geometry(key, n)
    return geometry(n)


def _flatten(lines, local, key):
    tris, tcol, segs, scol = [], [], [], []
    for raw in lines:
        t = raw.split()
        if not t:
            continue
        kind = t[0]
        if kind == "1" and len(t) >= 15:
            col = _color_code(t[1])
            v = np.array(t[2:14], dtype=float)
            pos, mat = v[:3], v[3:].reshape(3, 3)
            try:
                ct, cc, cs, csc = _sub(" ".join(t[14:]), local, key)
            except FileNotFoundError:
                continue
            if len(ct):
                tris.append(ct @ mat.T + pos)
                tcol.append(np.where(cc == 16, col, cc))
            if len(cs):
                segs.append(cs @ mat.T + pos)
                scol.append(np.where(csc == 16, col, csc))
        elif kind == "3" and len(t) >= 11:
            tris.append(np.array(t[2:11], dtype=float).reshape(1, 3, 3))
            tcol.append(np.array([_color_code(t[1])]))
        elif kind == "4" and len(t) >= 14:
            q = np.array(t[2:14], dtype=float).reshape(4, 3)
            tris.append(np.stack([q[[0, 1, 2]], q[[0, 2, 3]]]))
            c = _color_code(t[1])
            tcol.append(np.array([c, c]))
        elif kind == "2" and len(t) >= 8:
            segs.append(np.array(t[2:8], dtype=float).reshape(1, 2, 3))
            scol.append(np.array([_color_code(t[1])]))
    cat = lambda xs, shape: np.concatenate(xs) if xs else np.zeros(shape)
    return (cat(tris, (0, 3, 3)), cat(tcol, (0,)).astype(np.int64),
            cat(segs, (0, 2, 3)), cat(scol, (0,)).astype(np.int64))


def _color_code(s):
    return int(s, 16) if s.startswith("0x") else int(s)


@cache
def local_bbox(part):
    tris, _, segs, _ = geometry(_fn(part))
    pts = np.concatenate([tris.reshape(-1, 3), segs.reshape(-1, 3)])
    return pts.min(0), pts.max(0)


def describe(part, mat=None):
    """Footprint in studs and height in plates, for exploring a part's origin convention."""
    lo, hi = local_bbox(_fn(part))
    if mat is not None:
        lo, hi = _rot_bbox(lo, hi, mat)
    return {"x": (lo[0] / STUD, hi[0] / STUD), "z": (lo[2] / STUD, hi[2] / STUD),
            "y_up": (-hi[1] / PLATE, -lo[1] / PLATE), "title": title(part)}


def _rot_bbox(lo, hi, mat, pos=np.zeros(3)):
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    w = corners @ mat.T + pos
    return w.min(0), w.max(0)


def title(part):
    p = _find(_fn(part), {})
    if p is None:
        return None
    for line in p.read_text(encoding="utf-8", errors="ignore").lstrip("\ufeff").splitlines():
        if line.startswith("0 ") and not line.startswith("0 FILE"):
            return line[2:].strip()
    return None


# ---------------------------------------------------------------- catalog

@cache
def colors():
    """LDraw code -> (rgb tuple, is_transparent)."""
    out = {}
    for line in (LIB / "LDConfig.ldr").read_text(errors="ignore").splitlines():
        m = re.search(r"CODE\s+(\d+)\s+VALUE\s+#([0-9A-Fa-f]{6})", line)
        if m:
            rgb = tuple(int(m.group(2)[i:i + 2], 16) for i in (0, 2, 4))
            out[int(m.group(1))] = (rgb, "ALPHA" in line)
    return out


@cache
def _bl_maps():
    part_map, color_map = {}, {}
    for line in (DATA / "StudioPartDefinition2.txt").read_text(errors="ignore").splitlines()[1:]:
        f = line.split("\t")
        if len(f) > 4 and f[2] and f[4]:
            part_map.setdefault(f[4].lower(), f[2])
    for line in (DATA / "StudioColorDefinition.txt").read_text(errors="ignore").splitlines()[1:]:
        f = line.split("\t")
        if len(f) > 2 and f[1] and f[2]:
            color_map.setdefault(int(f[2]), f[1])
    elements = {(e["blItemNo"], e["blColorCode"]) for e in json.loads((DATA / "elementInfoList.json").read_text())}
    return part_map, color_map, elements


def element_status(part, color):
    """'ok' if LEGO produced this part in this color, 'no' if not, 'unknown' if it can't be mapped."""
    part_map, color_map, elements = _bl_maps()
    bl_part = part_map.get(part.lower() + ".dat")
    bl_color = color_map.get(color)
    if not bl_part or not bl_color:
        return "unknown"
    return "ok" if (bl_part, bl_color) in elements else "no"


def colors_for(part):
    """LDraw color codes LEGO produced this part in."""
    part_map, color_map, elements = _bl_maps()
    bl_part = part_map.get(part.lower() + ".dat")
    known = colors()
    inv = {}
    for ld, bl in sorted(color_map.items()):
        if ld in known:
            inv.setdefault(bl, ld)
    return sorted(inv[c] for p, c in elements if p == bl_part and c in inv)


def color_name(code):
    for line in (LIB / "LDConfig.ldr").read_text(errors="ignore").splitlines():
        m = re.match(r"0 !COLOUR\s+(\S+)\s+CODE\s+(\d+)\s", line)
        if m and int(m.group(2)) == code:
            return m.group(1)
    return str(code)


# ---------------------------------------------------------------- model

def load(path):
    """Read an .ldr/.mpd file into a Model, flattening submodels. Section = top-level submodel name."""
    main, local = _read(Path(path))
    m = Model(Path(path).stem)

    def walk(lines, pos, mat, color, section):
        for raw in lines:
            t = raw.split()
            if len(t) < 15 or t[0] != "1":
                continue
            c = _color_code(t[1])
            c = color if c == 16 else c
            v = np.array(t[2:14], dtype=float)
            p, mm = pos + mat @ v[:3], mat @ v[3:].reshape(3, 3)
            name = " ".join(t[14:]).lower().replace("\\", "/")
            if name in local:
                walk(local[name], p, mm, c, section or name)
            else:
                m.section = section or "main"
                m.raw(re.sub(r"\.dat$", "", name), c, p, mm)

    walk(main, np.zeros(3), np.eye(3), 16, None)
    return m


class Model:
    def __init__(self, title):
        self.title = title
        self.items = []  # dicts: part, color, pos (LDU), mat, section
        self.section = "main"

    def step(self, name):
        self.section = name

    def raw(self, part, color, pos, mat=None):
        mat = np.eye(3) if mat is None else np.asarray(mat, dtype=float)
        self.items.append({"part": part, "color": color, "pos": np.asarray(pos, dtype=float),
                           "mat": mat, "section": self.section})

    def at(self, part, color, x, z, y=0.0, rot=0, mat=None):
        """Part origin at (x, z) studs, y plates up."""
        m = yaw(rot) if mat is None else np.asarray(mat, dtype=float) @ yaw(rot)
        self.raw(part, color, (x * STUD, -y * PLATE, z * STUD), m)

    def put(self, part, color, x, z, y=0.0, rot=0, mat=None):
        """Part's bounding box min corner at (x, z) studs, its bottom at y plates up."""
        m = yaw(rot) if mat is None else np.asarray(mat, dtype=float) @ yaw(rot)
        lo, hi = _rot_bbox(*local_bbox(_fn(part)), m)
        pos = np.array([x * STUD - lo[0], -y * PLATE - hi[1], z * STUD - lo[2]])
        self.raw(part, color, pos, m)

    def count(self):
        return len(self.items)

    def by_section(self):
        return Counter(i["section"] for i in self.items)

    def write(self, path):
        out = [f"0 {self.title}", f"0 Name: {Path(path).name}", "0 Author: ", ""]
        section = None
        for it in self.items:
            if it["section"] != section:
                if section is not None:
                    out.append("0 STEP")
                section = it["section"]
                out.append(f"0 // {section}")
            p, m = it["pos"], it["mat"]
            nums = " ".join(_fmt(v) for v in [*p, *m.flatten()])
            out.append(f"1 {it['color']} {nums} {it['part']}.dat")
        out.append("0 STEP")
        Path(path).write_text("\n".join(out) + "\n")

    # ------------------------------------------------------------ checks

    def check(self):
        """Problems as strings: missing parts, unknown colors, part/color combos LEGO never made."""
        issues = []
        known = colors()
        for part, color in sorted({(i["part"], i["color"]) for i in self.items}):
            if _find(_fn(part), {}) is None:
                issues.append(f"missing part {part}")
                continue
            if color not in known:
                issues.append(f"unknown color {color} on {part}")
            st = element_status(part, color)
            if st == "no":
                issues.append(f"{part} not produced in color {color} (made in {colors_for(part)})")
            elif st == "unknown":
                issues.append(f"{part} in {color}: availability unknown")
        return issues

    def world_bboxes(self):
        out = []
        for it in self.items:
            lo, hi = _rot_bbox(*local_bbox(_fn(it["part"])), it["mat"], it["pos"])
            out.append((lo, hi))
        return out

    def overlaps(self, ignore=("3811",)):
        """Pairs of parts whose bodies (studs excluded, 2 LDU slack) intersect. Rough: boxes only."""
        boxes = self.world_bboxes()
        found = []
        for i in range(len(boxes)):
            if self.items[i]["part"] in ignore:
                continue
            lo1, hi1 = boxes[i][0] + [2, 6, 2], boxes[i][1] - 2
            for j in range(i + 1, len(boxes)):
                if self.items[j]["part"] in ignore:
                    continue
                lo2, hi2 = boxes[j][0] + [2, 6, 2], boxes[j][1] - 2
                if np.all(lo1 < hi2) and np.all(lo2 < hi1):
                    found.append((i, j))
        return found

    # ------------------------------------------------------------ render

    def render(self, path, yaw_deg=-35, pitch_deg=28, size=900, sections=None):
        render(self.items if sections is None else [i for i in self.items if i["section"] in sections],
               path, yaw_deg, pitch_deg, size)


def _fmt(v):
    v = round(float(v), 4)
    if v == 0:
        v = 0.0
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return s if s != "-0" else "0"


# ---------------------------------------------------------------- renderer

def _instance_geometry(items):
    tris, tcol, segs = [], [], []
    for it in items:
        t, c, s, _ = geometry(_fn(it["part"]))
        tris.append(t @ it["mat"].T + it["pos"])
        tcol.append(np.where((c == 16) | (c == 24), it["color"], c))
        segs.append(s @ it["mat"].T + it["pos"])
    return np.concatenate(tris), np.concatenate(tcol), np.concatenate(segs)


def render(items, path, yaw_deg=-35, pitch_deg=28, size=900, ss=2):
    """Orthographic z-buffered render to PNG. yaw 0 = looking at the model's front (-Z side)."""
    tris, tcol, segs = _instance_geometry(items)
    R = rot_x(pitch_deg) @ yaw(yaw_deg)
    P = tris @ R.T
    S = segs @ R.T
    W = size * ss
    allp = P.reshape(-1, 3)
    lo, hi = allp.min(0), allp.max(0)
    scale = (W * 0.92) / max(hi[0] - lo[0], hi[1] - lo[1])
    off = np.array([W / 2 - (lo[0] + hi[0]) / 2 * scale, W / 2 - (lo[1] + hi[1]) / 2 * scale])

    def to_px(a):
        out = a.copy()
        out[..., 0] = a[..., 0] * scale + off[0]
        out[..., 1] = a[..., 1] * scale + off[1]
        return out

    P, S = to_px(P), to_px(S)

    # shading
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    light = np.array([-0.4, -0.75, -0.5])
    light /= np.linalg.norm(light)
    shade = 0.62 + 0.38 * np.abs(n @ light)
    pal = colors()
    base = np.array([pal.get(int(c), ((200, 0, 200), False))[0] for c in tcol], dtype=float)
    trans = np.array([pal.get(int(c), ((0, 0, 0), False))[1] for c in tcol])
    rgb = np.clip(base * shade[:, None], 0, 255)

    bg = np.array([238, 242, 247], dtype=float)
    img = np.tile(bg, (W, W, 1))
    zbuf = np.full((W, W), np.inf)
    _raster(P[~trans], rgb[~trans], img, zbuf)

    # edges, depth-tested against opaque surfaces
    if len(S):
        _lines(S, img, zbuf, scale)

    # front-most transparent layer, blended
    if trans.any():
        timg = np.zeros_like(img)
        tz = np.full((W, W), np.inf)
        _raster(P[trans], rgb[trans], timg, tz)
        m = tz < zbuf
        img[m] = img[m] * 0.45 + timg[m] * 0.55

    out = Image.fromarray(img.astype(np.uint8)).resize((size, size), Image.LANCZOS)
    out.save(path)


def _raster(P, rgb, img, zbuf, chunk=4_000_000):
    W = img.shape[0]
    x0 = np.clip(np.floor(P[:, :, 0].min(1)), 0, W - 1).astype(np.int64)
    x1 = np.clip(np.ceil(P[:, :, 0].max(1)), 0, W - 1).astype(np.int64)
    y0 = np.clip(np.floor(P[:, :, 1].min(1)), 0, W - 1).astype(np.int64)
    y1 = np.clip(np.ceil(P[:, :, 1].max(1)), 0, W - 1).astype(np.int64)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    area = w * h
    order = np.arange(len(P))
    start = 0
    while start < len(order):
        csum = np.cumsum(area[start:])
        end = start + max(1, int(np.searchsorted(csum, chunk)))
        idx = order[start:end]
        _raster_batch(P[idx], rgb[idx], x0[idx], y0[idx], w[idx], area[idx], img, zbuf)
        start = end


def _raster_batch(P, rgb, x0, y0, w, area, img, zbuf):
    W = img.shape[0]
    tri = np.repeat(np.arange(len(P)), area)
    first = np.repeat(np.cumsum(area) - area, area)
    k = np.arange(len(tri)) - first
    px = x0[tri] + k % w[tri] + 0.5
    py = y0[tri] + k // w[tri] + 0.5
    a, b, c = P[tri, 0], P[tri, 1], P[tri, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(den) > 1e-9
    den = np.where(ok, den, 1)
    l1 = ((b[:, 1] - c[:, 1]) * (px - c[:, 0]) + (c[:, 0] - b[:, 0]) * (py - c[:, 1])) / den
    l2 = ((c[:, 1] - a[:, 1]) * (px - c[:, 0]) + (a[:, 0] - c[:, 0]) * (py - c[:, 1])) / den
    l3 = 1 - l1 - l2
    eps = -1e-4
    inside = ok & (l1 >= eps) & (l2 >= eps) & (l3 >= eps)
    z = l1 * a[:, 2] + l2 * b[:, 2] + l3 * c[:, 2]
    ix = (px[inside] - 0.5).astype(np.int64)
    iy = (py[inside] - 0.5).astype(np.int64)
    z = z[inside]
    t = tri[inside]
    pid = iy * W + ix
    o = np.lexsort((z, pid))
    pid, z, t = pid[o], z[o], t[o]
    firsts = np.ones(len(pid), bool)
    firsts[1:] = pid[1:] != pid[:-1]
    pid, z, t = pid[firsts], z[firsts], t[firsts]
    flat_z = zbuf.reshape(-1)
    flat_img = img.reshape(-1, 3)
    win = z < flat_z[pid]
    flat_z[pid[win]] = z[win]
    flat_img[pid[win]] = rgb[t[win]]


def _lines(S, img, zbuf, scale):
    W = img.shape[0]
    length = np.linalg.norm(S[:, 1, :2] - S[:, 0, :2], axis=1)
    n = np.maximum(2, np.ceil(length).astype(np.int64) + 1)
    seg = np.repeat(np.arange(len(S)), n)
    first = np.repeat(np.cumsum(n) - n, n)
    t = (np.arange(len(seg)) - first) / (n[seg] - 1)
    p = S[seg, 0] + (S[seg, 1] - S[seg, 0]) * t[:, None]
    ix, iy = p[:, 0].astype(np.int64), p[:, 1].astype(np.int64)
    ok = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < W)
    ix, iy, z = ix[ok], iy[ok], p[ok, 2]
    vis = z <= zbuf[iy, ix] + 1.5
    img[iy[vis], ix[vis]] *= 0.55


def part_sheet(parts, path, color=15):
    """Render a row of single parts, for learning what they look like."""
    m = Model("sheet")
    x = 0
    for p in parts:
        lo, hi = local_bbox(_fn(p))
        m.put(p, color, x, 0)
        x += (hi[0] - lo[0]) / STUD + 2
    m.render(path)
