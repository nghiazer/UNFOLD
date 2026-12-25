"""intersect: which faces of a triangle mesh cut through each other (contract section 5a).

``intersecting_pairs(V, F) -> ndarray (k, 2)``

Two faces count as intersecting when

* each has corners on both sides of the plane of the other and the two pieces of the common
  line overlap (they pass through each other), or
* one lies flush in the plane of the other and they overlap with positive area (this includes
  two faces folded flat onto each other over a shared edge).

Everything smaller than ``TOL`` (relative to the bounding box diagonal) is contact, not
intersection: a corner that dips into a plane, a common line or an overlap that is that short
or narrow, and any face that is itself thinner.  Corners shared by index lie exactly in both
planes, so neighbours in the mesh need no special case: over a shared edge they can only
overlap flat, over a shared vertex the common line starts at that vertex.

The candidates come from a balanced tree that is walked with whole arrays, in slices of bounded
size, so memory does not grow with their number.  Its boxes are axis-parallel; if they overlap
too much (long parallel slivers), the walk starts over with a second box per node along the
principal axes of its faces.  Faces with a common vertex always touch, so they are paired vertex
by vertex.
"""
from __future__ import annotations

from itertools import chain

import numpy as np

TOL = 1e-6                # relative to the bounding box diagonal
_SLICE = 1 << 17          # box tests / face pairs handled at once
_STAR = 48                # around a vertex with more faces than this, look before testing every pair
_TESTS = 200              # box tests per face after which the tree with tight boxes is worth its price
_YZX, _ZXY = np.array([1, 2, 0]), np.array([2, 0, 1])


def spatial_order(P: np.ndarray) -> np.ndarray:
    """Order of the points P (n, 3) in which every aligned block of 2^k entries is compact.

    Median splits along the longest side; ties keep the input order.
    """
    n = len(P)
    size = 1 << max(n - 1, 0).bit_length()
    lo, hi = np.full((size, 3), np.inf), np.full((size, 3), -np.inf)      # padding sorts to the end
    lo[:n] = hi[:n] = P
    order = np.arange(size)
    while size > 1:
        l, h = lo[order].reshape(-1, size, 3), hi[order].reshape(-1, size, 3)
        axis = np.argmax(h.max(axis=1) - l.min(axis=1), axis=1)
        key = np.take_along_axis(l, axis[:, None, None], axis=2)[:, :, 0]
        order = np.take_along_axis(order.reshape(-1, size), np.argsort(key, axis=1, kind="stable"), axis=1).reshape(-1)
        size //= 2
    return order[order < n]


def _boxes(T: np.ndarray, pad: np.ndarray) -> np.ndarray:
    """Axis-parallel boxes (lo, -hi) with ``pad`` around the triangles T: one minimum joins two."""
    return np.concatenate([T.min(axis=1), -T.max(axis=1)], axis=1) - pad[:, None]


def _box_tree(T: np.ndarray, pad: np.ndarray) -> list:
    """Boxes of the nodes over the sorted triangles T, per level from the root down; empty = inf."""
    box = np.full((1 << (len(T) - 1).bit_length(), 6), np.inf)
    box[:len(T)] = _boxes(T, pad)
    levels = [box]
    while len(levels[-1]) > 1:
        levels.append(levels[-1].reshape(-1, 2, 6).min(axis=1))
    return levels[::-1]


def _tight_tree(T: np.ndarray, pad: np.ndarray, ids: np.ndarray) -> list:
    """For the same nodes: principal axes (in columns), box along them, vertices common to all faces."""
    n = len(T)
    depth = (n - 1).bit_length()
    common = np.full((1 << depth, 3), -2)            # -2: empty node, -1: none
    common[:n] = ids
    levels = []
    for level in range(depth, -1, -1):
        count = 1 << (depth - level)
        start = np.arange(0, n, count)               # the nodes that are not empty come first
        node = np.arange(n) // count
        X = T - T[start, 0][node][:, None, :]
        size = np.diff(np.append(start, n))
        X -= (np.add.reduceat(X.mean(axis=1), start, axis=0) / size[:, None])[node][:, None, :]
        axes = np.zeros((1 << level, 3, 3))
        axes[:len(start)] = np.linalg.eigh(np.add.reduceat(X.transpose(0, 2, 1) @ X, start, axis=0))[1]
        box = np.full((1 << level, 6), np.inf)
        box[:len(start)] = np.minimum.reduceat(_boxes(T @ axes[node], pad), start, axis=0)
        levels.append((axes, box, common))
        if level:
            a, b = common[::2], common[1::2]
            common = np.where((a[:, :, None] == b[:, None, :]).any(axis=2) | (b[:, :1] == -2), a, -1)
    return levels[::-1]


def _walk(T: np.ndarray, pad: np.ndarray, ids: np.ndarray, limit: float, tight: bool):
    """Pairs of ``_box_pairs`` for sorted triangles; yields None and stops after ``limit`` tests."""
    n = len(T)
    levels = _box_tree(T, pad)
    more = _tight_tree(T, pad, ids) if tight else None
    depth = len(levels) - 1
    query = -levels[depth][:, [3, 4, 5, 0, 1, 2]]                         # (hi, -lo)
    stack = [(0, np.arange(n), np.zeros(n, dtype=np.int64))]
    while stack:
        level, q, node = stack.pop()
        if len(q) > _SLICE:
            half = len(q) // 2
            stack += [(level, q[half:], node[half:]), (level, q[:half], node[:half])]
            continue
        if level == depth:
            apart = ~(ids[q][:, :, None] == ids[node][:, None, :]).any(axis=(1, 2))
            yield q[apart], node[apart]
            continue
        q = np.repeat(q, 2)
        node = np.repeat(node * 2, 2)
        node[1::2] += 1
        level += 1
        later = ((node + 1) << (depth - level)) - 1 > q                   # each pair from its first box only
        q, node = q[later], node[later]
        limit -= len(q)
        if limit < 0:
            yield None
            return
        hit = (levels[level][node] <= query[q]).all(axis=1)
        q, node = q[hit], node[hit]
        if tight:
            axes, box, common = more[level]
            own = _boxes(T[q] @ axes[node], pad[q])
            hit = (box[node] <= -own[:, [3, 4, 5, 0, 1, 2]]).all(axis=1)
            hit &= ~(ids[q][:, :, None] == common[node][:, None, :]).any(axis=(1, 2))
            q, node = q[hit], node[hit]
        if len(q):
            stack.append((level, q, node))


def _box_pairs(T: np.ndarray, pad: np.ndarray, ids: np.ndarray):
    """Yield arrays (i, j) of the triangles T (n, 3, 3) that may come closer than their ``pad``s,
    every pair once.  Pairs with a common vertex in ``ids`` (n, 3) are left out."""
    order = spatial_order((T.min(axis=1) + T.max(axis=1)) / 2)
    T, pad, ids = T[order], pad[order], ids[order]
    found = list(_walk(T, pad, ids, _TESTS * len(T), tight=False))        # held back: may be in vain
    if found and found[-1] is None:
        found = _walk(T, pad, ids, np.inf, tight=True)
    for i, j in found:
        yield order[i], order[j]


def star_pairs(X: np.ndarray, tol: float):
    """Yield arrays (i, j) of candidates among the faces X (k, 3, 3) around their common first corner.

    Seen from that corner every face is an arc on the unit sphere, and only faces whose arcs
    meet can intersect.  So a fan of thousands of faces does not have to be tested pair by pair.
    """
    k = len(X)
    if k <= _STAR:
        yield np.triu_indices(k, 1)
        return
    a, b = X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]
    la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    e = b - a
    s = np.clip(-np.einsum("ij,ij->i", a, e) / np.maximum(np.einsum("ij,ij->i", e, e), 1e-300), 0, 1)
    reach = np.linalg.norm(a + s[:, None] * e, axis=1)                    # from the corner to the far edge
    a /= np.maximum(la, 1e-300)[:, None]
    b /= np.maximum(lb, 1e-300)[:, None]
    half = np.linalg.norm(b - a, axis=1) / 2
    # arc over its chord, and flush faces may be ``tol`` apart at the far edge
    pad = 1 - np.sqrt(np.maximum(1 - half * half, 0)) + np.minimum(2 * tol / np.maximum(reach, 1e-300), 2) + 1e-12
    yield from _box_pairs(np.stack([a, b, b], axis=1), pad, np.arange(3 * k).reshape(-1, 3))


def _neighbour_pairs(T: np.ndarray, F: np.ndarray, tol: float):
    """Yield arrays (i, j) of candidates with a common vertex, every pair once."""
    corner = np.argsort(F.reshape(-1), kind="stable")
    vert, start, degree = np.unique(F.reshape(-1)[corner], return_index=True, return_counts=True)

    def once(i, j, v):
        shared = np.where((F[i][:, :, None] == F[j][:, None, :]).any(axis=2), F[i], np.iinfo(np.int64).max)
        first = shared.min(axis=1) == v
        return i[first], j[first]
    for d in np.unique(degree[degree <= _STAR]).tolist():
        a, b = np.triu_indices(d, 1)
        at = np.nonzero(degree == d)[0]
        step = max(_SLICE // max(len(a), 1), 1)
        for k in range(0, len(at) if len(a) else 0, step):
            part = at[k:k + step]
            f = corner[start[part][:, None] + np.arange(d)] // 3
            yield once(f[:, a].reshape(-1), f[:, b].reshape(-1), np.repeat(vert[part], len(a)))
    for h in np.nonzero(degree > _STAR)[0].tolist():
        c = corner[start[h]:start[h] + degree[h]]
        f, l = c // 3, c % 3
        for i, j in star_pairs(T[f[:, None], (l[:, None] + np.arange(3)) % 3], tol):
            yield once(f[i], f[j], vert[h])


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """np.cross without its overhead, which counts for the many small calls of the decimator."""
    return a.take(_YZX, axis=-1) * b.take(_ZXY, axis=-1) - a.take(_ZXY, axis=-1) * b.take(_YZX, axis=-1)


def _normals(X: np.ndarray, tol: float):
    """Unit normals of the triangles X (k, 3, 3) and whether each is thicker than ``tol``."""
    e = X.take(_YZX, axis=1) - X
    n = _cross(e[:, 0], e[:, 1])
    a2 = np.sqrt(np.einsum("ij,ij->i", n, n))
    longest = np.sqrt(np.einsum("ijk,ijk->ij", e, e).max(axis=1))
    return n / np.maximum(a2, 1e-300)[:, None], a2 > tol * longest


def _span(t: np.ndarray, d: np.ndarray):
    """Ends of the piece of the common line inside a face: t = place along the line of its corners,
    d = their distances from the other plane, of both signs."""
    t2, d2 = t.take(_YZX, axis=1), d.take(_YZX, axis=1)
    cross = (d < 0) != (d2 < 0)
    s = np.where(cross, t + (t2 - t) * (d / np.where(cross, d - d2, 1.0)), np.nan)
    return np.fmin.reduce(s, axis=1), np.fmax.reduce(s, axis=1)


def faces_cut(X, I, Y, J, tol: float) -> np.ndarray:
    """For k pairs of triangles: do they cut through each other or overlap in one plane?

    X, Y (k, 3, 3) are the corners, I, J (k, 3) their vertex indices (equal index = same
    vertex), ``tol`` is an absolute length.
    """
    out = np.zeros(len(X), dtype=bool)
    if not len(X):
        return out
    nx, okx = _normals(X, tol)
    ny, oky = _normals(Y, tol)
    same = I[:, :, None] == J[:, None, :]
    dx = np.einsum("ijk,ik->ij", X - Y[:, :1], ny)
    dy = np.einsum("ijk,ik->ij", Y - X[:, :1], nx)
    dx[same.any(axis=2)] = 0.0
    dy[same.any(axis=1)] = 0.0
    ok = okx & oky
    upx, downx = (dx > tol).any(axis=1), (dx < -tol).any(axis=1)
    upy, downy = (dy > tol).any(axis=1), (dy < -tol).any(axis=1)

    k = np.nonzero(ok & upx & downx & upy & downy)[0]
    if len(k):
        line = _cross(nx[k], ny[k])
        line /= np.maximum(np.linalg.norm(line, axis=1), 1e-300)[:, None]
        o = X[k, :1]
        x0, x1 = _span(np.einsum("ijk,ik->ij", X[k] - o, line), dx[k])
        y0, y1 = _span(np.einsum("ijk,ik->ij", Y[k] - o, line), dy[k])
        out[k] = np.minimum(x1, y1) - np.maximum(x0, y0) > tol

    flush = ~(upy | downy)                           # Y in the plane of X, else X in the plane of Y
    k = np.nonzero(ok & (flush | ~(upx | downx)))[0]
    if len(k):
        n = np.where(flush[k, None], nx[k], ny[k])
        o = X[k, :1]
        x, y = X[k] - o, Y[k] - o
        e = np.concatenate([x.take(_YZX, axis=1) - x, y.take(_YZX, axis=1) - y], axis=1)
        axis = _cross(n[:, None, :], e)            # separating axis test inside the plane
        ln = np.linalg.norm(axis, axis=2)
        axis /= np.maximum(ln, 1e-300)[:, :, None]
        px, py = axis @ x.transpose(0, 2, 1), axis @ y.transpose(0, 2, 1)
        common = np.minimum(px.max(axis=2), py.max(axis=2)) - np.maximum(px.min(axis=2), py.min(axis=2))
        out[k] = (np.where(ln > 0, common, np.inf) > tol).all(axis=1)
    return out


def intersecting_pairs(V, F) -> np.ndarray:
    """Face pairs (i < j), sorted, that cut through each other or overlap in one plane."""
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64).reshape(-1, 3)
    none = np.zeros((0, 2), dtype=np.int64)
    if len(F) < 2:
        return none
    T = V[F]
    lo, hi = T.min(axis=(0, 1)), T.max(axis=(0, 1))
    diag = float(np.linalg.norm(hi - lo))
    if not diag > 0:
        return none
    T = (T - (lo + hi) / 2) / diag
    found = []
    for i, j in chain(_box_pairs(T, np.full(len(F), TOL), F), _neighbour_pairs(T, F, TOL)):
        cut = faces_cut(T[i], F[i], T[j], F[j], TOL)
        found.append(np.stack([np.minimum(i, j)[cut], np.maximum(i, j)[cut]], axis=1))
    pairs = np.concatenate(found) if found else none
    return pairs[np.lexsort((pairs[:, 1], pairs[:, 0]))]
