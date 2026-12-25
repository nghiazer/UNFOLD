"""Built-in decimation (contract section 5a): scripts/decimate.py and /prep --decimate.

Small synthetic meshes only.  ``field`` UVs are a known function of the position, so the UV
at any point of the reduced surface can be compared with the true value.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pytest

import common
import decimate as decimate_module
import intersect
import mesh_prep
from conftest import finned_cube, open_box, sha
from decimate import UV_SEAM_TOL, decimate
from intersect import intersecting_pairs


# -- meshes -------------------------------------------------------------

def ico(subdivisions=3):
    import trimesh
    m = trimesh.creation.icosphere(subdivisions=subdivisions)
    return np.array(m.vertices), np.array(m.faces)


def torus():
    import trimesh
    m = trimesh.creation.torus(major_radius=1.0, minor_radius=0.4, major_sections=32, minor_sections=16)
    return np.array(m.vertices), np.array(m.faces)


def grid(nx=16, ny=16, height=lambda x, y: 0 * x):
    """Square sheet [0, 1]^2 facing +z."""
    x, y = np.meshgrid(np.linspace(0, 1, nx + 1), np.linspace(0, 1, ny + 1), indexing="ij")
    V = np.stack([x.ravel(), y.ravel(), height(x, y).ravel()], axis=1)
    F = []
    for i in range(nx):
        for j in range(ny):
            a, b = i * (ny + 1) + j, (i + 1) * (ny + 1) + j
            F += [(a, b, b + 1), (a, b + 1, a + 1)]
    return V, np.array(F)


def cylinder(n=24, rings=12):
    """Closed cylinder r=1, h=2 with ``rings`` rows of quads.  Returns V, F, UV, MAT.

    Side: u = angle / 2pi, v = z / 4, with a UV seam at angle 0; caps: u = 2 + x, v = y (their
    own charts).  Material 1 above z = 1 (top cap included), 0 below.
    """
    ang = 2 * np.pi * np.arange(n) / n
    V = [(math.cos(t), math.sin(t), 2.0 * r / rings) for r in range(rings + 1) for t in ang]
    V += [(0.0, 0.0, 0.0), (0.0, 0.0, 2.0)]
    F, UV, MAT = [], [], []
    for r in range(rings):
        for k in range(n):
            q = [(r * n + k, k, r), (r * n + (k + 1) % n, k + 1, r),
                 ((r + 1) * n + (k + 1) % n, k + 1, r + 1), ((r + 1) * n + k, k, r + 1)]
            for tri in ((0, 1, 2), (0, 2, 3)):
                F.append([q[i][0] for i in tri])
                UV.append([(q[i][1] / n, 0.5 * q[i][2] / rings) for i in tri])
                MAT.append(int(r >= rings // 2))
    top, c0 = rings * n, (rings + 1) * n
    for k in range(n):
        for tri, mat in (((c0, (k + 1) % n, k), 0), ((c0 + 1, top + k, top + (k + 1) % n), 1)):
            F.append(list(tri))
            UV.append([(2 + V[i][0], V[i][1]) for i in tri])
            MAT.append(mat)
    return np.array(V), np.array(F), np.array(UV), np.array(MAT)


def patchwork(n=24, rings=12):
    """The cylinder, with every face of the lower half (material 0) on a UV chart of its own."""
    V, F, UV, MAT = cylinder(n, rings)
    UV = UV.copy()
    low = np.nonzero(MAT == 0)[0]
    UV[low] += 10.0 + np.stack([low % 7, low // 7], axis=1)[:, None, :]
    return V, F, UV, MAT


def obj_text(V, F, UV=None, MAT=None) -> str:
    lines = [f"v {x!r} {y!r} {z!r}" for x, y, z in V.tolist()]
    if UV is not None:
        lines += [f"vt {u!r} {v!r}" for u, v in UV.reshape(-1, 2).tolist()]
    last = None
    for f, t in enumerate(F.tolist()):
        if MAT is not None and MAT[f] != last:
            last = MAT[f]
            lines.append(f"usemtl mat{last}")
        lines.append("f " + " ".join(f"{v + 1}/{3 * f + i + 1}" if UV is not None else str(v + 1)
                                     for i, v in enumerate(t)))
    return "\n".join(lines) + "\n"


# -- measurements -------------------------------------------------------

def edge_faces(F) -> dict:
    out: dict = {}
    for f, t in enumerate(np.asarray(F).tolist()):
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            out.setdefault((min(a, b), max(a, b)), []).append(f)
    return out


def euler(F) -> int:
    return len(np.unique(F)) - len(edge_faces(F)) + len(F)


def bodies(F) -> int:
    parent = list(range(int(np.max(F)) + 1))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b, c in np.asarray(F).tolist():
        parent[find(a)] = find(b)
        parent[find(b)] = find(c)
    return len({find(int(v)) for v in np.unique(F)})


def volume(V, F) -> float:
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def area(V, F):
    return np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 2


def assert_valid(V, F):
    """No unused vertex, no degenerate and no duplicate face."""
    assert len(np.unique(F)) == len(V)
    assert (area(V, F) > 0).all()
    assert len(np.unique(np.sort(F, axis=1), axis=0)) == len(F)


def closed(F) -> bool:
    directed = [(t[i], t[(i + 1) % 3]) for t in np.asarray(F).tolist() for i in range(3)]
    return len(set(directed)) == len(directed) and all((b, a) in set(directed) for a, b in directed)


def samples(V, F, UV, n=7):
    """(face, point, uv) at a regular set of inner barycentric points of every face."""
    w = np.array([(i, j, n - i - j) for i in range(1, n) for j in range(1, n - i)]) / n
    face = np.repeat(np.arange(len(F)), len(w))
    return face, np.einsum("kc,fcd->fkd", w, V[F]).reshape(-1, 3), np.einsum("kc,fcd->fkd", w, UV).reshape(-1, 2)


# -- decimate() ---------------------------------------------------------

@pytest.mark.parametrize("target", [600, 200, 50, 4])
def test_closed_target_and_topology(target):
    V, F = ico()
    V2, F2, UV2, MAT2, info = decimate(V, F, None, None, target)
    assert len(F2) <= target and len(F2) >= target - 1
    assert not info["limited"] and info["faces_after"] == len(F2) and info["faces_before"] == len(F)
    assert UV2 is None and (MAT2 == -1).all() and len(MAT2) == len(F2)
    assert_valid(V2, F2)
    assert closed(F2) and euler(F2) == 2
    if target >= 200:
        assert volume(V2, F2) == pytest.approx(volume(V, F), rel=0.05)


def test_genus_kept():
    V, F = torus()
    V2, F2, *_ = decimate(V, F, None, None, 120)
    assert len(F2) <= 120 and closed(F2) and euler(F2) == 0
    assert_valid(V2, F2)


def test_noop_below_target():
    V, F, UV, MAT = cylinder(8, 2)
    V2, F2, UV2, MAT2, info = decimate(V, F, UV, MAT, len(F))
    assert all(np.array_equal(x, y) for x, y in ((V, V2), (F, F2), (UV, UV2), (MAT, MAT2)))
    assert info["collapses"] == 0 and not info["limited"]


def test_all_bodies_survive():
    """The small ones are cheaper than anything on the big one, and still must not vanish."""
    V, F = ico(2)
    parts = [(V * s + [x, 0, 0], F + k * len(V)) for k, (s, x) in enumerate(((1, 0), (0.02, 2), (0.001, 3)))]
    V3, F3 = np.vstack([p[0] for p in parts]), np.vstack([p[1] for p in parts])
    V2, F2, _, _, info = decimate(V3, F3, None, None, 60)
    assert len(F2) <= 60 and bodies(F2) == 3 and closed(F2) and euler(F2) == 6
    # asking for the impossible leaves three tetrahedra
    V2, F2, _, _, info = decimate(V3, F3, None, None, 4)
    assert info["limited"] and len(F2) == 12 and bodies(F2) == 3 and euler(F2) == 6


def test_open_border_keeps_shape():
    V, F = grid(height=lambda x, y: 0.1 * np.sin(3 * x) * np.sin(3 * y) * x * (1 - x) * y * (1 - y))
    V2, F2, *_ = decimate(V, F, None, None, 60)
    assert len(F2) <= 60 and euler(F2) == 1
    border = np.unique([e for e, f in edge_faces(F2).items() if len(f) == 1])
    B = V2[border]
    on_side = np.isclose(B[:, :2], 0, atol=1e-12) | np.isclose(B[:, :2], 1, atol=1e-12)
    assert on_side.any(axis=1).all() and np.allclose(B[:, 2], 0)
    assert {(0, 0), (0, 1), (1, 0), (1, 1)} <= {tuple(p) for p in np.round(B[:, :2], 9).tolist()}
    cr = np.cross(V2[F2[:, 1]] - V2[F2[:, 0]], V2[F2[:, 2]] - V2[F2[:, 0]])
    assert (cr[:, 2] > 0).all() and cr[:, 2].sum() / 2 == pytest.approx(1.0)      # covers the square once


def test_holes_do_not_close():
    V, F = grid(12, 12)
    c = V[F].mean(axis=1)
    F = F[~((np.abs(c[:, 0] - 0.5) < 0.09) & (np.abs(c[:, 1] - 0.5) < 0.09))]
    _, F2, _, _, info = decimate(V, F, None, None, 4)
    assert euler(F2) == euler(F) == 0 and info["limited"]


def test_seam_and_material_boundary_stay():
    V, F, UV, MAT = cylinder()
    V2, F2, UV2, MAT2, info = decimate(V, F, UV, MAT, 150)
    assert len(F2) <= 150 and closed(F2) and euler(F2) == 2
    # material: still split exactly at z = 1, and the parts keep their size
    zmin, zmax = V2[F2][:, :, 2].min(axis=1), V2[F2][:, :, 2].max(axis=1)
    assert (zmin[MAT2 == 1] >= 1 - 1e-9).all() and (zmax[MAT2 == 0] <= 1 + 1e-9).all()
    for m in (0, 1):
        assert area(V2, F2)[MAT2 == m].sum() == pytest.approx(area(V, F)[MAT == m].sum(), rel=0.05)
    # UV seams: only the edge line at angle 0 and the two rims, all three complete
    at = {(v, f): UV2[f][F2[f].tolist().index(v)] for f in range(len(F2)) for v in F2[f].tolist()}
    line, rims = 0.0, {0.0: 0, 2.0: 0}
    for (a, b), (f, g) in edge_faces(F2).items():
        if max(np.abs(at[a, f] - at[a, g]).max(), np.abs(at[b, f] - at[b, g]).max()) <= UV_SEAM_TOL:
            continue
        p, q = V2[a], V2[b]
        if p[2] == q[2] and p[2] in rims:
            rims[p[2]] += 1
            assert np.allclose([np.hypot(*p[:2]), np.hypot(*q[:2])], 1)
        else:
            assert np.allclose([p[:2], q[:2]], [[1, 0], [1, 0]], atol=1e-12)
            line += abs(p[2] - q[2])
    assert line == pytest.approx(2.0) and min(rims.values()) >= 3


def test_uv_lands_in_the_same_place():
    V, F, UV, MAT = cylinder(48, 12)
    V2, F2, UV2, _, _ = decimate(V, F, UV, MAT, 300)
    assert len(F2) <= 300
    face, P, uv = samples(V2, F2, UV2)
    cap = UV2[face].mean(axis=1)[:, 0] > 1.0 - 1e-9
    assert cap.any() and (~cap).any()
    assert np.abs(uv[cap] - np.stack([2 + P[cap, 0], P[cap, 1]], axis=1)).max() < 1e-6      # affine: exact
    P, uv = P[~cap], uv[~cap]
    du = uv[:, 0] - np.arctan2(P[:, 1], P[:, 0]) / (2 * np.pi)
    turns = np.round(du)
    assert set(np.unique(turns)) <= {0.0, 1.0}
    assert (uv[:, 0] > -1e-9).all() and (uv[:, 0] < 1 + 1e-9).all()       # never averaged across the seam
    assert np.abs(du - turns).max() < 0.01                                # 1 % of the way round
    assert np.abs(uv[:, 1] - P[:, 2] / 4).max() < 0.005


def test_uv_distortion_is_respected():
    """On a flat sheet every collapse is free for the shape, but not for a curved UV map."""
    V, F = grid()

    def true_uv(p):
        return np.stack([p[..., 0] ** 2, p[..., 1] + 0.2 * np.sin(4 * p[..., 0])], axis=-1)
    V2, F2, UV2, _, _ = decimate(V, F, true_uv(V[F]), None, 80)
    _, P, uv = samples(V2, F2, UV2)
    assert len(F2) <= 80
    assert np.abs(uv - true_uv(P)).max() < 0.06


def test_faces_without_uv():
    V, F, UV, MAT = cylinder()
    UV = UV.copy()
    UV[MAT == 1] = np.nan
    V2, F2, UV2, MAT2, _ = decimate(V, F, UV, MAT, 150)
    nan = np.isnan(UV2)
    assert len(F2) <= 150 and (nan.all(axis=(1, 2)) == (MAT2 == 1)).all() and not nan[MAT2 == 0].any()


@pytest.mark.parametrize("tiling", [1.0, 500.0])
def test_scale_independent(tiling):
    """Units of the model and of the texture do not change which edges go."""
    V, F, UV, MAT = cylinder()
    a = decimate(V, F, UV, MAT, 200)
    b = decimate(V * 1024.0, F, UV * tiling, MAT, 200)
    assert len(a[1]) <= 200 and len(b[1]) <= 200
    if tiling == 1.0:
        assert np.array_equal(a[1], b[1]) and np.allclose(a[0] * 1024, b[0], rtol=0, atol=1e-6)
    assert volume(b[0], b[1]) / 1024 ** 3 == pytest.approx(volume(a[0], a[1]), rel=0.02)


def test_non_manifold_not_worse():
    """A wall standing on a sheet: their common line has 3 faces per edge."""
    V, F = grid(10, 10)
    W = V[:, [2, 1, 0]] + [0.5, 0, 0]                                     # x = 0.5 plane, z = 0..1
    allv, inv = np.unique(np.round(np.vstack([V, W]), 9), axis=0, return_inverse=True)
    F = np.asarray(inv).reshape(-1)[np.vstack([F, F + len(V)])]

    def bad(V, F):
        e = [k for k, f in edge_faces(F).items() if len(f) >= 3]
        return len(e), max(len(edge_faces(F)[k]) for k in e), sum(np.linalg.norm(V[a] - V[b]) for a, b in e)
    n, most, length = bad(allv, F)
    assert (n, most) == (10, 3)
    V2, F2, _, _, info = decimate(allv, F, None, None, 40)
    n2, most2, length2 = bad(V2, F2)
    assert len(F2) <= 40 and n2 <= n and most2 <= most and length2 == pytest.approx(length)
    assert_valid(V2, F2)


@pytest.mark.parametrize("mesh", [finned_cube, open_box])
def test_small_defective_meshes(mesh):
    V, F = mesh()
    before = [len(f) for f in edge_faces(F).values()]
    V2, F2, _, _, info = decimate(V, F, None, None, 4)
    after = [len(f) for f in edge_faces(F2).values()]
    assert len(F2) >= 1 and euler(F2) == euler(F)
    assert sum(k >= 3 for k in after) <= sum(k >= 3 for k in before) and max(after) <= max(before)
    assert info["limited"] == (len(F2) > 4)


def test_deterministic():
    args = cylinder()
    a, b = decimate(*args, 100), decimate(*args, 100)
    assert all(x.tobytes() == y.tobytes() for x, y in zip(a[:4], b[:4])) and a[4] == b[4]


# -- guard against new self-intersections --------------------------------

def thin_shell(gap=0.03):
    """A hollow ball whose wall is ``gap`` thick: once the faces are large, they cut through it."""
    V, F = ico(3)
    return np.vstack([V, V * (1 - gap)]), np.vstack([F, F[:, ::-1] + len(V)])


def double_patchwork():
    """A patchwork cylinder with a slightly smaller one inside, facing inwards."""
    V, F, UV, MAT = patchwork()
    W = (V - [0, 0, 1]) * [0.97, 0.97, 0.97] + [0, 0, 1]
    return (np.vstack([V, W]), np.vstack([F, F[:, ::-1] + len(V)]), np.vstack([UV, UV[:, ::-1]]),
            np.concatenate([MAT, MAT]))


def one_pass(V, F, UV, MAT, target, guarded=False):
    MAT = np.full(len(F), -1) if MAT is None else MAT
    return decimate_module._decimate(V, F, UV, MAT, target, 4e-5, guarded=guarded)


def same_arrays(a, b):
    return all(x is y is None or x.tobytes() == y.tobytes() for x, y in zip(a[:4], b[:4]))


def cuts(r):
    return len(intersecting_pairs(r[0], r[1]))


@pytest.mark.parametrize("gap, target", [(0.03, 210), (0.01, 1200)])
def test_guard_keeps_walls_apart(gap, target):
    V, F = thin_shell(gap)
    assert len(intersecting_pairs(V, F)) == 0
    plain = one_pass(V, F, None, None, target)
    assert cuts(plain) > 50                                   # what happens without the guard
    r = decimate(V, F, None, None, target)
    assert cuts(r) == 0 and target - 2 <= len(r[1]) <= target
    assert_valid(r[0], r[1])
    assert closed(r[1]) and euler(r[1]) == 4 and bodies(r[1]) == 2
    info = r[4]
    assert info["guarded"] is True and not info["limited"] and info["faces_after"] == len(r[1])
    assert (info["intersections_before"], info["intersections_after"]) == (0, 0)
    again = decimate(V, F, None, None, target)
    assert same_arrays(r, again) and info == again[4]


def test_guard_only_when_needed(monkeypatch):
    def fail(*_a):
        raise AssertionError("no guard without new intersections")
    monkeypatch.setattr(decimate_module, "_Guard", fail)
    V, F = thin_shell()
    a, b = ico(2), ico(2)                                     # two balls that cut each other already
    crossing = np.vstack([a[0], b[0] + [1.0, 0.2, 0.1]]), np.vstack([a[1], b[1] + len(a[0])])
    for V, F, UV, MAT, target in ((V, F, None, None, 1000), (*cylinder(), 150), (*crossing, None, None, 200)):
        r = decimate(V, F, UV, MAT, target)
        assert same_arrays(r, one_pass(V, F, UV, MAT, target)) and r[4]["guarded"] is None
    assert 0 < r[4]["intersections_after"] <= r[4]["intersections_before"]


def test_guard_can_be_left_out(monkeypatch):
    def fail(*_a):
        raise AssertionError("no count without the guard")
    V, F = thin_shell()
    monkeypatch.setattr(decimate_module, "_Guard", fail)
    monkeypatch.setattr(intersect, "intersecting_pairs", fail)
    r = decimate(V, F, None, None, 210, guard=False)
    assert same_arrays(r, one_pass(V, F, None, None, 210)) and len(r[1]) <= 210
    assert [r[4][k] for k in ("guarded", "intersections_before", "intersections_after")] == [None] * 3


def test_guard_tolerates_what_was_there():
    """A ball stuck through the wall of the shell: its cuts stay, no others come."""
    V, F = thin_shell()
    B, G = ico(2)
    V, F = np.vstack([V, B * 0.3 + [0.9, 0.2, 0.1]]), np.vstack([F, G + len(V)])
    before = len(intersecting_pairs(V, F))
    r = decimate(V, F, None, None, 260)
    assert before > 0 and cuts(one_pass(V, F, None, None, 260)) > before
    assert r[4]["guarded"] is True and len(r[1]) <= 260 and 0 < cuts(r) <= before
    assert bodies(r[1]) == 3


@pytest.mark.parametrize("extra", [0, 1, "tubes"])
def test_guard_answers_match_a_full_test(monkeypatch, extra):
    """Every answer during a whole reduction, against all faces instead of the ones found nearby."""
    V, F = grid(6, 6, height=lambda x, y: 0.15 * np.sin(7 * x) * np.cos(5 * y))
    V, F = np.vstack([V, V + [0, 0, 0.02]]), np.vstack([F, F + len(V)])
    target = 30
    if extra == "tubes":                                      # long slivers, and fans that count as large
        monkeypatch.setattr(intersect, "_STAR", 8)
        V, F, *_ = cylinder(24, 1)
        V = V * [0.05, 0.05, 1.5] @ np.linalg.qr(np.random.default_rng(0).normal(size=(3, 3)))[0]
        V, F, target = np.vstack([V, V * 0.98]), np.vstack([F, F[:, ::-1] + len(V)]), 40
    elif extra:                                               # something that cuts both sheets
        V, F = np.vstack([V, [(.2, .3, -1), (.8, .4, 1), (.3, .8, 1)]]), np.vstack([F, [np.arange(3) + len(V)]])
    seen = []

    class Checked(decimate_module._Guard):
        def allows(self, keep, drop, p):
            answer = super().allows(keep, drop, p)
            m = self.m
            assert np.array_equal(self.P[self.F[m.alive]], np.array(m.pos)[np.array(m.F)[m.alive]])
            left = np.array([f for f, t in enumerate(m.F) if m.alive[f] and not (keep in t and drop in t)])
            i, j = (left[k] for k in np.triu_indices(len(left), 1))
            star = np.isin(self.F, [keep, drop]).any(axis=1)      # nothing changes between the others
            i, j = i[star[i] | star[j]], j[star[i] | star[j]]
            Q, G = self.P.copy(), np.where(self.F == drop, keep, self.F)
            Q[keep] = p
            old = intersect.faces_cut(self.P[self.F[i]], self.F[i], self.P[self.F[j]], self.F[j], intersect.TOL)
            new = intersect.faces_cut(Q[G[i]], G[i], Q[G[j]], G[j], intersect.TOL)
            assert answer == (not (new & ~old).any())
            seen.append(answer)
            return answer
    monkeypatch.setattr(decimate_module, "_Guard", Checked)
    r = one_pass(V, F, None, None, target, guarded=True)
    assert seen.count(False) > 20 and seen.count(True) == r[4]["collapses"] > 40
    assert cuts(r) <= len(intersecting_pairs(V, F))


def test_guard_never_costs_the_target(monkeypatch):
    """If the guard stops too early, the first result stays, with its UVs."""
    V, F, UV, MAT = double_patchwork()
    MAT = np.zeros_like(MAT)
    UV = np.concatenate([V[F][:, :, :2]])                     # one chart per body: nothing blocks
    monkeypatch.setattr(decimate_module._Guard, "allows", lambda *_a: False)
    r = decimate(V, F, UV, MAT, 60, [0])
    assert r[4]["guarded"] is False and r[4]["released_uv_faces"] == 0 and len(r[1]) <= 60
    assert same_arrays(r, one_pass(V, F, UV, MAT, 60))
    assert r[4]["intersections_after"] == cuts(r) > r[4]["intersections_before"]


@pytest.mark.parametrize("gap, kept", [(0.03, True), (0.1, False)])
def test_guard_when_both_passes_miss_the_target(gap, kept):
    """Two closed bodies cannot go below 8 faces: the guarded result must not have more than the first."""
    V, F = ico(1)
    V, F = np.vstack([V, V * (1 - gap)]), np.vstack([F, F[:, ::-1] + len(V)])
    first, guarded = one_pass(V, F, None, None, 4), one_pass(V, F, None, None, 4, guarded=True)
    assert len(first[1]) == 8 and cuts(first) > 0 == cuts(guarded)
    assert (len(guarded[1]) <= 8) == kept
    r = decimate(V, F, None, None, 4)
    assert same_arrays(r, guarded if kept else first)
    assert r[4]["guarded"] is kept and r[4]["limited"] and r[4]["intersections_after"] == cuts(r)


def test_guard_after_flat_pass():
    """The guarded run repeats the pass that was kept: here the one that gave up the seams."""
    V, F, UV, MAT = double_patchwork()
    target = 150
    released = np.where((MAT == 0)[:, None, None], 0.0, UV)
    assert one_pass(V, F, UV, MAT, target)[4]["limited"]
    assert cuts(one_pass(V, F, released, MAT, target)) > len(intersecting_pairs(V, F))
    V2, F2, UV2, MAT2, info = r = decimate(V, F, UV, MAT, target, [0])
    assert info["guarded"] is True and len(F2) <= target and cuts(r) == 0
    assert info["released_uv_faces"] == (MAT2 == 0).sum() > 0
    assert (UV2[MAT2 == 0] == 0).all() and (UV2[MAT2 == 1] != 0).any()


# -- mesh_prep ----------------------------------------------------------

@pytest.fixture
def no_blender(monkeypatch):
    def fail(*_a, **_k):
        raise AssertionError("the built-in decimator must not look for Blender")
    monkeypatch.setattr(mesh_prep, "find_blender", fail)


_n = iter(range(1, 1000))


@pytest.fixture
def cyl(new_project, tmp_path):
    def build(*mesh):
        src = tmp_path / "model.obj"
        src.write_text(obj_text(*(mesh or cylinder())), encoding="utf-8")
        return new_project(f"deci{next(_n)}", src, 40.0)
    return build


def test_prep_builtin(cyl, no_blender):
    p = cyl()
    res = p.run("mesh_prep", decimate=150)
    d = res["summary"]["decimation"]
    assert d.items() >= {"method": "builtin", "target": 150, "faces_before": 624, "faces_after": res["summary"]["faces"],
                 "applied": True, "released_uv_faces": 0, "blender": None, "blender_version": None}.items()
    assert d["faces_after"] <= 150
    assert res["summary"]["watertight"] and res["summary"]["euler"] == 2
    codes = {w["code"] for w in res["warnings"]}
    assert not codes & {"UV_DROPPED", "UV_RELEASED", "DECIMATE_LIMITED", "DECIMATE_SKIPPED"}
    assert "work/uv_source.json" in res["files"]
    src = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    assert src["mesh_hash"] == common.file_hash(p.paths.normalized)
    assert [f["face"] for f in src["faces"]] == list(range(d["faces_after"]))
    V, F = common.load_normalized(p.paths)
    names = [m["name"] for m in src["materials"]]
    for f in src["faces"]:
        z = V[F[f["face"]]][:, 2]
        assert (z >= 1 - 1e-9).all() if names[f["material"]] == "mat1" else (z <= 1 + 1e-9).all()
    assert sha(p.input_file) == p.input_hash
    # a rerun gives the same bytes
    first = [x.read_bytes() for x in (p.paths.normalized, p.paths.uv_source, p.paths.mesh_report)]
    p.run("mesh_prep", decimate=150)
    assert first == [x.read_bytes() for x in (p.paths.normalized, p.paths.uv_source, p.paths.mesh_report)]


def test_prep_limited_and_skipped(cyl, no_blender):
    p = cyl(*torus())        # a torus cannot get down to 4 faces
    res = p.run("mesh_prep", decimate=4)
    w = [w for w in res["warnings"] if w["code"] == "DECIMATE_LIMITED"]
    assert len(w) == 1 and w[0]["target"] == 4 and w[0]["faces"] == res["summary"]["faces"] > 4
    res = p.run("mesh_prep", decimate=5000)
    d = res["summary"]["decimation"]
    assert d["method"] == "builtin" and not d["applied"] and d["faces_after"] == len(torus()[1])
    assert "DECIMATE_SKIPPED" in {w["code"] for w in res["warnings"]}


def test_open_sheet_keeps_its_printed_side(cyl, no_blender):
    """The outside of an open sheet is a guess; the coarser sheet must not be guessed the other way."""
    p = cyl(*grid(10, 10, height=lambda x, y: 0.3 * np.sin(2 * np.pi * x) + 0.01 * np.sin(np.pi * x)))
    signs = []
    for kw in ({}, {"decimate": 20}):
        res = p.run("mesh_prep", **kw)
        V, F = common.load_normalized(p.paths)
        z = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])[:, 2]
        assert (z > 0).all() or (z < 0).all()
        signs.append(z[0] > 0)
    assert res["summary"]["decimation"]["applied"] and signs[0] == signs[1]


def test_decimator_choice(cyl, monkeypatch, tmp_path):
    p = cyl()
    seen = []

    def fake_find(explicit=None):
        seen.append(explicit)
        return tmp_path / "blender"

    def fake_blender(V, F, target, exe):
        V2, F2, *_ = decimate(V, F, None, None, target)
        return V2, F2, {"blender": str(exe), "blender_version": "0"}
    monkeypatch.setattr(mesh_prep, "find_blender", fake_find)
    monkeypatch.setattr(mesh_prep, "_blender_decimate", fake_blender)
    for kw, expect in (({"blender": "/x"}, "/x"), ({"decimator": "blender"}, None)):
        res = p.run("mesh_prep", decimate=100, **kw)
        assert seen.pop() == expect and not seen
        assert res["summary"]["decimation"]["method"] == "blender"
        assert "UV_DROPPED" in {w["code"] for w in res["warnings"]} and not p.paths.uv_source.exists()
    for kw in ({"decimator": "builtin", "blender": "/x"}, {"decimator": "magic"}):
        with pytest.raises(common.UnfoldError) as err:
            p.run("mesh_prep", decimate=100, **kw)
        assert err.value.code == "BAD_DECIMATE"


def test_cli_bad_usage(capsys):
    with pytest.raises(SystemExit) as err:
        mesh_prep.main(["x", "--decimate", "100", "--decimator", "magic"])
    assert err.value.code == 2
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("flag", ["--blender", "--blende", "--bl"])
@pytest.mark.parametrize("joined", [False, True])
def test_cli_cannot_name_a_program(cyl, capsys, monkeypatch, tmp_path, flag, joined):
    """The command is pre-approved in .claude/settings.json, so no flag may choose what it runs."""
    def fail(*args, **kwargs):
        raise AssertionError("a program was started")
    monkeypatch.setattr(mesh_prep.subprocess, "run", fail)
    p = cyl()
    exe = tmp_path / "program"
    exe.write_text("")
    path = [f"{flag}={exe}"] if joined else [flag, str(exe)]
    for extra in ([], ["--decimator", "blender"]):
        with pytest.raises(SystemExit) as err:
            mesh_prep.main([p.name, "--decimate", "100", *extra, *path])
        assert err.value.code == 2
    assert capsys.readouterr().out == ""


def test_find_blender_from_env(monkeypatch, tmp_path):
    exe = tmp_path / "Blender.app" / "Contents" / "MacOS" / "Blender"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    for value in (exe, tmp_path / "Blender.app"):
        monkeypatch.setenv("UNFOLD_BLENDER", str(value))
        assert mesh_prep.find_blender() == exe


def test_cli_end_to_end_with_uv_seams(cyl, cli, monkeypatch):
    monkeypatch.setenv("UNFOLD_BLENDER", "/nonexistent/blender")
    p = cyl()
    code, out = cli("mesh_prep", p.name, "--decimate", 120)
    assert code == 0 and out["ok"] and out["summary"]["decimation"]["method"] == "builtin"
    assert out["summary"]["faces"] <= 120
    code, out = cli("unfold", p.name, "--seams", "uv")
    assert code == 0 and out["ok"], out
    assert out["summary"]["seam_source"] == "uv"
    # side below / above the material boundary, two caps
    assert out["summary"]["charts"]["source"] == 4 and out["summary"]["source_cuts"] > 0
    u = p.read_unfold()
    assert u["stats"]["max_edge_error_mm"] < 1e-6
    assert u["stats"]["area_2d_mm2"] == pytest.approx(u["stats"]["area_3d_mm2"])


# -- flat materials and --drop-uv ---------------------------------------

def upper_uv_errors(V, F, UV):
    """|du|, |dv| on the side above z = 1 of a (patchwork) cylinder; du modulo whole turns."""
    side = ~(V[F][:, :, 2] > 2 - 1e-9).all(axis=1) & (V[F][:, :, 2] >= 1 - 1e-9).all(axis=1)
    _, P, uv = samples(V, F[side], UV[side])
    du = uv[:, 0] - np.arctan2(P[:, 1], P[:, 0]) / (2 * np.pi)
    return np.abs(du - np.round(du)).max(), np.abs(uv[:, 1] - P[:, 2] / 4).max()


def test_flat_material_gives_up_its_seams():
    V, F, UV, MAT = patchwork()
    held = decimate(V, F, UV, MAT, 200)                      # material 0 has an image
    assert held[4]["limited"] and held[4]["released_uv_faces"] == 0
    V2, F2, UV2, MAT2, info = decimate(V, F, UV, MAT, 200, [0])
    assert len(F2) <= 200 and not info["limited"] and closed(F2) and euler(F2) == 2
    assert info["released_uv_faces"] == (MAT2 == 0).sum() > 0
    assert (UV2[MAT2 == 0] == 0).all() and np.isfinite(UV2).all()
    z = V2[F2][:, :, 2]
    assert (z[MAT2 == 0] <= 1 + 1e-9).all() and (z[MAT2 == 1] >= 1 - 1e-9).all()
    du, dv = upper_uv_errors(V2, F2, UV2)
    assert du < 0.03 and dv < 0.01


def test_flat_pass_only_when_needed():
    args = cylinder()
    a, b = decimate(*args, 150), decimate(*args, 150, [0, 1])
    assert all(x.tobytes() == y.tobytes() for x, y in zip(a[:4], b[:4]))
    assert b[4]["released_uv_faces"] == 0
    # nothing to gain: limited by the topology alone, so the UVs stay
    V, F = ico(1)
    UV = V[F][:, :, :2]
    _, _, UV2, _, info = decimate(np.vstack([V, V + 5]), np.vstack([F, F + len(V)]), np.vstack([UV, UV]), None, 4)
    assert info["limited"] and info["released_uv_faces"] == 0 and (UV2 != 0).any()


def test_faces_without_material_are_flat():
    V, F, UV, MAT = patchwork()
    _, F2, UV2, MAT2, info = decimate(V, F, UV, np.where(MAT == 0, -1, MAT), 200)
    assert len(F2) <= 200 and info["released_uv_faces"] == (MAT2 == -1).sum() > 0 and (UV2[MAT2 == -1] == 0).all()


def test_flat_and_drop_uv_deterministic():
    args = patchwork()
    a, b = decimate(*args, 200, [0]), decimate(*args, 200, [0])
    assert all(x.tobytes() == y.tobytes() for x, y in zip(a[:4], b[:4])) and a[4] == b[4]


@pytest.fixture
def patch_project(cyl):
    """Patchwork cylinder: mat1 has an image; mat0 only a colour, or an image too (``both``)."""
    def build(low_map=""):
        from PIL import Image
        p = cyl(*patchwork())
        text = p.input_file.read_text(encoding="utf-8")
        p.input_file.write_text("mtllib model.mtl\n" + text, encoding="utf-8")
        (p.paths.input / "model.mtl").write_text(
            f"newmtl mat0\nKd 0.25 0.5 0.75\n{low_map}\nnewmtl mat1\nKd 1 1 1\nmap_Kd tex.png\n", encoding="utf-8")
        Image.new("RGB", (4, 4), (200, 30, 30)).save(p.paths.input / "tex.png")
        return p
    return build


@pytest.mark.parametrize("low_map", ["", "map_Kd not_there.png"])
def test_prep_releases_flat_material(patch_project, no_blender, low_map):
    p = patch_project(low_map)
    res = p.run("mesh_prep", decimate=200)
    d = res["summary"]["decimation"]
    assert d["faces_after"] <= 200 and d["released_uv_faces"] > 0
    assert not {w["code"] for w in res["warnings"]} & {"DECIMATE_LIMITED", "UV_DROPPED"}
    src = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    mats = {m["name"]: (i, m) for i, m in enumerate(src["materials"])}
    assert mats["mat0"][1]["base_color"] == [0.25, 0.5, 0.75, 1.0] and mats["mat0"][1]["image"] is None
    assert mats["mat1"][1]["image"] == "input/tex.png"
    assert len(src["faces"]) == d["faces_after"]                          # no face lost its entry
    low = [f for f in src["faces"] if f["material"] == mats["mat0"][0]]
    assert len(low) == d["released_uv_faces"] and all(f["uv"] == [[0, 0]] * 3 for f in low)
    V, F = common.load_normalized(p.paths)
    du, dv = upper_uv_errors(V, F, np.array([f["uv"] for f in src["faces"]]))
    assert du < 0.03 and dv < 0.01
    # charts: the whole lower half (side and cap), the upper side, the upper cap
    assert p.run("unfold", seams="uv")["summary"]["charts"]["source"] == 3


def test_prep_limited_by_textured_charts(patch_project, no_blender):
    """Both materials have an image: stop, name --drop-uv, and that command does it."""
    p = patch_project("map_Kd tex.png")
    res = p.run("mesh_prep", decimate=200)
    d = res["summary"]["decimation"]
    w = [w for w in res["warnings"] if w["code"] == "DECIMATE_LIMITED"]
    assert d["released_uv_faces"] == 0 and d["faces_after"] > 200 and len(w) == 1
    assert "UV_RELEASED" not in {w["code"] for w in res["warnings"]}
    assert f"/prep {p.name} --decimate 200 --drop-uv" in w[0]["message"]
    res = p.run("mesh_prep", decimate=200, drop_uv=True)
    d = res["summary"]["decimation"]
    assert d["method"] == "builtin" and d["faces_after"] <= 200 and d["released_uv_faces"] == 0
    codes = {w["code"] for w in res["warnings"]}
    assert "UV_DROPPED" in codes and "DECIMATE_LIMITED" not in codes
    assert not p.paths.uv_source.exists() and "work/uv_source.json" not in res["files"]


def test_suggestion_keeps_other_flags(patch_project, no_blender):
    p = patch_project("map_Kd tex.png")
    res = p.run("mesh_prep", decimate=200, up="y")
    message = next(w["message"] for w in res["warnings"] if w["code"] == "DECIMATE_LIMITED")
    assert f"/prep {p.name} --decimate 200 --drop-uv --up y" in message


@pytest.mark.parametrize("with_uv", [False, True])
def test_no_suggestion_when_topology_limits(cyl, no_blender, with_uv):
    V, F = ico(1)
    V, F = np.vstack([V, V + 5]), np.vstack([F, F + len(V)])
    p = cyl(V, F, V[F][:, :, :2] if with_uv else None)
    res = p.run("mesh_prep", decimate=4)
    w = [w for w in res["warnings"] if w["code"] == "DECIMATE_LIMITED"]
    assert len(w) == 1 and w[0]["faces"] == 8 and "--drop-uv" not in w[0]["message"]
    assert p.paths.uv_source.exists() == with_uv


def test_drop_uv_without_need(cyl, no_blender):
    p = cyl()
    res = p.run("mesh_prep", decimate=5000, drop_uv=True)
    codes = {w["code"] for w in res["warnings"]}
    assert "DECIMATE_SKIPPED" in codes and "UV_DROPPED" not in codes and p.paths.uv_source.exists()


def test_drop_uv_bad_usage(cyl, capsys):
    for extra in ([], ["--decimate", "100", "--decimator", "blender"]):
        with pytest.raises(SystemExit) as err:
            mesh_prep.main(["x", "--drop-uv", *extra])
        assert err.value.code == 2
    assert capsys.readouterr().out == ""
    p = cyl()
    for kw in ({}, {"decimate": 100, "decimator": "blender"}, {"decimate": 100, "blender": "/x"}):
        with pytest.raises(common.UnfoldError) as err:
            p.run("mesh_prep", drop_uv=True, **kw)
        assert err.value.code == "BAD_DECIMATE"


def test_embedded_glb_image_is_not_flat(new_project, tmp_path, no_blender):
    """The flat test must agree with uv_source.json for images inside a GLB."""
    import trimesh
    from PIL import Image
    from trimesh.visual.material import PBRMaterial
    V, F, UV, _ = patchwork()
    scene = trimesh.Scene()
    for k, mat in enumerate((PBRMaterial(name="pic", baseColorTexture=Image.new("RGB", (4, 4), (9, 99, 200))),
                             PBRMaterial(name="plain", baseColorFactor=[255, 0, 0, 255]))):
        g = trimesh.Trimesh(V[F].reshape(-1, 3) + [4 * k, 0, 0], np.arange(F.size).reshape(-1, 3), process=False,
                            visual=trimesh.visual.TextureVisuals(uv=UV.reshape(-1, 2), material=mat))
        scene.add_geometry(g, node_name=f"n{k}", geom_name=f"g{k}")
    path = tmp_path / "two.glb"
    path.write_bytes(scene.export(file_type="glb"))
    p = new_project(f"deci{next(_n)}", path, 40.0)
    res = p.run("mesh_prep", decimate=100)
    src = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    flat = {i for i, m in enumerate(src["materials"]) if m["image"] is None}
    assert [src["materials"][i]["name"] for i in flat] == ["plain"]
    zero = {f["face"] for f in src["faces"] if f["uv"] == [[0, 0]] * 3}
    assert zero == {f["face"] for f in src["faces"] if f["material"] in flat}
    assert len(zero) == res["summary"]["decimation"]["released_uv_faces"] > 0
    assert "--drop-uv" in next(w["message"] for w in res["warnings"] if w["code"] == "DECIMATE_LIMITED")


def released_warning(res) -> dict:
    w = [w for w in res["warnings"] if w["code"] == "UV_RELEASED"]
    assert len(w) == 1 and w[0]["faces"] == res["summary"]["decimation"]["released_uv_faces"] > 0
    return w[0]


def test_uv_released_flat_colour(patch_project, no_blender):
    w = released_warning(patch_project().run("mesh_prep", decimate=200))
    assert w["materials"] == ["mat0"] and "mat0" in w["message"] and "not found" not in w["message"]


def test_uv_released_missing_image(patch_project, no_blender):
    w = released_warning(patch_project("map_Kd maps/not_there.png").run("mesh_prep", decimate=200))
    assert w["materials"] == ["mat0"]
    assert "maps/not_there.png" in w["message"] and "/new-model" in w["message"] and "input/" not in w["message"]
    assert "tex.png" not in w["message"]                    # the image that was found


def test_uv_released_no_material(cyl, no_blender):
    V, F, UV, _ = patchwork()
    w = released_warning(cyl(V, F, UV).run("mesh_prep", decimate=200))
    assert w["materials"] == [] and "because no image uses them." in w["message"] and "material" not in w["message"]


def test_uv_released_missing_gltf_image(new_project, tmp_path, no_blender):
    import trimesh
    from PIL import Image
    from trimesh.visual.material import PBRMaterial
    V, F, UV, _ = patchwork()
    mat = PBRMaterial(name="pic", baseColorTexture=Image.new("RGB", (4, 4)))
    g = trimesh.Trimesh(V[F].reshape(-1, 3), np.arange(F.size).reshape(-1, 3), process=False,
                        visual=trimesh.visual.TextureVisuals(uv=UV.reshape(-1, 2), material=mat))
    files = trimesh.Scene(g).export(file_type="gltf")
    doc = json.loads(files.pop("model.gltf"))
    doc["images"] = [{"uri": "my%20tex.png"}]
    (tmp_path / "model.gltf").write_text(json.dumps(doc), encoding="utf-8")
    p = new_project(f"deci{next(_n)}", tmp_path / "model.gltf", 40.0)
    for name, data in files.items():
        (p.paths.input / name).write_bytes(data)
    w = released_warning(p.run("mesh_prep", decimate=200))
    assert w["materials"] == ["pic"] and "my tex.png" in w["message"]


# -- texture file names in .mtl -----------------------------------------

@pytest.fixture
def image_of(projects_root, cli, tmp_path):
    """(map_Kd text, file name) -> image in uv_source.json, through ``project.py new`` and prep."""
    def run(statement, file, *, mtl="model.mtl", mtllib=None):
        from PIL import Image
        folder = tmp_path / f"src{next(_n)}"
        target = folder / file
        target.parent.mkdir(parents=True)
        Image.new("RGB", (2, 2)).save(target)
        (folder / mtl).write_text(f"newmtl mat0\nmap_Kd {statement}\n", encoding="utf-8")
        V, F, UV, MAT = cylinder(6, 2)
        (folder / "model.obj").write_text(f"mtllib {mtllib or mtl}\n" + obj_text(V, F, UV, MAT * 0), encoding="utf-8")
        name = f"deci{next(_n)}"
        code, out = cli("project", "new", name, folder / "model.obj")
        assert code == 0, out
        code, out = cli("mesh_prep", name)
        assert code == 0, out
        src = json.loads((projects_root / name / "work" / "uv_source.json").read_text(encoding="utf-8"))
        return src["materials"][0]["image"]
    return run


@pytest.mark.parametrize("statement, file", [
    ("tex.png", "tex.png"),
    ("maps\\tex.png", "maps/tex.png"),
    ("my tex.png", "my tex.png"),
    ("my  tex.png \t", "my  tex.png"),
    ("my maps\\my tex.png", "my maps/my tex.png"),
    ('"my tex.png"', "my tex.png"),
    ("-s 1 1 1 -clamp on tex.png", "tex.png"),
])
def test_map_kd_from_new_to_uv_source(image_of, statement, file):
    assert image_of(statement, file) == f"input/{file}"


def test_mtllib_with_spaces(image_of):
    assert image_of("my tex.png", "my tex.png", mtl="my lib.mtl") == "input/my tex.png"
    assert image_of("my tex.png", "my tex.png", mtl="my lib.mtl", mtllib='"my lib.mtl"') == "input/my tex.png"


@pytest.mark.parametrize("options", ["-s 1 1 1", "-o 0.5 -bm 0.2", "-blendu off -t 0 0", "-clamp on -mm 0 1"])
def test_map_options_before_a_name_with_spaces(tmp_path, options):
    (tmp_path / "my tex.png").write_bytes(b"x")
    assert mesh_prep._find_map(tmp_path, f"{options} my tex.png") == tmp_path / "my tex.png"
    assert mesh_prep._map_name(f"{options} my other tex.png ") == "my other tex.png"     # named in UV_RELEASED
    assert mesh_prep._find_map(tmp_path, f"{options} my other tex.png") is None


# -- TEXTURE_MISSING ----------------------------------------------------

def texture_missing(res) -> list[tuple]:
    return [(w["material"], w["image"]) for w in res["warnings"] if w["code"] == "TEXTURE_MISSING"]


def missing_images(p) -> dict:
    data = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    return {m["name"]: m["missing_image"] for m in data["materials"] if "missing_image" in m}


@pytest.mark.parametrize("target", [None, 200])
def test_missing_obj_texture_warns_with_and_without_decimation(patch_project, no_blender, target):
    p = patch_project("map_Kd -s 1 1 1 my maps\\\\not there.png")
    res = p.run("mesh_prep", decimate=target)
    assert texture_missing(res) == [("mat0", "my maps/not there.png")]
    assert missing_images(p) == {"mat0": "my maps/not there.png"}
    if target:
        assert "my maps/not there.png" in released_warning(res)["message"]


def test_no_texture_warning_when_uvs_are_gone(patch_project, cyl, no_blender):
    """Without UVs the texture could not be printed even if the file were there."""
    p = patch_project("map_Kd gone.png")
    assert texture_missing(p.run("mesh_prep", decimate=200, drop_uv=True)) == []
    V, F, _, MAT = cylinder(6, 2)
    p = cyl(V, F, None, MAT)
    p.input_file.write_text("mtllib model.mtl\n" + p.input_file.read_text(encoding="utf-8"), encoding="utf-8")
    (p.paths.input / "model.mtl").write_text("newmtl mat0\nmap_Kd gone.png\n", encoding="utf-8")
    assert texture_missing(p.run("mesh_prep")) == [] and not p.paths.uv_source.exists()


def test_no_texture_warning_for_unused_materials_and_found_images(patch_project, no_blender):
    p = patch_project("map_Kd tex.png")
    with (p.paths.input / "model.mtl").open("a", encoding="utf-8") as fh:
        fh.write("newmtl spare\nmap_Kd gone.png\n")
    p.input_file.write_text(p.input_file.read_text(encoding="utf-8") + "usemtl spare\n", encoding="utf-8")
    assert texture_missing(p.run("mesh_prep")) == []
    assert missing_images(p) == {} and "missing_image" not in p.paths.uv_source.read_text(encoding="utf-8")


@pytest.mark.parametrize("statement", [
    "/Users/somebody/Desktop/skin 1.png", "C:\\Users\\somebody\\skin 1.png", "-s 1 1 1 C:\\Users\\somebody\\skin 1.png",
    "-odd C:/Users/somebody/skin 1.png", "file:///Users/somebody/skin 1.png", "~/somebody/skin 1.png"])
def test_absolute_paths_are_not_repeated(patch_project, no_blender, statement):
    p = patch_project("map_Kd " + statement)
    res = p.run("mesh_prep", decimate=200)
    assert texture_missing(res) == [("mat0", "skin 1.png")] and "skin 1.png" in released_warning(res)["message"]
    for text in (json.dumps(res), p.paths.uv_source.read_text(encoding="utf-8"), p.paths.mesh_report.read_text(encoding="utf-8")):
        assert "somebody" not in text


def test_image_outside_the_project_counts_as_missing(patch_project, tmp_path, no_blender):
    p = patch_project(f"map_Kd {tmp_path.as_posix()}/skin.png")
    (tmp_path / "skin.png").write_bytes(b"x")
    assert texture_missing(p.run("mesh_prep")) == [("mat0", "skin.png")]
    assert str(tmp_path) not in p.paths.uv_source.read_text(encoding="utf-8")


# -- faces that cut through each other ------------------------------------

def test_prep_counts_intersections(cyl, no_blender):
    """Two tubes that already cross: counted before and after, but the source's own crossings do not warn."""
    V, F, _, _ = cylinder(12, 6)
    p = cyl(np.concatenate([V, V[:, [2, 0, 1]] + [-1, 0, 1]]), np.concatenate([F, F + len(V)]), None, None)
    res = p.run("mesh_prep", decimate=len(F))
    d = res["summary"]["decimation"]
    assert d["intersections_before"] > d["intersections_after"] > 0
    assert "DECIMATE_INTERSECTS" not in {w["code"] for w in res["warnings"]}
    d = p.run("mesh_prep", decimate=10_000)["summary"]["decimation"]
    assert d["applied"] is False and d["intersections_before"] is None and d["intersections_after"] is None


@pytest.mark.parametrize("method", ["builtin", "blender"])
def test_prep_warns_about_new_intersections(cyl, monkeypatch, method):
    """Whatever decimator returns this: two triangles through each other and a third one far away."""
    V2 = np.array([(5, 5, 0), (6, 5, 0), (5, 6, 0), (0, 0, 0), (1, 0, 0), (0, 1, 0), (.2, .2, -.5), (.2, .2, .5), (.3, .9, .5)], dtype=float)
    F2 = np.arange(9).reshape(3, 3)
    info = {"limited": False, "released_uv_faces": 0}
    monkeypatch.setattr(decimate_module, "decimate", lambda *a, **kw: (V2, F2, None, np.full(3, -1), info))
    monkeypatch.setattr(mesh_prep, "_blender_decimate", lambda *a: (V2, F2, {"blender": "x", "blender_version": "1"}))
    monkeypatch.setattr(mesh_prep, "find_blender", lambda *a: "x")
    p = cyl(*grid(3, 3), None, None)
    res = p.run("mesh_prep", decimate=4, decimator=method)
    d, w = res["summary"]["decimation"], next(w for w in res["warnings"] if w["code"] == "DECIMATE_INTERSECTS")
    assert (d["intersections_before"], d["intersections_after"]) == (0, 1) == (w["before"], w["after"])
    V, F = common.load_normalized(p.paths)                      # the two faces near the origin
    assert w["faces"] == [i for i, t in enumerate(F) if V[t].max() < 2] and len(w["faces"]) == 2
