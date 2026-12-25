"""Closest points between two versions of a mesh (contract section 5b). A library, used by ``mesh_prep.py``.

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
