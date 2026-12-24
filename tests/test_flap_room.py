"""Flaps in tight spots: a seam inside one island that closes a narrow dart.

An open low cone ("umbrella", no base) unfolds into one fan with a single seam from the
apex to the rim; the paper on the other side of the dart lies a few degrees away from it.
Before, the flap there was kept overlapping that face (FLAP_OVERLAP) and had to be hidden
by hand.  Now (contract section 6) a flap tilts its two sides independently to pass the
obstacle, or, on a short seam where nothing fits, is hidden automatically (FLAP_AUTO_HIDDEN)
and comes back with ``/edit-flap show``.
"""
from __future__ import annotations

import math

import numpy as np

from test_invariants import flap_overlap_problems, pair_problems, project_cmd


def umbrella(n: int, rise: float):
    """n triangles around an apex ``rise`` above a unit rim; rim edges are boundary."""
    V = [[math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n), 0.0] for k in range(n)]
    V.append([0.0, 0.0, rise])
    return np.array(V), np.array([[k, (k + 1) % n, n] for k in range(n)])


def only_pair(u):
    assert len(u["pairs"]) == 1, [p["id"] for p in u["pairs"]]
    return u["pairs"][0]


def codes(u):
    return [w["code"] for w in u["warnings"]]


def test_flap_tilts_past_a_dart(new_project):
    # rim 8 mm from the apex, dart about 11 degrees: the old shapes all overlapped the far side
    p = new_project("dart_wide", umbrella(16, 0.25), 2.0)
    p.unfold()
    u = p.read_unfold()
    pair = only_pair(u)
    fl = pair["flap"]
    assert not fl["hidden"] and not fl.get("auto_hidden"), fl
    assert fl["overlaps"] == [] and "FLAP_OVERLAP" not in codes(u), u["warnings"]
    assert not pair_problems(u) and not flap_overlap_problems(u)
    a, b, b2, a2 = map(np.array, fl["polygon"])
    d = (b - a) / np.linalg.norm(b - a)
    inset_a, inset_b = float((a2 - a) @ d), float((b - b2) @ d)
    assert abs(inset_a - inset_b) > 0.5, (inset_a, inset_b)       # one side much shallower
    assert fl["height_mm"] >= 1.0 - 1e-9
    # deterministic, also when the automatic solution comes from the cache
    first = p.paths.unfold.read_bytes()
    p.run("unfold")
    assert p.paths.unfold.read_bytes() == first


def test_short_dart_is_glued_edge_to_edge(new_project):
    p = new_project("dart_short", umbrella(12, 0.25), 1.5)
    p.unfold()
    u = p.read_unfold()
    pair = only_pair(u)
    pid, fl = pair["id"], pair["flap"]
    assert fl["hidden"] and fl["auto_hidden"] and not fl["flipped"], fl
    assert "FLAP_AUTO_HIDDEN" in codes(u) and "FLAP_OVERLAP" not in codes(u), u["warnings"]
    assert pair["length_mm"] <= 10.0
    assert not pair_problems(u) and not flap_overlap_problems(u)
    p.run("unfold")                                   # cached automatic solution: same result
    assert p.read_unfold() == u

    # /edit-flap show brings it back (overlapping, as the user asked) and is remembered
    key = pair["edge"]
    code, out = project_cmd("flap", p.name, "show", pid)
    assert code == 0 and out["ok"], out
    assert p.state()["overrides"]["flaps"] == {key: {"flip_side": False, "hidden": False}}
    shown = p.read_unfold()
    fl = only_pair(shown)["flap"]
    assert not fl["hidden"] and fl["auto_hidden"] and fl["overlaps"], fl
    assert "FLAP_OVERLAP" in codes(shown) and "FLAP_AUTO_HIDDEN" not in codes(shown)
    assert not pair_problems(shown) and not flap_overlap_problems(shown)
    code, out = project_cmd("show", p.name, pid)
    assert out["summary"]["items"][0]["flap"]["auto_hidden"] is True

    # hide, then show again: still an explicit show
    for action, hidden in (("hide", True), ("show", False)):
        code, out = project_cmd("flap", p.name, action, pid)
        assert code == 0 and out["ok"], out
        assert only_pair(p.read_unfold())["flap"]["hidden"] is hidden

    # flip puts it on the other side; flipping back drops the override: hidden automatically again
    code, out = project_cmd("flap", p.name, "flip", pid)
    assert code == 0 and out["ok"], out
    fl = only_pair(p.read_unfold())["flap"]
    assert not fl["hidden"] and fl["flipped"] and fl["side"] != pair["flap"]["side"], fl
    code, out = project_cmd("flap", p.name, "flip", pid)
    assert code == 0 and out["ok"], out
    assert p.state()["overrides"]["flaps"] == {}
    assert p.read_unfold() == u
