"""Printing the model's texture on the pattern (contract section 8a).

The test image encodes its own coordinates (red = u, green = v), so a printed colour says exactly which
point of the texture landed there: a flip, a mirror image or a wrong corner order cannot go unnoticed.
"""
from __future__ import annotations

import io
import itertools
import json
import math
import re
import struct
import zlib
import xml.etree.ElementTree as ET
from urllib.parse import unquote

import numpy as np
import pytest
import shapely
from PIL import Image, PngImagePlugin

import artwork
import common
import export_print
import render_preview
import sample_meshes
from common import UnfoldError
from conftest import Project

SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}"
_counter = itertools.count(1)

# --------------------------------------------------------------------------
# A cube with one UV chart per side
# --------------------------------------------------------------------------

# corners of each side, counter-clockwise seen from outside
QUADS = [[(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
         [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
         [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)], [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)]]


def quad_uv(k: int, scale: float = 1.0, shift: float = 0.0):
    """Corners of side ``k``'s chart in a 3 x 2 grid, in the order of QUADS[k]."""
    u, v = (k % 3) / 3, (k // 3) / 2
    return [(a * scale + shift, b * scale + shift) for a, b in
            ((u + 0.02, v + 0.02), (u + 0.31, v + 0.02), (u + 0.31, v + 0.48), (u + 0.02, v + 0.48))]


def cube_obj(**uv) -> str:
    out = ["mtllib model.mtl", "usemtl skin"]
    for k, quad in enumerate(QUADS):
        out += [f"v {x} {y} {z}" for x, y, z in quad]
        out += [f"vt {u!r} {v!r}" for u, v in quad_uv(k, **uv)]
        a = 4 * k + 1
        out += [f"f {a}/{a} {a + 1}/{a + 1} {a + 2}/{a + 2}", f"f {a}/{a} {a + 2}/{a + 2} {a + 3}/{a + 3}"]
    return "\n".join(out) + "\n"


def cube_glb(png: bytes, factor=(1.0, 1.0, 1.0, 1.0), **uv) -> bytes:
    """The same cube as binary glTF, written by hand: Y up, and v measured from the top of the image."""
    P = np.array(QUADS, dtype="<f4").reshape(-1, 3)
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype("<f4")
    T = np.array([quad_uv(k, **uv) for k in range(6)], dtype="<f4").reshape(-1, 2)
    T[:, 1] = 1 - T[:, 1]
    I = np.array([[4 * k + i for i in (0, 1, 2, 0, 2, 3)] for k in range(6)], dtype="<u2").ravel()
    blobs, views, at = [], [], 0
    for b in (P.tobytes(), T.tobytes(), I.tobytes(), png):
        views.append({"buffer": 0, "byteOffset": at, "byteLength": len(b)})
        b += b"\0" * (-len(b) % 4)
        blobs.append(b)
        at += len(b)
    head = json.dumps({
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}],
        "materials": [{"name": "skin", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                                                                "baseColorFactor": list(factor)}}],
        "textures": [{"source": 0}], "images": [{"bufferView": 3, "mimeType": "image/png"}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(P), "type": "VEC3",
             "min": P.min(0).tolist(), "max": P.max(0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": len(T), "type": "VEC2"},
            {"bufferView": 2, "componentType": 5123, "count": len(I), "type": "SCALAR"}],
        "bufferViews": views, "buffers": [{"byteLength": at}]}).encode()
    head += b" " * (-len(head) % 4)
    body = b"".join(blobs)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(body)) + struct.pack("<I4s", len(head), b"JSON") + head
            + struct.pack("<I4s", len(body), b"BIN\0") + body)


def uv_image(n: int = 256) -> Image.Image:
    """red = u, green = v (v = 0 at the bottom row)."""
    a = np.empty((n, n, 3), np.uint8)
    a[..., 0] = np.arange(n) * 256 // n
    a[..., 1] = (np.arange(n)[::-1] * 256 // n)[:, None]
    a[..., 2] = 90
    return Image.fromarray(a)


def png_bytes(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


@pytest.fixture
def textured(new_project, tmp_path):
    """Factory: a cube project with a texture, unfolded and packed."""
    def build(image: Image.Image | None = None, kind: str = "obj", height: float = 40.0, **uv):
        image = image or uv_image()
        src = tmp_path / f"model.{kind}"
        src.write_bytes(cube_glb(png_bytes(image), **uv) if kind == "glb" else cube_obj(**uv).encode())
        p = new_project(f"art{next(_counter)}", src, height)
        if kind == "obj":
            (p.paths.input / "model.mtl").write_text("newmtl skin\nmap_Kd skin.png\n", encoding="utf-8")
            image.save(p.paths.input / "skin.png")
        p.pack()
        return p
    return build


def switch(p, on: bool = True, **settings) -> None:
    st = p.state()
    st["settings"].update(artwork="texture" if on else "none", **settings)
    p.write_state(st)


def sheet(p, dpi: float = 150, bleed: float = 1.0, number: int = 1, layout: dict | None = None):
    return artwork.page_artwork(p.paths, p.read_unfold(), layout or p.read_layout(), number, dpi, bleed)


def edit_source(p, fn) -> None:
    data = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    fn(data)
    p.paths.uv_source.write_text(json.dumps(data), encoding="utf-8")


def mover(pl):
    t = math.radians(pl["rotation"])
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    return lambda q: np.asarray(q, float) @ R.T + [pl["tx"], pl["ty"]]


def faces_on(p, layout: dict, number: int = 1):
    """[(island, face, corners in page mm)]"""
    pls = {pl["island"]: pl for pl in layout["placements"] if pl["page"] == number}
    return [(i["id"], t["face"], mover(pls[i["id"]])(t["points"]))
            for i in p.read_unfold()["islands"] if i["id"] in pls for t in i["triangles"]]


def flaps_on(p, layout: dict, number: int = 1):
    """[(island, polygon in page mm)] of the visible flaps"""
    pls = {pl["island"]: pl for pl in layout["placements"] if pl["page"] == number}
    return [(f["island"], mover(pls[f["island"]])(f["polygon"])) for q in p.read_unfold()["pairs"]
            for f in [q["flap"]] if f["island"] in pls and not f["hidden"]]


def pixel(image, pt, dpi):
    a = np.asarray(image)
    return a[int(a.shape[0] - pt[1] * dpi / 25.4), int(pt[0] * dpi / 25.4)]


def centres(image, dpi):
    """Shapely points at every pixel centre, page mm, in the shape of the image."""
    h, w = image.size[1], image.size[0]
    x, y = np.meshgrid((np.arange(w) + 0.5) * 25.4 / dpi, (h - np.arange(h) - 0.5) * 25.4 / dpi)
    return shapely.points(x, y)


def around(image, dpi, geom, pad=0.5):
    """Slices of the image around ``geom`` (page mm): keeps the geometry tests below off empty paper."""
    k = dpi / 25.4
    x0, y0, x1, y1 = np.array(geom.bounds) * k + np.array([-1, -1, 1, 1]) * (pad * k + 1)
    h = image.size[1]
    return slice(max(0, int(h - y1)), max(0, int(h - y0))), slice(max(0, int(x0)), max(0, int(x1)))


def true_uv(p, kind: str, **uv) -> dict[int, np.ndarray]:
    """face -> UV of its corners, from the construction of the cube (found by position, not through mesh_prep)."""
    V, F = common.load_normalized(p.paths)
    if kind == "glb":
        lo = V.min(0)
        V = V - lo                                 # Y-up to Z-up moves the cube, the shape stays
    out = {}
    for f, tri in enumerate(F):
        P = V[tri]
        n = np.cross(P[1] - P[0], P[2] - P[0])
        for k, quad in enumerate(QUADS):
            Q = np.array(quad, float)
            m = np.cross(Q[1] - Q[0], Q[2] - Q[0])
            if n @ m > 0.9 * np.linalg.norm(n) and abs((P[0] - Q[0]) @ m) < 1e-6:
                table = {tuple(np.round(q, 3)): c for q, c in zip(Q.tolist(), quad_uv(k, **uv))}
                out[f] = np.array([table[tuple((np.round(c, 3) + 0.0).tolist())] for c in P])
    assert len(out) == len(F) == 12
    return out


# --------------------------------------------------------------------------
# Position and orientation
# --------------------------------------------------------------------------

BARY = np.array([(0.34, 0.33, 0.33), (0.7, 0.2, 0.1), (0.1, 0.7, 0.2), (0.2, 0.1, 0.7), (0.48, 0.48, 0.04)])


@pytest.mark.parametrize("kind", ["obj", "glb"])
@pytest.mark.parametrize("rotation", [None, 37.0, 180.0])
def test_colours_land_where_the_uvs_say(textured, kind, rotation):
    p = textured(kind=kind)
    layout = p.read_layout()
    if rotation is not None:
        for pl in layout["placements"]:
            pl["rotation"] = rotation
            pts = np.concatenate([mover(dict(pl, tx=0, ty=0))(t["points"]) for i in p.read_unfold()["islands"]
                                  if i["id"] == pl["island"] for t in i["triangles"]])
            pl["tx"], pl["ty"] = (np.array([105.0, 150.0]) - (pts.min(0) + pts.max(0)) / 2).tolist()
    uv = true_uv(p, kind)
    im = sheet(p, 200, layout=layout)
    n = 0
    for _, face, P in faces_on(p, layout):
        for b in BARY:
            r, g, blue, alpha = (int(c) for c in pixel(im, b @ P, 200))
            want = (b @ uv[face]) * 256 - 0.5
            assert abs(r - want[0]) <= 1.6 and abs(g - want[1]) <= 1.6, (face, (r, g), want)
            assert (blue, alpha) == (90, 255)
            n += 1
    assert n == 12 * len(BARY)


def test_not_mirrored(textured):
    p = textured()
    im = sheet(p, 300)
    for _, _, P in faces_on(p, p.read_layout()):
        Q = [pixel(im, b @ P, 300)[:2].astype(float) for b in BARY[1:4]]
        d1, d2 = Q[1] - Q[0], Q[2] - Q[0]
        assert d1[0] * d2[1] - d1[1] * d2[0] > 0, "seen from outside, the texture must read like the image"


def test_uvs_outside_the_image_repeat(textured):
    scale, shift = 3.0, -1.2
    p = textured(scale=scale, shift=shift)
    uv = true_uv(p, "obj", scale=scale, shift=shift)
    assert min(t.min() for t in uv.values()) < -1 and max(t.max() for t in uv.values()) > 1
    im = sheet(p, 300)
    checked = 0
    for _, face, P in faces_on(p, p.read_layout()):
        for b in BARY:
            t = (b @ uv[face]) % 1.0
            if min(t.min(), (1 - t).min()) < 0.03:      # near the border of the image the colours jump
                continue
            got = pixel(im, b @ P, 300)[:2].astype(float)
            assert np.abs(got - (t * 256 - 0.5)).max() <= 3.0, (face, got, t)
            checked += 1
    assert checked > 30


def test_chart_on_the_image_border_does_not_show_the_opposite_side():
    """A face that ends exactly at u = 0 must not blend with the colours at u = 1."""
    a = np.zeros((4, 4, 4), np.uint8)
    a[..., 3] = 255
    a[:, 3, 0] = 255                               # red at the right border
    tex = artwork._Texture.__new__(artwork._Texture)
    tex.levels, tex.flat, tex.tints = {0: a[..., :3]}, False, False
    Q = np.array([[0.0, 100.0], [100.0, 100.0], [0.0, 0.0]])
    inside = artwork._FaceMap(tex, Q, np.array([[0.0, 0.0], [0.5, 0.0], [0.0, 1.0]]))
    assert inside(np.array([0.5]), np.array([50.0])).tolist() == [[0, 0, 0]]
    across = artwork._FaceMap(tex, Q, np.array([[-0.5, 0.0], [0.5, 0.0], [-0.5, 1.0]]))
    assert across(np.array([49.9]), np.array([50.0]))[0, 0] > 100


def test_fine_detail_is_averaged_not_aliased(textured):
    a = (np.indices((2048, 2048)).sum(0) % 2 * 255).astype(np.uint8)
    p = textured(Image.fromarray(a).convert("RGB"))
    im = sheet(p, 72, bleed=0.0)
    rgba = np.asarray(im)
    shown = rgba[rgba[..., 3] > 0][:, :3]
    assert abs(float(shown.mean()) - 127.5) < 2 and shown.std() < 4


# --------------------------------------------------------------------------
# Gaps, bleed, flaps
# --------------------------------------------------------------------------

def test_no_gap_between_joined_faces(textured):
    p = textured(Image.new("RGB", (8, 8), (10, 60, 200)))
    for dpi in (100, 150):
        im = sheet(p, dpi, bleed=0.0)
        rgba = np.asarray(im)
        whole = shapely.union_all([shapely.Polygon(P) for _, _, P in faces_on(p, p.read_layout())]).buffer(0)
        shapely.prepare(whole)
        inside = shapely.contains(whole, centres(im, dpi))
        assert inside.sum() > 1000
        assert (rgba[inside] == (10, 60, 200, 255)).all()
        assert not rgba[~shapely.dwithin(whole, centres(im, dpi), 1e-6)][:, 3].any()


@pytest.fixture
def patchwork(new_project):
    """L shape (concave) and a small cube, two pieces of paper, where every face has a flat colour of its own;
    returns (project, face -> colour)."""
    (V1, F1), (V2, F2) = sample_meshes.FIXTURES["l_shape"](), sample_meshes.cube()
    mesh = np.vstack([V1, np.asarray(V2) * 0.6 + [5, 0, 0]]), np.vstack([F1, np.asarray(F2) + len(V1)])
    p = new_project(f"patch{next(_counter)}", mesh, 60.0)
    p.pack()
    _, F = common.load_normalized(p.paths)
    colours = {f: (20 + 7 * f, 240 - 7 * f, 40 + (f * 53) % 180) for f in range(len(F))}
    common.write_json(p.paths.uv_source, {
        "version": 1, "mesh_hash": common.file_hash(p.paths.normalized), "source_file": "input/model.obj",
        "materials": [{"name": f"m{f}", "image": None, "base_color": [c / 255 for c in colours[f]] + [1.0]} for f in colours],
        "faces": [{"face": f, "material": f, "uv": [[0, 0], [1, 0], [0, 1]]} for f in colours]})
    return p, colours


@pytest.mark.parametrize("bleed", [0.0, 1.0, 2.0])
def test_bleed_width_and_faces_untouched(patchwork, bleed):
    p, colours = patchwork
    dpi, layout = 120, p.read_layout()
    slack = 25.4 / dpi
    for page in layout["pages"]:
        im = sheet(p, dpi, bleed, page["number"])
        faces = faces_on(p, layout, page["number"])
        used = around(im, dpi, shapely.union_all([shapely.Polygon(P) for _, _, P in faces]), pad=bleed + 2)
        assert not np.delete(np.asarray(im)[used[0]], np.r_[used[1]], axis=1)[..., 3].any()
        rgba, pts = np.asarray(im), centres(im, dpi)
        for _, f, P in faces:
            at = around(im, dpi, shapely.Polygon(P))
            own = shapely.contains(shapely.Polygon(P).buffer(-0.01), pts[at])
            assert (rgba[at][own] == (*colours[f], 255)).all(), f"face {f} was painted over"
        whole = shapely.union_all([shapely.Polygon(P) for _, _, P in faces])
        flaps = shapely.union_all([shapely.Polygon(q) for _, q in flaps_on(p, layout, page["number"])])
        shapely.prepare(whole), shapely.prepare(flaps)
        painted = rgba[..., 3] > 0
        assert not (painted & (shapely.distance(whole, pts) > bleed + 1e-6)).any(), "wider than the bleed"
        if bleed:
            gap = shapely.distance(whole, pts)
            waste = (gap > 0) & (gap < bleed - slack) & (shapely.distance(flaps, pts) > 0)
            assert waste.sum() > 200 and painted[waste].all(), "bleed missing beside a cut line"
        # outside, every colour comes from a face whose side is near
        table = {c: f for f, c in colours.items()}
        shape = {f: shapely.Polygon(P) for _, f, P in faces}
        r, c = np.nonzero(painted & ~shapely.dwithin(whole, pts, 1e-6))
        for i in range(0, len(r), 211):
            f = table[tuple(int(v) for v in rgba[r[i], c[i], :3])]
            assert shapely.distance(shape[f], pts[r[i], c[i]]) <= bleed + 1e-6


def test_flap_blank_except_for_the_bleed_at_its_base(patchwork):
    p, colours = patchwork
    dpi, bleed, layout = 150, 1.0, p.read_layout()
    checked = 0
    for page in layout["pages"]:
        im = sheet(p, dpi, bleed, page["number"])
        rgba, pts = np.asarray(im), centres(im, dpi)
        faces = shapely.union_all([shapely.Polygon(P) for _, _, P in faces_on(p, layout, page["number"])])
        shapely.prepare(faces)
        for _, q in flaps_on(p, layout, page["number"]):
            at = around(im, dpi, shapely.Polygon(q))
            here = pts[at]
            inside = shapely.contains(shapely.Polygon(q), here) & ~shapely.dwithin(faces, here, 1e-6)
            base = shapely.distance(shapely.LineString(q[:2]), here)
            assert not rgba[at][inside & (base > bleed + 1e-6)][:, 3].any(), "colour where the glue goes"
            strip = inside & (base < bleed - 25.4 / dpi)
            assert rgba[at][strip][:, 3].all()
            checked += int(strip.sum())
    assert checked > 300


def test_bleed_keeps_away_from_other_islands(patchwork):
    p, _ = patchwork
    dpi, bleed, layout = 120, 2.0, p.read_layout()
    u = p.read_unfold()
    assert len(u["islands"]) >= 2
    a, b = (dict(pl) for pl in sorted(layout["placements"], key=lambda pl: pl["island"])[:2])
    both = dict(layout, placements=[a, b])

    def body(name, flaps=True):
        polys = [P for i, _, P in faces_on(p, both) if i == name] + [q for i, q in flaps_on(p, both) if i == name and flaps]
        return shapely.union_all([shapely.Polygon(q) for q in polys])

    # slide the second island sideways until the two are 1 mm apart, closer than the packing would allow
    a.update(page=1), b.update(page=1, rotation=0.0, tx=0.0, ty=0.0)
    a.update(rotation=0.0, tx=30.0, ty=60.0)
    b["tx"] = body(a["island"]).bounds[2] + 1.0 - body(b["island"]).bounds[0]
    b["ty"] = 60.0
    while body(a["island"]).distance(body(b["island"])) > 1.0:
        b["tx"] -= 0.25
    im = sheet(p, dpi, bleed, layout=both)
    rgba, pts = np.asarray(im), centres(im, dpi)
    fa, fb = body(a["island"], False), body(b["island"], False)
    outside = (rgba[..., 3] > 0) & ~shapely.dwithin(shapely.union(fa, fb), pts, 1e-6)
    da, db = shapely.distance(body(a["island"]), pts), shapely.distance(body(b["island"]), pts)
    na, nb = shapely.distance(fa, pts), shapely.distance(fb, pts)
    clear = layout["padding_mm"] / 2
    ok = ((na <= bleed + 1e-6) & (db >= clear - 1e-6)) | ((nb <= bleed + 1e-6) & (da >= clear - 1e-6))
    assert outside.sum() > 200 and ok[outside].all()


# --------------------------------------------------------------------------
# Materials
# --------------------------------------------------------------------------

def colours_of(im) -> set:
    a = np.asarray(im)
    return {tuple(c) for c in np.unique(a[a[..., 3] > 0][:, :3], axis=0).tolist()}


def material(**values):
    return lambda d: d["materials"][0].update(values)


def srgb_product(value: int, factor: float) -> int:
    """8-bit sRGB value times a linear factor, by the formulas of IEC 61966-2-1."""
    c = value / 255
    light = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) * factor
    return int(255 * (12.92 * light if light <= 0.0031308 else 1.055 * light ** (1 / 2.4) - 0.055) + 0.5)


def test_gltf_base_color_multiplies_the_image_in_linear_light(textured):
    p = textured(Image.new("RGB", (4, 4), (200, 100, 50)), kind="glb")
    edit_source(p, material(base_color=[0.5, 1.0, 0.2, 1.0]))
    want = (srgb_product(200, 0.5), 100, srgb_product(50, 0.2))
    assert want[0] == pytest.approx(146, abs=1), "not 100, the product of the sRGB values"
    assert colours_of(sheet(p)) == {want}


def test_gltf_factor_from_the_file(textured):
    p = textured(Image.new("RGB", (4, 4), (200, 100, 50)), kind="glb", factor=(0.5, 1.0, 0.2, 1.0))
    (got,) = colours_of(sheet(p))
    want = (srgb_product(200, 0.5), 100, srgb_product(50, 0.2))
    assert np.abs(np.array(got) - want).max() <= 1                # the loader may keep the factor in 8 bits


@pytest.mark.parametrize("base", [None, [1.0, 1.0, 1.0, 1.0], [1, 1, 1]])
def test_gltf_factor_one_keeps_every_value(textured, base):
    p = textured(kind="glb")
    values = np.arange(256, dtype=np.uint8).reshape(16, 16)
    image = np.stack([values, values[::-1], values.T], -1)
    Image.fromarray(image).save(p.paths.root / "input-free.png")
    m = {"image": "input-free.png", "base_color": base}
    assert (artwork.Look([m], ".glb", {}, lambda rel: p.paths.root / rel).texture(0).levels[0] == image).all()


def test_gltf_flat_colour_is_converted(textured):
    p = textured(kind="glb")
    edit_source(p, material(image=None, base_color=[0.5, 0.002, 0.0, 1.0]))
    assert colours_of(sheet(p)) == {(srgb_product(255, 0.5), srgb_product(255, 0.002), 0)}
    assert srgb_product(255, 0.5) == 188
    edit_source(p, material(base_color=None))
    assert colours_of(sheet(p)) == {(255, 255, 255)}


WHITE = (255, 255, 255)


@pytest.mark.parametrize("alpha, factor, extra, want", [
    (0, 1.0, {}, (200, 100, 50)),                                             # OPAQUE is the default
    (0, 0.0, {"alpha_mode": "OPAQUE"}, (200, 100, 50)),
    (0, 1.0, {"alpha_mode": None, "alpha_cutoff": None}, (200, 100, 50)),
    (128, 1.0, {"alpha_mode": "MASK"}, (200, 100, 50)),                       # 128/255 is above the default 0.5
    (127, 1.0, {"alpha_mode": "MASK"}, WHITE),
    (128, 0.9, {"alpha_mode": "MASK"}, WHITE),                                # the factor's alpha counts too
    (51, 1.0, {"alpha_mode": "MASK", "alpha_cutoff": 0.2}, (200, 100, 50)),   # equal to the cutoff is kept
    (255, 1.0, {"alpha_mode": "MASK", "alpha_cutoff": 1.1}, WHITE),
    (51, 1.0, {"alpha_mode": "BLEND"}, (244, 224, 214)),                      # 0.2 x colour + 0.8 x white
    (102, 0.5, {"alpha_mode": "BLEND"}, (244, 224, 214)),
])
def test_gltf_alpha_modes(textured, alpha, factor, extra, want):
    p = textured(Image.new("RGBA", (4, 4), (200, 100, 50, alpha)), kind="glb")

    def fn(d):
        m = d["materials"][0]
        m.pop("alpha_mode", None)
        m.pop("alpha_cutoff", None)
        m.update(base_color=[1.0, 1.0, 1.0, factor], **extra)
        Image.new("RGBA", (4, 4), (200, 100, 50, alpha)).save(p.paths.root / m["image"])
    edit_source(p, fn)
    assert colours_of(sheet(p)) == {want}


@pytest.mark.parametrize("mode, want", [("OPAQUE", (0, 255, 0)), ("MASK", WHITE), ("BLEND", (153, 255, 153))])
def test_gltf_alpha_of_a_flat_colour(textured, mode, want):
    p = textured(kind="glb")
    edit_source(p, material(image=None, base_color=[0.0, 1.0, 0.0, 0.4], alpha_mode=mode))
    assert colours_of(sheet(p)) == {want}


@pytest.mark.parametrize("values", [{"alpha_mode": "opaque"}, {"alpha_mode": 1}, {"alpha_mode": []},
                                    {"alpha_cutoff": "x"}, {"alpha_cutoff": math.nan}, {"alpha_cutoff": [0.5]}])
def test_malformed_alpha_fields(textured, values):
    p = textured()
    edit_source(p, material(**values))
    with pytest.raises(UnfoldError) as err:
        artwork.check_source(p.paths)
    assert err.value.details["reason"] == "invalid"


@pytest.mark.parametrize("suffix", ["obj", "OBJ"])
def test_obj_image_is_not_tinted_by_kd(new_project, tmp_path, suffix):
    """Exporters write an average colour (or d 0) as Kd next to map_Kd: only the image counts."""
    src = tmp_path / f"model.{suffix}"
    src.write_text(cube_obj(), encoding="utf-8")
    p = new_project(f"art{next(_counter)}", src, 40.0)
    (p.paths.input / "model.mtl").write_text("newmtl skin\nKd 0.5 1.0 0.2\nd 0.3\nmap_Kd skin.png\n", encoding="utf-8")
    Image.new("RGBA", (4, 4), (200, 100, 50, 255)).save(p.paths.input / "skin.png")
    p.pack()
    data = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    assert data["materials"][0]["base_color"] == [0.5, 1.0, 0.2, 0.3], "uv_source.json still records Kd"
    assert colours_of(sheet(p)) == {(200, 100, 50)}
    Image.new("RGBA", (4, 4), (0, 0, 0, 51)).save(p.paths.input / "skin.png")
    assert colours_of(sheet(p)) == {(204, 204, 204)}, "the image's own alpha still counts"
    (p.paths.input / "skin.png").unlink()                         # without the image: flat Kd, d over white
    want = tuple(int(255 * (c * 0.3 + 0.7) + 0.5) for c in (0.5, 1.0, 0.2))
    assert colours_of(sheet(p)) == {want}


def test_material_without_image_is_flat(textured):
    p = textured()
    edit_source(p, material(image=None, base_color=[1.0, 0.0, 0.2, 1.0]))
    assert colours_of(sheet(p)) == {(255, 0, 51)}
    edit_source(p, material(image=None, base_color=None))
    assert colours_of(sheet(p)) == {(255, 255, 255)}


def test_alpha_is_composited_over_white(textured):
    p = textured()
    Image.new("RGBA", (4, 4), (0, 0, 0, 51)).save(p.paths.input / "skin.png")
    assert colours_of(sheet(p)) == {(204, 204, 204)}


def test_face_without_uv_stays_blank(patchwork):
    p, colours = patchwork
    layout = p.read_layout()
    _, bare, P = faces_on(p, layout)[0]
    edit_source(p, lambda d: d.update(faces=[r for r in d["faces"] if r["face"] != bare]))
    im = sheet(p, 200, 2.0)
    own = shapely.contains(shapely.Polygon(P).buffer(-0.01), centres(im, 200))
    assert own.sum() > 100 and not np.asarray(im)[own][:, 3].any()
    assert colours[bare] not in colours_of(im)


@pytest.mark.parametrize("damage", ["missing", "unreadable", "outside"])
def test_missing_image_falls_back_to_the_flat_colour(textured, damage, tmp_path):
    p = textured()
    if damage == "outside":
        uv_image().save(p.paths.root.parent / "secret.png")
    elif damage == "unreadable":
        (p.paths.input / "skin.png").write_bytes(b"not a picture")
    name = {"missing": "input/gone.png", "unreadable": "input/skin.png", "outside": "../secret.png"}[damage]
    edit_source(p, material(image=name, base_color=[0.0, 1.0, 0.0, 1.0]))
    assert colours_of(sheet(p)) == {(0, 255, 0)}
    switch(p)
    for script in ("render_preview", "render_preview", "export_print"):          # the second time from the cache
        found = [w for w in p.run(script)["warnings"] if w["code"] == "TEXTURE_MISSING"]
        assert [(w["material"], w["image"]) for w in found] == [("skin", name)], script


@pytest.mark.parametrize("size, limit", [((9000, 9000), 80), ((13000, 13000), 160), ((20001, 20000), None)])
def test_huge_image_is_not_decoded(textured, monkeypatch, recwarn, size, limit):
    """Below, between and above Pillow's own two limits; only the header of the file says how large it is."""
    p = textured()
    if limit:
        monkeypatch.setattr(artwork, "MAX_DECODED_PIXELS", limit * 1_000_000)
    head = struct.pack(">IIBBBBB", *size, 8, 0, 0, 0, 0)
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))  # noqa: E731
    (p.paths.input / "skin.png").write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(b"\0")) + chunk(b"IEND", b""))
    edit_source(p, material(base_color=[0.0, 1.0, 0.0, 1.0]))
    limit = Image.MAX_IMAGE_PIXELS
    monkeypatch.setattr(PngImagePlugin.PngImageFile, "load", lambda self: pytest.fail("decoded"))
    source = artwork.Source(p.paths)
    texture = source.look.texture(0)
    monkeypatch.undo()
    assert texture.warning["code"] == "TEXTURE_MISSING"
    assert f"{size[0]} x {size[1]} pixels" in texture.warning["message"]
    assert (texture.warning["material"], texture.warning["image"]) == ("skin", "input/skin.png")
    assert texture.levels[0].tolist() == [[[0, 255, 0]]]
    assert Image.MAX_IMAGE_PIXELS == limit
    assert not [w for w in recwarn if issubclass(w.category, Image.DecompressionBombWarning)]


def test_largest_image_is_decoded(textured, monkeypatch):
    p = textured(Image.new("RGB", (40, 30), (9, 8, 7)))
    monkeypatch.setattr(artwork, "MAX_DECODED_PIXELS", 1200)
    assert artwork.Source(p.paths).look.texture(0).warning is None
    monkeypatch.setattr(artwork, "MAX_DECODED_PIXELS", 1199)
    assert artwork.Source(p.paths).look.texture(0).warning["code"] == "TEXTURE_MISSING"


def look_of(path, fmt=".obj", uv=((0, 0), (1, 0), (0, 1)), colors=None, **values):
    """A Look with one face; the image is the file ``path``, or None."""
    m = {"name": "m", "image": path and path.name, "base_color": None, **values}
    return artwork.Look([m], fmt, {0: (0, uv, colors)}, lambda rel: path)


@pytest.mark.parametrize("size, limit, factor", [((60, 40), 600, 2), ((61, 43), 700, 2), ((61, 43), 315, 3), ((200, 7), 90, 5)])
@pytest.mark.parametrize("kind", ["png", "jpg", "palette", "grey16"])
def test_big_image_is_reduced_in_place(tmp_path, monkeypatch, kind, size, limit, factor):
    """Every pixel of the reduced image is the average of its share of the original, also where the factor does not
    divide the size: with whole blocks a gradient would end up shifted at the far border."""
    w, h = size
    x, y = np.arange(w) + 0.5, np.arange(h) + 0.5
    a = np.stack([np.broadcast_to(x * 255 / w, (h, w)), np.broadcast_to(y[:, None] * 255 / h, (h, w)), np.full((h, w), 90)], -1)
    f = tmp_path / f"big.{'jpg' if kind == 'jpg' else 'png'}"
    if kind == "grey16":
        a[:] = a[..., :1]
        Image.fromarray(np.round(a[..., 0] * 257).astype(np.uint16)).save(f)
    elif kind == "palette":
        a[:] = a[..., :1]
        im = Image.fromarray(np.round(a[..., 0]).astype(np.uint8))
        im.putpalette([v for i in range(256) for v in (i, i, i)])
        im.save(f)
    else:
        Image.fromarray(np.round(a).astype(np.uint8)).save(f, **({"quality": 100, "subsampling": 0} if kind == "jpg" else {}))
    monkeypatch.setattr(artwork, "MAX_IMAGE_PIXELS", limit)
    texture = look_of(f).texture(0)
    got = texture.levels[0].astype(float)
    H, W = got.shape[:2]
    assert texture.warning is None and (W, H) == (-(-w // factor), -(-h // factor))
    u, v = (np.arange(W) + 0.5) / W * 255, (np.arange(H) + 0.5) / H * 255
    # Pillow counts whole pixels, so an average may be off by half of one: for a JPEG, one that is already reduced
    slack, step = (2.5, 4 if factor > 3 else 2) if kind == "jpg" else (0.75, 1)
    assert np.abs(got[..., 0] - u).max() <= slack + step * 255 / w / 2
    if kind in ("png", "jpg"):
        assert np.abs(got[..., 1] - v[:, None]).max() <= slack + step * 255 / h / 2
        assert np.abs(got[..., 2] - 90).max() <= slack


def test_big_image_in_bands_equals_one_piece(tmp_path, monkeypatch):
    rng = np.random.default_rng(5)
    f = tmp_path / "big.png"
    Image.fromarray(rng.integers(0, 256, (97, 83, 4), dtype=np.uint8), "RGBA").save(f)
    whole = look_of(f).texture(0).levels[0]
    monkeypatch.setattr(artwork, "CHUNK", 40)
    assert np.array_equal(look_of(f).texture(0).levels[0], whole)
    monkeypatch.setattr(artwork, "MAX_IMAGE_PIXELS", 3000)
    bands = look_of(f).texture(0).levels[0]
    monkeypatch.undo()
    monkeypatch.setattr(artwork, "MAX_IMAGE_PIXELS", 3000)
    assert bands.shape == (49, 42, 3) and np.array_equal(look_of(f).texture(0).levels[0], bands)


def test_alpha_is_settled_before_a_big_image_is_reduced(tmp_path, monkeypatch):
    """Left half opaque red, right half clear green: the green must not leak in, and OPAQUE must keep it."""
    a = np.zeros((40, 40, 4), np.uint8)
    a[:, :20], a[:, 20:] = (255, 0, 0, 255), (0, 255, 0, 0)
    a[::2, 20:, 3] = 255                                          # every other row of the right half shows
    f = tmp_path / "big.png"
    Image.fromarray(a, "RGBA").save(f)
    monkeypatch.setattr(artwork, "MAX_IMAGE_PIXELS", 400)
    for mode, right in (("OPAQUE", (0, 255, 0)), ("MASK", (128, 255, 128)), ("BLEND", (128, 255, 128))):
        got = look_of(f, ".glb", alpha_mode=mode).texture(0).levels[0]
        assert got.shape == (20, 20, 3) and (got[:, :10] == (255, 0, 0)).all()
        assert (got[:, 10:] == right).all(), mode


def cube_files(folder, kind: str, image: str, buffer: str = "cube.bin") -> None:
    """The cube as model.obj + model.mtl, or model.gltf + ``buffer``; ``image`` as written in the file."""
    if kind == "obj":
        (folder / "model.obj").write_text(cube_obj(), encoding="utf-8")
        (folder / "model.mtl").write_text(f"newmtl skin\nKd 0 1 0\nmap_Kd {image}\n", encoding="utf-8")
        return
    glb = cube_glb(b"", factor=(0.0, 1.0, 0.0, 1.0) if "gone" in image else (1.0, 1.0, 1.0, 1.0))
    size = struct.unpack("<I", glb[12:16])[0]
    doc = json.loads(glb[20:20 + size])
    doc["images"], doc["buffers"][0]["uri"] = [{"uri": image}], buffer
    (folder / "model.gltf").write_text(json.dumps(doc), encoding="utf-8")
    (folder / unquote(buffer)).write_bytes(glb[28 + size:])


def new_to_export(cli, folder, kind: str):
    """Every step through the command line. -> (project, {step: TEXTURE_MISSING warnings})"""
    name, found = f"art{next(_counter)}", {}
    for step, *args in (("new", "project", "new", name, folder / f"model.{kind}"), ("prep", "mesh_prep", name),
                        ("unfold", "unfold", name, "--height", 40), ("pack", "pack_layout", name),
                        ("on", "project", "artwork", name, "on"), ("preview", "render_preview", name),
                        ("export", "export_print", name)):
        code, out = cli(*args)
        assert code == 0, out
        found[step] = [(w["material"], w["image"]) for w in out["warnings"] if w["code"] == "TEXTURE_MISSING"]
    return Project(name), found


@pytest.mark.parametrize("kind, image", [("obj", "gone skin.png"), ("gltf", "gone%20skin.png")])
def test_missing_file_is_reported_from_new_to_export(cli, projects_root, tmp_path, kind, image):
    cube_files(tmp_path, kind, image)
    p, found = new_to_export(cli, tmp_path, kind)
    once = [("skin", "gone skin.png")]
    assert found == {"new": [], "prep": once, "unfold": [], "pack": [], "on": once, "preview": once, "export": once}
    assert common.read_json(p.paths.uv_source)["materials"][0]["missing_image"] == "gone skin.png"
    assert colours_of(sheet(p)) == {(0, 255, 0)}


def test_encoded_names_from_new_to_export(cli, projects_root, tmp_path):
    """Percent-encoded image and buffer: the same print as with plain names."""
    sheets = []
    for image, buffer in (("skin.png", "cube.bin"), ("my%20s%C6%A1n.png", "my%20d%E1%BB%AF%20li%E1%BB%87u.bin")):
        folder = tmp_path / f"src{len(sheets)}"
        folder.mkdir()
        cube_files(folder, "gltf", image, buffer)
        uv_image().save(folder / unquote(image))
        p, found = new_to_export(cli, folder, "gltf")
        assert not any(found.values())
        assert (p.paths.input / unquote(image)).is_file() and (p.paths.input / unquote(buffer)).is_file()
        assert "missing_image" not in common.read_json(p.paths.uv_source)["materials"][0]
        sheets.append(sheet(p))
    assert len(colours_of(sheets[0])) > 100 and np.array_equal(*map(np.asarray, sheets))


def test_missing_image_shared_by_two_entries_is_reported_once(textured):
    """glTF primitives with the same material have an entry each in uv_source.json."""
    p = textured()

    def split(data):
        data["materials"] = [{"name": "skin", "image": None, "base_color": None, "missing_image": "gone.png"}] * 2
        for r in data["faces"]:
            r["material"] = r["face"] % 2
    edit_source(p, split)
    switch(p)
    for script in ("render_preview", "export_print"):
        found = [w for w in p.run(script)["warnings"] if w["code"] == "TEXTURE_MISSING"]
        assert [(w["material"], w["image"]) for w in found] == [("skin", "gone.png")], script


def test_malformed_missing_image(textured):
    p = textured()
    edit_source(p, material(image=None, missing_image=["x"]))
    with pytest.raises(UnfoldError) as err:
        artwork.check_source(p.paths)
    assert err.value.code == "NO_UV" and err.value.details["reason"] == "invalid"


# --------------------------------------------------------------------------
# Wrap modes
# --------------------------------------------------------------------------

def texel_index(i: int, size: int, wrap: str) -> int:
    """The texel shown at position ``i`` of an endless row, written out as the row itself."""
    if wrap == "clamp":
        return min(max(i, 0), size - 1)
    row = list(range(size)) + (list(range(size))[::-1] if wrap == "mirror" else [])
    return row[i % len(row)]


def bilinear(a: np.ndarray, u: float, v: float, wrap) -> np.ndarray:
    h, w = a.shape[:2]
    x, y = u * w - 0.5, (1 - v) * h - 0.5
    i, j = math.floor(x), math.floor(y)
    out = np.zeros(3)
    for dj in (0, 1):
        for di in (0, 1):
            weight = (x - i if di else 1 - x + i) * (y - j if dj else 1 - y + j)
            out += weight * a[texel_index(j + dj, h, wrap[1]), texel_index(i + di, w, wrap[0])]
    return out


@pytest.mark.parametrize("wrap", list(itertools.product(artwork.WRAP_MODES, repeat=2)))
def test_wrap_modes_against_a_reference(tmp_path, wrap):
    rng = np.random.default_rng(7)
    a = rng.integers(0, 256, (4, 5, 3), dtype=np.uint8)
    f = tmp_path / "a.png"
    Image.fromarray(a).save(f)
    uv = np.array([(-2.3, -1.7), (3.1, -1.2), (-0.4, 2.6)])
    look = look_of(f, uv=uv, wrap=list(wrap))
    bary = rng.dirichlet((1, 1, 1), 400)
    want = np.array([bilinear(a, *(b @ uv), wrap) for b in bary])
    assert np.abs(look.colours(0, bary) - want).max() <= 0.51
    # the same through the sheet, with the face printed large enough that nothing is averaged
    Q = np.array([(0.0, 900.0), (900.0, 900.0), (0.0, 0.0)])
    texture, uv2, colors = look.surface(0)
    x, y = (bary @ Q).T
    assert np.abs(artwork._FaceMap(texture, Q, uv2, colors)(x, y) - want).max() <= 0.51


@pytest.mark.parametrize("wrap", artwork.WRAP_MODES)
@pytest.mark.parametrize("copy", [0, 1, -1])
@pytest.mark.parametrize("squeeze", [0.5, 1.0, 9.0, 40.0])
def test_chart_that_fills_one_copy_keeps_the_opposite_border_out(tmp_path, wrap, copy, squeeze):
    """u from 0 to 1 in one copy of the image, left half black, right half white: neither the averaged levels nor the
    bleed just outside the face may mix the two borders. In an odd mirrored copy left and right are swapped, and
    beside the image ``clamp`` holds the border texel."""
    n = 64
    a = np.zeros((n, n, 3), np.uint8)
    a[:, n // 2:] = 255
    f = tmp_path / "a.png"
    Image.fromarray(a).save(f)
    texture, uv, _ = look_of(f, uv=[(copy, 0), (copy + 1, 0), (copy, 1)], wrap=[wrap, "repeat"]).surface(0)
    s = n / squeeze                                                 # pixels across the face
    at = artwork._FaceMap(texture, np.array([(0.0, s), (s, s), (0.0, 0.0)]), uv)
    left, right = (at(np.array([x]), np.array([s - 0.5]))[0, 0] for x in (-0.4, s + 0.4))
    want = {"repeat": (0, 255), "mirror": (0, 255) if copy == 0 else (255, 0),
            "clamp": {0: (0, 255), 1: (255, 255), -1: (0, 0)}[copy]}[wrap]
    if s > 4:
        assert (left, right) == want
    else:                                                          # a face this small averages over most of itself
        assert abs(int(left) - want[0]) <= 128 and abs(int(right) - want[1]) <= 128


@pytest.mark.parametrize("wrap", [["clamp", "clamp"], ["mirror", "clamp"], ["repeat", "mirror"]])
def test_wrap_on_the_sheet(textured, wrap):
    scale, shift = 2.0, -0.6
    p = textured(scale=scale, shift=shift)
    edit_source(p, material(wrap=wrap))
    uv = true_uv(p, "obj", scale=scale, shift=shift)
    im, a = sheet(p, 300), np.asarray(uv_image()).astype(float)
    n = 0
    for _, face, P in faces_on(p, p.read_layout()):
        for b in BARY:
            u, v = b @ uv[face]
            want = bilinear(a, u, v, wrap)
            if np.abs(want - bilinear(a, u + 0.02, v + 0.02, wrap)).max() > 20:      # a jump of a repeated axis
                continue
            assert np.abs(pixel(im, b @ P, 300)[:3] - want).max() <= 3.0, (face, u, v)
            n += 1
    assert n > 40


@pytest.mark.parametrize("wrap", ["clamp", ["clamp"], ["clamp", "tile"], ["clamp", None], [["clamp"], "clamp"], {}])
def test_malformed_wrap(textured, wrap):
    p = textured()
    edit_source(p, material(wrap=wrap))
    with pytest.raises(UnfoldError) as err:
        artwork.check_source(p.paths)
    assert err.value.details["reason"] == "invalid"


# --------------------------------------------------------------------------
# paint.json: flat faces without UVs, vertex colours
# --------------------------------------------------------------------------

def write_paint(p, materials, faces, source_file="input/model.obj") -> None:
    common.write_json(p.paths.paint, {
        "version": 1, "mesh_hash": common.file_hash(p.paths.normalized), "source_file": source_file, "baked": False,
        "materials": materials, "faces": faces})


def test_flat_faces_without_uvs_print_like_flat_faces_with_uvs(patchwork):
    """The same colours, the same bleed, pixel for pixel, whichever of the two files they come from."""
    p, _ = patchwork
    data = common.read_json(p.paths.uv_source)
    want = np.asarray(sheet(p, 150, 2.0))
    bare = [{k: v for k, v in r.items() if k != "uv"} for r in data["faces"]]
    p.paths.uv_source.unlink()
    write_paint(p, data["materials"], bare)
    assert np.array_equal(np.asarray(sheet(p, 150, 2.0)), want)
    # half here, half there; a face in both is printed from paint.json
    common.write_json(p.paths.uv_source, dict(data, faces=data["faces"][:9], materials=data["materials"][::-1]))
    write_paint(p, data["materials"], bare[4:] + bare[:4])
    assert np.array_equal(np.asarray(sheet(p, 150, 2.0)), want)
    common.write_json(p.paths.uv_source, dict(data, faces=data["faces"][:9]))
    write_paint(p, data["materials"], bare[9:])
    assert np.array_equal(np.asarray(sheet(p, 150, 2.0)), want)


def test_face_without_uvs_ignores_the_image(textured):
    p = textured()
    data = common.read_json(p.paths.uv_source)
    p.paths.uv_source.unlink()
    m = dict(data["materials"][0], base_color=[1.0, 0.0, 0.2, 1.0])
    write_paint(p, [m], [{"face": r["face"], "material": 0} for r in data["faces"]])
    assert colours_of(sheet(p)) == {(255, 0, 51)}
    write_paint(p, [dict(m, image="input/gone.png")], [{"face": r["face"], "material": 0} for r in data["faces"]])
    image, warnings = artwork.page_artwork_report(artwork.Source(p.paths), p.read_unfold(), p.read_layout(), 1, 100, 1.0)
    assert colours_of(image) == {(255, 0, 51)} and not warnings, "finding the image would change nothing"


def test_faces_nobody_lists_stay_blank(patchwork):
    p, colours = patchwork
    data = common.read_json(p.paths.uv_source)
    p.paths.uv_source.unlink()
    layout = p.read_layout()
    _, bare, P = faces_on(p, layout)[0]
    _, white, W = faces_on(p, layout)[1]
    materials = data["materials"]
    materials[white]["base_color"] = None                             # listed, but without any colour
    write_paint(p, materials, [{"face": f, "material": f} for f in colours if f != bare])
    im = sheet(p, 200, 2.0)
    for T in (P, W):
        own = shapely.contains(shapely.Polygon(T).buffer(-0.01), centres(im, 200))
        assert own.sum() > 100 and not np.asarray(im)[own][:, 3].any()


CORNERS = np.array([[1.0, 0.0, 0.0, 1.0], [0.0, 1.0, 0.1, 1.0], [0.2, 0.3, 1.0, 1.0]])


def linear_to_srgb(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.maximum(c, 1e-12) ** (1 / 2.4) - 0.055)


def srgb_to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


@pytest.mark.parametrize("fmt", ["glb", "ply"])
def test_vertex_colours_are_interpolated(textured, fmt):
    """glTF: a mix of linear values, times base_color, shown in sRGB. Other formats: a mix of the sRGB values, and
    base_color does not count."""
    p = textured()
    faces = [r["face"] for r in common.read_json(p.paths.uv_source)["faces"]]
    p.paths.uv_source.unlink()
    base = [0.5, 1.0, 0.8, 1.0]
    write_paint(p, [{"name": "m", "image": None, "base_color": base}],
                [{"face": f, "material": 0, "colors": np.roll(CORNERS, f % 3, 0).tolist()} for f in faces],
                f"input/model.{fmt}")
    im = sheet(p, 300)
    n = 0
    for _, f, P in faces_on(p, p.read_layout()):
        for b in BARY:
            at = np.array([int(v) + 0.5 for v in ((b @ P) * 300 / 25.4 * [1, -1] + [0, im.size[1]])])       # its pixel
            Q = P * 300 / 25.4 * [1, -1] + [0, im.size[1]]
            w = np.linalg.solve(np.vstack([Q.T, np.ones(3)]), [*at, 1.0])
            c = (w @ np.roll(CORNERS, f % 3, 0))[:3]
            want = linear_to_srgb(c * base[:3]) if fmt == "glb" else c
            got = np.asarray(im)[int(at[1]), int(at[0])]
            assert np.abs(got[:3] - want * 255).max() <= 0.51 and got[3] == 255
            n += 1
    assert n == 60


def test_linear_light_middle(tmp_path):
    """Half way between black and white: 188 in linear light, 128 between sRGB values."""
    c = [[0, 0, 0, 1], [1, 1, 1, 1], [1, 1, 1, 1]]
    for fmt, want in ((".glb", 188), (".gltf", 188), (".ply", 128), (".obj", 128)):
        look = artwork.Look([{"image": None, "base_color": None}], fmt, {3: (0, None, c)}, lambda rel: None)
        assert look.colours(3, [[0.5, 0.25, 0.25]]).tolist() == [[want] * 3], fmt


def test_white_vertex_colours_are_not_blank():
    look = artwork.Look([{"image": None, "base_color": None}] * 2, ".glb",
                        {0: (0, None, np.ones((3, 4))), 1: (1, None, None)}, lambda rel: None)
    assert look.surface(0) is not None and look.surface(1) is None


def test_vertex_colours_over_an_image(tmp_path):
    f = tmp_path / "a.png"
    Image.new("RGBA", (8, 8), (200, 100, 50, 128)).save(f)
    c = np.array([[0.5, 1.0, 0.25, 0.5]] * 3)
    base = [1.0, 0.5, 1.0, 0.9]
    light = linear_to_srgb(srgb_to_linear(np.array([200, 100, 50]) / 255) * base[:3] * c[0, :3]) * 255
    alpha = 128 / 255 * 0.9 * 0.5
    b = [[0.2, 0.3, 0.5]]
    for values, want in (({}, light), ({"alpha_mode": "BLEND"}, light * alpha + 255 * (1 - alpha)),
                         ({"alpha_mode": "MASK", "alpha_cutoff": alpha + 0.02}, 255.0),
                         ({"alpha_mode": "MASK", "alpha_cutoff": alpha - 0.02}, light)):
        got = look_of(f, ".glb", colors=c, base_color=base, **values).colours(0, b)
        assert np.abs(got - want).max() <= 1.51, values
    assert look_of(f, ".ply", colors=c, alpha_mode="OPAQUE").colours(0, b).tolist() == \
        look_of(f, ".ply").colours(0, b).tolist(), "in other formats the image is what the author sees"


@pytest.mark.parametrize("mode", artwork.ALPHA_MODES)
def test_white_vertex_colours_change_nothing(tmp_path, mode):
    rng = np.random.default_rng(3)
    f = tmp_path / "a.png"
    a = rng.integers(0, 256, (16, 16, 4), dtype=np.uint8)
    if mode == "MASK":
        a[..., 3] = 255
    Image.fromarray(a, "RGBA").save(f)
    b = rng.dirichlet((1, 1, 1), 300)
    values = dict(alpha_mode=mode, base_color=[0.5, 0.9, 1.0, 0.8])
    plain = look_of(f, ".glb", **values)
    # a hair below one, or the look would leave the factor out by itself
    tinted = look_of(f, ".glb", colors=np.full((3, 4), 1 - 1e-9), **values)
    assert tinted.surface(0)[2] is not None
    for texels in (1.0, 3.0):
        assert np.abs(plain.colours(0, b, texels).astype(int) - tinted.colours(0, b, texels)).max() <= 2


def test_look_and_sheet_agree(textured):
    p = textured()
    look, im = artwork.Source(p.paths).look, sheet(p, 300)
    for _, f, P in faces_on(p, p.read_layout()):
        Q = P * 300 / 25.4 * [1, -1] + [0, im.size[1]]
        at = np.floor(BARY @ Q) + 0.5
        b = np.linalg.solve(np.vstack([Q.T, np.ones(3)]), np.vstack([at.T, np.ones(len(at))])).T
        shown = np.asarray(im)[at[:, 1].astype(int), at[:, 0].astype(int), :3]
        assert np.abs(look.colours(f, b).astype(int) - shown).max() <= 1
    assert (look.colours([99, -1, 0], np.full((3, 3), 1 / 3))[:2] == 255).all(), "blank faces are white"


def test_look_averages(tmp_path):
    f = tmp_path / "a.png"
    Image.fromarray((np.indices((256, 256)).sum(0) % 2 * 255).astype(np.uint8)).save(f)
    b = np.random.default_rng(1).dirichlet((2, 2, 2), 500)
    got = look_of(f).colours(0, b, 8.0)
    assert np.abs(got.astype(int) - 128).max() <= 2
    each = look_of(f).colours(0, b, np.where(np.arange(500) % 2, 8.0, 1.0))
    assert (each[1::2] == got[1::2]).all() and each[::2].std() > 20


def test_hash_and_cache_follow_paint(textured):
    p = textured()
    switch(p)
    plain, key = artwork.source_hash(p.paths), key_of(p)
    data = common.read_json(p.paths.uv_source)
    write_paint(p, [{"name": "m", "image": None, "base_color": [1, 0, 0, 1]}], [{"face": 0, "material": 0}])
    assert artwork.source_hash(p.paths) != plain and key_of(p) != key
    write_paint(p, data["materials"], [])
    unused = artwork.source_hash(p.paths)
    write_paint(p, data["materials"], data["faces"])
    first = artwork.source_hash(p.paths)
    Image.new("RGB", (4, 4), (1, 2, 3)).save(p.paths.input / "skin.png")
    assert len({plain, unused, first, artwork.source_hash(p.paths)}) == 4
    uv_image().save(p.paths.input / "skin.png")
    p.paths.paint.unlink()
    assert artwork.source_hash(p.paths) == plain and key_of(p) == key


def test_source_hash_without_paint_is_the_documented_one(textured):
    """Exports recorded before paint.json existed must stay current."""
    import hashlib
    p = textured()
    h = hashlib.sha256(p.paths.uv_source.read_bytes())
    h.update(json.dumps(["input/skin.png", common.file_hash(p.paths.input / "skin.png")]).encode())
    assert artwork.source_hash(p.paths) == h.hexdigest()


@pytest.mark.parametrize("damage", [
    "stale", "text", [{"face": 0, "material": 0, "uv": [[0, 0]]}], [{"face": 0, "material": 1}], [{"face": -1, "material": 0}],
    [{"face": 0}], [{"face": 0, "material": 0, "colors": [[1, 0, 0]] * 3}], [{"face": 0, "material": 0, "colors": "red"}],
    [{"face": 0, "material": 0, "colors": [[1, 0, 0, math.nan]] * 3}]])
def test_bad_paint_is_an_error_even_with_good_uvs(textured, damage):
    p = textured()
    write_paint(p, [{"name": "m", "image": None, "base_color": None}], damage if isinstance(damage, list) else [])
    if damage == "stale":
        common.write_json(p.paths.paint, dict(common.read_json(p.paths.paint), mesh_hash="0" * 64))
    elif damage == "text":
        p.paths.paint.write_text("{", encoding="utf-8")
    with pytest.raises(UnfoldError) as err:
        artwork.check_source(p.paths)
    assert err.value.code == "NO_UV"
    assert err.value.details["reason"] == ("stale" if damage == "stale" else "invalid")
    assert "work/paint.json" in err.value.message and f"/prep {p.name}" in err.value.message
    # the other way round: a good paint.json does not hide a bad uv_source.json
    write_paint(p, [], [])
    edit_source(p, lambda d: d.update(mesh_hash="0" * 64))
    with pytest.raises(UnfoldError, match="work/uv_source.json"):
        artwork.check_source(p.paths)


def test_uv_source_still_needs_uvs(textured):
    p = textured()
    edit_source(p, lambda d: d["faces"][0].pop("uv"))
    with pytest.raises(UnfoldError, match="uv_source.json is corrupted"):
        artwork.check_source(p.paths)


def test_paint_alone_is_enough_to_export(textured):
    p = textured()
    faces = [r["face"] for r in common.read_json(p.paths.uv_source)["faces"]]
    p.paths.uv_source.unlink()
    write_paint(p, [{"name": "m", "image": None, "base_color": [0, 0, 1, 1]}], [{"face": f, "material": 0} for f in faces])
    switch(p, artwork_dpi=72)
    res = p.run("render_preview")
    assert not [w for w in res["warnings"] if w["code"] == "NO_UV"]
    p.run("export_print")
    assert common.read_json(p.paths.work / "export.json")["artwork"]["source_hash"] == artwork.source_hash(p.paths)
    assert b"<image" in p.paths.svg.read_bytes()


# --------------------------------------------------------------------------
# Output files
# --------------------------------------------------------------------------

def outputs(p) -> dict:
    """Everything the two renderers write, without what differs from run to run (PDF dates)."""
    from pypdf import PdfReader
    out = {f.name: f.read_bytes() for f in sorted(p.paths.output.glob("*.svg"))}
    out["labels"] = p.paths.labels.read_bytes()
    for f in [*sorted(p.paths.work.glob("page_*.png")), p.paths.unfold_preview]:
        out[f.name] = np.asarray(Image.open(f)).tobytes()
    out["pdf"] = [pg.get_contents().get_data() for pg in PdfReader(p.paths.pdf).pages]
    return out


def both(p) -> dict:
    p.run("render_preview")
    p.run("export_print")
    return outputs(p)


def test_image_sits_in_exact_mm(textured):
    from pypdf import PdfReader
    p = textured()
    switch(p, artwork_dpi=200)
    p.run("export_print")
    layout = p.read_layout()
    W, H = layout["paper"]["width_mm"], layout["paper"]["height_mm"]
    px = round(W * 200 / 25.4), round(H * 200 / 25.4)
    mm = [n * 25.4 / 200 for n in px]
    want = np.asarray(sheet(p, 200))

    root = ET.fromstring(p.paths.page_svg(1).read_bytes())
    images = root.findall(f".//{SVG}g[@class='artwork']/{SVG}image")
    assert len(images) == 1
    el = images[0]
    x, y, w, h = (float(el.get(k)) for k in ("x", "y", "width", "height"))
    assert (x, y + h, w, h) == pytest.approx((0, H, *mm), abs=1e-4)
    assert el.get("href") is None, "xlink:href only: a second copy would double the file"
    uri = el.get(XLINK + "href")
    assert uri.startswith("data:image/png;base64,")
    assert b'xmlns:xlink="http://www.w3.org/1999/xlink"' in p.paths.page_svg(1).read_bytes()
    import base64
    got = np.asarray(Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))))
    assert (got == want).all()

    page = PdfReader(p.paths.pdf).pages[0]
    data = page.get_contents().get_data().decode("latin-1")
    m = re.search(r"([\d.]+) 0 0 ([\d.]+) 0 0 cm\s+/(\S+) Do", data)
    assert m, "the sheet image is not placed at the page origin"
    assert [float(m[1]) / 72 * 25.4, float(m[2]) / 72 * 25.4] == pytest.approx(mm, abs=1e-3)
    obj = page["/Resources"]["/XObject"]["/" + m[3]].get_object()
    assert (obj["/Width"], obj["/Height"]) == px
    rgb = np.asarray(page.images["/" + m[3]].image.convert("RGBA"))
    assert (rgb[want[..., 3] > 0] == want[want[..., 3] > 0]).all(), "the PDF must hold the same pixels"
    assert not rgb[want[..., 3] == 0][:, 3].any()


def test_layer_order_in_svg(textured):
    p = textured()
    switch(p, artwork_dpi=72)
    p.run("export_print")
    root = ET.fromstring(p.paths.page_svg(1).read_bytes())
    order = [g.get("class") for g in root.find(f"{SVG}g")]
    assert order[:3] == ["flap-fill", "artwork", "halo"]
    assert set(order[3:]) >= {"cut", "label_pair", "label_island"}
    # the stacked file has one image per sheet
    stacked = ET.fromstring(p.paths.svg.read_bytes())
    assert len(stacked.findall(f".//{SVG}image")) == len(p.read_layout()["pages"])


def test_preview_page_shows_the_artwork_pixel_for_pixel(textured):
    p = textured()
    switch(p)
    p.run("render_preview")
    dpi = render_preview.PREVIEW_DPI
    shown, art = np.asarray(Image.open(p.paths.page_png(1)).convert("RGB")), np.asarray(sheet(p, dpi))
    assert shown.shape[:2] == art.shape[:2]
    same = (shown == art[..., :3]).all(-1) & (art[..., 3] > 0)
    assert same.sum() > 0.6 * (art[..., 3] > 0).sum()           # the rest is line work, labels and their halo


def test_halo_is_outside_the_cut_line(patchwork):
    p, _ = patchwork
    layout = p.read_layout()
    prims = render_preview.page_primitives(p.read_unfold(), layout, 1)
    lines, texts = render_preview.halo_primitives(prims)
    polys = [shapely.Polygon(P) for _, _, P in faces_on(p, layout)]
    cuts = [q for q in prims if q["type"] == "line" and q["role"] == "cut"]
    rims = [q for q in lines if q["style"] == "cut"]
    assert len(rims) == len(cuts) > 0
    for q, cut in zip(rims, cuts):
        line = shapely.LineString([cut["a"], cut["b"]]).centroid
        if sum(line.distance(P) < 1e-6 for P in polys) == 1:      # not where two cut sides lie flush
            assert min(shapely.LineString([q["a"], q["b"]]).centroid.distance(P) for P in polys) > 0.17
    assert {t["role"] for t in texts} >= {"label_pair", "label_island"}


def test_labels_and_text_do_not_depend_on_artwork(textured):
    from pypdf import PdfReader
    p = textured(Image.new("RGB", (4, 4)))                       # black: the worst case for legibility
    off = both(p)
    words = [pg.extract_text() for pg in PdfReader(p.paths.pdf).pages]
    preview = p.paths.unfold_preview.read_bytes()
    switch(p, artwork_dpi=100)
    on = both(p)
    assert on["labels"] == off["labels"]
    assert [pg.extract_text() for pg in PdfReader(p.paths.pdf).pages] == words
    assert p.paths.unfold_preview.read_bytes() == preview, "the unfold preview stays line work"
    assert on["page_01.png"] != off["page_01.png"]


def test_off_equals_never_set(textured):
    p = textured()
    record = p.paths.work / "export.json"
    never = both(p)
    assert not record.exists()
    switch(p, artwork_dpi=120, artwork_bleed_mm=0.5)
    res = p.run("export_print")
    assert "work/export.json" in res["files"]
    assert json.loads(record.read_text(encoding="utf-8")) == {
        "version": 1, "layout_hash": common.file_hash(p.paths.layout),
        "artwork": {"mode": "texture", "dpi": 120, "bleed_mm": 0.5, "source_hash": artwork.source_hash(p.paths)}}
    p.run("render_preview")
    switch(p, on=False)
    assert both(p) == never
    assert not record.exists()


def test_rerun_is_deterministic(textured):
    p = textured()
    switch(p, artwork_dpi=150)
    first = both(p)
    for f in p.paths.work.glob("page_*.png"):
        f.unlink()
    assert both(p) == first


# --------------------------------------------------------------------------
# Cache, settings, errors
# --------------------------------------------------------------------------

def key_of(p) -> str:
    p.run("render_preview")
    with Image.open(p.paths.page_png(1)) as im:
        return im.info["unfold-key"]


def test_cache_follows_settings_and_image(textured):
    p = textured()
    off = key_of(p)
    switch(p)
    on = key_of(p)
    before = p.paths.page_png(1).read_bytes()
    assert on != off
    assert key_of(p) == on and p.paths.page_png(1).read_bytes() == before
    switch(p, artwork_bleed_mm=0.5)
    assert key_of(p) not in (on, off)
    switch(p, artwork_bleed_mm=1.0)
    assert key_of(p) == on
    old = artwork.source_hash(p.paths)
    Image.new("RGB", (4, 4), (255, 0, 0)).save(p.paths.input / "skin.png")
    assert artwork.source_hash(p.paths) != old
    assert key_of(p) != on
    assert p.paths.page_png(1).read_bytes() != before
    switch(p, on=False)
    assert key_of(p) == off


@pytest.mark.parametrize("reason", ["missing", "stale", "invalid"])
def test_no_uv(textured, reason):
    p = textured()
    plain = both(p)
    if reason == "missing":
        p.paths.uv_source.unlink()
    elif reason == "stale":
        edit_source(p, lambda d: d.update(mesh_hash="0" * 64))
    else:
        edit_source(p, lambda d: d["faces"][0].update(uv=[[0, 0]]))
    for fn in (artwork.check_source, artwork.source_hash):
        with pytest.raises(UnfoldError) as err:
            fn(p.paths)
        assert err.value.code == "NO_UV"
        assert err.value.details == {"seam_source": "auto", "reason": reason}
        assert "/edit-artwork" not in err.value.message, "it is off already"
        assert (f"/prep {p.name}" in err.value.message) == (reason != "missing")
    switch(p)
    with pytest.raises(UnfoldError) as err:
        p.run("export_print")
    assert err.value.code == "NO_UV"
    assert f"/edit-artwork {p.name} off" in err.value.message
    assert (f"/prep {p.name}" in err.value.message) == (reason != "missing")
    res = p.run("render_preview")
    assert [w["reason"] for w in res["warnings"] if w["code"] == "NO_UV"] == [reason]
    assert outputs(p) == plain, "line work only, and the export untouched"


def test_settings_defaults_and_limits(textured):
    assert artwork.settings_of({}) == ("none", 300, 1.0)
    assert artwork.settings_of({"settings": {"artwork": "texture", "artwork_dpi": 72}}) == ("texture", 72, 1.0)
    p = textured()
    for bad in ({"artwork_dpi": 71}, {"artwork_dpi": 601}, {"artwork_dpi": 300, "artwork_bleed_mm": 2.5}):
        switch(p, **bad)
        for script in ("render_preview", "export_print"):
            with pytest.raises(UnfoldError) as err:
                p.run(script)
            assert err.value.code == "BAD_SETTING"


def test_sheet_without_artwork(patchwork):
    p, _ = patchwork
    edit_source(p, lambda d: d.update(faces=[]))
    assert sheet(p) is None
    switch(p, artwork_dpi=72)
    p.run("render_preview")
    p.run("export_print")
    assert b"<image" not in p.paths.svg.read_bytes()
    assert export_print.artwork is artwork
