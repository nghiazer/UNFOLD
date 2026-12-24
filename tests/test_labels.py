"""Pair-label placement on print (contract section 8): regressions found on real models.

The renderer is driven in-process on hand-built sheets, so these tests do not depend on how unfold or pack
lay a mesh out.
"""
from __future__ import annotations

import math

import numpy as np
import pytest
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import render_preview as rp

DIGIT_HEIGHT_EM = 0.74      # cap height of the digits in DejaVu Sans, per em
MIN_CAP_MM = 0.9            # last-resort minimum (PAIR_TINY); the usual minimum is 1.2 mm


def sliver_sheet(width: float, rotation: float):
    """Island I1: a 20 mm square face with a ``width`` mm wide, 6 mm long sliver face hanging off it (a fold
    between them, cut lines elsewhere). Pair P001 joins the far end of the sliver to I2, a triangle too small
    for any label. The only legal spot for P001 is a leader down the sliver into the square: no room beside
    the edge, no flap (hidden), and labels may not sit on waste paper.
    Reproduces the trial failures on sliver fans (beercan I8, blimp P097): the old raster leader search found
    no way out of a sliver narrower than about two raster cells, or tilted against the raster."""
    y0, y1 = 110 - width / 2, 110 + width / 2
    x1 = 56.0
    sq = [(30, 100), (50, 100), (50, y0), (50, y1), (50, 120), (30, 120)]
    tris = [{"points": [(40, 110), sq[k], sq[(k + 1) % len(sq)]]} for k in range(len(sq))]
    tris += [{"points": [(50, y0), (x1, y0), (x1, y1)]}, {"points": [(50, y0), (x1, y1), (50, y1)]}]
    tiny = [(150, 100), (150 + width, 100), (150 + width / 2, 100.9)]
    edges = []

    def edge(kind, isl, a, b, **kw):
        e = {"id": f"E{len(edges) + 1:03d}", "kind": kind, "visible": kind == "fold", "fold": "flat",
             "sides": [{"island": isl, "face": 0, "a": list(a), "b": list(b)}]}
        e.update(kw)
        edges.append(e)
        return e

    for a, b in [((30, 100), (50, 100)), ((50, 100), (50, y0)), ((50, y1), (50, 120)), ((50, 120), (30, 120)),
                 ((30, 120), (30, 100)), ((50, y0), (x1, y0)), ((x1, y1), (50, y1))]:
        edge("boundary", "I1", a, b)
    edge("fold", "I1", (50, y1), (50, y0), fold="mountain")
    for a, b in [(tiny[1], tiny[2]), (tiny[2], tiny[0])]:
        edge("boundary", "I2", a, b)
    s0 = {"island": "I1", "face": 6, "a": [x1, y0], "b": [x1, y1]}
    s1 = {"island": "I2", "face": 8, "a": list(tiny[0]), "b": list(tiny[1])}
    seam = edge("seam", "I1", s0["a"], s0["b"], pair="P001")
    seam["sides"] = [s0, s1]
    pair = {"id": "P001", "edge": seam["id"], "fold": "mountain", "sides": [s0, s1],
            "flap": {"side": 1, "face": 8, "island": "I2", "hidden": True,
                     "polygon": [s1["a"], s1["b"], s1["b"], s1["a"]], "height_mm": 0.0, "overlaps": []}}
    unfold = {"islands": [{"id": "I1", "faces": list(range(8)), "triangles": tris},
                          {"id": "I2", "faces": [8], "triangles": [{"points": tiny}]}],
              "edges": edges, "pairs": [pair]}
    layout = {"paper": {"width_mm": 210.0, "height_mm": 297.0}, "margin_mm": 10.0, "pages": [{"number": 1}],
              "placements": [{"island": "I1", "page": 1, "rotation": rotation, "tx": 40.0, "ty": -10.0},
                             {"island": "I2", "page": 1, "rotation": 0.0, "tx": 0.0, "ty": 0.0}]}
    return unfold, layout


def placed(unfold, layout, island):
    pl = next(p for p in layout["placements"] if p["island"] == island)
    t = math.radians(pl["rotation"])
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    isl = next(i for i in unfold["islands"] if i["id"] == island)
    return unary_union([Polygon([R @ np.array(p, float) + [pl["tx"], pl["ty"]] for p in tr["points"]])
                        for tr in isl["triangles"]])


@pytest.mark.parametrize("width,rotation", [(0.9, 0.0), (0.9, 17.0), (0.9, 33.0), (1.0, 0.0), (1.0, 33.0),
                                            (1.1, 33.0)])
def test_pair_label_leads_out_of_a_narrow_sliver(width, rotation):
    unfold, layout = sliver_sheet(width, rotation)
    prims, warnings = rp.build_page(unfold, layout, 1, "sliver")
    labels = [p for p in prims if p["type"] == "text" and p["role"] == "label_pair" and p["pair"] == "P001"]
    assert labels, f"P001 unlabelled on both sides; warnings {[w['code'] for w in warnings]}"
    lab = labels[0]
    assert lab["side"] == 0 and lab["island"] == "I1"
    assert lab["size_mm"] * DIGIT_HEIGHT_EM >= MIN_CAP_MM - 1e-9, lab["size_mm"]
    island = placed(unfold, layout, "I1").buffer(1e-3)
    box = Polygon(lab["box"])
    assert island.contains(box), "label leaves the island (waste paper)"
    cuts = unary_union([LineString([p["a"], p["b"]]).buffer(p["width_mm"] / 2, cap_style=2)
                        for p in prims if p["type"] == "line" and p["role"] in ("cut", "flap")])
    assert not cuts.intersects(box), "label covers a cut line"
    leaders = [p for p in prims if p["type"] == "line" and p["role"] == "leader" and p.get("pair") == "P001"]
    assert leaders, "a label away from its edge needs a leader"
    for ld in leaders:
        assert island.contains(LineString([ld["a"], ld["b"]])), "leader leaves the island"
    # the leader starts on the edge it names and ends at the label
    side = unfold["pairs"][0]["sides"][0]
    pl = layout["placements"][0]
    t = math.radians(pl["rotation"])
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    seg = LineString([R @ np.array(side["a"]) + [pl["tx"], pl["ty"]], R @ np.array(side["b"]) + [pl["tx"], pl["ty"]]])
    ends = [Point(ld[k]) for ld in leaders for k in ("a", "b")]
    assert min(seg.distance(q) for q in ends) < 1e-6, "no leader starts on the P001 edge"
    assert min(box.distance(q) for q in ends) < 1.5 * rp.LABEL_PAD, "no leader reaches the label (its padding)"


def strip_sheet(length: float, width: float):
    """I1: one strip face, ``length`` x ``width`` mm; its two long sides are seams P001 (top) and P002 (bottom)
    whose partners are slivers (I2, I3) with no room. I4: a big plain square, so the sheet is not "crowded".
    Reproduces the trial failures where one label, placed first at a big size, took the only room of another
    pair (lantern P120 beside P119, blimp P078): both fit only if both are small."""
    x0, x1, y0, y1 = 30.0, 30.0 + length, 100.0, 100.0 + width
    edges, islands, pairs = [], [], []

    def edge(kind, isl, a, b, **kw):
        e = {"id": f"E{len(edges) + 1:03d}", "kind": kind, "visible": kind == "fold", "fold": "flat",
             "sides": [{"island": isl, "face": 0, "a": list(a), "b": list(b)}]}
        e.update(kw)
        edges.append(e)
        return e

    islands.append({"id": "I1", "faces": [0, 1], "triangles": [{"points": [(x0, y0), (x1, y0), (x1, y1)]},
                                                               {"points": [(x0, y0), (x1, y1), (x0, y1)]}]})
    edge("boundary", "I1", (x1, y0), (x1, y1))
    edge("boundary", "I1", (x0, y1), (x0, y0))
    for k, (pid, a, b, isl, ox) in enumerate([("P001", (x1, y1), (x0, y1), "I2", 120.0),
                                              ("P002", (x0, y0), (x1, y0), "I3", 140.0)]):
        t = [(ox, 100.0), (ox + length, 100.0), (ox + length / 2, 100.9)]
        islands.append({"id": isl, "faces": [2 + k], "triangles": [{"points": t}]})
        edge("boundary", isl, t[1], t[2])
        edge("boundary", isl, t[2], t[0])
        s0 = {"island": "I1", "face": k, "a": list(a), "b": list(b)}
        s1 = {"island": isl, "face": 2 + k, "a": list(t[0]), "b": list(t[1])}
        e = edge("seam", "I1", a, b, pair=pid)
        e["sides"] = [s0, s1]
        pairs.append({"id": pid, "edge": e["id"], "fold": "mountain", "sides": [s0, s1],
                      "flap": {"side": 1, "face": 2 + k, "island": isl, "hidden": True,
                               "polygon": [s1["a"], s1["b"], s1["b"], s1["a"]], "height_mm": 0.0, "overlaps": []}})
    sq = [(30, 150), (130, 150), (130, 250), (30, 250)]
    islands.append({"id": "I4", "faces": [9, 10],
                    "triangles": [{"points": [sq[0], sq[1], sq[2]]}, {"points": [sq[0], sq[2], sq[3]]}]})
    for k in range(4):
        edge("boundary", "I4", sq[k], sq[(k + 1) % 4])
    layout = {"paper": {"width_mm": 210.0, "height_mm": 297.0}, "margin_mm": 10.0, "pages": [{"number": 1}],
              "placements": [{"island": i, "page": 1, "rotation": 0.0, "tx": 0.0, "ty": 0.0}
                             for i in ("I1", "I2", "I3", "I4")]}
    return {"islands": islands, "edges": edges, "pairs": pairs}, layout


@pytest.mark.parametrize("length,width", [(14.0, 3.6), (15.0, 4.0), (16.0, 3.6), (17.0, 4.0)])
def test_a_big_label_does_not_take_the_only_room_of_another_pair(length, width):
    unfold, layout = strip_sheet(length, width)
    prims, warnings = rp.build_page(unfold, layout, 1, "strip")
    labels = {p["pair"]: p for p in prims if p["type"] == "text" and p["role"] == "label_pair"}
    assert set(labels) == {"P001", "P002"}, f"labelled {sorted(labels)}; warnings {[w['code'] for w in warnings]}"
    strip = placed(unfold, layout, "I1").buffer(1e-3)
    cuts = unary_union([LineString([p["a"], p["b"]]).buffer(p["width_mm"] / 2, cap_style=2)
                        for p in prims if p["type"] == "line" and p["role"] in ("cut", "flap")])
    boxes = [Polygon(labels[k]["box"]) for k in ("P001", "P002")]
    for box in boxes:
        assert strip.contains(box) and not cuts.intersects(box)
    assert not boxes[0].intersects(boxes[1])
    for lab in labels.values():
        assert lab["size_mm"] >= rp.PAIR_MIN - 1e-9      # room for both at the normal minimum, no tiny text


def test_labels_keep_their_size_where_there_is_room(get_case):
    """Labels are placed at the minimum size first and grown afterwards: on roomy faces (a 40 mm cube) every
    pair label must still come out large."""
    p = get_case("cube")
    p.pack()
    u, lay = p.read_unfold(), p.read_layout()
    sizes = []
    for page in lay["pages"]:
        prims, _ = rp.build_page(u, lay, page["number"], p.name)
        sizes += [t["size_mm"] for t in prims if t["type"] == "text" and t["role"] == "label_pair"]
    assert sizes and min(sizes) >= min(rp.PAIR_SIZES) - 1e-9, sorted(sizes)[:5]
