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
EDGE_FRACS = (0.25, 0.75, 0.5, 0.12, 0.88)
ISLAND_SIZES = (10.0, 8.0, 6.5, 5.0, 4.0, 3.2, 2.6, 2.1, 1.65)
LABEL_GAP = 0.6                   # mm between line and label box
BESIDE_OFFSETS = (LABEL_GAP, 1.8, 3.2)
EDGE_OFFSETS = (LABEL_GAP, 1.8)
LABEL_PAD = 0.18                  # mm clearance around every box
LINE_PAD = 0.12                   # extra clearance around drawn lines
LEADER_CLEAR = 0.05               # gap between a leader (LEADER_HALF wide each side) and any drawn line
LEADER_HALF = 0.075

FLAT_HINT_DASH = [1.5, 1.5]
HALO_MM = 0.15                    # white rim around fold lines and labels, only on sheets with artwork
TEXT_HALO_MM = 0.25
HALO_TEXTS = ("label_island", "label_pair", "label_edge")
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
_CHARS: dict[str, tuple] = {}     # char -> (glyph index, bbox, advance), 26.6 units at size 100
_KERN: dict[tuple, float] = {}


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
        for ch in text:
            if ch not in _CHARS:
                g = f.load_char(ord(ch), flags=LoadFlags.NO_HINTING)
                _CHARS[ch] = f.get_char_index(ord(ch)), g.bbox, g.linearHoriAdvance / 65536
        x, prev = 0.0, None
        pens = []
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for ch in text:
            idx, bb, advance = _CHARS[ch]
            if prev is not None:
                if (prev, idx) not in _KERN:
                    _KERN[(prev, idx)] = f.get_kerning(prev, idx, Kerning.UNFITTED) / 64
                x += _KERN[(prev, idx)]
            pens.append((ch, x / 100.0))
            if ch != " ":
                x0, x1 = min(x0, x + bb[0] / 64), max(x1, x + bb[2] / 64)
                y0, y1 = min(y0, bb[1] / 64), max(y1, bb[3] / 64)
            x += advance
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


def _components(free):
    """8-connected components of a boolean raster (int32 labels, 0 = not set), by merging row runs.

    Same partition as ``scipy.ndimage.label`` with a full 3x3 structure (the numbers may differ), without
    importing scipy.ndimage, which takes longer than labelling a sheet.
    """
    ny, nx = free.shape
    d = np.diff(np.pad(free, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    rows, start = np.nonzero(d == 1)
    end = np.nonzero(d == -1)[1]                  # one past the last cell of each run
    n = len(rows)
    out = np.zeros((ny, nx), np.int32)
    if not n:
        return out
    # runs of the previous row that touch a run (diagonals included): end >= start and start <= end
    w = nx + 2
    lo = np.searchsorted(rows * w + end, (rows - 1) * w + start, side="left")
    hi = np.searchsorted(rows * w + start, (rows - 1) * w + end, side="right")
    cnt = np.maximum(hi - lo, 0)
    i = np.repeat(np.arange(n), cnt)
    j = np.arange(len(i)) - np.repeat(np.cumsum(cnt) - cnt, cnt) + np.repeat(lo, cnt)
    label = np.arange(n)
    while len(i):                                 # hook every root to its smallest neighbour, then flatten
        a, b = label[i], label[j]
        diff = a != b
        if not diff.any():
            break
        i, j, a, b = i[diff], j[diff], a[diff], b[diff]
        np.minimum.at(label, np.maximum(a, b), np.minimum(a, b))
        while True:
            up = label[label]
            if (up == label).all():
                break
            label = up
    label = label.astype(np.int64) + 1
    delta = np.zeros((ny, nx + 1), np.int64)
    delta[rows, start] = label
    np.subtract.at(delta, (rows, end), label)
    return np.cumsum(delta, axis=1)[:, :nx].astype(np.int32)


class _Scene:
    """Collision bookkeeping for one sheet (or the unpacked canvas).

    Hard obstacles: cut/flap/ruler lines. Soft obstacles: fold lines (a label may cross one as a last resort).
    """

    def __init__(self):
        self.hard_geoms: list = []
        self.soft_geoms: list = []
        self.thin_hard: list = []         # lines grown by half their width + LEADER_CLEAR: what a leader must miss
        self.thin_soft: list = []
        self.placed: list = []
        self.unions: dict = {}
        self.preps: dict = {}
        self.trees: dict = {}
        self.starts: dict = {}             # memo of _leader_start
        self.res = 0.25            # raster cell, mm: proposes label spots, shapely verifies them
        self.m_hard = self.m_soft = self.occ = None
        self.masks: dict = {}
        self._thin_rasters = None
        self.painted: set = set()          # id() of boxes painted into occ
        self.beside: dict = {}             # memo of _fill_beside
        self.fixed = None                  # tree of the boxes placed when freeze_placed was called

    def _raster(self, geoms):
        from PIL import Image, ImageDraw
        img = Image.new("L", (self.nx, self.ny), 0)
        d = ImageDraw.Draw(img)
        for g in geoms:
            for q in getattr(g, "geoms", [g]):
                if q.geom_type == "Polygon":
                    d.polygon([(x / self.res, y / self.res) for x, y in q.exterior.coords], fill=1)
        return np.asarray(img, dtype=bool)

    def init_raster(self, W, H):
        self.nx, self.ny = int(W / self.res) + 3, int(H / self.res) + 3
        self.m_hard = self._raster(self.hard_geoms)
        self.m_soft = self._raster(self.soft_geoms)
        self.occ = np.zeros((self.ny, self.nx), bool)
        self._faces_cc = None
        self._thin_rasters = None

    # what leaders must miss (lines grown by LEADER_CLEAR only), built on first use: many sheets need no leader
    @property
    def m_hard_thin(self):
        if self._thin_rasters is None:
            self._thin_rasters = (self._raster(self.thin_hard), self._raster(self.thin_soft))
        return self._thin_rasters[0]

    @property
    def m_soft_thin(self):
        self.m_hard_thin
        return self._thin_rasters[1]

    def thin_geom(self, soft):
        """Union of the lines a leader must miss (fold lines too if ``soft``), shapely.prepare()d, or None."""
        return self._union("thin", soft)

    def leader_blocked(self, geoms, soft, distance=None):
        """For each geometry: does it touch (come within ``distance`` of) a line a leader must miss?
        Asks the single lines through a tree, which is much cheaper to build than their union."""
        import shapely
        if soft not in self.trees:
            self.trees[soft] = shapely.STRtree(self.thin_hard + self.thin_soft if soft else self.thin_hard)
        out = np.zeros(len(geoms), bool)
        q = (self.trees[soft].query(geoms, predicate="intersects") if distance is None
             else self.trees[soft].query(geoms, predicate="dwithin", distance=distance))
        out[q[0]] = True
        return out

    def faces_cc(self):
        """Connected components of the cells clear of every drawn line (roughly: one per face); 0 on lines."""
        if self._faces_cc is None:
            self._faces_cc = _components(~(self.m_hard_thin | self.m_soft_thin))
        return self._faces_cc

    def region_mask(self, key, geom):
        """Boolean raster of cells outside ``geom`` (cached by key)."""
        if key not in self.masks:
            from PIL import Image, ImageDraw
            img = Image.new("L", (self.nx, self.ny), 0)
            d = ImageDraw.Draw(img)
            for q in getattr(geom, "geoms", [geom]):
                if q.geom_type != "Polygon" or q.is_empty:
                    continue
                d.polygon([(x / self.res, y / self.res) for x, y in q.exterior.coords], fill=1)
                for h in q.interiors:
                    d.polygon([(x / self.res, y / self.res) for x, y in h.coords], fill=0)
            self.masks[key] = ~np.asarray(img, dtype=bool)
        return self.masks[key]

    def add_lines(self, lines):
        """``lines``: [(a, b, width_mm, soft)]; a soft line (fold) may be crossed by a label as a last resort."""
        import shapely
        if not lines:
            return
        ln = shapely.linestrings([(a, b) for a, b, _, _ in lines])
        half = np.array([w for _, _, w, _ in lines]) / 2
        for grow, soft_to, hard_to in ((LINE_PAD, self.soft_geoms, self.hard_geoms),
                                       (LEADER_CLEAR, self.thin_soft, self.thin_hard)):
            for g, (_, _, _, soft) in zip(shapely.buffer(ln, half + grow, cap_style="flat"), lines):
                (soft_to if soft else hard_to).append(g)

    def _union(self, kind, soft):
        """Prepared union of the ``kind`` ("wide" for labels, "thin" for leaders) line geometries, with the
        fold lines if ``soft``; None without lines. Built on first use: many sheets never need all four."""
        if (kind, soft) not in self.unions:
            import shapely
            hard, folds = (self.hard_geoms, self.soft_geoms) if kind == "wide" else (self.thin_hard, self.thin_soft)
            geoms = hard + folds if soft else hard
            u = shapely.union_all(geoms) if geoms else None
            if u is not None:
                shapely.prepare(u)
            self.unions[(kind, soft)] = u
        return self.unions[(kind, soft)]

    def _prep(self, kind, soft):
        if (kind, soft) not in self.preps:
            from shapely.prepared import prep
            u = self._union(kind, soft)
            self.preps[(kind, soft)] = None if u is None else prep(u)
        return self.preps[(kind, soft)]

    def lines_geom(self, soft):
        """Union of the lines a label must miss (fold lines too if ``soft``), shapely.prepare()d, or None."""
        return self._union("wide", soft)

    def freeze_placed(self):
        """The boxes placed so far stay for good: from now on _fill_beside leaves out the spots they block."""
        import shapely
        self.fixed = shapely.STRtree([q for _, q in self.placed]) if self.placed else None

    def repaint(self):
        """Rebuild the occupancy raster from the placed boxes that were painted (after remove_boxes)."""
        self.occ = np.zeros((self.ny, self.nx), bool)
        painted, self.painted = self.painted, set()
        for _, q in self.placed:
            if id(q) in painted:
                self._paint(q)

    def add_box(self, poly, paint=True):
        self.placed.append((poly.bounds, poly))
        if self.occ is not None and paint:
            self._paint(poly)
        else:
            self.painted.discard(id(poly))

    def _paint(self, poly):
        from PIL import Image, ImageDraw
        self.painted.add(id(poly))
        x0, y0, x1, y1 = poly.bounds
        c0, r0 = max(0, int(x0 / self.res) - 1), max(0, int(y0 / self.res) - 1)
        c1, r1 = min(self.nx, int(x1 / self.res) + 2), min(self.ny, int(y1 / self.res) + 2)
        if c1 <= c0 or r1 <= r0:
            return
        img = Image.new("L", (c1 - c0, r1 - r0), 0)
        ImageDraw.Draw(img).polygon([(x / self.res - c0, y / self.res - r0) for x, y in poly.exterior.coords], fill=1)
        self.occ[r0:r1, c0:c1] |= np.asarray(img, dtype=bool)

    def hits_placed(self, geom) -> bool:
        x0, y0, x1, y1 = geom.bounds
        for (a0, b0, a1, b1), q in self.placed:
            if a0 <= x1 and x0 <= a1 and b0 <= y1 and y0 <= b1 and q.intersects(geom):
                return True
        return False

    def remove_boxes(self, geoms):
        """Forget placed boxes (by identity); the occupancy raster is left as is (see repaint)."""
        gone = {id(g) for g in geoms}
        self.placed[:] = [e for e in self.placed if id(e[1]) not in gone]

    def clear_of_lines(self, polys, region=None, soft=True):
        """Indices of the ``polys`` inside ``region`` (prepared) that touch no drawn line: ``free`` without
        the placed boxes, for a whole batch."""
        import shapely
        idx = np.arange(len(polys))
        if region is not None:
            idx = idx[shapely.contains(region.context, polys)]
        if len(idx) and (lines := self.lines_geom(soft)) is not None:
            idx = idx[~shapely.intersects(lines, polys[idx])]
        return idx

    def free(self, poly, region=None, soft=True) -> bool:
        if region is not None and not region.contains(poly):
            return False
        pr = self._prep("wide", soft)
        if pr is not None and pr.intersects(poly):
            return False
        return not self.hits_placed(poly)


def _box_poly(text, size, x, y, rot):
    import shapely
    x0, y0, x1, y1 = text_extents(text, size)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return shapely.polygons([(x + px * c - py * s, y + px * s + py * c)
                             for px, py in ((x0 - LABEL_PAD, y0 - LABEL_PAD), (x1 + LABEL_PAD, y0 - LABEL_PAD),
                                            (x1 + LABEL_PAD, y1 + LABEL_PAD), (x0 - LABEL_PAD, y1 + LABEL_PAD))])


def _boxes_at(text, size, cx, cy, rot):
    """``anchor_for_center`` + ``_box_poly`` for arrays of box centres: (anchor x, anchor y, polygons).

    The same floating point operations in the same order as the scalar functions, so the results are
    bit-identical and a batch search picks exactly the spot a one-by-one search would.
    """
    import shapely
    x0, y0, x1, y1 = text_extents(text, size)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    x, y = cx - (mx * c - my * s), cy - (mx * s + my * c)
    P = np.empty((len(x), 4, 2))
    for k, (px, py) in enumerate(((x0 - LABEL_PAD, y0 - LABEL_PAD), (x1 + LABEL_PAD, y0 - LABEL_PAD),
                                  (x1 + LABEL_PAD, y1 + LABEL_PAD), (x0 - LABEL_PAD, y1 + LABEL_PAD))):
        P[:, k, 0] = x + px * c - py * s
        P[:, k, 1] = y + px * s + py * c
    return x, y, shapely.polygons(P)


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


def _beside_key(region, text, a, b, side, size, fracs, offsets, soft):
    return id(region), text, a[0], a[1], b[0], b[1], side, size, fracs, offsets, soft


def _fill_beside(scene, requests) -> None:
    """Compute and remember, for each (region, text, a, b, side, size, fracs, offsets, soft), the label spots
    beside segment a->b that lie in ``region`` and touch no drawn line and no frozen box, in order of preference.

    None of this depends on the labels placed since freeze_placed, so it is computed once per sheet, for as many requests
    as possible in one batch (thousands of boxes; shapely called one by one took most of the rendering time).
    The spots come in two parts, the first few and the rest; here the rest is computed only for requests
    without any spot in the first part, otherwise when somebody asks for it (_beside_spots).
    """
    requests = [r for r in requests if _beside_key(*r) not in scene.beside]
    _compute_beside(scene, requests, 0)
    _compute_beside(scene, [r for r in requests if not scene.beside[_beside_key(*r)][0]], 1)


def _fill_first_beside(scene, chains) -> None:
    """``chains``: lists of requests of which only the first one with a spot is likely to be needed."""
    k = 0
    while chains:
        _fill_beside(scene, [c[k] for c in chains])
        chains = [c for c in chains if k + 1 < len(c) and not any(scene.beside[_beside_key(*c[k])])]
        k += 1


def _beside_spots(scene, request):
    """The spots of one request, in order of preference; computes what is still missing."""
    key = _beside_key(*request)
    if key not in scene.beside:
        _fill_beside(scene, [request])
    yield from scene.beside[key][0]
    if scene.beside[key][1] is None:
        _compute_beside(scene, [request], 1)
    yield from scene.beside[key][1]


BESIDE_FIRST = 6      # spots in the first part


def _compute_beside(scene, requests, part) -> None:
    import shapely
    todo = {}
    for r in requests:
        k = _beside_key(*r)
        entry = scene.beside.setdefault(k, [None, None])
        if entry[part] is None:
            entry[part] = []
            todo[k] = r
    if not todo:
        return
    reqs = list(todo.values())
    A = np.array([r[2] for r in reqs], float)
    D = np.array([r[3] for r in reqs], float) - A
    L = np.hypot(D[:, 0], D[:, 1])
    ok = L >= 1e-9
    T = D / np.where(ok, L, 1.0)[:, None]
    side = np.array([r[4] for r in reqs], float)
    N = side[:, None] * np.stack([-T[:, 1], T[:, 0]], 1)
    who, along, away, rots, rows = [], [], [], [], []
    for i, ((_, text, _, _, _, size, fracs, offsets, _), good) in enumerate(zip(reqs, ok.tolist())):
        rot = _readable_angle(math.degrees(math.atan2(T[i, 1], T[i, 0]))) if good else 0.0
        rots.append(rot)
        x0, y0, x1, y1 = text_extents(text, size)
        rows.append((x0, y0, x1, y1, math.cos(math.radians(rot)), math.sin(math.radians(rot))))
        if not good:
            continue
        w, h = x1 - x0, y1 - y0
        spots = [(s, off) for s in _positions(float(L[i]), w / 2 + 0.7, fracs) for off in offsets]
        for s, off in spots[BESIDE_FIRST:] if part else spots[:BESIDE_FIRST]:
            who.append(i)
            along.append(s)
            away.append(off + h / 2 + LABEL_PAD)
    if not who:
        return
    who, along, away = np.array(who), np.array(along), np.array(away)
    x0, y0, x1, y1, c, s = np.array(rows)[who].T
    # the same floating point operations as anchor_for_center and _box_poly, hence the same bits
    cx = A[who, 0] + T[who, 0] * along + N[who, 0] * away
    cy = A[who, 1] + T[who, 1] * along + N[who, 1] * away
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    X, Y = cx - (mx * c - my * s), cy - (mx * s + my * c)
    P = np.empty((len(who), 4, 2))
    for k, (px, py) in enumerate(((x0 - LABEL_PAD, y0 - LABEL_PAD), (x1 + LABEL_PAD, y0 - LABEL_PAD),
                                  (x1 + LABEL_PAD, y1 + LABEL_PAD), (x0 - LABEL_PAD, y1 + LABEL_PAD))):
        P[:, k, 0] = X + px * c - py * s
        P[:, k, 1] = Y + px * s + py * c
    # boxes with a corner off the region's bounding box are out: cheap, and most of the misses on small faces
    groups: dict = {}
    for i, r in enumerate(reqs):
        groups.setdefault((id(r[0]), r[8]), (r[0], r[8], []))[2].append(i)
    group_of = np.empty(len(reqs), int)
    for g, (_, _, members) in enumerate(groups.values()):
        group_of[members] = g
    group_of = group_of[who]
    keep, polys = [], []
    for g, (region, soft, _) in enumerate(groups.values()):
        idx = np.nonzero(group_of == g)[0]
        bx0, by0, bx1, by1 = region.context.bounds if not region.context.is_empty else (0.0, 0.0, 0.0, 0.0)
        Q = P[idx]
        idx = idx[(Q[:, :, 0].min(1) >= bx0) & (Q[:, :, 0].max(1) <= bx1)
                  & (Q[:, :, 1].min(1) >= by0) & (Q[:, :, 1].max(1) <= by1)]
        if not len(idx):
            continue
        q = shapely.polygons(P[idx])
        sel = scene.clear_of_lines(q, region, soft)
        if scene.fixed is not None and len(sel):
            taken = np.zeros(len(sel), bool)
            taken[scene.fixed.query(q[sel], predicate="intersects")[0]] = True
            sel = sel[~taken]
        keep.append(idx[sel])
        polys.append(q[sel])
    if not keep:
        return
    keep, polys = np.concatenate(keep), np.concatenate(polys)
    order = np.argsort(keep)
    keys = list(todo)
    for j, poly in zip(keep[order].tolist(), polys[order]):
        i = who[j]
        scene.beside[keys[i]][part].append((float(X[j]), float(Y[j]), reqs[i][5], rots[i], poly))


def _place_beside_edge(scene, region, text, a, b, side, sizes, fracs, offsets=BESIDE_OFFSETS, soft=True,
                       accept=None):
    """Try to put ``text`` beside segment a->b on the left (side=+1) or right (side=-1).
    Returns (x, y, size, rot, poly) or None."""
    for size in sizes:
        for spot in _beside_spots(scene, (region, text, a, b, side, size, fracs, offsets, soft)):
            if not scene.hits_placed(spot[4]) and (accept is None or accept(spot[4], spot[:2])):
                return spot
    return None


PAIR_SMALL = (2.2, 1.9, 1.65)     # 1.65 em => 1.2 mm cap height (digits are 0.74 em high)
PAIR_MIN = 1.65                   # every pair label is first placed at this size, then grown (_grow_pair_labels)
PAIR_TINY = 1.25                  # last resort only: 0.92 mm cap height, still legible on a 300 dpi print
PAIR_FRACS = (0.5, 0.35, 0.65, 0.22, 0.78, 0.12, 0.88)
LEADER_SIZES = (2.5, 2.2, 1.9, 1.65)
LEADER_STARTS = (0.5, 0.3, 0.7, 0.15, 0.85)
LEADER_RADIUS = 30.0              # mm: search window half-size around the edge
LEADER_RADIUS_FAR = 60.0          # mm: last resort window, only for a pair that has no label yet
FLAP_OFFSETS = (0.5, 1.0, 1.6, 2.2)
VIS_RAYS = 360
_RAY_TABLES: dict = {}


def _ray_table(n, rays=VIS_RAYS):
    """Integer cell offsets along ``rays`` directions, samples 2 .. n cells from the origin (cached)."""
    if (n, rays) not in _RAY_TABLES:
        ang = np.arange(rays) * (2 * math.pi / rays)
        st = np.arange(2.0, n + 1.0, 1.0)
        _RAY_TABLES[(n, rays)] = (np.rint(np.cos(ang)[:, None] * st).astype(np.int32),
                                  np.rint(np.sin(ang)[:, None] * st).astype(np.int32), st)
    return _RAY_TABLES[(n, rays)]


def _reach(win, sx, sy, rays=VIS_RAYS):
    """Free distance (cells) from (sx, sy) along ``rays`` directions in the blocked raster ``win``.

    The first 2 cells are ignored (the leader leaves the edge line there). Leaving the window counts as blocked.
    """
    hgt, wid = win.shape
    n = int(math.ceil(math.hypot(max(sx, wid - sx), max(sy, hgt - sy)) / 16.0)) * 16
    DX, DY, st = _ray_table(n, rays)
    # one blocked cell all around the window stands for everything outside it
    X, Y = np.clip(DX + (int(sx) + 1), 0, wid + 1), np.clip(DY + (int(sy) + 1), 0, hgt + 1)
    hit = np.pad(win, 1, constant_values=True).ravel()[Y * (wid + 2) + X]
    first = hit.argmax(1)
    return np.where(hit.any(1), st[first] - 1.0, st[-1])


def _leader_ok(scene, region_all, soft, start, poly):
    """End point of the leader from ``start`` (just inside the face, off the edge) to the nearest point of
    ``poly``, or None if it would leave the island, touch a drawn line (fold lines too unless ``soft`` is
    False) or another label. The drawn leader is edge point -> start -> end point (_leader_path)."""
    from shapely.geometry import LineString, Point
    from shapely.ops import nearest_points
    q = nearest_points(poly, Point(start[0], start[1]))[0]
    ld = LineString([(start[0], start[1]), (q.x, q.y)])
    if ld.length < 0.6 or not region_all.contains(ld):
        return None
    if scene.leader_blocked([ld.buffer(LEADER_HALF)], soft)[0]:
        return None
    if scene.hits_placed(ld):
        return None
    return q


def _leader_path(e, s_, q):
    """Drawn leader: from the edge point straight into the face to the checked start, then to the label."""
    from shapely.geometry import LineString
    return LineString([(float(e[0]), float(e[1])), (float(s_[0]), float(s_[1])), (q.x, q.y)])


def _exact_prefilter(scene, raw, soft, start, cx, cy, hx, hy):
    """Boolean mask over axis-aligned candidate boxes (centres cx, cy; half sizes hx, hy, mm): box inside the
    island and clear of lines, leader from ``start`` to the box inside the island and clear of lines
    (the tests of _Scene.free and _leader_ok, vectorised; survivors are verified again)."""
    import shapely
    qx = np.clip(start[0], cx - hx, cx + hx)
    qy = np.clip(start[1], cy - hy, cy + hy)
    ok = np.hypot(qx - start[0], qy - start[1]) >= 0.6
    if not ok.any():
        return ok
    k = np.nonzero(ok)[0]                          # cheapest tests first, each on what the last one left
    boxes = shapely.box(cx[k] - hx, cy[k] - hy, cx[k] + hx, cy[k] + hy)
    m = shapely.contains(raw, boxes)
    k, boxes = k[m], boxes[m]
    lines_pad = scene.lines_geom(soft)
    if lines_pad is not None and len(k):
        k = k[~shapely.intersects(lines_pad, boxes)]
    if len(k):
        lines = shapely.linestrings(np.stack([np.broadcast_to(np.asarray(start, float), (len(k), 2)),
                                              np.stack([qx[k], qy[k]], 1)], 1))
        m = shapely.contains(raw, lines)
        k, lines = k[m], lines[m]
        if len(k):
            k = k[~scene.leader_blocked(lines, soft, LEADER_HALF)]
    ok[:] = False
    ok[k] = True
    return ok


_START_DIRS = [(math.cos(math.radians(g)), math.sin(math.radians(g))) for g in (0.0, 30.0, -30.0, 55.0, -55.0)]


def _leader_start(scene, raw, soft, e, n):
    """Where a leader leaving edge point ``e`` (face normal ``n``) starts being checked: 0.5 mm into the face
    along the normal, or, when that point touches a line (the edge ends a sliver), turned up to 55 degrees or
    0.8 mm deep. None if no such point lies on the island."""
    if raw is None:
        return e + n * 0.5
    key = id(raw), soft, *e.tolist(), *n.tolist()
    if key not in scene.starts:
        scene.starts[key] = _find_leader_start(scene, raw, soft, e, n)
    return scene.starts[key]


def _find_leader_start(scene, raw, soft, e, n):
    import shapely
    t = np.array([n[1], -n[0]])
    cands = np.array([e + (n * c + t * sn) * off for c, sn in _START_DIRS for off in (0.5, 0.8)])
    pts = shapely.points(cands)
    inside = shapely.contains(raw, pts)
    clear = ~scene.leader_blocked(pts, soft, LEADER_HALF + 0.02)
    good = np.nonzero(inside & clear)[0]
    if not inside.any():
        return None
    return cands[good[0]] if len(good) else cands[np.nonzero(inside)[0][0]]


def _integral(m):
    integ = np.zeros((m.shape[0] + 1, m.shape[1] + 1), np.int32)
    integ[1:, 1:] = m.cumsum(0).cumsum(1)
    return integ


def _place_leader(scene, text, a, b, region_all, soft, outside, sizes=(PAIR_MIN,), radius=LEADER_RADIUS,
                  starts=LEADER_STARTS, accept=None, exact=False, raw=None):
    """Label in free space of the same island (faces or own flaps) joined to the edge by a short leader.

    Candidate spots come from an occupancy raster (integral image), one per 1 mm cell; a spot qualifies when
    its nearest point is visible from the leader start (per-start ray cast in the raster). Every candidate is
    verified with shapely before it is accepted. ``starts`` are fractions along a->b where the leader may
    leave the edge. ``accept(poly, anchor)`` may veto a candidate. ``exact``: skip the raster visibility
    filter and test the nearest spots with shapely (last resort: leaders down corridors narrower than a cell),
    vectorised against ``raw`` (the unprepared island geometry, shapely.prepare()d).
    Returns (x, y, size, rot, poly, leader LineString, start) or None.
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    L = float(np.hypot(*d))
    if L < 1e-9:
        return None
    t = d / L
    n = np.array([-t[1], t[0]])
    m = (a + b) / 2
    r = scene.res
    R = int(radius / r)
    cx, cy = int(m[0] / r), int(m[1] / r)
    c0, c1 = max(0, cx - R), min(scene.nx, cx + R)
    r0, r1 = max(0, cy - R), min(scene.ny, cy + R)
    win = scene.m_hard[r0:r1, c0:c1] | scene.occ[r0:r1, c0:c1] | outside[r0:r1, c0:c1]
    vwin = scene.m_hard_thin[r0:r1, c0:c1] | scene.occ[r0:r1, c0:c1] | outside[r0:r1, c0:c1]
    if soft:
        win = win | scene.m_soft[r0:r1, c0:c1]
        vwin = vwin | scene.m_soft_thin[r0:r1, c0:c1]
    if win.size == 0:
        return None
    pts, seen = [], set()
    for f in starts:
        e = a + t * min(max(f * L, min(0.3, L / 2)), max(L - 0.3, L / 2))
        k = (round(e[0], 1), round(e[1], 1))
        if k in seen:
            continue
        seen.add(k)
        s_ = _leader_start(scene, raw, soft, e, n)
        if s_ is None:
            continue
        sx, sy = s_[0] / r - c0, s_[1] / r - r0
        if not (0 <= sx < win.shape[1] and 0 <= sy < win.shape[0]) or outside[int(s_[1] / r), int(s_[0] / r)]:
            continue
        pts.append((e, s_, sx, sy))
    if not pts:
        return None
    if soft:
        # without crossing a fold line the label stays in the face(s) the leader starts in
        cc = scene.faces_cc()
        own = set()
        for _, s_, _, _ in pts:
            i, j = int(s_[1] / r), int(s_[0] / r)
            own.update(int(v) for v in np.unique(cc[max(0, i - 1):i + 2, max(0, j - 1):j + 2]) if v)
        if not own:
            return None
        sub = cc[r0:r1, c0:c1]
        away = ~np.isin(sub, list(own))
        win = win | away
        vwin = vwin | away
    integ = _integral(win)
    reach: dict = {}
    for size in sizes:
        x0, y0, x1, y1 = text_extents(text, size)
        for rot in (0.0, 90.0):
            wmm, hmm = (x1 - x0, y1 - y0) if rot == 0.0 else (y1 - y0, x1 - x0)
            w = int(math.ceil((wmm + 2 * LABEL_PAD) / r)) + 1
            h = int(math.ceil((hmm + 2 * LABEL_PAD) / r)) + 1
            if w >= win.shape[1] or h >= win.shape[0]:
                continue
            cnt = integ[h:, w:] - integ[:-h, w:] - integ[h:, :-w] + integ[:-h, :-w]
            ys, xs = np.nonzero(cnt == 0)
            if not len(xs):
                continue
            if len(xs) > 300:     # one spot per 1 mm cell keeps the candidates spread out (and the search cheap)
                _, keep = np.unique((ys // 4) * (win.shape[1] // 4 + 1) + xs // 4, return_index=True)
                ys, xs = ys[keep], xs[keep]
            ccx, ccy = xs + w / 2.0, ys + h / 2.0
            boxes: dict = {}
            for si, (e, s_, sx, sy) in enumerate(pts):
                if exact:
                    dist = (ccx - sx) ** 2 + (ccy - sy) ** 2
                    order = np.argsort(dist, kind="stable")[:400]
                    order = order[_exact_prefilter(scene, raw, soft, s_, (ccx[order] + c0) * r, (ccy[order] + r0) * r,
                                                   wmm / 2 + LABEL_PAD, hmm / 2 + LABEL_PAD)][:40]
                else:
                    if si not in reach:
                        reach[si] = _reach(vwin, sx, sy)
                    tx_ = np.minimum(np.maximum(sx, xs), xs + w) - sx
                    ty_ = np.minimum(np.maximum(sy, ys), ys + h) - sy
                    dd = np.hypot(tx_, ty_)
                    kk = np.rint(np.arctan2(ty_, tx_) * (VIS_RAYS / (2 * math.pi))).astype(int) % VIS_RAYS
                    vis = np.nonzero((dd <= reach[si][kk]) | (dd < 2.0))[0]
                    if not len(vis):
                        continue
                    order = vis[np.argsort(((ccx[vis] - sx) ** 2 + (ccy[vis] - sy) ** 2), kind="stable")][:12]
                for k in order:
                    k = int(k)
                    if k not in boxes:      # the starts share candidates: test each box once
                        cmm = ((ccx[k] + c0) * r, (ccy[k] + r0) * r)
                        ax_, ay_ = anchor_for_center(text, size, cmm[0], cmm[1], rot)
                        poly = _box_poly(text, size, ax_, ay_, rot)
                        boxes[k] = (ax_, ay_, poly) if scene.free(poly, region_all, soft) else None
                    if boxes[k] is None:
                        continue
                    ax_, ay_, poly = boxes[k]
                    q = _leader_ok(scene, region_all, soft, s_, poly)
                    if q is None or (accept is not None and not accept(poly, (ax_, ay_))):
                        continue
                    return ax_, ay_, size, rot, poly, _leader_path(e, s_, q), (e, s_)
    return None


FINE_RAYS = 720
FINAL_ROTATIONS = (0.0, 90.0, 15.0, -15.0, 30.0, -30.0, 45.0, -45.0, 60.0, -60.0, 75.0, -75.0)


def _place_leader_final(scene, text, a, b, region_all, raw, outside, size=None, accept=None, radius=12.0):
    """Very last resort, run only for a pair still without any label after every attempt: a dense search of
    turned label boxes (0.25 mm grid, 15 degree steps) and many leader starts (along the edge, up to 70
    degrees off the normal), all tested vectorised with shapely; fold lines may be crossed. Finds the spots
    reachable only through a slanted strip barely wider than the leader."""
    import shapely
    size = size or PAIR_TINY
    thin = scene.thin_geom(False)
    if raw is None or scene.lines_geom(False) is None or thin is None:
        return None
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    L = float(np.hypot(*d))
    if L < 1e-9:
        return None
    t = d / L
    n = np.array([-t[1], t[0]])
    m = (a + b) / 2
    r = scene.res
    R = int(radius / r)
    cx, cy = int(m[0] / r), int(m[1] / r)
    c0, c1 = max(0, cx - R), min(scene.nx, cx + R)
    r0, r1 = max(0, cy - R), min(scene.ny, cy + R)
    win = scene.m_hard[r0:r1, c0:c1] | scene.occ[r0:r1, c0:c1] | outside[r0:r1, c0:c1]
    ys, xs = np.nonzero(~win)
    if not len(xs):
        return None
    ex0, ey0, ex1, ey1 = text_extents(text, size)
    hh = (ey1 - ey0) / 2 + LABEL_PAD
    C = np.stack([(xs + c0 + 0.5) * r, (ys + r0 + 0.5) * r], 1)
    ok = shapely.contains(raw, shapely.points(C)) & ~shapely.dwithin(scene.lines_geom(False), shapely.points(C), hh)
    C = C[ok]
    if not len(C):
        return None
    wx0, wy0, wx1, wy1 = c0 * r - 5, r0 * r - 5, c1 * r + 5, r1 * r + 5
    near = [q for (bx0, by0, bx1, by1), q in scene.placed if bx0 <= wx1 and wx0 <= bx1 and by0 <= wy1 and wy0 <= by1]
    taken = shapely.union_all(near) if near else None
    if taken is not None:
        shapely.prepare(taken)
    # leader starts
    tt = np.array([n[1], -n[0]])
    S, E = [], []
    for f in np.linspace(0.1, 0.9, 9):
        e = a + t * min(max(f * L, min(0.2, L / 2)), max(L - 0.2, L / 2))
        for g in (0.0, 30.0, -30.0, 55.0, -55.0, 70.0, -70.0):
            u = n * math.cos(math.radians(g)) + tt * math.sin(math.radians(g))
            for off in (0.3, 0.5, 0.8):
                S.append(e + u * off)
                E.append(e)
    S, E = np.array(S), np.array(E)
    sp = shapely.points(S)
    good = shapely.contains(raw, sp) & ~shapely.dwithin(thin, sp, LEADER_HALF + 0.02)
    S, E = S[good], E[good]
    if not len(S):
        return None
    keep, seen = [], set()
    for k, s_ in enumerate(S):
        key = (round(s_[0] / 0.15), round(s_[1] / 0.15))
        if key not in seen:
            seen.add(key)
            keep.append(k)
    S, E = S[keep], E[keep]
    # fine local raster (0.05 mm) of what a leader must avoid, for a per-start visibility prefilter
    fr = 0.05
    ox, oy = m[0] - radius - 1.0, m[1] - radius - 1.0
    N = int((2 * radius + 2.0) / fr)
    from PIL import Image, ImageDraw
    from shapely.geometry import box as _sbox
    clip = _sbox(ox, oy, ox + N * fr, oy + N * fr)

    def draw(img, geom, fill):
        dr = ImageDraw.Draw(img)
        for g in getattr(geom, "geoms", [geom]):
            if g.geom_type != "Polygon" or g.is_empty:
                continue
            dr.polygon([((x - ox) / fr, (y - oy) / fr) for x, y in g.exterior.coords], fill=fill)
            for hole in g.interiors:
                dr.polygon([((x - ox) / fr, (y - oy) / fr) for x, y in hole.coords], fill=1 - fill)

    img = Image.new("L", (N, N), 1)
    draw(img, raw.intersection(clip), 0)
    draw(img, thin.intersection(clip), 1)
    if taken is not None:
        draw(img, taken.intersection(clip), 1)
    fine = np.asarray(img, dtype=bool)
    reach: dict = {}
    local = np.array([(ex0 - LABEL_PAD, ey0 - LABEL_PAD), (ex1 + LABEL_PAD, ey0 - LABEL_PAD),
                      (ex1 + LABEL_PAD, ey1 + LABEL_PAD), (ex0 - LABEL_PAD, ey1 + LABEL_PAD)])
    rel = local - np.array([(ex0 + ex1) / 2, (ey0 + ey1) / 2])
    lo, hi = rel.min(0), rel.max(0)
    for rot in FINAL_ROTATIONS:
        c, sn = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        Rm = np.array([[c, -sn], [sn, c]])
        polys = shapely.polygons(C[:, None, :] + (rel @ Rm.T)[None, :, :])
        idx = np.nonzero(shapely.contains(raw, polys))[0]
        for g in (scene.lines_geom(False), taken):
            if g is not None and len(idx):
                idx = idx[~shapely.intersects(g, polys[idx])]
        if not len(idx):
            continue
        Ck = C[idx]
        for si, (s_, e) in enumerate(zip(S, E)):
            if si not in reach:
                reach[si] = _reach(fine, (s_[0] - ox) / fr, (s_[1] - oy) / fr, rays=FINE_RAYS)
            rch = reach[si]
            q = Ck + np.clip((s_ - Ck) @ Rm, lo, hi) @ Rm.T
            dq = q - s_
            ln = np.hypot(dq[:, 0], dq[:, 1])
            kk = np.rint(np.arctan2(dq[:, 1], dq[:, 0]) * (FINE_RAYS / (2 * math.pi))).astype(int) % FINE_RAYS
            cand = np.nonzero((ln >= 0.6) & (ln / fr <= rch[kk] + 1.5))[0]
            if not len(cand):
                continue
            lines = shapely.linestrings(np.stack([np.broadcast_to(s_, (len(cand), 2)), q[cand]], 1))
            v = np.nonzero(shapely.contains(raw, lines))[0]
            if len(v):
                v = v[~shapely.dwithin(thin, lines[v], LEADER_HALF)]
            if taken is not None and len(v):
                v = v[~shapely.intersects(taken, lines[v])]
            for j in cand[v][np.argsort(ln[cand[v]], kind="stable")][:5]:
                ax_, ay_ = anchor_for_center(text, size, Ck[j, 0], Ck[j, 1], rot)
                poly = _box_poly(text, size, ax_, ay_, rot)
                if not scene.free(poly, region_all, False) or (accept is not None and not accept(poly, (ax_, ay_))):
                    continue
                qq = _leader_ok(scene, region_all, False, s_, poly)
                if qq is not None:
                    return ax_, ay_, size, rot, poly, _leader_path(e, s_, qq), (e, s_)
    return None


def _place_pair_label(scene, text, a, b, region, flap_region, region_all_fn, stage="all", accept=None, far=True,
                      budget=None):
    """One pair label for one side, never off the island, at the minimum size (grown later).

    ``stage``: "direct" = beside the edge on the face, else on its flap; "fallback" = leader (folds kept clear,
    then crossed, then crossed with tiny text), text crossing a fold line, tiny text beside the edge, and last
    (``far``) wide and exact leader searches; "all" = both in that order. Each use of the ``far`` searches spends
    one unit of ``budget["far"]`` (a count, not a time, so preview and print stay identical); none once spent.
    Returns a dict (x, y, size, rot, poly, method, leader, soft, start) or None.
    """
    def hit(r, method, soft=True, leader=None, start=None):
        x, y, size, rot, poly = r[:5]
        return {"x": x, "y": y, "size": size, "rot": rot, "poly": poly, "method": method, "leader": leader,
                "soft": soft, "start": start}

    if stage in ("direct", "all"):
        r = _place_beside_edge(scene, region, text, a, b, +1, (PAIR_MIN,), PAIR_FRACS, accept=accept)
        if r:
            return hit(r, "face")
        if flap_region is not None:
            r = _place_beside_edge(scene, flap_region, text, a, b, -1, (PAIR_MIN,), PAIR_FRACS, offsets=FLAP_OFFSETS,
                                   accept=accept)
            if r:
                return hit(r, "flap")
        if stage == "direct":
            return None
    ra, outside, ra_raw = region_all_fn()
    r = _place_leader(scene, text, a, b, ra, True, outside, accept=accept, raw=ra_raw)
    if r:
        return hit(r, "leader", True, r[5], r[6])
    r = _place_leader(scene, text, a, b, ra, False, outside, sizes=(PAIR_MIN, PAIR_TINY), accept=accept, raw=ra_raw)
    if r:
        return hit(r, "leader" if r[2] >= PAIR_MIN else "leader-tiny", False, r[5], r[6])
    r = _place_beside_edge(scene, region, text, a, b, +1, (PAIR_MIN,), PAIR_FRACS, soft=False, accept=accept)
    if r:
        return hit(r, "face-fold", False)
    if flap_region is not None:
        r = _place_beside_edge(scene, flap_region, text, a, b, -1, (PAIR_MIN,), PAIR_FRACS, offsets=FLAP_OFFSETS,
                               soft=False, accept=accept)
        if r:
            return hit(r, "flap-fold", False)
    for soft in (True, False):
        r = _place_beside_edge(scene, region, text, a, b, +1, (PAIR_TINY,), PAIR_FRACS, offsets=(0.3, LABEL_GAP, 1.2),
                               soft=soft, accept=accept)
        if r:
            return hit(r, "face-tiny", soft)
        if flap_region is not None:
            r = _place_beside_edge(scene, flap_region, text, a, b, -1, (PAIR_TINY,), PAIR_FRACS,
                                   offsets=(0.2, 0.5, 1.0, 1.6), soft=soft, accept=accept)
            if r:
                return hit(r, "flap-tiny", soft)
    if not far or budget is None or budget["far"] <= 0:
        return None
    budget["far"] -= 1
    r = _place_leader(scene, text, a, b, ra, False, outside, sizes=(PAIR_TINY,), radius=LEADER_RADIUS_FAR,
                      accept=accept, raw=ra_raw)
    if r:
        return hit(r, "leader-tiny", False, r[5], r[6])
    r = _place_leader(scene, text, a, b, ra, False, outside, accept=accept, exact=True, raw=ra_raw)
    if r:
        return hit(r, "leader", False, r[5], r[6])
    return None


PAIR_LABEL_RETRIES = 3
RETRY_MAX = 20        # more unlabelled pairs than this on a sheet: relabelling would not save them, skip it
FAR_BUDGET = 60       # wide/exact leader searches per sheet (a crowded sheet would spend minutes otherwise)
FINAL_MAX = 6         # pairs per sheet that get the dense final search ...
FINAL_SEARCHES = 16   # ... and dense searches per sheet in all (lifting labels repeats a search)
LIFT_MAX = 3          # lift labels only when at most this many pairs are left unlabelled


def _side_accept(todo_item, partners):
    """Veto a spot that lies nearer the other side of the same pair (a slit: both sides on one island),
    so a reader, and labels.json, attribute the label to the side it was placed for."""
    _, p, i, isl, a, b = todo_item
    other = partners.get((p["id"], 1 - i))
    if other is None or other[3] != isl:
        return None
    pa, pb = np.asarray(a, float), np.asarray(b, float)
    qa_, qb = np.asarray(other[4], float), np.asarray(other[5], float)

    def gap(pt, u, v):
        d = v - u
        t = float(np.clip((pt - u) @ d / max(float(d @ d), 1e-12), 0.0, 1.0))
        return float(np.hypot(*(u + t * d - pt)))

    def ok(poly, anchor):
        pt = np.asarray(anchor, float)
        return gap(pt, pa, pb) <= gap(pt, qa_, qb) - 1e-6
    return ok


def _grow_pair_labels(scene, chosen, crowded, regions_for):
    """Enlarge labels placed at the minimum size where the room allows (first sides, longest edges first).

    The largest size is tried first; if it does not fit, sizes are tried upwards one step at a time and growth
    stops at the first size that does not fit.
    Beside-edge labels search their edge again; leader labels grow around their centre (or pushed up to 2.4 mm
    further from the edge) and get a new leader. Only the shapely obstacles are consulted (the raster is no
    longer needed).
    """
    order = sorted(chosen, key=lambda c: (c["second"], -c["item"][0], c["item"][1]["id"]))

    def sizes_above(c):
        if c["res"]["method"].startswith("leader"):
            steps = LEADER_SIZES
        elif crowded or c["item"][0] < 6.0:
            steps = PAIR_SMALL
        else:
            steps = PAIR_SIZES + PAIR_SMALL
        return sorted(sz for sz in set(steps) if sz > c["res"]["size"] + 1e-9)

    def request(c, size):
        (_, p, _, _, a, b), res = c["item"], c["res"]
        face, flap, _ = regions_for(c["item"])
        on_flap = res["method"].startswith("flap")
        return (flap if on_flap else face, p["id"], a, b, -1 if on_flap else +1, size, PAIR_FRACS,
                FLAP_OFFSETS if on_flap else BESIDE_OFFSETS, res["soft"])

    # the sizes the loop below will most likely try, for every label at once: the largest, then upwards
    # as long as the previous one has a spot
    wave = [(c, sz[-1:] + sz[:-1]) for c in order if not c["res"]["method"].startswith("leader")
            for sz in [sizes_above(c)] if sz]
    k = 0
    while wave:
        _fill_beside(scene, [request(c, sz[k]) for c, sz in wave])
        wave = [(c, sz) for c, sz in wave if k + 1 < len(sz)
                and (k == 0) != any(scene.beside[_beside_key(*request(c, sz[k]))])]
        k += 1
    for c in order:
        res, item = c["res"], c["item"]
        _, p, i, isl, a, b = item
        method = res["method"]
        text = p["id"]
        bigger = sizes_above(c)
        if not bigger:
            continue
        scene.remove_boxes([res["poly"]] + ([c["leader_box"]] if c.get("leader_box") is not None else []))
        face, flap, ra = regions_for(item)
        on_flap = method.startswith("flap")
        region = flap if on_flap else face
        # the largest size first (roomy spots settle at once), else upwards from the smallest
        tries = [bigger[-1]] + bigger[:-1] if len(bigger) > 1 else bigger
        for k, size in enumerate(tries):
            new = None
            if method.startswith("leader"):
                # around the centre, or pushed away from the start (the label sat as close as it could)
                cx, cy = res["poly"].centroid.x, res["poly"].centroid.y
                e, s_ = res["start"]
                u = np.array([cx - s_[0], cy - s_[1]])
                u = u / max(float(np.hypot(*u)), 1e-9)
                for push in (0.0, 0.5, 1.0, 1.6, 2.4):
                    ax_, ay_ = anchor_for_center(text, size, cx + u[0] * push, cy + u[1] * push, res["rot"])
                    poly = _box_poly(text, size, ax_, ay_, res["rot"])
                    if not scene.free(poly, ra, res["soft"]) or (c["accept"] and not c["accept"](poly, (ax_, ay_))):
                        continue
                    q = _leader_ok(scene, ra, res["soft"], s_, poly)
                    if q is not None:
                        new = dict(res, x=ax_, y=ay_, size=size, poly=poly, leader=_leader_path(e, s_, q))
                        break
            elif region is not None:
                offs = FLAP_OFFSETS if on_flap else BESIDE_OFFSETS
                r = _place_beside_edge(scene, region, text, a, b, -1 if on_flap else +1, (size,), PAIR_FRACS,
                                       offsets=offs, soft=res["soft"], accept=c["accept"])
                if r:
                    new = dict(res, x=r[0], y=r[1], size=r[2], rot=r[3], poly=r[4])
            if new is not None:
                res = new
                if k == 0:
                    break
            elif k > 0:
                break
        c["res"] = res
        c["leader_box"] = res["leader"].buffer(0.1) if res["leader"] is not None else None
        scene.add_box(res["poly"], paint=False)
        if c["leader_box"] is not None:
            scene.add_box(c["leader_box"], paint=False)


def _final_search(scene, missing, by_pair, chosen, done, region_all, accepts, put, try_side, lift=True,
                  plain_done=()):
    """Pairs still without any label: the dense search of _place_leader_final. If it fails, labels near the
    edge are lifted and the search repeated: first only second-side labels (their pair keeps its other label),
    then every label, but that is kept only if each lifted first-side label finds a new spot. Lifted labels are
    put back where they still fit. Trades PAIR_HALF_LABELED warnings for a PAIR_UNLABELED error.
    ``lift`` False: the plain search only; ``plain_done``: pairs whose plain search already failed on this state."""
    left = [FINAL_SEARCHES]

    def search(item):
        if left[0] <= 0:
            return None
        left[0] -= 1
        _, p, i, isl, a, b = item
        ra, outside, raw = region_all(isl)
        return _place_leader_final(scene, p["id"], a, b, ra, raw, outside)

    def commit(item, r):
        # the label counts for the side it lies nearest to (both sides of a slit sit on one island)
        for other in by_pair[item[1]["id"]]:
            if other is not item and other[3] == item[3] and not accepts[(item[1]["id"], item[2])](r[4], r[:2]):
                item = other
        put(chosen, done, item, {"x": r[0], "y": r[1], "size": r[2], "rot": r[3], "poly": r[4],
                                 "method": "leader-tiny", "leader": r[5], "soft": False, "start": r[6]}, False)

    def with_lift(item, lift):
        saved = (list(scene.placed), set(scene.painted), scene.occ.copy(), list(chosen), set(done))
        gone = [g for c in lift for g in (c["res"]["poly"], c["leader_box"]) if g is not None]
        scene.remove_boxes(gone)
        scene.repaint()
        for c in lift:
            chosen.remove(c)
            done.discard((c["item"][1]["id"], c["item"][2]))
        r = search(item)
        ok = r is not None
        if ok:
            commit(item, r)
            for c in sorted(lift, key=lambda c: c["second"]):
                res = try_side(c["item"], "all", far=not c["second"])
                if res:
                    put(chosen, done, c["item"], res, c["second"])
                elif not c["second"]:
                    pid = c["item"][1]["id"]
                    if not any((pid, it[2]) in done for it in by_pair.get(pid, [c["item"]])):
                        ok = False
                        break
        if not ok:
            scene.placed[:], scene.painted, scene.occ = saved[0], saved[1], saved[2]
            chosen[:], done.clear()
            done.update(saved[4])
            chosen[:] = saved[3]
        return ok

    for pid in missing:
        items = by_pair[pid]
        if pid not in plain_done:
            hit = next(((it, r) for it in items for r in [search(it)] if r is not None), None)
            if hit is not None:
                commit(*hit)
                continue
        if not lift:
            continue
        for only_second in (True, False):
            placed = False
            for item in items:
                a, b = item[4], item[5]
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                lift = [c for c in chosen if (c["second"] or not only_second)
                        and abs(c["res"]["poly"].centroid.x - mx) < 14 and abs(c["res"]["poly"].centroid.y - my) < 14]
                if lift and with_lift(item, lift):
                    placed = True
                    break
            if placed:
                break


def _place_pair_labels(scene, todo, prepared_regions, flap_polys, region_all, crowded, warnings, page,
                       thorough=True):
    """Pair labels for one sheet; returns text/leader primitives and adds LABEL_OMITTED warnings.

    Goal: every pair shows its ID on at least one side, then on both, then as big as the room allows.
    Every label is placed at the minimum size first (PAIR_MIN, PAIR_TINY as last resort). Stages per attempt:
    (1) pairs that failed an earlier attempt, full method chain, before anything else;
    (2) every other pair, one side, only beside the edge (face or flap), shortest edges first, so far-reaching
        leaders cannot steal the natural spot of another pair;
    (3) pairs still without a label: leaders, fold crossing, tiny text;
    (4) the remaining sides, full chain.
    When a pair stays unlabelled the sheet is relabelled with it moved to stage 1 (at most
    ``PAIR_LABEL_RETRIES`` attempts, and only if it fits on the sheet without the other pair labels); the
    attempt with the fewest unlabelled pairs, then sides, is kept. Then the labels grow (_grow_pair_labels).
    ``thorough`` False (the unfold preview, which is not printed): one attempt, no wide or exact searches.
    Count limits (RETRY_MAX, FAR_BUDGET, FINAL_MAX) keep a hopelessly crowded sheet from taking minutes.
    """
    from shapely.prepared import prep
    partners = {(it[1]["id"], it[2]): it for it in todo}
    by_pair: dict = {}
    for item in todo:
        by_pair.setdefault(item[1]["id"], []).append(item)
    pair_order = list(by_pair)
    flap_prep: dict = {}
    accepts = {(it[1]["id"], it[2]): _side_accept(it, partners) for it in todo}

    def regions_for(item):
        _, p, i, isl, a, b = item
        key = (p["id"], i)
        if key in flap_polys and key not in flap_prep:
            flap_prep[key] = prep(flap_polys[key])
        return prepared_regions[isl], flap_prep.get(key), region_all(isl)[0]

    def try_side(item, stage, far=True):
        far = far and thorough
        _, p, i, isl, a, b = item
        face, flap, _ = regions_for(item)
        return _place_pair_label(scene, p["id"], a, b, face, flap, lambda isl=isl: region_all(isl), stage,
                                 accepts[(p["id"], i)], far, budget)

    wanted = []
    for item in todo:
        _, p, i, _, a, b = item
        face, flap, _ = regions_for(item)
        wanted.append([(face, p["id"], a, b, +1, PAIR_MIN, PAIR_FRACS, BESIDE_OFFSETS, True)])
        if flap is not None:
            wanted[-1].append((flap, p["id"], a, b, -1, PAIR_MIN, PAIR_FRACS, FLAP_OFFSETS, True))
    scene.freeze_placed()
    _fill_first_beside(scene, wanted)
    base = (len(scene.placed), scene.occ.copy())
    budget = {"far": FAR_BUDGET}

    def put(chosen, done, item, res, second):
        done.add((item[1]["id"], item[2]))
        scene.add_box(res["poly"])
        lb = None
        if res["leader"] is not None:
            lb = res["leader"].buffer(0.1)
            scene.add_box(lb, paint=False)
        chosen.append({"item": item, "res": res, "leader_box": lb, "second": second,
                       "accept": accepts[(item[1]["id"], item[2])]})

    def unlabelled(done):
        return [pid for pid in pair_order if not any((pid, it[2]) in done for it in by_pair[pid])]

    def home(pid):
        # a pair split over two sheets is chased (retries, final search) on the sheet of its side 0 only
        return any(it[2] == 0 for it in by_pair[pid])

    first: list = []
    best = None
    for attempt in range(PAIR_LABEL_RETRIES if thorough else 1):
        if attempt:
            del scene.placed[base[0]:]
            scene.occ = base[1].copy()
        chosen: list = []
        done: set = set()

        def one_side(pids, stage):
            for pid in pids:
                if any((pid, it[2]) in done for it in by_pair[pid]):
                    continue
                for item in by_pair[pid]:
                    res = try_side(item, stage)
                    if res:
                        put(chosen, done, item, res, False)
                        break

        rest = [pid for pid in pair_order if pid not in set(first)]
        one_side(first, "all")
        one_side(rest, "direct")
        one_side(rest, "fallback")
        for item in todo:
            if (item[1]["id"], item[2]) not in done:
                res = try_side(item, "all", far=False)
                if res:
                    put(chosen, done, item, res, True)
        tried: set = set()
        missing = [pid for pid in unlabelled(done) if home(pid)]
        if thorough and 0 < len(missing) <= RETRY_MAX:
            # the dense search often saves a pair outright, cheaper than relabelling the sheet
            tried = set(missing[:FINAL_MAX])
            _final_search(scene, missing[:FINAL_MAX], by_pair, chosen, done, region_all, accepts, put, try_side,
                          lift=False)
        score = (len(unlabelled(done)), len(todo) - len(done))
        if best is None or score < best[0]:
            best = (score, chosen, done, list(scene.placed), scene.occ.copy(), set(scene.painted), tried)
        missing = [pid for pid in unlabelled(done) if home(pid)]
        if not missing or len(missing) > RETRY_MAX or not thorough or attempt == PAIR_LABEL_RETRIES - 1:
            break
        # a retry only helps a pair that fits on the sheet once the other pair labels are gone
        state = (list(scene.placed), scene.occ.copy())
        del scene.placed[base[0]:]
        scene.occ = base[1].copy()
        hopeful = [pid for pid in missing if pid not in first
                   and any(try_side(item, "all") for item in by_pair[pid])]
        scene.placed[:], scene.occ = state
        if not hopeful:
            break
        first = first + hopeful
    _, chosen, done, placed, occ, painted, tried = best
    scene.placed[:] = placed
    scene.occ, scene.painted = occ, painted
    if thorough:
        rest = [pid for pid in unlabelled(done) if home(pid)]
        _final_search(scene, rest[:FINAL_MAX], by_pair, chosen, done, region_all, accepts, put, try_side,
                      lift=len(rest) <= LIFT_MAX, plain_done=tried)
    _grow_pair_labels(scene, chosen, crowded, regions_for)
    out: list = []
    for c in sorted(chosen, key=lambda c: (c["item"][1]["id"], c["item"][2])):
        _, p, i, isl, a, b = c["item"]
        res = c["res"]
        t = _text_prim("label_pair", p["id"], res["size"], res["x"], res["y"], res["rot"], island=isl, pair=p["id"],
                       edge=p["edge"], side=i)
        t["method"] = res["method"]
        out.append(t)
        if res["leader"] is not None:
            pts = list(res["leader"].coords)
            for u, v in zip(pts[:-1], pts[1:]):
                if math.hypot(v[0] - u[0], v[1] - u[1]) > 1e-6:
                    out.append(_line_prim("leader", u, v, "flap", island=isl, pair=p["id"], edge=p["edge"], side=i))
    for _, p, i, isl, a, b in todo:
        if (p["id"], i) not in done:
            warnings.append(warn("LABEL_OMITTED", f"No room for the label of glue pair {p['id']} on island {isl}.",
                                 pair=p["id"], island=isl, edge=p["edge"], side=i, page=page))
    return out


def _place_island_label(scene, region, text):
    for soft in (True, False):
        res = _place_island_label_in(scene, region, text, soft)
        if res:
            return res
    return None


def _place_island_label_in(scene, region, text, soft):
    from shapely.ops import polylabel
    from shapely.prepared import prep
    obst = scene.lines_geom(soft)
    free = region.difference(obst) if obst is not None else region
    pieces = [g for g in getattr(free, "geoms", [free]) if g.geom_type == "Polygon" and g.area > 1.0]
    scored = []
    for g in pieces:
        try:
            p = polylabel(g, tolerance=0.15)
        except Exception:  # noqa: BLE001
            continue
        scored.append((g.boundary.distance(p), p, g))
    scored.sort(key=lambda r: -r[0])
    scored = [(dist, pole, prep(g)) for dist, pole, g in scored[:4]]
    grids: dict = {}

    def grid(k):
        """The pole, then the 400 grid points nearest to it."""
        if k not in grids:
            _, pole, g = scored[k]
            x0, y0, x1, y1 = g.context.bounds
            step = max(1.5, max(x1 - x0, y1 - y0) / 30)
            gx, gy = np.meshgrid(np.arange(x0, x1 + step, step), np.arange(y0, y1 + step, step))
            gx, gy = gx.ravel(), gy.ravel()
            # float_power, not **: arrays square by multiplying, scalars call pow, and the last bit decides ties
            near = np.argsort(np.float_power(gx - pole.x, 2.0) + np.float_power(gy - pole.y, 2.0), kind="stable")[:400]
            grids[k] = np.append(pole.x, gx[near]), np.append(pole.y, gy[near])
        return grids[k]

    for size in ISLAND_SIZES:
        for rot in (0.0, 90.0):
            for i, (dist, pole, g) in enumerate(scored):
                cx, cy = grid(i) if dist < size * 0.8 else (np.array([pole.x]), np.array([pole.y]))
                X, Y, polys = _boxes_at(text, size, cx, cy, rot)
                for k in scene.clear_of_lines(polys, g, soft):
                    if not scene.hits_placed(polys[k]):
                        return float(X[k]), float(Y[k]), size, rot, polys[k]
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

    label = f"{name} - page {page}/{n_pages}" if name else f"page {page}/{n_pages}"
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
        note = "Print at 100% (Actual size), do not use Fit to page"
        avail = label_left - ruler_end - 8
        ns = 2.6
        while ns > 1.8 and (lambda q: q[2] - q[0])(text_extents(note, ns)) > avail:
            ns -= 0.1
        if (lambda q: q[2] - q[0])(text_extents(note, ns)) > avail:
            note = "Print at 100%, no Fit to page"
        q = text_extents(note, ns)
        nx = ruler_end + 6
        ax_, ay_ = anchor_for_center(note, ns, nx + (q[2] - q[0]) / 2, yl, 0.0)
        prims.append(_text_prim("legend", note, ns, ax_, ay_, 0.0, page=page))
        # line legend
        yg = m + 9.0
        x = m + 1.0
        items = [("cut", "Cut line"), ("mountain", "Mountain fold"), ("valley", "Valley fold"),
                 ("flap", "Glue flap (cut along outline)")]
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
                              "island": isl, "pair": p["id"], "edge": p["edge"], "side": i})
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
    furniture_given = furniture is not None    # a printed sheet, not the unfold preview
    furniture = furniture or []
    scene.add_lines([(ln["a"], ln["b"], ln["width_mm"], ln["role"] in ("mountain", "valley"))
                     for ln in lines + [f for f in furniture if f["type"] == "line"]])
    scene.init_raster(W, H)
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
            warnings.append(warn("LABEL_OMITTED", f"No room for the label of island {isl}.", island=isl, page=page))
            continue
        x, y, size, rot, poly = res
        scene.add_box(poly)
        texts.append(_text_prim("label_island", isl, size, x, y, rot, island=isl))

    flap_polys = {(f["pair"], f["side"]): Polygon(f["points"]).buffer(0.002, join_style=2)
                  for f in fills if "side" in f}
    own_flaps: dict[str, list] = {}
    for f in fills:
        own_flaps.setdefault(f["island"], []).append(Polygon(f["points"]))
    all_regions: dict = {}

    def region_all(isl):
        if isl not in all_regions:
            geom = unary_union([regions[isl]] + own_flaps.get(isl, [])).buffer(0.002, join_style=2)
            import shapely
            raw = geom.buffer(0)
            shapely.prepare(raw)
            all_regions[isl] = (prep(geom), scene.region_mask(isl, geom), raw)
        return all_regions[isl]

    todo = []
    for p in unfold["pairs"]:
        for i, sd in enumerate(p["sides"]):
            if sd["island"] in xf:
                a, b = at(sd["island"], sd["a"]), at(sd["island"], sd["b"])
                todo.append((math.hypot(b[0] - a[0], b[1] - a[1]), p, i, sd["island"], a, b))
    # big labels everywhere would not fit on a crowded sheet: demand = every side at ~11 mm2
    area = sum(regions[k].area for k in xf) + sum(Polygon(f["points"]).area for f in fills)
    crowded = len(todo) * 11.0 > 0.3 * max(area, 1.0)
    todo.sort(key=lambda r: (r[0], r[1]["id"], r[2]))   # short edges first: they have the fewest options
    texts += _place_pair_labels(scene, todo, prepared_regions, flap_polys, region_all, crowded, warnings, page,
                                thorough=furniture_given)

    if edge_labels:
        named = [e for e in unfold["edges"] if e["kind"] != "boundary" and e["sides"]
                 and (e["kind"] != "fold" or (e["visible"] and e["fold"] in ("mountain", "valley")))]
        chains = [[(prepared_regions[s["island"]], e["id"], at(s["island"], s["a"]), at(s["island"], s["b"]),
                    side, size, EDGE_FRACS, EDGE_OFFSETS, True)
                   for s in (e["sides"][:1] if e["kind"] == "fold" else e["sides"]) if s["island"] in xf
                   for side in ((+1, -1) if e["kind"] == "fold" else (+1,)) for size in EDGE_SIZES] for e in named]
        scene.freeze_placed()
        _fill_first_beside(scene, [c for c in chains if c])
        for e in named:
            done = False
            for s in e["sides"]:
                if s["island"] not in xf:
                    continue
                a, b = at(s["island"], s["a"]), at(s["island"], s["b"])
                for side in ((+1, -1) if e["kind"] == "fold" else (+1,)):
                    res = _place_beside_edge(scene, prepared_regions[s["island"]], e["id"], a, b, side, EDGE_SIZES,
                                             EDGE_FRACS, offsets=EDGE_OFFSETS)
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


def halo_primitives(prims: list[dict]) -> tuple[list[dict], list[dict]]:
    """What keeps the line work legible on artwork: (white lines, texts to outline in white), to be drawn
    between the artwork and the line work.

    Folds and leaders get a rim on both sides, with the dashes of the line itself. A cut line gets it only on
    its outer side (right of a->b), so nothing white is left on the piece once it is cut out (unless another
    cut side lies flush against it).
    """
    lines = []
    for p in prims:
        if p["type"] != "line":
            continue
        if p["role"] in ("mountain", "valley", "leader") or p.get("hint"):
            lines.append(dict(p, role="halo", width_mm=p["width_mm"] + 2 * HALO_MM))
        elif p["role"] == "cut":
            (ax, ay), (bx, by) = p["a"], p["b"]
            L = math.hypot(bx - ax, by - ay)
            if L < 1e-9:
                continue
            off = p["width_mm"] / 2 + HALO_MM / 2
            ox, oy = (by - ay) / L * off, (ax - bx) / L * off
            lines.append(dict(p, role="halo", width_mm=HALO_MM, a=[ax + ox, ay + oy], b=[bx + ox, by + oy]))
    return lines, [p for p in prims if p["type"] == "text" and p["role"] in HALO_TEXTS]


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

def _save_png(path: Path, pixels, dpi: float, meta: dict | None) -> None:
    import os
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    info = PngInfo()
    for k, v in (meta or {}).items():
        info.add_text(k, v)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp.png")
    try:
        Image.fromarray(pixels).save(tmp, format="PNG", compress_level=1, pnginfo=info, dpi=(dpi, dpi))
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _in_thread(fn, *args):
    """Start ``fn(*args)`` in a thread; the returned function waits for it and gives its result or exception."""
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(1)
    job = pool.submit(fn, *args)
    pool.shutdown(wait=False)
    return job.result


def draw_png(prims: list[dict], path: Path, W: float, H: float, *, dpi: float = PREVIEW_DPI,
             paper: bool = True, margin: float | None = None, grid: bool = True,
             meta: dict | None = None, jobs: list | None = None, artwork=None) -> tuple[int, int]:
    """Draw ``prims`` to a PNG. ``artwork``: RGBA image of exactly the size of the PNG, put over the flap fill
    and under the line work. With ``jobs`` the encoding (zlib, no GIL) runs in a thread that is appended to
    the list as a function to call for its result; the file is complete once that returns."""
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
        if artwork is not None:
            from matplotlib.image import AxesImage
            im = AxesImage(ax, extent=(0, nx * 25.4 / dpi, 0, ny * 25.4 / dpi), origin="upper",
                           interpolation="nearest", zorder=3.2)
            im.set_data(np.asarray(artwork))
            ax.add_image(im)
            rims, texts = halo_primitives(prims)
            for p in rims:
                ls = (0, tuple(d * pt for d in p["dash"])) if p["dash"] else "solid"
                ax.add_collection(LineCollection([[p["a"], p["b"]]], colors="white", linewidths=p["width_mm"] * pt,
                                                 linestyles=[ls], capstyle="butt", zorder=3.4))
            outlines = [text_path(p["text"], p["size_mm"], p["x"], p["y"], p["rotation_deg"]) for p in texts]
            ax.add_collection(PathCollection([q for q in outlines if q is not None], facecolors="white",
                                             edgecolors="white", linewidths=2 * TEXT_HALO_MM * pt,
                                             joinstyle="round", zorder=3.6))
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
        fig.canvas.draw()
        pixels = np.asarray(fig.canvas.buffer_rgba()).copy()
    if jobs is None:
        _save_png(path, pixels, dpi, meta)
    else:
        jobs.append(_in_thread(_save_png, path, pixels, dpi, meta))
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


class _Artwork:
    """The artwork settings and source of one run."""

    def __init__(self, paths, dpi: int, bleed_mm: float):
        import artwork
        self._module = artwork
        self.source = artwork.Source(paths)
        self.dpi, self.bleed_mm = dpi, bleed_mm
        self.key = [_file_key(artwork.__file__), dpi, bleed_mm, self.source.hash]

    def page(self, unfold: dict, layout: dict, number: int, dpi: float):
        """(image or None, warnings) of one sheet."""
        return self._module.page_artwork_report(self.source, unfold, layout, number, dpi, self.bleed_mm)


def _artwork_source(paths, warnings: list[dict]) -> _Artwork | None:
    """The artwork to preview, None when it is off. Without usable UVs: line work only and a NO_UV warning."""
    import artwork
    active = artwork.active_settings(common.load_state(paths))
    if active is None:
        return None
    try:
        return _Artwork(paths, *active)
    except UnfoldError as err:
        if err.code != "NO_UV":
            raise
        warnings.append(warn("NO_UV", f"{err.message} The preview shows line work only.", **err.details))
        return None


def label_report(unfold: dict, layout: dict, page: int, prims: list[dict]) -> dict:
    """{"pairs": {id: {sides, on_page, methods}}, "islands": {id: bool}} for the print variant of one page."""
    on_page = {pl["island"] for pl in layout["placements"] if pl["page"] == page}
    got = {(t["pair"], t["side"]): t.get("method") for t in prims if t["type"] == "text" and t["role"] == "label_pair"}
    pairs = {}
    for q in unfold["pairs"]:
        flags = [sd["island"] in on_page for sd in q["sides"]]
        if not any(flags):
            continue
        methods = [got.get((q["id"], i)) if flags[i] else None for i in range(len(q["sides"]))]
        pairs[q["id"]] = {"sides": [m is not None for m in methods], "on_page": flags, "methods": methods}
    done = {t["island"] for t in prims if t["type"] == "text" and t["role"] == "label_island"}
    return {"pairs": pairs, "islands": {i: i in done for i in sorted(on_page)}}


def write_labels(paths, layout: dict, per_page: dict) -> str:
    common.write_json(paths.labels, {
        "version": 1, "layout_hash": common.file_hash(paths.layout),
        "pages": {str(k): per_page[k] for k in sorted(per_page)}})
    return paths.rel(paths.labels)


def _code_key() -> str:
    import hashlib
    import matplotlib
    h = hashlib.sha256(Path(__file__).read_bytes())
    h.update(matplotlib.__version__.encode())
    return h.hexdigest()


def _file_key(path) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _content_key(code: str, *parts) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps([code, *parts], sort_keys=True, default=str).encode()).hexdigest()


def _cached(path: Path, key: str):
    """(warnings, labels) stored in a PNG drawn from identical inputs by identical code, else None."""
    import json
    if not path.is_file():
        return None
    try:
        from PIL import Image
        with Image.open(path) as im:
            hit = im.info.get("unfold-key") == key
        if hit:
            # Reused as is: mark it current, or status would call it older than layout.json.
            path.touch()
            with Image.open(path) as im:
                return json.loads(im.info.get("unfold-warnings", "[]")), json.loads(im.info.get("unfold-labels", "null"))
    except Exception:  # noqa: BLE001
        return None
    return None


def _meta(key: str, warnings: list[dict], labels=None) -> dict:
    import json
    return {"unfold-key": key, "unfold-warnings": json.dumps(warnings, ensure_ascii=False),
            "unfold-labels": json.dumps(labels)}


def run(name: str, which: str = "auto") -> dict:
    if which not in ("auto", "unfold", "pages"):
        raise UnfoldError("BAD_ARGUMENT", f"Invalid which value: {which!r} (auto|unfold|pages).", {"which": which})
    paths = common.get_paths(name)
    if not paths.unfold.is_file():
        raise UnfoldError("NOT_UNFOLDED", "work/unfold.json is missing: run /unfold first.", {})
    unfold = common.read_json(paths.unfold)
    code = _code_key()
    warnings: list[dict] = []
    files: list[str] = []
    summary: dict = {}
    jobs: list = []           # PNGs still being written

    if which in ("auto", "unfold"):
        stale = paths.normalized.is_file() and unfold.get("mesh_hash") not in (None, common.file_hash(paths.normalized))
        if stale and which == "auto":
            warnings.append(warn("UNFOLD_STALE", "unfold.json is older than normalized.obj; skipping unfold_preview.png."))
        else:
            pls, W, H = unpacked_layout(unfold)
            dpi = min(PREVIEW_DPI, MAX_UNFOLD_PX * 25.4 / max(W, H))
            key = _content_key(code, "unfold", unfold)
            hit = _cached(paths.unfold_preview, key)
            if hit is None:
                prims, w = _build(unfold, pls, W=W, H=H, furniture=None, edge_labels=True)
                draw_png(prims, paths.unfold_preview, W, H, dpi=dpi, paper=False, grid=True, meta=_meta(key, w),
                         jobs=jobs)
            else:
                w = hit[0]
            nx, ny = max(1, round(W * dpi / 25.4)), max(1, round(H * dpi / 25.4))
            warnings += w
            files.append(paths.rel(paths.unfold_preview))
            summary["unfold_preview"] = {"size_px": [nx, ny], "dpi": round(dpi, 1), "canvas_mm": [round(W, 1), round(H, 1)]}

    if which in ("auto", "pages"):
        layout, problem = _fresh_layout(paths, unfold)
        if problem == "missing":
            if which == "pages":
                raise UnfoldError("NOT_PACKED", "work/layout.json is missing: run /pack first.", {})
        elif problem == "stale":
            if which == "pages":
                raise UnfoldError("LAYOUT_STALE", "layout.json is older than unfold.json: re-run /pack.", {})
            warnings.append(warn("LAYOUT_STALE", "layout.json is older than unfold.json; skipping page images."))
        else:
            W, H = float(layout["paper"]["width_mm"]), float(layout["paper"]["height_mm"])
            n_pages = len(layout["pages"])
            summary["pages"] = n_pages
            per_page: dict = {}
            art = _artwork_source(paths, warnings)
            missing: list[dict] = []
            for pg in layout["pages"]:
                n = pg["number"]
                on_page = {pl["island"] for pl in layout["placements"] if pl["page"] == n}
                key = _content_key(
                    code, "page", name, n, n_pages, layout["paper"], layout.get("margin_mm"),
                    [pl for pl in layout["placements"] if pl["page"] == n],
                    [i for i in unfold["islands"] if i["id"] in on_page],
                    [e for e in unfold["edges"] if any(sd["island"] in on_page for sd in e["sides"])],
                    [q for q in unfold["pairs"] if any(sd["island"] in on_page for sd in q["sides"])],
                    *([] if art is None else ["artwork", art.key, layout.get("padding_mm")]))
                hit = _cached(paths.page_png(n), key)
                if hit is None or hit[1] is None:
                    prims, w = build_page(unfold, layout, n, name)
                    rep = label_report(unfold, layout, n, prims)
                    image = None
                    if art is not None:
                        image, extra = art.page(unfold, layout, n, PREVIEW_DPI)
                        w = w + extra
                    draw_png(prims, paths.page_png(n), W, H, margin=float(layout.get("margin_mm", 10.0)),
                             meta=_meta(key, w, rep), jobs=jobs, artwork=image)
                else:
                    w, rep = hit
                per_page[n] = rep
                for one in w:                      # a missing image concerns every sheet: report it once
                    if one["code"] != "TEXTURE_MISSING":
                        warnings.append(one)
                    elif one not in missing:
                        missing.append(one)
                files.append(paths.rel(paths.page_png(n)))
            warnings += missing
            for old in paths.work.glob("page_*.png"):
                try:
                    k = int(old.stem.split("_")[1])
                except (IndexError, ValueError):
                    continue
                if k > n_pages:
                    old.unlink()
            files.append(write_labels(paths, layout, per_page))
            summary["pair_sides_unlabeled"] = sum(1 for r in per_page.values() for q in r["pairs"].values()
                                                  for ok, on in zip(q["sides"], q["on_page"]) if on and not ok)
    for finish in jobs:
        finish()
    if not files:
        raise UnfoldError("NOTHING_TO_RENDER", "Nothing to render: run /unfold and /pack first.", {})
    summary["labels_omitted"] = sum(1 for w in warnings if w["code"] == "LABEL_OMITTED")
    return {"project": name, "summary": summary, "warnings": warnings, "files": files}


def _main(argv: list[str]) -> dict:
    ap = argparse.ArgumentParser(prog="render_preview.py", description="Render preview images of the islands and pages.")
    ap.add_argument("name")
    ap.add_argument("--which", choices=["auto", "unfold", "pages"], default="auto")
    args = ap.parse_args(argv)
    return run(args.name, args.which)


main = common.cli("render_preview", _main)

if __name__ == "__main__":
    sys.exit(main())
