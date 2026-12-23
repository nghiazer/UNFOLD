"""Pack the islands of work/unfold.json onto sheets and write work/layout.json.

Contract: docs/CONTRACT.md sections 4, 6, 7, 10.  Outline:

* Footprint of an island = its triangles + its visible (not hidden) flaps.  Only
  the bounding box of the rotated footprint is packed (MaxRects, several free-rect
  heuristics and item orders, the best result is kept: fewest pages, then most
  compact); padding is the minimum gap between two automatic bounding boxes.
* Candidate rotations per island: 0 and 90 (180/270 give the same box), the
  minimum-area-rectangle angles when they save at least 5 % of the box area, and a
  progressively finer angle search when none of those fits the printable area.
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
import shapely
from shapely import affinity

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import EPS_AREA_MM2, UnfoldError, warn  # noqa: E402

SCRIPT = "pack_layout"

EPS = 1e-9                  # geometric tolerance of the packer (mm)
FIT_TOL_MM = 1e-9           # an island "fits" when its box is at most this much larger
MARGIN_TOL_MM = 1e-6        # OUT_OF_MARGIN tolerance
OBLIQUE_GAIN = 0.95         # a min-area-rectangle angle must shrink the box area below this share
MAX_PAGE = 99               # highest page number a lock may name
SEARCH_STEPS_DEG = (0.5, 0.05, 0.005)
OPS_BUDGET = 2_500_000      # work budget for extra shuffled runs (deterministic, not wall clock)
SHUFFLE_RUNS = 40
HEURISTICS = ("bssf", "blsf", "baf", "bl")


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
        raise UnfoldError("BAD_SETTING", f"Giá trị {what} không hợp lệ: {value!r}.", {"setting": what})
    if v < minimum:
        raise UnfoldError(
            "BAD_SETTING", f"{what} không được âm (nhận {v:g}).", {"setting": what, "value": v},
        )
    return v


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
            raise UnfoldError("ISLAND_EMPTY", f"Đảo {isl['id']} không có hình học.", {"island": isl["id"]})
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
            picks = [int(order[0])]
            out = [Cand(float(angs[i]), float(w[i]), float(h[i]), 1) for i in picks]
            return out
        over = np.maximum(w - pw, 0) + np.maximum(h - ph, 0)
        i = int(np.argmin(over))
        if best_over is None or over[i] < best_over[0]:
            best_over = (float(over[i]), Cand(float(angs[i]), float(w[i]), float(h[i]), 1, fits=False))
    return [best_over[1]]


def _candidates(item: Item, pw: float, ph: float) -> list[Cand]:
    hull = item.hull
    span = item.pts.max(0) - item.pts.min(0)
    axis = [Cand(0.0, float(span[0]), float(span[1]), 0), Cand(90.0, float(span[1]), float(span[0]), 0)]
    cands = list(axis)
    axis_area = float(span[0] * span[1])
    e = np.roll(hull, -1, axis=0) - hull
    e = e[np.hypot(e[:, 0], e[:, 1]) > 1e-9]
    if len(e):
        base = np.unique(np.round(np.degrees(np.mod(-np.arctan2(e[:, 1], e[:, 0]), math.pi / 2)), 6))
        w, h = _extents(hull, base)
        area = w * h
        k = int(np.argmin(area))
        if area[k] < OBLIQUE_GAIN * axis_area and base[k] > 1e-6:
            a = float(base[k])
            cands.append(Cand(a, float(w[k]), float(h[k]), 1))
            cands.append(Cand(a + 90.0, float(h[k]), float(w[k]), 1))
    good = [c for c in cands if c.w <= pw + FIT_TOL_MM and c.h <= ph + FIT_TOL_MM]
    if not good:
        good = _fine_search(hull, pw, ph)
    seen, out = set(), []
    for c in good:                      # dedupe by box size, keeping the first (axis-aligned) one
        key = (round(c.w, 6), round(c.h, 6))
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


# --------------------------------------------------------------------------
# MaxRects
# --------------------------------------------------------------------------

def _inside(a: tuple, b: tuple) -> bool:
    """Rect a lies within rect b."""
    return (a[0] >= b[0] - EPS and a[1] >= b[1] - EPS
            and a[0] + a[2] <= b[0] + b[2] + EPS and a[1] + a[3] <= b[1] + b[3] + EPS)


def _split_free(free: list[tuple], rx: float, ry: float, rw: float, rh: float) -> list[tuple]:
    """Remove the box (rx, ry, rw, rh) from the free rectangles (MaxRects), keeping them maximal."""
    kept: list[tuple] = []
    fresh: list[tuple] = []
    for fx, fy, fw, fh in free:
        if rx >= fx + fw - EPS or rx + rw <= fx + EPS or ry >= fy + fh - EPS or ry + rh <= fy + EPS:
            kept.append((fx, fy, fw, fh))
            continue
        if rx > fx + EPS:
            fresh.append((fx, fy, rx - fx, fh))
        if rx + rw < fx + fw - EPS:
            fresh.append((rx + rw, fy, fx + fw - rx - rw, fh))
        if ry > fy + EPS:
            fresh.append((fx, fy, fw, ry - fy))
        if ry + rh < fy + fh - EPS:
            fresh.append((fx, ry + rh, fw, fy + fh - ry - rh))
    fresh = sorted({r for r in fresh if r[2] > EPS and r[3] > EPS})
    keep_new = [a for i, a in enumerate(fresh)
                if not any(_inside(a, b) for j, b in enumerate(fresh) if j != i)
                and not any(_inside(a, b) for b in kept)]
    kept = [a for a in kept if not any(_inside(a, b) for b in keep_new)]
    return kept + keep_new


class Page:
    """One sheet in the inflated frame: free rects are (x, y, w, h) in page mm; every box is
    padding larger than its footprint, the bin is padding larger than the printable area."""

    def __init__(self, number: int, bin_rect: tuple, obstacles: list[tuple]):
        self.number = number
        self.free: list[tuple] = [bin_rect]
        for ob in obstacles:
            self.free = _split_free(self.free, *ob)
        self.placed: list[tuple] = []     # (item index, x, y, w, h) of automatic boxes (real size)

    def clone(self) -> "Page":
        p = Page.__new__(Page)
        p.number, p.free, p.placed = self.number, list(self.free), []
        return p

    def best(self, cands: list[Cand], pad: float, heuristic: str, ops: list[int]):
        best = None
        for ci, c in enumerate(cands):
            w, h = c.w + pad, c.h + pad
            for fx, fy, fw, fh in self.free:
                ops[0] += 1
                if w > fw + EPS or h > fh + EPS:
                    continue
                dw, dh = fw - w, fh - h
                short, long_ = (dw, dh) if dw < dh else (dh, dw)
                if heuristic == "bssf":
                    score = (short, long_)
                elif heuristic == "blsf":
                    score = (long_, short)
                elif heuristic == "baf":
                    score = (fw * fh - w * h, short)
                else:  # bottom-left
                    score = (fy + h, fx)
                key = (*score, c.rank, fy, fx, ci)
                if best is None or key < best[0]:
                    best = (key, ci, fx, fy)
        return best

    def put(self, index: int, c: Cand, x: float, y: float, pad: float) -> None:
        self.free = _split_free(self.free, x, y, c.w + pad, c.h + pad)
        self.placed.append((index, x, y, c.w, c.h))


def _pack(items: list[Item], order: list[int], heuristic: str, make_page, n_locked_pages: int,
          ops: list[int], pad: float):
    """First-fit over pages.  Returns (pages, {item index: (page position, cand index, x, y)})."""
    pages = [make_page(n) for n in range(1, n_locked_pages + 1)]
    where: dict[int, tuple] = {}
    for idx in order:
        it = items[idx]
        done = False
        for pos, pg in enumerate(pages):
            b = pg.best(it.cands, pad, heuristic, ops)
            if b is not None:
                _, ci, x, y = b
                pg.put(idx, it.cands[ci], x, y, pad)
                where[idx] = (pos, ci, x, y)
                done = True
                break
        if done:
            continue
        pg = make_page(len(pages) + 1)
        pages.append(pg)
        b = pg.best(it.cands, pad, heuristic, ops)
        if b is None:       # cannot happen when a candidate fits the bin; keep going anyway
            ci, x, y = 0, pg.free[0][0] if pg.free else 0.0, pg.free[0][1] if pg.free else 0.0
        else:
            _, ci, x, y = b
        pg.put(idx, it.cands[ci], x, y, pad)
        where[idx] = (len(pages) - 1, ci, x, y)
    return pages, where


def _quality(pages: list[Page]) -> tuple:
    def extent(pg: Page) -> float:
        if not pg.placed:
            return 0.0
        x1 = max(p[1] + p[3] for p in pg.placed)
        y1 = max(p[2] + p[4] for p in pg.placed)
        return x1 * y1
    last = extent(pages[-1]) if pages else 0.0
    return (len(pages), round(last, 3), round(sum(extent(p) for p in pages), 3))


def _orders(items: list[Item]) -> list[list[int]]:
    idx = list(range(len(items)))

    def box_area(i):
        return min(c.w * c.h for c in items[i].cands)

    def long_side(i):
        c = min(items[i].cands, key=lambda c: c.w * c.h)
        return max(c.w, c.h)

    def short_side(i):
        c = min(items[i].cands, key=lambda c: c.w * c.h)
        return min(c.w, c.h)

    keys = [
        lambda i: (-box_area(i), i),
        lambda i: (-long_side(i), -short_side(i), i),
        lambda i: (-items[i].area, i),
        lambda i: (-short_side(i), -long_side(i), i),
    ]
    out, seen = [], set()
    for k in keys:
        o = tuple(sorted(idx, key=k))
        if o not in seen:
            seen.add(o)
            out.append(list(o))
    return out


def _search(items: list[Item], make_page, n_locked_pages: int, pad: float, page_area: float):
    """Try every (order, heuristic); then some seeded shuffles while above the area lower bound."""
    ops = [0]
    best = None

    def consider(order, heur):
        nonlocal best
        pages, where = _pack(items, order, heur, make_page, n_locked_pages, ops, pad)
        q = _quality(pages)
        if best is None or q < best[0]:
            best = (q, pages, where)

    for order in _orders(items):
        for heur in HEURISTICS:
            consider(order, heur)
    bound = max(n_locked_pages, math.ceil(sum(i.area for i in items) / page_area - 1e-9)) if page_area > 0 else 0
    if best is not None and best[0][0] > bound and len(items) > 1:
        rng = random.Random(20240601)
        for _ in range(SHUFFLE_RUNS):
            if ops[0] > OPS_BUDGET or best[0][0] <= bound:
                break
            order = list(range(len(items)))
            rng.shuffle(order)
            for heur in HEURISTICS:
                consider(order, heur)
    return best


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
                "LOCK_STALE", f"Khoá đảo #{k + 1} không dùng được ({why}); giữ nguyên trong state.json, bỏ qua khi xếp.",
                lock=k + 1, **extra))
        if not isinstance(lk, dict):
            stale("không phải đối tượng")
            continue
        try:
            fs = frozenset(int(f) for f in lk["faces"])
        except (KeyError, TypeError, ValueError):
            stale("thiếu danh sách mặt")
            continue
        it = by_faces.get(fs)
        if it is None:
            stale("không có đảo nào gồm đúng các mặt này (cắt/nối cạnh đã đổi đảo?)", faces=len(fs))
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
            stale(f"trang/toạ độ/góc xoay không hợp lệ (trang 1–{MAX_PAGE})", island=it.id)
            continue
        if it.index in matched:
            stale("trùng khoá với một khoá khác cho cùng đảo", island=it.id)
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

    # Locked boxes: the transform is fixed by the lock.
    placed: dict[int, dict] = {}
    for idx, lk in locked.items():
        tx, ty, w, h = _transform(items[idx], lk["rotation"], lk["x"], lk["y"])
        placed[idx] = {"page": lk["page"], "rotation": lk["rotation"], "tx": tx, "ty": ty,
                       "x": lk["x"], "y": lk["y"], "w": w, "h": h, "locked": True}
    obstacles: dict[int, list[tuple]] = {}
    for idx, p in placed.items():
        obstacles.setdefault(p["page"], []).append((p["x"], p["y"], p["w"] + padding, p["h"] + padding))

    def make_page(number: int) -> Page:
        return Page(number, (x0, y0, pw + padding, ph + padding), obstacles.get(number, []))

    auto = [it.index for it in items if it.index not in placed]
    sub = [items[i] for i in auto]
    # _pack indexes into the list it is given, so remap through ``sub``.
    best = _search(sub, make_page, pages_locked, padding, pw * ph) if sub else None
    n_pages = pages_locked
    if best is not None:
        _, pages, where = best
        n_pages = max(n_pages, len(pages))
        for sub_idx, (pos, ci, x, y) in where.items():
            it = sub[sub_idx]
            c = it.cands[ci]
            tx, ty, w, h = _transform(it, c.angle, x, y)
            placed[it.index] = {"page": pos + 1, "rotation": float(c.angle) % 360.0, "tx": tx, "ty": ty,
                                "x": x, "y": y, "w": w, "h": h, "locked": False}

    # Warnings from the true result.
    for it in items:
        p = placed[it.index]
        if (p["x"] < mx0 - MARGIN_TOL_MM or p["y"] < my0 - MARGIN_TOL_MM
                or p["x"] + p["w"] > mx1 + MARGIN_TOL_MM or p["y"] + p["h"] > my1 + MARGIN_TOL_MM):
            who = "đã khoá" if p["locked"] else "(không vừa trang ở mọi góc xoay)"
            warnings.append(warn(
                "OUT_OF_MARGIN", f"Đảo {it.id} {who} nằm ngoài vùng in (lề {margin:g} mm) trên trang {p['page']}.",
                island=it.id, page=p["page"]))
    by_page: dict[int, list[int]] = {}
    for it in items:
        by_page.setdefault(placed[it.index]["page"], []).append(it.index)
    n_pages = max([n_pages] + list(by_page))
    geoms: dict[int, object] = {}

    def page_geom(idx: int):
        if idx not in geoms:
            p = placed[idx]
            c, s = _cs(p["rotation"])
            geoms[idx] = affinity.affine_transform(items[idx].geom(), [c, -s, s, c, p["tx"], p["ty"]])
        return geoms[idx]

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
                        f"Đảo {items[i].id} và {items[j].id} chồng nhau {area:.2f} mm² trên trang {page}.",
                        island=items[i].id, other=items[j].id, page=page, area_mm2=round(area, 4)))
    strip = shapely.box(mx0, my0, mx1, y0)           # furniture strip: ruler, page label, legend
    for it in items:
        p = placed[it.index]
        if p["locked"] and p["y"] < y0 and p["y"] + p["h"] > my0:
            area = float(page_geom(it.index).intersection(strip).area)
            if area > EPS_AREA_MM2:
                warnings.append(warn(
                    "ON_FURNITURE",
                    f"Đảo {it.id} đã khoá đè lên dải thước/nhãn ở đáy trang {p['page']} ({area:.1f} mm²); "
                    "có thể che thước 50 mm.", island=it.id, page=p["page"], area_mm2=round(area, 4)))
    empty = [n for n in range(1, n_pages + 1) if n not in by_page]
    if empty:
        warnings.append(warn(
            "EMPTY_PAGE",
            "Trang " + ", ".join(map(str, empty)) + " trống (khoá đảo ở trang xa hơn số trang cần). "
            "Dùng project.py island … --page để dời, hoặc bỏ qua khi in.", pages=empty))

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
            f"Lề {margin_v:g} mm quá lớn: khổ {st['paper']} ({W:g}×{H:g} mm) không còn vùng in "
            f"(còn {x1 - x0:g}×{y1 - y0:g} mm sau khi trừ lề và dải {common.FURNITURE_MM:g} mm ở đáy).",
            {"setting": "margin_mm", "margin_mm": margin_v, "printable_mm": [x1 - x0, y1 - y0]},
        )

    if not paths.normalized.exists():
        raise UnfoldError("NOT_PREPARED", "Chưa có work/normalized.obj; hãy chạy mesh_prep trước.",
                          {"path": str(paths.normalized)})
    if not paths.unfold.exists():
        raise UnfoldError("NOT_UNFOLDED", "Chưa có work/unfold.json; hãy chạy unfold trước.", {"path": str(paths.unfold)})
    mesh_hash = common.file_hash(paths.normalized)
    unfold = common.read_json(paths.unfold)
    if unfold.get("mesh_hash") != mesh_hash:
        raise UnfoldError(
            "NOT_UNFOLDED", "work/unfold.json đã cũ so với normalized.obj; hãy chạy lại unfold.",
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
    ap.add_argument("--padding", type=float, metavar="MM", help="minimum gap between island boxes")
    ap.add_argument("--height", type=float, metavar="MM", help="model height; re-runs unfold when it changes")
    a = ap.parse_args(argv)
    return run(a.name, height=a.height, paper=a.paper, margin=a.margin, padding=a.padding)


main = common.cli(SCRIPT, _cli)


if __name__ == "__main__":
    sys.exit(main())
