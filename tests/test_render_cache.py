"""A page PNG reused from the render cache must still count as current for status.

render_preview skips redrawing a PNG whose inputs and code are unchanged. Before, it left
the file's mtime alone, so after re-running pack (which rewrites layout.json with the same
content) status reported every page as "older than layout.json" and ready_to_print false,
although the drawing was exactly right.
"""
from __future__ import annotations

import os

import sample_meshes
from test_invariants import project_cmd


def test_cached_pages_are_not_stale(new_project):
    p = new_project("cache_fresh", sample_meshes.FIXTURES["cube"](), 60.0)
    p.prep()
    p.unfold()
    p.pack()
    p.render()
    pngs = sorted(p.paths.work.glob("page_*.png"))
    assert pngs
    old = pngs[0].stat().st_mtime - 100
    for png in [*pngs, p.paths.unfold_preview]:
        os.utime(png, (old, old))
    for module in ("unfold", "pack_layout", "render_preview"):   # stages are memoised: call run()
        p.run(module)                           # every PNG is a cache hit now
    _, out = project_cmd("status", "cache_fresh")
    assert out["ok"], out
    assert not [s for s in out["summary"]["stale"] if s["file"].endswith(".png")], out["summary"]["stale"]


def test_status_not_ready_when_qa_fails(new_project, monkeypatch):
    """Fresh files are not enough: status must not call a pattern ready while qa has errors."""
    import importlib
    p = new_project("qa_gate", sample_meshes.FIXTURES["cube"](), 60.0)
    p.export()
    p.render()
    _, out = project_cmd("status", "qa_gate")
    assert out["summary"]["ready_to_print"] is True, out["summary"]
    project = importlib.import_module("project")
    failing = {"summary": {"pass": False, "issues": [
        {"severity": "error", "code": "PAIR_UNLABELED", "message": "x"},
        {"severity": "warning", "code": "TINY_FLAP", "message": "y"}]}}
    monkeypatch.setattr(project, "cmd_qa", lambda name: failing)
    _, out = project_cmd("status", "qa_gate")
    s = out["summary"]
    assert s["ready_to_print"] is False and s["next_step"] == "/qa qa_gate", s
    assert s["qa_errors"] == {"PAIR_UNLABELED": 1}, s


# The label search works in batches (contract section 8, speed). It must pick what a one-by-one search picks.

def test_components_match_a_flood_fill():
    import numpy as np
    from scipy import ndimage
    import render_preview as rp
    rng = np.random.default_rng(3)
    for k in range(120):
        m = rng.random((rng.integers(1, 40), rng.integers(1, 40))) < rng.random()
        if k % 2:
            m = np.repeat(np.repeat(m, 3, 0), 4, 1)
        ours, theirs = rp._components(m), ndimage.label(m, structure=np.ones((3, 3), int))[0]
        pairs = np.unique(np.stack([ours.ravel(), theirs.ravel()], 1), axis=0)
        assert len(pairs) == len(np.unique(ours)) == len(np.unique(theirs))
        assert ((ours == 0) == (theirs == 0)).all()


def test_batched_label_spots_equal_a_one_by_one_search():
    import math
    import numpy as np
    import shapely
    from shapely.prepared import prep
    import render_preview as rp
    rng = np.random.default_rng(5)
    found = 0
    for _ in range(12):
        scene = rp._Scene()
        ends = rng.uniform(5, 75, (14, 2))
        scene.add_lines([(a, a + rng.uniform(-15, 15, 2), 0.3, bool(k % 2)) for k, a in enumerate(ends)])
        scene.init_raster(80, 80)
        for x, y in rng.uniform(5, 70, (6, 2)):
            scene.add_box(shapely.box(x, y, x + 6, y + 3))
        scene.freeze_placed()
        for x, y in rng.uniform(5, 70, (6, 2)):
            scene.add_box(shapely.box(x, y, x + 6, y + 3))
        region = prep(shapely.box(2, 2, 78, 78))
        for k in range(25):
            a, b = rng.uniform(5, 75, 2), rng.uniform(5, 75, 2)
            side, soft, sizes = (1, -1)[k % 2], k % 3 != 0, (3.2, 2.2, 1.65)
            got = rp._place_beside_edge(scene, region, "P123", a, b, side, sizes, rp.PAIR_FRACS, soft=soft)
            d = b - a
            L = float(np.hypot(*d))
            t = d / L
            n = side * np.array([-t[1], t[0]])
            rot = rp._readable_angle(math.degrees(math.atan2(t[1], t[0])))
            want = None
            for size in sizes:
                x0, y0, x1, y1 = rp.text_extents("P123", size)
                for s in rp._positions(L, (x1 - x0) / 2 + 0.7, rp.PAIR_FRACS):
                    for off in rp.BESIDE_OFFSETS:
                        c = a + t * s + n * (off + (y1 - y0) / 2 + rp.LABEL_PAD)
                        x, y = rp.anchor_for_center("P123", size, c[0], c[1], rot)
                        if want is None and scene.free(rp._box_poly("P123", size, x, y, rot), region, soft):
                            want = (float(x), float(y), size, rot)
            assert (got and got[:4]) == want
            found += want is not None
    assert found > 100
