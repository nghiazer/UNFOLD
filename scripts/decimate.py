"""decimate: built-in mesh decimation that keeps UVs and materials (contract section 5a).

``decimate(V, F, UV, MAT, target, flat_materials=()) -> (V2, F2, UV2, MAT2, info)``

Quadric-error edge collapse (Garland & Heckbert) in pure Python/numpy:

* **Features** are the edges that must stay where they are: open borders, non-manifold
  edges, material boundaries and UV seams.  A vertex is *free* (no feature edge), *on a
  line* (it lies inside one feature line) or a *corner* (ends, crossings, touching fans).
  Corners are never removed.  A line vertex can only slide away along its own line, onto
  the next vertex of that line, and a free vertex that merges with a feature vertex goes to
  that vertex.  Feature lines therefore lose vertices but never drift, and two feature
  lines are never merged.
* **Wedges** are the corners around a vertex that are connected without crossing a feature
  edge.  UVs live on wedges, so the two sides of a seam never mix.
* The cost of a collapse is the plane quadric, plus the constraint quadrics of the feature
  edges, plus an attribute quadric (Hoppe 1999) for the UVs, measured as slip of the texture
  along the surface.  The last one stops flat areas with a distorted UV map from being
  collapsed as if they were free.
* A collapse is refused when it would change the topology (link condition), duplicate a
  face, turn a face normal over or make a needle that the cleaning step would delete.
* Nothing of this looks at faces that are not neighbours, so thin walls can end up cutting
  through each other.  Only if that happened, the reduction is repeated with a guard that also
  refuses every collapse after which a face would cut one it did not cut before.

Everything is computed in units of the bounding box diagonal.  Ties are broken by vertex
index, there is no randomness and no dependence on set ordering.
"""
from __future__ import annotations

import heapq
import math

import numpy as np

import intersect

UV_SEAM_TOL = 1e-4        # same as contract section 6a
W_BORDER = 20.0           # constraint quadric weights, relative to the face planes
W_MATERIAL = 10.0
W_UV_SEAM = 3.0
W_UV_SLIP = 0.03          # squared texture slip compared with squared geometric error
SHAPE_WEIGHT = 1e-6       # x edge length^4: prefers short edges where the surface is flat
PULL = 1e-5               # pull towards the edge midpoint where the optimum is not unique
MIN_COS = 0.2             # a face may not turn further than this in one collapse
MIN_ASPECT = 0.1          # height / longest edge below which a new face is penalised
MAX_PENALTY = 1e4

FREE, LINE, CORNER = 0, 1, 2
_BORDER, _NONMANIFOLD, _MATERIAL, _UVSEAM = 1, 2, 4, 8


# --------------------------------------------------------------------------
# Setup (vectorised)
# --------------------------------------------------------------------------

def _edges(F: np.ndarray, nv: int):
    """Half-edges sorted by edge: (order, start index of every edge in order, face count per edge, lo, hi)."""
    a = F.reshape(-1)
    b = np.roll(F, -1, axis=1).reshape(-1)
    key = np.minimum(a, b) * np.int64(nv) + np.maximum(a, b)
    order = np.argsort(key, kind="stable")
    k = key[order]
    start = np.nonzero(np.concatenate([[True], k[1:] != k[:-1]]))[0]
    count = np.diff(np.concatenate([start, [len(k)]]))
    return order, start, count, k[start] // nv, k[start] % nv


def _corner_at(F: np.ndarray, he: np.ndarray, vert: np.ndarray) -> np.ndarray:
    """Corner index (face*3 + local) of vertex ``vert`` in the face of half-edge ``he``."""
    f, l = he // 3, he % 3
    return np.where(F[f, l] == vert, he, f * 3 + (l + 1) % 3)


def _classify(F, UV, MAT, nv):
    """Edges, their feature bits, wedge of every corner and the status of every vertex."""
    from scipy.sparse import coo_matrix  # noqa: PLC0415
    from scipy.sparse.csgraph import connected_components  # noqa: PLC0415

    order, start, count, lo, hi = _edges(F, nv)
    kind = np.zeros(len(start), dtype=np.int64)
    kind[count == 1] |= _BORDER
    kind[count >= 3] |= _NONMANIFOLD
    two = np.nonzero(count == 2)[0]
    h1, h2 = order[start[two]], order[start[two] + 1]
    c1lo, c2lo = _corner_at(F, h1, lo[two]), _corner_at(F, h2, lo[two])
    c1hi, c2hi = _corner_at(F, h1, hi[two]), _corner_at(F, h2, hi[two])
    kind[two[MAT[h1 // 3] != MAT[h2 // 3]]] |= _MATERIAL
    if UV is not None:
        ok = np.isfinite(UV).all(axis=(1, 2))
        uv = UV.reshape(-1, 2)
        with np.errstate(invalid="ignore"):
            apart = ((np.abs(uv[c1lo] - uv[c2lo]) > UV_SEAM_TOL).any(axis=1)
                     | (np.abs(uv[c1hi] - uv[c2hi]) > UV_SEAM_TOL).any(axis=1))
        ok1, ok2 = ok[h1 // 3], ok[h2 // 3]
        kind[two[(ok1 & ok2 & apart) | (ok1 != ok2)]] |= _UVSEAM

    nc = F.size
    plain = kind[two] == 0
    i = np.concatenate([c1lo[plain], c1hi[plain]])
    j = np.concatenate([c2lo[plain], c2hi[plain]])
    nw, lab = connected_components(coo_matrix((np.ones(len(i)), (i, j)), shape=(nc, nc)), directed=False)
    _, first, inv = np.unique(lab, return_index=True, return_inverse=True)
    rank = np.empty(nw, dtype=np.int64)
    rank[np.argsort(first, kind="stable")] = np.arange(nw)
    wedge = rank[np.asarray(inv).reshape(-1)]          # numbered by first corner
    wedge_vert = np.empty(nw, dtype=np.int64)
    wedge_vert[wedge] = F.reshape(-1)
    sectors = np.bincount(wedge_vert, minlength=nv)

    feature_nbrs: list[list[int]] = [[] for _ in range(nv)]
    sig: list[list[tuple[int, int]]] = [[] for _ in range(nv)]
    clean_end = [True] * nv          # every feature edge at v touches every sector of v exactly once
    for e in np.nonzero(kind)[0].tolist():
        hes = order[start[e]:start[e] + count[e]]
        a, b = int(lo[e]), int(hi[e])
        for v, w in ((a, b), (b, a)):
            feature_nbrs[v].append(w)
            sig[v].append((int(kind[e]), int(count[e])))
            ws = wedge[_corner_at(F, hes, np.full(len(hes), v))].tolist()
            if len(ws) != sectors[v] or len(set(ws)) != sectors[v]:
                clean_end[v] = False
    status = [CORNER] * nv
    for v in range(nv):
        if not sig[v]:
            if sectors[v] == 1:
                status[v] = FREE
        elif len(sig[v]) == 2 and sig[v][0] == sig[v][1] and clean_end[v]:
            status[v] = LINE
    return (order, start, count, lo, hi, kind), wedge, nw, feature_nbrs, status


def _plane_quadrics(n, d, w):
    """Rows (xx, xy, xz, yy, yz, zz, bx, by, bz, c) of w * (n.p + d)^2."""
    x, y, z = n[:, 0], n[:, 1], n[:, 2]
    return np.stack([x * x, x * y, x * z, y * y, y * z, z * z, x * d, y * d, z * d, d * d], axis=1) * w[:, None]


def _vertex_quadrics(P, F, normals, area, edges):
    order, start, count, lo, hi, kind = edges
    Q = np.zeros((len(P), 10))
    fq = _plane_quadrics(normals, -np.einsum("ij,ij->i", normals, P[F[:, 0]]), area)
    for k in range(3):
        np.add.at(Q, F[:, k], fq)
    eidx = np.repeat(np.arange(len(start)), count)     # edge of every entry of ``order``
    sel = np.nonzero(kind[eidx])[0]
    if len(sel):
        e, f = eidx[sel], order[sel] // 3
        d = P[hi[e]] - P[lo[e]]
        ln = np.linalg.norm(d, axis=1)
        cn = np.cross(normals[f], d / np.maximum(ln, 1e-300)[:, None])
        k = kind[e]
        w = np.where(k & (_BORDER | _NONMANIFOLD), W_BORDER, np.where(k & _MATERIAL, W_MATERIAL, W_UV_SEAM))
        cq = _plane_quadrics(cn, -np.einsum("ij,ij->i", cn, P[lo[e]]), w * ln * ln)
        np.add.at(Q, lo[e], cq)
        np.add.at(Q, hi[e], cq)
    return Q


def _uv_quadrics(P, F, UV, area, wedge, nw, edges):
    """Attribute quadrics per wedge (nw, 19) and the scaled UV per corner used in them.

    UVs are scaled per chart to surface length, so the slip is a distance on the model and
    does not depend on the texture size.
    """
    from scipy.sparse import coo_matrix  # noqa: PLC0415
    from scipy.sparse.csgraph import connected_components  # noqa: PLC0415

    m = len(F)
    order, start, count, _lo, _hi, kind = edges
    plain = np.nonzero(kind == 0)[0]
    f1, f2 = order[start[plain]] // 3, order[start[plain] + 1] // 3
    nch, chart = connected_components(coo_matrix((np.ones(len(f1)), (f1, f2)), shape=(m, m)), directed=False)
    ok = np.isfinite(UV).all(axis=(1, 2))
    uv = np.where(ok[:, None, None], UV, 0.0)
    w = np.where(ok, area, 0.0)

    # chart centre, for conditioning (tiled UVs can be far from 0)
    tot = np.maximum(np.bincount(chart, weights=w, minlength=nch), 1e-300)
    mid = uv.mean(axis=1)
    ctr = np.stack([np.bincount(chart, weights=w * mid[:, k], minlength=nch) / tot for k in range(2)], axis=1)
    uv = uv - ctr[chart][:, None, :]

    # gradient of u and v in the plane of each face
    p0 = P[F[:, 0]]
    e1, e2 = P[F[:, 1]] - p0, P[F[:, 2]] - p0
    a11, a12, a22 = (np.einsum("ij,ij->i", x, y) for x, y in ((e1, e1), (e1, e2), (e2, e2)))
    det = a11 * a22 - a12 * a12
    good = ok & (det > 1e-24)
    det = np.where(good, det, 1.0)
    grads, g2 = [], np.zeros(m)
    for k in range(2):
        s1, s2 = uv[:, 1, k] - uv[:, 0, k], uv[:, 2, k] - uv[:, 0, k]
        x = np.where(good, (a22 * s1 - a12 * s2) / det, 0.0)
        y = np.where(good, (a11 * s2 - a12 * s1) / det, 0.0)
        g = x[:, None] * e1 + y[:, None] * e2
        grads.append(g)
        g2 += np.einsum("ij,ij->i", g, g)
    mean_g2 = np.bincount(chart, weights=w * g2, minlength=nch) / tot / 2
    scale = np.where(mean_g2 > 1e-24, np.sqrt(W_UV_SLIP / np.maximum(mean_g2, 1e-24)), 0.0)
    sf = scale[chart]
    suv = uv * sf[:, None, None]
    # needles can have absurd gradients; do not let one of them freeze its neighbourhood
    w = np.where(good, w * np.minimum(1.0, 100 * W_UV_SLIP / np.maximum(g2 * sf * sf, 1e-300)), 0.0)

    rows = np.zeros((m, 19))
    for k in range(2):
        g = grads[k] * sf[:, None]
        d = suv[:, 0, k] - np.einsum("ij,ij->i", g, p0)
        rows[:, :10] += _plane_quadrics(g, d, w)
        rows[:, 10 + 4 * k:13 + 4 * k] = g * w[:, None]
        rows[:, 13 + 4 * k] = d * w
    rows[:, 18] = w
    A = np.zeros((nw, 19))
    wf = wedge.reshape(-1, 3)
    for k in range(3):
        np.add.at(A, wf[:, k], rows)
    return A, suv


# --------------------------------------------------------------------------
# Small scalar geometry (plain floats: much faster than numpy for one item)
# --------------------------------------------------------------------------

def _quad(q, x, y, z):
    return (x * (q[0] * x + 2 * (q[1] * y + q[2] * z + q[6])) + y * (q[3] * y + 2 * (q[4] * z + q[7]))
            + z * (q[5] * z + 2 * q[8]) + q[9])


def _uv_cost(a, b, x, y, z, s, t):
    """Attribute quadric a + b at point (x, y, z) with the UV (s, t) (scaled)."""
    q = [i + j for i, j in zip(a, b)]
    return (_quad(q, x, y, z) - 2 * s * (q[10] * x + q[11] * y + q[12] * z + q[13])
            - 2 * t * (q[14] * x + q[15] * y + q[16] * z + q[17]) + q[18] * (s * s + t * t))


def _minimise(q, mx, my, mz):
    """Minimum of the quadric, pulled slightly towards (mx, my, mz). None if it has no curvature."""
    r = PULL * (q[0] + q[3] + q[5])
    if not r > 1e-300:
        return None
    a, b, c, d, e, f = q[0] + r, q[1], q[2], q[3] + r, q[4], q[5] + r
    u, v, w = r * mx - q[6], r * my - q[7], r * mz - q[8]
    c00, c01, c02 = d * f - e * e, c * e - b * f, b * e - c * d
    det = a * c00 + b * c01 + c * c02
    if not det > 0:
        return None
    c11, c12, c22 = a * f - c * c, b * c - a * e, a * d - b * b
    return ((c00 * u + c01 * v + c02 * w) / det, (c01 * u + c11 * v + c12 * w) / det,
            (c02 * u + c12 * v + c22 * w) / det)


def _closest_bary(p, a, b, c):
    """(squared distance, barycentric weights) of the point of triangle abc closest to p."""
    abx, aby, abz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    acx, acy, acz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    apx, apy, apz = p[0] - a[0], p[1] - a[1], p[2] - a[2]
    d1 = abx * apx + aby * apy + abz * apz
    d2 = acx * apx + acy * apy + acz * apz
    bb = abx * abx + aby * aby + abz * abz
    bc = abx * acx + aby * acy + abz * acz
    cc = acx * acx + acy * acy + acz * acz
    d3, d4 = d1 - bb, d2 - bc          # relative to b
    d5, d6 = d1 - bc, d2 - cc          # relative to c
    if d1 <= 0 and d2 <= 0:
        v, w = 0.0, 0.0
    elif d3 >= 0 and d4 <= d3:
        v, w = 1.0, 0.0
    elif d6 >= 0 and d5 <= d6:
        v, w = 0.0, 1.0
    else:
        vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
        if vc <= 0 and d1 >= 0 and d3 <= 0:
            v, w = d1 / (d1 - d3), 0.0
        elif vb <= 0 and d2 >= 0 and d6 <= 0:
            v, w = 0.0, d2 / (d2 - d6)
        elif va <= 0 and d4 - d3 >= 0 and d5 - d6 >= 0:
            w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
            v = 1.0 - w
        else:
            s = va + vb + vc
            if not s > 0:
                v, w = 0.0, 0.0
            else:
                v, w = vb / s, vc / s
    dx, dy, dz = apx - v * abx - w * acx, apy - v * aby - w * acy, apz - v * abz - w * acz
    return dx * dx + dy * dy + dz * dz, 1.0 - v - w, v, w


# --------------------------------------------------------------------------
# Guard against new self-intersections
# --------------------------------------------------------------------------

class _Guard:
    """Answers "would this collapse make a face cut one it did not cut before?".

    Face boxes are kept in blocks of neighbouring faces, each with a box around the block: one
    array test finds the blocks near the changed faces, a second one the faces in them.  After
    a collapse the boxes of the changed faces are exact and block boxes only grow, so nothing
    near is ever missed.
    """
    BLOCK = 32

    def __init__(self, m: _Mesh):
        self.m = m
        self.P = np.array(m.pos)
        self.F = np.array(m.F, dtype=np.int64)
        self.box = np.empty((len(self.F), 6))        # (lo, -hi), as in intersect
        self.rebuild()

    def rebuild(self):
        """Sort the faces that are left into tight blocks again."""
        m, b = self.m, self.BLOCK
        live = np.nonzero(np.array(m.alive))[0]
        T = self.P[self.F[live]]
        self.box[:] = np.inf                         # removed faces are near nothing
        self.box[live] = np.concatenate([T.min(axis=1), -T.max(axis=1)], axis=1) - intersect.TOL
        order = live[intersect.spatial_order(T.mean(axis=1))]
        n = -(-len(order) // b)
        self.members = np.full(n * b, -1, dtype=np.int64)
        self.members[:len(order)] = order
        self.members = self.members.reshape(n, b)
        self.block_of = np.zeros(len(self.F), dtype=np.int64)
        self.block_of[order] = np.arange(len(order)) // b
        self.blocks = np.minimum.reduceat(self.box[order], np.arange(0, len(order), b), axis=0)
        self.count = len(live)

    def _near(self, reach):
        """Live faces whose box meets the box ``reach``, given as (hi, -lo); ascending."""
        f = self.members[(self.blocks <= reach).all(axis=1)].reshape(-1)
        f = f[f >= 0]
        return np.sort(f[(self.box[f] <= reach).all(axis=1)])

    @staticmethod
    def _candidates(X, box, Y, other):
        """Pairs (index in Y, index in X) worth the full test.  X are a few faces and Y can be many
        (long slivers, a fan), so the planes of X sort out most of them with one product each."""
        e = X[:, [1, 2, 0]] - X
        n = np.cross(e[:, 0], e[:, 1])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
        side = (Y.reshape(-1, 3) @ n.T - np.einsum("ij,ij->i", X[:, 0], n)).reshape(-1, 3, len(X))
        y, x = np.nonzero((side.min(axis=1) <= intersect.TOL) & (side.max(axis=1) >= -intersect.TOL))
        near = ((other[y, :3] <= -box[x, 3:]) & (box[x, :3] <= -other[y, 3:])).all(axis=1)
        y, x = y[near], x[near]
        # flush in the plane, but outside of one of the edges
        out = np.cross(e, n[:, None, :])
        out /= np.maximum(np.linalg.norm(out, axis=2), 1e-300)[:, :, None]
        beyond = np.einsum("kcd,ked->kce", Y[y], out[x]) - np.einsum("ked,ked->ke", X, out)[x][:, None, :]
        flush = (np.abs(side[y, :, x]) <= intersect.TOL).all(axis=1)
        good = ~(flush & (beyond.min(axis=1) >= -intersect.TOL / 2).any(axis=1))
        return y[good], x[good]

    def allows(self, keep, drop, p) -> bool:
        vf, F = self.m.vf, self.m.F
        star = sorted(set(vf[keep] + vf[drop]))
        dead = [f for f in vf[drop] if keep in F[f]]
        moved = np.array([f for f in star if f not in dead], dtype=np.int64)
        I = self.F[moved]
        I = np.where(I == drop, keep, I)
        X = self.P[I]
        X[I == keep] = p
        box = np.concatenate([X.min(axis=1), -X.max(axis=1)], axis=1) - intersect.TOL
        lo = box.min(axis=0)
        near = self._near(np.concatenate([-lo[3:], -lo[:3]]))
        near = near[~np.isin(near, star)]
        J = self.F[near]
        Y = self.P[J]
        b, a = self._candidates(X, box, Y, self.box[near])                # changed against unchanged faces
        # the changed ones among themselves: they all meet at ``keep``
        turn = (np.argmax(I == keep, axis=1)[:, None] + np.arange(3)) % 3
        c = d = np.zeros(0, dtype=np.int64)
        for i, j in intersect.star_pairs(np.take_along_axis(X, turn[:, :, None], axis=1), intersect.TOL):
            c, d = np.concatenate([c, i]), np.concatenate([d, j])
        IA, IB = np.concatenate([I[a], I[c]]), np.concatenate([J[b], I[d]])
        XA, XB = np.concatenate([X[a], X[c]]), np.concatenate([Y[b], X[d]])
        cut = np.nonzero(intersect.faces_cut(XA, IA, XB, IB, intersect.TOL))[0]
        if not len(cut):
            return True
        fa = np.concatenate([moved[a], moved[c]])[cut]
        fb = np.concatenate([near[b], moved[d]])[cut]
        IA, IB = self.F[fa], self.F[fb]
        return bool(intersect.faces_cut(self.P[IA], IA, self.P[IB], IB, intersect.TOL).all())

    def update(self, keep, drop, dead):
        """Follow a collapse that ``_Mesh`` has just made; ``dead`` are the faces it removed."""
        self.P[keep] = self.m.pos[keep]
        self.box[dead] = np.inf
        f = np.array(self.m.vf[keep], dtype=np.int64)
        I = self.F[f]
        self.F[f] = I = np.where(I == drop, keep, I)
        T = self.P[I]
        self.box[f] = np.concatenate([T.min(axis=1), -T.max(axis=1)], axis=1) - intersect.TOL
        np.minimum.at(self.blocks, self.block_of[f], self.box[f])
        if self.m.nfaces < self.count // 2:
            self.rebuild()


# --------------------------------------------------------------------------
# Collapse loop
# --------------------------------------------------------------------------

class _Mesh:
    def __init__(self, P, F, UV, MAT, min_height):
        nv = len(P)
        edges, wedge, nw, self.fn, self.status = _classify(F, UV, MAT, nv)
        cr = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        a2 = np.linalg.norm(cr, axis=1)
        normals = cr / np.maximum(a2, 1e-300)[:, None]
        self.Q = [tuple(r) for r in _vertex_quadrics(P, F, normals, a2 / 2, edges).tolist()]
        self.edges = list(zip(edges[3].tolist(), edges[4].tolist()))
        self.pos = [tuple(r) for r in P.tolist()]
        self.F = F.tolist()
        self.W = wedge.reshape(-1, 3).tolist()
        self.alive = [True] * len(F)
        self.vf: list[list[int]] = [[] for _ in range(nv)]
        for f, t in enumerate(self.F):
            for v in t:
                self.vf[v].append(f)
        self.nfaces = len(F)
        self.version = [0] * nv
        self.min_height = min_height
        self.has_uv = UV is not None
        self.vw = [-1] * nv                      # the only wedge of a free vertex
        for t, w in zip(self.F, self.W):
            for v, x in zip(t, w):
                if self.status[v] == FREE:
                    self.vw[v] = x
        if self.has_uv:
            A, suv = _uv_quadrics(P, F, UV, a2 / 2, wedge, nw, edges)
            self.A = [tuple(r) for r in A.tolist()]
            first = np.full(nw, F.size, dtype=np.int64)
            np.minimum.at(first, wedge, np.arange(F.size))
            self.uv = [tuple(r) for r in UV.reshape(-1, 2)[first].tolist()]
            self.suv = [tuple(r) for r in suv.reshape(-1, 2)[first].tolist()]

    # -- cost -----------------------------------------------------------
    def _wedge_pairs(self, keep, drop):
        """[(wedge at keep, wedge at drop)] on each side of the edge."""
        out = []
        for f in self.vf[drop]:
            t = self.F[f]
            if keep in t:
                pair = (self.W[f][t.index(keep)], self.W[f][t.index(drop)])
                if pair not in out:
                    out.append(pair)
        return out

    def _free_quadric(self, a, b):
        """Quadric of the position for merging two free vertices."""
        q = [i + j for i, j in zip(self.Q[a], self.Q[b])]
        if self.has_uv:
            u = [i + j for i, j in zip(self.A[self.vw[a]], self.A[self.vw[b]])]
            w = u[18]
            if w > 0:                            # best UV for every position, folded into the quadric
                g0, g1, g2, d0, h0, h1, h2, e0 = u[10:18]
                q[0] += u[0] - (g0 * g0 + h0 * h0) / w
                q[1] += u[1] - (g0 * g1 + h0 * h1) / w
                q[2] += u[2] - (g0 * g2 + h0 * h2) / w
                q[3] += u[3] - (g1 * g1 + h1 * h1) / w
                q[4] += u[4] - (g1 * g2 + h1 * h2) / w
                q[5] += u[5] - (g2 * g2 + h2 * h2) / w
                q[6] += u[6] - (g0 * d0 + h0 * e0) / w
                q[7] += u[7] - (g1 * d0 + h1 * e0) / w
                q[8] += u[8] - (g2 * d0 + h2 * e0) / w
                q[9] += u[9] - (d0 * d0 + e0 * e0) / w
        return q

    def alternatives(self, a, b):
        """Like ``evaluate``, but the midpoint and both ends, for a collapse whose best position
        the guard refused.  Empty if a or b is not free: then there is no choice."""
        if self.status[a] or self.status[b]:
            return []
        q = self._free_quadric(a, b)
        pa, pb = self.pos[a], self.pos[b]
        dx, dy, dz = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
        l2 = dx * dx + dy * dy + dz * dz
        mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2)
        return [(max(_quad(q, *c), 0.0) + SHAPE_WEIGHT * l2 * l2, a, c) for c in (mid, pa, pb)]

    def evaluate(self, a, b):
        """(cost, keep, position) of the best collapse of edge a-b, or None if none is allowed."""
        sa, sb = self.status[a], self.status[b]
        if sa and sb and (b not in self.fn[a] or (sa == CORNER and sb == CORNER)):
            return None
        pa, pb = self.pos[a], self.pos[b]
        dx, dy, dz = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
        l2 = dx * dx + dy * dy + dz * dz
        base = SHAPE_WEIGHT * l2 * l2
        if sa or sb:
            q = [i + j for i, j in zip(self.Q[a], self.Q[b])]
            best = None
            for keep, drop in ((a, b), (b, a)):
                if self.status[drop] > self.status[keep] or self.status[drop] == CORNER:
                    continue
                p = self.pos[keep]
                cost = max(_quad(q, *p), 0.0)
                if self.has_uv:
                    for wk, wd in self._wedge_pairs(keep, drop):
                        if self.A[wk][18] + self.A[wd][18] > 0:
                            cost += max(_uv_cost(self.A[wk], self.A[wd], *p, *self.suv[wk]), 0.0)
                if best is None or cost < best[0]:
                    best = (cost, keep, p)
            return None if best is None else (best[0] + base, best[1], best[2])
        q = self._free_quadric(a, b)
        mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2)
        p = _minimise(q, *mid)
        if p is not None:
            dx, dy, dz = p[0] - mid[0], p[1] - mid[1], p[2] - mid[2]
            if dx * dx + dy * dy + dz * dz <= 4 * l2:
                return max(_quad(q, *p), 0.0) + base, a, p
        cost, _, p = min((max(_quad(q, *c), 0.0), i, c) for i, c in enumerate((mid, pa, pb)))
        return cost + base, a, p

    # -- legality -------------------------------------------------------
    def check(self, keep, drop, p):
        """Penalty factor >= 1 for the shape of the new faces, or None if the collapse is refused."""
        F = self.F
        apexes, link_k, link_d, moved = [], [], [], []
        opp_k = set()
        for v, other, link in ((keep, drop, link_k), (drop, keep, link_d)):
            for f in self.vf[v]:
                t = F[f]
                i = t.index(v)
                x, y = t[i - 2], t[i - 1]
                link.append(x)
                link.append(y)
                if x == other or y == other:
                    if v == drop:
                        apexes.append(y if x == other else x)
                    continue
                key = (x, y) if x < y else (y, x)
                if v == keep:
                    opp_k.add(key)
                elif key in opp_k:
                    return None                  # would duplicate a face
                moved.append((v, x, y))
        ap = set(apexes)
        if len(ap) != len(apexes):
            return None
        common = set(link_k) & set(link_d)
        if common != ap:                         # link condition
            return None
        fk, fd = self.fn[keep], self.fn[drop]
        if fk and fd:
            for x in apexes:
                if x in fk and x in fd:          # two feature lines would become one
                    return None
        if not moved:
            return None
        px, py, pz = p
        pos = self.pos
        worst = 1.0
        for v, x, y in moved:
            ov = pos[v]
            if ov == p:
                continue
            ax, ay, az = pos[x]
            bx, by, bz = pos[y]
            ex, ey, ez = bx - ax, by - ay, bz - az
            ux, uy, uz = ov[0] - ax, ov[1] - ay, ov[2] - az
            wx, wy, wz = px - ax, py - ay, pz - az
            ox, oy, oz = ey * uz - ez * uy, ez * ux - ex * uz, ex * uy - ey * ux
            nx, ny, nz = ey * wz - ez * wy, ez * wx - ex * wz, ex * wy - ey * wx
            no = math.sqrt(ox * ox + oy * oy + oz * oz)
            nn = math.sqrt(nx * nx + ny * ny + nz * nz)
            if not nn > 0 or ox * nx + oy * ny + oz * nz <= MIN_COS * no * nn:
                return None
            ee = ex * ex + ey * ey + ez * ez
            lo = math.sqrt(max(ee, ux * ux + uy * uy + uz * uz,
                               (ov[0] - bx) ** 2 + (ov[1] - by) ** 2 + (ov[2] - bz) ** 2))
            ln = math.sqrt(max(ee, wx * wx + wy * wy + wz * wz,
                               (px - bx) ** 2 + (py - by) ** 2 + (pz - bz) ** 2))
            ho, hn = no / lo, nn / ln
            if hn < self.min_height and hn < ho:
                return None
            aspect = hn / ln
            if aspect < MIN_ASPECT and aspect < 0.999 * ho / lo:
                worst = max(worst, min((MIN_ASPECT / aspect) ** 2, MAX_PENALTY))
        return worst

    # -- apply ----------------------------------------------------------
    def _uv_at(self, a, b, p):
        """UV and scaled UV of the surface point closest to p, on the faces around a and b."""
        best = None
        for f in self.vf[a] + [f for f in self.vf[b] if a not in self.F[f]]:
            t = self.F[f]
            r = _closest_bary(p, self.pos[t[0]], self.pos[t[1]], self.pos[t[2]])
            if best is None or r[0] < best[0]:
                best = (*r, f)
        _, x, y, z, f = best
        w0, w1, w2 = self.W[f]
        return [tuple(x * i + y * j + z * k for i, j, k in zip(src[w0], src[w1], src[w2]))
                for src in (self.uv, self.suv)]

    def collapse(self, keep, drop, p):
        both_free = not self.status[keep] and not self.status[drop]
        pairs = self._wedge_pairs(keep, drop)
        if self.has_uv:
            if both_free:
                uv, suv = self._uv_at(keep, drop, p)
                self.uv[self.vw[keep]], self.suv[self.vw[keep]] = uv, suv
            for wk, wd in pairs:
                self.A[wk] = tuple([i + j for i, j in zip(self.A[wk], self.A[wd])])
        to = {wd: wk for wk, wd in pairs}
        self.Q[keep] = tuple([i + j for i, j in zip(self.Q[keep], self.Q[drop])])
        self.pos[keep] = p
        dead = []
        for f in self.vf[drop]:
            t = self.F[f]
            if keep in t:
                dead.append(f)
                continue
            i = t.index(drop)
            t[i] = keep
            self.W[f][i] = to[self.W[f][i]]
            self.vf[keep].append(f)
        for f in dead:
            self.alive[f] = False
            for v in self.F[f]:
                if v != drop:
                    self.vf[v].remove(f)
        self.vf[drop] = []
        self.nfaces -= len(dead)
        if self.fn[drop]:                        # the line now runs keep - x
            for x in self.fn[drop]:
                self.fn[x].remove(drop)
                if x != keep:
                    self.fn[x].append(keep)
                    self.fn[keep].append(x)
            self.fn[drop] = []
        self.version[keep] += 1
        self.version[drop] += 1
        return dead

    def neighbours(self, v):
        return sorted({x for f in self.vf[v] for x in self.F[f] if x != v})

    def live_edges(self):
        return sorted({(min(t[i], t[i - 1]), max(t[i], t[i - 1]))
                       for f, t in enumerate(self.F) if self.alive[f] for i in range(3)})


def _reduce(m: _Mesh, target: int, guard: _Guard | None = None) -> int:
    """Collapse edges, cheapest first, until ``target`` faces or nothing is allowed any more."""
    done = 0
    todo = m.edges
    ver = m.version
    while m.nfaces > target:
        heap = []
        for a, b in todo:
            r = m.evaluate(a, b)
            if r is not None:
                heap.append((r[0], a, b, ver[a], ver[b], 1.0, r[1], r[2]))
        heapq.heapify(heap)
        before, retried = done, set()
        while heap and m.nfaces > target:
            cost, a, b, va, vb, paid, keep, p = heapq.heappop(heap)
            if ver[a] != va or ver[b] != vb:
                continue
            drop = b if keep == a else a
            factor = m.check(keep, drop, p)
            if factor is None:
                continue
            if factor > paid * 1.0001:           # badly shaped: try again at a higher price
                heapq.heappush(heap, (cost * factor / paid, a, b, va, vb, factor, keep, p))
                continue
            if guard is not None and not guard.allows(keep, drop, p):
                if (a, b, va, vb) not in retried:
                    retried.add((a, b, va, vb))
                    for r in m.alternatives(a, b):
                        heapq.heappush(heap, (r[0], a, b, va, vb, 1.0, r[1], r[2]))
                continue
            dead = m.collapse(keep, drop, p)
            if guard is not None:
                guard.update(keep, drop, dead)
            done += 1
            for x in m.neighbours(keep):
                i, j = (x, keep) if x < keep else (keep, x)
                r = m.evaluate(i, j)
                if r is not None:
                    heapq.heappush(heap, (r[0], i, j, ver[i], ver[j], 1.0, r[1], r[2]))
        if done == before:
            break
        todo = m.live_edges()                    # refused edges may have become possible
    return done


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def decimate(V, F, UV, MAT, target, flat_materials=(), *, min_height: float = 4e-5, guard: bool = True):
    """Reduce a cleaned triangle mesh to at most ``target`` faces (contract section 5a).

    V (n, 3), F (m, 3), UV (m, 3, 2) per face corner or None (NaN = face without UV),
    MAT (m,) with -1 for none.  ``flat_materials``: materials without an image; faces with
    material -1 always count as flat.  Only when the target cannot be reached with every UV seam
    held in place, a second pass over the original mesh ignores the seams inside them, and all
    their faces get UV (0, 0).  ``min_height``: smallest triangle height that a collapse may
    produce, relative to the bounding box diagonal (keep it above the weld epsilon).

    If the result has more pairs of intersecting faces than the input, the pass it came from is
    repeated with a guard against new ones.  That result replaces the first one if it has fewer
    such pairs and either reaches the target or has no more faces than the first one; a guarded
    pass never gives up UVs that the first one kept.  ``guard=False`` leaves out the count and
    the second run, for a trial where only the number of faces matters.

    Returns ``(V2, F2, UV2, MAT2, info)``; faces keep their order and their first corner.
    ``info``: faces_before, faces_after, collapses, limited (True if the target was not reached),
    released_uv_faces (faces of the result whose UVs the second pass gave up), guarded (None: no
    guard was needed, True: the guarded result was kept, False: it was not good enough),
    intersections_before, intersections_after (pairs, None if not counted).
    """
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    UV = None if UV is None else np.asarray(UV, dtype=np.float64)
    MAT = np.full(len(F), -1, dtype=np.int64) if MAT is None else np.asarray(MAT, dtype=np.int64)
    target, min_height, used = int(target), float(min_height), UV
    best = _decimate(V, F, UV, MAT, target, min_height)
    if best[4]["limited"] and UV is not None:
        flat_ids = np.array(sorted({int(k) for k in flat_materials} | {-1}), dtype=np.int64)
        flat = np.isin(MAT, flat_ids)
        if _has_inner_seam(F, UV, MAT, flat):
            released = UV.copy()
            released[flat] = 0.0
            second = _decimate(V, F, released, MAT, target, min_height)
            if len(second[1]) < len(best[1]):    # otherwise the UVs would be lost for nothing
                best, used = second, released
    if guard and best[4]["collapses"]:
        best = _without_new_cuts(V, F, used, MAT, target, min_height, best)
    if used is not UV:
        best[4]["released_uv_faces"] = int(np.isin(best[3], flat_ids).sum())
    return best


def _without_new_cuts(V, F, UV, MAT, target, min_height, first):
    """``first``, or the same pass with the guard if that has fewer intersections and is small enough."""
    info = first[4]
    after = info["intersections_after"] = len(intersect.intersecting_pairs(first[0], first[1]))
    if not after:
        return first
    before = info["intersections_before"] = len(intersect.intersecting_pairs(V, F))
    if after <= before:
        return first
    info["guarded"] = False
    second = _decimate(V, F, UV, MAT, target, min_height, guarded=True)
    if len(second[1]) > max(target, len(first[1])):
        return first
    left = len(intersect.intersecting_pairs(second[0], second[1]))
    if left >= after:
        return first
    second[4].update(guarded=True, intersections_before=before, intersections_after=left)
    return second


def _has_inner_seam(F, UV, MAT, flat) -> bool:
    """Is there a UV seam between two ``flat`` faces of the same material?"""
    order, start, _count, _lo, _hi, kind = _classify(F, UV, MAT, int(F.max()) + 1)[0]
    return bool(flat[order[start[kind == _UVSEAM]] // 3].any())


def _decimate(V, F, UV, MAT, target, min_height, guarded=False):
    """One pass that holds every feature line in place."""
    info = {"faces_before": int(len(F)), "faces_after": int(len(F)), "collapses": 0, "limited": False,
            "released_uv_faces": 0, "guarded": None, "intersections_before": None, "intersections_after": None}
    if len(F) <= target:
        return V.copy(), F.copy(), None if UV is None else UV.copy(), MAT.copy(), info

    used, inv = np.unique(F, return_inverse=True)
    Fu = np.asarray(inv).reshape(-1, 3).astype(np.int64)
    P = V[used]
    lo, hi = P.min(axis=0), P.max(axis=0)
    centre, diag = (lo + hi) / 2, float(np.linalg.norm(hi - lo))
    if not diag > 0:
        info["limited"] = True
        return V.copy(), F.copy(), None if UV is None else UV.copy(), MAT.copy(), info

    P0 = (P - centre) / diag
    m = _Mesh(P0, Fu, UV, MAT, min_height)
    info["collapses"] = _reduce(m, target, _Guard(m) if guarded else None)

    keep = np.nonzero(np.array(m.alive))[0]
    F2 = np.array([m.F[f] for f in keep.tolist()], dtype=np.int64)
    Pn = np.array(m.pos)
    still = (Pn == P0).all(axis=1)
    Vn = np.where(still[:, None], P, Pn * diag + centre)      # untouched vertices keep their exact bits
    left, inv = np.unique(F2, return_inverse=True)
    UV2 = None
    if UV is not None:
        UV2 = np.array(m.uv)[np.array([m.W[f] for f in keep.tolist()], dtype=np.int64)]
    info.update(faces_after=int(len(F2)), limited=bool(len(F2) > target))
    return Vn[left], np.asarray(inv).reshape(-1, 3).astype(np.int64), UV2, MAT[keep], info
