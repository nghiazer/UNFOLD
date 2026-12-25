"""Unfold work/normalized.obj into flat islands with folds, seams and glue flaps.

Contract: docs/CONTRACT.md sections 1-4, 6, 10.  Outline of the method:

1. Every triangle is laid out flat from its own 3D shape.  From then on it is only
   ever rotated and translated, at most O(log n) times (the smaller island always
   moves), so lengths and areas stay exact to rounding.
2. Islands grow Kruskal-style over the dual graph.  A merge is refused when it makes
   faces overlap, when the footprint with flaps no longer fits the sheet, or when it
   would close a ``force_cut`` edge again.
3. The automatic solution depends on mesh and settings only: several deterministic edge
   orders, the most promising one improved by seeded annealing, the best kept (islands
   + 0.25 x overlapping flaps, then shortest cut).  It is cached in work/unfold_cache.json.
4. Edge overrides rebuild only the islands they touch; all others keep their coordinates.
5. Flaps are placed as if there were no flap overrides ("automatic choice"), then flips
   and hides are applied, moving a neighbour only when unavoidable.
6. settings.seam_source "uv" / "material" (contract 6a): UV seams and material boundaries
   from work/uv_source.json split the mesh into charts, small charts are merged into a
   neighbour, and step 3 runs with the kept seams excluded; small leftovers are rescued.
7. settings.seam_source "parts" (contract 6b): PartPlanner replaces the strategies of step 3.
   It merges faces into whole parts along borders that close completely, inside the UV
   charts if there are any; the planned parts are the islands.

Islands are written in an orientation in which they already fit the printable area,
and that orientation depends only on the faces, never on the flap overrides.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import heapq
import json
import math
import sys
from pathlib import Path

import networkx as nx
import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import EPS_AREA_MM2, UnfoldError, warn  # noqa: E402

SCRIPT = "unfold"

COPLANAR_DEG = 0.5        # contract section 5: coplanar face groups
STRICT_MM = 5e-7          # two edge sides closer than this are the same line on paper
WELD_MM = 1e-4            # same, for rounding noise in the source file (float32); closed by _weld
SAT_EPS_MM = 1e-9         # depth below this is contact, not overlap
FIT_SLACK_MM = 2e-3       # islands are grown for a sheet this much smaller; absorbs _weld and rounding
FLAP_PENALTY = 0.25       # contract section 6: one overlapping flap costs a quarter of an island
REFINE_ATTEMPTS = 10000   # merge attempts spent on improving the best pattern
FINALISTS = 3             # patterns whose flaps are really placed before choosing
FLAP_MIN_MM = 2.0
FLAP_TAPER_DEG = 45.0
FLAP_TAPER_SHORT_DEG = 60.0   # steepest side used on short edges
FLAP_TAPER_FLOOR_DEG = 12.0   # shallowest side used in sharp corners
FLAP_TOP_RATIO = 0.3
FLAP_STEPS = 6
DODGE_FLOOR_MM = 1.0          # lowest flap that tilts its sides past an obstacle (last resort)
DODGE_STEEP_DEG = 90.0        # steepest side a dodging flap may use at its unblocked end
AUTO_HIDE_EDGE_MM = 10.0      # a seam this short with no room on either side is glued edge to edge
CACHE_NAME = "unfold_cache.json"
FOLD_NAMES = ("mountain", "valley", "flat")
SEAM_SOURCES = ("auto", "uv", "material", "parts")
UV_TOL = 1e-4                 # UV units: corners closer than this are the same texture point
SMALL_CHART_FACES = 3         # a UV/material chart with fewer faces than this is merged into a neighbour
SMALL_CHART_MM2 = 150.0       # ... and so is one with less paper area than this
PART_BORDER_SHARE = 0.15      # whole parts merge only along at least this share of the smaller perimeter
SMALL_PART_SHARE = 0.012      # a planned part under this share of all paper joins a neighbour, with darts
THIN_PART_MM = 3.0            # ... and one thinner than this on average; twin of THIN_ISLAND_MM in project.py (qa)
GUARD_ROUNDS = 6              # times the parts are planned again to make room for flaps on long seams
DART_SHARE = 0.3              # longest dart: this x 2 x sqrt(area of the merged part)

_GRID = np.radians(np.arange(0.0, 90.0, 2.0))


# --------------------------------------------------------------------------
# Small geometry helpers
# --------------------------------------------------------------------------

def _cross(u, v):
    return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]


def _rotate(P: np.ndarray, t: float) -> np.ndarray:
    c, s = math.cos(t), math.sin(t)
    return np.stack([c * P[..., 0] - s * P[..., 1], s * P[..., 0] + c * P[..., 1]], axis=-1)


def _nominal_flap(length, width):
    """(height, side angle) of an unobstructed flap; arrays allowed.

    45 deg while the top keeps 30 % of the base; on shorter edges the sides get
    steeper (up to 60 deg), and only then the height drops.
    """
    length = np.asarray(length, dtype=float)
    free = (1.0 - FLAP_TOP_RATIO) / 2.0 * (1.0 - 1e-5) * length
    h = np.minimum(width, free * math.tan(math.radians(FLAP_TAPER_SHORT_DEG)))
    ang = np.clip(np.arctan2(h, free), math.radians(FLAP_TAPER_DEG), math.radians(FLAP_TAPER_SHORT_DEG))
    return h, ang


def _slim_angle(length, h):
    """Shallowest symmetric side angle that keeps the top at 30 % of the base."""
    return np.arctan2(h, (1.0 - FLAP_TOP_RATIO) / 2.0 * (1.0 - 1e-5) * np.asarray(length, dtype=float))


def _flap_tips(a, b, h, ang_a, ang_b):
    """Outer corners (a', b') of a trapezoid standing on the right of a->b."""
    d = b - a
    length = np.hypot(d[..., 0], d[..., 1])[..., None]
    d = d / length
    n = np.stack([d[..., 1], -d[..., 0]], axis=-1)
    h = np.asarray(h, dtype=float)[..., None]
    ca = 1.0 / np.tan(np.asarray(ang_a, dtype=float))[..., None]
    cb = 1.0 / np.tan(np.asarray(ang_b, dtype=float))[..., None]
    return a + d * h * ca + n * h, b - d * h * cb + n * h


def _hull(points: np.ndarray) -> np.ndarray:
    c = shapely.get_coordinates(shapely.convex_hull(shapely.multipoints(points)))
    return c[:-1] if len(c) > 3 else c


def _extents(points: np.ndarray, angles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Width and height of the bbox after rotating by each angle (CCW)."""
    c, s = np.cos(angles), np.sin(angles)
    x = np.outer(points[:, 0], c) - np.outer(points[:, 1], s)
    y = np.outer(points[:, 0], s) + np.outer(points[:, 1], c)
    return x.max(0) - x.min(0), y.max(0) - y.min(0)


def _candidate_angles(hull: np.ndarray) -> np.ndarray:
    """Angles in [0, pi): 0, hull edges made axis-parallel, then a 2 degree grid; all also + 90."""
    e = np.roll(hull, -1, axis=0) - hull
    e = e[np.hypot(e[:, 0], e[:, 1]) > 1e-9]
    base = np.mod(-np.arctan2(e[:, 1], e[:, 0]), math.pi / 2)
    base = np.concatenate([[0.0], base, _GRID])
    return np.concatenate([base, base + math.pi / 2])


def _fit_angle(points: np.ndarray, w: float, h: float) -> float | None:
    """A rotation at which the points fit a w x h area, or None."""
    ext = points.max(0) - points.min(0)
    if ext[0] <= w and ext[1] <= h:
        return 0.0
    if ext[0] <= h and ext[1] <= w:
        return math.pi / 2
    if max(ext) > math.hypot(w, h):       # longer than the diagonal
        return None
    hull = _hull(points)
    angs = _candidate_angles(hull)
    ew, eh = _extents(hull, angs)
    ok = np.flatnonzero((ew <= w) & (eh <= h))
    return float(angs[ok[0]]) if len(ok) else None


def _separation(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """Signed separation of pairs of convex CCW polygons (N,k,2): >= 0 apart or touching, < 0 = overlap depth."""
    best = None
    for P, Q in ((A, B), (B, A)):
        k = P.shape[1]
        px, py = P[:, :, 0], P[:, :, 1]
        nxt = [*range(1, k), 0]
        dx, dy = px[:, nxt] - px, py[:, nxt] - py
        ln = np.sqrt(dx * dx + dy * dy)
        # distance of every corner of Q from every edge line of P, outward positive
        rx = Q[:, None, :, 0] - px[:, :, None]
        ry = Q[:, None, :, 1] - py[:, :, None]
        d = (rx * (dy / ln)[:, :, None] - ry * (dx / ln)[:, :, None]).min(axis=2).max(axis=1)
        best = d if best is None else np.maximum(best, d)
    return best


def _ccw(P: np.ndarray) -> np.ndarray:
    """Convex polygons (N,k,2) in CCW order."""
    x, y = P[..., 0], P[..., 1]
    cw = (x * np.roll(y, -1, axis=1) - np.roll(x, -1, axis=1) * y).sum(axis=1) < 0
    return np.where(cw[:, None, None], P[:, ::-1], P)


def _common_area(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """Area shared by pairs of convex polygons (N,k,2), either orientation.

    Pairs that only touch, up to rounding, are 0 by the separation test: GEOS can report
    a large intersection for two triangles that share an edge with 1e-14 noise.  Only
    pairs that really overlap (deeper than SAT_EPS_MM) are measured by shapely.
    """
    A, B = np.asarray(A, dtype=float), np.asarray(B, dtype=float)
    area = np.zeros(len(A))
    if not len(A):
        return area
    A, B = _ccw(A), _ccw(B)
    deep = np.flatnonzero(_separation(A, B) < -SAT_EPS_MM)
    if len(deep):
        area[deep] = shapely.area(shapely.intersection(shapely.polygons(A[deep]), shapely.polygons(B[deep])))
    return area


# --------------------------------------------------------------------------
# Mesh geometry: triangles, dihedral angles, pairings
# --------------------------------------------------------------------------

class Geometry:
    """Everything derived from the mesh and the scale; no overrides in here."""

    def __init__(self, vertices: np.ndarray, faces: np.ndarray, scale: float):
        self.V = vertices * scale
        self.F = faces
        self.m = len(faces)
        self.scale = scale
        self.table = common.edge_table(faces)
        T = self.V[faces]                                     # (m, 3, 3)
        ab, ac = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        cr = np.cross(ab, ac)
        dbl = np.linalg.norm(cr, axis=1)
        sides = np.linalg.norm(np.roll(T, -1, axis=1) - T, axis=2)
        self.side_len = sides
        bad = np.flatnonzero(~(dbl > 1e-14 * sides.max(axis=1) ** 2) | (sides.min(axis=1) <= 0))
        if len(bad):
            raise UnfoldError(
                "DEGENERATE_FACE",
                f"The mesh has {len(bad)} degenerate triangles (zero area); re-run mesh_prep.",
                {"faces": bad[:20].tolist(), "face_count": len(bad)},
            )
        self.area3 = dbl / 2.0
        self.normal = cr / dbl[:, None]
        self.centroid = T.mean(axis=1)
        lab = sides[:, 0]
        flat = np.zeros((self.m, 3, 2))
        flat[:, 1, 0] = lab
        flat[:, 2, 0] = np.einsum("ij,ij->i", ab, ac) / lab
        flat[:, 2, 1] = dbl / lab
        self.flat = flat
        e1 = np.roll(flat, -1, axis=1) - flat
        e2 = np.roll(flat, 1, axis=1) - flat
        self.corner = np.arctan2(_cross(e1, e2), (e1 * e2).sum(axis=2))   # interior angles
        self._pair_up()

    def edge_len(self, e: int) -> float:
        f, i = self.table.edge_faces[e][0]
        return float(self.side_len[f, i])

    def _dir(self, e: int, f: int, i: int) -> int:
        return 1 if int(self.F[f, i]) == int(self.table.edges[e][0]) else -1

    def _pair_up(self) -> None:
        """Split edges into joinable, boundary and non-manifold; list all possible pairs."""
        E = self.table.edge_faces
        k = len(E)
        self.joinable = np.zeros(k, dtype=bool)
        self.boundary = np.zeros(k, dtype=bool)
        self.pairings: list[list[tuple[tuple[int, int], tuple[int, int]]]] = [[] for _ in range(k)]
        self.leftover: dict[int, list[int]] = {}
        for e, fs in enumerate(E):
            if len(fs) == 1:
                self.boundary[e] = True
            elif len(fs) == 2:
                self.pairings[e] = [(fs[0], fs[1])]
                # Equal directions = inconsistent winding: joining flat would need mirroring.
                self.joinable[e] = self._dir(e, *fs[0]) != self._dir(e, *fs[1]) and fs[0][0] != fs[1][0]
            else:
                self.pairings[e], rest = self._pair_radially(e, fs)
                if rest:
                    self.leftover[e] = [f for f, _ in rest]
        # Neighbour across each joinable face edge
        self.nbr_f = np.full((self.m, 3), -1, dtype=np.int64)
        self.nbr_i = np.full((self.m, 3), -1, dtype=np.int64)
        for e in np.flatnonzero(self.joinable).tolist():
            (f, i), (g, j) = E[e]
            self.nbr_f[f, i], self.nbr_i[f, i] = g, j
            self.nbr_f[g, j], self.nbr_i[g, j] = f, i
        # Face edges that may receive a flap
        self.has_pair = np.zeros((self.m, 3), dtype=bool)
        self.mate = np.full(3 * self.m, -1, dtype=np.int64)       # 3*face + edge -> same of the other side
        for ps in self.pairings:
            for (f, i), (g, j) in ps:
                self.has_pair[f, i] = self.has_pair[g, j] = True
                self.mate[3 * f + i], self.mate[3 * g + j] = 3 * g + j, 3 * f + i

        self.angle = np.zeros(k)
        self.sign = np.full(k, -1, dtype=np.int64)      # +1 valley, -1 mountain
        for e, ps in enumerate(self.pairings):
            if ps:
                self.angle[e], self.sign[e] = self.fold_of(*ps[0])

    def _pair_radially(self, e: int, fs):
        """Pair the faces around a non-manifold edge so that each pair encloses solid.

        Seen along the edge, the solid lies on the decreasing-angle side of a face that
        runs with the edge and on the increasing-angle side of one that runs against it.
        """
        a, b = self.table.edges[e]
        o, u = self.V[a], self.V[b] - self.V[a]
        u = u / np.linalg.norm(u)
        ref = None
        ang = {}
        for s in fs:
            w = self.V[self.F[s[0], (s[1] + 2) % 3]] - o
            w = w - u * np.dot(w, u)
            w = w / np.linalg.norm(w)
            if ref is None:
                ref = (w, np.cross(u, w))
            ang[s] = math.atan2(np.dot(w, ref[1]), np.dot(w, ref[0]))
        plus = [s for s in fs if self._dir(e, *s) > 0]
        minus = [s for s in fs if self._dir(e, *s) < 0]
        cand = sorted((round((ang[p] - ang[q]) % (2 * math.pi), 9), p, q) for p in plus for q in minus)
        used: set = set()
        pairs = []
        for _, p, q in cand:
            if p not in used and q not in used:
                used.update((p, q))
                pairs.append((min(p, q), max(p, q)))
        rest = [s for s in fs if s not in used]
        while len(rest) >= 2:                        # same direction: still glued two by two
            pairs.append((rest[0], rest[1]))
            rest = rest[2:]
        return sorted(pairs), rest

    def fold_of(self, s0, s1) -> tuple[float, int]:
        """Fold angle away from flat in degrees and its sign (+1 valley, -1 mountain)."""
        f, i = s0
        g = s1[0]
        n1, n2 = self.normal[f], self.normal[g]
        ang = math.degrees(math.atan2(float(np.linalg.norm(np.cross(n1, n2))), float(np.dot(n1, n2))))
        d = float(np.dot(self.centroid[g] - self.V[self.F[f, i]], n1))
        return ang, (1 if d > 0 else -1)


# --------------------------------------------------------------------------
# Island growth
# --------------------------------------------------------------------------

class Sheet:
    """Printable size and flap width."""

    def __init__(self, w: float, h: float, flap: float):
        self.w, self.h, self.flap = w - FIT_SLACK_MM, h - FIT_SLACK_MM, flap
        self.flap_min = min(FLAP_MIN_MM, flap)


def _face_points(flat: np.ndarray, lengths: np.ndarray, sheet: Sheet) -> np.ndarray:
    """(m, 21, 2): corners, then two flap tips per edge for the full, the smallest and the slimmest flap.

    Slimmest = smallest height with the sides as shallow as the 30 % top allows; where even
    that one collides, the edge cannot carry a usable flap.
    """
    X = np.empty((len(flat), 21, 2))
    X[:, :3] = flat
    for i in range(3):
        a, b = flat[:, i], flat[:, (i + 1) % 3]
        for start, width in ((3, sheet.flap), (9, sheet.flap_min)):
            h, ang = _nominal_flap(lengths[:, i], width)
            X[:, start + 2 * i], X[:, start + 1 + 2 * i] = _flap_tips(a, b, h, ang, ang)
        slim = _slim_angle(lengths[:, i], h)
        X[:, 15 + 2 * i], X[:, 16 + 2 * i] = _flap_tips(a, b, h, slim, slim)
    return X


def _check_single_faces(geo: Geometry, sheet: Sheet, height: float) -> None:
    """Every triangle must fit with (at least) the smallest flaps on its glued edges."""

    def fits(f: int, k: float) -> bool:
        X = _face_points(geo.flat[f:f + 1] * k, geo.side_len[f:f + 1] * k, sheet)[0]
        keep = np.concatenate([np.ones(3, bool), np.zeros(6, bool), np.repeat(geo.has_pair[f], 2), np.zeros(6, bool)])
        return _fit_angle(X[keep], sheet.w, sheet.h) is not None

    large = np.flatnonzero(geo.side_len.max(axis=1) + 2 * sheet.flap_min > min(sheet.w, sheet.h)).tolist()
    bad = [f for f in large if not fits(f, 1.0)]
    if not bad:
        return
    best = 1.0
    for f in bad:
        if fits(f, best):
            continue
        lo, hi = 0.0, best
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fits(f, mid) else (lo, mid)
        best = lo
    max_h = math.floor(best * height * 100) / 100
    ext = geo.V.max(axis=0) - geo.V.min(axis=0)
    lying = bool(ext[2] < ext.max())
    hint = (" The model's longest extent is not along Z, so it may be lying on its side: try /prep <name> --up y "
            "(--up z for glTF), then re-run /unfold." if lying else "")
    raise UnfoldError(
        "FACE_TOO_LARGE",
        f"{len(bad)} triangles do not fit the printable area at any rotation. "
        f"The maximum height is about {max_h:g} mm; or use larger paper / a smaller margin." + hint,
        {"max_height_mm": max_h, "height_mm": height, "faces": bad[:20], "face_count": len(bad),
         "longest_axis_not_z": lying},
    )


class Builder:
    """Mutable island state.  ``merge`` is the only way islands grow."""

    def __init__(self, geo: Geometry, sheet: Sheet, X0: np.ndarray, barred: list, weld: float,
                 max_dead: int | None = None):
        self.geo, self.sheet, self.weld = geo, sheet, weld
        # How many more pairs one merge may leave without room for any flap; None = not checked
        self.max_dead = max_dead
        self.guard: frozenset = frozenset()   # edges that no merge may leave without room for any flap
        self.blocked = np.zeros(3 * geo.m, dtype=bool)      # slimmest flap hits its own island
        self.X = X0.copy()
        self.comp = np.arange(geo.m)
        self.members: dict[int, np.ndarray] = {f: np.array([f]) for f in range(geo.m)}
        self.fit: dict[int, float] = {}       # island -> rotation known to fit, in its current frame
        self.joined = np.zeros((geo.m, 3), dtype=bool)
        self.reason: dict[int, str] = {}
        # Pairs that must never coincide on paper: force_cut and non-manifold
        self.bar_f = np.full((geo.m, 3), -1, dtype=np.int64)
        self.bar_i = np.full((geo.m, 3), -1, dtype=np.int64)
        self.has_bar = False
        self.bar(barred)

    def bar(self, pairs) -> None:
        for (f, i), (g, j) in pairs:
            self.has_bar = True
            self.bar_f[f, i], self.bar_i[f, i] = g, j
            self.bar_f[g, j], self.bar_i[g, j] = f, i

    # -- queries ----------------------------------------------------------

    def is_joined(self, e: int) -> bool:
        f, i = self.geo.table.edge_faces[e][0]
        return bool(self.joined[f, i])

    def same_island(self, e: int) -> bool:
        (f, _), (g, _) = self.geo.table.edge_faces[e]
        return bool(self.comp[f] == self.comp[g])

    def gap(self, f, i, g, j, Xf=None) -> np.ndarray:
        """Largest distance between matching ends of two edge sides (arrays)."""
        Xf = self.X[f] if Xf is None else Xf
        r = np.arange(len(f))
        d1 = Xf[r, i] - self.X[g, (j + 1) % 3]
        d2 = Xf[r, (i + 1) % 3] - self.X[g, j]
        return np.maximum(np.hypot(d1[:, 0], d1[:, 1]), np.hypot(d2[:, 0], d2[:, 1]))

    def _mask(self, faces: np.ndarray, joined: np.ndarray, small: bool) -> np.ndarray:
        tips = np.repeat(self.geo.has_pair[faces] & ~joined, 2, axis=1)
        none = np.zeros_like(tips)
        return np.concatenate(
            [np.ones((len(faces), 3), bool), none if small else tips, tips if small else none, none], axis=1)

    def footprint(self, c: int, small: bool) -> np.ndarray:
        m = self.members[c]
        return self.X[m][self._mask(m, self.joined[m], small)]

    # -- merging ----------------------------------------------------------

    def _overlap(self, Xs: np.ndarray, sf: np.ndarray, big: np.ndarray, want_all: bool):
        S, B = Xs[:, :3], self.X[big, :3]
        slo, shi = S.min(1), S.max(1)
        blo, bhi = B.min(1), B.max(1)
        near = ((blo < shi.max(0)) & (bhi > slo.min(0))).all(1)
        if not near.any():
            return []
        big, B, blo, bhi = big[near], B[near], blo[near], bhi[near]
        hit = (
            (slo[:, None, 0] < bhi[None, :, 0]) & (shi[:, None, 0] > blo[None, :, 0])
            & (slo[:, None, 1] < bhi[None, :, 1]) & (shi[:, None, 1] > blo[None, :, 1])
        )
        si, bi = np.nonzero(hit)
        if not len(si):
            return []
        sep = _separation(S[si], B[bi])
        hit = sep < -SAT_EPS_MM
        if self.weld > STRICT_MM:
            # Faces meeting at a vertex: ignore an overlap as thin as the gaps _weld closes
            for d in np.flatnonzero(hit & (sep > -self.weld)).tolist():
                f, g = sf[si[d]], big[bi[d]]
                r, q = np.nonzero(self.geo.F[f][:, None] == self.geo.F[g][None, :])
                if (np.abs(S[si[d], r] - self.X[g, q]).max(axis=1, initial=0.0) < self.weld).any():
                    hit[d] = False
        deep = np.flatnonzero(hit)
        if not len(deep):
            return []
        if not want_all:                              # quick answer from the deepest pair
            d = deep[np.argmin(sep[deep])]
            if _common_area(S[si[d:d + 1]], B[bi[d:d + 1]])[0] > EPS_AREA_MM2:
                return [(int(sf[si[d]]), int(big[bi[d]]))]
        area = _common_area(S[si[deep]], B[bi[deep]])
        bad = deep[area > EPS_AREA_MM2]
        return sorted((int(min(p)), int(max(p))) for p in zip(sf[si[bad]], big[bi[bad]]))

    def _fit_merged(self, Xs, small, small_joined, big, tight: bool, known: float | None) -> float | None:
        """Rotation at which the merged footprint fits, trying the cheap answers first."""
        w, h = self.sheet.w, self.sheet.h
        corners = np.concatenate([Xs[:, :3].reshape(-1, 2), self.X[big, :3].reshape(-1, 2)])
        ext = corners.max(0) - corners.min(0) + 2 * self.sheet.flap      # a flap never sticks out further
        if ext[0] <= w and ext[1] <= h:
            return 0.0
        if ext[0] <= h and ext[1] <= w:
            return math.pi / 2
        tips = slice(9, 15) if tight else slice(3, 9)
        points = np.concatenate([
            corners,
            Xs[:, tips][np.repeat(self.geo.has_pair[small] & ~small_joined, 2, axis=1)],
            self.X[big][:, tips][np.repeat(self.geo.has_pair[big] & ~self.joined[big], 2, axis=1)],
        ])
        if known is not None:
            ew, eh = _extents(points, np.array([known]))
            if ew[0] <= w and eh[0] <= h:
                return known
        return _fit_angle(points, w, h)

    def _flaps_hit(self, X: np.ndarray, faces: np.ndarray, joined: np.ndarray, T: np.ndarray) -> np.ndarray:
        """Codes 3*face + edge of the cut edges whose slimmest flap hits one of the triangles T."""
        r, i = np.nonzero(self.geo.has_pair[faces] & ~joined)
        Q = np.stack([X[r, i], X[r, 15 + 2 * i], X[r, 16 + 2 * i], X[r, (i + 1) % 3]], axis=1)   # CCW
        tlo, thi = T.min(1), T.max(1)
        qlo, qhi = Q.min(1), Q.max(1)
        near = ((qlo < thi.max(0)) & (qhi > tlo.min(0))).all(1)
        r, i, Q, qlo, qhi = r[near], i[near], Q[near], qlo[near], qhi[near]
        a, b = np.nonzero(
            (qlo[:, None, 0] < thi[None, :, 0]) & (qhi[:, None, 0] > tlo[None, :, 0])
            & (qlo[:, None, 1] < thi[None, :, 1]) & (qhi[:, None, 1] > tlo[None, :, 1]))
        if not len(a):
            return a
        a = np.unique(a[_separation(Q[a], T[b]) < -1e-6])
        return 3 * faces[r[a]] + i[a]

    def dead_pairs(self) -> int:
        """Pairs without room for even the slimmest flap on either side."""
        b = self.blocked & self.geo.has_pair.ravel() & ~self.joined.ravel()
        return int((b & b[self.geo.mate]).sum()) // 2

    def find_blocked(self, comps) -> None:
        for c in comps:
            m = self.members[c]
            self.blocked[(3 * m[:, None] + np.arange(3)).ravel()] = False
            if len(m) > 1:
                self.blocked[self._flaps_hit(self.X[m], m, self.joined[m], self.X[m, :3])] = True

    def place(self, e: int, move_face: int | None = None):
        """Lay the smaller island against the other one along edge ``e``, without joining them.

        Returns (its number, the other number, its faces, the other faces, its new points).
        """
        geo = self.geo
        (f, i), (g, j) = geo.table.edge_faces[e]
        cs, cb = int(self.comp[f]), int(self.comp[g])
        swap = len(self.members[cs]) > len(self.members[cb]) if move_face is None else move_face == g
        if swap:
            f, i, g, j, cs, cb = g, j, f, i, cb, cs
        small, big = self.members[cs], self.members[cb]

        a, b = self.X[f, i], self.X[f, (i + 1) % 3]
        ta, tb = self.X[g, (j + 1) % 3], self.X[g, j]
        u, v = b - a, tb - ta
        c, s = float(u @ v), float(_cross(u, v))
        r = math.hypot(c, s)
        c, s = c / r, s / r
        Y = self.X[small] - (a + b) / 2
        Xs = np.empty_like(Y)
        Xs[..., 0] = c * Y[..., 0] - s * Y[..., 1]
        Xs[..., 1] = s * Y[..., 0] + c * Y[..., 1]
        Xs += (ta + tb) / 2
        return cs, cb, small, big, Xs

    def merge(self, e: int, *, forced: bool = False, move_face: int | None = None):
        """Join the islands on both sides of edge ``e``.  None on success, else (reason, info)."""
        geo = self.geo
        cs, cb, small, big, Xs = self.place(e, move_face)

        bad = self._overlap(Xs, small, big, forced)
        if bad:
            return "overlap", bad

        if self.has_bar and not forced:
            si, k = np.nonzero(self.bar_f[small] >= 0)
            of, oi = self.bar_f[small[si], k], self.bar_i[small[si], k]
            sel = self.comp[of] == cb
            if sel.any() and (self.gap(small[si[sel]], k[sel], of[sel], oi[sel], Xs[si[sel]]) < self.weld).any():
                return "force_cut", None

        # Cross edges whose two sides now lie on each other become folds
        si, k = np.nonzero(geo.nbr_f[small] >= 0)
        of, oi = geo.nbr_f[small[si], k], geo.nbr_i[small[si], k]
        sel = self.comp[of] == cb
        if self.has_bar:
            sel &= self.bar_f[small[si], k] < 0
        si, k, of, oi = si[sel], k[sel], of[sel], oi[sel]
        close = self.gap(small[si], k, of, oi, Xs[si]) < self.weld
        si, k, of, oi = si[close], k[close], of[close], oi[close]
        small_joined = self.joined[small]
        small_joined[si, k] = True
        big_before = self.joined[big]
        self.joined[of, oi] = True

        # Full flaps all round must fit; a forced or coplanar join only needs the smallest
        # ones (the flap pass then shrinks), so that flat faces are not split needlessly.
        tight = forced or bool(geo.angle[e] < COPLANAR_DEG)
        angle = self._fit_merged(Xs, small, small_joined, big, tight, self.fit.get(cb))
        if angle is None:
            self.joined[big] = big_before
            return "page_size", None

        if self.max_dead is not None or self.guard:
            hits = np.concatenate([
                self._flaps_hit(Xs, small, small_joined, self.X[big, :3]),
                self._flaps_hit(self.X[big], big, self.joined[big], Xs[:, :3]),
            ])
            new = hits[~self.blocked[hits]]
            self.blocked[new] = True
            dead = {min(a, b) for a, b in zip(new.tolist(), geo.mate[new].tolist()) if self.blocked[b]}
            crowded = self.max_dead is not None and len(dead) > self.max_dead
            if self.guard and not crowded:
                crowded = not self.guard.isdisjoint(geo.table.face_edges.ravel()[sorted(dead)].tolist())
            if crowded and not tight:
                self.blocked[new] = False
                self.joined[big] = big_before
                return "overlap", None

        self.X[small] = Xs
        self.joined[small] = small_joined
        self.comp[small] = cb
        self.members[cb] = np.concatenate([big, small])
        self.fit[cb] = angle
        del self.members[cs]
        self.fit.pop(cs, None)
        return None

    def try_edge(self, e: int, **kw) -> bool:
        """Automatic merge; remembers why it was refused."""
        if self.same_island(e):
            return False
        res = self.merge(e, **kw)
        if res is None:
            return True
        self.reason[e] = res[0]
        return False

    def cut_loose(self, faces: np.ndarray) -> list[int] | None:
        """Undo every fold around ``faces`` except coplanar ones.

        Returns the new islands by lowest face, or None if a remaining part no longer fits
        the sheet (its new cut edges need flaps too); the caller then restores a snapshot.
        """
        geo = self.geo
        r, i = np.nonzero(self.joined[faces] & (geo.angle[geo.table.face_edges[faces]] >= COPLANAR_DEG))
        f = faces[r]
        g, j = geo.nbr_f[f, i], geo.nbr_i[f, i]
        self.joined[f, i] = self.joined[g, j] = False
        parts = []
        for c in np.unique(self.comp[faces]).tolist():
            todo = set(self.members.pop(c).tolist())
            self.fit.pop(c, None)
            while todo:
                root = min(todo)
                todo.discard(root)
                stack, part = [root], [root]
                while stack:
                    q = stack.pop()
                    for n, on in zip(geo.nbr_f[q].tolist(), self.joined[q].tolist()):
                        if on and n in todo:
                            todo.discard(n)
                            stack.append(n)
                            part.append(n)
                part.sort()
                self.members[root] = np.array(part)
                parts.append(root)
        for c in parts:
            self.comp[self.members[c]] = c
        # Cut edges whose sides still meet because the paper connects around them
        same = self.comp[f] == self.comp[g]
        f, i, g, j = f[same], i[same], g[same], j[same]
        if len(f):
            meet = self.gap(f, i, g, j) < self.weld
            self.joined[f[meet], i[meet]] = self.joined[g[meet], j[meet]] = True
        for c in parts:
            angle = _fit_angle(self.footprint(c, False), self.sheet.w, self.sheet.h)
            if angle is None:
                m = self.members[c]
                if (self.joined[m] & (geo.angle[geo.table.face_edges[m]] >= COPLANAR_DEG)).any():
                    return None
                angle = _fit_angle(self.footprint(c, True), self.sheet.w, self.sheet.h)
                if angle is None:
                    return None
            self.fit[c] = angle
        self.find_blocked(parts)
        return sorted(parts)

    # -- transactions (used by the improvement passes) ----------------------

    def snapshot(self):
        return (self.X.copy(), self.comp.copy(), dict(self.members), dict(self.fit),
                self.joined.copy(), dict(self.reason), self.blocked.copy())

    def restore(self, snap) -> None:
        self.X, self.comp, self.members, self.fit, self.joined, self.reason, self.blocked = snap


# --------------------------------------------------------------------------
# Strategies
# --------------------------------------------------------------------------

def dual_graph(geo: Geometry) -> nx.MultiGraph:
    """Faces as nodes, joinable mesh edges as links (two faces may share several)."""
    G = nx.MultiGraph()
    G.add_nodes_from(range(geo.m))
    for e in np.flatnonzero(geo.joinable).tolist():
        (f, _), (g, _) = geo.table.edge_faces[e]
        G.add_edge(f, g, key=e, angle=float(geo.angle[e]), length=geo.edge_len(e))
    return G


def _strategies(geo: Geometry, G: nx.MultiGraph, edges: np.ndarray, count: int):
    """Yield (name, weight per edge, growth).  Higher weight = joined earlier.

    Coplanar edges always come first, whatever the strategy.
    """
    data = {k: d for _, _, k, d in G.edges(keys=True, data=True)}
    ang = np.array([data[e]["angle"] for e in edges.tolist()])
    ln = np.array([data[e]["length"] for e in edges.tolist()])
    rel = ln / ln.max() if len(ln) else ln
    flat = 1.0 - ang / 180.0
    ends = geo.table.edges[edges]
    d = geo.V[ends[:, 1]] - geo.V[ends[:, 0]]
    d = np.abs(d) / np.maximum(np.linalg.norm(d, axis=1), 1e-300)[:, None]

    def rings(start: int) -> np.ndarray:
        """Cut along the rings of vertices equally far from ``start``.

        Every vertex then lies on a closed cut, not at the tip of a slit, so both sides of
        the cut open up and flaps find room.  On a ball this peels strips like an orange.
        """
        level = nx.single_source_shortest_path_length(H, start)
        lv = np.array([level.get(int(x), 0) for x in ends.ravel()]).reshape(-1, 2)
        return (lv[:, 0] != lv[:, 1]) + 0.3 * flat + 0.1 * rel

    H = nx.Graph()
    H.add_nodes_from(range(len(geo.V)))
    H.add_edges_from(geo.table.edges.tolist())
    used = np.unique(geo.F)
    top, side = (int(used[np.argmax(np.round(geo.V[used, k], 6))]) for k in (2, 0))
    base = [
        ("flat_first", flat + 1e-3 * rel, "kruskal"),
        ("rings_top", rings(top), "kruskal"),
        ("rings_side", rings(side), "kruskal"),
        ("flat_first_grow", flat + 1e-3 * rel, "grow"),
        ("long_first_grow", rel + 1e-3 * flat, "grow"),
        ("flat_long", flat + 0.5 * rel, "kruskal"),
        ("flat_long_grow", flat + 0.5 * rel, "grow"),
        ("bands_z", 1.0 - d[:, 2] + 0.1 * rel, "kruskal"),
        ("columns_z", d[:, 2] + 0.1 * rel, "kruskal"),
        ("long_first", rel + 1e-3 * flat, "kruskal"),
        ("bands_z_grow", 1.0 - d[:, 2] + 0.1 * rel, "grow"),
        ("columns_z_grow", d[:, 2] + 0.1 * rel, "grow"),
        ("bands_x", 1.0 - d[:, 0] + 0.1 * rel, "kruskal"),
        ("bands_y", 1.0 - d[:, 1] + 0.1 * rel, "kruskal"),
    ]
    yield from base[:count]
    for k in range(count - len(base)):
        noise = np.random.default_rng(1000 + k).random(len(edges))
        yield (f"random_{k + 1}", flat + 0.3 * rel + (0.15, 0.4, 1.0)[k % 3] * noise,
               "grow" if k % 2 else "kruskal")


def _strategy_count(m: int) -> int:
    """Bounded by size, never by the clock: the result must not depend on machine speed."""
    for limit, n in ((60, 36), (150, 16), (400, 8), (1000, 5), (2500, 3)):
        if m <= limit:
            return n
    return 1


def _grow(B: Builder, order: np.ndarray, mode: str) -> None:
    geo = B.geo
    if mode == "kruskal":
        for e in order.tolist():
            B.try_edge(e)
        return
    # Prim-like: finish one island before starting the next
    cop = geo.angle[order] < COPLANAR_DEG
    n_flat = len(order) if cop.all() else int(np.argmin(cop))       # the coplanar edges in front
    for e in order[:n_flat].tolist():
        B.try_edge(e)
    rank = _rank_of(geo, order)
    fe = geo.table.face_edges
    tried = np.zeros(len(rank), dtype=bool)
    tried[order[:n_flat]] = True
    touched = {int(B.comp[f]) for e in order.tolist() for f, _ in geo.table.edge_faces[e]}
    seeds = sorted((-round(float(geo.area3[m].sum()), 6), int(m.min()))
                   for m in (B.members[c] for c in sorted(touched)))
    done: set[int] = set()
    for _, f0 in seeds:
        if f0 in done:
            continue
        heap: list[int] = []

        def push(faces):
            done.update(faces.tolist())
            for e in fe[faces].ravel().tolist():
                if rank[e] >= 0 and not tried[e]:
                    heapq.heappush(heap, int(rank[e]))

        push(B.members[int(B.comp[f0])])
        while heap:
            e = int(order[heapq.heappop(heap)])
            if tried[e]:
                continue
            tried[e] = True
            if B.same_island(e):
                continue
            (f, _), (g, _) = geo.table.edge_faces[e]
            new = g if B.comp[f] == B.comp[f0] else f
            faces = B.members[int(B.comp[new])]
            if B.try_edge(e):
                push(faces)


def _rank_of(geo: Geometry, order: np.ndarray) -> np.ndarray:
    rank = np.full(len(geo.table.ids), -1, dtype=np.int64)
    rank[order] = np.arange(len(order))
    return rank


def _dissolve(B: Builder, rank: np.ndarray, limit: int) -> None:
    """Try to hand the pieces of small islands over to their neighbours."""
    geo = B.geo
    fe = geo.table.face_edges
    failed: set = set()
    while len(B.members) > 1:
        todo = sorted(
            (len(m), int(m.min()), c) for c, m in B.members.items()
            if len(m) <= limit and tuple(sorted(m.tolist())) not in failed
        )
        if not todo:
            return
        c = todo[0][2]
        faces = B.members[c]
        snap = B.snapshot()
        parts = B.cut_loose(faces)
        pending = {u: B.members[u].tolist() for u in parts or ()}
        progress = True
        while pending and progress:
            progress = False
            for key in sorted(pending):
                es = []
                for f in pending[key]:
                    for i in range(3):
                        e, g = int(fe[f, i]), int(geo.nbr_f[f, i])
                        if g >= 0 and rank[e] >= 0 and int(B.comp[g]) not in pending:
                            es.append((int(rank[e]), e, f))
                for _, e, f in sorted(es):
                    if B.try_edge(e, move_face=f):
                        del pending[key]
                        progress = True
                        break
        if pending or parts is None:
            B.restore(snap)
            failed.add(tuple(sorted(faces.tolist())))


def _too_small(B: Builder, m: np.ndarray, thin: float) -> bool:
    """Is the island of faces ``m`` a scrap that the rescue below tries to join?"""
    area = B.geo.area3[m].sum()
    return bool(len(m) < SMALL_CHART_FACES or area < SMALL_CHART_MM2
                or 2 * area < thin * B.geo.side_len[m][~B.joined[m]].sum())      # as project._mean_widths


def _rescue_small(B: Builder, kept: dict[int, str], thin: float = 0.0) -> list[int]:
    """Join islands still too small after unfolding the charts (seam modes only).

    A small chart whose released seams could not be joined, or a scrap that the overlap
    cuts left over, is joined to any neighbouring island, across a kept source seam if
    need be: UV seams before material boundaries, then long flat edges.  Overlap and page
    checks as for every merge.  Returns the edges joined, in order.

    ``thin`` (mode "parts"): so is an island with less mean width than this, in mm.
    """
    geo = B.geo
    fe = geo.table.face_edges
    done: list[int] = []
    failed: set[int] = set()

    while True:
        todo = sorted((round(float(geo.area3[m].sum()), 6), len(m), int(m.min()), c) for c, m in B.members.items()
                      if c not in failed and _too_small(B, m, thin))
        if not todo:
            return done
        c = todo[0][3]
        cand = sorted(
            (kept.get(e) == "material", -round(geo.edge_len(e) * (1.0 - geo.angle[e] / 180.0), 6), e, f)
            for f in B.members[c].tolist() for i in range(3)
            for e, g in [(int(fe[f, i]), int(geo.nbr_f[f, i]))] if g >= 0 and int(B.comp[g]) != c)
        joined = None
        for B.max_dead in (0, 3):
            joined = next((e for *_, e, f in cand if B.try_edge(e, move_face=f)), None)
            if joined is not None:
                break
        if joined is None:
            failed.add(c)
        else:
            done.append(joined)


def _cut_length(B: Builder) -> float:
    return math.fsum(B.geo.edge_len(e) for e in range(len(B.geo.table.ids)) if not B.is_joined(e))


def _refine(B: Builder, edges: np.ndarray, weight: np.ndarray, target: int, budget: int,
            late: np.ndarray | None = None) -> None:
    """Simulated annealing on the contract's score: loosen a patch of faces and grow it again.

    Pairs without room for any flap stand in for overlapping flaps here.  ``budget`` counts
    merge attempts and the random numbers are seeded, so the result is the same on every machine.
    """
    geo = B.geo
    coplanar = geo.angle < COPLANAR_DEG
    fe = geo.table.face_edges
    usable = np.zeros(len(geo.angle), dtype=bool)
    usable[edges] = True
    rng = np.random.default_rng(7)

    def score():
        big = sum(len(m) ** 2 for m in B.members.values()) / geo.m ** 2
        return len(B.members) + FLAP_PENALTY * B.dead_pairs() + 0.2 * (1.0 - big)

    def patch(start: int, size: int) -> np.ndarray:
        seen, queue = {start}, [start]
        while queue and len(seen) < size:
            for g in geo.nbr_f[queue.pop(0)].tolist():
                if g >= 0 and g not in seen:
                    seen.add(g)
                    queue.append(g)
        return np.array(sorted(seen))

    now = score()
    best, best_state, total = now, B.snapshot(), budget
    while budget > 0 and best > target + 0.2:
        kind = rng.random()
        dead = np.flatnonzero(B.blocked & geo.has_pair.ravel() & ~B.joined.ravel() & B.blocked[geo.mate])
        if kind < 0.5 and len(dead):
            start = int(dead[int(rng.integers(len(dead)))]) // 3
        elif kind < 0.75:
            small = min((len(m), int(m.min()), c) for c, m in B.members.items())[2]
            start = int(rng.choice(np.sort(B.members[small])))
        else:
            start = int(rng.integers(geo.m))
        faces = patch(start, int(rng.choice((2, 4, 6, 10))))
        if rng.random() < 0.05:
            faces = np.sort(np.concatenate([B.members[c] for c in np.unique(B.comp[faces]).tolist()]))
        snap = B.snapshot()
        budget -= 2
        if B.cut_loose(faces) is not None:
            mine = np.unique(fe[faces])
            mine = mine[usable[mine]]
            noise = weight[mine] + (0.1, 0.3, 1.0)[int(rng.integers(3))] * rng.random(len(mine))
            keys = (mine, -np.round(noise, 9), ~coplanar[mine])
            order = mine[np.lexsort(keys if late is None else (*keys, late[mine]))]
            B.max_dead = (0, 0, 1, 2, 3)[int(rng.integers(5))]
            for e in order.tolist():
                if not B.same_island(e):
                    B.try_edge(e)
                    budget -= 1
            new = score()
            heat = 0.12 * max(budget, 0) / total + 0.02
            if new <= now - heat * math.log(1.0 - rng.random()):
                now = new
                if now < best - 1e-9:
                    best, best_state = now, B.snapshot()
                continue
        B.restore(snap)
    B.restore(best_state)


def _flap_trouble(B: Builder, threshold: float) -> tuple[list[int], int]:
    """Automatic flaps that really overlap something: edges of the visible ones, number of hidden ones."""
    T = copy.copy(B)
    T.X = B.X.copy()
    islands = [_orient(T, c, B.sheet) for c in sorted(T.members)]
    found = [(e, p) for e, ps in enumerate(B.geo.pairings) if not T.is_joined(e) for p in ps]
    pairs = [p for _, p in found]
    placer = FlapPlacer(B.geo, T.X, T.joined, islands, pairs, [False] * len(pairs), B.sheet, threshold)
    placer.place_automatic()
    placer.record_overlaps([""] * len(pairs))
    return sorted(found[p][0] for p, fl in placer.placed.items() if fl.overlaps), len(placer.auto_hidden)


def solve_base(geo: Geometry, sheet: Sheet, X0: np.ndarray, weld: float, threshold: float,
               excluded: frozenset = frozenset(), late: frozenset = frozenset()):
    """Best pattern without edge overrides: (strategy name, builder, edge order).

    Score (contract section 6): islands + 0.25 x overlapping flaps, then cut length.  Every
    strategy runs twice: growing freely, and refusing merges that take away the last room
    for a flap ("_room").  One pattern is improved by annealing; the best few are then
    compared with their flaps really placed.  ``excluded`` edges (source seams that stay
    cut) are never joined: each chart is unfolded on its own.  ``late`` edges (released source
    seams) come after all others in every order, so that a cycle is closed there and the cut
    stays on the seam.
    """
    G = dual_graph(geo)
    if excluded:
        G.remove_edges_from([(geo.table.edge_faces[e][0][0], geo.table.edge_faces[e][1][0], e)
                             for e in sorted(excluded)])
    edges = np.array(sorted(k for _, _, k in G.edges(keys=True)), dtype=np.int64)
    floor = nx.number_connected_components(G)
    barred = [p for e, ps in enumerate(geo.pairings) if not geo.joinable[e] for p in ps]
    coplanar = geo.angle[edges] < COPLANAR_DEG
    is_late = np.zeros(len(geo.table.ids), dtype=bool)
    is_late[sorted(late)] = True
    found = []

    def offer(name, B, order):
        estimate = len(B.members) + FLAP_PENALTY * B.dead_pairs()
        found.append(((estimate, round(_cut_length(B), 6), len(found)), name, B, order))

    count = _strategy_count(geo.m)
    for n, (name, weight, mode) in enumerate(_strategies(geo, G, edges, count)):
        keys = (edges, -np.round(weight, 9), ~coplanar)
        order = edges[np.lexsort((*keys, is_late[edges]) if late else keys)]
        for max_dead in (None, 0):
            B = Builder(geo, sheet, X0, barred, weld, max_dead)
            _grow(B, order, mode)
            if max_dead is None:
                B.find_blocked(B.members)
                if len(B.members) > floor:
                    B.max_dead = 3
            if len(B.members) > floor:
                _dissolve(B, _rank_of(geo, order), 12)
            offer(name if max_dead is None else name + "_room", B, order)

    found.sort(key=lambda t: t[0])
    target = max(floor, math.ceil(float(geo.area3.sum()) / (sheet.w * sheet.h)))
    if found[0][0][0] > target and len(edges):
        # Annealing gets further from a pattern with room for every flap than from the best one
        _, name, start, order = min(found, key=lambda t: (t[2].dead_pairs(), t[0]))
        weight = np.zeros(len(geo.table.ids))
        ln = np.array([geo.edge_len(e) for e in edges.tolist()])
        weight[edges] = 1.0 - geo.angle[edges] / 180.0 + 0.3 * ln / ln.max()
        B = copy.copy(start)
        B.restore(start.snapshot())
        _refine(B, edges, weight, target, min(REFINE_ATTEMPTS, 80 * len(edges)), is_late if late else None)
        offer(name + "+refine", B, order)
        found.sort(key=lambda t: t[0])
    best = None
    for (_, cut, n), name, B, order in found[:FINALISTS]:
        overlapping, hidden = _flap_trouble(B, threshold)
        key = (len(B.members) + FLAP_PENALTY * (len(overlapping) + hidden), cut, n)
        if best is None or key < best[0]:
            best = (key, name, B, order)
        if best[0][0] == floor:
            break
    return best[1], best[2], best[3]


def _edited_groups(B: Builder, cuts: set[int], joins: list[int]) -> list[np.ndarray]:
    """Faces of the automatic islands that the edge overrides really change.

    Islands linked by a forced join form one group; everything outside the groups stays
    exactly as it is.  Overrides that the automatic solution already satisfies change nothing.
    """
    G = nx.Graph()
    for e in sorted(cuts) + joins:
        if B.geo.joinable[e] and B.is_joined(e) == (e in cuts):
            (f, _), (g, _) = B.geo.table.edge_faces[e]
            G.add_edge(int(B.comp[f]), int(B.comp[g]))
    return [np.sort(np.concatenate([B.members[c] for c in group]))
            for group in sorted(sorted(g) for g in nx.connected_components(G))]


def edit_islands(B: Builder, X0: np.ndarray, order: np.ndarray, cuts: set[int], joins: list[int]) -> np.ndarray:
    """Apply force_cut / force_join to the automatic solution in ``B``; returns a mask of edited faces.

    Only the islands of an edited group are rebuilt, and only among themselves: forced joins
    first, then the automatic folds, then whatever else fits.
    """
    geo = B.geo
    ids = geo.table.ids
    for e in joins:
        if not geo.joinable[e]:
            why = "boundary edge with only one face" if geo.boundary[e] else "non-manifold edge or two oppositely oriented faces"
            raise UnfoldError(
                "JOIN_INVALID", f"Cannot force-join {ids[e]}: {why}.",
                {"edge": ids[e], "faces": [f for f, _ in geo.table.edge_faces[e]]},
            )
    groups = _edited_groups(B, cuts, joins)
    B.bar(p for e in sorted(cuts) for p in geo.pairings[e])
    was_fold = [B.is_joined(e) for e in order.tolist()]
    edited = np.zeros(geo.m, dtype=bool)
    for faces in groups:
        edited[faces] = True
        for c in np.unique(B.comp[faces]).tolist():
            del B.members[c]
            B.fit.pop(c, None)
        B.members.update((f, np.array([f])) for f in faces.tolist())
        B.comp[faces] = faces
        B.X[faces] = X0[faces]
        B.joined[faces] = False
        B.blocked[(3 * faces[:, None] + np.arange(3)).ravel()] = False
        inside = np.zeros(geo.m, dtype=bool)
        inside[faces] = True

        def local(e):
            return all(inside[f] for f, _ in geo.table.edge_faces[e])

        B.max_dead = None
        _force_joins(B, [e for e in joins if local(e)])
        free = [(e, fold) for e, fold in zip(order.tolist(), was_fold) if e not in cuts and local(e)]
        folds = [e for e, fold in free if fold]
        while folds:    # repeated: a part may only fit once the piece its flap pointed at is there
            left, merged = [], False
            for e in folds:
                if B.same_island(e):
                    continue
                if B.try_edge(e):
                    merged = True
                elif B.reason[e] == "page_size":
                    left.append(e)
            folds = left if merged else []
        # Join leftovers where flaps keep their room, then where it costs less than an island
        B.find_blocked(np.unique(B.comp[faces]).tolist())
        for B.max_dead in (0, 3):
            for e, _ in free:
                B.try_edge(e)
    return edited


def _force_joins(B: Builder, joins: list[int]) -> None:
    ids = B.geo.table.ids
    forced_ids = [ids[e] for e in joins]
    waiting, stalled = list(joins), 0
    while waiting:
        e = waiting.pop(0)
        if B.same_island(e):
            if B.is_joined(e):
                continue
            raise UnfoldError(
                "JOIN_CYCLE",
                f"Cannot force-join {ids[e]}: the forced joins form a closed loop that cannot be flattened.",
                {"edge": ids[e], "forced_edges": forced_ids},
            )
        res = B.merge(e, forced=True)
        if res is None:
            stalled = 0
            continue
        if res[0] == "page_size" and stalled < len(waiting):
            stalled += 1            # may fit once the part its flap points at has joined
            waiting.append(e)
            continue
        if res[0] == "overlap":
            raise UnfoldError(
                "JOIN_OVERLAP", f"Cannot force-join {ids[e]}: the faces would overlap when flattened.",
                {"edge": ids[e], "overlapping_faces": [list(p) for p in res[1][:20]],
                 "overlap_count": len(res[1]), "forced_edges": forced_ids},
            )
        raise UnfoldError(
            "JOIN_TOO_LARGE", f"Cannot force-join {ids[e]}: the merged island does not fit the printable area of the page.",
            {"edge": ids[e], "forced_edges": forced_ids,
             "printable_mm": [round(B.sheet.w, 3), round(B.sheet.h, 3)]},
        )


# --------------------------------------------------------------------------
# Seams from the source model: UV charts and material boundaries
# --------------------------------------------------------------------------

NO_UV_ACTION = {"uv": "cut along UV seams", "material": "cut along materials", "parts": "plan parts inside the UV seams"}


def _no_uv(mode: str, reason: str) -> UnfoldError:
    why = {
        "missing": "work/uv_source.json is missing (the source file has no UV, or the UV was dropped or baked by --decimate)",
        "stale": "work/uv_source.json does not match the current normalized.obj (re-run /prep)",
        "invalid": "work/uv_source.json is corrupted or malformed (re-run /prep)",
    }[reason]
    return UnfoldError(
        "NO_UV",
        f"Cannot {NO_UV_ACTION[mode]}: {why}. "
        "Use --seams auto to unfold automatically.",
        {"seam_source": mode, "reason": reason},
    )


def source_seams(geo: Geometry, uv_data: dict | None, mesh_hash: str, mode: str) -> dict[int, str]:
    """Joinable edges the source model already cuts: edge -> "uv_seam" | "material".

    Material boundary: the two faces use different materials.  UV seam (not in mode "material"):
    the two faces give a shared corner different UVs (beyond UV_TOL), or only one of them
    has UVs.  Faces missing from uv_source.json have no UV and material -1.
    """
    if uv_data is None:
        raise _no_uv(mode, "missing")
    if not isinstance(uv_data, dict) or not isinstance(uv_data.get("faces"), list):
        raise _no_uv(mode, "invalid")
    if uv_data.get("mesh_hash") != mesh_hash:
        raise _no_uv(mode, "stale")
    uv = np.zeros((geo.m, 3, 2))
    mat = np.full(geo.m, -1, dtype=np.int64)
    has = np.zeros(geo.m, dtype=bool)
    try:
        for rec in uv_data["faces"]:
            f = int(rec["face"])
            t = np.asarray(rec["uv"], dtype=float)
            if not 0 <= f < geo.m or t.shape != (3, 2) or not np.isfinite(t).all():
                raise ValueError(f)
            uv[f], mat[f], has[f] = t, int(rec["material"]), True
    except (KeyError, TypeError, ValueError):
        raise _no_uv(mode, "invalid") from None
    out: dict[int, str] = {}
    for e in np.flatnonzero(geo.joinable).tolist():
        (f, i), (g, j) = geo.table.edge_faces[e]
        if mat[f] != mat[g]:
            out[e] = "material"
        elif mode != "material" and (has[f] != has[g] or has[f] and max(
                float(np.abs(uv[f, i] - uv[g, (j + 1) % 3]).max()),
                float(np.abs(uv[f, (i + 1) % 3] - uv[g, j]).max())) > UV_TOL):
            out[e] = "uv_seam"        # joinable: f's corner i is g's corner j+1 and vice versa
    return out


def plan_charts(geo: Geometry, src: dict[int, str], small_faces: int = SMALL_CHART_FACES,
                small_area: float = SMALL_CHART_MM2) -> tuple[frozenset, dict]:
    """Charts and which source seams stay cut.  Returns (edges kept cut, stats).

    Charts are the faces connected across joinable edges that are not source seams.  A chart
    with fewer than ``small_faces`` faces or less than ``small_area`` mm2 is merged into one
    neighbour, smallest first, by releasing the seams between the two: the neighbour across
    UV seams only if there is one (material boundaries stay cut when possible), then the
    longest and flattest common border.  Merged charts may merge again while still small.
    Released seams are ordinary joinable edges for the solver, which joins them only if the
    pieces do not overlap and still fit the page; one neighbour only, so a small chart never
    bridges two large ones.
    """
    parent = list(range(geo.m))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    for e in np.flatnonzero(geo.joinable).tolist():
        if e not in src:
            union(geo.table.edge_faces[e][0][0], geo.table.edge_faces[e][1][0])
    chart = [find(f) for f in range(geo.m)]
    faces_of: dict[int, int] = {}
    area_of: dict[int, float] = {}
    for f in range(geo.m):
        faces_of[chart[f]] = faces_of.get(chart[f], 0) + 1
        area_of[chart[f]] = area_of.get(chart[f], 0.0) + float(geo.area3[f])
    n_charts = len(faces_of)
    border: dict[tuple[int, int], list[int]] = {}
    for e in sorted(src):
        a, b = chart[geo.table.edge_faces[e][0][0]], chart[geo.table.edge_faces[e][1][0]]
        if a != b:
            border.setdefault((min(a, b), max(a, b)), []).append(e)

    released: set[int] = set()
    stuck: set[int] = set()
    while True:
        small = sorted((round(area_of[c], 6), faces_of[c], c) for c in faces_of
                       if c not in stuck and (faces_of[c] < small_faces or area_of[c] < small_area))
        if not small:
            break
        c = small[0][2]
        cand: dict[int, list[int]] = {}
        for (a, b), es in border.items():
            ra, rb = find(a), find(b)
            if ra != rb and c in (ra, rb):
                cand.setdefault(rb if ra == c else ra, []).extend(es)
        best = None
        for h, es in sorted(cand.items()):
            uv_only = [e for e in es if src[e] == "uv_seam"]
            use = uv_only or es
            weight = math.fsum(geo.edge_len(e) * (1.0 - geo.angle[e] / 180.0) for e in use)
            key = (not uv_only, -round(weight, 6), h)
            if best is None or key < best[0]:
                best = (key, h, use)
        if best is None:
            stuck.add(c)            # a body made of one small chart: nothing to merge with
            continue
        h = best[1]
        released.update(best[2])
        union(c, h)
        r = find(c)
        for d in (c, h):
            if d != r:
                faces_of[r] += faces_of.pop(d)
                area_of[r] += area_of.pop(d)
                if d in stuck:
                    stuck.discard(d)
    kept = frozenset(e for e in src if e not in released)
    return kept, {"source": n_charts, "merged": len(faces_of), "released_seams": len(released)}


# --------------------------------------------------------------------------
# Whole parts
# --------------------------------------------------------------------------

class PartPlanner:
    """Merges the single faces in ``B`` into whole parts (contract 6b).

    Parts are the islands of ``B`` and carry its island numbers.  Only the borders of a part
    that just grew are looked at again: a refused merge stays refused until one of the two
    parts changes.  Ties are broken by lowest faces, never by island numbers.
    """

    def __init__(self, B: Builder, barriers):
        geo = B.geo
        self.B, self.geo = B, geo
        self.order: list[int] = []               # edges the parts were merged along
        k = len(geo.table.ids)
        self.length = np.array([geo.edge_len(e) for e in range(k)])
        self.weight = self.length * (1.0 - geo.angle / 180.0) ** 2
        self.low = {f: f for f in range(geo.m)}
        self.area = {f: float(geo.area3[f]) for f in range(geo.m)}
        self.rim = {f: float(geo.side_len[f].sum()) for f in range(geo.m)}       # perimeter, darts included
        self.stamp = {f: 0 for f in range(geo.m)}                                # changes when the part does
        # part -> neighbour -> edges between them; both directions share one list
        self.border: dict[int, dict[int, list[int]]] = {f: {} for f in range(geo.m)}
        self._row = np.zeros(geo.m, dtype=np.int64)
        for e in np.flatnonzero(geo.joinable).tolist():
            if e not in barriers:
                (f, _), (g, _) = geo.table.edge_faces[e]
                es = self.border[f].setdefault(g, [])
                self.border[g][f] = es
                es.append(e)

    def runs(self, edges) -> list[list[int]]:
        """Edges grouped by shared mesh vertices, longest run first."""
        G = nx.Graph()
        for e in edges:
            a, b = self.geo.table.edges[e]
            G.add_edge(int(a), int(b), e=e)
        found = [sorted(d["e"] for _, _, d in G.subgraph(c).edges(data=True)) for c in nx.connected_components(G)]
        return sorted(found, key=lambda es: (-round(self.total(es), 6), es))

    def total(self, edges) -> float:
        return math.fsum(self.length[e] for e in edges)

    def longest(self, edges) -> int:
        return min(edges, key=lambda e: (-round(float(self.length[e]), 6), e))

    def meet(self, placed, edges) -> np.ndarray:
        """Which border edges coincide on paper when the small part lies as in ``placed`` (Builder.place)."""
        cs, _, small, _, Xs = placed
        self._row[small] = np.arange(len(small))
        sides = np.array([s if self.B.comp[s[0][0]] == cs else (s[1], s[0])
                          for s in (self.geo.table.edge_faces[e] for e in edges)])
        (f, i), (g, j) = sides[:, 0].T, sides[:, 1].T
        return self.B.gap(f, i, g, j, Xs[self._row[f]]) < self.B.weld

    def join(self, e: int) -> int | None:
        """Merge the two parts along ``e``; the number of the merged part, or None if it is refused."""
        B = self.B
        (f, _), (g, _) = self.geo.table.edge_faces[e]
        a, b = int(B.comp[f]), int(B.comp[g])
        if B.merge(e) is not None:
            return None
        c = int(B.comp[f])
        d = b if c == a else a
        m = B.members[c]
        self.order.append(e)
        self.low[c] = min(self.low[c], self.low.pop(d))
        self.area[c] += self.area.pop(d)
        del self.rim[d]
        self.rim[c] = float(self.geo.side_len[m][~B.joined[m]].sum())
        self.stamp[c] += self.stamp.pop(d) + 1
        del self.border[c][d]
        for n, es in self.border.pop(d).items():
            if n != c:
                del self.border[n][d]
                mine = self.border[c].setdefault(n, [])
                self.border[n][c] = mine
                mine += es
        return c

    def whole_borders(self) -> None:
        """Step 1: merge where every edge of the longest run closes; the best border first.

        A border that is short beside both parts is no border to merge along: two strips that
        touch at a tip stay two parts.  Coplanar borders are exempt, so a flat face stays whole.
        """
        heap: list[tuple] = []

        def push(a: int, b: int) -> None:
            es, rim = self.border[a][b], min(self.rim[a], self.rim[b])
            if self.total(es) < PART_BORDER_SHARE * rim and (self.geo.angle[es] >= COPLANAR_DEG).any():
                return                  # looked at again when one of the two has changed
            gain = math.fsum(self.weight[e] for e in es) / rim
            la, lb = self.low[a], self.low[b]
            heapq.heappush(heap, (-round(gain, 6), min(la, lb), max(la, lb), a, b, self.stamp[a], self.stamp[b]))

        for a in sorted(self.border):
            for b in self.border[a]:
                if a < b:
                    push(a, b)
        while heap:
            *_, a, b, sa, sb = heapq.heappop(heap)
            if self.stamp.get(a) != sa or self.stamp.get(b) != sb:
                continue                # one of them has changed since; that border was queued again
            run = self.runs(self.border[a][b])[0]
            e = self.longest(run)
            if self.meet(self.B.place(e), run).all():
                c = self.join(e)
                if c is not None:
                    for n in self.border[c]:
                        push(c, n)

    def small_parts(self) -> None:
        """Step 2: a small part joins its best neighbour; what does not close stays open as short darts."""
        limit = SMALL_PART_SHARE * float(self.geo.area3.sum())
        stuck: set[int] = set()
        while True:
            todo = [(round(a, 6), self.low[c], c) for c, a in self.area.items() if a < limit and c not in stuck]
            if not todo:
                return
            c = min(todo)[2]
            merged = next((d for *_, e in self._offers(c) if (d := self.join(e)) is not None), None)
            if merged is None:
                stuck.add(c)
            else:
                stuck.discard(c)
                stuck -= {merged, *self.border[merged]}         # its neighbours have a new choice

    def _offers(self, c: int) -> list[tuple]:
        """Every way to lay part ``c`` against a neighbour with short enough darts, best first."""
        B, offers = self.B, []
        for n, es in self.border[c].items():
            size = math.sqrt(self.area[c] + self.area[n])
            done: set[int] = set()
            for e in sorted(es):
                if e in done:
                    continue            # closes together with an earlier edge: the same position
                placed = B.place(e)
                on = self.meet(placed, es)
                closed = [x for x, ok in zip(es, on) if ok]
                done.update(closed)
                darts = [self.total(r) for r in self.runs([x for x, ok in zip(es, on) if not ok])]
                if darts and darts[0] > DART_SHARE * 2 * size:
                    continue
                _, _, _, big, Xs = placed
                points = np.concatenate([Xs[:, :3].reshape(-1, 2), B.X[big, :3].reshape(-1, 2)])
                compact = size ** 2 / float(shapely.area(shapely.convex_hull(shapely.multipoints(points))))
                value = self.total(closed) / self.rim[c] + 0.5 * compact - math.fsum(darts) / size
                offers.append((-round(value, 6), self.low[n], e))
        return sorted(offers)


def solve_parts(geo: Geometry, sheet: Sheet, X0: np.ndarray, weld: float, kept: dict[int, str],
                threshold: float = 3.0):
    """The planned parts as islands: ("parts", builder, folds in the order they were made).

    ``kept``: source seams that no merge may cross (edge -> kind); only the final rescue may.
    The order holds the folds of the plan and nothing else, so an edited group is rebuilt
    without ever joining across the border of a part, a dart or a kept seam on its own.

    A plan that leaves long seams without room for a flap is made again with those seams
    guarded: a merge that would close in the second side of one is refused.  Everything else
    is planned as before, and the new plan counts only if fewer flaps overlap something and
    no more scraps are left alone.
    """
    barred = [p for e, ps in enumerate(geo.pairings) if not geo.joinable[e] for p in ps]

    def attempt(guard: frozenset):
        plan = PartPlanner(Builder(geo, sheet, X0, barred, weld), kept)
        B = plan.B
        B.guard = guard
        plan.whole_borders()
        plan.small_parts()
        B.find_blocked(B.members)
        first = plan.order + _rescue_small(B, kept, THIN_PART_MM)
        rest = sorted({int(e) for e in geo.table.face_edges[B.joined]} - set(first))
        scraps = sum(_too_small(B, m, THIN_PART_MM) for m in B.members.values())
        return B, np.array(first + rest, dtype=np.int64), _flap_trouble(B, threshold)[0], scraps

    guard: frozenset = frozenset()
    best = attempt(guard)
    trouble = best[2]
    for _ in range(GUARD_ROUNDS):
        if not best[2] or guard.issuperset(trouble):
            break
        guard |= frozenset(trouble)
        again = attempt(guard)
        trouble = again[2]
        if len(trouble) < len(best[2]) and again[3] <= best[3]:
            best = again
    return "parts", best[0], best[1]


# --------------------------------------------------------------------------
# Final islands
# --------------------------------------------------------------------------

def _weld(B: Builder) -> np.ndarray:
    """Close the hairline gaps left by rounding noise in the source coordinates.

    Only islands whose folds do not meet exactly are touched; there every group of corners
    that is one point on paper moves to its mean (by less than WELD_MM).  Returns a mask of
    the faces involved; everywhere else lengths stay exact.
    """
    geo = B.geo
    mask = np.zeros(geo.m, dtype=bool)
    f, i = np.nonzero(B.joined)
    if not len(f):
        return mask
    g, j = geo.nbr_f[f, i], geo.nbr_i[f, i]
    for c in {int(c) for c in B.comp[f[B.gap(f, i, g, j) > SAT_EPS_MM]]}:
        mask[B.members[c]] = True
    if not mask.any():
        return mask
    G = nx.Graph()
    for a, p, b, q in zip(f.tolist(), i.tolist(), g.tolist(), j.tolist()):
        if mask[a]:
            G.add_edge((a, p), (b, (q + 1) % 3))
            G.add_edge((a, (p + 1) % 3), (b, q))
    P = B.X[:, :3].copy()
    for group in nx.connected_components(G):
        r, k = np.array(sorted(group)).T
        P[r, k] = B.X[r, k].mean(axis=0)
    B.X[mask] = _face_points(P[mask], geo.side_len[mask], B.sheet)
    return mask


def _overlapping(P: np.ndarray, faces: np.ndarray) -> list[list[int]]:
    """Face pairs with a common area, found independently of Builder's bookkeeping (STRtree)."""
    polys = shapely.polygons(P[faces])
    a, b = shapely.STRtree(polys).query(polys, predicate="intersects")
    a, b = faces[a[a < b]], faces[b[a < b]]
    bad = _common_area(P[a], P[b]) > EPS_AREA_MM2
    return [[int(x), int(y)] for x, y in zip(a[bad], b[bad])]


class Island:
    def __init__(self, faces: np.ndarray, tight: bool = False):
        self.faces = faces          # ascending
        self.id = ""
        self.tight = tight          # full flaps all round would not fit: the flap pass must check
        self.area = 0.0
        self.bbox: list[float] = []


def _orient(B: Builder, c: int, sheet: Sheet) -> Island:
    """Rotate an island into its canonical orientation, where it fits the sheet unrotated.

    Starting from a frame tied to the lowest face makes the result a function of the
    island alone, so page locks (which store a rotation) survive edits elsewhere.
    """
    geo = B.geo
    isl = Island(np.sort(B.members[c]))
    f0 = int(isl.faces[0])
    o = B.X[f0, 0].copy()
    d = B.X[f0, 1] - o
    phi = -math.atan2(d[1], d[0])
    known = [(B.fit[c] - phi) % math.pi] if c in B.fit else []

    hull = _hull(_rotate(B.footprint(c, False) - o, phi))
    angs = _candidate_angles(hull)
    ew, eh = _extents(hull, angs)
    tol = 0.9 * FIT_SLACK_MM        # _weld may have moved corners a little since the last merge
    ok = np.flatnonzero((ew <= sheet.w + tol) & (eh <= sheet.h + tol))
    if len(ok):
        half = len(angs) // 2
        on_grid = (np.arange(len(angs)) % half) >= half - len(_GRID)
        # smallest box first; a 2 degree grid angle only if no hull edge can be axis-parallel
        pick = angs[ok[np.lexsort((np.round(angs[ok], 7), np.round((ew * eh)[ok], 5), on_grid[ok]))[0]]]
    else:
        pick = None
        if known:
            kw, kh = _extents(hull, np.array(known))
            if kw[0] <= sheet.w + tol and kh[0] <= sheet.h + tol:
                pick = known[0]
        if pick is None:
            isl.tight = True
            hull = _hull(_rotate(B.footprint(c, True) - o, phi))
            angs = np.concatenate([_candidate_angles(hull), angs, known])
            ew, eh = _extents(hull, angs)
            slack = np.minimum(sheet.w - ew, sheet.h - eh)
            n = np.lexsort((np.round(angs, 7), -np.round(slack, 6)))[0]
            if slack[n] < -0.9 * FIT_SLACK_MM:
                raise UnfoldError("INTERNAL_CHECK", "Island does not fit the page despite the earlier check.", {"face": f0})
            pick = angs[n]
    B.X[isl.faces] = _rotate(B.X[isl.faces] - o, phi + float(pick))
    return isl


# --------------------------------------------------------------------------
# Flaps
# --------------------------------------------------------------------------

class Flap:
    __slots__ = ("side", "height", "taper", "points", "poly", "full", "overlaps", "forced")

    def __init__(self, side: int, height: float, taper: float, points: np.ndarray, full: bool):
        self.side, self.height, self.taper, self.points, self.full = side, height, taper, points, full
        self.poly = None            # shapely polygon, made when first needed
        self.overlaps: list = []
        self.forced = False         # kept although nothing collision-free was found


class FlapPlacer:
    """Chooses side and shape of one flap per pair.

    ``pairs`` is a list of ((face, local edge), (face, local edge)); pair numbers
    below are indices into it.
    """

    def __init__(self, geo: Geometry, X: np.ndarray, joined: np.ndarray, islands: list[Island],
                 pairs: list, slit: list[bool], sheet: Sheet, fold_threshold: float):
        self.geo, self.X, self.joined, self.sheet = geo, X, joined, sheet
        self.islands, self.pairs, self.slit = islands, pairs, slit
        self.isl_of = np.zeros(geo.m, dtype=np.int64)
        for n, isl in enumerate(islands):
            self.isl_of[isl.faces] = n
        self.flat_fold = geo.angle < max(fold_threshold, COPLANAR_DEG)
        self.polys = shapely.polygons(X[:, :3])
        self.trees = [shapely.STRtree(self.polys[isl.faces]) for isl in islands]
        self.placed: dict[int, Flap] = {}                       # pair -> visible flap
        self.auto_hidden: dict[int, Flap] = {}                  # pair -> flap that has no room anywhere
        self.no_room: set[int] = set()                          # auto_hidden before the overrides
        self.on: list[set[int]] = [set() for _ in islands]      # island -> pairs with a flap there
        self.open: list[set[int]] = [set() for _ in islands]    # island -> undecided pairs touching it
        for p, sides in enumerate(pairs):
            if not slit[p]:
                for f, _ in sides:
                    self.open[self.isl_of[f]].add(p)
        self.allowed: dict[int, tuple[int, ...]] = {}           # pairs restricted to one side
        self._limits: dict[tuple[int, int], tuple] = {}
        self._options: dict[tuple[int, int], list[Flap]] = {}

    def island(self, p: int, side: int) -> int:
        return int(self.isl_of[self.pairs[p][side][0]])

    # -- shapes -------------------------------------------------------------

    def _fan(self, f: int, i: int, at_b: bool, flat_only: bool):
        """Paper angle around one end of edge (f, i), and the face edge where the fan ends."""
        geo = self.geo
        total = 0.0
        for _ in range(geo.m + 1):
            total += float(geo.corner[f, (i + 1) % 3 if at_b else i])
            k = (i + 1) % 3 if at_b else (i + 2) % 3
            if not self.joined[f, k] or (flat_only and not self.flat_fold[geo.table.face_edges[f, k]]):
                return total, (f, k)
            f, i = int(geo.nbr_f[f, k]), int(geo.nbr_i[f, k])
        return total, (f, i)

    def limits(self, p: int, side: int):
        if (p, side) not in self._limits:
            self._limits[p, side] = self._corner_limits(p, side)
        return self._limits[p, side]

    def _corner_limits(self, p: int, side: int):
        """Side angles (at a, at b) that respect sharp corners: a careful and a generous version.

        Careful: share the free angle with a possible flap on the next cut edge, and do not
        reach past the corner of the face the flap is glued behind.
        """
        (f, i), (g, j) = self.pairs[p][side], self.pairs[p][1 - side]
        opposite = bool(self.geo.F[f, i] == self.geo.F[g, (j + 1) % 3])
        floor, clear = math.radians(FLAP_TAPER_FLOOR_DEG), math.radians(0.5)
        careful, generous = [], []
        for at_b in (False, True):
            fan, (nf, nk) = self._fan(f, i, at_b, False)
            room = 2 * math.pi - fan
            share = room / 2 if self.geo.has_pair[nf, nk] else room
            behind, _ = self._fan(g, j, at_b != opposite, True)
            careful.append(max(floor, min(share - clear, max(behind, math.radians(25.0)))))
            generous.append(max(floor, room - clear))
        return careful, generous

    def _shape(self, p: int, side: int, h: float, lim, full_h: float, relax: bool = False) -> Flap | None:
        f, i = self.pairs[p][side]
        a, b = self.X[f, i], self.X[f, (i + 1) % 3]
        length = float(self.geo.side_len[f, i])
        ang = float(_nominal_flap(length, h)[1])
        aa, ab = min(ang, lim[0]), min(ang, lim[1])
        if h * (1 / math.tan(aa) + 1 / math.tan(ab)) > (1 - FLAP_TOP_RATIO) * length * (1 + 1e-9):
            if not relax:
                return None
            aa = ab = ang
        ta, tb = _flap_tips(a, b, h, aa, ab)
        return Flap(side, h, math.degrees(min(aa, ab)), np.array([a, b, tb, ta]), h >= full_h - 1e-9)

    def _heights(self, p: int, side: int) -> list[float]:
        f, i = self.pairs[p][side]
        hi = float(_nominal_flap(self.geo.side_len[f, i], self.sheet.flap)[0])
        lo = min(hi, self.sheet.flap_min)
        return np.linspace(hi, lo, FLAP_STEPS).tolist() if hi > lo else [hi]

    def options(self, p: int, side: int) -> list[Flap]:
        """Shapes clear of the faces of their own island, best first: tallest, then careful corners."""
        if (p, side) not in self._options:
            self.prepare([(p, side)])
        return self._options[p, side]

    def prepare(self, keys) -> None:
        """Compute ``options`` in bulk, island by island."""
        tries: dict[int, list[tuple[tuple[int, int], Flap]]] = {}
        for p, side in keys:
            if (p, side) in self._options:
                continue
            self._options[p, side] = []
            hs = self._heights(p, side)
            length = float(self.geo.side_len[self.pairs[p][side]])
            for h in hs:
                slim = float(_slim_angle(length, h))
                last = None
                for lim in (*self.limits(p, side), (slim, slim)):
                    fl = self._shape(p, side, h, lim, hs[0])
                    if fl is None or (last is not None and np.array_equal(last.points, fl.points)):
                        continue
                    last = fl
                    tries.setdefault(self.island(p, side), []).append(((p, side), fl))
        for n, items in tries.items():
            polys = shapely.polygons(np.array([fl.points for _, fl in items]))
            a, b = self.trees[n].query(polys)
            shapes = np.array([fl.points for _, fl in items])
            area = _common_area(shapes[a], self.X[self.islands[n].faces[b], :3])
            clear = np.ones(len(items), dtype=bool)
            clear[a[area > EPS_AREA_MM2]] = False
            for (key, fl), ok, poly in zip(items, clear.tolist(), polys):
                if ok:
                    fl.poly = poly
                    self._options[key].append(fl)

    def fallback(self, p: int, side: int) -> Flap:
        """The smallest allowed flap, kept although it overlaps something."""
        hs = self._heights(p, side)
        fl = self._shape(p, side, hs[-1], self.limits(p, side)[0], hs[0], relax=True)
        fl.forced = True
        return fl

    # -- collisions -----------------------------------------------------------

    @staticmethod
    def _polygon(fl: Flap):
        if fl.poly is None:
            fl.poly = shapely.polygons(fl.points)
        return fl.poly

    def _face_hits(self, fl: Flap, n: int) -> list[tuple[int, float]]:
        self._polygon(fl)
        idx = self.trees[n].query(fl.poly)
        if not len(idx):
            return []
        faces = self.islands[n].faces[np.sort(idx)]
        area = _common_area(self.X[faces, :3], np.repeat(fl.points[None], len(faces), axis=0))
        return [(int(f), float(x)) for f, x in zip(faces, area) if x > EPS_AREA_MM2]

    def flap_hits(self, fl: Flap, n: int, skip: int) -> list[tuple[int, float]]:
        lo, hi = fl.points.min(0), fl.points.max(0)
        cand = []
        for q in sorted(self.on[n]):
            if q != skip:
                pts = self.placed[q].points
                if (pts.min(0) < hi).all() and (pts.max(0) > lo).all():
                    cand.append(q)
        if not cand:
            return []
        area = _common_area(np.array([self.placed[q].points for q in cand]),
                            np.repeat(fl.points[None], len(cand), axis=0))
        return [(q, float(x)) for q, x in zip(cand, area) if x > EPS_AREA_MM2]

    def page_ok(self, fl: Flap, n: int, skip: int) -> bool:
        """Does the island still fit, keeping room for the smallest flap of every open pair?"""
        isl = self.islands[n]
        if not isl.tight:
            return True
        pts = [self.X[isl.faces, :3].reshape(-1, 2), fl.points]
        pts += [self.placed[q].points for q in self.on[n] if q != skip]
        for q in self.open[n]:
            if q != skip:
                pts += [self.X[f, 9 + 2 * i:11 + 2 * i] for f, i in self.pairs[q] if self.isl_of[f] == n]
        P = np.concatenate(pts)
        ext = P.max(0) - P.min(0)
        tol = 0.9 * FIT_SLACK_MM
        return bool(ext[0] <= self.sheet.w + tol and ext[1] <= self.sheet.h + tol)

    # -- bookkeeping ------------------------------------------------------------

    def put(self, p: int, fl: Flap) -> None:
        self.remove(p)
        self.placed[p] = fl
        self.on[self.island(p, fl.side)].add(p)

    def remove(self, p: int, reopen: bool = False) -> None:
        old = self.placed.pop(p, None)
        if old is not None:
            self.on[self.island(p, old.side)].discard(p)
        for s in (0, 1):
            group = self.open[self.island(p, s)]
            if reopen:
                group.add(p)
            else:
                group.discard(p)

    # -- choices ------------------------------------------------------------------

    def find(self, p: int, sides, full_only: bool = False) -> Flap | None:
        """First collision-free shape: full height on any given side, then the tallest."""
        opts = [(not fl.full, 0.0 if fl.full else -round(fl.height, 6), k, m, fl)
                for k, s in enumerate(sides) for m, fl in enumerate(self.options(p, s))]
        for not_full, _, _, _, fl in sorted(opts, key=lambda o: o[:4]):
            if full_only and not_full:
                return None
            n = self.island(p, fl.side)
            if not self.flap_hits(fl, n, p) and self.page_ok(fl, n, p):
                return fl
        return None

    def sides(self, p: int) -> tuple[int, ...]:
        return self.allowed.get(p, (0, 1))

    def preference(self, p: int) -> list[int]:
        """Side order: more height available, then roomier corners, then the lower face."""
        score = []
        for s in self.sides(p):
            best = max((fl.height for fl in self.options(p, s)), default=0.0)
            room = min(*self.limits(p, s)[1], math.radians(120.0))
            score.append((-round(best, 6), -round(room, 4), s))
        return [s for *_, s in sorted(score)]

    def dodge(self, p: int, side: int) -> Flap | None:
        """Tallest flap whose two sides tilt independently to pass what is in the way, or None.

        Last resort before an overlapping flap.  In edge coordinates (s along a->b, t outward)
        a flap of height h is {0 <= t <= h, s >= t cot(A), s <= L - t cot(B)}.  Every obstacle
        (a face or a placed flap of the island) cut down to that strip is left out either by
        the side at a or by the side at b; which ones go to a is a threshold on what they
        cost there, so trying every threshold finds the widest top.  The top must still be
        >= 30 % of the base, and no side is steeper than the normal shape or the corner room.
        Shapes clear at h are clear at any lower h, so the height is found by bisection.
        """
        f, i = self.pairs[p][side]
        n = self.island(p, side)
        a, b = self.X[f, i], self.X[f, (i + 1) % 3]
        length = float(self.geo.side_len[f, i])
        hi = self._heights(p, side)[0]
        lo = min(hi, DODGE_FLOOR_MM)
        d = (b - a) / float(np.hypot(*(b - a)))
        out = np.array([d[1], -d[0]])
        box = np.array([a, b, b + out * hi, a + out * hi])
        idx = self.trees[n].query(shapely.polygons(box))
        rings = [self.X[g, :3] for g in self.islands[n].faces[np.sort(idx)].tolist() if g != f]
        blo, bhi = box.min(0), box.max(0)
        for q in sorted(self.on[n]):
            pts = self.placed[q].points
            if q != p and (pts.min(0) < bhi).all() and (pts.max(0) > blo).all():
                rings.append(pts)
        if not rings:
            return None
        local = [np.stack([(r - a) @ d, (r - a) @ out], axis=-1) for r in rings]
        obstacles = np.array([shapely.polygons(r) for r in local], dtype=object)
        lim = self.limits(p, side)[1]
        near, flat = 1e-4, 1e-7          # mm: a corner of the edge itself; a point on the base line
        steep = math.radians(DODGE_STEEP_DEG)

        def widest(h: float):
            ang = float(_nominal_flap(length, h)[1])
            normal = np.array([1 / math.tan(min(ang, lim[0])), 1 / math.tan(min(ang, lim[1]))])
            c0 = np.array([1 / math.tan(min(max(ang, steep), lim[0])), 1 / math.tan(min(max(ang, steep), lim[1]))])
            budget = (1 - FLAP_TOP_RATIO) * length * (1 - 1e-7) / h
            pieces = shapely.intersection(obstacles, shapely.box(0.0, 0.0, length, h))
            pieces = pieces[shapely.area(pieces) > 0.1 * EPS_AREA_MM2]
            xy, which = shapely.get_coordinates(pieces, return_index=True)
            s, t = xy[:, 0], xy[:, 1]
            at_a, at_b = np.hypot(s, t) <= near, np.hypot(length - s, t) <= near
            low = t <= flat
            with np.errstate(divide="ignore", invalid="ignore"):
                need_a = np.where(at_a, 0.0, np.where(low, np.inf, s / t))
                need_b = np.where(at_b, 0.0, np.where(low, np.inf, (length - s) / t))
            k = len(pieces)
            ca, cb = np.full(k, -np.inf), np.full(k, -np.inf)
            np.maximum.at(ca, which, need_a)
            np.maximum.at(cb, which, need_b)
            order = np.argsort(ca, kind="stable")
            ca, cb = ca[order], cb[order]
            left = np.concatenate([[-np.inf], np.maximum.accumulate(ca)])      # pieces 0..j-1 at a
            right = np.concatenate([np.maximum.accumulate(cb[::-1])[::-1], [-np.inf]])
            cost_a, cost_b = np.maximum(left, c0[0]) + 1e-6, np.maximum(right, c0[1]) + 1e-6
            j = int(np.argmin(cost_a + cost_b))
            ca, cb = float(cost_a[j]), float(cost_b[j])
            if not math.isfinite(ca + cb) or ca + cb > budget:
                return None
            # Sides steeper than normal only as far as the top needs: shallower is always clear
            ca2 = min(max(ca, normal[0]), budget - cb)
            cb2 = min(max(cb, normal[1]), budget - ca2)
            return ca2, cb2

        best = widest(hi)
        h = hi
        if best is None:
            best, h = widest(lo), lo
            if best is None:
                return None
            top = hi
            for _ in range(12):
                mid = 0.5 * (h + top)
                got = widest(mid)
                if got is None:
                    top = mid
                else:
                    best, h = got, mid
        aa, ab = math.atan2(1.0, best[0]), math.atan2(1.0, best[1])
        ta, tb = _flap_tips(a, b, h, aa, ab)
        fl = Flap(side, h, math.degrees(min(aa, ab)), np.array([a, b, tb, ta]), h >= hi - 1e-9)
        if self._face_hits(fl, n) or self.flap_hits(fl, n, p) or not self.page_ok(fl, n, p):
            return None
        return fl

    def keep_anyway(self, p: int, sides) -> Flap:
        """Nothing is free: a dodging flap if one fits, else the smallest flap where it overlaps least."""
        free = [(fl.height, -k, fl) for k, s in enumerate(sides) for fl in [self.dodge(p, s)] if fl is not None]
        if free:
            return max(free, key=lambda x: x[:2])[2]
        best = None
        for k, s in enumerate(sides):
            fl = self.fallback(p, s)
            n = self.island(p, s)
            bad = sum(x for _, x in self._face_hits(fl, n)) + sum(x for _, x in self.flap_hits(fl, n, p))
            key = (not self.page_ok(fl, n, p), round(bad, 6), k)
            if best is None or key < best[0]:
                best = (key, fl)
        return best[1]

    def place_automatic(self) -> None:
        """Place every pair that has no flap yet: those with a single usable side first."""
        def freedom(p):
            n = sum(any(fl.full for fl in self.options(p, s)) for s in self.sides(p))
            return {1: 0, 0: 1, 2: 2}[n], p

        todo = [p for p in range(len(self.pairs))
                if not self.slit[p] and p not in self.placed and p not in self.auto_hidden]
        self.prepare([(p, s) for p in todo for s in self.sides(p)])
        squeezed = []
        for p in sorted(todo, key=freedom):
            sides = self.preference(p)
            fl = self.find(p, sides) or self.keep_anyway(p, sides)
            self.put(p, fl)
            if not fl.full:
                squeezed.append(p)
        for p in sorted(squeezed):
            self._make_room(p)
        self._hide_hopeless(todo)

    def _hide_hopeless(self, pairs) -> None:
        """Short seams whose flap still overlaps something on every side are glued edge to edge."""
        for p in sorted(pairs):
            fl = self.placed.get(p)
            if fl is None or not fl.forced or self.geo.side_len[self.pairs[p][fl.side]] > AUTO_HIDE_EDGE_MM:
                continue
            n = self.island(p, fl.side)
            if self._face_hits(fl, n) or self.flap_hits(fl, n, p):
                self.remove(p)
                self.auto_hidden[p] = fl

    def _make_room(self, p: int) -> None:
        """Help a squeezed flap by sending up to three blockers elsewhere.

        A flap that is merely lower than it could be moves others only if everybody ends up
        with full height; one that overlaps something accepts any free shape for everybody.
        """
        old = self.placed[p]
        n = self.island(p, old.side)
        hopeless = bool(self._face_hits(old, n) or self.flap_hits(old, n, p))
        for s in self.preference(p):
            n = self.island(p, s)
            for fl in [o for o in self.options(p, s) if o.full or hopeless]:
                blockers = [q for q, _ in self.flap_hits(fl, n, p)]
                if not 1 <= len(blockers) <= 3:
                    continue
                saved = {q: self.placed[q] for q in blockers}
                for q in blockers:
                    self.remove(q, reopen=True)
                ok = self.page_ok(fl, n, p)
                if ok:
                    self.put(p, fl)
                    for q in blockers:
                        sides = [1 - saved[q].side, saved[q].side] if hopeless else [1 - saved[q].side]
                        alt = self.find(q, [x for x in sides if x in self.sides(q)], full_only=not hopeless)
                        if alt is None:
                            ok = False
                            break
                        self.put(q, alt)
                if ok:
                    return
                for q in blockers:
                    self.remove(q)
                self.put(p, old)
                for q in blockers:
                    self.put(q, saved[q])

    def apply_overrides(self, flips: list[int], hidden: set[int], shown: set[int] = frozenset()) -> dict[int, Flap]:
        """Apply user choices on top of the automatic ones.  Returns the shapes of hidden flaps.

        ``shown``: pairs the user asked to show; only matters for automatically hidden ones,
        which then get their flap back on the automatic side, overlapping if it must.
        """
        auto_side = {p: fl.side for p, fl in (*self.placed.items(), *self.auto_hidden.items())}
        self.no_room = set(self.auto_hidden)
        ghosts = {}
        for p in sorted(hidden):
            if p in flips:
                s = 1 - auto_side[p]
                ghosts[p] = next(iter(self.options(p, s)), None) or self.fallback(p, s)
            else:
                ghosts[p] = self.placed.get(p) or self.auto_hidden[p]
            self.auto_hidden.pop(p, None)
            self.remove(p)
        for p in sorted(set(flips) - hidden):
            self.auto_hidden.pop(p, None)
        for p in sorted(shown - hidden - set(flips)):
            if p in self.auto_hidden:
                side = self.auto_hidden.pop(p).side
                self.put(p, self.find(p, [side]) or self.keep_anyway(p, [side]))
        flips = [p for p in flips if p not in hidden]
        fixed = set(flips)
        for p in flips:
            self.remove(p, reopen=True)
        for p in flips:
            side = 1 - auto_side[p]
            n = self.island(p, side)
            fl = self.find(p, [side])
            if fl is not None:                      # fits (perhaps smaller) beside its neighbours
                self.put(p, fl)
                continue
            # The user's choice wins: automatic neighbours in the way are placed again.
            evicted: set[int] = set()
            fl = self.dodge(p, side) or self.fallback(p, side)
            for option in self.options(p, side):
                hits = {q for q, _ in self.flap_hits(option, n, p)}
                if not hits & fixed:
                    fl, evicted = option, hits
                    break
            for q in sorted(evicted):
                self.remove(q, reopen=True)
            if not self.page_ok(fl, n, p):          # tight page: the whole island makes room
                for q in sorted(self.on[n] - fixed):
                    self.remove(q, reopen=True)
                    evicted.add(q)
                fl = self.find(p, [side]) or self.keep_anyway(p, [side])
            self.put(p, fl)
            for q in sorted(evicted):
                # It may change sides only between the two islands of the flipped pair
                prefer = [auto_side[q]]
                if self.island(q, 1 - auto_side[q]) in (self.island(p, 0), self.island(p, 1)):
                    prefer.append(1 - auto_side[q])
                self.put(q, self.find(q, prefer) or self.keep_anyway(q, prefer))
        ghosts.update(self.auto_hidden)
        return ghosts

    def record_overlaps(self, pair_ids: list[str]) -> None:
        for p, fl in self.placed.items():
            n = self.island(p, fl.side)
            fl.overlaps = [{"face": f, "area_mm2": round(x, 6)} for f, x in self._face_hits(fl, n)]
            fl.overlaps += [{"pair": pair_ids[q], "area_mm2": round(x, 6)} for q, x in self.flap_hits(fl, n, p)]


# --------------------------------------------------------------------------
# Output assembly
# --------------------------------------------------------------------------

def _outline(geo: Geometry, joined: np.ndarray, faces: np.ndarray, P: np.ndarray) -> list:
    """Rings of the union of the faces; corners shared through folds are snapped first."""
    root = {(f, k): (f, k) for f in faces.tolist() for k in range(3)}

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    for f in faces.tolist():
        for i in range(3):
            if joined[f, i]:
                g, j = int(geo.nbr_f[f, i]), int(geo.nbr_i[f, i])
                for u, v in (((f, i), (g, (j + 1) % 3)), ((f, (i + 1) % 3), (g, j))):
                    ru, rv = find(u), find(v)
                    if ru != rv:
                        root[max(ru, rv)] = min(ru, rv)
    pts = np.array([P[find((f, k))] for f in faces.tolist() for k in range(3)])
    # Corners that merely touch (a slit, a pinch) differ by rounding only: merge those too
    geoms = shapely.points(pts)
    a, b = shapely.STRtree(geoms).query(geoms, predicate="dwithin", distance=1e-8)
    first = np.arange(len(pts))
    np.minimum.at(first, a, b)
    u = common.polygon_union(shapely.polygons(pts[first[first]].reshape(-1, 3, 2)))
    if u.geom_type != "Polygon":
        u = max((g for g in u.geoms if g.geom_type == "Polygon"), key=lambda g: g.area)
    u = shapely.orient_polygons(u)
    rings = [u.exterior, *(r for r in u.interiors if shapely.area(shapely.polygons(r)) > EPS_AREA_MM2)]
    return [[[x, y] for x, y in list(r.coords)[:-1]] for r in rings]


def _self_check(geo: Geometry, P: np.ndarray, islands: list[Island], welded: np.ndarray) -> float:
    """Independent last check before anything is written.  Returns the largest length error."""
    d = np.roll(P, -1, axis=1) - P
    err = np.abs(np.hypot(d[..., 0], d[..., 1]) - geo.side_len)
    problems: dict = {}
    longest = np.maximum(1.0, geo.side_len.max(axis=1))
    tol = np.where(welded, 2 * WELD_MM, 1e-9 * longest)
    if (err > tol[:, None]).any():
        problems["edge_error_mm"] = float(err.max())
    area = _cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]) / 2
    if (area <= 0).any() or (np.abs(area - geo.area3) > 2 * tol * longest).any():
        problems["area_error_mm2"] = float(np.abs(area - geo.area3).max())
    for isl in islands:
        bad = _overlapping(P, isl.faces)
        if bad:
            problems["overlapping_faces"] = bad[:20]
    if problems:
        raise UnfoldError("INTERNAL_CHECK",
                          "The unfolding result failed the self-check; no file written.", problems)
    return float(err.max())


def _cut_pairs(B: Builder) -> list[tuple[str, int, tuple]]:
    """(registry key, edge, two sides) of every glued pair, in edge order."""
    geo = B.geo
    return [
        (geo.table.ids[e] if len(geo.table.edge_faces[e]) == 2 else f"{geo.table.ids[e]}#{n + 1}", e, sides)
        for e, ps in enumerate(geo.pairings) if ps and not B.is_joined(e) for n, sides in enumerate(ps)
    ]


def automatic_solution(geo: Geometry, sheet: Sheet, threshold: float, excluded: frozenset = frozenset(),
                       late: frozenset = frozenset(), kept: dict | None = None, parts: bool = False) -> dict:
    """Islands and flaps without any override, as plain JSON data (exact floats).

    ``kept`` (seam modes only): kept source seams -> kind; small islands may still be joined
    across them, and those edges are appended to the order so that edits rebuild them.
    ``parts``: the islands are the planned parts of contract 6b.
    """
    X0 = _face_points(geo.flat, geo.side_len, sheet)
    for weld in (WELD_MM, STRICT_MM):
        if parts:
            strategy, B, order = solve_parts(geo, sheet, X0, weld, kept or {}, threshold)
        else:
            strategy, B, order = solve_base(geo, sheet, X0, weld, threshold, excluded, late)
        if kept is not None and not parts:
            extra = [e for e in _rescue_small(B, kept) if e in kept]     # released ones are in the order
            order = np.concatenate([order, np.array(extra, dtype=np.int64)])
        welded = _weld(B)
        if not any(_overlapping(B.X[:, :3], m) for m in B.members.values()):
            break                   # otherwise a hairline overlap was real: solve again without tolerance
    islands = [_orient(B, c, sheet) for c in sorted(B.members)]
    B.X = _face_points(B.X[:, :3], geo.side_len, sheet)
    pairs = _cut_pairs(B)
    placer = FlapPlacer(geo, B.X, B.joined, islands, [p[2] for p in pairs], [False] * len(pairs), sheet, threshold)
    placer.place_automatic()
    return {
        "strategy": strategy, "weld": weld, "order": order.tolist(),
        "islands": [{"faces": isl.faces.tolist(), "tight": isl.tight} for isl in islands],
        "joined": np.flatnonzero(B.joined.ravel()).tolist(),
        "welded": np.flatnonzero(welded).tolist(),
        "reasons": [[int(e), r] for e, r in sorted(B.reason.items())],
        "corners": B.X[:, :3].tolist(),
        "flaps": [[key, int(fl.side), float(fl.height), float(fl.taper), bool(fl.full), fl.points.tolist(),
                   p in placer.auto_hidden]
                  for p, (key, _, _) in enumerate(pairs)
                  for fl in [placer.placed.get(p) or placer.auto_hidden[p]]],
    }


def _code_version() -> str:
    here = Path(__file__).resolve()
    text = b"".join(p.read_bytes() for p in (here, here.with_name("common.py")))
    return hashlib.sha256(text + f"{np.__version__} {shapely.__version__} {shapely.geos_version}".encode()).hexdigest()


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def cached_solution(path: Path | None, key: dict, solve) -> dict:
    """``solve()`` remembered in ``path``.  Anything wrong with the file means solving again."""
    if path is not None:
        try:
            data = json.loads(path.read_bytes())
            if data["key"] == key and data["sha256"] == _digest(data["solution"]):
                return data["solution"]
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            pass
    solution = solve()
    if path is not None:
        try:
            common.write_json(path, {"key": key, "sha256": _digest(solution), "solution": solution})
        except OSError as exc:
            print(f"unfold: cache not written: {exc}", file=sys.stderr)
    return solution


def _anchor_deg(P: np.ndarray, isl: Island) -> float:
    """Direction of the lowest face's first edge on paper, degrees CCW in [0, 360)."""
    d = P[int(isl.faces[0]), 1] - P[int(isl.faces[0]), 0]
    angle = math.degrees(math.atan2(d[1], d[0])) % 360.0
    return 0.0 if angle >= 360.0 else float(angle)      # -1e-17 % 360 == 360.0


def _pt(p) -> list[float]:
    return [float(p[0]), float(p[1])]


def _number(settings: dict, key: str, allow_zero: bool) -> float:
    try:
        v = float(settings[key])
    except (TypeError, ValueError):
        v = math.nan
    if not math.isfinite(v) or v < 0 or (v == 0 and not allow_zero):
        raise UnfoldError("BAD_SETTING", f"Invalid {key} value: {settings.get(key)!r}.", {"setting": key})
    return v


def _seam_source(settings: dict) -> str:
    mode = settings.get("seam_source", "auto")
    if mode not in SEAM_SOURCES:
        raise UnfoldError("BAD_SETTING", f"Invalid seam_source value: {mode!r} (auto, uv, material or parts).",
                          {"setting": "seam_source"})
    return mode


def seam_plan(geo: Geometry, uv_source: dict | None, mesh_hash: str, mode: str):
    """(source seams, kept ones, chart stats, cache key fields) of a seam mode other than "auto".

    "parts" does without UVs when there are none (``uv_source`` None): no seams, no stats.
    """
    if mode == "parts" and uv_source is None:
        src, kept, stats = {}, frozenset(), None
    else:
        src = source_seams(geo, uv_source, mesh_hash, mode)
        kept, stats = plan_charts(geo, src)
    # The kind of a seam only decides what the rescue crosses first
    return src, kept, stats, {"kept_seams": _digest(
        [[e, src[e]] for e in sorted(kept)] if mode == "parts" else sorted(kept))}


def compute(vertices: np.ndarray, faces: np.ndarray, state: dict, mesh_hash: str,
            cache: Path | None = None, uv_source: dict | None = None) -> dict:
    """Build the unfold.json object.  Allocates pair IDs in ``state`` (a private copy).

    ``uv_source``: contents of work/uv_source.json, needed when settings.seam_source is
    "uv" or "material"; "parts" uses it when it is there.
    """
    st = state["settings"]
    seam_mode = _seam_source(st)
    height = _number(st, "height_mm", False)
    flap_w = _number(st, "flap_width_mm", False)
    threshold = _number(st, "fold_threshold_deg", True)
    margin = _number(st, "margin_mm", True)
    x0, y0, x1, y1 = common.printable_rect(st["paper"], margin)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        raise UnfoldError("BAD_SETTING", f"Margin {margin:g} mm is too large for the paper size.", {"setting": "margin_mm"})
    if not len(faces):
        raise UnfoldError("EMPTY_MESH", "normalized.obj has no faces.", {})
    size = vertices.max(0) - vertices.min(0)
    if not np.isfinite(size).all() or size[2] <= 1e-9 * size.max():
        raise UnfoldError("FLAT_MODEL", "The model is flat along the Z axis, so the scale cannot be computed from its height.",
                          {"size": size.tolist()})

    scale = height / float(size[2])
    geo = Geometry(vertices, faces, scale)
    ids = geo.table.ids
    index = {s: k for k, s in enumerate(ids)}
    sheet = Sheet(x1 - x0, y1 - y0, flap_w)
    warnings: list[dict] = []

    # ---- seams from the source model: charts cut apart, small ones merged ----
    src: dict[int, str] = {}
    excluded: frozenset = frozenset()
    chart_stats = None
    seam_key: dict = {}
    if seam_mode != "auto":
        src, excluded, chart_stats, seam_key = seam_plan(geo, uv_source, mesh_hash, seam_mode)
        if not src and seam_mode != "parts":
            warnings.append(warn(
                "NO_SOURCE_SEAMS",
                ("The model has only one material (no material boundary between adjacent faces)"
                 if seam_mode == "material" else "The model's UV has no seams")
                + "; the result is the same as --seams auto."))

    cuts: set[int] = set()
    joins: list[int] = []
    edge_over = state["overrides"].get("edges") or {}
    for key, val in sorted(edge_over.items()):
        if val not in ("force_cut", "force_join"):
            raise UnfoldError("BAD_OVERRIDE", f"Invalid override for {key}: {val!r}.",
                              {"edge": key, "value": val})
        if key not in index:
            raise UnfoldError("JOIN_INVALID" if val == "force_join" else "UNKNOWN_ID",
                              f"Edge {key} does not exist in the mesh.", {"edge": key})
        if val == "force_cut":
            cuts.add(index[key])
        else:
            joins.append(index[key])
    joins.sort()

    # ---- islands: the automatic solution, then the edge overrides on top of it ----
    key = {"mesh_hash": mesh_hash, "code": _code_version(), "height_mm": height, "flap_width_mm": flap_w,
           "fold_threshold_deg": threshold, "paper": st["paper"], "margin_mm": margin, "seam_source": seam_mode,
           **seam_key}

    def solve():
        _check_single_faces(geo, sheet, height)
        return automatic_solution(geo, sheet, threshold, excluded, frozenset(src) - excluded,
                                  None if seam_mode == "auto" else {e: src[e] for e in excluded},
                                  seam_mode == "parts")

    base = cached_solution(cache, key, solve)
    X0 = _face_points(geo.flat, geo.side_len, sheet)
    barred = [p for e, ps in enumerate(geo.pairings) if not geo.joinable[e] for p in ps]
    for weld in (base["weld"], STRICT_MM):
        B = Builder(geo, sheet, X0, barred, weld)
        B.X = _face_points(np.array(base["corners"]), geo.side_len, sheet)
        B.joined.ravel()[base["joined"]] = True
        B.reason = {e: r for e, r in base["reasons"]}
        B.members = {}
        islands = []
        for item in base["islands"]:
            isl = Island(np.array(item["faces"]), item["tight"])
            B.comp[isl.faces] = isl.faces[0]
            B.members[int(isl.faces[0])] = isl.faces
            islands.append(isl)
        edited = edit_islands(B, X0, np.array(base["order"], dtype=np.int64), cuts, joins)
        welded = _weld(B)
        if not any(_overlapping(B.X[:, :3], m) for m in B.members.values() if edited[m[0]]):
            break
    welded[base["welded"]] |= ~edited[base["welded"]]
    islands = [isl for isl in islands if not edited[isl.faces[0]]]
    islands += [_orient(B, c, sheet) for c, m in sorted(B.members.items()) if edited[m[0]]]
    for isl in islands:
        isl.area = round(math.fsum(geo.area3[isl.faces].tolist()), 9)
    islands.sort(key=lambda isl: (-isl.area, int(isl.faces[0])))
    isl_of = np.zeros(geo.m, dtype=np.int64)
    for n, isl in enumerate(islands):
        isl.id = f"I{n + 1}"
        isl_of[isl.faces] = n

    # Parts as planned, whatever the overrides made of them: face -> part, and the edges open inside one
    part_of = np.zeros(geo.m, dtype=np.int64)
    n_darts = 0
    if seam_mode == "parts":
        for n, item in enumerate(base["islands"]):
            part_of[item["faces"]] = n
        folded = set(base["joined"])
        for e in np.flatnonzero(geo.joinable).tolist():
            (f, i), (g, _) = geo.table.edge_faces[e]
            n_darts += part_of[f] == part_of[g] and e not in src and 3 * f + i not in folded

    # ---- pairs and registry ----
    registry = state["pair_registry"]
    pairs = _cut_pairs(B)
    pair_keys, pair_edge = [p[0] for p in pairs], [p[1] for p in pairs]
    pair_sides, pair_ids, slit = [p[2] for p in pairs], [], []
    for key_, _, ((f, i), (g, j)) in pairs:
        if key_ not in registry:
            registry[key_] = f"P{state['next_pair']:03d}"
            state["next_pair"] += 1
        pair_ids.append(registry[key_])
        slit.append(bool(isl_of[f] == isl_of[g] and B.gap(
            np.array([f]), np.array([i]), np.array([g]), np.array([j]))[0] < B.weld))

    # ---- flaps: islands that were not edited keep theirs exactly ----
    placer = FlapPlacer(geo, B.X, B.joined, islands, pair_sides, slit, sheet, threshold)
    auto = {item[0]: item[1:] for item in base["flaps"]}
    for p, sides in enumerate(pair_sides):
        if pair_keys[p] in auto:
            side, h, taper, points, full, gone = (auto[pair_keys[p]][k] for k in (0, 1, 2, 4, 3, 5))
            if gone:                                # no room on any side: stays hidden while nothing moved
                if not edited[sides[0][0]] and not edited[sides[1][0]]:
                    placer.remove(p)
                    placer.auto_hidden[p] = Flap(side, h, taper, np.array(points), full)
                elif not (edited[sides[0][0]] and edited[sides[1][0]]):
                    placer.allowed[p] = (0,) if edited[sides[0][0]] else (1,)
            elif not edited[sides[side][0]]:
                placer.put(p, Flap(side, h, taper, np.array(points), full))
            elif not edited[sides[1 - side][0]]:
                placer.allowed[p] = (side,)
    placer.place_automatic()
    flap_over = state["overrides"].get("flaps") or {}
    flips: list[int] = []
    hidden: set[int] = set()
    shown: set[int] = set()
    for p, key in enumerate(pair_keys):
        o = flap_over.get(key) or {}
        if not slit[p]:
            if o.get("flip_side"):
                flips.append(p)
            if o.get("hidden"):
                hidden.add(p)
            elif o.get("hidden") is False:
                shown.add(p)
    ghosts = placer.apply_overrides(flips, hidden, shown)
    ghosts.update({p: placer.fallback(p, 0) for p in range(len(pair_sides)) if slit[p]})
    placer.record_overlaps(pair_ids)

    # ---- shift islands so that faces + visible flaps start at (0, 0) ----
    P = np.empty((geo.m, 3, 2))
    shift = np.zeros((len(islands), 2))
    for n, isl in enumerate(islands):
        pts = np.concatenate([B.X[isl.faces, :3].reshape(-1, 2),
                              *(placer.placed[p].points for p in sorted(placer.on[n]))])
        shift[n] = pts.min(0)
        ext = (pts - shift[n]).max(0)
        if ext[0] > x1 - x0 or ext[1] > y1 - y0:
            raise UnfoldError("INTERNAL_CHECK", "Island with its flaps exceeds the printable area; no file written.",
                              {"island": isl.id, "size_mm": _pt(ext)})
        isl.bbox = [0.0, 0.0, float(ext[0]), float(ext[1])]
        P[isl.faces] = B.X[isl.faces, :3] - shift[n]
    max_err = _self_check(geo, P, islands, welded)

    def side_obj(f: int, i: int) -> dict:
        return {"island": islands[isl_of[f]].id, "face": int(f), "a": _pt(P[f, i]), "b": _pt(P[f, (i + 1) % 3])}

    def fold_obj(angle: float, sign: int) -> dict:
        name = "flat" if angle < threshold or angle == 0 else ("valley" if sign > 0 else "mountain")
        return {"fold": name, "visible": name != "flat", "angle_deg": angle, "dihedral_deg": 180.0 + sign * angle}

    # ---- edges ----
    pairs_of: dict[int, list[str]] = {}
    for p, e in enumerate(pair_edge):
        pairs_of.setdefault(e, []).append(pair_ids[p])
    edges_out, folds = [], {k: 0 for k in FOLD_NAMES}
    cut_lengths, overlap_cuts = [], 0
    for e, fs in enumerate(geo.table.edge_faces):
        fold = fold_obj(float(geo.angle[e]), int(geo.sign[e]))      # boundary: angle 0, flat
        kind = "boundary" if geo.boundary[e] else "fold" if B.is_joined(e) else "seam"
        reason = None
        if kind == "fold":
            folds[fold["fold"]] += 1
        else:
            cut_lengths.append(geo.edge_len(e))
        if kind == "seam":
            if not geo.joinable[e]:
                reason = "non_manifold"
            elif e in cuts:
                reason = "force_cut"
            elif e in src:
                reason = src[e]
            elif part_of[fs[0][0]] != part_of[fs[1][0]]:
                reason = "part"
            elif seam_mode == "parts" and isl_of[fs[0][0]] == isl_of[fs[1][0]]:
                reason = "dart"
            elif isl_of[fs[0][0]] == isl_of[fs[1][0]]:
                reason = "tree"
            else:
                reason = B.reason.get(e, "tree")
            overlap_cuts += reason == "overlap"
        mine = pairs_of.get(e, [])
        rec = {
            "id": ids[e], "vertices": [int(v) for v in geo.table.edges[e]], "length_mm": geo.edge_len(e),
            "kind": kind, **fold, "pair": mine[0] if mine else None, "override": edge_over.get(ids[e]),
            "cut_reason": reason, "sides": [side_obj(f, i) for f, i in fs],
        }
        if len(mine) > 1:
            rec["pairs"] = mine
        edges_out.append(rec)
        if reason == "non_manifold":
            msg = (f"Edge {ids[e]} has {len(fs)} faces; it is always cut and glued in pairs." if len(fs) > 2
                   else f"The two faces at edge {ids[e]} are oppositely oriented; always cut.")
            warnings.append(warn("NON_MANIFOLD", msg, edge=ids[e]))
        if e in geo.leftover:
            warnings.append(warn(
                "NON_MANIFOLD_LEFTOVER",
                f"Edge {ids[e]}: face {', '.join(map(str, geo.leftover[e]))} has no partner face to glue to.",
                edge=ids[e], faces=geo.leftover[e]))

    # ---- pairs ----
    pairs_out = []
    for p, sides in enumerate(pair_sides):
        e = pair_edge[p]
        visible = p in placer.placed
        fl = placer.placed[p] if visible else ghosts[p]
        f = sides[fl.side][0]
        isl = islands[isl_of[f]]
        fold = fold_obj(*geo.fold_of(*sides))
        rec = {
            "id": pair_ids[p], "edge": ids[e], "fold": fold["fold"], "angle_deg": fold["angle_deg"],
            "length_mm": geo.edge_len(e), "sides": [side_obj(*s) for s in sides],
            "flap": {
                "side": int(fl.side), "face": int(f), "island": isl.id, "hidden": not visible,
                "flipped": p in flips, "polygon": [_pt(q) for q in fl.points - shift[isl_of[f]]],
                "height_mm": float(fl.height), "taper_deg": float(fl.taper),
                "overlaps": fl.overlaps if visible else [],
                "auto_hidden": p in placer.no_room,
            },
        }
        if pair_keys[p] != ids[e]:
            rec["key"] = pair_keys[p]
        pairs_out.append(rec)
        if slit[p]:
            warnings.append(warn("SLIT", f"Pair {pair_ids[p]} is a slit inside a single island; no flap needed.",
                                 edge=ids[e], pair=pair_ids[p], island=isl.id))
        elif p in placer.auto_hidden:
            warnings.append(warn(
                "FLAP_AUTO_HIDDEN",
                f"Pair {pair_ids[p]} (edge {geo.edge_len(e):.1f} mm) has no room for a flap on either side; "
                f"the flap was hidden: glue edge to edge (or tape it from behind). To get a flap: "
                f"/edit-flap <name> show {pair_ids[p]}.", edge=ids[e], pair=pair_ids[p], island=isl.id))
        elif rec["flap"]["overlaps"]:
            what = ", ".join(o.get("pair") or f"face {o['face']}" for o in fl.overlaps[:4])
            warnings.append(warn("FLAP_OVERLAP", f"Flap {pair_ids[p]} on {isl.id} overlaps {what}.",
                                 edge=ids[e], pair=pair_ids[p], island=isl.id))

    area2 = _cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]) / 2
    settings_out = {"height_mm": height, "flap_width_mm": flap_w, "fold_threshold_deg": threshold,
                    "paper": st["paper"], "margin_mm": margin}
    stats = {
        "faces": geo.m, "islands": len(islands), "seam_pairs": len(pairs_out), "folds": folds,
        "area_3d_mm2": math.fsum(geo.area3.tolist()), "area_2d_mm2": math.fsum(area2.tolist()),
        "max_edge_error_mm": max_err, "cut_length_mm": math.fsum(cut_lengths),
        "strategy": base["strategy"], "overlap_cuts": int(overlap_cuts),
    }
    if seam_mode != "auto":         # absent = auto, so auto output stays as it always was
        settings_out["seam_source"] = seam_mode
    if seam_mode == "parts":
        stats["parts"] = {"planned": len(base["islands"]), "darts": int(n_darts), "uv": chart_stats is not None,
                          "border_share": PART_BORDER_SHARE,
                          "small_share": SMALL_PART_SHARE, "dart_share": DART_SHARE}
    if chart_stats is not None:
        stats["charts"] = {**chart_stats, "small_faces": SMALL_CHART_FACES, "small_area_mm2": SMALL_CHART_MM2}
        stats["source_cuts"] = sum(1 for r in edges_out if r["cut_reason"] in ("uv_seam", "material"))
    return {
        "version": 1, "mesh_hash": mesh_hash, "scale": scale,
        "settings": settings_out,
        "stats": stats,
        "islands": [
            {
                "id": isl.id, "faces": isl.faces.tolist(), "area_mm2": isl.area, "anchor_deg": _anchor_deg(P, isl),
                "bbox": isl.bbox,
                "outline": _outline(geo, B.joined, isl.faces, P),
                "triangles": [
                    {"face": f, "vertices": faces[f].tolist(), "points": P[f].tolist()}
                    for f in isl.faces.tolist()
                ],
            }
            for isl in islands
        ],
        "edges": edges_out,
        "pairs": pairs_out,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------

def run(name: str, state: dict | None = None, *, height=None, flap_width=None, fold_threshold=None,
        paper=None, margin=None, reset: bool = False, seams: str | None = None) -> dict:
    """Unfold a project.  A failure leaves state.json and unfold.json untouched.

    When ``state`` is given it is used instead of state.json and, on success only,
    updated in place to what was saved.
    """
    paths = common.get_paths(name)
    work = copy.deepcopy(state) if state is not None else common.load_state(paths)
    for key, val in common.default_state(name, work.get("source_file")).items():
        work.setdefault(key, val)
    for key, val in common.DEFAULT_SETTINGS.items():
        work["settings"].setdefault(key, val)

    vertices, faces = common.load_normalized(paths)
    mesh_hash = common.file_hash(paths.normalized)

    if reset:
        common.clear_overrides(work)
    settings = work["settings"]
    for key, val in (("height_mm", height), ("flap_width_mm", flap_width),
                     ("fold_threshold_deg", fold_threshold), ("margin_mm", margin)):
        if val is not None:
            settings[key] = float(val)
    if paper is not None:
        settings["paper"] = paper
    if seams is not None:
        settings["seam_source"] = str(seams).strip().lower()
    seam_mode = _seam_source(settings)
    common.paper_size(settings["paper"])
    settings["paper"] = next(k for k in common.PAPER_SIZES if k.lower() == settings["paper"].strip().lower())

    if work["mesh_hash"] is not None and work["mesh_hash"] != mesh_hash:
        if common.has_overrides(work):
            raise UnfoldError(
                "MESH_CHANGED",
                "The mesh changed since the previous unfolding, so the old edits no longer match. "
                "Re-run with --reset to clear the edits.",
                {"state_mesh_hash": work["mesh_hash"], "mesh_hash": mesh_hash},
            )
        work["pair_registry"], work["next_pair"] = {}, 1
    work["mesh_hash"] = mesh_hash

    uv_source = None
    if seam_mode != "auto" and paths.uv_source.exists():
        try:
            uv_source = json.loads(paths.uv_source.read_bytes())
        except (OSError, ValueError, RecursionError):
            raise _no_uv(seam_mode, "invalid") from None
        if uv_source is None and seam_mode == "parts":      # "null" is a broken file, not a missing one
            raise _no_uv(seam_mode, "invalid")
    result = compute(vertices, faces, work, mesh_hash, paths.work / CACHE_NAME, uv_source)

    before = paths.unfold.read_bytes() if paths.unfold.exists() else None
    common.write_json(paths.unfold, result)
    try:
        common.save_state(paths, work)
    except BaseException:
        if before is None:
            paths.unfold.unlink(missing_ok=True)
        else:
            paths.unfold.write_bytes(before)
        raise
    if state is not None:
        state.clear()
        state.update(work)

    stats = result["stats"]
    summary = {
        "height_mm": result["settings"]["height_mm"], "paper": result["settings"]["paper"],
        "scale": result["scale"],
        **{k: stats[k] for k in ("faces", "islands", "seam_pairs", "folds", "overlap_cuts", "strategy")},
        "cut_length_mm": round(stats["cut_length_mm"], 1),
        "max_edge_error_mm": stats["max_edge_error_mm"],
        "flap_overlaps": sum(1 for p in result["pairs"] if p["flap"]["overlaps"]),
        "seam_source": seam_mode,
    }
    if "parts" in stats:
        summary["parts"] = {k: stats["parts"][k] for k in ("planned", "darts", "uv")}
    if "charts" in stats:
        summary["charts"] = {k: stats["charts"][k] for k in ("source", "merged", "released_seams")}
        summary["source_cuts"] = stats["source_cuts"]
    return {"summary": summary, "warnings": result["warnings"], "files": [paths.rel(paths.unfold)]}


def _cli(argv: list[str]) -> dict:
    ap = argparse.ArgumentParser(prog="unfold.py", description="Unfold a project's mesh into flat islands.")
    ap.add_argument("name")
    ap.add_argument("--height", type=float, metavar="MM", help="finished model height (+Z extent)")
    ap.add_argument("--flap-width", type=float, metavar="MM")
    ap.add_argument("--fold-threshold", type=float, metavar="DEG", help="flatter folds are not drawn")
    ap.add_argument("--paper", choices=list(common.PAPER_SIZES))
    ap.add_argument("--margin", type=float, metavar="MM")
    ap.add_argument("--seams", choices=list(SEAM_SOURCES),
                    help="where to cut: auto, uv (UV seams + material boundaries), material, "
                         "or parts (whole pieces closed along their borders)")
    ap.add_argument("--reset", action="store_true", help="clear overrides and pair numbers, keep settings")
    a = ap.parse_args(argv)
    return run(a.name, height=a.height, flap_width=a.flap_width, fold_threshold=a.fold_threshold,
               paper=a.paper, margin=a.margin, reset=a.reset, seams=a.seams)


main = common.cli(SCRIPT, _cli)


if __name__ == "__main__":
    sys.exit(main())
