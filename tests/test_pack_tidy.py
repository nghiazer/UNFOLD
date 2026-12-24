"""Tidy pages for whole parts (contract section 7): straight pieces, matching pieces together.

The islands are synthetic polygons turned by arbitrary angles, so the wanted result is known.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import subprocess
import sys

import numpy as np
import pytest
import shapely

import common
import pack_layout
from conftest import SCRIPTS

PAD = 4.0
MARGIN = 10.0

TRAPEZOID = [(0, 0), (90, 0), (70, 40), (20, 40)]             # mirror axis: x = 45
CHEVRON = [(0, 6), (60, 0), (120, 6), (95, 60), (60, 55), (25, 60)]   # bent bases, mirror axis: x = 60
RECT = [(0, 0), (70, 0), (70, 30), (0, 30)]
L_SHAPE = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]
TURNS = (13.0, 77.7, 141.2, 200.4, 266.1, 301.3, 340.9, 5.5)


def turned(poly, deg: float) -> np.ndarray:
    P = np.asarray(poly, dtype=float)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return P @ np.array([[c, s], [-s, c]])


def make_unfold(shapes, seam_source="parts") -> dict:
    """shapes = [(polygon, angle of its local frame, base edges with a flap)]."""
    islands, pairs, face = [], [], 0
    for k, (poly, deg, flaps) in enumerate(shapes):
        P = turned(poly, deg)
        tris = [shapely.get_coordinates(t)[:3] for t in shapely.get_parts(shapely.constrained_delaunay_triangles(
            shapely.Polygon(P)))]
        tris = [t if shapely.LinearRing(t).is_ccw else t[::-1] for t in tris]
        for e in flaps:
            a, b = P[e], P[(e + 1) % len(P)]
            u = (b - a) / np.linalg.norm(b - a)
            out = np.array([u[1], -u[0]]) * 5.0
            pairs.append({"id": f"P{len(pairs) + 1:03d}", "flap": {
                "island": f"I{k + 1}", "hidden": False,
                "polygon": np.array([a, b, b + out - 5 * u, a + out + 5 * u]).tolist()}})
        islands.append({"id": f"I{k + 1}", "faces": list(range(face, face + len(tris))), "anchor_deg": deg % 360.0,
                        "outline": [P.tolist()],
                        "triangles": [{"face": face + n, "points": t.tolist()} for n, t in enumerate(tris)]})
        face += len(tris)
    settings = {} if seam_source is None else {"seam_source": seam_source}
    return {"mesh_hash": "m", "settings": settings, "islands": islands, "pairs": pairs, "edges": []}


def pack(unfold: dict, locks=(), paper="A4") -> dict:
    return pack_layout.build_layout(unfold, {"overrides": {"islands": list(locks)}}, "h", paper, MARGIN, PAD)


def on_page(p: dict, pts) -> np.ndarray:
    c, s = math.cos(math.radians(p["rotation"])), math.sin(math.radians(p["rotation"]))
    return np.asarray(pts, dtype=float) @ np.array([[c, s], [-s, c]]) + (p["tx"], p["ty"])


def faces(unfold: dict, layout: dict) -> list[np.ndarray]:
    return [on_page(p, i["outline"][0]) for p, i in zip(layout["placements"], unfold["islands"])]


def shape_turn(p: dict, deg: float) -> float:
    """Page rotation of the original (unturned) polygon."""
    return (p["rotation"] + deg) % 360.0


def near(a: float, b: float, period: float = 360.0, tol: float = 1e-3) -> bool:
    return abs((a - b + period / 2) % period - period / 2) <= tol


def check_exact(unfold: dict, layout: dict, paper="A4", automatic_only=True) -> None:
    """Padding, printable area and furniture strip on the true polygons (no union involved)."""
    x0, y0, x1, y1 = common.printable_rect(paper, MARGIN)
    flaps: dict = {}
    for q in unfold["pairs"]:
        flaps.setdefault(q["flap"]["island"], []).append(q["flap"]["polygon"])
    prints = []
    for p, i in zip(layout["placements"], unfold["islands"]):
        rings = [on_page(p, r) for r in [t["points"] for t in i["triangles"]] + flaps.get(i["id"], [])]
        prints.append(shapely.multipolygons([shapely.Polygon(r) for r in rings]))
        if not p["locked"]:
            P = np.vstack(rings)
            assert P[:, 0].min() >= x0 - 1e-6 and P[:, 0].max() <= x1 + 1e-6
            assert P[:, 1].min() >= y0 - 1e-6 and P[:, 1].max() <= y1 + 1e-6
    for a in range(len(prints)):
        for b in range(a):
            pa, pb = layout["placements"][a], layout["placements"][b]
            if pa["page"] == pb["page"] and not (pa["locked"] and pb["locked"]):
                gap = min(shapely.distance(shapely.get_parts(prints[a])[:, None], shapely.get_parts(prints[b])[None]).ravel())
                assert gap >= PAD - 1e-5, (pa["island"], pb["island"], gap)


# -- straight pieces -------------------------------------------------------

@pytest.mark.parametrize("shape,axis", [(TRAPEZOID, 90.0), (CHEVRON, 90.0), (RECT, 90.0)])
@pytest.mark.parametrize("deg", TURNS[:4])
def test_symmetry_axis_is_parallel_to_the_page(shape, axis, deg):
    """The mirror axis (vertical in the unturned shape) ends up along x or y, flaps or not."""
    for flaps in ((), (0,), (0, 2)):
        layout = pack(make_unfold([(shape, deg, flaps)]))
        assert near(axis + shape_turn(layout["placements"][0], deg), 0.0, 90.0)


def test_rectangles_that_compete_are_judged_by_parallel_outline():
    """A square with a cut corner of 45 degrees: the square sides win over the diagonal, and a
    rounded square keeps its long straight sides parallel."""
    n = 5
    corner = [(20 + 20 * math.cos(math.radians(a)), 20 + 20 * math.sin(math.radians(a)))
              for a in np.linspace(180, 270, n)]
    rounded = []
    for q in range(4):
        rounded += [tuple(v + (50, 50)) for v in turned(np.array(corner) - (50, 50), 90.0 * q)]
    for deg in TURNS[:4]:
        rings = [turned(rounded, deg)]
        angle, w, h = pack_layout._own_axis(rings, rings[0])
        assert near(angle + deg, 0.0, 90.0)
        assert w == pytest.approx(100, abs=1e-6) and h == pytest.approx(100, abs=1e-6)


def test_smallest_angle_breaks_a_tie():
    hexagon = [(30 * math.cos(math.radians(a)), 30 * math.sin(math.radians(a))) for a in range(7, 367, 60)]
    angle, _, _ = pack_layout._own_axis([np.array(hexagon)], np.array(hexagon))
    edges = [math.degrees(math.atan2(*(np.roll(hexagon, -1, axis=0) - hexagon)[k][::-1])) for k in range(6)]
    assert angle == pytest.approx(min(-e % 90.0 for e in edges), abs=1e-5)


def test_only_the_four_turns_are_used():
    shapes = [(s, t, (0,)) for s, t in zip([TRAPEZOID, L_SHAPE, RECT, CHEVRON] * 2, TURNS)]
    unfold = make_unfold(shapes)
    for p, (_, deg, _) in zip(pack(unfold)["placements"], shapes):
        assert near(shape_turn(p, deg), 0.0, 90.0), p


def test_another_angle_only_when_none_of_the_four_fits():
    strip = [(0, 0), (300, 0), (300, 8), (0, 8)]              # longer than the page, fits diagonally
    shapes = [(strip, 0.0, ()), (RECT, 31.0, ()), (strip, 100.0, ())]
    unfold = make_unfold(shapes)
    layout = pack(unfold)
    assert layout["warnings"] == []
    a, r, b = layout["placements"]
    assert near(shape_turn(r, 31.0), 0.0, 90.0)
    assert not near(a["rotation"], 0.0, 90.0, tol=5.0)
    assert near(shape_turn(a, 0.0), shape_turn(b, 100.0), 180.0, tol=0.01)      # matching pieces: same odd angle
    check_exact(unfold, layout)


def test_an_island_too_big_for_the_page_still_warns():
    layout = pack(make_unfold([([(0, 0), (400, 0), (400, 300), (0, 300)], 0.0, ()), (RECT, 10.0, ())]))
    assert [w["code"] for w in layout["warnings"]] == ["OUT_OF_MARGIN"]
    assert layout["placements"][0]["page"] != layout["placements"][1]["page"]


# -- families --------------------------------------------------------------

def items_of(unfold: dict) -> list:
    x0, y0, x1, y1 = common.printable_rect("A4", MARGIN)
    items = pack_layout._load_items(unfold)
    pack_layout._tidy_items(unfold, items, x1 - x0, y1 - y0)
    return items


def test_families_need_the_same_area_and_the_same_rectangle():
    def scaled(poly, x, y=1.0):
        return [(a * x, b * y) for a, b in poly]

    shapes = [(RECT, 10.0, ()), (scaled(RECT, 1.004), 50.0, (1,)),            # within 0.5 %
              (scaled(RECT, 1.02), 80.0, ()),                                 # rectangle and area 2 % off
              (scaled(RECT, 1.25, 0.8), 0.0, ()),                             # same area, other rectangle
              ([(0, 0), (70, 0), (70, 30), (35, 20), (0, 30)], 20.0, ())]     # same rectangle, other area
    fam = [i.family for i in items_of(make_unfold(shapes))]
    assert fam[0] == fam[1]
    assert len(set(fam)) == 4


def test_families_stay_together_with_the_same_turn():
    """Shuffled matching pieces in arbitrary local frames: one page per family where that is
    enough, every member turned the same way and in line with another one."""
    kinds = [CHEVRON, L_SHAPE, TRAPEZOID]
    shapes = [(kinds[k % 3], (37.0 * k) % 360.0, (0,)) for k in range(12)]
    unfold = make_unfold(shapes)
    layout = pack(unfold)
    P = faces(unfold, layout)
    for kind in range(3):
        mine = [k for k in range(12) if k % 3 == kind]
        assert len({layout["placements"][k]["page"] for k in mine}) == 1
        for k in mine:
            assert near(shape_turn(layout["placements"][k], shapes[k][1]), shape_turn(layout["placements"][mine[0]], shapes[mine[0]][1]))
            lo = P[k].min(0)
            others = [P[j].min(0) for j in mine if j != k]
            assert any(np.abs(lo - o).min() < 1e-3 for o in others)
    check_exact(unfold, layout)


def test_flaps_do_not_push_matching_pieces_out_of_line():
    unfold = make_unfold([(RECT, 20.0 * k, (k % 4,)) for k in range(6)])
    layout = pack(unfold)
    corners = np.array([p.min(0) for p in faces(unfold, layout)])
    assert len(layout["pages"]) == 1
    for k, c in enumerate(corners):                                           # the faces, not the boxes, share a line
        assert (np.abs(np.delete(corners, k, 0) - c) < 1e-6).any()


def test_symmetric_faces_are_compared_by_their_flaps():
    """A rectangle looks the same after half a turn: the flap decides which turn is the same."""
    unfold = make_unfold([(RECT, 40.0 * k, (0,)) for k in range(5)])
    turns = [shape_turn(p, 40.0 * k) for k, p in enumerate(pack(unfold)["placements"])]
    assert all(near(t, turns[0]) for t in turns)


# -- quality order ---------------------------------------------------------

def quality(*pages) -> tuple:
    """pages = lists of (family, turn, row, column)."""
    grid = pack_layout.Grid(10, 22, 190, 265, 2.0, PAD)
    out = []
    for n, cells in enumerate(pages, 1):
        pg = pack_layout.Page(n, grid)
        pg.cells = [(f, f, t, r, c) for f, t, r, c in cells]
        out.append(pg)
    return pack_layout._tidy_quality(out, grid)


def test_quality_order():
    tidy = quality([(0, 0.0, 0, 0), (0, 0.0, 0, 9)], [(1, 0.0, 0, 0), (1, 0.0, 9, 0)])
    loose = quality([(0, 0.0, 0, 0), (0, 0.0, 3, 9)], [(1, 0.0, 0, 0), (1, 0.0, 9, 0)])
    mixed = quality([(0, 0.0, 0, 0), (0, 90.0, 0, 9)], [(1, 0.0, 0, 0), (1, 0.0, 9, 0)])
    spread = quality([(0, 0.0, 0, 0), (1, 0.0, 0, 9)], [(0, 0.0, 0, 0), (1, 0.0, 9, 0)])
    more = quality([(0, 0.0, 0, 0)], [(1, 0.0, 0, 0)], [(2, 0.0, 0, 0)])
    assert tidy < loose < mixed < spread < more
    assert quality([(0, 0.0, 0, 0)], [(0, 90.0, 0, 0)])[2] == 0               # other pages may turn the family


def test_no_more_pages_than_free_packing_here():
    shapes = [(s, 17.0 * k, (0,)) for k, s in enumerate([CHEVRON] * 6 + [TRAPEZOID] * 6 + [RECT] * 6)]
    assert len(pack(make_unfold(shapes))["pages"]) <= len(pack(make_unfold(shapes, "auto"))["pages"])


# -- unchanged rules -------------------------------------------------------

def test_locks_are_honoured_exactly():
    shapes = [(RECT, 33.0 * k, (0,)) for k in range(6)]
    unfold, free = make_unfold(shapes), make_unfold(shapes, "auto")
    locks = [{"faces": unfold["islands"][1]["faces"], "page": 2, "x": 61.5, "y": 77.25, "anchor_angle": 12.0},
             {"faces": unfold["islands"][4]["faces"], "page": 1, "x": 20.0, "y": 15.0, "rotation": 45.0},
             {"faces": [999], "page": 1, "x": 0.0, "y": 0.0, "rotation": 0.0}]
    layout, plain = pack(unfold, locks), pack(free, locks)
    for k in (1, 4):
        p = layout["placements"][k]
        assert p["locked"] and p == plain["placements"][k]
    assert (layout["placements"][1]["x"], layout["placements"][1]["y"]) == (61.5, 77.25)
    assert [w["code"] for w in layout["warnings"]] == [w["code"] for w in plain["warnings"]] == ["LOCK_STALE", "ON_FURNITURE"]
    assert all(near(shape_turn(p, 33.0 * k), 0.0, 90.0) for k, p in enumerate(layout["placements"]) if not p["locked"])
    check_exact(unfold, layout)


def test_new_pieces_line_up_with_a_locked_one():
    shapes = [(TRAPEZOID, 50.0 * k, ()) for k in range(3)]
    unfold = make_unfold(shapes)
    lock = {"faces": unfold["islands"][0]["faces"], "page": 1, "x": 30.0, "y": 60.0, "rotation": 0.0}
    layout = pack(unfold, [lock])
    corners = [p.min(0) for p in faces(unfold, layout)]
    assert {p["page"] for p in layout["placements"]} == {1}
    assert all(near(shape_turn(p, 50.0 * k), 0.0) for k, p in enumerate(layout["placements"]))
    assert all(np.abs(c - corners[0]).min() <= pack_layout.PROBE_RES_MM / 2 for c in corners[1:])


def test_all_islands_locked():
    unfold = make_unfold([(RECT, 0.0, ())])
    layout = pack(unfold, [{"faces": unfold["islands"][0]["faces"], "page": 3, "x": 50, "y": 50, "rotation": 7.0}])
    assert len(layout["pages"]) == 3 and layout["placements"][0]["rotation"] == 7.0


def test_deterministic_across_processes():
    unfold = make_unfold([(s, 23.0 * k, (0,)) for k, s in enumerate([CHEVRON, RECT, L_SHAPE] * 3)])
    here = hashlib.sha256(json.dumps(pack(unfold)).encode()).hexdigest()
    assert here == hashlib.sha256(json.dumps(pack(copy.deepcopy(unfold))).encode()).hexdigest()
    code = ("import sys, json, hashlib; sys.path.insert(0, sys.argv[1]); import pack_layout as p; "
            "l = p.build_layout(json.load(sys.stdin), {'overrides': {'islands': []}}, 'h', 'A4', 10.0, 4.0); "
            "print(hashlib.sha256(json.dumps(l).encode()).hexdigest())")
    for seed in ("1", "2"):
        out = subprocess.run([sys.executable, "-c", code, str(SCRIPTS)], input=json.dumps(unfold).encode(),
                             capture_output=True, env={**os.environ, "PYTHONHASHSEED": seed}, check=True)
        assert out.stdout.decode().strip() == here


def test_letter_paper_and_padding():
    unfold = make_unfold([(s, 23.0 * k, (0, 1)) for k, s in enumerate([CHEVRON, RECT, L_SHAPE, TRAPEZOID] * 3)])
    check_exact(unfold, pack(unfold, paper="Letter"), paper="Letter")


def test_other_modes_never_reach_the_tidy_code(monkeypatch):
    shapes = [(s, 23.0 * k, (0,)) for k, s in enumerate([CHEVRON, RECT, L_SHAPE])]

    def boom(*a, **k):
        raise AssertionError("tidy code used")

    for name in ("_tidy_items", "_tidy_run", "_tidy_search", "_own_axis", "_snap_faces", "_line_up"):
        monkeypatch.setattr(pack_layout, name, boom)
    layouts = [pack(make_unfold(shapes, m)) for m in (None, "auto", "uv", "material")]
    no_settings = make_unfold(shapes)
    del no_settings["settings"]
    layouts.append(pack(no_settings))
    assert all(x == layouts[0] for x in layouts)
    with pytest.raises(AssertionError, match="tidy code used"):
        pack(make_unfold(shapes))


def test_run_packs_a_project_and_a_failure_changes_nothing(clone, monkeypatch):
    project = clone("house")
    project.unfold()
    data = project.read_unfold()
    data["settings"]["seam_source"] = "parts"
    project.paths.unfold.write_text(json.dumps(data), encoding="utf-8")
    res = project.run("pack_layout")
    assert res["summary"]["islands"] == len(data["islands"])
    files = (project.paths.state, project.paths.unfold, project.paths.layout)
    before = [f.read_bytes() for f in files]
    project.run("pack_layout")
    assert [f.read_bytes() for f in files] == before

    def boom(*a, **k):
        raise RuntimeError("broken")

    monkeypatch.setattr(pack_layout, "_tidy_search", boom)
    with pytest.raises(RuntimeError):
        project.run("pack_layout", padding=7.0)
    assert [f.read_bytes() for f in files] == before
