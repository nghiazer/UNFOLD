"""Draw the unfolded pattern: work/unfold_preview.png and work/page_NN.png.

Also the single source of drawing geometry (``page_primitives``) that
``export_print.py`` reuses for the SVG and PDF, so preview and print cannot
disagree (contract section 8).

Usage: .venv/bin/python scripts/render_preview.py <name> [--which auto|unfold|pages]

Primitive dicts (page mm, y up):
  line     role cut|mountain|valley|flap|ruler|legend, a, b, width_mm, dash, preview_color, print_color
  polygon  role flap (fill), points
  text     role label_island|label_pair|label_edge|ruler|legend|page_label,
           text, x, y (baseline start), size_mm (em), rotation_deg (CCW), box (unpadded corners)
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from common import LINE_STYLES, UnfoldError, warn  # noqa: E402

PREVIEW_DPI = 150
MAX_UNFOLD_PX = 3600

PAIR_SIZES = (3.2, 2.8, 2.5)      # em size in mm; digits are ~0.73 em high => >= 1.8 mm
EDGE_SIZES = (2.4, 2.1)
ISLAND_SIZES = (10.0, 8.0, 6.5, 5.0, 4.0, 3.2)
LABEL_GAP = 0.6                   # mm between line and label box
LABEL_PAD = 0.25                  # mm clearance around every box
LINE_PAD = 0.12                   # extra clearance around drawn lines

FLAT_HINT_DASH = [1.5, 1.5]
PRINT_FLAP_FILL = "#eef3ea"

TEXT_COLORS = {
    "label_island": "#111111", "label_pair": "#111111", "label_edge": "#6a3d9a",
    "ruler": "#000000", "legend": "#000000", "page_label": "#000000",
}


# --------------------------------------------------------------------------
# Fonts / text extents
# --------------------------------------------------------------------------

def font_path() -> Path:
    import matplotlib
    return Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"


_EXT_CACHE: dict[str, tuple[float, float, float, float]] = {}
_PEN_CACHE: dict[str, list] = {}
_GLYPHS: dict[str, tuple] = {}
_FT = None


def _extents1(text: str) -> tuple[float, float, float, float]:
    """Glyph bounding box (xmin, ymin, xmax, ymax) of ``text`` at em size 1, origin = baseline start.

    Measured with FreeType (advance + kerning, no hinting); equals matplotlib's TextPath extents
    to ~1e-4 em but is far cheaper.
    """
    global _FT
    if text not in _EXT_CACHE:
        from matplotlib.ft2font import FT2Font, Kerning, LoadFlags
        if _FT is None:
            _FT = FT2Font(str(font_path()))
            _FT.set_size(100, 72)
        f = _FT
        x, prev = 0.0, None
        pens = []
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for ch in text:
            g = f.load_char(ord(ch), flags=LoadFlags.NO_HINTING)
            idx = f.get_char_index(ord(ch))
            if prev is not None:
                x += f.get_kerning(prev, idx, Kerning.UNFITTED) / 64
            pens.append((ch, x / 100.0))
            if ch != " ":
                bb = g.bbox
                x0, x1 = min(x0, x + bb[0] / 64), max(x1, x + bb[2] / 64)
                y0, y1 = min(y0, bb[1] / 64), max(y1, bb[3] / 64)
            x += g.linearHoriAdvance / 65536
            prev = idx
        if x0 > x1:
            x0 = y0 = x1 = y1 = 0.0
        _EXT_CACHE[text] = (x0 / 100.0, y0 / 100.0, x1 / 100.0, y1 / 100.0)
        _PEN_CACHE[text] = pens
    return _EXT_CACHE[text]


def _glyph(ch: str):
    """(vertices, codes) of one glyph outline at em size 1."""
    if ch not in _GLYPHS:
        from matplotlib.font_manager import FontProperties
        from matplotlib.textpath import TextPath
        tp = TextPath((0, 0), ch, size=100.0, prop=FontProperties(fname=str(font_path())))
        _GLYPHS[ch] = (np.asarray(tp.vertices) / 100.0, np.asarray(tp.codes))
    return _GLYPHS[ch]


def text_path(text: str, size: float, x: float, y: float, rot_deg: float):
    """Outline of ``text`` as a matplotlib Path in page mm (same placement as the print backends)."""
    from matplotlib.path import Path as MPath
    _extents1(text)
    verts, codes = [], []
    for ch, pen in _PEN_CACHE[text]:
        if ch == " ":
            continue
        v, c = _glyph(ch)
        if len(v):
            verts.append(v + [pen, 0.0])
            codes.append(c)
    if not verts:
        return None
    v = np.vstack(verts) * size
    t = math.radians(rot_deg)
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    return MPath(v @ R.T + [x, y], np.concatenate(codes))


def text_extents(text: str, size: float) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = _extents1(text)
    return x0 * size, y0 * size, x1 * size, y1 * size


def text_corners(text: str, size: float, x: float, y: float, rot_deg: float) -> list[list[float]]:
    x0, y0, x1, y1 = text_extents(text, size)
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    return [[x + px * c - py * s, y + px * s + py * c] for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def anchor_for_center(text: str, size: float, cx: float, cy: float, rot_deg: float) -> tuple[float, float]:
    x0, y0, x1, y1 = text_extents(text, size)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    return cx - (mx * c - my * s), cy - (mx * s + my * c)


def _text_prim(role: str, text: str, size: float, x: float, y: float, rot: float, **ids) -> dict:
    d = {"type": "text", "role": role, "text": text, "x": x, "y": y, "size_mm": size,
         "rotation_deg": rot, "box": text_corners(text, size, x, y, rot)}
    d.update({k: v for k, v in ids.items() if v is not None})
    return d


def _line_prim(role: str, a, b, style: str | None = None, **extra) -> dict:
    st = LINE_STYLES[style or role]
    d = {"type": "line", "role": role, "a": [float(a[0]), float(a[1])], "b": [float(b[0]), float(b[1])],
         "width_mm": st["width_mm"], "dash": list(st["dash"]),
         "preview_color": st["preview_color"], "print_color": st["print_color"], "style": style or role}
    d.update({k: v for k, v in extra.items() if v is not None})
    return d


# --------------------------------------------------------------------------
# Scene construction
# --------------------------------------------------------------------------

def _rot(rotation_deg: float):
    t = math.radians(rotation_deg)
    return np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])


class _Scene:
    """Collision bookkeeping for one sheet (or the unpacked canvas)."""

    def __init__(self):
        from shapely.geometry import Polygon  # noqa: F401
        self.obstacle_geoms: list = []
        self.obstacles = None
        self.placed: list = []

    def add_line(self, a, b, width):
        from shapely.geometry import LineString
        self.obstacle_geoms.append(LineString([a, b]).buffer(width / 2 + LINE_PAD, cap_style=2))

    def seal(self):
        from shapely.ops import unary_union
        from shapely.prepared import prep
        self.obstacles = unary_union(self.obstacle_geoms) if self.obstacle_geoms else None
        self.prepared = prep(self.obstacles) if self.obstacles is not None else None

    def add_box(self, poly):
        self.placed.append((poly.bounds, poly))

    def free(self, poly, region=None) -> bool:
        if region is not None and not region.contains(poly):
            return False
        if self.prepared is not None and self.prepared.intersects(poly):
            return False
        x0, y0, x1, y1 = poly.bounds
        for (a0, b0, a1, b1), q in self.placed:
            if a0 <= x1 and x0 <= a1 and b0 <= y1 and y0 <= b1 and q.intersects(poly):
                return False
        return True


def _box_poly(text, size, x, y, rot):
    from shapely.geometry import Polygon
    x0, y0, x1, y1 = text_extents(text, size)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return Polygon([(x + px * c - py * s, y + px * s + py * c)
                    for px, py in ((x0 - LABEL_PAD, y0 - LABEL_PAD), (x1 + LABEL_PAD, y0 - LABEL_PAD),
                                   (x1 + LABEL_PAD, y1 + LABEL_PAD), (x0 - LABEL_PAD, y1 + LABEL_PAD))])


def _readable_angle(ang: float) -> float:
    if ang > 90.0 + 1e-9:
        ang -= 180.0
    elif ang <= -90.0 + 1e-9:
        ang += 180.0
    return ang


def _positions(L, half, fracs):
    lo, hi = half, L - half
    if hi < lo - 1e-9:
        return []
    out, seen = [], set()
    for f in fracs:
        s = min(max(f * L, lo), hi)
        k = round(s, 1)
        if k not in seen:
            seen.add(k)
            out.append(s)
    return out


def _place_beside_edge(scene, region, text, a, b, side, sizes, fracs, offsets=(LABEL_GAP, 1.8, 3.2)):
    """Try to put ``text`` beside segment a->b on the left (side=+1) or right (side=-1).
    Returns (x, y, size, rot, poly) or None."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    L = float(np.hypot(*d))
    if L < 1e-9:
        return None
    t = d / L
    n = side * np.array([-t[1], t[0]])
    rot = _readable_angle(math.degrees(math.atan2(t[1], t[0])))
    for size in sizes:
        x0, y0, x1, y1 = text_extents(text, size)
        w, h = x1 - x0, y1 - y0
        for s in _positions(L, w / 2 + 0.7, fracs):
            for off in offsets:
                c = a + t * s + n * (off + h / 2 + LABEL_PAD)
                ax_, ay_ = anchor_for_center(text, size, c[0], c[1], rot)
                poly = _box_poly(text, size, ax_, ay_, rot)
                if scene.free(poly, region):
                    return ax_, ay_, size, rot, poly
    return None


def _place_island_label(scene, region, text):
    from shapely.geometry import Point
    from shapely.ops import polylabel
    free = region.difference(scene.obstacles) if scene.obstacles is not None else region
    pieces = [g for g in getattr(free, "geoms", [free]) if g.geom_type == "Polygon" and g.area > 1.0]
    scored = []
    for g in pieces:
        try:
            p = polylabel(g, tolerance=0.15)
        except Exception:  # noqa: BLE001
            continue
        scored.append((g.boundary.distance(p), p, g))
    scored.sort(key=lambda r: -r[0])
    for size in ISLAND_SIZES:
        for rot in (0.0, 90.0):
            for dist, pole, g in scored[:4]:
                cands = [(pole.x, pole.y)]
                if dist < size * 0.8:
                    x0, y0, x1, y1 = g.bounds
                    step = max(1.5, max(x1 - x0, y1 - y0) / 30)
                    gx, gy = np.meshgrid(np.arange(x0, x1 + step, step), np.arange(y0, y1 + step, step))
                    pts = sorted(zip(gx.ravel(), gy.ravel()), key=lambda q: (q[0] - pole.x) ** 2 + (q[1] - pole.y) ** 2)
                    cands += pts[:400]
                for cx, cy in cands:
                    ax_, ay_ = anchor_for_center(text, size, cx, cy, rot)
                    poly = _box_poly(text, size, ax_, ay_, rot)
                    if scene.free(poly, g):
                        return ax_, ay_, size, rot, poly
    return None


def _furniture(W, H, margin, page, n_pages, name, scene_texts_only=False):
    """Ruler, page label and (page 1) legend inside the 12 mm strip. Returns primitives."""
    prims: list[dict] = []
    m = margin
    yl = m + 3.2
    x0, x1 = m + 1.0, m + 51.0
    ruler = {"page": page}
    prims.append(_line_prim("ruler", (x0, yl), (x1, yl), "cut", width_mm=0.35, main=True, **ruler))
    for k in range(6):
        x = x0 + 10.0 * k
        h = 2.4 if k in (0, 5) else 1.6
        prims.append(_line_prim("ruler", (x, yl), (x, yl + h), "cut", width_mm=0.25, **ruler))
    for k in range(6):
        prims[-1 - k]["width_mm"] = 0.25
    w50 = text_extents("50 mm", 3.0)
    ax_, ay_ = anchor_for_center("50 mm", 3.0, x1 + 2.5 + (w50[2] - w50[0]) / 2, yl, 0.0)
    prims.append(_text_prim("ruler", "50 mm", 3.0, ax_, ay_, 0.0, page=page))
    ruler_end = x1 + 2.5 + (w50[2] - w50[0])

    label = f"{name} - trang {page}/{n_pages}" if name else f"trang {page}/{n_pages}"
    size = 3.0
    while size > 2.0 and (lambda e: e[2] - e[0])(text_extents(label, size)) > (W - m - ruler_end - 8) / 1.6:
        size -= 0.2
    e = text_extents(label, size)
    right = W - m - 1.0
    ax_, ay_ = anchor_for_center(label, size, right - (e[2] - e[0]) / 2, yl, 0.0)
    prims.append(_text_prim("page_label", label, size, ax_, ay_, 0.0, page=page))
    label_left = right - (e[2] - e[0])

    if page == 1:
        # print note between ruler and page label
        note = "In ở tỷ lệ 100% (Actual size), không chọn Fit to page"
        avail = label_left - ruler_end - 8
        ns = 2.6
        while ns > 1.8 and (lambda q: q[2] - q[0])(text_extents(note, ns)) > avail:
            ns -= 0.1
        if (lambda q: q[2] - q[0])(text_extents(note, ns)) > avail:
            note = "In ở 100%, không Fit to page"
        q = text_extents(note, ns)
        nx = ruler_end + 6
        ax_, ay_ = anchor_for_center(note, ns, nx + (q[2] - q[0]) / 2, yl, 0.0)
        prims.append(_text_prim("legend", note, ns, ax_, ay_, 0.0, page=page))
        # line legend
        yg = m + 9.0
        x = m + 1.0
        items = [("cut", "Đường cắt"), ("mountain", "Gập lồi (mountain)"), ("valley", "Gập lõm (valley)"),
                 ("flap", "Tai dán (cắt theo viền)")]
        for style, caption in items:
            seg = (x, yg), (x + 9.0, yg)
            if style == "flap":
                prims.append({"type": "polygon", "role": "flap", "points": [[x, yg - 1.3], [x + 9.0, yg - 1.3], [x + 7.5, yg + 1.3], [x + 1.5, yg + 1.3]],
                              "legend": True, "page": page})
                prims.append(_line_prim("legend", (x, yg - 1.3), (x + 9.0, yg - 1.3), "flap", page=page))
                prims.append(_line_prim("legend", (x + 9.0, yg - 1.3), (x + 7.5, yg + 1.3), "flap", page=page))
                prims.append(_line_prim("legend", (x + 7.5, yg + 1.3), (x + 1.5, yg + 1.3), "flap", page=page))
                prims.append(_line_prim("legend", (x + 1.5, yg + 1.3), (x, yg - 1.3), "flap", page=page))
            else:
                prims.append(_line_prim("legend", seg[0], seg[1], style, page=page))
            qq = text_extents(caption, 2.6)
            ax_, ay_ = anchor_for_center(caption, 2.6, x + 11.5 + (qq[2] - qq[0]) / 2, yg, 0.0)
            prims.append(_text_prim("legend", caption, 2.6, ax_, ay_, 0.0, page=page))
            x += 11.5 + (qq[2] - qq[0]) + 6.0
    return prims


def _build(unfold: dict, placements: list[dict], *, W: float, H: float, furniture: list[dict] | None,
           edge_labels: bool = True, page: int | None = None) -> tuple[list[dict], list[dict]]:
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    islands = {i["id"]: i for i in unfold["islands"]}
    xf = {}
    for pl in placements:
        if pl["island"] in islands:
            xf[pl["island"]] = (_rot(pl["rotation"]), np.array([pl["tx"], pl["ty"]], float))

    def at(isl, p):
        R, t = xf[isl]
        q = R @ np.asarray(p, float) + t
        return (float(q[0]), float(q[1]))

    lines: list[dict] = []
    fills: list[dict] = []
    paired = {(q["edge"], sd["island"], sd["face"]) for q in unfold["pairs"] for sd in q["sides"]}
    for e in unfold["edges"]:
        if e["kind"] == "seam":
            # a side of a 3+ face edge that no pair covers (NON_MANIFOLD_LEFTOVER) is still a cut line
            for sd in e["sides"]:
                if sd["island"] in xf and (e["id"], sd["island"], sd["face"]) not in paired:
                    lines.append(_line_prim("cut", at(sd["island"], sd["a"]), at(sd["island"], sd["b"]),
                                            island=sd["island"], edge=e["id"]))
            continue
        s = e["sides"][0] if e["sides"] else None
        if s is None or s["island"] not in xf:
            continue
        if e["kind"] == "fold" and e["visible"] and e["fold"] in ("mountain", "valley"):
            lines.append(_line_prim(e["fold"], at(s["island"], s["a"]), at(s["island"], s["b"]),
                                    island=s["island"], edge=e["id"]))
        elif e["kind"] == "boundary":
            lines.append(_line_prim("cut", at(s["island"], s["a"]), at(s["island"], s["b"]),
                                    island=s["island"], edge=e["id"]))
    for p in unfold["pairs"]:
        flap = p["flap"]
        for i, s in enumerate(p["sides"]):
            isl = s["island"]
            if isl not in xf:
                continue
            if i == flap["side"] and not flap.get("hidden"):
                q = [at(isl, c) for c in flap["polygon"]]
                fills.append({"type": "polygon", "role": "flap", "points": [list(c) for c in q],
                              "island": isl, "pair": p["id"], "edge": p["edge"]})
                if p["fold"] in ("mountain", "valley"):
                    lines.append(_line_prim(p["fold"], q[0], q[1], island=isl, edge=p["edge"], pair=p["id"]))
                else:
                    lines.append(_line_prim("flap", q[0], q[1], dash=FLAT_HINT_DASH, hint=True,
                                            island=isl, edge=p["edge"], pair=p["id"]))
                    lines[-1]["dash"] = list(FLAT_HINT_DASH)
                for k in (1, 2, 3):
                    lines.append(_line_prim("flap", q[k], q[(k + 1) % 4], island=isl, edge=p["edge"], pair=p["id"]))
            else:
                lines.append(_line_prim("cut", at(isl, s["a"]), at(isl, s["b"]),
                                        island=isl, edge=p["edge"], pair=p["id"]))

    scene = _Scene()
    furniture = furniture or []
    for ln in lines + [f for f in furniture if f["type"] == "line"]:
        scene.add_line(ln["a"], ln["b"], ln["width_mm"])
    scene.seal()
    for f in furniture:
        if f["type"] == "text":
            scene.add_box(Polygon(f["box"]).buffer(LABEL_PAD, join_style=2))

    regions = {}
    for isl in xf:
        tris = [Polygon([at(isl, p) for p in t["points"]]) for t in islands[isl]["triangles"]]
        tris = [t for t in tris if t.area > 1e-9]
        regions[isl] = unary_union(tris).buffer(0.002, join_style=2) if tris else Polygon()

    from shapely.prepared import prep
    prepared_regions = {k: prep(v) for k, v in regions.items()}
    warnings: list[dict] = []
    texts: list[dict] = []

    for isl in sorted(xf, key=lambda k: islands[k]["faces"][0] if islands[k]["faces"] else 0):
        if regions[isl].is_empty:
            continue
        res = _place_island_label(scene, regions[isl], isl)
        if res is None:
            warnings.append(warn("LABEL_OMITTED", f"Không đủ chỗ cho nhãn mảnh {isl}.", island=isl, page=page))
            continue
        x, y, size, rot, poly = res
        scene.add_box(poly)
        texts.append(_text_prim("label_island", isl, size, x, y, rot, island=isl))

    for p in unfold["pairs"]:
        for s in p["sides"]:
            isl = s["island"]
            if isl not in xf:
                continue
            a, b = at(isl, s["a"]), at(isl, s["b"])
            res = _place_beside_edge(scene, prepared_regions[isl], p["id"], a, b, +1, PAIR_SIZES,
                                     (0.5, 0.35, 0.65, 0.22, 0.78, 0.12, 0.88))
            if res is None:
                warnings.append(warn("LABEL_OMITTED", f"Không đủ chỗ cho nhãn cặp mép {p['id']} trên mảnh {isl}.",
                                     pair=p["id"], island=isl, edge=p["edge"], page=page))
                continue
            x, y, size, rot, poly = res
            scene.add_box(poly)
            texts.append(_text_prim("label_pair", p["id"], size, x, y, rot, island=isl, pair=p["id"], edge=p["edge"]))

    if edge_labels:
        for e in unfold["edges"]:
            if e["kind"] == "boundary" or not e["sides"]:
                continue
            if e["kind"] == "fold" and not (e["visible"] and e["fold"] in ("mountain", "valley")):
                continue
            done = False
            for s in e["sides"]:
                if s["island"] not in xf:
                    continue
                a, b = at(s["island"], s["a"]), at(s["island"], s["b"])
                for side in ((+1, -1) if e["kind"] == "fold" else (+1,)):
                    res = _place_beside_edge(scene, prepared_regions[s["island"]], e["id"], a, b, side, EDGE_SIZES,
                                             (0.25, 0.75, 0.5, 0.12, 0.88), offsets=(LABEL_GAP, 1.8))
                    if res:
                        x, y, size, rot, poly = res
                        scene.add_box(poly)
                        texts.append(_text_prim("label_edge", e["id"], size, x, y, rot, island=s["island"],
                                                edge=e["id"], pair=e.get("pair")))
                        done = True
                        break
                if done or e["kind"] == "fold":
                    break

    # draw order: fills, thin flap lines, folds, cuts, furniture, text
    order = {"flap": 0, "valley": 1, "mountain": 2, "cut": 3}
    lines.sort(key=lambda l: order.get(l["role"], 4))
    prims = fills + lines + furniture + texts
    return prims, warnings


def build_page(unfold: dict, layout: dict, page_number: int, name: str | None = None,
               edge_labels: bool = True) -> tuple[list[dict], list[dict]]:
    """(primitives, warnings) for one sheet."""
    paper = layout["paper"]
    W, H = float(paper["width_mm"]), float(paper["height_mm"])
    margin = float(layout.get("margin_mm", 10.0))
    n_pages = len(layout["pages"])
    pls = [p for p in layout["placements"] if p["page"] == page_number]
    furn = _furniture(W, H, margin, page_number, n_pages, name)
    return _build(unfold, pls, W=W, H=H, furniture=furn, edge_labels=edge_labels, page=page_number)


def page_primitives(unfold: dict, layout: dict, page_number: int, name: str | None = None,
                    edge_labels: bool = True) -> list[dict]:
    """Drawing primitives of one sheet in page mm, y up (see module docstring)."""
    return build_page(unfold, layout, page_number, name, edge_labels)[0]


def _island_points(isl: dict):
    pts = [p for t in isl["triangles"] for p in t["points"]]
    return pts


def unpacked_layout(unfold: dict, gap: float = 10.0) -> tuple[list[dict], float, float]:
    """Shelf-pack every island at rotation 0 on one big canvas. Returns (placements, W, H)."""
    from_flaps: dict[str, list] = {}
    for p in unfold["pairs"]:
        f = p["flap"]
        if not f.get("hidden"):
            from_flaps.setdefault(f["island"], []).extend(f["polygon"])
    boxes = {}
    for isl in unfold["islands"]:
        pts = np.array(_island_points(isl) + from_flaps.get(isl["id"], []), float)
        boxes[isl["id"]] = (pts.min(0), pts.max(0))
    sizes = {k: (v[1] - v[0]) for k, v in boxes.items()}
    total = sum((s[0] + gap) * (s[1] + gap) for s in sizes.values())
    target = max(max(s[0] for s in sizes.values()) + 2 * gap, math.sqrt(total * 1.5))
    x = y = gap
    row_h = 0.0
    out = []
    maxx = 0.0
    for isl in unfold["islands"]:
        w, h = sizes[isl["id"]]
        if x > gap and x + w + gap > target:
            x, y, row_h = gap, y + row_h + gap, 0.0
        lo = boxes[isl["id"]][0]
        out.append({"island": isl["id"], "rotation": 0.0, "tx": x - lo[0], "ty": y - lo[1]})
        x += w + gap
        maxx = max(maxx, x)
        row_h = max(row_h, h)
    return out, maxx, y + row_h + gap


# --------------------------------------------------------------------------
# PNG drawing
# --------------------------------------------------------------------------

def draw_png(prims: list[dict], path: Path, W: float, H: float, *, dpi: float = PREVIEW_DPI,
             paper: bool = True, margin: float | None = None, grid: bool = True,
             meta: dict | None = None) -> tuple[int, int]:
    import matplotlib
    import matplotlib.patches
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.collections import LineCollection, PathCollection, PolyCollection

    pt = 72.0 / 25.4
    nx, ny = max(1, round(W * dpi / 25.4)), max(1, round(H * dpi / 25.4))
    fig = Figure(figsize=(nx / dpi, ny / dpi), dpi=dpi, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, nx * 25.4 / dpi)
    ax.set_ylim(0, ny * 25.4 / dpi)
    ax.axis("off")
    grid_texts: list = []
    with matplotlib.rc_context({"lines.scale_dashes": False}):
        if grid:
            step = 20
            gl = [[(x, 0), (x, H)] for x in range(0, int(W) + 1, step)] + [[(0, y), (W, y)] for y in range(0, int(H) + 1, step)]
            ax.add_collection(LineCollection(gl, colors="#e4e4e4", linewidths=0.5, zorder=1))
            for x in range(step, int(W) + 1, step):
                grid_texts.append((str(x), 2.4, x + 0.6, 1.0, 0.0))
            for y in range(step, int(H) + 1, step):
                grid_texts.append((str(y), 2.4, 0.8, y + 0.6, 0.0))
            gp = [text_path(*t) for t in grid_texts]
            ax.add_collection(PathCollection([q for q in gp if q is not None], facecolors="#9a9a9a",
                                             edgecolors="none", zorder=2))
        if paper:
            ax.add_patch(matplotlib.patches.Rectangle((0, 0), W, H, fill=False, ec="#888888", lw=1.0, zorder=1))
        if margin is not None:
            ax.add_patch(matplotlib.patches.Rectangle((margin, margin), W - 2 * margin, H - 2 * margin, fill=False,
                                                      ec="#8fb8de", lw=0.8, ls=(0, (3, 3)), zorder=1))
            ax.plot([margin, W - margin], [margin + common.FURNITURE_MM] * 2, color="#8fb8de", lw=0.6, ls=(0, (1, 3)), zorder=1)
        polys = [p["points"] for p in prims if p["type"] == "polygon"]
        if polys:
            ax.add_collection(PolyCollection(polys, facecolors=LINE_STYLES["flap"].get("fill_color", "#d9ead3"),
                                             edgecolors="none", zorder=3))
        groups: dict[tuple, list] = {}
        for p in prims:
            if p["type"] == "line":
                key = (p["width_mm"], tuple(p["dash"]), p["preview_color"], p["role"] == "ruler")
                groups.setdefault(key, []).append([p["a"], p["b"]])
        for (w, dash, col, _), segs in groups.items():
            ls = (0, tuple(d * pt for d in dash)) if dash else "solid"
            ax.add_collection(LineCollection(segs, colors=col, linewidths=w * pt, linestyles=[ls],
                                             capstyle="butt", zorder=4))
        by_color: dict[str, list] = {}
        for p in prims:
            if p["type"] == "text":
                q = text_path(p["text"], p["size_mm"], p["x"], p["y"], p["rotation_deg"])
                if q is not None:
                    by_color.setdefault(TEXT_COLORS.get(p["role"], "#000000"), []).append(q)
        for col, paths_ in by_color.items():
            ax.add_collection(PathCollection(paths_, facecolors=col, edgecolors="none", zorder=6))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name("." + path.name + ".tmp.png")
        pil_kwargs: dict = {"compress_level": 1}
        if meta:
            from PIL.PngImagePlugin import PngInfo
            info = PngInfo()
            for k, v in meta.items():
                info.add_text(k, v)
            pil_kwargs["pnginfo"] = info
        fig.savefig(tmp, dpi=dpi, facecolor="white", format="png", pil_kwargs=pil_kwargs)
    import os
    os.replace(tmp, path)
    return nx, ny


# --------------------------------------------------------------------------
# run
# --------------------------------------------------------------------------

def _fresh_layout(paths, unfold) -> tuple[dict | None, str | None]:
    if not paths.layout.is_file():
        return None, "missing"
    layout = common.read_json(paths.layout)
    if layout.get("unfold_hash") != common.file_hash(paths.unfold) or layout.get("mesh_hash") != unfold.get("mesh_hash"):
        return layout, "stale"
    return layout, None


def _code_key() -> str:
    import hashlib
    import matplotlib
    h = hashlib.sha256(Path(__file__).read_bytes())
    h.update(matplotlib.__version__.encode())
    return h.hexdigest()


def _content_key(code: str, *parts) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps([code, *parts], sort_keys=True, default=str).encode()).hexdigest()


def _cached(path: Path, key: str):
    """Warnings stored in a PNG drawn from identical inputs by identical code, else None."""
    import json
    if not path.is_file():
        return None
    try:
        from PIL import Image
        with Image.open(path) as im:
            if im.info.get("unfold-key") == key:
                return json.loads(im.info.get("unfold-warnings", "[]"))
    except Exception:  # noqa: BLE001
        return None
    return None


def _meta(key: str, warnings: list[dict]) -> dict:
    import json
    return {"unfold-key": key, "unfold-warnings": json.dumps(warnings, ensure_ascii=False)}


def run(name: str, which: str = "auto") -> dict:
    if which not in ("auto", "unfold", "pages"):
        raise UnfoldError("BAD_ARGUMENT", f"Giá trị which không hợp lệ: {which!r} (auto|unfold|pages).", {"which": which})
    paths = common.get_paths(name)
    if not paths.unfold.is_file():
        raise UnfoldError("NOT_UNFOLDED", "Chưa có work/unfold.json: chạy /unfold trước.", {})
    unfold = common.read_json(paths.unfold)
    code = _code_key()
    warnings: list[dict] = []
    files: list[str] = []
    summary: dict = {}

    if which in ("auto", "unfold"):
        stale = paths.normalized.is_file() and unfold.get("mesh_hash") not in (None, common.file_hash(paths.normalized))
        if stale and which == "auto":
            warnings.append(warn("UNFOLD_STALE", "unfold.json cũ so với normalized.obj, bỏ qua unfold_preview.png."))
        else:
            pls, W, H = unpacked_layout(unfold)
            dpi = min(PREVIEW_DPI, MAX_UNFOLD_PX * 25.4 / max(W, H))
            key = _content_key(code, "unfold", unfold)
            w = _cached(paths.unfold_preview, key)
            if w is None:
                prims, w = _build(unfold, pls, W=W, H=H, furniture=None, edge_labels=True)
                draw_png(prims, paths.unfold_preview, W, H, dpi=dpi, paper=False, grid=True, meta=_meta(key, w))
            nx, ny = max(1, round(W * dpi / 25.4)), max(1, round(H * dpi / 25.4))
            warnings += w
            files.append(paths.rel(paths.unfold_preview))
            summary["unfold_preview"] = {"size_px": [nx, ny], "dpi": round(dpi, 1), "canvas_mm": [round(W, 1), round(H, 1)]}

    if which in ("auto", "pages"):
        layout, problem = _fresh_layout(paths, unfold)
        if problem == "missing":
            if which == "pages":
                raise UnfoldError("NOT_PACKED", "Chưa có work/layout.json: chạy /pack trước.", {})
        elif problem == "stale":
            if which == "pages":
                raise UnfoldError("LAYOUT_STALE", "layout.json cũ so với unfold.json: chạy lại /pack.", {})
            warnings.append(warn("LAYOUT_STALE", "layout.json cũ so với unfold.json, bỏ qua ảnh trang."))
        else:
            W, H = float(layout["paper"]["width_mm"]), float(layout["paper"]["height_mm"])
            n_pages = len(layout["pages"])
            summary["pages"] = n_pages
            for pg in layout["pages"]:
                n = pg["number"]
                on_page = {pl["island"] for pl in layout["placements"] if pl["page"] == n}
                key = _content_key(
                    code, "page", name, n, n_pages, layout["paper"], layout.get("margin_mm"),
                    [pl for pl in layout["placements"] if pl["page"] == n],
                    [i for i in unfold["islands"] if i["id"] in on_page],
                    [e for e in unfold["edges"] if any(sd["island"] in on_page for sd in e["sides"])],
                    [q for q in unfold["pairs"] if any(sd["island"] in on_page for sd in q["sides"])])
                w = _cached(paths.page_png(n), key)
                if w is None:
                    prims, w = build_page(unfold, layout, n, name)
                    draw_png(prims, paths.page_png(n), W, H, margin=float(layout.get("margin_mm", 10.0)),
                             meta=_meta(key, w))
                warnings += w
                files.append(paths.rel(paths.page_png(n)))
            for old in paths.work.glob("page_*.png"):
                try:
                    k = int(old.stem.split("_")[1])
                except (IndexError, ValueError):
                    continue
                if k > n_pages:
                    old.unlink()
    if not files:
        raise UnfoldError("NOTHING_TO_RENDER", "Không có gì để vẽ: chạy /unfold và /pack trước.", {})
    summary["labels_omitted"] = sum(1 for w in warnings if w["code"] == "LABEL_OMITTED")
    return {"project": name, "summary": summary, "warnings": warnings, "files": files}


def _main(argv: list[str]) -> dict:
    ap = argparse.ArgumentParser(prog="render_preview.py", description="Vẽ ảnh xem trước mảnh và các trang.")
    ap.add_argument("name")
    ap.add_argument("--which", choices=["auto", "unfold", "pages"], default="auto")
    args = ap.parse_args(argv)
    return run(args.name, args.which)


main = common.cli("render_preview", _main)

if __name__ == "__main__":
    sys.exit(main())
