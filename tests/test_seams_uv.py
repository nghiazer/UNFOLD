"""Cutting along UV seams and material boundaries (contract section 6a).

Synthetic meshes only: a closed cylinder written as OBJ with ``vt`` / ``usemtl`` so that
the UV charts and materials are known exactly.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pytest

import common
import unfold

N_SIDES = 12
HEIGHT_MM = 30.0          # radius 1, height 2 -> 15 mm radius, the side strip fits one A4 page


def cylinder_obj(n: int = N_SIDES, *, tiny_chart: bool = False, uv: bool = True,
                 top_material: str = "body") -> str:
    """Closed cylinder r=1, h=2 standing on z=0; outward CCW faces.

    UV charts: the side strip (one seam along the edge at angle 0), the top disk and the
    bottom disk.  ``tiny_chart``: side quad 0 (next to the strip's seam) gets UVs of its own,
    a 2-face chart.
    ``top_material``: material of the top disk (the rest is "body").
    """
    lines = ["# synthetic UV cylinder"]
    for z in (0.0, 2.0):
        for k in range(n):
            t = 2 * math.pi * k / n
            lines.append(f"v {math.cos(t)!r} {math.sin(t)!r} {z!r}")

    def b(k):
        return 1 + k % n

    def t(k):
        return 1 + n + k % n

    vt = []

    def add_vt(u, v):
        vt.append(f"vt {u!r} {v!r}")
        return len(vt)

    side_bot = [add_vt(k / n, 0.0) for k in range(n + 1)]
    side_top = [add_vt(k / n, 0.5) for k in range(n + 1)]
    top_uv = [add_vt(0.25 + 0.2 * math.cos(2 * math.pi * k / n), 0.75 + 0.2 * math.sin(2 * math.pi * k / n))
              for k in range(n)]
    bot_uv = [add_vt(0.75 + 0.2 * math.cos(2 * math.pi * k / n), 0.75 + 0.2 * math.sin(2 * math.pi * k / n))
              for k in range(n)]
    tiny = [add_vt(5.0, 5.0), add_vt(5.1, 5.0), add_vt(5.1, 5.1), add_vt(5.0, 5.1)]
    lines += vt

    def face(*corners):
        if uv:
            return "f " + " ".join(f"{v}/{w}" for v, w in corners)
        return "f " + " ".join(str(v) for v, _ in corners)

    lines.append("usemtl body")
    for k in range(n):
        if tiny_chart and k == 0:
            q = tiny
        else:
            q = [side_bot[k], side_bot[k + 1], side_top[k + 1], side_top[k]]
        lines.append(face((b(k), q[0]), (b(k + 1), q[1]), (t(k + 1), q[2])))
        lines.append(face((b(k), q[0]), (t(k + 1), q[2]), (t(k), q[3])))
    for k in range(1, n - 1):                     # bottom, seen from below
        lines.append(face((b(0), bot_uv[0]), (b(k + 1), bot_uv[k + 1]), (b(k), bot_uv[k])))
    lines.append(f"usemtl {top_material}")
    for k in range(1, n - 1):                     # top, seen from above
        lines.append(face((t(0), top_uv[0]), (t(k), top_uv[k]), (t(k + 1), top_uv[k + 1])))
    return "\n".join(lines) + "\n"


_counter = iter(range(1, 10_000))


@pytest.fixture
def make(new_project, tmp_path):
    def build(**kw):
        src = tmp_path / "cyl.obj"
        src.write_text(cylinder_obj(**kw), encoding="utf-8")
        p = new_project(f"uvcyl{next(_counter)}", src, HEIGHT_MM)
        p.run("mesh_prep")
        return p
    return build


def charts_of(p) -> dict[int, str]:
    """face -> chart name, from the known construction (normalized order may differ)."""
    V, F = common.load_normalized(p.paths)
    c = V[F].mean(axis=1)
    out = {}
    for f, (x, y, z) in enumerate(c):
        if z > 1.999:
            out[f] = "top"
        elif z < 1e-3:
            out[f] = "bottom"
        else:
            out[f] = "side"
    return out


def islands_by_chart(u: dict, charts: dict[int, str]) -> list[set[str]]:
    return [{charts[f] for f in isl["faces"]} for isl in u["islands"]]


def test_uv_islands_follow_seams(make):
    p = make()
    res = p.run("unfold", seams="uv")
    s = res["summary"]
    assert s["seam_source"] == "uv"
    assert s["charts"] == {"source": 3, "merged": 3, "released_seams": 0}
    u = p.read_unfold()
    assert u["settings"]["seam_source"] == "uv"
    charts = charts_of(p)
    groups = islands_by_chart(u, charts)
    assert all(len(g) == 1 for g in groups), groups          # never across a seam
    assert sorted(next(iter(g)) for g in groups) == ["bottom", "side", "top"]
    # UV seams: both cap rims (2 x 12) and the one vertical edge of the side strip
    seams = [e for e in u["edges"] if e["cut_reason"] == "uv_seam"]
    assert len(seams) == 2 * N_SIDES + 1
    assert all(e["kind"] == "seam" for e in seams)
    assert u["stats"]["source_cuts"] == len(seams)
    assert not [e for e in u["edges"] if e["kind"] == "seam" and e["cut_reason"] != "uv_seam"]
    assert p.state()["settings"]["seam_source"] == "uv"


def test_auto_unchanged_and_restored(make):
    p = make()
    p.run("unfold")
    auto_bytes = p.paths.unfold.read_bytes()
    u = json.loads(auto_bytes)
    assert "seam_source" not in u["settings"] and "charts" not in u["stats"]
    assert "seam_source" not in p.state()["settings"]
    assert all(e["cut_reason"] not in ("uv_seam", "material") for e in u["edges"])
    p.run("unfold", seams="uv")
    assert p.paths.unfold.read_bytes() != auto_bytes
    res = p.run("unfold", seams="auto")
    assert res["summary"]["seam_source"] == "auto" and "charts" not in res["summary"]
    assert p.paths.unfold.read_bytes() == auto_bytes
    p.paths.work.joinpath(unfold.CACHE_NAME).unlink()
    p.run("unfold")
    assert p.paths.unfold.read_bytes() == auto_bytes


def test_uv_deterministic_with_and_without_cache(make):
    p = make()
    p.run("unfold", seams="uv")
    first = p.paths.unfold.read_bytes()
    p.run("unfold")                       # setting persisted, cache hit
    assert p.paths.unfold.read_bytes() == first
    p.paths.work.joinpath(unfold.CACHE_NAME).unlink()
    p.run("unfold")
    assert p.paths.unfold.read_bytes() == first
    cache = p.paths.work / unfold.CACHE_NAME
    data = json.loads(cache.read_text())
    assert data["key"]["seam_source"] == "uv" and "kept_seams" in data["key"]


def test_small_chart_merged_into_neighbour(make):
    p = make(tiny_chart=True)
    res = p.run("unfold", seams="uv")
    s = res["summary"]
    assert s["charts"]["source"] == 4 and s["charts"]["merged"] == 3
    assert s["charts"]["released_seams"] == 2         # its two vertical edges, towards the strip
    u = p.read_unfold()
    groups = islands_by_chart(u, charts_of(p))
    assert sorted(next(iter(g)) for g in groups) == ["bottom", "side", "top"], groups
    assert len(u["islands"]) == 3 and min(len(i["faces"]) for i in u["islands"]) > 2
    # The ring needs one vertical cut: one released seam joined, the other still cut as a UV seam
    assert sum(e["cut_reason"] == "uv_seam" for e in u["edges"]) == 2 * N_SIDES + 1


def test_material_mode(make):
    p = make(top_material="roof")
    res = p.run("unfold", seams="material")
    u = p.read_unfold()
    charts = charts_of(p)
    assert res["summary"]["charts"]["source"] == 2
    mats = [e for e in u["edges"] if e["cut_reason"] == "material"]
    assert len(mats) == N_SIDES                       # the top rim only
    assert not [e for e in u["edges"] if e["cut_reason"] == "uv_seam"]
    for g in islands_by_chart(u, charts):
        assert g == {"top"} or "top" not in g
    # uv mode: the top rim is a material boundary, the rest UV seams
    p.run("unfold", seams="uv")
    u = p.read_unfold()
    assert sum(e["cut_reason"] == "material" for e in u["edges"]) == N_SIDES
    assert sum(e["cut_reason"] == "uv_seam" for e in u["edges"]) == N_SIDES + 1


def test_material_single_material_warns_like_auto(make):
    p = make()
    p.run("unfold")
    auto = p.read_unfold()
    res = p.run("unfold", seams="material")
    assert any(w["code"] == "NO_SOURCE_SEAMS" for w in res["warnings"])
    u = p.read_unfold()
    assert [i["faces"] for i in u["islands"]] == [i["faces"] for i in auto["islands"]]
    assert u["stats"]["charts"]["released_seams"] == 0


def test_no_uv_error_leaves_state(make, cli):
    p = make(uv=False)
    assert not p.paths.uv_source.exists()
    p.run("unfold")
    before = p.paths.state.read_bytes()
    unfold_before = p.paths.unfold.read_bytes()
    for mode in ("uv", "material"):
        code, out = cli("unfold", p.name, "--seams", mode)
        assert code == 1 and out["ok"] is False and out["error"]["code"] == "NO_UV", out
        assert out["error"]["details"]["reason"] == "missing"
        assert p.paths.state.read_bytes() == before
        assert p.paths.unfold.read_bytes() == unfold_before
    with pytest.raises(common.UnfoldError) as exc:
        p.run("unfold", seams="bogus")
    assert exc.value.code == "BAD_SETTING"
    assert p.paths.state.read_bytes() == before


def test_stale_uv_source_is_rejected(make):
    p = make()
    data = json.loads(p.paths.uv_source.read_text())
    data["mesh_hash"] = "0" * 64
    p.paths.uv_source.write_text(json.dumps(data))
    before = p.paths.state.read_bytes()
    with pytest.raises(common.UnfoldError) as exc:
        p.run("unfold", seams="uv")
    assert exc.value.code == "NO_UV" and exc.value.details["reason"] == "stale"
    assert p.paths.state.read_bytes() == before


def test_cli_persists_and_status_show(make, cli):
    p = make()
    code, out = cli("unfold", p.name, "--seams", "uv")
    assert code == 0 and out["summary"]["seam_source"] == "uv", out
    code, out = cli("unfold", p.name, "--height", "32")      # keeps the seam source
    assert code == 0 and out["summary"]["seam_source"] == "uv"
    code, out = cli("project", "status", p.name)
    assert code == 0 and out["summary"]["seam_source"] == "uv"
    assert out["summary"]["charts"]["source"] == 3
    u = p.read_unfold()
    pid = next(e["pair"] for e in u["edges"] if e["cut_reason"] == "uv_seam" and e["pair"])
    code, out = cli("project", "show", p.name, pid)
    assert code == 0 and out["summary"]["items"][0]["cut_reason"] == "uv_seam"
    code, out = cli("pack_layout", p.name)
    assert code == 0
    code, out = cli("project", "qa", p.name)
    assert code == 0 and out["summary"]["pass"], out


def test_overrides_on_top_stay_local(make):
    p = make()
    p.run("unfold", seams="uv")
    base = p.read_unfold()
    base_bytes = p.paths.unfold.read_bytes()
    charts = charts_of(p)
    by_faces = {tuple(i["faces"]): i for i in base["islands"]}
    rim = next(e for e in base["edges"] if e["cut_reason"] == "uv_seam"
               and {charts[s["face"]] for s in e["sides"]} == {"top", "side"})
    st = p.state()
    st["overrides"]["edges"] = {rim["id"]: "force_join"}
    p.run("unfold", st)
    u = p.read_unfold()
    assert len(u["islands"]) == 2
    e = next(x for x in u["edges"] if x["id"] == rim["id"])
    assert e["kind"] == "fold"
    bottom = next(i for i in u["islands"] if {charts[f] for f in i["faces"]} == {"bottom"})
    old = by_faces[tuple(bottom["faces"])]
    assert bottom["triangles"] == old["triangles"]          # untouched island, same coordinates
    # force_cut inside the side strip, then back to auto
    inner = next(x for x in base["edges"] if x["kind"] == "fold"
                 and {charts[s["face"]] for s in x["sides"]} == {"side"} and x["fold"] != "flat")
    st["overrides"]["edges"] = {inner["id"]: "force_cut"}
    p.run("unfold", st)
    e = next(x for x in p.read_unfold()["edges"] if x["id"] == inner["id"])
    assert (e["kind"], e["cut_reason"]) == ("seam", "force_cut")
    st["overrides"]["edges"] = {}
    p.run("unfold", st)
    assert p.paths.unfold.read_bytes() == base_bytes


def test_plan_charts_prefers_uv_seam_over_material():
    """A 2-face chart between a UV neighbour and a material neighbour joins the UV one."""
    import sample_meshes
    v, f = sample_meshes.cube()
    geo = unfold.Geometry(np.asarray(v, float), np.asarray(f, np.int64), 10.0)
    # Charts: A = bottom (2 faces, small), U = +x, +y and top, M = -x and -y
    label = []
    for n in geo.normal:
        k = int(np.argmax(np.abs(n)))
        label.append("A" if (k, n[k] < 0) == (2, True) else "M" if n[k] < 0 else "U")
    src = {}
    for e in np.flatnonzero(geo.joinable).tolist():
        (a, _), (b, _) = geo.table.edge_faces[e]
        pair = {label[a], label[b]}
        if len(pair) == 2:
            src[e] = "material" if pair == {"A", "M"} else "uv_seam"
    kept, info = unfold.plan_charts(geo, src, small_faces=3, small_area=1.0)
    assert info == {"source": 3, "merged": 2, "released_seams": 2}
    released = set(src) - kept
    for e in released:
        (a, _), (b, _) = geo.table.edge_faces[e]
        assert {label[a], label[b]} == {"A", "U"} and src[e] == "uv_seam"
    # Material borders all round: one of them is released as a last resort
    all_mat = {e: ("material" if "A" in {label[x] for x, _ in geo.table.edge_faces[e]} else r) for e, r in src.items()}
    kept, info = unfold.plan_charts(geo, all_mat, small_faces=3, small_area=1.0)
    assert info["merged"] == 2 and info["released_seams"] == 2
    assert all(all_mat[e] == "material" for e in set(all_mat) - kept)
