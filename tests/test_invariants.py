"""Acceptance tests for the mesh -> unfold -> pack -> print pipeline.

Everything is re-measured from normalized.obj x scale and the JSON coordinates.
The ``*_problems`` helpers return readable messages; the self-tests at the top
prove that they accept a correct net and reject corrupted ones.
"""
from __future__ import annotations

import copy
import itertools
import importlib
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

import numpy as np
import pytest
from shapely.geometry import Polygon
from shapely.strtree import STRtree

import common
import sample_meshes
from conftest import CASES, finned_cube, open_box, ring, sha

FOUR = ["cube", "tetrahedron", "house", "l_shape"]
ALL = [c for c in CASES if c != "uvsphere40"]  # uvsphere40 only serves the qa label test
LEN_TOL = 1e-6      # mm
AREA_TOL = 1e-6     # mm2, common.EPS_AREA_MM2
PRINT_TOL = 0.02    # mm, rounding allowed in SVG/PDF coordinates
MM = 72.0 / 25.4    # points per mm

each_case = pytest.mark.parametrize("case", ALL)


# ==========================================================================
# Independent measurements
# ==========================================================================

def signed_area(pts) -> float:
    p = np.asarray(pts, float)
    x, y = p[:, 0], p[:, 1]
    return float(0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def dist(a, b) -> float:
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def area_3d(V, F) -> float:
    return float(0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum())


def volume_3d(V, F) -> float:
    return float(np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6.0)


def mesh_scale(V, height) -> float:
    return height / float(V[:, 2].max() - V[:, 2].min())


def edge_map(F) -> dict:
    """{'E001': ((u, v), [(face, a, b), ...])}, a -> b in the face's own direction."""
    faces_of = defaultdict(list)
    for fi, tri in enumerate(np.asarray(F).tolist()):
        for i in range(3):
            a, b = tri[i], tri[(i + 1) % 3]
            faces_of[(min(a, b), max(a, b))].append((fi, a, b))
    return {f"E{n:03d}": (key, faces_of[key]) for n, key in enumerate(sorted(faces_of), 1)}


def expected_fold(V, F, users, threshold=3.0):
    """(fold, angle_deg, dihedral_deg) of an edge shared by two faces, from 3D only."""
    (f1, a, _), (f2, _, _) = users
    n = []
    for f in (f1, f2):
        p, q, r = V[F[f]]
        c = np.cross(q - p, r - p)
        n.append(c / np.linalg.norm(c))
    angle = math.degrees(math.atan2(np.linalg.norm(np.cross(n[0], n[1])), float(n[0] @ n[1])))
    side = float((V[F[f2]].mean(axis=0) - V[a]) @ n[0])
    sign = "mountain" if side < 0 else "valley"
    dihedral = 180.0 - angle if side < 0 else 180.0 + angle
    return ("flat" if angle < threshold else sign), angle, dihedral


def triangles(u):
    for isl in u["islands"]:
        for tri in isl["triangles"]:
            yield isl["id"], tri


def points_by_face(u) -> dict:
    """face -> (island, {vertex: 2D point})."""
    return {t["face"]: (i, dict(zip(t["vertices"], t["points"]))) for i, t in triangles(u)}


def visible_flaps(u, island=None):
    return [p for p in u["pairs"] if not p["flap"]["hidden"] and island in (None, p["flap"]["island"])]


def footprint(u, island_id):
    isl = next(i for i in u["islands"] if i["id"] == island_id)
    polys = [Polygon(t["points"]) for t in isl["triangles"]]
    polys += [Polygon(p["flap"]["polygon"]) for p in visible_flaps(u, island_id)]
    return polys


def bounds(polys):
    b = np.array([p.bounds for p in polys])
    return np.array([b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()])


def ring_of(poly):
    """CCW (n, 2) float array of a convex polygon (shapely Polygon or point list)."""
    p = np.asarray(poly.exterior.coords[:-1] if hasattr(poly, "exterior") else poly, float)
    return p if signed_area(p) >= 0 else p[::-1]


def separated(P, Q, tol=1e-9):
    """Separating-axis test for convex polygons: True if some edge normal separates them (within tol)."""
    for A, Bp in ((P, Q), (Q, P)):
        for k in range(len(A)):
            d = A[(k + 1) % len(A)] - A[k]
            n = np.array([d[1], -d[0]]) / (np.hypot(*d) or 1.0)  # outward for CCW
            if ((Bp - A[k]) @ n).min() >= -tol:
                return True
    return False


def convex_overlap(P, Q):
    """Exact common area of two convex polygons (Sutherland-Hodgman clip, no shapely overlay)."""
    P, Q = ring_of(P), ring_of(Q)
    if len(P) < 3 or len(Q) < 3 or separated(P, Q):
        return 0.0
    out = list(P)
    for k in range(len(Q)):
        a, b = Q[k], Q[(k + 1) % len(Q)]
        d = b - a
        side = lambda p: d[0] * (p[1] - a[1]) - d[1] * (p[0] - a[0])  # >= 0 inside (left of a->b)
        pts, out = out, []
        for i in range(len(pts)):
            p, q = pts[i], pts[(i + 1) % len(pts)]
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                out.append(p + (q - p) * (sp / (sp - sq)))
        if len(out) < 3:
            return 0.0
    return max(0.0, signed_area(out))


def overlapping(polys, tol=AREA_TOL, group=None):
    """Index pairs of convex polygons with a common area above tol.

    With ``group`` (one label per polygon), areas are summed per pair of groups and
    pieces of the same group are not compared; the result holds group labels.
    """
    shapes = [p if hasattr(p, "exterior") else Polygon(p) for p in polys]
    tree, area = STRtree(shapes), defaultdict(float)
    for i, p in enumerate(shapes):
        for j in tree.query(p):
            j = int(j)
            if j <= i or (group is not None and group[i] == group[j]):
                continue
            key = (i, j) if group is None else tuple(sorted((group[i], group[j])))
            area[key] += convex_overlap(polys[i], polys[j])
    return [(i, j, a) for (i, j), a in sorted(area.items()) if a > tol]


# ==========================================================================
# Invariant checks (return a list of problems)
# ==========================================================================

def area_problems(u, V, F, s):
    want = area_3d(V, F) * s * s
    got = sum(abs(signed_area(t["points"])) for _, t in triangles(u))
    err = abs(got - want)
    return [f"area 2D {got} vs 3D {want} mm2 (abs {err:g}, rel {err / want:g})"] if err >= 1e-4 or err / want >= 1e-4 else []


def face_problems(u, F):
    out = []
    count = Counter(t["face"] for _, t in triangles(u))
    for f in range(len(F)):
        if count[f] != 1:
            out.append(f"face {f} appears {count[f]} times")
    out += [f"unknown face {f}" for f in count if not 0 <= f < len(F)]
    for isl, t in triangles(u):
        want = [int(i) for i in F[t["face"]]]
        if t["vertices"] not in [want[k:] + want[:k] for k in range(3)]:
            out.append(f"{isl} face {t['face']}: vertices {t['vertices']} are not {want} (up to rotation)")
        if signed_area(t["points"]) <= 0:
            out.append(f"{isl} face {t['face']}: signed area {signed_area(t['points']):g} (mirrored or degenerate)")
    for isl in u["islands"]:
        if sorted(isl["faces"]) != sorted(t["face"] for t in isl["triangles"]):
            out.append(f"{isl['id']}: 'faces' disagrees with 'triangles'")
    return out


def length_problems(u, V, F, s):
    out, emap = [], edge_map(F)
    for isl, t in triangles(u):
        for i in range(3):
            j = (i + 1) % 3
            a, b = t["vertices"][i], t["vertices"][j]
            want, got = dist(V[a], V[b]) * s, dist(t["points"][i], t["points"][j])
            if abs(got - want) > LEN_TOL:
                out.append(f"{isl} face {t['face']} side {a}-{b}: {got} mm, expected {want}")
    if sorted(e["id"] for e in u["edges"]) != sorted(emap):
        return out + ["edge IDs differ from the mesh edge table"]
    for e in u["edges"]:
        (a, b), _ = emap[e["id"]]
        want = dist(V[a], V[b]) * s
        if sorted(e["vertices"]) != [a, b]:
            out.append(f"{e['id']}: vertices {e['vertices']}, expected {[a, b]}")
        for k, length in [("length_mm", e["length_mm"])] + [(f"side {i}", dist(x["a"], x["b"])) for i, x in enumerate(e["sides"])]:
            if abs(length - want) > LEN_TOL:
                out.append(f"{e['id']} {k}: {length} mm, expected {want}")
    for p in u["pairs"]:
        (a, b), _ = emap[p["edge"].split("#")[0]]
        want = dist(V[a], V[b]) * s
        for k, length in [("length_mm", p["length_mm"])] + [(f"side {i}", dist(x["a"], x["b"])) for i, x in enumerate(p["sides"])]:
            if abs(length - want) > LEN_TOL:
                out.append(f"{p['id']} {k}: {length} mm, expected {want}")
    return out


def overlap_problems(u):
    out = []
    for isl in u["islands"]:
        ts = isl["triangles"]
        for i, j, area in overlapping([Polygon(t["points"]) for t in ts]):
            out.append(f"{isl['id']}: faces {ts[i]['face']} and {ts[j]['face']} overlap by {area:g} mm2")
    return out


def fold_problems(u, V, F, threshold=3.0):
    out, emap = [], edge_map(F)
    pairs = {p["id"]: p for p in u["pairs"]}
    for e in u["edges"]:
        users = emap[e["id"]][1]
        if len(users) != 2:
            continue
        fold, angle, dihedral = expected_fold(V, F, users, threshold)
        items = [(e["id"], e)] + ([(f"{e['id']}/{e['pair']}", pairs[e["pair"]])] if e["pair"] in pairs else [])
        for label, item in items:
            if item["fold"] != fold:
                out.append(f"{label} ({e['kind']}): fold {item['fold']}, 3D says {fold} ({angle:.3f} deg)")
            if abs(item["angle_deg"] - angle) > 1e-4:
                out.append(f"{label}: angle_deg {item['angle_deg']}, 3D says {angle}")
        if abs(e["dihedral_deg"] - dihedral) > 1e-4:
            out.append(f"{e['id']}: dihedral_deg {e['dihedral_deg']}, 3D says {dihedral}")
        if fold == "flat" and e["visible"]:
            out.append(f"{e['id']}: flat edge marked visible")
        if fold != "flat" and not e["visible"]:
            out.append(f"{e['id']}: {fold} edge not visible")
    return out


def continuity_problems(u, F):
    """Sides sit on their faces, folds coincide in 2D, islands are fold-connected."""
    out, emap, pts = [], edge_map(F), points_by_face(u)
    parent = {f: f for f in pts}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x

    for e in u["edges"]:
        users = {f: (a, b) for f, a, b in emap[e["id"]][1]}
        if sorted(x["face"] for x in e["sides"]) != sorted(users):
            out.append(f"{e['id']}: sides on faces {[x['face'] for x in e['sides']]}, mesh says {sorted(users)}")
            continue
        for x in e["sides"]:
            isl, p = pts[x["face"]]
            a, b = users[x["face"]]
            if x["island"] != isl:
                out.append(f"{e['id']} face {x['face']}: side says {x['island']}, face is in {isl}")
            if dist(x["a"], p[a]) > LEN_TOL or dist(x["b"], p[b]) > LEN_TOL:
                out.append(f"{e['id']} face {x['face']}: a->b is not the CCW edge of that face")
        if len(e["sides"]) == 1:
            if e["kind"] != "boundary" or e["pair"] or e.get("pairs"):
                out.append(f"{e['id']}: single-face edge must be an unpaired boundary, got {e['kind']}/{e['pair']}")
            continue
        if len(e["sides"]) > 2:  # non-manifold: joined sides must coincide, the rest are cut
            joined = [(x, y) for x, y in itertools.combinations(e["sides"], 2) if coincide(x, y)]
            if e["kind"] == "fold" and not joined:
                out.append(f"{e['id']}: fold with {len(e['sides'])} faces, but no two sides coincide in 2D")
            for x, y in joined:
                parent[find(x["face"])] = find(y["face"])
            continue
        s0, s1 = e["sides"]
        together = s0["island"] == s1["island"] and dist(s0["a"], s1["b"]) < LEN_TOL and dist(s0["b"], s1["a"]) < LEN_TOL
        if e["kind"] == "fold":
            if not together:
                out.append(f"{e['id']}: fold, but its sides do not coincide in 2D")
            if e["pair"]:
                out.append(f"{e['id']}: fold with pair {e['pair']}")
            parent[find(s0["face"])] = find(s1["face"])
        elif e["kind"] == "seam":
            if together and e["override"] != "force_cut":
                out.append(f"{e['id']}: seam, but its sides coincide in 2D")
        else:
            out.append(f"{e['id']}: two faces but kind {e['kind']}")
    for isl in u["islands"]:
        if len({find(f) for f in isl["faces"]}) != 1:
            out.append(f"{isl['id']}: faces are not connected through folds")
    return out


def coincide(x, y):
    return x["island"] == y["island"] and dist(x["a"], y["b"]) < LEN_TOL and dist(x["b"], y["a"]) < LEN_TOL


def pair_ids(e):
    """Pair IDs of an edge: ``pairs`` for 3+ faces, else ``pair``."""
    return list(e.get("pairs") or ([e["pair"]] if e.get("pair") else []))


def pair_problems(u, allow_hidden=False):
    out = []
    ids = Counter(p["id"] for p in u["pairs"])
    out += [f"{i}: pair ID used {n} times" for i, n in ids.items() if n != 1]
    by_edge = {e["id"]: e for e in u["edges"]}
    if sorted(i for e in u["edges"] for i in pair_ids(e)) != sorted(ids):
        out.append("edges and pairs do not match one to one")
    slits = {w.get("pair") for w in u["warnings"] if w["code"] in ("SLIT", "FLAP_AUTO_HIDDEN")}
    pts = points_by_face(u)
    for p in u["pairs"]:
        pid, flap = p["id"], p["flap"]
        base = p["edge"].split("#")[0]
        e = by_edge.get(base)
        if e is None or pid not in pair_ids(e) or (e["kind"] != "seam" and len(e["sides"]) == 2):
            out.append(f"{pid}: edge {p['edge']} is not a seam pointing back to it")
            continue
        if len(e["sides"]) > 2 and not p.get("key", "").startswith(base + "#"):
            out.append(f"{pid}: pair of non-manifold edge {base} needs key {base}#n, got {p.get('key')}")
        if len(p["sides"]) != 2 or p["sides"][0]["face"] == p["sides"][1]["face"]:
            out.append(f"{pid}: needs exactly two sides on different faces")
            continue
        if not {x["face"] for x in p["sides"]} <= {x["face"] for x in e["sides"]} or (
                len(e["sides"]) == 2 and sorted(x["face"] for x in p["sides"]) != sorted(x["face"] for x in e["sides"])):
            out.append(f"{pid}: sides differ from those of {e['id']}")
        if not isinstance(flap, dict) or flap["side"] not in (0, 1):
            out.append(f"{pid}: needs exactly one flap on side 0 or 1")
            continue
        if flap["hidden"] and not allow_hidden and pid not in slits:
            out.append(f"{pid}: flap hidden without an override")
        side = p["sides"][flap["side"]]
        if (flap["face"], flap["island"]) != (side["face"], side["island"]):
            out.append(f"{pid}: flap face/island disagree with side {flap['side']}")
        a, b, b2, a2 = map(np.array, flap["polygon"])
        if dist(a, side["a"]) > LEN_TOL or dist(b, side["b"]) > LEN_TOL:
            out.append(f"{pid}: flap base is not on side {flap['side']} ({flap['island']} face {flap['face']})")
        d = (b - a) / dist(a, b)
        right = np.array([d[1], -d[0]])
        h = [(a2 - a) @ right, (b2 - b) @ right]
        if min(h) <= 0:
            out.append(f"{pid}: flap points into its own face")
        if max(abs(x - flap["height_mm"]) for x in h) > 1e-6:
            out.append(f"{pid}: flap height measured {h}, reported {flap['height_mm']}")
        if not 0 < flap["height_mm"] <= u["settings"]["flap_width_mm"] + 1e-9:
            out.append(f"{pid}: flap height {flap['height_mm']} out of range")
        if (b2 - a2) @ d < 0.3 * dist(a, b) - 1e-6:
            out.append(f"{pid}: flap top shorter than 30% of its base")
        tri = Polygon(list(pts[side["face"]][1].values()))
        poly = Polygon(flap["polygon"])
        if not poly.is_valid or convex_overlap(flap["polygon"], tri) > AREA_TOL:
            out.append(f"{pid}: flap invalid or overlapping its own face {side['face']}")
    return out


def flap_overlap_problems(u):
    """Every real flap collision is recorded and warned about, and no other."""
    out = []
    warned = {w.get("pair") for w in u["warnings"] if w["code"] == "FLAP_OVERLAP"}
    for isl in u["islands"]:
        flaps = visible_flaps(u, isl["id"])
        polys = [Polygon(p["flap"]["polygon"]) for p in flaps]
        n = len(polys)
        hit = defaultdict(float)
        for i, j, area in overlapping(polys + [Polygon(t["points"]) for t in isl["triangles"]], 1e-9):
            if i < n:
                hit[i] = max(hit[i], area)
                if j < n:
                    hit[j] = max(hit[j], area)
        for i, p in enumerate(flaps):
            recorded = bool(p["flap"]["overlaps"])
            if hit[i] > 1e-3 and not (recorded or any(
                    q["flap"]["overlaps"] and convex_overlap(polys[i], polys[k]) > 1e-3
                    for k, q in enumerate(flaps) if k != i)):
                out.append(f"{p['id']}: flap overlaps by {hit[i]:g} mm2 in {isl['id']} but 'overlaps' is empty")
            if recorded and hit[i] == 0:
                out.append(f"{p['id']}: 'overlaps' recorded but nothing overlaps")
            if recorded and p["id"] not in warned:
                out.append(f"{p['id']}: overlap without a FLAP_OVERLAP warning")
    return out


def geometry_problems(u, V, F, s):
    return (area_problems(u, V, F, s) + face_problems(u, F) + length_problems(u, V, F, s)
            + overlap_problems(u) + fold_problems(u, V, F) + continuity_problems(u, F))


def check(problems):
    assert not problems, f"{len(problems)} problem(s):\n" + "\n".join(problems[:15])


# ==========================================================================
# Self-tests: the helpers accept a correct net and reject corrupted ones
# ==========================================================================

def reference_net(V, F, s, cut=()):
    """Tiny independent unfolder: BFS spanning tree, one flap per seam."""
    V, emap, pos = V * s, edge_map(F), {}
    links = defaultdict(list)
    for eid, (_, users) in emap.items():
        if len(users) == 2 and eid not in cut:
            for (f, a, b), (g, _, _) in (users, users[::-1]):
                links[f].append((g, a, b, eid))
    tree, islands = set(), []
    for root in range(len(F)):
        if root in pos:
            continue
        a, b, c = F[root].tolist()
        pos[root] = {a: np.zeros(2), b: np.array([dist(V[a], V[b]), 0.0])}
        pos[root][c] = apex(V, a, b, c, pos[root][a], pos[root][b])
        queue, faces = [root], [root]
        while queue:
            f = queue.pop(0)
            for g, a, b, eid in links[f]:
                if g not in pos:
                    c = next(x for x in F[g].tolist() if x not in (a, b))
                    pos[g] = {a: pos[f][a], b: pos[f][b], c: apex(V, b, a, c, pos[f][b], pos[f][a])}
                    tree.add(eid)
                    queue.append(g)
                    faces.append(g)
        islands.append(faces)
    home = {f: f"I{i + 1}" for i, faces in enumerate(islands) for f in faces}
    u = {"islands": [{"id": f"I{i + 1}", "faces": sorted(fs), "triangles": [
            {"face": f, "vertices": F[f].tolist(), "points": [pos[f][x].tolist() for x in F[f].tolist()]} for f in sorted(fs)]}
        for i, fs in enumerate(islands)], "edges": [], "pairs": [], "warnings": [], "settings": {"flap_width_mm": 5.0}}
    for eid, ((a, b), users) in emap.items():
        fold, angle, dihedral = expected_fold(V, F, users)
        sides = [{"island": home[f], "face": f, "a": pos[f][p].tolist(), "b": pos[f][q].tolist()} for f, p, q in users]
        e = {"id": eid, "vertices": [a, b], "length_mm": dist(V[a], V[b]), "kind": "fold" if eid in tree else "seam",
             "fold": fold, "visible": fold != "flat", "angle_deg": angle, "dihedral_deg": dihedral,
             "pair": None, "override": "force_cut" if eid in cut else None, "sides": sides}
        if eid not in tree:
            e["pair"] = f"P{len(u['pairs']) + 1:03d}"
            p, q = np.array(sides[0]["a"]), np.array(sides[0]["b"])
            d = (q - p) / dist(p, q)
            n = np.array([d[1], -d[0]])
            u["pairs"].append({"id": e["pair"], "edge": eid, "fold": fold, "angle_deg": angle,
                               "length_mm": e["length_mm"], "sides": copy.deepcopy(sides), "flap": {
                "side": 0, "face": sides[0]["face"], "island": sides[0]["island"], "hidden": False, "flipped": False,
                "polygon": [p.tolist(), q.tolist(), (q + 5 * n - 5 * d).tolist(), (p + 5 * n + 5 * d).tolist()],
                "height_mm": 5.0, "taper_deg": 45.0, "overlaps": []}})
        u["edges"].append(e)
    return u


def apex(V, a, b, c, pa, pb):
    """2D point of c, left of pa -> pb."""
    d3 = (V[b] - V[a]) / dist(V[a], V[b])
    along = float((V[c] - V[a]) @ d3)
    height = float(np.linalg.norm(V[c] - V[a] - along * d3))
    d = (pb - pa) / dist(pa, pb)
    return pa + along * d + height * np.array([-d[1], d[0]])


@pytest.fixture
def ref():
    V, F = sample_meshes.cube()
    return reference_net(V, F, 40.0), V, F, 40.0


def test_self_helpers_accept_correct_net(ref):
    check(geometry_problems(*ref) + pair_problems(ref[0]))


def test_self_overlap_ignores_float_noise_but_not_thin_overlaps():
    rng = np.random.default_rng(7)
    a, c = np.array([0.0, 0.0]), np.array([250.0, 150.0])
    for _ in range(50):
        noise = rng.normal(scale=1e-14, size=(2, 2))
        t1 = [a, [250.0, 0.0], c]
        t2 = [a + noise[0], c + noise[1], [0.0, 150.0]]
        assert convex_overlap(t1, t2) < 1e-9
        assert overlapping([t1, t2]) == []
    shift = np.array([0.0, 0.01])  # push t2 0.01 mm across the shared diagonal into t1
    t2 = [a - shift, c - shift, [0.0, 150.0]]
    area = convex_overlap([a, [250.0, 0.0], c], t2)
    assert area > AREA_TOL and overlapping([[a, [250.0, 0.0], c], t2])
    assert area == pytest.approx(Polygon([a, [250.0, 0.0], c]).intersection(Polygon(t2)).area, rel=1e-6)
    sq = [[0, 0], [2, 0], [2, 2], [0, 2]]
    assert convex_overlap(sq, [[1, 1], [3, 1], [3, 3], [1, 3]]) == pytest.approx(1.0)
    assert convex_overlap(sq, [[2, 0], [4, 0], [4, 2]]) == 0.0
    assert convex_overlap(sq[::-1], [[0.5, 0.5], [1.5, 0.5], [1, 1.5]]) == pytest.approx(0.5)


def test_self_label_measurement(ref):
    u = ref[0]
    pl = {"island": "I1", "page": 1, "rotation": 90.0, "tx": 150.0, "ty": 30.0}
    lay = {"placements": [pl]}
    pair = u["pairs"][0]
    at = page_transform(pl)
    texts = []
    for i, x in enumerate(pair["sides"]):  # just inside each side, as a renderer would put it
        a, b = np.array(x["a"]), np.array(x["b"])
        d = (b - a) / dist(a, b)
        texts.append((pair["id"], at((a + b) / 2 + 2.0 * np.array([-d[1], d[0]]))))
    texts.append(("I1", at(u["islands"][0]["triangles"][0]["points"][0]) + 0.0))
    texts.append(("P999", (5.0, 5.0)))
    body = "".join(f'<text x="{x:.4f}" y="{297 - y:.4f}">{t}</text>' for t, (x, y) in texts)
    import tempfile
    from pathlib import Path
    path = Path(tempfile.mkdtemp()) / "s.svg"
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">'
                    + body + '<text x="2" y="290">' + u["pairs"][1]["id"] + "</text></svg>")
    found, problems = measure_labels(u, lay, [path], 297.0)
    assert found[1]["pairs"][pair["id"]] == [True, True] and found[1]["islands"] == {"I1": True}
    assert any("waste paper" in x and u["pairs"][1]["id"] in x for x in problems)
    assert any("P999" in x for x in problems)


def test_self_padding_uses_true_shapes():
    def ell(dx=0.0, dy=0.0, turn=False):
        pts = np.array([[0, 0], [130, 0], [130, 20], [20, 20], [20, 230], [0, 230]], float)
        if turn:
            pts = np.array([190.0, 250.0]) - pts  # turned 180 degrees
        tri = [pts[[0, 1, 2]], pts[[0, 2, 3]], pts[[0, 3, 4]], pts[[0, 4, 5]]]
        return [Polygon(t + [dx, dy]) for t in tri]
    a, b = ell(), ell(turn=True)          # interlocked: bboxes overlap, shapes 40 mm apart
    assert bounds(a)[2] > bounds(b)[0] and not padding_problems([("I1", a), ("I2", b)], 4.0)
    assert padding_problems([("I1", a), ("I2", b)], 40.5)
    near = ell(dx=133.0)                  # 3 mm right of the horizontal arm
    assert any("3 mm apart" in x for x in padding_problems([("I1", a), ("I2", near)], 4.0))
    noisy = ell(dx=130.0 + 1e-13)         # touching, with float noise
    assert padding_problems([("I1", a), ("I2", noisy)], 4.0)
    assert not padding_problems([("I1", a), ("I2", near)], 3.0)


def test_self_detects_mirrored_triangle(ref):
    t = ref[0]["islands"][0]["triangles"][0]
    t["points"] = [[-x, y] for x, y in t["points"]]
    assert any("mirrored" in p for p in face_problems(ref[0], ref[2]))


def test_self_detects_scaled_edge(ref):
    u, V, F, s = ref
    t = u["islands"][0]["triangles"][3]
    t["points"] = [[x * 1.00001, y * 1.00001] for x, y in t["points"]]
    assert length_problems(u, V, F, s)
    t["points"] = [[x * 1.01, y * 1.01] for x, y in t["points"]]
    assert area_problems(u, V, F, s)
    u2 = reference_net(V, F, s)
    side = u2["edges"][4]["sides"][1]
    side["b"] = [a + (b - a) * 1.00001 for a, b in zip(side["a"], side["b"])]
    assert any(p.startswith("E005 side 1") for p in length_problems(u2, V, F, s))


def test_self_detects_overlapping_triangles(ref):
    ts = ref[0]["islands"][0]["triangles"]
    ts[5]["points"] = [[x + 0.5, y + 0.5] for x, y in ts[0]["points"]]
    assert any("overlap" in p for p in overlap_problems(ref[0]))


def test_self_detects_wrong_fold_sign(ref):
    u, V, F, _ = ref
    for kind in ("fold", "seam"):
        bad = copy.deepcopy(u)
        e = next(e for e in bad["edges"] if e["kind"] == kind and e["fold"] == "mountain")
        e["fold"] = "valley"
        assert any(e["id"] in p for p in fold_problems(bad, V, F)), kind


def test_self_detects_missing_and_duplicate_face(ref):
    ts = ref[0]["islands"][0]["triangles"]
    ts[2] = copy.deepcopy(ts[1])
    text = " ".join(face_problems(ref[0], ref[2]))
    assert "appears 0 times" in text and "appears 2 times" in text


def test_self_detects_torn_fold(ref):
    e = next(e for e in ref[0]["edges"] if e["kind"] == "fold")
    e["sides"][0]["a"][0] += 0.01
    assert any(e["id"] in p and "coincide" in p for p in continuity_problems(ref[0], ref[2]))


def test_self_detects_bad_flaps(ref):
    u = ref[0]
    inward = copy.deepcopy(u)
    a, b, b2, a2 = map(np.array, inward["pairs"][0]["flap"]["polygon"])
    d = (b - a) / dist(a, b)
    inward["pairs"][0]["flap"]["polygon"] = [x.tolist() for x in (a, b, *(2 * (a + ((x - a) @ d) * d) - x for x in (b2, a2)))]
    assert any("own face" in p for p in pair_problems(inward))
    other = copy.deepcopy(u)
    other["pairs"][0]["flap"]["side"] = 1
    assert any("base" in p for p in pair_problems(other))
    dup = copy.deepcopy(u)
    dup["pairs"][1]["id"] = dup["pairs"][0]["id"]
    assert any("used 2 times" in p for p in pair_problems(dup))


def test_self_torus_is_demanding():
    """A naive net of the torus overlaps (the icosphere's happens not to)."""
    from conftest import source_mesh
    V, F = source_mesh("torus")
    u = reference_net(V, F, 40.0)
    assert len(u["islands"]) == 1 and overlap_problems(u)


def test_self_svg_measurement_applies_transforms():
    svg = ET.fromstring(
        '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 420 594">'
        '<g class="ruler" transform="translate(10,20) scale(2)"><line x1="0" y1="0" x2="50" y2="0"/></g>'
        '<path class="cut" transform="rotate(90)" d="M0 0 h10 V-20 z"/></svg>')
    segs = svg_segments(svg)
    assert segs[0][0] == pytest.approx((5, 10)) and segs[0][1] == pytest.approx((55, 10)) and "ruler" in segs[0][2]
    assert [dist(a, b) for a, b, _ in segs[1:]] == pytest.approx([5, 10, math.hypot(5, 10)])
    assert segs[1][1] == pytest.approx((0, 5))


def test_self_ruler_and_dash_checks():
    def sheet(gid="ruler-50mm-p2", length=50, y=580):
        return ET.fromstring(
            '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="594mm" viewBox="0 0 210 594">'
            '<style>.valley{stroke-dasharray:2.5 1.5}</style><g class="mountain" stroke-dasharray="4 1"><path d="M0 0H9"/>'
            '<path stroke-dasharray="none" d="M0 0H9"/></g><g class="valley"><path d="M0 0H9"/></g>'
            '<g class="ruler" id="ruler-50mm-p1" data-page="1"><path d="M10 280h50"/></g>'
            f'<g class="ruler" id="{gid}" data-page="2"><path d="M10 {y}h{length}"/></g></svg>')
    check(ruler_problems(sheet(), [1, 2], 297.0))
    for bad in (sheet(gid="ruler-50mm-p1"), sheet(length=49.9), sheet(y=280)):
        assert ruler_problems(bad, [1, 2], 297.0)
    assert ["~dashed" in names for _, _, names in svg_segments(sheet())][:3] == [True, False, True]


def test_self_pdf_measurement_applies_matrix_and_dash(tmp_path):
    from pypdf import PdfReader
    from reportlab.pdfgen.canvas import Canvas
    c = Canvas(str(tmp_path / "x.pdf"), pagesize=(210 * MM, 297 * MM))
    c.line(10 * MM, 15 * MM, 60 * MM, 15 * MM)
    c.saveState()
    c.translate(20 * MM, 100 * MM)
    c.rotate(90)
    c.scale(MM, MM)
    c.setDash([2.5, 1.5])
    c.line(0, 0, 30, 0)
    c.restoreState()
    c.rect(100 * MM, 100 * MM, 7 * MM, 9 * MM)
    c.save()
    reader = PdfReader(tmp_path / "x.pdf")
    segs = pdf_segments(reader.pages[0], reader)
    assert [dist(a, b) for a, b, _ in segs] == pytest.approx([50, 30, 7, 9, 7, 9], abs=1e-4)
    assert find_segment(segs, (20, 130), (20, 100))[0][2] == [2.5, 1.5] and segs[2][2] == []


def test_self_detects_bad_packing_and_unreported_flap_overlap(ref):
    u = ref[0]
    for p in u["pairs"]:
        p["flap"]["hidden"] = True
    box = bounds(footprint(u, "I1"))
    w, h = box[2:] - box[:2]
    pl = {"island": "I1", "page": 1, "rotation": 0.0, "tx": 10 - box[0], "ty": 22 - box[1],
          "x": 10.0, "y": 22.0, "w": w, "h": h, "locked": False}
    lay = {"paper": {"name": "A4"}, "padding_mm": 4.0, "placements": [pl], "pages": [{"number": 1, "islands": ["I1"]}]}
    u["islands"] = u["islands"][:1]
    check(packing_problems(u, lay))
    pl["ty"] -= 1
    pl["y"] -= 1
    assert any("furniture strip" in p for p in packing_problems(u, lay))
    pl["locked"] = True
    assert any("ON_FURNITURE" in p for p in packing_problems(u, lay))
    assert not packing_problems(u, {**lay, "warnings": [{"code": "ON_FURNITURE", "island": "I1"}]})
    pl["locked"] = False
    far = {**pl, "tx": pl["tx"] - 5, "x": pl["x"] - 5}
    assert any("printable area" in p for p in packing_problems(u, {**lay, "placements": [far]}))
    pl["tx"] += 1
    assert any("disagree" in p for p in packing_problems(u, lay))
    flap = u["pairs"][0]["flap"]
    flap["hidden"], flap["island"] = False, "I1"
    flap["polygon"] = u["islands"][0]["triangles"][0]["points"]
    assert any("'overlaps' is empty" in p for p in flap_overlap_problems(u))


# ==========================================================================
# 1-6: unfold invariants
# ==========================================================================

@pytest.fixture(params=ALL)
def unfolded(request, get_case):
    p = get_case(request.param)
    u = p.unfold_json()
    V, F = p.mesh()
    return p, u, V, F, mesh_scale(V, CASES[request.param])


def test_scale_matches_height(unfolded):
    p, u, V, F, s = unfolded
    assert u["scale"] == pytest.approx(s, rel=1e-12)
    assert u["mesh_hash"] == sha(p.paths.normalized) == p.state()["mesh_hash"]


def test_area_preserved(unfolded):
    _, u, V, F, s = unfolded
    check(area_problems(u, V, F, s))


def test_lengths_preserved(unfolded):
    _, u, V, F, s = unfolded
    check(length_problems(u, V, F, s))


def test_faces_once_and_not_mirrored(unfolded):
    _, u, V, F, _ = unfolded
    check(face_problems(u, F))


def test_no_overlap_in_island(unfolded):
    check(overlap_problems(unfolded[1]))


def test_fold_signs_and_angles(unfolded):
    _, u, V, F, _ = unfolded
    check(fold_problems(u, V, F))


def test_fold_continuity(unfolded):
    check(continuity_problems(unfolded[1], unfolded[3]))


def test_pairs_and_flaps(unfolded):
    check(pair_problems(unfolded[1]))


def test_flap_overlaps_are_reported(unfolded):
    check(flap_overlap_problems(unfolded[1]))


def test_islands_outline_bbox_order(unfolded):
    u, out = unfolded[1], []
    areas = []
    for n, isl in enumerate(u["islands"], 1):
        area = sum(signed_area(t["points"]) for t in isl["triangles"])
        areas.append(area)
        if isl["id"] != f"I{n}":
            out.append(f"island #{n} is called {isl['id']}")
        if abs(isl["area_mm2"] - area) > 1e-4:
            out.append(f"{isl['id']}: area_mm2 {isl['area_mm2']}, measured {area}")
        rings = [signed_area(r) for r in isl["outline"]]
        if abs(sum(rings) - area) > 1e-4:
            out.append(f"{isl['id']}: outline area {sum(rings)}, measured {area}")
        f0 = min(isl["faces"])
        tri = next(t for t in isl["triangles"] if t["face"] == f0)
        pt = dict(zip(tri["vertices"], tri["points"]))
        want = anchor_direction(pt, unfolded[3][f0])
        if abs((isl["anchor_deg"] - want + 180) % 360 - 180) > 1e-6:
            out.append(f"{isl['id']}: anchor_deg {isl['anchor_deg']}, measured {want}")
        box = bounds(footprint(u, isl["id"]))
        if np.abs(box - isl["bbox"]).max() > 1e-6 or np.abs(box[:2]).max() > 1e-6:
            out.append(f"{isl['id']}: bbox {isl['bbox']}, measured {box.tolist()}")
    if any(b > a + 1e-6 for a, b in zip(areas, areas[1:])):
        out.append(f"islands not sorted by descending area: {areas}")
    check(out)


def anchor_direction(points_of_vertex, face, rotation=0.0):
    """Degrees CCW of the 2D edge F[f0][0] -> F[f0][1], plus a page rotation."""
    a, b = (np.array(points_of_vertex[int(v)], float) for v in face[:2])
    return (math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) + rotation) % 360


def test_stats_agree_with_measurement(unfolded):
    _, u, V, F, s = unfolded
    st, kinds = u["stats"], Counter(e["kind"] for e in u["edges"])
    folds = Counter(e["fold"] for e in u["edges"] if e["kind"] == "fold")
    assert (st["faces"], st["islands"], st["seam_pairs"]) == (len(F), len(u["islands"]), kinds["seam"])
    assert {k: st["folds"][k] for k in ("mountain", "valley", "flat")} == {k: folds[k] for k in ("mountain", "valley", "flat")}
    assert st["area_3d_mm2"] == pytest.approx(area_3d(V, F) * s * s, abs=1e-4)
    assert st["area_2d_mm2"] == pytest.approx(area_3d(V, F) * s * s, abs=1e-4)
    assert st["max_edge_error_mm"] < LEN_TOL


def test_l_shape_concave_edge_is_valley(get_case):
    p = get_case("l_shape")
    u, (V, F) = p.unfold_json(), p.mesh()
    edges = {e["id"]: e for e in u["edges"]}
    concave = []
    for eid, ((a, b), users) in edge_map(F).items():
        # the only reflex corner of the source profile is (x, z) = (1, 1)
        if all(np.allclose(V[v][[0, 2]] - V[:, [0, 2]].min(axis=0), [1, 1]) for v in (a, b)):
            concave.append(eid)
    assert len(concave) == 1
    e = edges[concave[0]]
    assert (e["fold"], e["visible"]) == ("valley", True), e
    assert e["angle_deg"] == pytest.approx(90) and e["dihedral_deg"] == pytest.approx(270)
    others = {e["fold"] for eid, e in edges.items() if eid not in concave and e["visible"]}
    assert others == {"mountain"}


# ==========================================================================
# mesh_prep
# ==========================================================================

@each_case
def test_mesh_report_and_source_geometry(case, get_case):
    from conftest import source_mesh
    p = get_case(case)
    V, F = p.mesh()
    V0, F0 = source_mesh(case)
    rep = common.read_json(p.paths.mesh_report)
    assert len(F) == len(F0)
    assert area_3d(V, F) == pytest.approx(area_3d(V0, F0), rel=1e-9)
    assert volume_3d(V, F) == pytest.approx(abs(volume_3d(V0, F0)), rel=1e-9), "volume must be positive (outward normals)"
    assert (rep["vertices"], rep["faces"], rep["edges"]) == (len(V), len(F), len(edge_map(F)))
    assert rep["surface_area"] == pytest.approx(area_3d(V, F)) and rep["volume"] == pytest.approx(volume_3d(V, F))
    assert rep["watertight"] and rep["winding_consistent"] and rep["boundary_edges"] == []


@pytest.mark.parametrize("ext", ["stl", "glb"])
def test_other_formats_match_obj(ext, get_case, new_project, tmp_path):
    import trimesh
    V0, F0 = sample_meshes.l_shape()
    if ext == "glb":  # glTF is Y-up
        V0 = np.column_stack([V0[:, 0], V0[:, 2], -V0[:, 1]])
    src = tmp_path / f"model.{ext}"
    trimesh.Trimesh(V0, F0, process=False).export(src)
    p = new_project(f"l_{ext}", src, 60.0)
    p.prep()
    V, F = p.mesh()
    Vo, Fo = get_case("l_shape").mesh()
    assert (len(V), len(F)) == (len(Vo), len(Fo)), "vertices must be welded"
    assert area_3d(V, F) == pytest.approx(area_3d(Vo, Fo), rel=1e-6)
    assert volume_3d(V, F) == pytest.approx(volume_3d(Vo, Fo), rel=1e-6)
    assert np.ptp(V, axis=0) == pytest.approx(np.ptp(Vo, axis=0), abs=1e-6), "up axis"
    p.unfold()
    check(geometry_problems(p.read_unfold(), V, F, mesh_scale(V, 60.0)))
    assert sha(p.input_file) == p.input_hash


# ==========================================================================
# 7: persistence, joins
# ==========================================================================

def edge_of(u, eid):
    return next(e for e in u["edges"] if e["id"] == eid)


def pair_of(u, eid):
    return next(p for p in u["pairs"] if p["edge"] == eid)


def visible_fold(u):
    return next(e["id"] for e in u["edges"] if e["kind"] == "fold" and e["visible"])


def raises_code(code, fn):
    with pytest.raises(common.UnfoldError) as info:
        fn()
    assert info.value.code == code, f"expected {code}, got {info.value}"
    return info.value


def test_force_cut_persists_and_pair_ids_are_stable(clone):
    p = clone("cube")
    before = {x["edge"]: x["id"] for x in p.read_unfold()["pairs"]}
    original = p.paths.unfold.read_bytes()
    eid = visible_fold(p.read_unfold())
    st = p.state()
    st["overrides"]["edges"][eid] = "force_cut"
    st["my_note"] = {"keep": [1, 2]}
    st["settings"]["my_setting"] = "x"
    p.run("unfold", st)
    for attempt in ("first run", "re-run from file"):
        u = p.read_unfold()
        e = edge_of(u, eid)
        assert (e["kind"], e["override"], e["cut_reason"]) == ("seam", "force_cut", "force_cut"), attempt
        V, F = p.mesh()
        check(geometry_problems(u, V, F, u["scale"]) + pair_problems(u))
        now = {x["edge"]: x["id"] for x in u["pairs"]}
        assert {k: now[k] for k in now if k in before} == {k: before[k] for k in now if k in before}, attempt
        assert now[eid] not in before.values(), "a new seam must get a fresh pair ID"
        s = p.state()
        assert s["overrides"]["edges"] == {eid: "force_cut"}
        assert s["my_note"] == {"keep": [1, 2]} and s["settings"]["my_setting"] == "x"
        p.run("unfold")
    cut_id = now[eid]
    # the seam disappears and comes back with the same ID
    st = p.state()
    del st["overrides"]["edges"][eid]
    p.run("unfold", st)
    u = p.read_unfold()
    assert edge_of(u, eid)["kind"] == "fold"
    assert {x["edge"]: x["id"] for x in u["pairs"]} == before
    assert p.paths.unfold.read_bytes() == original, "removing the override must restore unfold.json byte for byte"
    st = p.state()
    st["overrides"]["edges"][eid] = "force_cut"
    p.run("unfold", st)
    assert pair_of(p.read_unfold(), eid)["id"] == cut_id
    reg = p.state()["pair_registry"]
    assert len(set(reg.values())) == len(reg)


def test_flip_and_hide_flap_persist(clone):
    p = clone("cube")
    first = p.read_unfold()["pairs"][0]
    eid, side = first["edge"], first["flap"]["side"]
    st = p.state()
    st["overrides"]["flaps"][eid] = {"flip_side": True, "hidden": False}
    p.run("unfold", st)
    p.run("unfold")
    u = p.read_unfold()
    flap = pair_of(u, eid)["flap"]
    assert (flap["side"], flap["flipped"]) == (1 - side, True)
    check(pair_problems(u))
    assert p.state()["overrides"]["flaps"][eid]["flip_side"] is True
    st = p.state()
    st["overrides"]["flaps"][eid] = {"flip_side": False, "hidden": True}
    p.run("unfold", st)
    p.run("unfold")
    u = p.read_unfold()
    flap = pair_of(u, eid)["flap"]
    assert (flap["side"], flap["flipped"], flap["hidden"]) == (side, False, True)
    assert [x["id"] for x in u["pairs"] if x["flap"]["hidden"]] == [first["id"]]
    check(pair_problems(u, allow_hidden=True))


def test_reset_clears_overrides_but_keeps_settings(clone, cli):
    p = clone("cube")
    base = p.read_unfold()
    st = p.state()
    st["my_note"] = "keep"
    eid = visible_fold(base)
    st["overrides"]["edges"][eid] = "force_cut"
    st["overrides"]["flaps"][base["pairs"][0]["edge"]] = {"flip_side": True}
    p.run("unfold", st)
    assert edge_of(p.read_unfold(), eid)["kind"] == "seam"
    code, out = cli("unfold", p.name, "--reset")
    assert code == 0 and out["ok"], out
    s = p.state()
    assert not common.has_overrides(s)
    assert s["settings"]["height_mm"] == 40.0 and s["my_note"] == "keep"
    u = p.read_unfold()
    assert all(e["override"] is None for e in u["edges"]) and not any(x["flap"]["flipped"] for x in u["pairs"])
    assert {x["edge"] for x in u["pairs"]} == {x["edge"] for x in base["pairs"]}
    assert s["pair_registry"] == {x["edge"]: x["id"] for x in u["pairs"]}


def incident(F, vertex):
    return [eid for eid, (key, _) in edge_map(F).items() if vertex in key]


def only_joined(F, joined):
    """Every edge has an explicit override, so the requested net is unambiguous."""
    return {eid: "force_join" if eid in joined else "force_cut" for eid in edge_map(F)}


def test_join_makes_fold_and_closing_a_cycle_is_rejected(clone):
    p = clone("tetrahedron")
    V, F = p.mesh()
    e1, e2, e3 = incident(F, 0)
    st = p.state()
    st["overrides"]["edges"] = only_joined(F, {e1, e2})
    p.run("unfold", st)
    u = p.read_unfold()
    assert {e["id"] for e in u["edges"] if e["kind"] == "fold"} == {e1, e2}
    assert edge_of(u, e1)["override"] == "force_join"
    check(geometry_problems(u, V, F, u["scale"]) + pair_problems(u))
    # three 60 degree corners cannot close up flat
    saved, unfolded_bytes = p.paths.state.read_bytes(), p.paths.unfold.read_bytes()
    st = p.state()
    st["overrides"]["edges"][e3] = "force_join"
    err = raises_code("JOIN_CYCLE", lambda: p.run("unfold", st))
    assert err.details.get("edge") in (e1, e2, e3)
    assert p.paths.state.read_bytes() == saved, "state.json changed by a failed command"
    assert p.paths.unfold.read_bytes() == unfolded_bytes, "unfold.json changed by a failed command"


def test_force_join_reroutes_automatic_cuts(clone):
    """Any single cube seam can be joined by moving another automatic cut."""
    p = clone("cube")
    V, F = p.mesh()
    for eid in [x["edge"] for x in p.read_unfold()["pairs"]]:
        st = p.state()
        st["overrides"]["edges"] = {eid: "force_join"}
        p.run("unfold", st)
        u = p.read_unfold()
        assert (edge_of(u, eid)["kind"], edge_of(u, eid)["override"]) == ("fold", "force_join")
        check(geometry_problems(u, V, F, u["scale"]) + pair_problems(u))


def test_join_with_overlap_is_rejected(clone):
    """A fan around an L notch corner covers more than 360 degrees, so it must overlap."""
    p = clone("l_shape")
    V, F = p.mesh()
    total = defaultdict(float)
    for tri in F.tolist():
        for i in range(3):
            a, b, c = (V[tri[(i + k) % 3]] for k in range(3))
            x, y = b - a, c - a
            total[tri[i]] += math.degrees(math.acos(x @ y / np.linalg.norm(x) / np.linalg.norm(y)))
    vertex = max(total, key=total.get)
    assert total[vertex] > 400
    fan = incident(F, vertex)
    st = p.state()
    st["overrides"]["edges"] = only_joined(F, set(fan[1:]))
    saved = p.paths.state.read_bytes()
    err = raises_code("JOIN_OVERLAP", lambda: p.run("unfold", st))
    assert err.details.get("edge") in fan
    assert p.paths.state.read_bytes() == saved


def test_open_mesh_boundary(new_project):
    p = new_project("open_box", open_box(), 40.0)
    p.unfold()
    u, (V, F) = p.read_unfold(), p.mesh()
    border = {eid for eid, (_, users) in edge_map(F).items() if len(users) == 1}
    assert {e["id"] for e in u["edges"] if e["kind"] == "boundary"} == border and len(border) == 4
    assert sorted(common.read_json(p.paths.mesh_report)["boundary_edges"]) == sorted(border)
    check(geometry_problems(u, V, F, u["scale"]) + pair_problems(u))
    saved = p.paths.state.read_bytes()
    st = p.state()
    st["overrides"]["edges"][min(border)] = "force_join"
    raises_code("JOIN_INVALID", lambda: p.run("unfold", st))
    assert p.paths.state.read_bytes() == saved


def test_failures_leave_state_untouched(clone):
    p = clone("cube")
    st = p.state()
    st["overrides"]["edges"][visible_fold(p.read_unfold())] = "force_cut"
    p.write_state(st)
    good = p.paths.state.read_bytes()
    V, F = p.mesh()
    common.write_normalized(p.paths.normalized, V * 1.5, F)
    raises_code("MESH_CHANGED", lambda: p.run("unfold"))
    assert p.paths.state.read_bytes() == good
    p.paths.state.write_bytes(b'{"version": 1, "over')
    raises_code("STATE_CORRUPT", lambda: p.run("unfold"))
    assert p.paths.state.read_bytes() == b'{"version": 1, "over'


# ==========================================================================
# Packing
# ==========================================================================

def placed(u, pl):
    """Footprint polygons of one placement in page mm, transformed by this test."""
    t = math.radians(pl["rotation"])
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    return [Polygon(np.array(q.exterior.coords)[:-1] @ R.T + [pl["tx"], pl["ty"]]) for q in footprint(u, pl["island"])]


def padding_problems(items, padding):
    """Exact distance between true footprints (faces + visible flaps) of islands on one page.

    ``items`` = [(island, [shapely polygons])]. Bounding boxes may overlap; only the
    polygons' distance counts. Polygon distance has no float-noise problem, unlike areas.
    """
    out = []
    pieces = [(name, q) for name, polys in items for q in polys]
    tree = STRtree([q for _, q in pieces])
    gaps = {}
    for i, (a, q) in enumerate(pieces):
        for j in tree.query(q.buffer(padding + 1e-3, join_style=2)):
            b, r = pieces[int(j)]
            if b != a:
                key = tuple(sorted((a, b)))
                gaps[key] = min(gaps.get(key, math.inf), q.distance(r))
    for (a, b), gap in sorted(gaps.items()):
        if gap < padding - 1e-6:
            out.append(f"{a} and {b} are {gap:g} mm apart, padding is {padding}")
    return out


def packing_problems(u, lay, margin=10.0):
    out = []
    W, H = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4)}[lay["paper"]["name"]]
    if sorted(p["island"] for p in lay["placements"]) != sorted(i["id"] for i in u["islands"]):
        out.append("islands are not placed exactly once each")
    by_page, auto = defaultdict(list), defaultdict(list)
    for p in lay["placements"]:
        polys = placed(u, p)
        box = bounds(polys)
        if np.abs(box - [p["x"], p["y"], p["x"] + p["w"], p["y"] + p["h"]]).max() > 1e-6:
            out.append(f"{p['island']}: x/y/w/h disagree with the measured box {box.tolist()}")
        warned = {w["code"] for w in lay.get("warnings", []) if w.get("island") == p["island"]}
        outside = (box[:2] < margin - 1e-6).any() or (box[2:] > np.array([W - margin, H - margin]) + 1e-6).any()
        on_strip = box[1] < margin + 12.0 - 1e-6
        if outside and not (p["locked"] and "OUT_OF_MARGIN" in warned):
            out.append(f"{p['island']} on page {p['page']}: box {box.tolist()} leaves the printable area"
                       + (" without an OUT_OF_MARGIN warning" if p["locked"] else ""))
        elif on_strip and not outside and not (p["locked"] and "ON_FURNITURE" in warned):
            out.append(f"{p['island']} on page {p['page']}: box {box.tolist()} enters the furniture strip"
                       + (" without an ON_FURNITURE warning" if p["locked"] else ""))
        by_page[p["page"]].append((p["island"], polys))
        if not p["locked"]:
            auto[p["page"]].append((p["island"], polys))
    for page, items in auto.items():
        out += [f"page {page}: {x}" for x in padding_problems(items, lay["padding_mm"])]
    for page, items in by_page.items():
        pieces = [(name, q) for name, polys in items for q in polys]
        for i, j, area in overlapping([q for _, q in pieces], group=[name for name, _ in pieces]):
            out.append(f"page {page}: {i} and {j} overlap by {area:g} mm2")
    listed = {g["number"]: sorted(g["islands"]) for g in lay["pages"]}
    if listed != {k: sorted(n for n, _ in v) for k, v in by_page.items()} or sorted(listed) != list(range(1, len(listed) + 1)):
        out.append("'pages' disagrees with 'placements'")
    return out


@each_case
def test_packing(case, get_case):
    p = get_case(case)
    lay = p.layout_json()
    check(packing_problems(p.read_unfold(), lay))
    assert (lay["paper"]["width_mm"], lay["paper"]["height_mm"], lay["margin_mm"]) == (210.0, 297.0, 10.0)
    assert lay["unfold_hash"] == sha(p.paths.unfold)
    assert not {w["code"] for w in lay["warnings"]} & {"OUT_OF_MARGIN", "ISLAND_OVERLAP", "LOCK_STALE"}


@pytest.mark.parametrize("padding", [4.0, 9.0])
def test_padding_between_islands(clone, padding):
    p = clone("cube")
    st = p.state()
    st["overrides"]["edges"] = {e["id"]: "force_cut" for e in p.read_unfold()["edges"] if e["visible"]}
    p.run("unfold", st)
    p.run("pack_layout", padding=padding)
    u, lay = p.read_unfold(), p.read_layout()
    assert len(u["islands"]) == 6 and max(len(g["islands"]) for g in lay["pages"]) > 1
    assert lay["padding_mm"] == p.state()["settings"]["padding_mm"] == padding
    check(packing_problems(u, lay))


def test_locked_island_stays_and_stale_lock_warns(clone):
    p = clone("house_big", "pack")
    u, lay = p.read_unfold(), p.read_layout()
    assert len(u["islands"]) > 1
    small = min(lay["placements"], key=lambda q: q["w"] * q["h"])
    faces = next(i["faces"] for i in u["islands"] if i["id"] == small["island"])
    x, y = 200.0 - small["w"], 287.0 - small["h"]  # top right corner of the printable area
    lock = {"faces": faces, "page": 1, "x": x, "y": y, "rotation": small["rotation"]}
    stale = {"faces": [0, len(p.mesh()[1]) - 1, 5], "page": 1, "x": 20.0, "y": 30.0, "rotation": 0.0}
    assert sorted(stale["faces"]) not in [sorted(i["faces"]) for i in u["islands"]]
    st = p.state()
    st["overrides"]["islands"] = [lock, stale]
    p.write_state(st)
    for attempt in (1, 2):
        result = p.run("pack_layout")
        lay = p.read_layout()
        got = next(q for q in lay["placements"] if q["island"] == small["island"])
        assert (got["page"], got["locked"]) == (1, True), f"run {attempt}"
        assert (got["x"], got["y"], got["rotation"] % 360) == pytest.approx((x, y, small["rotation"] % 360), abs=1e-6)
        assert [q["island"] for q in lay["placements"] if q["locked"]] == [small["island"]]
        check(packing_problems(u, lay))
        assert "LOCK_STALE" in {w["code"] for w in lay["warnings"]} & {w["code"] for w in result["warnings"]}
        assert p.state()["overrides"]["islands"] == [lock, stale], "locks (stale ones too) must be kept"


# ==========================================================================
# 8: SVG and PDF
# ==========================================================================

NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def numbers(text):
    return [float(x) for x in re.findall(NUM, text or "")]


def mat(a=1, b=0, c=0, d=1, e=0, f=0):
    return np.array([[a, c, e], [b, d, f], [0, 0, 1]], float)


def parse_transform(text):
    M = mat()
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = numbers(args)
        if name == "matrix":
            T = mat(*v)
        elif name == "translate":
            T = mat(e=v[0], f=v[1] if len(v) > 1 else 0)
        elif name == "scale":
            T = mat(a=v[0], d=v[-1])
        elif name == "rotate":
            t = math.radians(v[0])
            T = mat(math.cos(t), math.sin(t), -math.sin(t), math.cos(t))
            if len(v) == 3:
                T = mat(e=v[1], f=v[2]) @ T @ mat(e=-v[1], f=-v[2])
        else:
            raise AssertionError(f"unsupported SVG transform {name}")
        M = M @ T
    return M


def path_polylines(d):
    lines, cur, pos, start, cmd = [], [], (0.0, 0.0), (0.0, 0.0), None
    tokens = re.findall(rf"[A-Za-z]|{NUM}", d)
    i = 0
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        rel, c = cmd.islower(), cmd.upper()
        if c == "Z":
            cur.append(start)
            pos = start
            continue
        n = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}[c]
        v = [float(t) for t in tokens[i:i + n]]
        i += n
        ox, oy = pos if rel else (0.0, 0.0)
        if c == "H":
            new = (v[0] + ox, pos[1])
        elif c == "V":
            new = (pos[0], v[0] + oy)
        else:
            new = (v[-2] + ox, v[-1] + oy)
        if c in "MCSQTA":  # only straight pieces are measured
            cur = [new]
            lines.append(cur)
            if c == "M":
                start, cmd = new, "l" if rel else "L"
        else:
            cur.append(new)
        pos = new
    return lines


def svg_size(root):
    """(width mm, height mm, viewBox)."""
    sizes = []
    for key in ("width", "height"):
        m = re.fullmatch(rf"\s*({NUM})mm\s*", root.get(key) or "")
        assert m, f"svg {key}={root.get(key)!r} is not in mm"
        sizes.append(float(m.group(1)))
    return sizes[0], sizes[1], numbers(root.get("viewBox"))


def walk(root):
    """Yield (element, matrix to mm, names): classes/ids of it and its ancestors, plus
    "~dashed" when a stroke-dasharray (attribute, style or class rule) applies."""
    rules = {}
    for el in root.iter():
        if isinstance(el.tag, str) and el.tag.endswith("}style"):
            for selectors, body in re.findall(r"([^{}]+)\{([^}]*)\}", el.text or ""):
                for sel in selectors.split(","):
                    rules[sel.strip()] = body

    def dash_of(el):
        texts = [f"stroke-dasharray:{el.get('stroke-dasharray')}"] if el.get("stroke-dasharray") else []
        texts += [rules.get("." + c, "") for c in (el.get("class") or "").split()] + [el.get("style") or ""]
        found = [m for t in texts for m in re.findall(r"stroke-dasharray\s*:\s*([^;]+)", t)]
        return None if not found else any(x > 0 for x in numbers(found[-1]))

    w, h, box = svg_size(root)
    base = mat(a=w / box[2], d=h / box[3]) @ mat(e=-box[0], f=-box[1])

    def visit(el, M, names):
        M = M @ parse_transform(el.get("transform"))
        names = names | set((el.get("class") or "").split()) | ({el.get("id")} if el.get("id") else set())
        dashed = dash_of(el)
        if dashed is not None:
            names = names | {"~dashed"} if dashed else names - {"~dashed"}
        yield el, M, names
        for child in el:
            if isinstance(child.tag, str) and not child.tag.endswith(("defs", "clipPath")):
                yield from visit(child, M, names)

    yield from visit(root, base, frozenset())


def svg_segments(root):
    """[(start mm, end mm, names)] for all straight lines, y down."""
    out = []
    for el, M, names in walk(root):
        tag = el.tag.split("}")[-1]
        if tag == "line":
            polylines = [[(float(el.get("x1", 0)), float(el.get("y1", 0))), (float(el.get("x2", 0)), float(el.get("y2", 0)))]]
        elif tag in ("polyline", "polygon"):
            v = numbers(el.get("points"))
            pts = list(zip(v[::2], v[1::2]))
            polylines = [pts + pts[:1] if tag == "polygon" else pts]
        elif tag == "path":
            polylines = path_polylines(el.get("d"))
        else:
            continue
        for pts in polylines:
            q = [tuple((M @ [x, y, 1])[:2]) for x, y in pts]
            out += [(a, b, names) for a, b in zip(q, q[1:])]
    return out


def svg_texts(root):
    return ["".join(el.itertext()).strip() for el, _, _ in walk(root) if el.tag.endswith("}text")]


def pdf_segments(page, reader):
    """[(start mm, end mm, dash)] of all stroked straight lines, from the content stream, y up."""
    from pypdf.generic import ContentStream
    out = []

    def run(stream, resources, ctm):
        dash, stack, path, pos, start = [], [], [], None, None
        for args, op in ContentStream(stream, reader).operations:
            if op == b"q":
                stack.append((ctm, dash))
            elif op == b"Q":
                ctm, dash = stack.pop()
            elif op == b"cm":
                ctm = ctm @ mat(*map(float, args))
            elif op == b"d":
                dash = [float(x) for x in args[0]]
            elif op in (b"m", b"l"):
                new = tuple((ctm @ [float(args[0]), float(args[1]), 1])[:2] / MM)
                if op == b"l":
                    path.append((pos, new))
                else:
                    start = new
                pos = new
            elif op == b"c":
                pos = tuple((ctm @ [float(args[4]), float(args[5]), 1])[:2] / MM)
            elif op == b"re":
                x, y, w, h = map(float, args)
                q = [tuple((ctm @ [px, py, 1])[:2] / MM) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
                path += list(zip(q, q[1:] + q[:1]))
                pos = start = q[0]
            elif op == b"h":
                path.append((pos, start))
                pos = start
            elif op in (b"S", b"s", b"B", b"B*", b"b", b"b*"):
                if op in (b"s", b"b", b"b*"):
                    path.append((pos, start))
                out.extend((a, b, dash) for a, b in path)
                path = []
            elif op in (b"f", b"F", b"f*", b"n"):
                path = []
            elif op == b"Do":
                obj = resources["/XObject"][args[0]].get_object()
                if obj.get("/Subtype") == "/Form":
                    inner = ctm @ mat(*map(float, obj.get("/Matrix", [1, 0, 0, 1, 0, 0])))
                    run(obj, obj.get("/Resources", resources), inner)

    run(page.get_contents(), page["/Resources"].get_object(), mat())
    return out


class Segments(list):
    """List of (start, end, info) with its end points also as arrays, for fast lookup."""

    def __init__(self, items):
        super().__init__(items)
        self.p = np.array([s[0] for s in self], float).reshape(-1, 2)
        self.q = np.array([s[1] for s in self], float).reshape(-1, 2)


def find_segment(segs, a, b, tol=PRINT_TOL):
    """Segments joining a and b, in either direction."""
    segs = segs if isinstance(segs, Segments) else Segments(segs)

    def near(points, target):
        return np.hypot(points[:, 0] - target[0], points[:, 1] - target[1]) < tol

    hits = (near(segs.p, a) & near(segs.q, b)) | (near(segs.p, b) & near(segs.q, a))
    return [segs[i] for i in np.flatnonzero(hits)]


_PARSED: dict = {}


def parsed(path, kind, build):
    """Cache per exact file content, so a rewritten file is always parsed again."""
    key = (kind, path, sha(path))
    if key not in _PARSED:
        _PARSED[key] = build()
    return _PARSED[key]


def load_svg(path):
    """(root, segments) of an SVG file."""
    def build():
        root = ET.parse(path).getroot()
        return root, Segments(svg_segments(root))
    return parsed(path, "svg", build)


def load_pdf(path):
    """(reader, [segments of each page]) of a PDF file."""
    def build():
        from pypdf import PdfReader
        reader = PdfReader(path)
        return reader, [Segments(pdf_segments(page, reader)) for page in reader.pages]
    return parsed(path, "pdf", build)


def expected_lines(u, lay, page):
    """[(label, role, a, b)] in page mm (y up): cut sides, flap rims, flap bases, visible folds."""
    out = []
    for pl in (q for q in lay["placements"] if q["page"] == page):
        t = math.radians(pl["rotation"])
        R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])

        def at(p):
            return tuple(R @ np.array(p, float) + [pl["tx"], pl["ty"]])

        isl = pl["island"]
        paired = {(p["edge"].split("#")[0], x["face"]) for p in u["pairs"] for x in p["sides"]}
        for e in u["edges"]:
            # sides without a pair: two that coincide are a fold, any other is a cut
            free = [x for x in e["sides"] if (e["id"], x["face"]) not in paired and x["island"] == isl]
            while free:
                x = free.pop(0)
                mate = next((y for y in free if coincide(x, y)), None)
                if mate is None:
                    out.append((f"{e['id']} face {x['face']}", "cut", at(x["a"]), at(x["b"])))
                    continue
                free.remove(mate)
                if e["visible"] and e["fold"] != "flat":
                    out.append((e["id"], e["fold"], at(x["a"]), at(x["b"])))
        for p in u["pairs"]:
            for i, x in enumerate(p["sides"]):
                if x["island"] != isl:
                    continue
                flap = p["flap"]
                if i == flap["side"] and not flap["hidden"]:
                    q = [at(c) for c in flap["polygon"]]
                    if p["fold"] != "flat":
                        out.append((f"{p['id']} flap base", p["fold"], q[0], q[1]))
                    out += [(f"{p['id']} flap rim", "flap", q[k], q[(k + 1) % 4]) for k in (1, 2, 3)]
                else:
                    out.append((p["id"], "cut", at(x["a"]), at(x["b"])))
    return out


def sheets(p):
    return sorted(p.paths.output.glob("pattern_p*.svg"))


def ruler_problems(root, pages, H, segs=None):
    """One group id=ruler-50mm-pN, class ruler, data-page=N per page, with a line of exactly 50 mm."""
    out = []
    groups = {el.get("id"): el for el in root.iter() if (el.get("id") or "").startswith("ruler-50mm")}
    if sorted(groups) != sorted(f"ruler-50mm-p{n}" for n in pages):
        out.append(f"ruler groups {sorted(groups)}, expected pages {pages}")
    ids = Counter(el.get("id") for el in root.iter() if el.get("id"))
    out += [f"duplicate id {i}" for i, n in ids.items() if n > 1]
    segs = svg_segments(root) if segs is None else segs
    for slot, n in enumerate(pages):
        gid = f"ruler-50mm-p{n}"
        if gid not in groups:
            continue
        if "ruler" not in (groups[gid].get("class") or "").split() or groups[gid].get("data-page") != str(n):
            out.append(f"{gid}: needs class ruler and data-page={n}")
        lines = [(a, b) for a, b, names in segs if gid in names]
        lengths = [dist(a, b) for a, b in lines]
        if sum(abs(x - 50.0) < 1e-6 for x in lengths) != 1 or max(lengths) > 50.0 + 1e-6:
            out.append(f"{gid}: needs one longest line of exactly 50 mm, longest are {sorted(lengths)[-3:]}")
        if any(not slot * H <= y <= (slot + 1) * H for line in lines for _, y in line):
            out.append(f"{gid}: not drawn on its own page")
    return out


def check_svg_sheets(p, W, H):
    p_pages = len(p.read_layout()["pages"])
    files = sheets(p)
    assert [f.name for f in files] == [f"pattern_p{i:02d}.svg" for i in range(1, p_pages + 1)]
    every = list(range(1, p_pages + 1))
    for path, pages in [(f, [i]) for i, f in enumerate(files, 1)] + [(p.paths.svg, every)]:
        n = len(pages)
        root, segs = load_svg(path)
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        w, h, box = svg_size(root)
        assert (w, h) == pytest.approx((W, H * n), abs=1e-6), path.name
        assert box == pytest.approx([0, 0, W, H * n], abs=1e-6), path.name
        check([f"{path.name}: {x}" for x in ruler_problems(root, pages, H, segs)])


def check_pdf_pages(p, W, H, margin=10.0):
    reader, page_segments = load_pdf(p.paths.pdf)
    assert len(reader.pages) == len(p.read_layout()["pages"])
    for n, page in enumerate(reader.pages, 1):
        box = [float(x) / MM for x in page.mediabox]
        assert box == pytest.approx([0, 0, W, H], abs=1e-3), f"page {n} MediaBox in mm"
        assert float(page.get("/UserUnit", 1)) == 1 and page.get("/Rotate", 0) == 0
        strip = [(a, b) for a, b, _ in page_segments[n - 1]
                 if margin - 0.01 <= min(a[1], b[1]) and max(a[1], b[1]) <= margin + 12.01 and abs(a[1] - b[1]) < 1e-3]
        assert any(abs(dist(a, b) - 50.0) < 1e-3 for a, b in strip), \
            f"page {n}: no 50 mm ruler line, strip lengths {sorted(round(dist(a, b), 3) for a, b in strip)[-5:]}"
        text = re.sub(r"\s+", " ", page.extract_text())
        assert "50 mm" in text, f"page {n}: no extractable '50 mm' in {text[:200]!r}"
    return reader


@each_case
def test_svg_size_and_ruler(case, get_case):
    p = get_case(case)
    p.export()
    check_svg_sheets(p, 210.0, 297.0)


@each_case
def test_pdf_size_and_ruler(case, get_case):
    p = get_case(case)
    p.export()
    check_pdf_pages(p, 210.0, 297.0)


@each_case
def test_printed_lines_at_true_scale(case, get_case):
    """Cut edges, folds and flaps sit where the layout says, in both SVG and PDF."""
    p = get_case(case)
    p.export()
    check(printed_line_problems(p))


def printed_line_problems(p):
    u, lay, out = p.read_unfold(), p.read_layout(), []
    _, page_segments = load_pdf(p.paths.pdf)
    for n, path in enumerate(sheets(p), 1):
        svg = Segments(((a[0], 297.0 - a[1]), (b[0], 297.0 - b[1]), names) for a, b, names in load_svg(path)[1])
        pdf = page_segments[n - 1]
        wanted = expected_lines(u, lay, n)
        assert wanted, f"page {n} is empty"
        for label, role, a, b in wanted:
            hits = find_segment(svg, a, b)
            if not any(role in names for _, _, names in hits):
                out.append(f"page {n} {label}: no SVG '{role}' line of {dist(a, b):.3f} mm there")
            if role != "cut" and any("cut" in names for _, _, names in hits):
                out.append(f"page {n} {label}: {role} line drawn as a cut in the SVG")
            solid = role in ("cut", "flap")
            if not any(role in names and ("~dashed" in names) != solid for _, _, names in hits):
                out.append(f"page {n} {label}: SVG '{role}' line must be {'solid' if solid else 'dashed (stroke-dasharray)'}")
            hits = find_segment(pdf, a, b)
            if not any(bool(dash) != solid for _, _, dash in hits):
                out.append(f"page {n} {label}: no {'solid' if solid else 'dashed'} PDF line of {dist(a, b):.3f} mm there")
    return out


@pytest.mark.parametrize("case", FOUR)
def test_print_shows_pair_ids_on_both_sides(case, get_case):
    p = get_case(case)
    result = p.export()
    omitted = {w.get("pair") for w in result["warnings"] if w["code"] == "LABEL_OMITTED"}
    words = Counter()
    for path in sheets(p):
        for text in svg_texts(ET.parse(path).getroot()):
            words.update(re.findall(r"\b[EPI]\d+\b", text))
    for pair in p.read_unfold()["pairs"]:
        assert words[pair["id"]] >= 2 or pair["id"] in omitted, f"{pair['id']} printed {words[pair['id']]} time(s)"
    assert not [w for w in words if w.startswith("E")], "edge IDs must not be printed"


def test_letter_paper(clone):
    p = clone("cube")
    p.run("pack_layout", paper="Letter")
    p.run("export_print")
    assert p.read_layout()["paper"]["name"] == p.state()["settings"]["paper"] == "Letter"
    check(packing_problems(p.read_unfold(), p.read_layout()))
    check_svg_sheets(p, 215.9, 279.4)
    check_pdf_pages(p, 215.9, 279.4)


def test_previews(get_case):
    from PIL import Image
    p = get_case("l_shape")
    p.render()
    pages = sorted(p.paths.work.glob("page_*.png"))
    assert len(pages) == len(p.read_layout()["pages"])
    with Image.open(pages[0]) as im:
        assert im.size == pytest.approx((210 / 25.4 * 150, 297 / 25.4 * 150), abs=2)


def test_stale_layout_is_not_exported(clone):
    p = clone("cube", "pack")
    st = p.state()
    st["overrides"]["edges"][visible_fold(p.read_unfold())] = "force_cut"
    p.run("unfold", st)
    raises_code("LAYOUT_STALE", lambda: p.run("export_print"))


# ==========================================================================
# CLI, project.py, whole pipeline
# ==========================================================================

@pytest.fixture(scope="session")
def cli_project(cli, projects_root, tmp_path_factory):
    """l_shape driven through every script's CLI; returns (Project, source file, outputs)."""
    from conftest import Project
    src = tmp_path_factory.mktemp("src") / "ell.obj"
    src.write_text(sample_meshes.to_obj_text(*sample_meshes.l_shape()), encoding="utf-8")
    before, outs = sha(src), {}
    for script, *args in (("project", "new", "cli_l", src), ("mesh_prep", "cli_l"), ("unfold", "cli_l", "--height", 60),
                          ("pack_layout", "cli_l"), ("render_preview", "cli_l"), ("export_print", "cli_l")):
        code, out = cli(script, *args)
        assert code == 0 and out["ok"] is True, f"{script}: {out}"
        outs[script] = out
    return Project("cli_l"), src, before, outs


def test_cli_pipeline_and_input_unchanged(cli_project):
    p, src, before, outs = cli_project
    for script, out in outs.items():
        assert (out["script"], out["project"]) == (script, "cli_l")
        assert isinstance(out["summary"], dict) and isinstance(out["warnings"], list)
        for f in out["files"]:
            assert (p.root / f).is_file(), f"{script} lists missing file {f}"
    copy_ = p.root / p.state()["source_file"]
    assert sha(src) == before == sha(copy_), "input changed"
    assert not copy_.stat().st_mode & 0o222, "the copy in input/ must be read-only"
    assert p.state()["settings"]["height_mm"] == 60.0, "--height must be persisted"
    u, (V, F) = p.read_unfold(), p.mesh()
    check(geometry_problems(u, V, F, mesh_scale(V, 60.0)) + pair_problems(u) + packing_problems(u, p.read_layout()))


@each_case
def test_input_unchanged_after_pipeline(case, get_case):
    p = get_case(case)
    p.render()
    p.export()
    assert sha(p.input_file) == p.input_hash
    assert [f.name for f in p.paths.input.iterdir()] == [p.input_file.name]


def test_cli_errors_follow_protocol(cli, cli_project):
    code, out = cli("project", "new", "cli_l", cli_project[1])
    assert (code, out["ok"], out["error"]["code"]) == (1, False, "PROJECT_EXISTS")
    for script in ("mesh_prep", "unfold", "pack_layout", "render_preview", "export_print"):
        code, out = cli(script, "no_such_project")
        assert (code, out["ok"], out["error"]["code"]) == (1, False, "PROJECT_NOT_FOUND"), script


def test_project_seam_cli(clone, cli):
    p = clone("tetrahedron")
    _, F = p.mesh()
    e1, e2, e3 = incident(F, 0)
    st = p.state()
    st["overrides"]["edges"] = {eid: "force_cut" for eid in edge_map(F)}
    p.run("unfold", st)
    assert len(p.read_unfold()["islands"]) == 4
    for eid in (e1, e2):
        code, out = cli("project", "seam", p.name, "join", eid)
        assert code == 0, out
        assert edge_of(p.read_unfold(), eid)["kind"] == "fold"
        assert p.state()["overrides"]["edges"][eid] == "force_join"
    saved = p.paths.state.read_bytes()
    code, out = cli("project", "seam", p.name, "join", e3)
    assert (code, out["ok"], out["error"]["code"]) == (1, False, "JOIN_CYCLE")
    assert p.paths.state.read_bytes() == saved, "state.json changed by a rejected join"
    code, out = cli("project", "seam", p.name, "cut", e1)
    assert code == 0 and edge_of(p.read_unfold(), e1)["kind"] == "seam", out
    code, out = cli("project", "seam", p.name, "auto", e1)
    assert code == 0 and e1 not in p.state()["overrides"]["edges"], out


def test_project_flap_and_island(clone):
    main = importlib.import_module("project").main
    p = clone("cube", "pack")
    pair = p.read_unfold()["pairs"][0]
    assert main(["flap", p.name, "flip", pair["id"]]) == 0
    flap = pair_of(p.read_unfold(), pair["edge"])["flap"]
    assert (flap["side"], flap["flipped"]) == (1 - pair["flap"]["side"], True)
    assert p.read_layout()["unfold_hash"] == sha(p.paths.unfold), "flap must re-pack an existing layout"
    pl = p.read_layout()["placements"][0]
    x, y = 200.0 - pl["w"], 287.0 - pl["h"]
    assert main(["island", p.name, pl["island"], "--move", str(x), str(y)]) == 0
    p.run("pack_layout")
    got = next(q for q in p.read_layout()["placements"] if q["island"] == pl["island"])
    assert got["locked"] and (got["x"], got["y"]) == pytest.approx((x, y), abs=1e-6)
    check(packing_problems(p.read_unfold(), p.read_layout()))
    assert main(["island", p.name, pl["island"], "--unlock"]) == 0
    assert p.state()["overrides"]["islands"] == []


def test_project_qa_passes_good_and_catches_bad(clone):
    project = importlib.import_module("project")
    p = clone("cube", "pack")

    def qa():
        import contextlib
        import io
        import json
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            project.main(["qa", p.name])
        out = json.loads(buf.getvalue())
        return out["summary"] if "pass" in out.get("summary", {}) else out

    good = qa()
    assert good["pass"] is True, good
    u = p.read_unfold()
    for pt in u["islands"][0]["triangles"][0]["points"]:
        pt[0] *= 1.05
    common.write_json(p.paths.unfold, u)
    bad = qa()
    assert bad["pass"] is False, "qa trusts the reported numbers instead of measuring"
    assert any(i["severity"] == "error" for i in bad["issues"])


# ==========================================================================
# Regression tests from the independent review
# ==========================================================================

def project_cmd(*argv):
    """project.main in-process; returns (exit code, parsed stdout)."""
    import contextlib
    import io
    import json
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = importlib.import_module("project").main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


def qa_issues(name):
    code, out = project_cmd("qa", name)
    assert out["ok"], out
    return out["summary"]["issues"]


def tree_snapshot(root):
    return {q.relative_to(root).as_posix(): (sha(q), q.stat().st_mtime_ns) for q in sorted(root.rglob("*")) if q.is_file()}


@pytest.mark.parametrize("case", ["slab_49", "slab_50", "slab_51", "ring"])
def test_qa_finds_no_face_overlap(case, get_case):
    """Invariants for these cases run in the parametrized tests above; here qa must agree."""
    p = get_case(case)
    p.pack()
    bad = [i for i in qa_issues(p.name) if i["code"] == "FACE_OVERLAP"]
    assert not bad, bad[:5]


def island_faces(u, island_id):
    return sorted(next(i["faces"] for i in u["islands"] if i["id"] == island_id))


def test_lock_keeps_page_direction_after_height_change(new_project, cli):
    p = new_project("ring40", ring(), 40.0)
    p.unfold()
    u = p.read_unfold()
    assert len(u["islands"]) >= 3, "the ring needs at least 3 islands for this test"
    # pin the smallest island (I3 itself is too large for a page at 45 mm once pinned):
    # cut its outline, join its inside, so the face set survives the height change
    faces = island_faces(u, u["islands"][-1]["id"])
    for e in u["edges"]:
        own = [x["face"] in faces for x in e["sides"]]
        if any(own):
            action = "join" if all(own) and e["kind"] == "fold" else "cut"
            code, out = project_cmd("seam", p.name, action, e["id"])
            assert code == 0 and out["ok"], (e["id"], action, out)
    p.run("pack_layout")
    u = p.read_unfold()
    pinned = next(i["id"] for i in u["islands"] if sorted(i["faces"]) == faces)
    code, out = cli("project", "island", p.name, pinned, "--move", 15, 30, "--page", 3, "--rotate", 90)
    assert code == 0 and out["ok"], out
    _, F = p.mesh()

    def page_direction():
        u, lay = p.read_unfold(), p.read_layout()
        isl = next((i for i in u["islands"] if sorted(i["faces"]) == faces), None)
        assert isl is not None, f"pinned face set {faces} is gone"
        assert "anchor_deg" in isl, f"{isl['id']}: unfold.json has no anchor_deg"
        pl = next(q for q in lay["placements"] if q["island"] == isl["id"])
        f0 = min(faces)
        tri = next(t for t in isl["triangles"] if t["face"] == f0)
        return u, lay, pl, anchor_direction(dict(zip(tri["vertices"], tri["points"])), F[f0], pl["rotation"])

    u, lay, pl, before = page_direction()
    assert (pl["page"], pl["locked"]) == (3, True)
    assert (pl["x"], pl["y"], pl["rotation"] % 360) == pytest.approx((15, 30, 90), abs=1e-6)
    lock = next(x for x in p.state()["overrides"]["islands"] if sorted(x["faces"]) == faces)
    assert lock["anchor_angle"] % 360 == pytest.approx(before, abs=1e-6), "lock must store the page direction"
    code, out = cli("pack_layout", p.name, "--height", 45)
    assert code == 0 and out["ok"], out
    u, lay, pl, after = page_direction()
    assert u["scale"] == pytest.approx(mesh_scale(p.mesh()[0], 45.0), rel=1e-12)
    assert (pl["page"], pl["locked"]) == (3, True)
    assert (pl["x"], pl["y"]) == pytest.approx((15, 30), abs=1e-6)
    assert abs((after - before + 180) % 360 - 180) < 1e-6, f"anchor edge page direction {before} -> {after}"
    assert "LOCK_STALE" not in {w["code"] for w in lay["warnings"]}
    check(packing_problems(u, lay))


def test_lock_on_a_vanished_face_set_is_stale(new_project, cli):
    p = new_project("ring40s", ring(), 40.0)
    p.pack()
    faces = island_faces(p.read_unfold(), "I3")
    code, out = cli("project", "island", p.name, "I3", "--move", 15, 30, "--page", 3, "--rotate", 90)
    assert code == 0 and out["ok"], out
    locks = p.state()["overrides"]["islands"]
    code, out = cli("pack_layout", p.name, "--height", 45)
    assert code == 0 and out["ok"], out
    u, lay = p.read_unfold(), p.read_layout()
    assert p.state()["overrides"]["islands"] == locks, "the lock must be kept in state.json"
    still = next((i["id"] for i in u["islands"] if sorted(i["faces"]) == faces), None)
    if still is None:
        assert "LOCK_STALE" in {w["code"] for w in lay["warnings"]}
        assert not any(q["locked"] for q in lay["placements"]), "a stale lock was applied to another island"
    else:  # same pieces at 45 mm: then the lock must simply hold
        pl = next(q for q in lay["placements"] if q["island"] == still)
        assert pl["locked"] and (pl["page"], pl["x"], pl["y"]) == pytest.approx((3, 15, 30), abs=1e-6)
    check(packing_problems(u, lay))


def test_open_mesh_boundaries_are_printed_as_cuts(new_project):
    p = new_project("open_box_print", open_box(), 40.0)
    p.export()
    u = p.read_unfold()
    assert sum(e["kind"] == "boundary" for e in u["edges"]) == 4
    check(printed_line_problems(p))


def test_non_manifold_leftover_side_is_printed(new_project):
    p = new_project("fin_cube", finned_cube(), 40.0)
    p.export()
    u, (V, F) = p.read_unfold(), p.mesh()
    assert len(F) == 13
    fin_edge = next(eid for eid, (_, users) in edge_map(F).items() if len(users) == 3)
    e = edge_of(u, fin_edge)
    assert len(e["sides"]) == 3, e
    check(geometry_problems(u, V, F, u["scale"]) + pair_problems(u))
    lay = p.read_layout()
    lines = [x for g in lay["pages"] for x in expected_lines(u, lay, g["number"]) if x[0].startswith(fin_edge)]
    assert lines, f"{fin_edge}: no unpaired side expected, check the test"
    check(printed_line_problems(p))


def test_export_refuses_a_changed_mesh(clone):
    p = clone("l_shape", "pack")
    p.run("export_print")
    p.run("mesh_prep", up="y")
    assert p.state()["mesh_hash"] != sha(p.paths.normalized)
    before = tree_snapshot(p.paths.output)
    raises_code("MESH_CHANGED", lambda: p.run("export_print"))
    assert tree_snapshot(p.paths.output) == before, "export wrote files for an outdated pattern"


def test_qa_never_suggests_hiding_tiny_flaps(new_project):
    p = new_project("tiny_cube", sample_meshes.cube(), 4.0)
    p.unfold()
    issues = qa_issues(p.name)
    tiny = [i for i in issues if i["code"] == "TINY_FLAP"]
    assert tiny, "a 4 mm cube must have tiny flaps"
    hide = [i for i in issues if re.search(r"/edit-flap\s+\S+\s+hide", i.get("suggestion") or "")]
    assert not hide, hide[:3]
    for i in tiny:
        text = i.get("suggestion") or ""
        assert re.search(r"--flap-width|--height|/edit-seam\s+\S+\s+join", text), i


def test_status_has_no_next_step_after_clean_export(get_case):
    p = get_case("cube")
    p.render()
    p.export()
    code, out = project_cmd("status", p.name)
    assert code == 0 and out["ok"], out
    assert out["summary"]["next_step"] is None, out["summary"]


def test_render_after_edit_is_fast(clone, capsys):
    import time
    p = clone("icosphere", "pack")
    first = p.read_unfold()["pairs"][0]
    st = p.state()
    st["overrides"]["flaps"][first["edge"]] = {"flip_side": True}
    p.run("unfold", st)
    p.run("pack_layout")
    start = time.perf_counter()
    p.run("render_preview")
    took = time.perf_counter() - start
    with capsys.disabled():
        print(f"\n[timing] render_preview icosphere (320 faces) after an edit: {took:.2f} s")
    assert took < 6.0, f"render_preview took {took:.2f} s"


# ==========================================================================
# Pair and island labels (contract section 8, labels.json; qa label codes)
# ==========================================================================

LABEL_CASES = FOUR + ["icosphere", "uvsphere"]


def svg_text_anchors(root, H):
    """[(text, (x, y) page mm, y up)] from <text> x/y (or its first tspan) through all transforms."""
    out = []
    for el, M, _ in walk(root):
        if not el.tag.endswith("}text"):
            continue
        src = el if el.get("x") is not None else next((c for c in el if c.get("x") is not None), el)
        x, y = (numbers(src.get(k) or "0")[:1] or [0.0] for k in ("x", "y"))
        px, py = (M @ [x[0], y[0], 1])[:2]
        out.append(("".join(el.itertext()).strip(), (float(px), H - float(py))))
    return out


def point_in_convex(pt, poly, tol=1e-6):
    P = ring_of(poly)
    d = np.roll(P, -1, axis=0) - P
    return bool((d[:, 0] * (pt[1] - P[:, 1]) - d[:, 1] * (pt[0] - P[:, 0]) >= -tol * np.hypot(d[:, 0], d[:, 1])).all())


def page_transform(pl):
    t = math.radians(pl["rotation"])
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    return lambda p: R @ np.array(p, float) + [pl["tx"], pl["ty"]]


def measure_labels(u, lay, sheet_paths, H):
    """Printed labels per page, measured from the SVG sheets.

    Returns ({page: {"pairs": {pid: [side0, side1]}, "islands": {iid: True}}}, problems).
    A label counts for the side of its pair nearest to it, among sides on the island it sits on.
    """
    pairs = {p["id"]: p for p in u["pairs"]}
    found, out = {}, []
    for n, path in enumerate(sheet_paths, 1):
        page = found.setdefault(n, {"pairs": {}, "islands": {}})
        pieces = []  # (island, polygon on page)
        where = {}
        for pl in (q for q in lay["placements"] if q["page"] == n):
            at = page_transform(pl)
            where[pl["island"]] = at
            pieces += [(pl["island"], np.array([at(c) for c in ring_of(q)])) for q in footprint(u, pl["island"])]
        root = load_svg(path)[0]
        for text, pt in svg_text_anchors(root, H):
            for word in re.findall(r"\b[PI]\d+\b", text):
                home = {isl for isl, poly in pieces if point_in_convex(pt, poly, 1e-3)}
                if word.startswith("I"):
                    if word in where:
                        if word not in home:
                            out.append(f"page {n}: label {word} at {np.round(pt, 2).tolist()} is not on island {word}")
                        page["islands"][word] = True
                    continue
                pair = pairs.get(word)
                if pair is None:
                    out.append(f"page {n}: label {word} names no pair")
                    continue
                sides = [(i, x) for i, x in enumerate(pair["sides"]) if x["island"] in home and x["island"] in where]
                if not sides:
                    out.append(f"page {n}: label {word} at {np.round(pt, 2).tolist()} is on waste paper or on the wrong island")
                    continue

                def gap(item):
                    _, x = item
                    a, b = where[x["island"]](x["a"]), where[x["island"]](x["b"])
                    t = np.clip((np.array(pt) - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
                    return float(np.linalg.norm(a + t * (b - a) - pt))

                i, _ = min(sides, key=gap)
                page["pairs"].setdefault(word, [False, False])[i] = True
    return found, out


_LABEL_RUNS: dict = {}


def labels_on_print(p):
    """Export once per project (labels.json is the print variant), then measure the sheets.

    Returns (export result, unfold, layout, measured, problems, labels.json as written by that export).
    """
    if p.name not in _LABEL_RUNS:
        result = p.run("export_print")
        u, lay = p.read_unfold(), p.read_layout()
        labels = common.read_json(p.paths.work / "labels.json")
        measured, problems = measure_labels(u, lay, sheets(p), lay["paper"]["height_mm"])
        _LABEL_RUNS[p.name] = (result, u, lay, measured, problems, labels, sha(p.paths.layout))
    result, u, lay, measured, problems, labels, layout_hash = _LABEL_RUNS[p.name]
    return result, u, lay, measured, list(problems), labels, layout_hash


@pytest.mark.parametrize("case", LABEL_CASES)
def test_every_pair_is_labelled_on_its_island(case, get_case):
    p = get_case(case)
    p.pack()
    result, u, lay, measured, problems, labels, layout_hash = labels_on_print(p)
    explained = {w.get("pair") for w in result["warnings"] + lay.get("warnings", []) if w["code"] == "LABEL_OMITTED"}
    printed = defaultdict(lambda: [False, False])
    for page in measured.values():
        for pid, sides in page["pairs"].items():
            printed[pid] = [a or b for a, b in zip(printed[pid], sides)]
    for pair in u["pairs"]:
        got = printed[pair["id"]]
        if not any(got):
            problems.append(f"{pair['id']} ({pair['sides'][0]['island']}/{pair['sides'][1]['island']}): no ID on either side")
        elif not all(got) and pair["id"] not in explained:
            problems.append(f"{pair['id']}: side {got.index(False)} unlabelled without LABEL_OMITTED")
    for isl in u["islands"]:
        if not any(page["islands"].get(isl["id"]) for page in measured.values()):
            problems.append(f"{isl['id']}: island ID not printed")
    assert labels["layout_hash"] == layout_hash
    check(problems)


@pytest.mark.parametrize("case", LABEL_CASES)
def test_labels_json_matches_printed_svg(case, get_case):
    p = get_case(case)
    p.pack()
    _, u, lay, measured, _, labels, _ = labels_on_print(p)
    check(labels_json_problems(u, lay, measured, labels))


def labels_json_problems(u, lay, measured, labels):
    out = []
    pages = {int(k): v for k, v in labels["pages"].items()}
    if sorted(pages) != sorted(measured):
        out.append(f"labels.json pages {sorted(pages)}, printed pages {sorted(measured)}")
    for n, got in measured.items():
        said = pages.get(n, {})
        on_page = {pl["island"] for pl in lay["placements"] if pl["page"] == n}
        for pair in u["pairs"]:
            here = [x["island"] in on_page for x in pair["sides"]]
            if not any(here):
                continue
            want = [a and b for a, b in zip(got["pairs"].get(pair["id"], [False, False]), here)]
            claim = [bool(a) and b for a, b in zip(said.get("pairs", {}).get(pair["id"], {}).get("sides", [False, False]), here)]
            if want != claim:
                out.append(f"page {n} {pair['id']}: labels.json says {claim}, the SVG prints {want}")
        for iid in on_page:
            if bool(said.get("islands", {}).get(iid)) != bool(got["islands"].get(iid)):
                out.append(f"page {n} {iid}: labels.json says {said.get('islands', {}).get(iid)}, SVG {got['islands'].get(iid)}")
    return out


def test_uvsphere_height_gives_realistic_seams(get_case):
    p = get_case("uvsphere")
    u = p.unfold_json()
    shortest = min(x["length_mm"] for x in u["pairs"])
    assert shortest >= 5.0 - 1e-6, f"shortest seam {shortest} mm at {CASES['uvsphere']} mm height"


def test_qa_reports_every_unlabelled_pair(get_case):
    """At 40 mm the pole seams are ~2 mm; whatever stays unlabelled must fail qa."""
    p = get_case("uvsphere40")
    p.pack()
    _, u, lay, measured, _, labels, _ = labels_on_print(p)
    check(labels_json_problems(u, lay, measured, labels))
    said = defaultdict(lambda: [False, False])
    for page in labels["pages"].values():
        for pid, rec in page.get("pairs", {}).items():
            said[pid] = [a or bool(b) for a, b in zip(said[pid], rec.get("sides", [False, False]))]
    unlabelled = {x["id"] for x in u["pairs"] if not any(said[x["id"]])}
    code, out = project_cmd("qa", p.name)
    res = out["summary"]
    flagged = {i.get("pair") for i in res["issues"] if i["code"] == "PAIR_UNLABELED" and i["severity"] == "error"}
    assert flagged == unlabelled, f"labels.json leaves {sorted(unlabelled)} unlabelled, qa flags {sorted(flagged)}"
    if unlabelled:
        assert res["pass"] is False
    assert not {i["code"] for i in res["issues"]} & {"LABELS_NOT_RENDERED"}, "labels.json is fresh"


def test_qa_label_codes(clone):
    p = clone("house_big", "pack")
    p.run("export_print")
    path = p.paths.work / "labels.json"
    good = common.read_json(path)
    u = p.read_unfold()
    base = qa_issues(p.name)
    assert not {i["code"] for i in base} & {"PAIR_UNLABELED", "LABELS_NOT_RENDERED"}, base[:5]

    def entry(labels, pid, i):
        page = next(pl["page"] for pl in p.read_layout()["placements"]
                    if pl["island"] == next(x for x in u["pairs"] if x["id"] == pid)["sides"][i]["island"])
        rec = labels["pages"].setdefault(str(page), {"pairs": {}, "islands": {}})["pairs"].setdefault(pid, {"sides": [True, True], "methods": [None, None]})
        return rec

    def qa_with(labels):
        common.write_json(path, labels)
        code, out = project_cmd("qa", p.name)
        return out["summary"]

    whole = copy.deepcopy(good)
    victim = u["pairs"][0]["id"]
    for i in (0, 1):
        entry(whole, victim, i)["sides"][i] = False
    res = qa_with(whole)
    assert res["pass"] is False
    assert any(i["code"] == "PAIR_UNLABELED" and i["severity"] == "error" and i.get("pair") == victim for i in res["issues"]), res["issues"][:5]

    cross = next(x["id"] for x in u["pairs"] if x["sides"][0]["island"] != x["sides"][1]["island"])
    half = copy.deepcopy(good)
    entry(half, cross, 1)["sides"][1] = False
    res = qa_with(half)
    assert any(i["code"] == "PAIR_HALF_LABELED" and i["severity"] == "warning" and i.get("pair") == cross for i in res["issues"]), res["issues"][:5]
    assert not any(i["code"] == "PAIR_UNLABELED" and i.get("pair") == cross for i in res["issues"])

    stale = copy.deepcopy(good)
    stale["layout_hash"] = "0" * 64
    for labels in (stale, None):
        if labels is None:
            path.unlink()
            code, out = project_cmd("qa", p.name)
            res = out["summary"]
        else:
            res = qa_with(labels)
        assert any(i["code"] == "LABELS_NOT_RENDERED" for i in res["issues"]), res["issues"][:5]


def test_show_pairs_beyond_200(clone):
    p = clone("icosphere")
    st = p.state()
    st["overrides"]["edges"] = {e["id"]: "force_cut" for e in p.read_unfold()["edges"]}
    p.run("unfold", st)
    total = len(p.read_unfold()["pairs"])
    assert total > 200
    def listing(*extra):
        code, out = project_cmd("show", p.name, "pairs", *extra)
        assert code == 0 and out["ok"], out
        return out.get("items") or out["summary"]
    capped = listing()
    capped = capped if isinstance(capped, dict) and "items" in capped else {"items": capped}
    assert len(capped["items"]) == 200 and capped.get("total") == total, {k: v for k, v in capped.items() if k != "items"}
    full = listing("--all")
    ids = [x["id"] for x in (full["items"] if isinstance(full, dict) else full)]
    assert sorted(ids) == sorted(x["id"] for x in p.read_unfold()["pairs"]), f"--all returned {len(ids)} of {total}"


# ==========================================================================
# True-shape nesting (contract section 7)
# ==========================================================================

def thin_ell(arm=20.0, long=180.0, short=180.0, thickness=2.0):
    """Flat L plate in mm (height = thickness, so scale 1). Profile CCW in XY, extruded along +Z."""
    prof = [(0, 0), (short, 0), (short, arm), (arm, arm), (arm, long), (0, long)]
    n = len(prof)
    v = np.array([[x, y, 0.0] for x, y in prof] + [[x, y, thickness] for x, y in prof])
    fan = [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)]  # the L is star-shaped from corner 0
    f = [[a, c, b] for a, b, c in fan] + [[n + a, n + b, n + c] for a, b, c in fan]
    for i in range(n):
        j = (i + 1) % n
        f += [[i, j, n + j], [i, n + j, n + i]]
    f = np.array(f, dtype=np.int64)
    assert volume_3d(v, f) > 0
    return v, f


def min_bbox_area(polys):
    pts = np.vstack([ring_of(q) for q in polys])
    best = math.inf
    for deg in np.arange(0.0, 180.0, 0.25):
        t = math.radians(deg)
        q = pts @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]])
        best = min(best, float(np.prod(np.ptp(q, axis=0))))
    return best


def test_nesting_beats_bounding_boxes(new_project):
    """One thin L plate with equal arms (180 mm long, 20 mm wide): its top and bottom caps
    are L islands whose bbox (180 x 180 mm, larger at any other angle) exceeds half the
    printable area (190 x 253 mm), so no bbox packer can put both caps on one page.
    With equal arms the mirrored bottom cap is just a rotated L, and two Ls turned 180 degrees
    to each other interlock on one page with about 53 mm to spare, room enough for 5 mm flaps
    and 4 mm padding. Cuts between caps and walls are forced so each cap is its own island
    whatever strategy unfold picks; the 2 mm wall strips are small."""
    v, f = thin_ell()
    p = new_project("ell_plate", (v, f), 2.0)
    p.prep()
    V, F = p.mesh()
    normals = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    cap = np.abs(normals[:, 2]) > 0.5 * np.linalg.norm(normals, axis=1)
    cuts = {eid: "force_cut" for eid, (_, users) in edge_map(F).items() if len({bool(cap[x[0]]) for x in users}) == 2}
    st = p.state()
    st["overrides"]["edges"] = cuts
    p.run("unfold", st)
    p.run("pack_layout")
    u, lay = p.read_unfold(), p.read_layout()
    x0, y0, x1, y1 = common.printable_rect("A4", 10.0)
    half = (x1 - x0) * (y1 - y0) / 2
    big = [i["id"] for i in u["islands"] if min_bbox_area(footprint(u, i["id"])) > half]
    assert len(big) >= 2, "precondition: two islands whose bboxes cannot share a page"
    # precondition: an interlocked placement of the two caps exists (opposite corners, 90 deg turns)
    def corner_place(island, deg, corner):
        polys = [Polygon(ring_of(q) @ np.array([[math.cos(math.radians(deg)), math.sin(math.radians(deg))],
                                                  [-math.sin(math.radians(deg)), math.cos(math.radians(deg))]]))
                 for q in footprint(u, island)]
        bx = bounds(polys)
        shift = [x0 - bx[0], y0 - bx[1]] if corner == "low" else [x1 - bx[2], y1 - bx[3]]
        return [Polygon(ring_of(q) + shift) for q in polys]
    feasible = [(d1, d2) for d1 in (0, 90, 180, 270) for d2 in (0, 90, 180, 270)
                if not padding_problems([(big[0], corner_place(big[0], d1, "low")),
                                         (big[1], corner_place(big[1], d2, "high"))], lay["padding_mm"])]
    assert feasible, "precondition: the two caps should interlock on one page"
    check(packing_problems(u, lay))
    pages_of_big = {pl["page"] for pl in lay["placements"] if pl["island"] in big}
    assert len(lay["pages"]) < len(big) or len(pages_of_big) < len(big), \
        f"{len(lay['pages'])} pages; bbox-only packing needs at least {len(big)} for {big}"
    assert len(pages_of_big) == 1, f"the two L caps should interlock on one page, got pages {sorted(pages_of_big)}"


@pytest.mark.parametrize("case", ["ring", "torus"])
def test_packing_is_deterministic(case, clone):
    p = clone(case, "pack")
    first = p.paths.layout.read_bytes()
    p.run("pack_layout")
    assert p.paths.layout.read_bytes() == first, "re-running pack must give a byte-identical layout.json"


def test_pack_time_icosphere(clone, capsys):
    import time
    p = clone("icosphere")
    start = time.perf_counter()
    p.run("pack_layout")
    took = time.perf_counter() - start
    n = len(p.read_unfold()["islands"])
    with capsys.disabled():
        print(f"\n[timing] pack_layout icosphere (320 faces, {n} islands): {took:.2f} s")
    assert took < 20.0, f"pack_layout took {took:.2f} s for {n} islands"
    check(packing_problems(p.read_unfold(), p.read_layout()))
