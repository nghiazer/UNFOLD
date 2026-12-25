"""Closest points between two meshes (contract section 5b)."""
from __future__ import annotations

import itertools

import numpy as np
import pytest

import bake


# --------------------------------------------------------------------------
# Closest points
# --------------------------------------------------------------------------

def distance(p, T) -> float:
    """Distance from a point to a triangle, one case after the other."""
    a, b, c = T
    out = min(float(np.linalg.norm(p - q)) for q in T)
    for q, r in ((a, b), (b, c), (c, a)):
        e = r - q
        if e @ e > 0 and 0 <= (p - q) @ e / (e @ e) <= 1:
            out = min(out, float(np.linalg.norm(p - q - (p - q) @ e / (e @ e) * e)))
    n = np.cross(b - a, c - a)
    if n @ n > 0:
        q = p - n * ((p - a) @ n) / (n @ n)
        if all(np.cross(y - x, q - x) @ n >= 0 for x, y in ((a, b), (b, c), (c, a))):
            out = min(out, float(np.linalg.norm(p - q)))
    return out


_distances: dict[str, np.ndarray] = {}


def reference(name, V, F, P, N, allowed):
    """(face, distance) per point by comparing it with every triangle."""
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
    tie, every = 1e-9 * np.linalg.norm(np.ptp(V[np.unique(F)], axis=0)), np.arange(len(F))
    if name not in _distances:
        _distances[name] = np.array([[distance(p, V[t]) for t in F] for p in P])
    out = []
    for i in range(len(P)):
        may = np.ones(len(F), bool) if allowed is None else allowed(np.full(len(F), i), every)
        ok = may if N is None else may & (n @ N[i] > 1e-6 * np.linalg.norm(N[i]))
        ok = ok if ok.any() else may
        if not ok.any():
            out.append((-1, 0.0))
            continue
        d = np.where(ok, _distances[name][i], np.inf)
        out.append((int(np.nonzero(d <= d.min() + tie)[0][0]), d.min()))
    return np.array([f for f, _ in out]), np.array([d for _, d in out])


def meshes():
    rng = np.random.default_rng(11)
    soup = rng.random((90, 3)), np.arange(90).reshape(-1, 3)
    flat = rng.random((60, 3)) * [1, 1, 1e-4], np.arange(60).reshape(-1, 3)
    F = rng.integers(0, 9, (40, 3))
    shared = rng.random((9, 3)) * 1e3 + 1e4, F[(F != np.roll(F, 1, 1)).all(1)]
    sizes = np.vstack([rng.random((3, 3)) * 50, rng.random((60, 3))]), np.arange(63).reshape(-1, 3)
    dead = np.vstack([soup[0], [[0.5, 0.5, 0.5]] * 3]), np.vstack([[90, 91, 92], soup[1], [0, 1, 1]])
    one = np.eye(3), np.array([[0, 1, 2]])
    return {"soup": soup, "flat": flat, "shared": shared, "sizes": sizes, "dead": dead, "one": one}


@pytest.mark.parametrize("cells, pairs", [(None, None), ((1, 2), 7)])
@pytest.mark.parametrize("name", list(meshes()))
def test_closest_against_brute_force(monkeypatch, name, cells, pairs):
    if cells:                                       # the way of searching must not show in the result
        monkeypatch.setattr(bake, "CELLS", cells)
        monkeypatch.setattr(bake, "PAIRS", pairs)
    V, F = meshes()[name]
    rng = np.random.default_rng(12)
    span = np.ptp(V[np.unique(F)], axis=0)
    P = V[F[rng.integers(0, len(F), 40)]].mean(1) + (rng.random((40, 3)) - 0.5) * span * np.repeat([0, 0.01, 0.4, 3], 10)[:, None]
    line = P[0] + np.linspace(0, 0.01, 70)[:, None] * span                      # points that are searched together
    P = np.vstack([P, line, V[F[:4, 0]], (V[F[:4, 0]] + V[F[:4, 1]]) / 2])      # corners and edges: ties
    N = rng.normal(size=P.shape)
    N[40:110] = N[40]
    for normals, allowed in itertools.product((None, N), (None, lambda i, f: (i + f) % 3 == 0, lambda i, f: f == 1)):
        face, bary = bake.closest(V, F, P, normals, allowed)
        want, d = reference(name, V, F, P, normals, allowed)
        assert (face == want).all()
        some = face >= 0
        assert (bary >= 0).all() and np.abs(bary[some].sum(1) - 1).max(initial=0) < 1e-12 and not bary[~some].any()
        at = np.einsum("nk,nkx->nx", bary[some], V[F[face[some]]])
        assert np.abs(np.linalg.norm(P[some] - at, axis=1) - d[some]).max(initial=0) < 1e-9 * np.linalg.norm(span)


def test_closest_looks_the_same_way():
    """Two sheets back to back, 0.01 apart: each side sees its own, also from the far side of the other one."""
    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 0.01], [1, 0, 0.01], [0, 1, 0.01]], float)
    F = np.array([[0, 2, 1], [3, 4, 5]])
    P = np.array([[0.2, 0.2, z] for z in (-0.02, 0.004, 0.03)])
    assert bake.closest(V, F, P, [[0, 0, 1]] * 3)[0].tolist() == [1, 1, 1]
    assert bake.closest(V, F, P, [[0, 0, -2]] * 3)[0].tolist() == [0, 0, 0]
    assert bake.closest(V, F, P, [[1, 0, 0]] * 3)[0].tolist() == [0, 0, 1], "no side fits: the closest one"
    assert bake.closest(V, F, P, None)[0].tolist() == [0, 0, 1]


def test_closest_without_points():
    face, bary = bake.closest(np.eye(3), [[0, 1, 2]], np.empty((0, 3)), np.empty((0, 3)))
    assert face.shape == (0,) and bary.shape == (0, 3)
