"""Closest points between two versions of a mesh (contract section 5c). A library, used by ``mesh_prep.py``.

``closest`` finds the exact closest point of a surface for many points at once. The triangles are cut into cells
of about one size. A tree proposes the cells nearest to a small block of points, a cheap lower bound drops most of
them, and the distance to the last proposed cell proves that nothing closer was left out; a block without that proof
is compared with every cell its first answer does not rule out. The result therefore does not depend on the tree.
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

BLOCKS = (64, 16, 4, 1)  # points searched together if they follow each other, lie close and share a normal
CELLS = (16, 128)        # cells proposed per block; more when none of the first ones fits
PAIRS = 1 << 20          # point-cell pairs compared at once by a thread
THREADS = min(4, os.cpu_count() or 1)
TIE = 1e-9               # of the bounding box diagonal: distances this close count as equal
FACING = 1e-6            # least cosine between two normals "within 90 degrees"


# --------------------------------------------------------------------------
# Closest points
# --------------------------------------------------------------------------

def unit_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Unit normal of every face, 0 for a face without area."""
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    length = np.linalg.norm(n, axis=1)
    return n / np.where(length > 0, length, 1.0)[:, None]


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


class _Surface:
    """A triangle mesh prepared for closest-point queries."""

    def __init__(self, V, F):
        V, F = np.asarray(V, dtype=float), np.asarray(F, dtype=np.int64)
        used = V[np.unique(F)]
        self.origin = (used.min(0) + used.max(0)) / 2         # small coordinates keep the distances exact
        self.tol = TIE * float(np.linalg.norm(np.ptp(used, axis=0)))
        self.normal = unit_normals(V, F)
        self.T = (V - self.origin)[F]
        self.centre = self.T.mean(1)
        self.radius = np.linalg.norm(self.T - self.centre[:, None], axis=2).max(1)
        self.edge = np.roll(self.T, -1, axis=1) - self.T
        self.edge2 = np.maximum((self.edge ** 2).sum(2), 1e-300)
        e0, e1 = self.edge[:, 0], -self.edge[:, 2]
        d00, d01, d11 = _dot(e0, e0), _dot(e0, e1), _dot(e1, e1)
        det = d00 * d11 - d01 * d01
        det = np.where(det > 0, det, np.inf)[:, None]         # no area: the edges alone decide
        self.to_b1 = (d11[:, None] * e0 - d01[:, None] * e1) / det
        self.to_b2 = (d00[:, None] * e1 - d01[:, None] * e0) / det
        self.flat = ~np.isfinite(det[:, 0])
        self.tree = None

    def grow(self, points: int) -> None:
        """Cut the triangles into cells and put the centres of the cells into a tree: more cells for many ``points``."""
        from scipy.spatial import cKDTree
        budget = 4 * len(self.T) + min(max(points, 100), 20_000)
        lo, hi = 0.0, max(float(self.radius.max()), 1e-300)   # cells no larger than ``hi`` keep the budget
        for _ in range(40):
            mid = (lo + hi) / 2
            if (np.ceil(self.radius / mid) ** 2).sum() <= budget:
                hi = mid
            else:
                lo = mid
        parts = np.maximum(np.ceil(self.radius / hi - 1e-9), 1).astype(np.int64)
        centres, faces = [], []
        for s in np.unique(parts).tolist():
            f = np.nonzero(parts == s)[0]
            i, j = np.meshgrid(np.arange(s), np.arange(s), indexing="ij")
            up, down = i + j < s, i + j < s - 1
            b1 = np.concatenate([i[up] + 1 / 3, i[down] + 2 / 3]) / s
            b2 = np.concatenate([j[up] + 1 / 3, j[down] + 2 / 3]) / s
            bary = np.stack([1 - b1 - b2, b1, b2], 1)
            centres.append(np.einsum("bk,fkx->fbx", bary, self.T[f]).reshape(-1, 3))
            faces.append(np.repeat(f, len(bary)))
        self.cell_face = np.concatenate(faces)
        self.cell = np.concatenate(centres)
        self.cell_radius = (self.radius / parts)[self.cell_face]
        self.reach = float(self.cell_radius.max()) + self.tol
        self.slack = self.tol + 1e-5 * self.reach + 100 * self.tol      # rounding of ``bounds``
        self.tree = cKDTree(self.cell)

    def bounds(self, P, mid, cells):
        """Lower bounds (b, s, k) of the distances from the points ``P`` (b, s, 3) of blocks around ``mid`` (b, 3)
        to their ``cells`` (b, k): each cell lies in a disc of its radius in the plane of its face."""
        n = self.normal[self.cell_face[cells]]
        C, X = self.cell[cells] - mid[:, None], P - mid[:, None]
        h = X @ n.transpose(0, 2, 1) - np.einsum("bkx,bkx->bk", n, C)[:, None]
        d2 = (X ** 2).sum(2)[:, :, None] + (C ** 2).sum(2)[:, None] - 2 * (X @ C.transpose(0, 2, 1))
        h *= h
        beside = np.sqrt(np.maximum(d2 - h, 0.0)) - self.cell_radius[cells][:, None]
        return np.sqrt(h + np.maximum(beside, 0.0) ** 2)

    def distance(self, p, f):
        """(distance, barycentric position of the closest point) of points ``p`` to the faces ``f``, pair by pair."""
        A = self.T[f]
        w = p - A[:, 0]
        b1, b2 = _dot(w, self.to_b1[f]), _dot(w, self.to_b2[f])
        bary = np.stack([1 - b1 - b2, b1, b2], 1)
        d2 = ((p - np.einsum("nk,nkx->nx", bary, A)) ** 2).sum(1)
        d2[(bary < 0).any(1) | self.flat[f]] = np.inf
        at = np.nonzero(~np.isfinite(d2))[0]                  # projected outside: the closest point is on an edge
        if len(at):
            fo, w = f[at], p[at, None] - A[at]
            e = self.edge[fo]
            t = np.clip(np.einsum("nkx,nkx->nk", w, e) / self.edge2[fo], 0.0, 1.0)
            each = ((w - t[..., None] * e) ** 2).sum(2)
            k = each.argmin(1)
            n = np.arange(len(at))
            t = t[n, k]
            d2[at] = each[n, k]
            on = np.zeros((len(at), 3))
            on[n, k] = 1 - t
            on[n, (k + 1) % 3] = t
            bary[at] = on
        return np.sqrt(d2), bary


    def closest(self, points, normals=None, allowed=None) -> tuple[np.ndarray, np.ndarray]:
        """See the function ``closest``."""
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        face, bary = np.full(len(points), -1, np.int64), np.zeros((len(points), 3))
        if not len(points):
            return face, bary
        if self.tree is None:
            self.grow(len(points))
        if normals is not None:
            normals = np.asarray(normals, dtype=float).reshape(-1, 3)
            normals = normals / np.maximum(np.linalg.norm(normals, axis=1), 1e-300)[:, None]
        left = np.arange(len(points))
        with ThreadPoolExecutor(THREADS) as pool:
            self._search(_Query(self, points - self.origin, normals, allowed, face, bary, pool), left)
        return face, bary

    def _search(self, query, left) -> None:
        normals = query.normals
        for size in BLOCKS:
            blocks = left[:len(left) // size * size].reshape(-1, size)
            mid = query.points[blocks].mean(1)
            wide = np.sqrt(((query.points[blocks] - mid[:, None]) ** 2).sum(2).max(1))
            good = np.full(len(blocks), True) if size == 1 else wide <= 2 * self.reach
            if normals is not None:
                good &= (normals[blocks] == normals[blocks[:, :1]]).all((1, 2))
            left = np.concatenate([blocks[~good].ravel(), left[blocks.size:]])
            query.run(blocks[good], mid[good], wide[good])


class _Query:
    """The search for one set of points; the results go into ``face`` and ``bary``. The threads of ``pool`` work on
    different points, so their order does not matter."""

    def __init__(self, surface: _Surface, points, normals, allowed, face, bary, pool):
        self.surface, self.points, self.normals, self.allowed = surface, points, normals, allowed
        self.face, self.bary, self.pool = face, bary, pool

    def run(self, blocks, mid, wide) -> None:
        """Settle ``blocks`` (b, s) of point indices; no point is further than ``wide`` (b,) from ``mid`` (b, 3)."""
        for k in CELLS:
            k = min(k, self.surface.tree.n)
            step = max(1, PAIRS // (blocks.shape[1] * k))
            within = list(self.pool.map(lambda s: self.nearest_cells(blocks[s:s + step], mid[s:s + step], wide[s:s + step], k),
                                        range(0, len(blocks), step)))
            if not within:
                return
            within = np.concatenate(within)
            more = within > 0
            self.cells_within(blocks[more], mid[more], within[more])
            lost = np.isinf(within)
            blocks, mid, wide = blocks[lost], mid[lost], wide[lost]
        for b in range(len(blocks)):
            self.whole_mesh(blocks[b], mid[b], wide[b])

    def fits(self, blocks, f, facing: bool = True):
        """Which of the faces ``f`` (b, k) count for the points of ``blocks`` (b, s): (b, s or 1, k)."""
        b, s = blocks.shape
        ok = np.ones((b, 1, f.shape[1]), bool)
        if facing and self.normals is not None:
            ok = (np.einsum("bkx,bx->bk", self.surface.normal[f], self.normals[blocks[:, 0]]) > FACING)[:, None]
        if self.allowed is not None:
            ok = np.repeat(ok, s, 1)
            r, p, c = np.nonzero(ok)
            if len(r):
                ok[r, p, c] = self.allowed(blocks[r, p], f[r, c])
        return ok

    def nearest_cells(self, blocks, mid, wide, k: int):
        """Settle blocks from the ``k`` cells nearest to each. Returns how far from ``mid`` the centre of a closer cell
        could be: 0 if there is none, infinity if a point found no cell that fits."""
        surface = self.surface
        far, cells = surface.tree.query(mid, k=k, workers=-1)
        far, cells = far.reshape(len(blocks), k), cells.reshape(len(blocks), k)
        # every cell that was not proposed is at least this far from all points of the block
        limit = np.full(len(blocks), np.inf) if k == surface.tree.n else far[:, -1] - wide - surface.reach
        ok = self.fits(blocks, surface.cell_face[cells])
        within = np.full(len(blocks), np.inf)
        some = np.nonzero(ok.any(2).all(1))[0]
        if len(some):
            best = self.settle(blocks[some], mid[some], cells[some], ok[some]).max(1)
            within[some] = np.where(best + surface.tol <= limit[some], 0.0, best + wide[some] + surface.reach + surface.tol)
        return within

    def cells_within(self, blocks, mid, within) -> None:
        """Settle blocks from all cells with their centre in a ball around ``mid``."""
        if not len(blocks):
            return
        tree = self.surface.tree
        count = tree.query_ball_point(mid, within, workers=-1, return_length=True)
        order = np.argsort(count, kind="stable")              # blocks with about as many cells go together
        batches, start = [], 0
        for e, c in enumerate(count[order].tolist()):
            if e > start and (e + 1 - start) * blocks.shape[1] * c > PAIRS:
                batches.append(order[start:e])
                start = e
        batches.append(order[start:])

        def work(some):
            n = count[some]
            filled = np.arange(n.max()) < n[:, None]
            cells = np.zeros(filled.shape, np.int64)
            cells[filled] = np.concatenate(tree.query_ball_point(mid[some], within[some], return_sorted=True))
            ok = self.fits(blocks[some], self.surface.cell_face[cells]) & filled[:, None]
            self.settle(blocks[some], mid[some], cells, ok)

        list(self.pool.map(work, batches))

    def settle(self, blocks, mid, cells, ok):
        """Give every point the closest of its ``cells``; returns the distances (b, s)."""
        surface, (b, s), k = self.surface, blocks.shape, cells.shape[1]
        low = np.where(ok, surface.bounds(self.points[blocks], mid, cells), np.inf).reshape(b * s, k)
        idx, f = blocks.ravel(), np.repeat(surface.cell_face[cells], s, 0)
        # the most promising cell bounds the distance, and that rules out most of the others
        first = np.arange(len(idx)), low.argmin(1)
        most, _ = surface.distance(self.points[idx], f[first])
        near = low <= (most + surface.slack)[:, None]
        near[first] = True                                    # its face may come closer than the cell does
        r, c = np.nonzero(near)
        d, bary = surface.distance(self.points[idx[r]], f[r, c])
        start = np.nonzero(np.append(True, r[1:] != r[:-1]))[0]
        best = np.minimum.reduceat(d, start)
        # lowest face among equals; cells of one face give the same pair several times, and any of them will do
        same = np.nonzero(d <= best[r] + surface.tol)[0]
        same = same[np.lexsort((f[r, c][same], r[same]))]
        pick = same[np.append(True, r[same][1:] != r[same][:-1])]
        self.face[idx], self.bary[idx] = f[r, c][pick], bary[pick]
        return best.reshape(b, s)

    def whole_mesh(self, block, mid, wide) -> None:
        """Settle one block far from every face that fits."""
        surface, every = self.surface, np.arange(len(self.surface.T))[None]
        ok = self.fits(block[None], every)[0]
        if not ok.any(1).all():
            if len(block) > 1:
                for i in block:
                    self.whole_mesh(np.array([i]), self.points[i], 0.0)
                return
            ok = self.fits(block[None], every, facing=False)[0]          # nothing looks its way
            if not ok.any():
                self.face[block], self.bary[block] = -1, 0.0
                return
        d = np.linalg.norm(surface.cell - mid, axis=1)
        cell_ok = ok[:, surface.cell_face]
        most = np.where(cell_ok, d + surface.cell_radius, np.inf).min(1).max() + 2 * wide
        cells = np.nonzero(cell_ok.any(0) & (d - surface.cell_radius <= most + surface.slack))[0]
        step = max(1, PAIRS // len(cells))
        for s in range(0, len(block), step):
            self.settle(block[None, s:s + step], mid[None], cells[None],
                        (cell_ok if len(cell_ok) == 1 else cell_ok[s:s + step])[None, :, cells])


def closest(V0, F0, points, normals, allowed=None) -> tuple[np.ndarray, np.ndarray]:
    """(face (n,), barycentric position (n, 3)) of the closest point on the mesh ``V0``, ``F0`` for every point.

    ``normals`` (n, 3), or None: only faces whose normal is within 90 degrees of the point's count. A face at a right
    angle does not, so a point on the edge of a box belongs to its own side. ``allowed(point_index, face_index) ->
    bool array`` (two index arrays of the same length) restricts the faces further. A point for which no allowed
    face looks its way gets the closest allowed one; without any allowed face it gets face -1 and position 0.
    Faces at the same distance: the lowest index.
    """
    return _Surface(V0, F0).closest(points, normals, allowed)


# --------------------------------------------------------------------------
# Baking
# --------------------------------------------------------------------------

MIN_DETAIL = 1024        # texels along the side of a square with the area of the mesh, whatever the source has
TINT_DETAIL = 8          # texels per source face with vertex colours
PRINT_MM, PRINT_DPI = 150.0, 72      # the smallest print (side of a square with the area of the mesh) ...
SQUEEZE = 3.0                        # ... and how many of its pixels away its sampler may look
SIDE_STEP = 64           # sides are a multiple of this, so that the reduced copies of the atlas divide it evenly
SAMPLES = 1 << 20        # samples and texels painted at once
EDGE_IN = 1e-3           # edge samples lie this far inside: on the edge itself the neighbour is just as close


def _areas(V, F) -> np.ndarray:
    return np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 2


def _source_density(V0, F0, look) -> tuple[np.ndarray, float]:
    """(source texels per unit of length on each old face, 0 without an image; the density worth keeping)."""
    area = _areas(V0, F0)
    density, tinted = np.zeros(len(F0)), 0
    for f in look.faces:
        texture, uv, colors = look.surface(f)
        tinted += colors is not None
        if not texture.flat and area[f] > 0:
            h, w = texture.levels[0].shape[:2]
            (a, b), (c, d) = (uv[1:] - uv[0]) * (w, h)
            density[f] = np.sqrt(abs(a * d - b * c) / 2 / area[f])
    want = max(MIN_DETAIL, np.sqrt(TINT_DETAIL * tinted)) / np.sqrt(area.sum())
    at = np.nonzero(density)[0]
    if len(at):                                               # what 90 % of the textured surface has or stays below
        at = at[np.argsort(density[at], kind="stable")]
        share = np.cumsum(area[at])
        want = max(want, density[at[min(np.searchsorted(share, 0.9 * share[-1]), len(at) - 1)]])
    return density, float(want)


class _Charts:
    """Every face as a triangle standing on its longest side: that side runs right from the origin, corner ``first``
    to the next, and the last corner lies above it. Turned at most, never mirrored."""

    def __init__(self, V, F):
        T = V[F]
        length = np.linalg.norm(np.roll(T, -1, axis=1) - T, axis=2)
        self.first = length.argmax(1)
        n = np.arange(len(F))
        A, B, C = (T[n, (self.first + k) % 3] for k in range(3))
        self.base = length[n, self.first]
        along = (B - A) / np.maximum(self.base, 1e-300)[:, None]
        self.top = np.clip(_dot(C - A, along), 0.0, self.base)
        self.height = np.linalg.norm(C - A - self.top[:, None] * along, axis=1)
        self.size = float(np.sqrt((self.base * self.height).sum() / 2))      # side of a square with the same area

    def pad(self, density: float) -> float:
        """Texels around each chart that repeat its edge."""
        return SQUEEZE * self.size * density * 25.4 / (PRINT_MM * PRINT_DPI) + 3.0

    def pack(self, density: float, side: int):
        """Corners (m, 3, 2) of all charts in texels, y up, or None if they do not fit: shelves of triangles that
        stand and hang by turns, highest first, two pads apart."""
        pad = self.pad(density)
        gap = 2 * pad
        L, T, H = ((v * density).tolist() for v in (self.base, self.top, self.height))
        out = np.empty((len(L), 3, 2))
        y, shelf, placed = pad, 0.0, None
        for i in np.argsort(-self.height, kind="stable").tolist():
            for _ in range(2):
                if placed is None:
                    shelf, placed = H[i], ([], [])
                    if y + shelf > side - pad:
                        return None
                spots = []
                for hang in (0, 1):
                    top = L[i] - T[i] if hang else T[i]
                    same, other = placed[hang], placed[1 - hang]
                    x = max(pad, same[-1][0] + same[-1][1] + gap) if same else pad
                    for q in reversed(other):
                        if q[0] + q[1] + gap <= x:
                            break
                        x = max(x, _beside(q, (L[i], top, H[i]), shelf, gap))
                    spots.append((x, hang, top))
                x, hang, top = min(spots)
                if x + L[i] <= side - pad:
                    break
                if not (placed[0] or placed[1]):
                    return None                               # wider than the atlas
                y, placed = y + shelf + gap, None
            placed[hang].append((x, L[i], top, H[i]))
            corners = [(x, y), (x + L[i], y), (x + top, y + H[i])]
            if hang:                                          # half a turn: the longest side runs left at the top
                corners = [(x + L[i], y + shelf), (x, y + shelf), (x + top, y + shelf - H[i])]
            for k in range(3):
                out[i, (self.first[i] + k) % 3] = corners[k]
        return out


def _beside(q, new, shelf: float, gap: float) -> float:
    """Smallest x that keeps the triangle ``new`` (base, top, height), hanging from the top of the shelf, ``gap`` away
    from the standing triangle ``q`` (x, base, top, height) on its left. The same with both upside down."""
    x, base, top, height = q
    L, t, h = new
    spots = [x + base + gap]
    if height > 0:                                            # along the right side of q
        nx, ny = height, base - top
        n = float(np.hypot(nx, ny))
        spots.append(((gap * n + nx * (x + base)) - min(ny * shelf, nx * t + ny * (shelf - h))) / nx)
    if h > 0:                                                 # along the left side of the new one
        n = float(np.hypot(h, t))
        spots.append((gap * n - t * shelf + max(h * (x + base), h * (x + top) + t * height)) / h)
    return min(spots)


def _arrange(charts: _Charts, want: float, max_side: int):
    """(density, side, corners): the smallest atlas for the density ``want``, or the best density for ``max_side``."""
    from common import UnfoldError
    largest = max(1, max_side // SIDE_STEP) * SIDE_STEP if max_side >= SIDE_STEP else max_side
    side = charts.size * want
    while side < largest:
        side = int(np.ceil(side / SIDE_STEP)) * SIDE_STEP
        corners = charts.pack(want, min(side, largest))
        if corners is not None:
            return want, min(side, largest), corners
        side = max(side * 1.04, side + 1)
    corners = charts.pack(want, largest)
    if corners is not None:
        return want, largest, corners
    lo, hi, best = 0.0, want, None
    for _ in range(16):
        mid = (lo + hi) / 2
        corners = charts.pack(mid, largest)
        if corners is None:
            hi = mid
        else:
            lo, best = mid, corners
    if best is None:
        raise UnfoldError("BAD_DECIMATE", f"{len(charts.base)} faces are too many to bake into a picture of "
                          f"{largest} x {largest} pixels; use a lower --decimate target.", {"faces": len(charts.base)})
    return lo, largest, best


def _curve(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Rank along a curve that keeps neighbours together."""
    out = np.zeros(len(x), np.int64)
    for b in range(16):
        out |= ((x >> b & 1) << 2 * b) | ((y >> b & 1) << 2 * b + 1)
    return out


def _samples(Q: np.ndarray, pad: float, side: int):
    """What to paint of one chart with corners ``Q``: (texel indices, sample of each, barycentric samples (n, 3)).

    A texel with its centre in the chart has a sample of its own; those up to ``pad`` around it share the samples
    along the nearest side, about one per texel.
    """
    lo = np.maximum(np.floor(Q.min(0) - pad), 0).astype(np.int64)
    hi = np.minimum(np.ceil(Q.max(0) + pad), side).astype(np.int64)
    x, y = (v.ravel() for v in np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1])))
    order = np.argsort(_curve(x - lo[0], y - lo[1]), kind="stable")
    x, y = x[order], y[order]
    p = np.stack([x + 0.5, y + 0.5], 1)
    index = (side - 1 - y) * side + x
    e = np.roll(Q, -1, axis=0) - Q
    length = np.hypot(e[:, 0], e[:, 1])
    area2 = e[0, 0] * e[1, 1] - e[0, 1] * e[1, 0]
    bary = np.zeros((len(p), 3))
    inside = np.full(len(p), area2 > 0)
    for k in range(3):                                        # weight of corner k + 2 from the side opposite to it
        w = p - Q[k]
        bary[:, (k + 2) % 3] = (e[k, 0] * w[:, 1] - e[k, 1] * w[:, 0]) / max(area2, 1e-300)
        inside &= bary[:, (k + 2) % 3] >= 0
    own = np.nonzero(inside)[0]
    around = np.nonzero(~inside)[0]
    w = p[around, None] - Q
    t = np.clip(np.einsum("nkx,kx->nk", w, e) / np.maximum(length ** 2, 1e-300), 0.0, 1.0)
    d2 = ((w - t[..., None] * e) ** 2).sum(2)
    k = d2.argmin(1)
    n = np.arange(len(k))
    near = d2[n, k] <= pad * pad
    around, k, t = around[near], k[near], t[n, k][near]
    parts = np.maximum(np.ceil(length), 1).astype(np.int64)
    start = np.append(0, np.cumsum(parts + 1))
    edge = np.zeros((start[-1], 3))
    for s in range(3):
        at = np.arange(parts[s] + 1) / parts[s]
        edge[start[s]:start[s + 1], s], edge[start[s]:start[s + 1], (s + 1) % 3] = 1 - at, at
    edge = edge * (1 - EDGE_IN) + EDGE_IN / 3
    which = start[k] + np.floor(t * parts[k] + 0.5).astype(np.int64)
    return (index[np.concatenate([own, around])], np.concatenate([np.arange(len(own)), len(own) + which]),
            np.concatenate([bary[own], edge]))


def bake(V0, F0, look, V1, F1, *, max_side: int = 4096) -> tuple:
    """Repaint the ``look`` (``artwork.Look``) of the mesh ``V0``, ``F0`` onto the reduced mesh ``V1``, ``F1``.

    Returns (square PIL image RGB, uv (m, 3, 2)). Every new face has a chart of its own, all at one scale, and every
    texel shows the old colour at the closest point of the old surface that looks the same way.
    """
    from PIL import Image
    V0, V1 = np.asarray(V0, dtype=float), np.asarray(V1, dtype=float)
    F0, F1 = np.asarray(F0, dtype=np.int64), np.asarray(F1, dtype=np.int64)
    density, want = _source_density(V0, F0, look)
    charts = _Charts(V1, F1)
    scale, side, corners = _arrange(charts, want, max_side)
    pad = charts.pad(scale)
    surface, normal, T1 = _Surface(V0, F0), unit_normals(V1, F1), V1[F1]
    rgb = np.zeros((side * side, 3), np.uint8)
    painted = np.zeros(side * side, bool)
    held: list[tuple] = []

    def paint():
        """Colour the charts collected so far."""
        count = [len(b) for _, _, b, _ in held]
        new = np.repeat([f for *_, f in held], count)
        bary = np.concatenate([b for _, _, b, _ in held])
        face, at = surface.closest(np.einsum("nk,nkx->nx", bary, T1[new]), normal[new])
        colours = look.colours(face, at, density[face] / scale)
        start = 0
        for (index, sample, *_), n in zip(held, count):
            rgb[index] = colours[start:start + n][sample]
            painted[index] = True
            start += n
        held.clear()

    waiting = 0
    for f in range(len(F1)):
        held.append((*_samples(corners[f], pad, side), f))
        waiting += len(held[-1][0]) + len(held[-1][2])
        if waiting >= SAMPLES or f == len(F1) - 1:
            paint()
            waiting = 0
    rgb[~painted] = np.floor(rgb.sum(0) / max(int(painted.sum()), 1) + 0.5).astype(np.uint8)
    return Image.fromarray(rgb.reshape(side, side, 3)), corners / side
