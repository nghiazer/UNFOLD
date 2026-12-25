"""Intersecting face pairs (contract section 5a): scripts/intersect.py.

Two faces intersect when a point lies strictly inside both.  ``reference`` decides that in exact
integer arithmetic with separating axes, which has nothing in common with the code under test.
"""
from __future__ import annotations

import numpy as np
import pytest

import intersect
from intersect import TOL, intersecting_pairs

A = [(0, 0, 0), (4, 0, 0), (0, 4, 0)]           # the lower face of most pairs below


def pairs(V, F):
    return [tuple(p) for p in intersecting_pairs(np.array(V, dtype=float), np.array(F)).tolist()]


def soup(*faces):
    """Separate faces without common vertices."""
    return np.array(faces, dtype=float).reshape(-1, 3), np.arange(3 * len(faces)).reshape(-1, 3)


def box(lo, hi):
    lo, hi = np.array(lo, dtype=float), np.array(hi, dtype=float)
    V = np.array([[(lo, hi)[i >> k & 1][k] for k in range(3)] for i in range(8)])
    Q = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return V, np.array([t for a, b, c, d in Q for t in ((a, b, c), (a, c, d))])


def join(*meshes):
    n = np.cumsum([0] + [len(V) for V, _ in meshes])
    return np.vstack([V for V, _ in meshes]), np.vstack([F + k for (_, F), k in zip(meshes, n)])


def sphere(subdivisions):
    import trimesh
    m = trimesh.creation.icosphere(subdivisions=subdivisions)
    return np.array(m.vertices), np.array(m.faces)


def rotation(seed):
    q, _ = np.linalg.qr(np.random.default_rng(seed).normal(size=(3, 3)))
    return q * np.sign(np.linalg.det(q))


# -- known pairs --------------------------------------------------------

@pytest.mark.parametrize("other, cut", [
    ([(1, 1, -1), (1, 1, 1), (2, 1, 1)], True),                 # straight through
    ([(1, 1, -1), (1, 3, 1), (3, 1, 1)], True),                 # one corner through
    ([(1, 1, 0), (1, 1, 1), (2, 1, 1)], False),                 # a corner rests on the face
    ([(1, 1, 0), (2, 1, 0), (1, 1, 1)], False),                 # an edge rests on the face
    ([(1, 0, -1), (1, 0, 1), (1, -3, 0)], False),               # an edge crosses the border at one point
    ([(5, 5, -1), (5, 5, 1), (6, 5, 1)], False),                # through the plane, beside the face
    ([(1, 1, 1), (2, 1, 1), (1, 2, 1)], False),                 # parallel
    ([(1, 1, 0), (2, 1, 0), (1, 2, 0)], True),                  # flush, inside
    ([(1, 1, 0), (1, 2, 0), (2, 1, 0)], True),                  # flush, facing the other way
    ([(3, 3, 0), (-1, 3, 0), (3, -1, 0)], True),                # flush, a star of David
    ([(4, 0, 0), (4, 4, 0), (0, 4, 0)], False),                 # flush, side by side
    ([(1, 0, 0), (3, -2, 0), (2, 0, 0)], False),                # flush, part of an edge in common
    ([(4, 0, 0), (6, 0, 0), (6, 2, 0)], False),                 # flush, a corner in common
    ([(5, 5, 0), (6, 5, 0), (5, 6, 0)], False),                 # flush, apart
])
def test_separate_faces(other, cut):
    assert pairs(*soup(A, other)) == ([(0, 1)] if cut else [])
    assert pairs(*soup(other, A)) == ([(0, 1)] if cut else [])


@pytest.mark.parametrize("p, q, cut", [
    ((2, 2, -1), (2, 2, 1), True),                              # cuts it from the shared corner on
    ((-2, -2, -1), (-2, -2, 1), False),                         # the same, leading away from it
    ((2, 2, 0), (2, 2, 1), False),                              # an edge lies in the face
    ((1, 1, 0), (2, 1, 0), True),                               # flush
    ((-1, 0, 0), (0, -1, 0), False),                            # flush, the other side of the corner
    ((4, -4, 0), (5, 0, 0), False),                             # flush, along a common line
])
def test_shared_vertex(p, q, cut):
    assert pairs([*A, p, q], [(0, 1, 2), (0, 3, 4)]) == ([(0, 1)] if cut else [])


@pytest.mark.parametrize("apex, cut", [
    ((1, 1, 0), True), ((9, 9, 0), True), ((1, -1, 0), False),  # folded flat, unfolded flat
    ((1, 1, 1), False), ((1, 1, 1e-3), False), ((1, 1, -1e-3), False),
])
def test_shared_edge(apex, cut):
    assert pairs([*A, apex], [(0, 1, 2), (1, 0, 3)]) == ([(0, 1)] if cut else [])


def test_same_three_vertices():
    assert pairs(A, [(0, 1, 2), (0, 2, 1)]) == [(0, 1)]


@pytest.mark.parametrize("k, cut", [(0.3, False), (3.0, True)])
def test_tolerance(k, cut):
    """Contact up to TOL, an intersection beyond it."""
    far = [(-50, -50, -50), (-50, -49, -50), (-49, -50, -50)], [(50, 50, 50), (50, 49, 50), (49, 50, 50)]
    d = k * TOL * 100 * np.sqrt(3)
    want = [(0, 1)] if cut else []
    assert pairs(*soup(A, [(1, 1, -d), (1, 1, 1), (2, 1, 1)], *far)) == want          # a corner dips in
    assert pairs(*soup(A, [(1, 1, -d), (2, 1, -d), (1, 1, 1)], *far)) == want          # sunk by d
    assert pairs(*soup(A, [(4 - d, 0, 0), (4 - d, 4, 0), (8, 0, 0)], *far)) == want    # overlap: a corner
    assert pairs(*soup(A, [(0, d, 0), (4, d, 0), (0, -4, 0)], *far)) == want           # overlap: a strip
    assert pairs(*soup(A, [(1, 1, d), (2, 1, d), (1, 2, d)], *far)) == ([] if cut else [(0, 1)])      # gap
    assert pairs(*soup(A, [(1, 1, -1), (1 + d, 1, 0), (1, 1, 1)], *far)) == want       # a needle


def test_needles():
    thin = [(1, 1, -3), (1.01, 1, 0), (1, 1, 3)]
    assert pairs(*soup(A, thin)) == [(0, 1)]
    assert pairs(*soup(A, [(x + 9, y, z) for x, y, z in thin])) == []
    assert pairs(*soup(A, [(1, 1, 0), (1, 1, 0), (2, 1, 1)], [(1, 1, -1), (1, 1, 0), (1, 1, 1)])) == []   # no area


def test_bodies():
    a = box((0, 0, 0), (2, 2, 2))
    assert pairs(*a) == []
    assert pairs(*join(a, box((3, 0, 0), (4, 1, 1)))) == []
    assert pairs(*join(a, box((2, 2, 0), (4, 4, 2)))) == []                 # edge against edge
    assert pairs(*join(a, box((.5, .5, .5), (1, 1, 1)))) == []              # inside, no contact
    # a box standing on another: only the two flush sides overlap, the walls just touch
    V, F = join(a, box((.5, .6, 2), (1, 1, 3)))
    found = pairs(V, F)
    assert found and all((V[F[i]][:, 2] == 2).all() for p in found for i in p)
    # sunk into it: walls against the top, nothing flush
    V, F = join(a, box((.5, .6, 1), (1, 1, 3)))
    found = pairs(V, F)
    assert found and all((V[F[i]][:, 2] == 2).all() and np.ptp(V[F[j]][:, 2]) == 2 for i, j in found)


def test_non_manifold_edge():
    fan = [(0, 0, 0), (0, 0, 1), (1, 0, 0), (0, 1, 0), (-1, -1, 0)]
    assert pairs(fan, [(0, 1, 2), (0, 1, 3), (0, 1, 4)]) == []
    assert pairs([*fan, (2, 0, .5)], [(0, 1, 2), (0, 1, 3), (0, 1, 4), (0, 1, 5)]) == [(0, 3)]


def test_large_flat_region():
    n = 40
    x, y = np.meshgrid(np.arange(n + 1.0), np.arange(n + 1.0), indexing="ij")
    a = np.arange((n + 1) ** 2).reshape(n + 1, n + 1)
    F = np.concatenate([np.stack(c, axis=-1).reshape(-1, 3) for c in
                        ((a[:-1, :-1], a[1:, :-1], a[1:, 1:]), (a[:-1, :-1], a[1:, 1:], a[:-1, 1:]))])
    V = np.stack([x.ravel(), y.ravel(), 0 * x.ravel()], axis=1)
    assert pairs(V @ rotation(1).T + 100, F) == []
    # a small face flush in the middle of it, and one big face under everything
    V2 = np.vstack([V, [(20.2, 20.1, 0), (20.4, 20.1, 0), (20.4, 20.2, 0), (-99, -99, 0), (199, -99, 0), (0, 199, 0)]])
    F2 = np.vstack([F, [np.arange(3) + len(V), np.arange(3) + len(V) + 3]])
    found = pairs(V2 @ rotation(1).T + 100, F2)
    assert len(found) == 1 + len(F) + 1 and sum(j == len(F) + 1 for _, j in found) == len(F) + 1


def test_empty_and_single():
    for V, F in ((np.zeros((0, 3)), np.zeros((0, 3), int)), (A, [(0, 1, 2)]), ([(1, 1, 1)] * 3, [(0, 1, 2)] * 2)):
        r = intersecting_pairs(V, F)
        assert r.shape == (0, 2) and r.dtype == np.int64


# -- random soups -------------------------------------------------------

def reference(V, F):
    """All pairs whose relative interiors meet: 0 is strictly inside the difference body X - Y."""
    i, j = np.triu_indices(len(F), 1)
    X, Y = V[F[i]], V[F[j]]
    ex, ey = np.roll(X, -1, axis=1) - X, np.roll(Y, -1, axis=1) - Y
    nx, ny = np.cross(ex[:, 0], ex[:, 1]), np.cross(ey[:, 0], ey[:, 1])
    axes = [nx, ny] + [np.cross(ex[:, a], ey[:, b]) for a in range(3) for b in range(3)]
    axes += [np.cross(n, e[:, a]) for n, e in ((nx, ex), (ny, ey)) for a in range(3)]
    meet = np.ones(len(i), dtype=bool)
    for n in axes:
        x, y = np.einsum("kcd,kd->kc", X, n), np.einsum("kcd,kd->kc", Y, n)
        lo, hi = x.min(axis=1) - y.max(axis=1), x.max(axis=1) - y.min(axis=1)
        meet &= ((lo < 0) & (hi > 0)) | ((lo == 0) & (hi == 0))
    return list(zip(i[meet].tolist(), j[meet].tolist()))


def random_soup(seed, nv, nf, size):
    """Faces between random grid points: many shared vertices, edges, planes and contacts."""
    rng = np.random.default_rng(seed)
    V = rng.integers(0, size, size=(nv, 3))
    F = rng.integers(0, nv, size=(4 * nf, 3))
    e = V[F]
    return V, F[np.abs(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])).sum(axis=1) > 0][:nf]


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("nv, nf, size", [(12, 60, 3), (40, 120, 5), (300, 150, 13)])
def test_against_reference(seed, nv, nf, size):
    V, F = random_soup(seed, nv, nf, size)
    want = reference(V, F)
    assert want and len(want) < len(F) * (len(F) - 1) // 2
    assert pairs(V, F) == want


@pytest.mark.parametrize("seed", range(4))
def test_small_faces_against_reference(seed):
    """Faces much smaller than the whole, so the box tree really has to select."""
    rng = np.random.default_rng(seed)
    V = (rng.random((500, 1, 3)) + 0.25 * rng.random((500, 3, 3))).reshape(-1, 3)
    F = np.arange(1500).reshape(-1, 3)
    want = reference(V, F)
    assert len(want) > 50 and pairs(V, F) == want


@pytest.mark.parametrize("scale, shift, turn", [(1, 0, 3), (1e-4, 0, None), (1e5, 1e6, 4), (0.37, -20, 5)])
def test_invariance(scale, shift, turn):
    for V, F in (random_soup(1, 40, 120, 5), join(box((0, 0, 0), (2, 2, 2)), box((.5, .6, 2), (1, 1, 3)))):
        W = (V @ (np.eye(3) if turn is None else rotation(turn)).T) * scale + shift
        assert pairs(W, F) == pairs(V, F) != []


def test_order_of_faces_and_corners():
    V, F = random_soup(2, 40, 120, 5)
    order = np.random.default_rng(0).permutation(len(F))
    again = pairs(V, np.roll(F[order], 1, axis=1)[:, ::-1])
    assert sorted(tuple(sorted((int(order[i]), int(order[j])))) for i, j in again) == pairs(V, F)
    r = intersecting_pairs(V, F)
    assert (r[:, 0] < r[:, 1]).all() and r.tolist() == sorted(r.tolist())
    assert r.tobytes() == intersecting_pairs(V, F).tobytes()


@pytest.fixture
def tested(monkeypatch):
    """Sizes of the batches of pairs that reach the full test."""
    sizes, real = [], intersect.faces_cut

    def counted(X, *a):
        sizes.append(len(X))
        return real(X, *a)
    monkeypatch.setattr(intersect, "faces_cut", counted)
    return sizes


def test_broad_phase_is_not_quadratic(tested):
    V, F = sphere(5)
    V, F = join((V, F), (V + [0.3, 0.2, 0.1], F))
    found = intersecting_pairs(V, F)
    assert len(found) > 100 and ((found[:, 0] < len(F) // 2) & (found[:, 1] >= len(F) // 2)).all()
    assert sum(tested) < 20 * len(F) and max(tested) <= intersect._SLICE


# -- slivers and fans ---------------------------------------------------

def tube(n, radius=0.05, height=3.0):
    """Closed cylinder without inner rings: 2n slivers around it and two fans of n faces."""
    t = 2 * np.pi * np.arange(n) / n
    ring = np.stack([radius * np.cos(t), radius * np.sin(t)], axis=1)
    V = np.vstack([np.c_[ring, np.zeros(n)], np.c_[ring, np.full(n, height)], [(0, 0, 0), (0, 0, height)]])
    a, b = np.arange(n), (np.arange(n) + 1) % n
    F = [(a, b, b + n), (a, b + n, a + n), (np.full(n, 2 * n), b, a), (np.full(n, 2 * n + 1), a + n, b + n)]
    return V, np.concatenate([np.stack(c, axis=1) for c in F])


def every_pair(V, F):
    """The full test on all pairs, without a search for candidates."""
    T = V[F]
    T = (T - T.min(axis=(0, 1))) / np.linalg.norm(np.ptp(T, axis=(0, 1)))
    i, j = np.triu_indices(len(F), 1)
    cut = intersect.faces_cut(T[i], F[i], T[j], F[j], TOL)
    return list(zip(i[cut].tolist(), j[cut].tolist()))


@pytest.mark.parametrize("turn", [None, 0, 1, 2])
def test_slivers_in_any_direction(turn):
    R = np.eye(3) if turn is None else rotation(turn)
    V, F = tube(120)
    assert pairs(V @ R.T, F) == every_pair(V @ R.T, F) == []
    crossing = V @ rotation(7).T + [0.02, 0.01, 0.1]          # a second tube through the first one
    W, G = join((V, F), (crossing, F))
    assert pairs(W @ R.T, G) == every_pair(W @ R.T, G) != []


@pytest.mark.parametrize("along", [(60, 0, 0), (60, 35, 20), (-25, 50, 40)])
@pytest.mark.parametrize("tight", [False, True])
def test_slivers_against_reference(monkeypatch, along, tight):
    """Long thin faces, nearly parallel, some with common vertices."""
    if tight:
        monkeypatch.setattr(intersect, "_TESTS", 0)
    rng = np.random.default_rng(5)
    V = rng.integers(0, 9, size=(160, 3))
    V[80:] += np.array(along)
    F = np.concatenate([rng.integers(0, 80, size=(150, 1)), rng.integers(80, 160, size=(150, 2))], axis=1)
    F = F[F[:, 1] != F[:, 2]]
    e = V[F]
    F = F[np.abs(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])).sum(axis=1) > 0]
    want = reference(V, F)
    assert len(want) > 100 and pairs(V, F) == want


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("nv, nf, size", [(12, 60, 3), (40, 120, 5), (300, 150, 13)])
def test_searches_for_hard_meshes_find_the_same(monkeypatch, seed, nv, nf, size):
    """The second walk and the arcs around a vertex, which ordinary meshes do not reach."""
    monkeypatch.setattr(intersect, "_TESTS", 0)
    monkeypatch.setattr(intersect, "_STAR", 1)
    V, F = random_soup(seed, nv, nf, size)
    assert pairs(V, F) == reference(V, F)


@pytest.mark.parametrize("turn", [0, 1])
def test_slivers_and_fans_are_not_quadratic(tested, turn):
    V, F = tube(1500)
    assert pairs(V @ rotation(turn).T, F) == []
    assert sum(tested) < 20 * len(F) and max(tested) <= intersect._SLICE


def test_flush_and_crossing_faces_in_a_fan():
    """Around a vertex with many faces: one that cuts through, one flush, and one just over the fan."""
    n = 200
    t = 2 * np.pi * np.arange(n) / n
    fan = np.vstack([np.stack([np.cos(t), np.sin(t), 0 * t], axis=1), [(0, 0, 0)]])
    F = np.stack([np.full(n, n), np.arange(n), (np.arange(n) + 1) % n], axis=1)
    c, s = np.cos(1.0), np.sin(1.0)
    for p, q, count in (((c, s, -1), (c, s, 1), 1), ((.5, .1, 0), (.5, .15, 0), None),
                        ((.5, .1, TOL), (.5, .15, TOL), None), ((.5, .1, 9 * TOL), (.5, .15, 9 * TOL), 0)):
        V2, F2 = np.vstack([fan, [p, q]]), np.vstack([F, [(n, n + 1, n + 2)]])
        found = pairs(V2, F2)
        assert found == every_pair(V2, F2) and all(j == n for _, j in found)
        assert len(found) == count if count is not None else len(found) > 1
