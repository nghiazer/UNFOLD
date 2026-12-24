"""common.polygon_union: a piece's footprint never loses faces (GEOS drops some from a plain union)."""
import sys
from pathlib import Path

import pytest
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import common  # noqa: E402
import pack_layout  # noqa: E402
import render_preview  # noqa: E402

# Two neighbouring faces of a real piece; shapely 2.2 / GEOS 3.14.1 returns only one of them
DROPPED = [
    [[22.174191976526508, 9.376640912655283], [33.19009898648522, 3.724125949302803], [34.2171863753231, 5.876659960746871]],
    [[22.174191976526508, 9.376640912655283], [21.6607598132567, 7.011619988715733], [33.19009898648522, 3.724125949302802]],
]


def polygons(rings=DROPPED):
    return [shapely.Polygon(r) for r in rings]


def whole(rings=DROPPED):
    return sum(p.area for p in polygons(rings))


def piece(rings=DROPPED):
    return {"islands": [{"id": "I1", "faces": list(range(len(rings))),
                         "triangles": [{"face": k, "points": r} for k, r in enumerate(rings)]}], "pairs": []}


def test_union_keeps_every_face():
    u = common.polygon_union(polygons())
    assert u.area == pytest.approx(whole(), abs=1e-4)
    assert all(u.buffer(1e-6).covers(p) for p in polygons())


def test_a_complete_union_is_the_plain_one():
    squares = [shapely.box(0, 0, 10, 10), shapely.box(10, 0, 20.1, 10), shapely.box(5, 5, 12, 17.3)]
    assert common.polygon_union(squares).wkb == shapely.union_all(squares).wkb


def test_an_incomplete_union_is_replaced(monkeypatch):
    """The same on a GEOS that does not have the bug (or has it elsewhere)."""
    real = shapely.union_all
    monkeypatch.setattr(shapely, "union_all", lambda g, **k: real(g, **k) if k else real(list(g)[:-1]))
    assert common.polygon_union(polygons()).area == pytest.approx(whole(), abs=1e-4)


def test_invalid_polygons_and_no_polygons():
    bow_tie = shapely.Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
    assert common.polygon_union([bow_tie]).area == pytest.approx(2.0)
    assert common.polygon_union([]).is_empty


def test_packing_uses_the_whole_footprint():
    item, = pack_layout._load_items(piece())
    assert item.area == pytest.approx(whole(), abs=1e-4)


def test_labels_see_the_whole_piece(monkeypatch):
    seen = []
    place = render_preview._place_island_label
    monkeypatch.setattr(render_preview, "_place_island_label",
                        lambda scene, region, isl: seen.append(region) or place(scene, region, isl))
    u = piece()
    u["islands"][0]["outline"] = []
    u["edges"] = []
    render_preview._build(u, [{"island": "I1", "rotation": 0.0, "tx": 0.0, "ty": 0.0}], W=60, H=60, furniture=None)
    assert len(seen) == 1 and seen[0].area == pytest.approx(whole(), rel=0.02)
