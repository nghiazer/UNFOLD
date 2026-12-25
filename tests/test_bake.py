"""Closest points between two meshes, and repainting a picture onto a reduced mesh (contract section 5c)."""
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


# --------------------------------------------------------------------------
# Baking
# --------------------------------------------------------------------------

import math  # noqa: E402

from PIL import Image  # noqa: E402

import artwork  # noqa: E402
from common import UnfoldError  # noqa: E402

BOX = np.array([2.0, 1.0, 1.5])
SIDES = [(np.array(o, float), np.array(a, float), np.array(b, float)) for o, a, b in (
    ((0, 0, 0), (0, 1, 0), (1, 0, 0)), ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, 0), (1, 0, 0), (0, 0, 1)),
    ((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((1, 1, 0), (-1, 0, 0), (0, 0, 1)), ((0, 1, 0), (0, -1, 0), (0, 0, 1)))]


def box(n: int):
    """A box whose sides are n x n squares: (V, F), side of each face."""
    V, F, side = [], [], []
    for k, (o, a, b) in enumerate(SIDES):
        for j, i in itertools.product(range(n), range(n)):
            at = len(V)
            V += [(o + a * (i + p) / n + b * (j + q) / n) * BOX for p, q in ((0, 0), (1, 0), (1, 1), (0, 1))]
            F += [(at, at + 1, at + 2), (at, at + 2, at + 3)]
            side += [k, k]
    return np.array(V), np.array(F), np.array(side)


def shown(points, side) -> np.ndarray:
    """The colour every place of the box should have: where it is, and on which side."""
    p = np.asarray(points) / BOX
    k = np.asarray(side)
    u = np.where(k < 2, p[:, 0], np.where((k == 2) | (k == 4), p[:, 0], p[:, 1]))
    v = np.where(k < 2, p[:, 1], p[:, 2])
    return np.stack([30 + 200 * u, 30 + 200 * v, 20 + 40.0 * k], 1)


def painted_box(tmp_path, n: int = 4, cell: int = 24):
    """The box with one small chart per square, scattered over the image in turns of 90 degrees; every chart is
    painted with ``shown``, a little beyond its border, and lies in black."""
    V, F, side = box(n)
    squares = len(F) // 2
    grid = math.ceil(math.sqrt(squares))
    size = grid * cell
    image = np.zeros((size, size, 3))
    uv = np.empty((len(F), 3, 2))
    place = np.random.default_rng(2).permutation(squares)
    m = 4                                                         # texels between chart and cell
    x = (np.arange(cell) + 0.5 - m) / (cell - 2 * m)
    X, Y = np.meshgrid(x, x)
    for s in range(squares):
        c0, r0 = place[s] % grid * cell, place[s] // grid * cell
        corners = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
        turned = np.roll(corners, s % 4, 0)
        o, a, b = V[F[2 * s, 0]], V[F[2 * s, 1]], V[F[2 * s + 1, 2]]
        # position in the chart -> position on the square
        M = np.linalg.solve(np.hstack([turned[:3], np.ones((3, 1))]), corners[:3])
        q = np.stack([X.ravel(), Y.ravel(), np.ones(cell * cell)], 1) @ M
        colour = shown(o + q[:, :1] * (a - o) + q[:, 1:] * (b - o), np.full(cell * cell, side[2 * s])).reshape(cell, cell, 3)
        colour[(X < -0.16) | (X > 1.16) | (Y < -0.16) | (Y > 1.16)] = 0
        image[size - r0 - cell:size - r0, c0:c0 + cell] = colour[::-1]
        at = (np.array([c0, r0]) + m + turned * (cell - 2 * m)) / size
        uv[2 * s], uv[2 * s + 1] = at[[0, 1, 2]], at[[0, 2, 3]]
    f = tmp_path / "old.png"
    Image.fromarray(np.floor(image + 0.5).clip(0, 255).astype(np.uint8)).save(f)
    look = artwork.Look([{"name": "m", "image": "old.png", "base_color": None}], ".obj",
                        {i: (0, uv[i], None) for i in range(len(F))}, lambda rel: f)
    return V, F, side, look


@pytest.fixture
def small(monkeypatch):
    """Atlases that are quick to paint."""
    monkeypatch.setattr(bake, "MIN_DETAIL", 256)


def look_at(image, uv, tmp_path):
    f = tmp_path / "baked.png"
    image.save(f)
    return artwork.Look([{"name": "baked", "image": "baked.png", "base_color": None}], ".glb",
                        {i: (0, t, None) for i, t in enumerate(uv)}, lambda rel: f)


def error(look, V, F, side, texels=1.0) -> np.ndarray:
    """Largest colour error at many places of every face, its edges and corners included."""
    b = np.vstack([np.random.default_rng(4).dirichlet((0.6, 0.6, 0.6), 400), np.eye(3), (1 - np.eye(3)) / 2])
    face, bary = np.repeat(np.arange(len(F)), len(b)), np.tile(b, (len(F), 1))
    at = np.einsum("nk,nkx->nx", bary, V[F[face]])
    got = look.colours(face, bary, texels).astype(float)
    return np.abs(got - shown(at, side[face])).max(1).reshape(len(F), -1)


@pytest.mark.parametrize("max_side", [4096, 512])
def test_box_with_many_charts_is_repainted(tmp_path, max_side):
    """192 charts onto 12 faces: at the same 3D places the same colours, up to the edges of every new face."""
    V0, F0, side0, old = painted_box(tmp_path)
    assert error(old, V0, F0, side0).max() <= 2, "the test's own picture"
    V1, F1, side1 = box(1)
    image, uv = bake.bake(V0, F0, old, V1, F1, max_side=max_side)
    assert image.mode == "RGB" and image.size[0] == image.size[1] <= max_side and uv.shape == (12, 3, 2)
    assert uv.min() > 0 and uv.max() < 1
    new = look_at(image, uv, tmp_path)
    assert error(new, V1, F1, side1).max() <= 4
    for texels in (2.0, 4.0) if max_side > 512 else (2.0,):       # taken from reduced copies of the atlas
        assert error(new, V1, F1, side1, texels).max() <= 4 + 2 * texels
    # a chart that is mirrored or turned is noticed on every face
    for order in ([1, 0, 2], [0, 2, 1], [1, 2, 0], [2, 0, 1]):
        assert (error(look_at(image, uv[:, order], tmp_path), V1, F1, side1).max(1) > 30).all()


def test_print_of_a_baked_mesh_stays_inside_its_charts(tmp_path, small):
    """On the sheet, at the smallest print the padding is made for: faces and the bleed beside them."""
    V0, F0, _, old = painted_box(tmp_path)
    V1, F1, side1 = box(2)
    image, uv = bake.bake(V0, F0, old, V1, F1)
    new = look_at(image, uv, tmp_path)
    area = sum(np.linalg.norm(np.cross(V1[b] - V1[a], V1[c] - V1[a])) / 2 for a, b, c in F1)
    scale = bake.PRINT_MM / math.sqrt(area) * bake.PRINT_DPI / 25.4      # pixels per unit
    for f, tri in enumerate(F1):
        T = V1[tri]
        x = (T[1] - T[0]) / np.linalg.norm(T[1] - T[0])
        n = np.cross(T[1] - T[0], T[2] - T[0])
        y = np.cross(n / np.linalg.norm(n), x)
        Q = np.stack([(T - T[0]) @ x, -(T - T[0]) @ y], 1) * scale + 100.25
        texture, t, colors = new.surface(f)
        colour_of = artwork._FaceMap(texture, Q, t, colors)
        b = np.vstack([np.random.default_rng(f).dirichlet((0.5, 0.5, 0.5), 200), np.eye(3)])
        at = b @ Q + np.random.default_rng(f).uniform(-0.35, 0.35, (len(b), 2))       # up to half a pixel outside
        want = shown(b @ T, np.full(len(b), side1[f]))
        gradient = 200 / (scale * BOX.min())                      # colour steps per pixel
        assert np.abs(colour_of(*at.T) - want).max() <= 1.5 * gradient + 3


def test_charts_keep_apart_and_keep_their_shape():
    """All corners are to scale and counter-clockwise, and between two charts there is room for both paddings."""
    import shapely
    rng = np.random.default_rng(8)
    V = rng.random((240, 3)) * np.repeat(10.0 ** rng.uniform(-1.5, 0.5, 80), 3)[:, None]
    F = np.arange(240).reshape(-1, 3)
    charts = bake._Charts(V, F)
    density, side, corners = bake._arrange(charts, 300.0, 2048)
    pad = charts.pad(density)
    T = V[F]
    for k in range(3):
        want = np.linalg.norm(T[:, (k + 1) % 3] - T[:, k], axis=1) * density
        assert np.linalg.norm(corners[:, (k + 1) % 3] - corners[:, k], axis=1) == pytest.approx(want, abs=1e-6 * side)
    d, e = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    assert (d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] > 0).all()
    assert side <= 2048 and corners.min() >= pad - 1e-6 and corners.max() <= side - pad + 1e-6
    P = shapely.polygons(corners)
    apart = shapely.distance(P[:, None], P[None])
    assert apart[~np.eye(len(P), dtype=bool)].min() >= 2 * pad - 1e-6


def test_faces_of_one_colour_do_not_mix(tmp_path, small):
    """A 12-sided prism with a colour per side and no image: neighbours are less than 90 degrees apart and equally
    close at every edge, yet each new face shows its own colour only."""
    a = np.arange(12) * math.pi / 6
    ring = np.stack([np.cos(a), np.sin(a)], 1)
    V = np.vstack([np.hstack([ring, np.zeros((12, 1))]), np.hstack([ring, np.ones((12, 1))])])
    F = np.array([t for i in range(12) for j in [(i + 1) % 12] for t in ((i, j, j + 12), (i, j + 12, i + 12))])
    c = np.random.default_rng(6).integers(0, 256, (12, 3))
    look = artwork.Look([{"name": str(i), "image": None, "base_color": [*(v / 255 for v in c[i])]} for i in range(12)],
                        ".obj", {f: (f // 2, None, None) for f in range(24)}, lambda rel: None)
    image, uv = bake.bake(V, F, look, V, F[::-1])
    b = np.vstack([np.eye(3), (1 - np.eye(3)) / 2, np.full((1, 3), 1 / 3)])
    new = look_at(image, uv, tmp_path)
    for f in range(24):
        assert (new.colours(f, b, 2.0) == c[(23 - f) // 2]).all()


def test_vertex_colours_and_blank_faces_are_baked(tmp_path, small):
    V, F, _ = box(1)
    rgb = V / BOX
    look = artwork.Look([{"name": "m", "image": None, "base_color": None}], ".glb",
                        {f: (0, None, rgb[F[f]]) for f in range(10)}, lambda rel: None)
    image, uv = bake.bake(V, F, look, V, F)
    new = look_at(image, uv, tmp_path)
    b = np.random.default_rng(9).dirichlet((2, 2, 2), 200)
    for f in range(10):
        assert np.abs(new.colours(f, b).astype(int) - look.colours(f, b)).max() <= 4
    for f in (10, 11):
        assert (new.colours(f, b) == 255).all()


def test_bake_is_deterministic(tmp_path, monkeypatch):
    V0, F0, _, look = painted_box(tmp_path)
    V1, F1, _ = box(1)
    image, uv = bake.bake(V0, F0, look, V1, F1, max_side=700)
    monkeypatch.setattr(bake, "SAMPLES", 5000)                    # nor does it matter how the work is divided
    again, uv2 = bake.bake(V0, F0, look, V1, F1, max_side=700)
    assert image.size == (640, 640) and image.tobytes() == again.tobytes() and np.array_equal(uv, uv2)


def test_too_many_faces_for_the_atlas(tmp_path):
    V0, F0, _, look = painted_box(tmp_path)
    with pytest.raises(UnfoldError) as err:
        bake.bake(V0, F0, look, V0, F0, max_side=16)
    assert err.value.code == "BAD_DECIMATE" and err.value.details == {"faces": len(F0)}
