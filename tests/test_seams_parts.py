"""Whole parts, ``unfold.py --seams parts`` (contract section 6b).

Synthetic meshes only: surfaces of revolution with few sides, whose parts are known, plus the
UV cylinder of ``test_seams_uv``.
"""
from __future__ import annotations

import json
import math
from collections import Counter

import networkx as nx
import numpy as np
import pytest

import common
import sample_meshes
import unfold
from test_seams_uv import HEIGHT_MM, N_SIDES, charts_of, cylinder_obj, islands_by_chart

LANTERN = [(0.6, 0.0), (0.8, 0.3), (0.8, 1.4), (1.1, 1.6), (0.3, 2.0)]      # foot, body, eaves, roof


def lathe(profile, n: int, *, caps: bool = True):
    """Surface of revolution of (radius, z) points, bottom to top; radius 0 = a tip.  Outward CCW faces."""
    V, F, rings = [], [], []
    for r, z in profile:
        if r == 0:
            V.append((0.0, 0.0, z))
            rings.append([len(V) - 1] * n)
        else:
            rings.append(list(range(len(V), len(V) + n)))
            V += [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n), z) for k in range(n)]
    for lo, hi in zip(rings, rings[1:]):
        for k in range(n):
            a, b, c, d = lo[k], lo[(k + 1) % n], hi[(k + 1) % n], hi[k]
            F += [t for t in ((a, b, c), (a, c, d)) if len(set(t)) == 3]
    if caps:
        for ring, up in ((rings[0], False), (rings[-1], True)):
            if len(set(ring)) > 1:
                F += [(ring[0], ring[k], ring[k + 1]) if up else (ring[0], ring[k + 1], ring[k]) for k in range(1, n - 1)]
    return np.array(V), np.array(F)


def two_ribbons(bend_deg: float):
    """Two flat strips of 1 x 10 (two quads each) that share one short edge, folded there by ``bend_deg``."""
    t = math.radians(bend_deg)
    line = [(0.0, 0.0), (0.0, 5.0), (0.0, 10.0)]
    line += [(s * math.sin(t), 10.0 + s * math.cos(t)) for s in (5.0, 10.0)]
    V = [(x, y, z) for y, z in line for x in (0.0, 1.0)]
    F = [f for k in range(0, 8, 2) for f in ((k, k + 1, k + 3), (k, k + 3, k + 2))]
    return np.array(V), np.array(F)


def box_with_button(sides: int = 12, radius: float = 0.12, tip: float = 0.03):
    """Unit cube and, apart from it, a small flat cone, open below: far less than 1.2 % of the paper."""
    v, f = sample_meshes.cube()
    w, g = lathe([(radius, 0.0), (0.0, tip)], sides, caps=False)
    return np.vstack([v, w + [2.0, 0.0, 0.0]]), np.vstack([f, g + len(v)])


_counter = iter(range(1, 10_000))


@pytest.fixture
def build(new_project):
    """A prepared project from a mesh (vertices, faces); no UVs."""
    def make(mesh, height: float):
        p = new_project(f"parts{next(_counter)}", mesh, height)
        p.run("mesh_prep")
        return p
    return make


@pytest.fixture
def cylinder(new_project, tmp_path):
    def make(**kw):
        src = tmp_path / "cyl.obj"
        src.write_text(cylinder_obj(**kw), encoding="utf-8")
        p = new_project(f"partscyl{next(_counter)}", src, HEIGHT_MM)
        p.run("mesh_prep")
        return p
    return make


def planner(mesh, height: float, barriers=()):
    """A planner on the bare mesh, before any merge."""
    V, F = np.asarray(mesh[0], float), np.asarray(mesh[1], np.int64)
    geo = unfold.Geometry(V, F, height / float(np.ptp(V[:, 2])))
    x0, y0, x1, y1 = common.printable_rect("A4", 10.0)
    sheet = unfold.Sheet(x1 - x0, y1 - y0, 5.0)
    X0 = unfold._face_points(geo.flat, geo.side_len, sheet)
    return unfold.PartPlanner(unfold.Builder(geo, sheet, X0, [], unfold.WELD_MM), barriers), X0


def faces_of(plan) -> set[tuple[int, ...]]:
    return {tuple(sorted(m.tolist())) for m in plan.B.members.values()}


def open_edges(plan) -> list[int]:
    """Joinable edges inside a part that are not folds."""
    return [e for e in np.flatnonzero(plan.geo.joinable).tolist() if plan.B.same_island(e) and not plan.B.is_joined(e)]


def check(p, u: dict) -> None:
    """What holds for every result without overrides."""
    s = u["stats"]
    assert s["strategy"] == "parts" and u["settings"]["seam_source"] == "parts"
    assert s["parts"]["planned"] == len(u["islands"]) == s["islands"]
    assert {k: s["parts"][k] for k in ("border_share", "small_share", "dart_share")} == {
        "border_share": 0.15, "small_share": 0.012, "dart_share": 0.3}
    assert s["max_edge_error_mm"] < 1e-3
    assert s["area_2d_mm2"] == pytest.approx(s["area_3d_mm2"], rel=1e-6)
    reasons = Counter()
    for e in u["edges"]:
        if e["kind"] != "seam":
            assert e["cut_reason"] is None
            continue
        reasons[e["cut_reason"]] += 1
        if e["cut_reason"] in ("part", "dart"):
            a, b = (side["island"] for side in e["sides"])
            assert (a == b) == (e["cut_reason"] == "dart"), e["id"]
        else:
            assert e["cut_reason"] in ("uv_seam", "material", "non_manifold")
    assert reasons["dart"] == s["parts"]["darts"]
    p.run("pack_layout")
    p.run("render_preview")
    res = p.run_qa()
    assert res["summary"]["pass"], res


@pytest.fixture(autouse=True)
def _qa(monkeypatch):
    import conftest
    import project
    monkeypatch.setattr(conftest.Project, "run_qa", lambda self: project.cmd_qa(self.name), raising=False)


# -- planning --------------------------------------------------------------


def test_ring_gets_one_cut():
    plan, _ = planner(lathe([(1.0, 0.0), (1.0, 1.0)], 6, caps=False), 40.0)
    plan.whole_borders()
    assert len(plan.B.members) == 1
    cut = open_edges(plan)
    assert len(cut) == 1
    assert plan.length[cut[0]] == pytest.approx(40.0)       # straight across, not along the diagonals


def test_whole_border_or_nothing():
    """The lids of a cube touch all four walls: closing one edge leaves the others open, so no merge."""
    plan, _ = planner(sample_meshes.cube(), 40.0)
    plan.whole_borders()
    assert sorted(len(f) for f in faces_of(plan)) == [2, 2, 8]
    assert len(open_edges(plan)) == 1
    # Independent check that nothing more may merge
    for a in plan.border:
        for b, es in plan.border[a].items():
            run = plan.runs(es)[0]
            assert not plan.meet(plan.B.place(plan.longest(run)), run).all(), (a, b)


def test_strips_that_touch_at_a_tip_stay_apart(monkeypatch):
    halves = {(0, 1, 2, 3), (4, 5, 6, 7)}
    plan, X0 = planner(two_ribbons(60.0), 150.0)
    plan.whole_borders()
    assert faces_of(plan) == halves
    a, b = plan.border
    (e,) = plan.border[a][b]
    assert plan.length[e] / plan.rim[a] == pytest.approx(1 / 22)
    _, B, _ = unfold.solve_parts(plan.geo, plan.B.sheet, X0, unfold.WELD_MM, {})
    assert {tuple(sorted(m.tolist())) for m in B.members.values()} == halves        # nor in the later steps
    monkeypatch.setattr(unfold, "PART_BORDER_SHARE", 1 / 23)        # nothing but the short border kept them apart
    plan, _ = planner(two_ribbons(60.0), 150.0)
    plan.whole_borders()
    assert len(faces_of(plan)) == 1


def test_coplanar_faces_join_along_any_border():
    plan, _ = planner(two_ribbons(0.0), 150.0)
    plan.whole_borders()
    assert faces_of(plan) == {tuple(range(8))}


@pytest.mark.parametrize("shape, height", [("cube", 40.0), ("cube", 100.0), ("l_shape", 60.0), ("l_shape", 150.0)])
def test_border_floor_leaves_boxes_alone(monkeypatch, shape, height):
    """A square wall shares a quarter of its perimeter: well above the floor, however sharp the fold."""
    def parts():
        plan, _ = planner(sample_meshes.FIXTURES[shape](), height)
        plan.whole_borders()
        return faces_of(plan)

    now = parts()
    assert max(len(f) for f in now) > 2
    monkeypatch.setattr(unfold, "PART_BORDER_SHARE", 0.0)
    assert parts() == now


def _long_overlaps(u: dict) -> list[str]:
    return [w["pair"] for w in u["warnings"] if w["code"] == "FLAP_OVERLAP"]


def test_long_seams_keep_room_for_a_flap(build, monkeypatch):
    """The L: a square laid into the notch touches the leg, so that seam could take no flap."""
    p = build(sample_meshes.l_shape(), 150.0)
    p.run("unfold", seams="parts")
    u = p.read_unfold()
    assert not _long_overlaps(u)
    check(p, u)
    monkeypatch.setattr(unfold, "GUARD_ROUNDS", 0)
    monkeypatch.setattr(unfold, "cached_solution", lambda path, key, solve: solve())
    p.run("unfold")
    before = p.read_unfold()
    assert _long_overlaps(before)                                       # what the guard is for
    assert u["stats"]["islands"] <= before["stats"]["islands"]


def test_plan_without_trouble_is_made_once(monkeypatch):
    calls = []
    whole = unfold.PartPlanner.whole_borders
    monkeypatch.setattr(unfold.PartPlanner, "whole_borders", lambda self: (calls.append(self.B.guard), whole(self))[1])
    plan, X0 = planner(sample_meshes.cube(), 100.0)
    unfold.solve_parts(plan.geo, plan.B.sheet, X0, unfold.WELD_MM, {})
    assert calls == [frozenset()]


def test_guarded_plan_must_not_strand_scraps(monkeypatch):
    """A plan with fewer overlaps is still refused when it leaves more scraps than the first one."""
    plan, X0 = planner(sample_meshes.l_shape(), 150.0)
    solve = lambda: unfold.solve_parts(plan.geo, plan.B.sheet, X0, unfold.WELD_MM, {})[1]
    assert solve().guard
    monkeypatch.setattr(unfold, "_too_small", lambda B, m, thin: bool(B.guard))
    monkeypatch.setattr(unfold, "_rescue_small", lambda B, kept, thin=0.0: [])
    assert not solve().guard


def test_bookkeeping_matches_a_fresh_count():
    plan, _ = planner(lathe(LANTERN, 8), 120.0)
    plan.whole_borders()
    plan.small_parts()
    B, geo = plan.B, plan.geo
    assert set(plan.low) == set(plan.area) == set(plan.rim) == set(plan.stamp) == set(plan.border) == set(B.members)
    want: dict = {c: {} for c in B.members}
    for e in np.flatnonzero(geo.joinable).tolist():
        a, b = (int(B.comp[f]) for f, _ in geo.table.edge_faces[e])
        if a != b:
            want[a].setdefault(b, []).append(e)
            want[b].setdefault(a, []).append(e)
    assert {a: {b: sorted(es) for b, es in d.items()} for a, d in plan.border.items()} == want
    for c, m in B.members.items():
        assert plan.low[c] == m.min()
        assert plan.area[c] == pytest.approx(geo.area3[m].sum())
        assert plan.rim[c] == pytest.approx(sum(plan.length[geo.table.face_edges[f, i]]
                                                for f in m for i in range(3) if not B.joined[f, i]))


def test_runs_are_split_and_sorted():
    plan, _ = planner(lathe([(1.0, 0.0), (1.0, 2.0)], 6, caps=False), 40.0)
    ends = plan.geo.table.edges
    z = plan.geo.V[:, 2]
    rim = [e for e in range(len(ends)) if z[ends[e][0]] == z[ends[e][1]] == 0]
    wall = [e for e in range(len(ends)) if plan.length[e] == pytest.approx(40.0)]
    assert len(rim) == 6 and len(wall) == 6
    assert plan.runs(rim) == [rim]                          # a closed loop is one run
    assert sorted(plan.runs(wall)) == [[e] for e in wall]
    one = next(e for e in wall if not set(ends[e]) & {*ends[rim[0]]})
    runs = plan.runs([one, *rim[:1]])
    assert runs[0] == max([[one], rim[:1]], key=lambda r: plan.total(r))


def test_small_part_joins_with_a_short_dart(monkeypatch):
    """The two sides of the last triangle of a cone meet at the tip: only step 2 may join it."""
    mesh = box_with_button()

    def plan_it():
        plan, _ = planner(mesh, 100.0)
        plan.whole_borders()
        before = faces_of(plan)
        plan.small_parts()
        return plan, before

    plan, before = plan_it()
    geo = plan.geo
    cone = set(range(12, geo.m))
    assert geo.area3[sorted(cone)].sum() < 0.012 * geo.area3.sum()
    assert sum(set(f) <= cone for f in before) > 1
    assert tuple(sorted(cone)) in faces_of(plan)
    darts = [e for e in open_edges(plan) if geo.table.edge_faces[e][0][0] in cone]
    limit = 0.3 * 2 * math.sqrt(geo.area3[sorted(cone)].sum())
    assert darts and all(plan.total(r) <= limit for r in plan.runs(darts))
    # Large parts never move in step 2 (four walls of 100 mm are too long for the page)
    assert sorted(len(f) for f in faces_of(plan) if max(f) < 12) == [2, 2, 4, 4]
    # Shorter darts only: the cone stays in pieces
    monkeypatch.setattr(unfold, "DART_SHARE", 0.05)
    plan, before = plan_it()
    assert faces_of(plan) == before
    monkeypatch.undo()
    monkeypatch.setattr(unfold, "SMALL_PART_SHARE", 1e-6)
    plan, before = plan_it()
    assert faces_of(plan) == before


def test_only_the_rescue_crosses_a_barrier():
    mesh = sample_meshes.cube()
    probe, _ = planner(mesh, 40.0)
    barriers = {e: "uv_seam" for e in np.flatnonzero(probe.geo.angle > 45).tolist()}
    assert len(barriers) == 12
    plan, X0 = planner(mesh, 40.0, barriers)
    plan.whole_borders()
    plan.small_parts()
    assert sorted(len(f) for f in faces_of(plan)) == [2] * 6
    _, B, order = unfold.solve_parts(plan.geo, plan.B.sheet, X0, unfold.WELD_MM, barriers)
    assert min(len(m) for m in B.members.values()) >= unfold.SMALL_CHART_FACES
    crossed = [e for e in barriers if B.is_joined(e)]
    assert crossed and set(crossed) <= set(order.tolist())


def test_rescue_takes_thin_parts():
    """A strip 2 mm wide, big enough for the old limits, behind a kept seam; and one with no neighbour."""
    import project
    assert unfold.THIN_PART_MM == project.THIN_ISLAND_MM            # what qa calls too thin
    corners = [(0.0, 2.0), (0.0, 0.0), (60.0, 0.0), (60.0, -40.0), (90.0, 2.0), (90.0, 0.0)]      # seen from above
    V = [(x, y, z) for z in (0.0, 50.0, 100.0) for x, y in corners]
    F = [f for k in (0, 1, 2, 4) for a in (k, k + 6) for f in ((a, a + 1, a + 7), (a, a + 7, a + 6))]
    strip, panels, lone = tuple(range(4)), tuple(range(4, 12)), tuple(range(12, 16))
    probe, X0 = planner((V, F), 100.0)
    geo, sheet = probe.geo, probe.B.sheet
    assert geo.area3[list(strip)].sum() == pytest.approx(200.0) and geo.area3[list(strip)].sum() > unfold.SMALL_CHART_MM2

    def between(a, b):
        return {e for e in np.flatnonzero(geo.joinable).tolist()
                if {geo.table.edge_faces[e][0][0] in a, geo.table.edge_faces[e][1][0] in a} == {True, False}
                and {f for f, _ in geo.table.edge_faces[e]} <= {*a, *b}}

    seam = {e: "uv_seam" for e in between(strip, panels)}
    assert len(seam) == 2
    plan, _ = planner((V, F), 100.0, seam)
    plan.whole_borders()
    plan.small_parts()
    assert faces_of(plan) == {strip, panels, lone}
    assert unfold._rescue_small(plan.B, seam) == []                 # modes uv and material: big enough
    assert faces_of(plan) == {strip, panels, lone}

    _, B, order = unfold.solve_parts(geo, sheet, X0, unfold.WELD_MM, seam)
    assert {tuple(sorted(m.tolist())) for m in B.members.values()} == {strip + panels, lone}
    assert set(seam) <= set(order.tolist()) and all(B.is_joined(e) for e in seam)
    # An edit of the merged part joins them again: only the cut opens
    cuts = between(tuple(range(4, 8)), tuple(range(8, 12)))
    assert len(cuts) == 2
    unfold.edit_islands(B, X0, order, cuts, [])
    assert {tuple(sorted(m.tolist())) for m in B.members.values()} == {tuple(range(8)), tuple(range(8, 12)), lone}


# -- results ---------------------------------------------------------------


@pytest.mark.parametrize("sides", [4, 8])
def test_lantern(build, sides):
    p = build(lathe(LANTERN, sides), 160.0)
    res = p.run("unfold", seams="parts")
    u = p.read_unfold()
    check(p, u)
    s = res["summary"]
    assert s["parts"] == {"planned": len(u["islands"]), "darts": u["stats"]["parts"]["darts"], "uv": False}
    assert "charts" not in s and "source_cuts" not in s
    assert "charts" not in u["stats"] and "source_cuts" not in u["stats"]
    assert not [w for w in res["warnings"] if w["code"] == "NO_SOURCE_SEAMS"]
    # The plan is what the planner makes of it, and every part is one connected net of folds
    V, F = common.load_normalized(p.paths)
    plan, X0 = planner((V, F), 160.0)
    _, B, _ = unfold.solve_parts(plan.geo, plan.B.sheet, X0, unfold.WELD_MM, {})
    assert {tuple(i["faces"]) for i in u["islands"]} == {tuple(sorted(m.tolist())) for m in B.members.values()}
    G = nx.Graph()
    G.add_nodes_from(range(len(F)))
    G.add_edges_from([s["face"] for s in e["sides"]] for e in u["edges"] if e["kind"] == "fold")
    assert {tuple(sorted(c)) for c in nx.connected_components(G)} == {tuple(i["faces"]) for i in u["islands"]}


def test_cylinder_without_uvs(cylinder):
    p = cylinder(uv=False)
    assert not p.paths.uv_source.exists()
    p.run("unfold", seams="parts")
    u = p.read_unfold()
    check(p, u)
    assert sorted(next(iter(g)) for g in islands_by_chart(u, charts_of(p))) == ["bottom", "side", "top"]
    assert Counter(e["cut_reason"] for e in u["edges"] if e["cut_reason"]) == {"part": 2 * N_SIDES, "dart": 1}


@pytest.mark.parametrize("tiny", [False, True])
def test_cylinder_with_uvs(cylinder, tiny):
    p = cylinder(tiny_chart=tiny)
    res = p.run("unfold", seams="parts")
    u = p.read_unfold()
    check(p, u)
    # With the tiny chart both its seams to the strip are released: the ring may then be cut anywhere
    darts = int(tiny)
    assert res["summary"]["parts"] == {"planned": 3, "darts": darts, "uv": True}
    assert res["summary"]["charts"] == {"source": 3 + tiny, "merged": 3, "released_seams": 2 * tiny}
    assert res["summary"]["source_cuts"] == u["stats"]["source_cuts"] == 2 * N_SIDES + 1 - darts
    groups = islands_by_chart(u, charts_of(p))
    assert sorted(next(iter(g)) for g in groups) == ["bottom", "side", "top"] and all(len(g) == 1 for g in groups)
    # A source seam keeps its own reason, also where it is open inside a part
    assert (Counter(e["cut_reason"] for e in u["edges"] if e["cut_reason"])
            == Counter(uv_seam=2 * N_SIDES + 1 - darts, dart=darts) + Counter())


def test_material_boundary_is_a_barrier(cylinder):
    p = cylinder(top_material="roof")
    p.run("unfold", seams="parts")
    u = p.read_unfold()
    check(p, u)
    assert Counter(e["cut_reason"] for e in u["edges"] if e["cut_reason"]) == {"material": N_SIDES, "uv_seam": N_SIDES + 1}


def test_small_scrap_is_rescued(build):
    """A cube has no part of three faces but the ring of walls: the lids are rescued onto it."""
    p = build(sample_meshes.cube(), 40.0)
    p.run("unfold", seams="parts")
    u = p.read_unfold()
    check(p, u)
    assert len(u["islands"]) == 1
    assert u["stats"]["parts"]["planned"] == 1 and u["stats"]["parts"]["darts"] == 7


def test_deterministic_and_cache_key(cylinder):
    for kw in ({}, {"uv": False}):
        p = cylinder(**kw)
        p.run("unfold", seams="parts")
        first = p.paths.unfold.read_bytes()
        p.run("unfold")                                     # setting kept, cache hit
        assert p.paths.unfold.read_bytes() == first
        cache = p.paths.work / unfold.CACHE_NAME
        key = json.loads(cache.read_text())["key"]
        assert key["seam_source"] == "parts" and "kept_seams" in key
        cache.unlink()
        p.run("unfold")
        assert p.paths.unfold.read_bytes() == first


def test_cache_follows_the_seams(cylinder):
    """Same mesh, same edges cut, but other kinds of seams or no UVs at all: solved again."""
    p = cylinder(top_material="roof")
    p.run("unfold", seams="parts")
    cache = p.paths.work / unfold.CACHE_NAME
    keys = [json.loads(cache.read_text())["key"]["kept_seams"]]
    data = json.loads(p.paths.uv_source.read_text())
    for rec in data["faces"]:
        rec["material"] = 0
    p.paths.uv_source.write_text(json.dumps(data))
    p.run("unfold")
    keys.append(json.loads(cache.read_text())["key"]["kept_seams"])
    p.paths.uv_source.unlink()
    p.run("unfold")
    keys.append(json.loads(cache.read_text())["key"]["kept_seams"])
    assert len(set(keys)) == 3


def test_other_modes_unchanged(cylinder):
    p = cylinder()
    before = {}
    for mode in ("auto", "uv", "material"):
        p.run("unfold", seams=mode)
        before[mode] = p.paths.unfold.read_bytes()
        assert "parts" not in json.loads(before[mode])["stats"]
    p.run("unfold", seams="parts")
    assert p.paths.unfold.read_bytes() not in before.values()
    for mode, data in before.items():
        res = p.run("unfold", seams=mode)
        assert "parts" not in res["summary"]
        assert p.paths.unfold.read_bytes() == data


# -- errors, status, qa ----------------------------------------------------


@pytest.mark.parametrize("reason", ["stale", "invalid", "null"])
def test_unusable_uv_source_is_an_error(cylinder, cli, reason):
    p = cylinder()
    p.run("unfold")
    if reason == "stale":
        data = json.loads(p.paths.uv_source.read_text())
        data["mesh_hash"] = "0" * 64
        p.paths.uv_source.write_text(json.dumps(data))
    else:
        p.paths.uv_source.write_text("{broken" if reason == "invalid" else "null")
    state, before = p.paths.state.read_bytes(), p.paths.unfold.read_bytes()
    code, out = cli("unfold", p.name, "--seams", "parts")
    assert code == 1 and out["error"]["code"] == "NO_UV", out
    assert out["error"]["details"] == {"seam_source": "parts", "reason": "stale" if reason == "stale" else "invalid"}
    assert p.paths.state.read_bytes() == state and p.paths.unfold.read_bytes() == before


def test_cli_and_status(cylinder, cli):
    for kw, uv in (({}, True), ({"uv": False}, False)):
        p = cylinder(**kw)
        code, out = cli("unfold", p.name, "--seams", "parts")
        assert code == 0 and out["summary"]["seam_source"] == "parts", out
        parts = out["summary"]["parts"]
        assert set(parts) == {"planned", "darts", "uv"} and parts["uv"] is uv
        assert out["summary"]["strategy"] == "parts"
        code, out = cli("unfold", p.name, "--height", "32")          # the setting stays
        assert code == 0 and out["summary"]["seam_source"] == "parts"
        code, out = cli("project", "status", p.name)
        s = out["summary"]
        assert code == 0 and s["seam_source"] == "parts" and s["parts"] == parts
        assert ("charts" in s) is uv
        assert not [x for x in s["stale"] if "unfold.json" in json.dumps(x)], s["stale"]
        edge = next(e["id"] for e in p.read_unfold()["edges"] if e["cut_reason"] == ("uv_seam" if uv else "part"))
        code, out = cli("project", "show", p.name, edge)
        assert code == 0 and out["summary"]["items"][0]["cut_reason"] == ("uv_seam" if uv else "part")


def test_status_is_stale_when_the_uvs_come_or_go(cylinder, cli):
    p = cylinder()
    p.run("unfold", seams="parts")

    def reasons():
        return json.dumps(cli("project", "status", p.name)[1]["summary"]["stale"])

    assert "UV seams" not in reasons()
    kept = p.paths.uv_source.read_bytes()
    p.paths.uv_source.unlink()
    assert "planned with UV seams that are gone" in reasons()
    p.run("unfold")
    assert "UV seams" not in reasons()
    p.paths.uv_source.write_bytes(kept)
    assert "planned without the UV seams there are now" in reasons()


@pytest.mark.parametrize("uv", [True, False])
def test_qa_can_try_edits(cylinder, uv):
    import project
    p = cylinder(uv=uv)
    p.run("unfold", seams="parts")
    V, F = common.load_normalized(p.paths)

    def ready():
        return project._Trials(p.paths, common.load_state(p.paths), p.read_unfold(), V, F).ready

    assert ready()
    # An edge override in place, as when qa runs after /edit-seam
    st = p.state()
    st["overrides"]["edges"] = {next(e["id"] for e in p.read_unfold()["edges"] if e["kind"] == "seam"): "force_join"}
    p.run("unfold", st)
    assert ready()
    (p.paths.work / unfold.CACHE_NAME).unlink()
    assert not ready()


# -- overrides -------------------------------------------------------------


@pytest.mark.parametrize("uv", [True, False])
def test_overrides_are_local_and_restored(cylinder, uv):
    p = cylinder(uv=uv)
    p.run("unfold", seams="parts")
    base_bytes = p.paths.unfold.read_bytes()
    base = p.read_unfold()
    charts = charts_of(p)
    border = "uv_seam" if uv else "part"

    def between(u, *names):
        return [e for e in u["edges"] if {charts[s["face"]] for s in e["sides"]} == set(names)]

    def edit(**edges):
        st = p.state()
        st["overrides"]["edges"] = edges
        p.run("unfold", st)
        u = p.read_unfold()
        return u, {e["id"]: e for e in u["edges"]}

    def island(u, name):
        return next(i for i in u["islands"] if {charts[f] for f in i["faces"]} == {name})

    slit = next(e["id"] for e in between(base, "side") if e["kind"] == "seam")

    # force_join across a border: these two parts, no other border closed on its own
    rim = [e["id"] for e in between(base, "top", "side")]
    u, e = edit(**{rim[0]: "force_join"})
    assert len(u["islands"]) == 2 and e[rim[0]]["kind"] == "fold"
    assert [e[x]["cut_reason"] for x in rim[1:]] == [border] * (N_SIDES - 1)
    assert e[slit]["kind"] == "seam"
    assert island(u, "bottom")["triangles"] == island(base, "bottom")["triangles"]
    assert u["stats"]["parts"] == base["stats"]["parts"]        # the plan, not the edited result

    # force_cut inside a part: two pieces, not joined again across the dart, the others untouched
    inner = next(x["id"] for x in between(base, "side") if x["kind"] == "fold" and x["fold"] != "flat"
                 and not set(x["vertices"]) & set(e[slit]["vertices"]))
    u, e = edit(**{inner: "force_cut"})
    assert (e[inner]["kind"], e[inner]["cut_reason"]) == ("seam", "force_cut")
    assert e[slit]["cut_reason"] == ("uv_seam" if uv else "dart" if len(u["islands"]) == 3 else "tree")
    assert len(u["islands"]) == 4
    for name in ("top", "bottom"):
        assert island(u, name)["triangles"] == island(base, name)["triangles"]

    # Cutting what is cut changes nothing but the record of it
    u, e = edit(**{slit: "force_cut"})
    assert e[slit]["cut_reason"] == "force_cut" and u["islands"] == base["islands"]

    edit()
    assert p.paths.unfold.read_bytes() == base_bytes


def test_rebuilt_part_keeps_its_folds(build):
    """Joining two parts keeps both whole: every planned fold is still a fold."""
    p = build(lathe(LANTERN, 8), 100.0)
    p.run("unfold", seams="parts")
    base = p.read_unfold()
    folds = {e["id"] for e in base["edges"] if e["kind"] == "fold"}
    base_bytes = p.paths.unfold.read_bytes()
    tried = 0
    for e in base["edges"]:
        if e["cut_reason"] != "part" or tried == 5:
            continue
        st = p.state()
        st["overrides"]["edges"] = {e["id"]: "force_join"}
        before = p.paths.state.read_bytes()
        try:
            p.run("unfold", st)
        except common.UnfoldError as err:
            assert err.code in ("JOIN_OVERLAP", "JOIN_TOO_LARGE")
            assert p.paths.state.read_bytes() == before
            continue
        tried += 1
        u = p.read_unfold()
        if len(u["islands"]) == len(base["islands"]) - 1:
            assert folds < {x["id"] for x in u["edges"] if x["kind"] == "fold"}
        st = p.state()
        st["overrides"]["edges"] = {}
        p.run("unfold", st)
        assert p.paths.unfold.read_bytes() == base_bytes
    assert tried
