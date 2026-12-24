"""Pack the islands of work/unfold.json onto sheets and write work/layout.json.

Contract: docs/CONTRACT.md sections 4, 6, 7, 10.  Outline:

* Footprint of an island = its triangles + its visible (not hidden) flaps.  Islands are
  nested by their true shape: ``padding_mm`` is the minimum distance between two
  footprint polygons on a page, bounding boxes may overlap, and a small island may sit
  in the concave space of a bigger one.
* Search: every page is a raster of cells of size ``r`` mm (0.5 mm when the work budget
  allows, coarser for big models).  The raster is conservative: a cell is marked for an
  island when it may contain a point of the footprint, and blocked around a placed
  island when its centre lies within padding + half a cell diagonal of the footprint,
  so a raster-free position is a true-geometry-free position.  All free positions of an
  island on a page come from one FFT correlation; greedy first-fit over pages (fewest
  pages first), bottom-left style position rules inside a page, several item orders and
  rules within a deterministic work budget; best = fewest pages, then most compact.
* Rotations per island: 0/90/180/270, the four minimum-area-rectangle angles and the
  four angles that align the longest hull edge with the page axes; a finer angle search
  when none of those fits the printable area (unfold guarantees that one exists).
* Every final automatic placement is checked again with exact geometry (shapely distance
  between true polygons >= padding, inside the printable rectangle, out of the furniture
  strip); a placement failing that check (never expected) is moved to a page of its own.
* The furniture strip (bottom of the sheet) is never used by automatic packing.
* Locked islands (state.overrides.islands, matched by exact face set) are placed
  exactly as given.  They only warn (OUT_OF_MARGIN, ISLAND_OVERLAP, measured on the
  true footprint polygons); automatic islands keep their distance from them.
* Everything is deterministic: same inputs, byte-identical layout.json.
* A failing run leaves state.json, unfold.json and layout.json as they were.
"""
from __future__ import annotations

import argparse
import copy
import math
import random
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import scipy.fft
import shapely
from shapely import affinity

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import EPS_AREA_MM2, UnfoldError, warn  # noqa: E402

SCRIPT = "pack_layout"

EPS = 1e-9                  # geometric tolerance of the packer (mm)
FIT_TOL_MM = 1e-9           # an island "fits" when its box is at most this much larger
MARGIN_TOL_MM = 1e-6        # OUT_OF_MARGIN tolerance
EXACT_TOL_MM = 1e-7         # final exact padding check: distance >= padding - this
MAX_PAGE = 99               # highest page number a lock may name
SEARCH_STEPS_DEG = (0.5, 0.05, 0.005)

RES_STEPS_MM = (0.5, 0.75, 1.0, 1.5)   # raster cell sizes, finest first
PROBE_RES_MM = 2.0          # cell size of the probe run that measures the work of one run
WORK_BUDGET = 2.0e8         # grid-cell operations per 10 islands (deterministic, not wall clock)
MIN_RUNS = 6                # the cell size is chosen so that about this many greedy runs fit
CALL_OPS = 2.0e4            # fixed overhead of one raster test, in cell operations
FFT_CACHE_BYTES = 256 << 20
RULES = ("top", "right", "bottom")
SHUFFLE_SEED = 20240601
SQRT_HALF = math.sqrt(0.5)
ARC = 1.0 / math.cos(math.pi / 32)   # GEOS round buffers (quad_segs=8) are inscribed polygons


# --------------------------------------------------------------------------
# Small geometry helpers
# --------------------------------------------------------------------------

def _cs(deg: float) -> tuple[float, float]:
    """cos/sin of an angle in degrees, exact for multiples of 90."""
    d = float(deg) % 360.0
    exact = {0.0: (1.0, 0.0), 90.0: (0.0, 1.0), 180.0: (-1.0, 0.0), 270.0: (0.0, -1.0)}
    if d in exact:
        return exact[d]
    r = math.radians(d)
    return math.cos(r), math.sin(r)


def _rotated(P: np.ndarray, deg: float) -> np.ndarray:
    c, s = _cs(deg)
    return np.stack([c * P[:, 0] - s * P[:, 1], s * P[:, 0] + c * P[:, 1]], axis=-1)


def _extents(points: np.ndarray, degs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Width and height of the bbox of ``points`` rotated by each angle (CCW, degrees)."""
    r = np.radians(np.asarray(degs, dtype=float))
    c, s = np.cos(r), np.sin(r)
    x = np.outer(points[:, 0], c) - np.outer(points[:, 1], s)
    y = np.outer(points[:, 0], s) + np.outer(points[:, 1], c)
    return x.max(0) - x.min(0), y.max(0) - y.min(0)


def _hull(points: np.ndarray) -> np.ndarray:
    if len(points) <= 3:
        return points
    c = shapely.get_coordinates(shapely.convex_hull(shapely.multipoints(points)))
    return c[:-1] if len(c) > 3 else (c if len(c) else points)


def _number(value, what: str, *, minimum: float = 0.0) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = math.nan
    if isinstance(value, bool) or not math.isfinite(v):
        raise UnfoldError("BAD_SETTING", f"Invalid {what} value: {value!r}.", {"setting": what})
    if v < minimum:
        raise UnfoldError(
            "BAD_SETTING", f"{what} must not be negative (got {v:g}).", {"setting": what, "value": v},
        )
    return v


def _place_geom(geom, rotation: float, tx: float, ty: float):
    c, s = _cs(rotation)
    return affinity.affine_transform(geom, [c, -s, s, c, tx, ty])


def _ring_edges(geom) -> np.ndarray:
    """(n, 4) array of x1, y1, x2, y2 over every ring of a (multi)polygon."""
    segs = []
    for part in shapely.get_parts(geom):
        if part.geom_type != "Polygon" or part.is_empty:
            continue
        for ring in (part.exterior, *part.interiors):
            c = np.asarray(ring.coords, dtype=float)
            if len(c) >= 2:
                segs.append(np.hstack([c[:-1], c[1:]]))
    return np.vstack(segs) if segs else np.zeros((0, 4))


def _rotate_edges(E: np.ndarray, deg: float, shift) -> np.ndarray:
    c, s = _cs(deg)
    out = np.empty_like(E)
    out[:, 0] = c * E[:, 0] - s * E[:, 1] - shift[0]
    out[:, 1] = s * E[:, 0] + c * E[:, 1] - shift[1]
    out[:, 2] = c * E[:, 2] - s * E[:, 3] - shift[0]
    out[:, 3] = s * E[:, 2] + c * E[:, 3] - shift[1]
    return out


def _scan(E: np.ndarray, ox: float, oy: float, r: float, ny: int, nx: int) -> np.ndarray:
    """Cells (ny, nx) of size r from (ox, oy) whose centre lies inside the rings E (even-odd)."""
    out = np.zeros((ny, nx), dtype=bool)
    if len(E) == 0 or ny <= 0 or nx <= 0:
        return out
    x1, y1, x2, y2 = E[:, 0], E[:, 1], E[:, 2], E[:, 3]
    lo, hi = np.minimum(y1, y2), np.maximum(y1, y2)
    i0 = np.clip(np.ceil((lo - oy) / r - 0.5), 0, ny).astype(np.int64)   # rows with lo <= yc < hi
    i1 = np.clip(np.ceil((hi - oy) / r - 0.5), 0, ny).astype(np.int64)
    n = i1 - i0
    keep = np.flatnonzero(n > 0)
    if len(keep) == 0:
        return out
    n = n[keep]
    rep = np.repeat(keep, n)
    start = np.repeat(np.cumsum(n) - n, n)
    rows = i0[rep] + (np.arange(len(rep)) - start)
    yc = oy + (rows + 0.5) * r
    t = (yc - y1[rep]) / (y2[rep] - y1[rep])
    x = x1[rep] + t * (x2[rep] - x1[rep])
    col = np.clip(np.floor((x - ox) / r - 0.5) + 1, 0, nx).astype(np.int64)  # first centre right of x
    acc = np.bincount(rows * (nx + 1) + col, minlength=ny * (nx + 1)).reshape(ny, nx + 1)
    return (np.cumsum(acc[:, :nx], axis=1) & 1).astype(bool)


# --------------------------------------------------------------------------
# Islands
# --------------------------------------------------------------------------

@dataclass
class Cand:
    angle: float          # degrees CCW, as written to layout.json
    w: float              # footprint bbox after rotation
    h: float
    rank: int             # 0 = multiple of 90, 1 = oblique
    fits: bool = True


@dataclass
class Item:
    index: int
    id: str
    faces: frozenset
    pts: np.ndarray                       # (n, 2) footprint corner points
    polys: list                           # shapely polygons: triangles + visible flaps
    hull: np.ndarray = None
    area: float = 0.0                     # area of the footprint union
    anchor_deg: float = 0.0               # unfold.json islands[].anchor_deg (0 when unfold does not write it)
    cands: list = field(default_factory=list)
    shapes: list = field(default_factory=list)
    _geom: object = None

    def geom(self):
        if self._geom is None:
            g = shapely.union_all([p if p.is_valid else shapely.make_valid(p) for p in self.polys])
            self._geom = g
        return self._geom


def _load_items(unfold: dict) -> list[Item]:
    flaps: dict[str, list] = {}
    for pair in unfold.get("pairs") or []:
        fl = pair.get("flap")
        if fl and not fl.get("hidden") and fl.get("polygon"):
            flaps.setdefault(fl.get("island"), []).append(np.asarray(fl["polygon"], dtype=float).reshape(-1, 2))
    items: list[Item] = []
    for k, isl in enumerate(unfold.get("islands") or []):
        rings = [np.asarray(t["points"], dtype=float).reshape(-1, 2) for t in isl.get("triangles") or []]
        rings += flaps.get(isl["id"], [])
        if not rings:
            raise UnfoldError("ISLAND_EMPTY", f"Island {isl['id']} has no geometry.", {"island": isl["id"]})
        pts = np.vstack(rings)
        polys = [shapely.Polygon(r) for r in rings]
        item = Item(k, isl["id"], frozenset(int(f) for f in isl.get("faces") or []), pts, polys)
        try:
            a = float(isl.get("anchor_deg") or 0.0)
            item.anchor_deg = a if math.isfinite(a) else 0.0
        except (TypeError, ValueError):
            item.anchor_deg = 0.0
        item.hull = _hull(pts)
        items.append(item)
    for it in items:
        it.area = float(it.geom().area)
    return items


# --------------------------------------------------------------------------
# Rotation candidates
# --------------------------------------------------------------------------

def _fine_search(hull: np.ndarray, pw: float, ph: float) -> list[Cand]:
    """Angles at which the hull fits pw x ph, widest slack first; the least overflowing one if none fits."""
    e = np.roll(hull, -1, axis=0) - hull
    e = e[np.hypot(e[:, 0], e[:, 1]) > 1e-9]
    edge = np.degrees(np.mod(-np.arctan2(e[:, 1], e[:, 0]), math.pi / 2)) if len(e) else np.zeros(0)
    edge = np.concatenate([edge, edge + 90.0])
    best_over = None
    for step in SEARCH_STEPS_DEG:
        angs = np.round(np.concatenate([np.arange(0.0, 180.0, step), edge % 180.0]), 6)
        angs = np.unique(angs)
        w, h = _extents(hull, angs)
        slack = np.minimum(pw - w, ph - h)
        ok = np.flatnonzero(slack >= -FIT_TOL_MM)
        if len(ok):
            order = ok[np.lexsort((angs[ok], -np.round(slack[ok], 7)))]
            i = int(order[0])
            return [Cand(float(angs[i]), float(w[i]), float(h[i]), 1)]
        over = np.maximum(w - pw, 0) + np.maximum(h - ph, 0)
        i = int(np.argmin(over))
        if best_over is None or over[i] < best_over[0]:
            best_over = (float(over[i]), Cand(float(angs[i]), float(w[i]), float(h[i]), 1, fits=False))
    return [best_over[1]]


def _candidates(item: Item, pw: float, ph: float) -> list[Cand]:
    """Rotations to try: the four axis turns, the min-area-rectangle and longest-hull-edge
    angles (each with its four turns); a fine search when none fits the printable area."""
    hull = item.hull
    base: list[tuple[float, int]] = [(0.0, 0)]
    e = np.roll(hull, -1, axis=0) - hull
    ln = np.hypot(e[:, 0], e[:, 1])
    e, ln = e[ln > 1e-9], ln[ln > 1e-9]
    if len(e):
        angs = np.round(np.degrees(np.mod(-np.arctan2(e[:, 1], e[:, 0]), math.pi / 2)), 6) % 90.0
        w, h = _extents(hull, angs)
        k = int(np.lexsort((angs, np.round(w * h, 6)))[0])       # minimum-area rectangle
        base.append((float(angs[k]), 1))
        k = int(np.lexsort((angs, -np.round(ln, 6)))[0])          # longest hull edge along an axis
        base.append((float(angs[k]), 1))
    cands: list[Cand] = []
    seen: set = set()
    for a, rank in base:
        if a < 1e-6 or a > 90.0 - 1e-6:
            a, rank = 0.0, 0
        for turn in (0.0, 90.0, 180.0, 270.0):
            ang = round((a + turn) % 360.0, 6)
            if ang in seen:
                continue
            seen.add(ang)
            P = _rotated(item.pts, ang)
            span = P.max(0) - P.min(0)
            cands.append(Cand(ang, float(span[0]), float(span[1]), rank))
    good = [c for c in cands if c.w <= pw + FIT_TOL_MM and c.h <= ph + FIT_TOL_MM]
    if not good:
        fine = _fine_search(hull, pw, ph)[0]
        good = [fine]
        if fine.fits:
            P = _rotated(item.pts, fine.angle + 180.0)
            span = P.max(0) - P.min(0)
            good.append(Cand(round((fine.angle + 180.0) % 360.0, 6), float(span[0]), float(span[1]), 1))
    return good


# --------------------------------------------------------------------------
# Raster nesting
# --------------------------------------------------------------------------

class Grid:
    """Cells of size r over the printable area, origin at its lower-left corner (x0, y0)."""

    def __init__(self, x0: float, y0: float, pw: float, ph: float, r: float, pad: float):
        self.x0, self.y0, self.pw, self.ph, self.r, self.pad = x0, y0, pw, ph, r, pad
        self.GX = int(math.floor(pw / r + 1e-9)) + 1
        self.GY = int(math.floor(ph / r + 1e-9)) + 1
        self.FX = scipy.fft.next_fast_len(self.GX, real=True)
        self.FY = scipy.fft.next_fast_len(self.GY, real=True)
        self.cells = self.FX * self.FY
        # a cell may hold a point of a footprint when its centre is within half a diagonal of it
        self.rho_in = r * SQRT_HALF * ARC + 1e-6
        # a cell is blocked around a placed footprint within padding + half a diagonal
        self.rho_out = (pad + r * SQRT_HALF) * ARC + 1e-6
        self.k = int(math.ceil(self.rho_out / r)) + 1


@dataclass
class Shape:
    item: int
    angle: float
    rank: int
    w: float
    h: float
    lo: np.ndarray        # min corner of the rotated footprint (island frame)
    T: np.ndarray         # (mh, mw) cells that may hold a footprint point, bbox corner at cell (0, 0)
    D: np.ndarray         # (mh + 2k, mw + 2k) cells blocked for others, offset -k
    ncells: int
    fit: bool = True      # bbox fits the printable area
    F: object = None      # cached rfft2 of T on the page grid


def _shapes(item: Item, grid: Grid) -> list[Shape]:
    g = item.geom()
    e_in = _ring_edges(g.buffer(grid.rho_in, quad_segs=8))
    e_out = _ring_edges(g.buffer(grid.rho_out, quad_segs=8))
    r, k = grid.r, grid.k
    out = []
    for c in item.cands:
        P = _rotated(item.pts, c.angle)
        lo, hi = P.min(0), P.max(0)
        w, h = float(hi[0] - lo[0]), float(hi[1] - lo[1])
        mw = int(math.floor(w / r + 1e-9)) + 1
        mh = int(math.floor(h / r + 1e-9)) + 1
        T = _scan(_rotate_edges(e_in, c.angle, lo), 0.0, 0.0, r, mh, mw)
        D = _scan(_rotate_edges(e_out, c.angle, lo), -k * r, -k * r, r, mh + 2 * k, mw + 2 * k)
        out.append(Shape(item.index, c.angle, c.rank, w, h, lo, T, D, int(T.sum()),
                         fit=c.fits and w <= grid.pw + FIT_TOL_MM and h <= grid.ph + FIT_TOL_MM))
    return out


class Ctx:
    """Work counter and FFT cache shared by the runs of one pack."""

    def __init__(self, grid: Grid):
        self.grid = grid
        self.ops = 0.0
        self.cache_bytes = 0

    def fft_of(self, s: Shape):
        if s.F is not None:
            return s.F
        g = self.grid
        A = np.zeros((g.FY, g.FX), dtype=np.float32)
        A[:s.T.shape[0], :s.T.shape[1]] = s.T
        F = np.conj(scipy.fft.rfft2(A))
        self.ops += 0.5 * g.cells
        if self.cache_bytes + F.nbytes <= FFT_CACHE_BYTES:
            s.F = F
            self.cache_bytes += F.nbytes
        return F


class Page:
    def __init__(self, number: int, grid: Grid):
        self.number = number
        self.occ = np.zeros((grid.FY, grid.FX), dtype=bool)
        self.used = 0                # blocked cells inside the grid (upper bound of used area)
        self.F = None
        self.empty = True
        self.auto: list[tuple] = []  # (shape, X, Y)
        self.oversize = False

    def copy(self) -> "Page":
        p = Page.__new__(Page)
        p.number, p.occ, p.used, p.F, p.empty = self.number, self.occ.copy(), self.used, self.F, self.empty
        p.auto, p.oversize = list(self.auto), self.oversize
        return p

    def stamp(self, mask: np.ndarray, iy: int, jx: int) -> None:
        """OR ``mask`` into the occupancy with its cell (0, 0) at (iy, jx), clipped."""
        FY, FX = self.occ.shape
        a0, b0 = max(0, -iy), max(0, -jx)
        a1, b1 = min(mask.shape[0], FY - iy), min(mask.shape[1], FX - jx)
        if a1 <= a0 or b1 <= b0:
            return
        self.occ[iy + a0:iy + a1, jx + b0:jx + b1] |= mask[a0:a1, b0:b1]
        self.F = None

    def find(self, s: Shape, rule: str, ctx: Ctx):
        """Best free cell (iy, jx) for shape s under ``rule``, or None."""
        g = ctx.grid
        vy = int(math.floor((g.ph - s.h) / g.r + 1e-9)) + 1
        vx = int(math.floor((g.pw - s.w) / g.r + 1e-9)) + 1
        if vy <= 0 or vx <= 0:
            return None
        mh, mw = s.T.shape
        if self.empty:
            return 0, 0
        if g.GX * g.GY - self.used < s.ncells:
            return None
        if self.F is None:
            self.F = scipy.fft.rfft2(self.occ.astype(np.float32))
            ctx.ops += 0.5 * g.cells
        C = scipy.fft.irfft2(self.F * ctx.fft_of(s), s=(g.FY, g.FX))
        ctx.ops += g.cells + CALL_OPS
        feas = C[:vy, :vx] < 0.5
        if rule == "right":
            feas = feas.T
        for _ in range(8):                 # the FFT is float: confirm on the boolean raster
            flat = int(np.argmax(feas))
            a, b = divmod(flat, feas.shape[1])
            if not feas[a, b]:
                return None
            iy, jx = (b, a) if rule == "right" else (a, b)
            if not (self.occ[iy:iy + mh, jx:jx + mw] & s.T).any():
                return iy, jx
            feas[a, b] = False
        return None

    def put(self, s: Shape, iy: int, jx: int, grid: Grid) -> tuple[float, float]:
        self.stamp(s.D, iy - grid.k, jx - grid.k)
        self.used = int(self.occ[:grid.GY, :grid.GX].sum())
        self.empty = False
        X = min(grid.x0 + jx * grid.r, grid.x0 + grid.pw - s.w)
        Y = min(grid.y0 + iy * grid.r, grid.y0 + grid.ph - s.h)
        self.auto.append((s, X, Y))
        return X, Y


def _key(rule: str, s: Shape, X: float, Y: float) -> tuple:
    if rule == "right":
        return (round(X + s.w, 6), round(Y, 6), s.rank, s.angle)
    if rule == "bottom":
        return (round(Y, 6), round(X, 6), s.rank, s.angle)
    return (round(Y + s.h, 6), round(X, 6), s.rank, s.angle)      # "top": lowest top edge


def _try_page(pg: Page, shapes: list[Shape], rule: str, ctx: Ctx):
    g = ctx.grid
    best = None
    for s in shapes:
        if not s.fit:
            continue
        pos = pg.find(s, rule, ctx)
        if pos is None:
            continue
        X, Y = g.x0 + pos[1] * g.r, g.y0 + pos[0] * g.r
        key = _key(rule, s, X, Y)
        if best is None or key < best[0]:
            best = (key, s, pos)
    return best


def _greedy(items: list[Item], order: list[int], rule: str, base: list[Page], ctx: Ctx):
    """First-fit over pages.  Returns (quality, pages) with pages[k].auto = [(shape, X, Y)]."""
    g = ctx.grid
    pages = [p.copy() for p in base]
    for idx in order:
        shapes = items[idx].shapes
        done = False
        for pg in pages:
            if pg.oversize:
                continue
            b = _try_page(pg, shapes, rule, ctx)
            if b is not None:
                pg.put(b[1], *b[2], g)
                done = True
                break
        if done:
            continue
        pg = Page(len(pages) + 1, g)
        pages.append(pg)
        b = _try_page(pg, shapes, rule, ctx)
        if b is not None:
            pg.put(b[1], *b[2], g)
        else:                       # no rotation fits the printable area: alone, lower-left corner
            s = shapes[0]
            pg.auto.append((s, g.x0, g.y0))
            pg.oversize = True
    return _quality(pages, g), pages


def _quality(pages: list[Page], g: Grid) -> tuple:
    def extent(pg: Page) -> float:
        if not pg.auto:
            return 0.0
        x1 = max(X + s.w for s, X, Y in pg.auto) - g.x0
        y1 = max(Y + s.h for s, X, Y in pg.auto) - g.y0
        return x1 * y1
    last = extent(pages[-1]) if pages else 0.0
    return (len(pages), round(last, 3), round(sum(extent(p) for p in pages), 3))


def _orders(items: list[Item]) -> list[list[int]]:
    idx = list(range(len(items)))

    def box(i):
        c = min(items[i].cands, key=lambda c: (c.w * c.h, c.angle))
        return c.w * c.h, max(c.w, c.h), min(c.w, c.h)

    keys = [
        lambda i: (-items[i].area, i),
        lambda i: (-box(i)[0], i),
        lambda i: (-box(i)[1], -box(i)[2], i),
        lambda i: (-box(i)[2], -box(i)[1], i),
    ]
    out, seen = [], set()
    for k in keys:
        o = tuple(sorted(idx, key=k))
        if o not in seen:
            seen.add(o)
            out.append(list(o))
    return out


def _budget(n_items: int) -> float:
    return WORK_BUDGET * max(1.0, n_items / 10.0)


def _search(items: list[Item], base: list[Page], ctx: Ctx, budget: float, best=None, tried=None):
    """Every (order, rule), then seeded perturbed orders, while the work budget lasts."""
    tried = set() if tried is None else tried

    def consider(order, rule):
        nonlocal best
        key = (tuple(order), rule)
        if key in tried:
            return
        tried.add(key)
        q, pages = _greedy(items, order, rule, base, ctx)
        if best is None or q < best[0]:
            best = (q, pages)

    orders = _orders(items)
    for order in orders:
        for rule in RULES:
            if best is not None and ctx.ops > budget:
                return best
            consider(order, rule)
    if len(items) < 2:
        return best
    rng = random.Random(SHUFFLE_SEED)
    for _ in range(200):
        if ctx.ops > budget:
            break
        order = list(orders[0])
        for _ in range(max(1, len(order) // 4)):      # a few random swaps of the area order
            a, b = rng.randrange(len(order)), rng.randrange(len(order))
            order[a], order[b] = order[b], order[a]
        consider(order, RULES[rng.randrange(len(RULES))])
    return best


def _pack_auto(items: list[Item], locks: list[tuple], rect: tuple, pad: float, pages_locked: int):
    """Nest the automatic islands.  ``locks`` = [(page, page geometry)].  Returns pages whose
    ``auto`` lists (shape, X, Y).  A cheap probe run at PROBE_RES_MM measures the work of one
    greedy run; the finest cell size that leaves room for MIN_RUNS runs is then searched."""
    x0, y0, x1, y1 = rect
    budget = _budget(len(items))

    def setup(r: float):
        grid = Grid(x0, y0, x1 - x0, y1 - y0, r, pad)
        ctx = Ctx(grid)
        base = [Page(n, grid) for n in range(1, pages_locked + 1)]
        for page, geom in locks:
            pg = base[page - 1]
            pg.stamp(_scan(_ring_edges(geom.buffer(grid.rho_out, quad_segs=8)), x0, y0, r, grid.FY, grid.FX), 0, 0)
            pg.used = int(pg.occ[:grid.GY, :grid.GX].sum())
            pg.empty = False
        for it in items:
            it.shapes = _shapes(it, grid)
        return ctx, base

    ctx, base = setup(PROBE_RES_MM)
    first = (list(_orders(items)[0]), RULES[0])
    probe = _greedy(items, first[0], first[1], base, ctx)
    per_run, spent = ctx.ops, ctx.ops
    for r in RES_STEPS_MM:
        if r >= PROBE_RES_MM:
            break
        if per_run * (PROBE_RES_MM / r) ** 2 * MIN_RUNS <= budget - spent:
            ctx, base = setup(r)
            best = _search(items, base, ctx, budget - spent)
            return min(best, probe, key=lambda b: b[0])[1]
    best = _search(items, base, ctx, budget, best=probe, tried={(tuple(first[0]), first[1])})
    return best[1]


# --------------------------------------------------------------------------
# Locks
# --------------------------------------------------------------------------

def _read_locks(state: dict, items: list[Item]):
    """-> (matched {item index: lock dict}, warnings).  Stale or invalid locks stay in the state."""
    by_faces = {it.faces: it for it in items}
    matched: dict[int, dict] = {}
    warnings: list[dict] = []
    for k, lk in enumerate(state.get("overrides", {}).get("islands") or []):
        def stale(why: str, **extra):
            warnings.append(warn(
                "LOCK_STALE", f"Island lock #{k + 1} is unusable ({why}); kept in state.json, ignored when packing.",
                lock=k + 1, **extra))
        if not isinstance(lk, dict):
            stale("not an object")
            continue
        try:
            fs = frozenset(int(f) for f in lk["faces"])
        except (KeyError, TypeError, ValueError):
            stale("missing face list")
            continue
        it = by_faces.get(fs)
        if it is None:
            stale("no island consists of exactly these faces (did a cut/join change the islands?)", faces=len(fs))
            continue
        try:
            page = lk.get("page", 1)
            if isinstance(page, bool) or int(page) != page or not 1 <= int(page) <= MAX_PAGE:
                raise ValueError
            x, y = float(lk["x"]), float(lk["y"])
            if "anchor_angle" in lk and lk["anchor_angle"] is not None:
                if isinstance(lk["anchor_angle"], bool):
                    raise ValueError
                rot = float(lk["anchor_angle"]) - it.anchor_deg      # page direction of the anchor edge
            else:
                rot = float(lk.get("rotation", 0.0) or 0.0)           # legacy lock: a page rotation
            if isinstance(lk["x"], bool) or isinstance(lk["y"], bool) or not all(map(math.isfinite, (x, y, rot))):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            stale(f"invalid page/coordinates/rotation (pages 1–{MAX_PAGE})", island=it.id)
            continue
        if it.index in matched:
            stale("duplicates another lock for the same island", island=it.id)
            continue
        matched[it.index] = {"page": int(page), "x": x, "y": y, "rotation": rot % 360.0}
    return matched, warnings


# --------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------

def _transform(it: Item, rotation: float, x: float, y: float):
    """(tx, ty, w, h) so that the rotated footprint box has its lower-left corner at (x, y)."""
    r = _rotated(it.pts, rotation)
    lo, hi = r.min(0), r.max(0)
    return float(x - lo[0]), float(y - lo[1]), float(hi[0] - lo[0]), float(hi[1] - lo[1])


def _box_gap(p: dict, q: dict) -> float:
    dx = max(0.0, q["x"] - (p["x"] + p["w"]), p["x"] - (q["x"] + q["w"]))
    dy = max(0.0, q["y"] - (p["y"] + p["h"]), p["y"] - (q["y"] + q["h"]))
    return math.hypot(dx, dy)


def _exact_problems(items: list[Item], placed: dict, rect: tuple, padding: float, geom_of) -> list[int]:
    """Automatic placements that break the exact rules (printable rect, padding to every other
    footprint on the page).  Never expected: the raster is conservative."""
    x0, y0, x1, y1 = rect
    bad: set[int] = set()
    by_page: dict[int, list[int]] = {}
    for idx in sorted(placed):
        by_page.setdefault(placed[idx]["page"], []).append(idx)
    for idx, p in sorted(placed.items()):
        if p["locked"] or p.get("oversize"):
            continue
        if (p["x"] < x0 - EPS or p["y"] < y0 - EPS
                or p["x"] + p["w"] > x1 + EPS or p["y"] + p["h"] > y1 + EPS):
            bad.add(idx)
    for page, idxs in by_page.items():
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                pi, pj = placed[i], placed[j]
                if pi["locked"] and pj["locked"]:
                    continue
                if i in bad or j in bad or _box_gap(pi, pj) > padding + 1e-6:
                    continue
                gi, gj = geom_of(i), geom_of(j)
                if padding > EXACT_TOL_MM:
                    clash = bool(shapely.dwithin(gi, gj, padding - EXACT_TOL_MM))
                else:
                    clash = float(gi.intersection(gj).area) > EPS_AREA_MM2
                if clash:
                    bad.add(j if not pj["locked"] else i)
    return sorted(bad)


def build_layout(unfold: dict, state: dict, unfold_hash: str, paper: str, margin: float, padding: float):
    W, H = common.paper_size(paper)
    x0, y0, x1, y1 = common.printable_rect(paper, margin)
    pw, ph = x1 - x0, y1 - y0
    mx0, my0, mx1, my1 = common.printable_rect(paper, margin, furniture=False)
    items = _load_items(unfold)
    for it in items:
        it.cands = _candidates(it, pw, ph)
    locked, warnings = _read_locks(state, items)
    pages_locked = max((lk["page"] for lk in locked.values()), default=0)

    # Locked footprints: the transform is fixed by the lock.
    placed: dict[int, dict] = {}
    for idx, lk in locked.items():
        tx, ty, w, h = _transform(items[idx], lk["rotation"], lk["x"], lk["y"])
        placed[idx] = {"page": lk["page"], "rotation": lk["rotation"], "tx": tx, "ty": ty,
                       "x": lk["x"], "y": lk["y"], "w": w, "h": h, "locked": True}
    geoms: dict[int, object] = {}

    def page_geom(idx: int):
        if idx not in geoms:
            p = placed[idx]
            geoms[idx] = _place_geom(items[idx].geom(), p["rotation"], p["tx"], p["ty"])
        return geoms[idx]

    def put_auto(it: Item, page: int, angle: float, x: float, y: float, oversize: bool = False) -> None:
        tx, ty, w, h = _transform(it, angle, x, y)
        placed[it.index] = {"page": page, "rotation": float(angle) % 360.0, "tx": tx, "ty": ty,
                            "x": x, "y": y, "w": w, "h": h, "locked": False, "oversize": oversize}
        geoms.pop(it.index, None)

    sub = [it for it in items if it.index not in placed]
    n_pages = pages_locked
    if sub:
        locks = [(p["page"], page_geom(idx)) for idx, p in sorted(placed.items())]
        pages = _pack_auto(sub, locks, (x0, y0, x1, y1), padding, pages_locked)
        n_pages = max(n_pages, len(pages))
        for pg in pages:
            for s, X, Y in pg.auto:
                put_auto(items[s.item], pg.number, s.angle, X, Y, oversize=pg.oversize)

        # Exact geometry is the judge: a placement failing it gets a page of its own.
        for idx in _exact_problems(items, placed, (x0, y0, x1, y1), padding, page_geom):
            it = items[idx]
            c = next((c for c in it.cands if c.fits), it.cands[0])
            n_pages += 1
            put_auto(it, n_pages, c.angle, x0, y0, oversize=not c.fits)

    # Warnings from the true result.
    for it in items:
        p = placed[it.index]
        if (p["x"] < mx0 - MARGIN_TOL_MM or p["y"] < my0 - MARGIN_TOL_MM
                or p["x"] + p["w"] > mx1 + MARGIN_TOL_MM or p["y"] + p["h"] > my1 + MARGIN_TOL_MM):
            who = "is locked and" if p["locked"] else "does not fit the page at any rotation and"
            warnings.append(warn(
                "OUT_OF_MARGIN", f"Island {it.id} {who} lies outside the printable area (margin {margin:g} mm) on page {p['page']}.",
                island=it.id, page=p["page"]))
    by_page: dict[int, list[int]] = {}
    for it in items:
        by_page.setdefault(placed[it.index]["page"], []).append(it.index)
    n_pages = max([n_pages] + list(by_page))

    for page, idxs in sorted(by_page.items()):
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if not (placed[i]["locked"] or placed[j]["locked"]):
                    continue
                pi, pj = placed[i], placed[j]
                if (pi["x"] > pj["x"] + pj["w"] or pj["x"] > pi["x"] + pi["w"]
                        or pi["y"] > pj["y"] + pj["h"] or pj["y"] > pi["y"] + pi["h"]):
                    continue
                area = float(page_geom(i).intersection(page_geom(j)).area)
                if area > EPS_AREA_MM2:
                    warnings.append(warn(
                        "ISLAND_OVERLAP",
                        f"Islands {items[i].id} and {items[j].id} overlap by {area:.2f} mm² on page {page}.",
                        island=items[i].id, other=items[j].id, page=page, area_mm2=round(area, 4)))
    strip = shapely.box(mx0, my0, mx1, y0)           # furniture strip: ruler, page label, legend
    for it in items:
        p = placed[it.index]
        if p["locked"] and p["y"] < y0 and p["y"] + p["h"] > my0:
            area = float(page_geom(it.index).intersection(strip).area)
            if area > EPS_AREA_MM2:
                warnings.append(warn(
                    "ON_FURNITURE",
                    f"Locked island {it.id} covers the ruler/label strip at the bottom of page {p['page']} ({area:.1f} mm²); "
                    "it may hide the 50 mm ruler.", island=it.id, page=p["page"], area_mm2=round(area, 4)))
    empty = [n for n in range(1, n_pages + 1) if n not in by_page]
    if empty:
        warnings.append(warn(
            "EMPTY_PAGE",
            "Empty page(s): " + ", ".join(map(str, empty)) + " (an island lock sits on a page beyond those needed). "
            "Use project.py island … --page to move it, or skip it when printing.", pages=empty))

    page_area = pw * ph
    pages_out = []
    for n in range(1, n_pages + 1):
        idxs = sorted(by_page.get(n, []))
        fill = sum(items[i].area for i in idxs) / page_area if page_area > 0 else 0.0
        pages_out.append({"number": n, "islands": [items[i].id for i in idxs], "fill_ratio": round(fill, 4)})
    placements = []
    for it in items:
        p = placed[it.index]
        placements.append({
            "island": it.id, "page": p["page"], "rotation": float(p["rotation"]),
            "tx": p["tx"], "ty": p["ty"], "x": p["x"], "y": p["y"], "w": p["w"], "h": p["h"],
            "locked": p["locked"],
        })
    layout = {
        "version": 1, "mesh_hash": unfold.get("mesh_hash"), "unfold_hash": unfold_hash,
        "paper": {"name": paper, "width_mm": W, "height_mm": H},
        "margin_mm": margin, "padding_mm": padding,
        "pages": pages_out, "placements": placements, "warnings": warnings,
    }
    return layout


# --------------------------------------------------------------------------
# run / main
# --------------------------------------------------------------------------

_PNG_RE = re.compile(r"^page_(\d+)\.png$")


def _same(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) <= 1e-9
    except (TypeError, ValueError):
        return a == b


def _snapshot(paths: common.ProjectPaths) -> dict:
    return {p: (p.read_bytes() if p.exists() else None) for p in (paths.state, paths.unfold, paths.layout)}


def _restore(snap: dict) -> None:
    for p, data in snap.items():
        try:
            if data is None:
                if p.exists():
                    p.unlink()
            elif not p.exists() or p.read_bytes() != data:
                common._atomic_write_bytes(p, data)
        except OSError:  # best effort; nothing more can be done
            pass


def run(name: str, state: dict | None = None, *, height=None, paper=None, margin=None, padding=None) -> dict:
    """Pack a project.  A failure leaves state.json, unfold.json and layout.json untouched.

    When ``state`` is given it is used instead of state.json and, on success only,
    updated in place to what was saved.
    """
    paths = common.get_paths(name)
    on_disk = common.load_state(paths)          # raises STATE_CORRUPT before anything is touched
    work = copy.deepcopy(state) if state is not None else copy.deepcopy(on_disk)
    for key, val in common.default_state(name, work.get("source_file")).items():
        work.setdefault(key, val)
    for key, val in common.DEFAULT_SETTINGS.items():
        work["settings"].setdefault(key, val)
    st = work["settings"]

    if height is not None:
        st["height_mm"] = _number(height, "height_mm")
    if margin is not None:
        st["margin_mm"] = _number(margin, "margin_mm")
    if padding is not None:
        st["padding_mm"] = _number(padding, "padding_mm")
    if paper is not None:
        st["paper"] = paper
    W, H = common.paper_size(st["paper"])
    st["paper"] = next(k for k in common.PAPER_SIZES if k.lower() == st["paper"].strip().lower())
    margin_v = _number(st["margin_mm"], "margin_mm")
    padding_v = _number(st["padding_mm"], "padding_mm")
    x0, y0, x1, y1 = common.printable_rect(st["paper"], margin_v)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        raise UnfoldError(
            "BAD_SETTING",
            f"Margin {margin_v:g} mm is too large: paper {st['paper']} ({W:g}×{H:g} mm) leaves no printable area "
            f"({x1 - x0:g}×{y1 - y0:g} mm left after the margin and the {common.FURNITURE_MM:g} mm strip at the bottom).",
            {"setting": "margin_mm", "margin_mm": margin_v, "printable_mm": [x1 - x0, y1 - y0]},
        )

    if not paths.normalized.exists():
        raise UnfoldError("NOT_PREPARED", "work/normalized.obj is missing; run mesh_prep first.",
                          {"path": str(paths.normalized)})
    if not paths.unfold.exists():
        raise UnfoldError("NOT_UNFOLDED", "work/unfold.json is missing; run unfold first.", {"path": str(paths.unfold)})
    mesh_hash = common.file_hash(paths.normalized)
    unfold = common.read_json(paths.unfold)
    if unfold.get("mesh_hash") != mesh_hash:
        raise UnfoldError(
            "NOT_UNFOLDED", "work/unfold.json is older than normalized.obj; re-run unfold.",
            {"unfold_mesh_hash": unfold.get("mesh_hash"), "mesh_hash": mesh_hash},
        )

    snap = _snapshot(paths)
    warnings: list[dict] = []
    files: list[str] = []
    reran = None
    try:
        us = unfold.get("settings") or {}
        if not (_same(us.get("height_mm"), st["height_mm"]) and us.get("paper") == st["paper"]
                and _same(us.get("margin_mm"), margin_v)):
            import unfold as unfold_mod          # lazy: only needed when the settings changed
            res = unfold_mod.run(name, work, height=st["height_mm"], paper=st["paper"], margin=margin_v)
            warnings += list(res.get("warnings") or [])
            files.append(paths.rel(paths.unfold))
            reran = res.get("summary")
            unfold = common.read_json(paths.unfold)
            st = work["settings"]
        layout = build_layout(unfold, work, common.file_hash(paths.unfold), st["paper"], margin_v, padding_v)
        common.write_json(paths.layout, layout)
        files.append(paths.rel(paths.layout))
        if work != common.load_state(paths):
            common.save_state(paths, work)
            files.append(paths.rel(paths.state))
    except BaseException:
        _restore(snap)
        raise

    n_pages = len(layout["pages"])
    for png in sorted(paths.work.glob("page_*.png")) if paths.work.is_dir() else []:
        m = _PNG_RE.match(png.name)
        if m and int(m.group(1)) > n_pages:
            try:
                png.unlink()
            except OSError:
                pass
    if state is not None:
        state.clear()
        state.update(work)

    locked_n = sum(1 for p in layout["placements"] if p["locked"])
    summary = {
        "paper": layout["paper"]["name"], "margin_mm": margin_v, "padding_mm": padding_v,
        "pages": n_pages, "islands": len(layout["placements"]), "locked": locked_n,
        "fill_ratio": [p["fill_ratio"] for p in layout["pages"]],
        "unfold_rerun": reran is not None,
    }
    return {"summary": summary, "warnings": layout["warnings"] + warnings, "files": files}


def _cli(argv: list[str]) -> dict:
    ap = argparse.ArgumentParser(prog="pack_layout.py", description="Pack unfolded islands onto sheets.")
    ap.add_argument("name")
    ap.add_argument("--paper", choices=list(common.PAPER_SIZES))
    ap.add_argument("--margin", type=float, metavar="MM")
    ap.add_argument("--padding", type=float, metavar="MM", help="minimum distance between island footprints")
    ap.add_argument("--height", type=float, metavar="MM", help="model height; re-runs unfold when it changes")
    a = ap.parse_args(argv)
    return run(a.name, height=a.height, paper=a.paper, margin=a.margin, padding=a.padding)


main = common.cli(SCRIPT, _cli)


if __name__ == "__main__":
    sys.exit(main())
