"""What mesh_prep hands on for printing besides UVs (contract sections 5, 5a, 5b, 5c).

paint.json (flat colours without UVs, vertex and face colours), wrap modes of OBJ files, colours after a
reduction and ``--bake``.
Expected values are worked out by hand. glTF: see test_gltf_materials.py.
"""
from __future__ import annotations

import json
import struct

import numpy as np
import pytest

import common
import mesh_prep
from test_decimate import grid, obj_text, patchwork

_n = iter(range(1, 1000))
TRI = "f 1 2 3\nf 1 3 4\n"
SQUARE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
RED, GREEN, BLUE, GREY = (1, 0, 0), (0, 1, 0), (0, 0, 1), (0.5, 0.5, 0.5)


class Prepped:
    def __init__(self, root, name):
        self.root, self.name, self.paths = root, name, common.get_paths(name)

    def run(self, **kw):
        self.res = mesh_prep.run(self.name, **kw)
        self.V, self.F = common.load_normalized(self.paths)
        self.paint, self.uv = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
                               for p in (self.paths.paint, self.paths.uv_source))
        self.warnings = {w["code"]: w for w in self.res["warnings"]}
        return self

    def colors(self) -> dict:
        """Position -> the different RGB values of the face corners there."""
        out: dict = {}
        for f in self.paint["faces"]:
            for v, c in zip(self.F[f["face"]], f.get("colors", [])):
                out.setdefault(tuple(self.V[v].round(9).tolist()), set()).add(tuple(round(x, 6) for x in c))
        return {k: sorted(v) for k, v in out.items()}


@pytest.fixture
def project(projects_root):
    """project("model.obj", text or bytes, {name below input/: text or bytes}) -> Prepped, not yet run."""
    def make(source, data, files=None):
        name = f"paint{next(_n)}"
        root = projects_root / name
        for rel, content in {source: data, **(files or {})}.items():
            path = root / "input" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode())
        (root / "state.json").write_text(json.dumps(common.default_state(name, f"input/{source}")), encoding="utf-8")
        return Prepped(root, name)
    return make


def png(color=(255, 0, 0), size=(4, 4)) -> bytes:
    import io

    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def verts(points, colors=None) -> str:
    return "".join("v " + " ".join(map(str, [*p, *(colors[i] if colors else ())])) + "\n" for i, p in enumerate(points))


def opaque(rgb):
    return [(*map(float, rgb), 1.0)]


# --------------------------------------------------------------------------
# Topic: textures - colours of OBJ, PLY and OFF files
# --------------------------------------------------------------------------

@pytest.mark.parametrize("scale", [1, 255])
def test_obj_vertex_colors(project, scale):
    rgb = [RED, GREEN, BLUE, (0.2, 0.4, 0.6)]
    p = project("m.obj", verts(SQUARE, [[c * scale for c in col] for col in rgb]) + TRI).run()
    assert p.uv is None and p.paint["source_file"] == "input/m.obj"
    assert p.paint["materials"] == [{"name": "default", "image": None, "base_color": None}]
    assert p.paint["mesh_hash"] == common.file_hash(p.paths.normalized) == p.res["summary"]["mesh_hash"]
    assert p.colors() == {tuple(map(float, xyz)): opaque(c) for xyz, c in zip(SQUARE, rgb)}


@pytest.mark.parametrize("tail", ["1.0", "0.5 0.5", "a b c", "nan 0 0", "1 1 1"])
def test_obj_numbers_that_are_no_colors(project, tail):
    """w, a stray word, or white everywhere."""
    p = project("m.obj", "".join(f"v {x} {y} {z} {tail}\n" for x, y, z in SQUARE) + TRI).run()
    assert p.paint is None and p.res["summary"]["faces"] == 2


def test_obj_partly_colored(project):
    """A face needs a colour at each corner; the range 0-255 is decided by the whole file."""
    text = verts([*SQUARE[:3]], [(0, 0, 1), (1, 0, 0), (0, 255, 0)]) + verts([(0, 1, 0)]) + TRI
    p = project("m.obj", text).run()
    assert len(p.paint["faces"]) == 1
    assert p.colors()[(1.0, 0.0, 0.0)] == [(round(1 / 255, 6), 0.0, 0.0, 1.0)]


def test_image_hides_vertex_colors(project):
    """Outside glTF: only the face of the material without a (found) image is listed."""
    points = [(x + dx, y, z) for dx in (0, 2, 4) for x, y, z in SQUARE[:3]]
    text = "mtllib m.mtl\n" + verts(points, [GREY] * 9) + "vt 0 0\nvt 1 0\nvt 1 1\n" + "".join(
        f"usemtl {m}\nf " + " ".join(f"{3 * k + i}/{i}" for i in (1, 2, 3)) + "\n" for k, m in enumerate(("tex", "gone", "flat")))
    mtl = "newmtl tex\nmap_Kd t.png\nnewmtl gone\nmap_Kd lost.png\nnewmtl flat\nKd 0 1 0\n"
    p = project("m.obj", text, {"m.mtl": mtl, "t.png": png()}).run()
    names = [p.paint["materials"][f["material"]]["name"] for f in p.paint["faces"]]
    assert sorted(names) == ["flat", "gone"] and all("uv" in f and "colors" in f for f in p.paint["faces"])
    assert len(p.uv["faces"]) == 3 and p.paint["materials"] == p.uv["materials"]


PLY_HEAD = "ply\nformat {fmt} 1.0\nelement vertex {nv}\nproperty float x\nproperty float y\nproperty float z\n{vert}" \
           "element face {nf}\nproperty list uchar int vertex_indices\n{face}end_header\n"
UCHAR = "property uchar red\nproperty uchar green\nproperty uchar blue\n"


def test_ply_vertex_colors(project):
    head = PLY_HEAD.format(fmt="ascii", nv=4, nf=1, vert=UCHAR, face="")
    rows = [(255, 0, 0), (0, 51, 0), (0, 0, 1), (102, 102, 102)]
    text = head + "".join(f"{x} {y} {z} {r} {g} {b}\n" for (x, y, z), (r, g, b) in zip(SQUARE, rows)) + "4 0 1 2 3\n"
    p = project("m.ply", text).run()
    assert p.colors() == {tuple(map(float, xyz)): [(*(round(c / 255, 6) for c in rgb), 1.0)] for xyz, rgb in zip(SQUARE, rows)}


def test_ply_float_colors_are_not_rounded(project):
    head = PLY_HEAD.format(fmt="ascii", nv=3, nf=1, vert=UCHAR.replace("uchar", "float"), face="")
    p = project("m.ply", head + "0 0 0 .1234 0 0\n1 0 0 .1234 0 0\n0 1 0 .1234 0 0\n3 0 1 2\n").run()
    assert p.colors()[(0.0, 0.0, 0.0)] == [(0.1234, 0.0, 0.0, 1.0)]


def two_level_polygons():
    """A quad, a triangle and a second quad side by side, so that triangulating changes their order."""
    points = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (3, 0, 0), (3, 1, 0), (2, 1, 0), (5, 0, 0), (6, 0, 0), (5, 1, 0)]
    return points, [(0, 1, 2, 3), (8, 9, 10), (4, 5, 6, 7)], [RED, GREEN, BLUE]


def check_polygons(p, skip=()):
    points, polys, colors = two_level_polygons()
    used = [k for k in range(3) if k not in skip]
    assert len(p.F) == len(p.paint["faces"]) == sum(len(polys[k]) - 2 for k in used)
    assert p.colors() == {tuple(map(float, points[v])): opaque(colors[k]) for k in used for v in polys[k]}


def test_ply_face_colors(project):
    points, polys, colors = two_level_polygons()
    text = PLY_HEAD.format(fmt="ascii", nv=len(points), nf=3, vert="", face=UCHAR) + "".join("%g %g %g\n" % v for v in points)
    text += "".join(" ".join(map(str, [len(f), *f, *(255 * x for x in c)])) + "\n" for f, c in zip(polys, colors))
    check_polygons(project("m.ply", text).run())


def test_ply_face_colors_binary(project):
    """Quads only: trimesh cannot read binary files that mix polygons of different sizes."""
    points, polys, colors = two_level_polygons()
    head = PLY_HEAD.format(fmt="binary_little_endian", nv=len(points), nf=2, vert="", face=UCHAR)
    data = b"".join(struct.pack("<3f", *v) for v in points)
    data += b"".join(struct.pack("<B4i3B", 4, *polys[k], *(255 * x for x in colors[k])) for k in (0, 2))
    check_polygons(project("m.ply", head.encode() + data).run(), skip=(1,))


@pytest.mark.parametrize("scale, tail", [(255, ""), (1.0, ""), (255, " 255")])
def test_off_face_colors(project, scale, tail):
    points, polys, colors = two_level_polygons()
    text = f"OFF # comment\n{len(points)} 3 0\n" + "".join("%g %g %g\n" % v for v in points)
    text += "".join(f"{len(f)} {' '.join(map(str, f))}  {' '.join(str(x * scale) for x in c)}{tail}\n" for f, c in zip(polys, colors))
    check_polygons(project("m.off", text).run())


def test_off_vertex_colors(project):
    rows = "0 0 0 255 0 0 255\n1 0 0 0 255 0 255\n1 1 0 0 0 255 51\n0 1 0 0 0 0 255\n"
    p = project("m.off", "COFF\n4 1 0\n" + rows + "4 0 1 2 3\n").run()
    assert p.colors() == {(0.0, 0.0, 0.0): opaque(RED), (1.0, 0.0, 0.0): opaque(GREEN),
                          (1.0, 1.0, 0.0): [(0.0, 0.0, 1.0, 0.2)], (0.0, 1.0, 0.0): opaque((0, 0, 0))}


def test_plain_ply_and_off_have_no_colors(project):
    head = PLY_HEAD.format(fmt="ascii", nv=3, nf=1, vert="", face="")
    assert project("m.ply", head + "0 0 0\n1 0 0\n0 1 0\n3 0 1 2\n").run().paint is None
    assert project("m.off", "OFF\n3 1 0\n0 0 0\n1 0 0\n0 1 0\n3 0 1 2\n").run().paint is None


# --------------------------------------------------------------------------
# Topic: textures - colours through the cleaning, stale files, flat colours, wrap
# --------------------------------------------------------------------------

def test_colors_through_cleaning(project):
    """A closed box with one face inside out, split vertices, a degenerate face and a T-junction on an edge."""
    import sample_meshes
    V, F = sample_meshes.cube()
    F = [list(t) for t in F.tolist()]
    F[2] = F[2][::-1]                                        # flipped by the cleaning
    a, b, c = F.pop(3)                                       # 4 6 7: cut in two at the middle of edge 4-6
    V = [*V.tolist(), [0.5, 0.5, 1.0]]
    F += [[a, 8, c], [8, b, c], [0, 0, 1]]
    soup = [V[i] for t in F for i in t]                      # colour = position, so every corner can be checked
    text = verts(soup, soup) + "".join(f"f {3 * k + 1} {3 * k + 2} {3 * k + 3}\n" for k in range(len(F)))
    p = project("m.obj", text).run()
    fixes = p.res["summary"]["fixes"]
    assert fixes["normals_flipped"] >= 1 and fixes["degenerate_faces_removed"] == 1 and fixes["t_junctions_split"] == 1
    assert p.res["summary"]["watertight"] and len(p.paint["faces"]) == len(p.F) == 14
    assert p.colors() == {tuple(v): opaque(v) for v in V}


def test_cleaning_is_the_same_with_and_without_colors():
    V, F, UV, MAT = patchwork(8, 4)
    V = np.concatenate([V[F].reshape(-1, 3)])
    F = np.arange(len(V)).reshape(-1, 3)
    COL = np.random.default_rng(1).random((len(F), 3, 4))
    for uv in (UV, None):
        a, b = mesh_prep._clean(V, F, uv, MAT, 1e-5), mesh_prep._clean(V, F, uv, MAT, 1e-5, COL=COL)
        assert np.array_equal(a.V, b.V) and np.array_equal(a.F, b.F) and np.array_equal(a.MAT, b.MAT) and a.fixes == b.fixes
        assert b.COL.shape == (len(b.F), 3, 4) and (np.array_equal(a.UV, b.UV) if uv is not None else b.UV is None)


def test_flat_colour_without_uvs_and_stale_files(project):
    text = "mtllib m.mtl\n" + verts(SQUARE) + "usemtl red\nf 1 2 3\nusemtl none\nf 1 3 4\n"
    p = project("m.obj", text, {"m.mtl": "newmtl red\nKd 0.8 0.1 0\nd 0.5\nnewmtl none\n"}).run()
    assert p.uv is None and p.paint["faces"] == [{"face": 0, "material": 0}]
    assert p.paint["materials"][0] == {"name": "red", "image": None, "base_color": [0.8, 0.1, 0.0, 0.5]}
    before = p.paths.paint.read_bytes()
    assert p.run().paths.paint.read_bytes() == before        # deterministic
    p.paths.baked.write_bytes(b"old")
    (p.root / "input" / "m.mtl").write_text("newmtl red\n", encoding="utf-8")
    assert p.run().paint is None and not p.paths.baked.exists()
    assert not any("paint" in f or "baked" in f for f in p.res["files"])


@pytest.mark.parametrize("options, wrap", [("", None), ("-clamp off ", None), ("-clamp on ", ["clamp", "clamp"]),
                                           ("-s 2 2 1 -CLAMP on -bm 1 ", ["clamp", "clamp"])])
def test_obj_clamp(project, options, wrap):
    text = "mtllib m.mtl\n" + verts(SQUARE) + "vt 0 0\nvt 1 0\nvt 1 1\nusemtl a\nf 1/1 2/2 3/3\n"
    p = project("m.obj", text, {"m.mtl": f"newmtl a\nmap_Kd {options}my tex.png\n", "my tex.png": png()}).run()
    entry = p.uv["materials"][0]
    assert entry["image"] == "input/my tex.png" and entry.get("wrap") == wrap and ("wrap" in entry) == (wrap is not None)


# --------------------------------------------------------------------------
# Topic: textures - colours after a reduction
# --------------------------------------------------------------------------

def test_colors_follow_the_reduced_surface(project):
    """Colour = position on a flat sheet, so each corner of the result must have the colour of its place."""
    V, F = grid(16, 16, lambda x, y: 0.05 * np.sin(9 * x) * y)
    text = verts(V.tolist(), np.column_stack([V[:, :2], 0 * V[:, 0] + 0.25]).tolist()) + "".join("f %d %d %d\n" % tuple(t + 1) for t in F)
    p = project("m.obj", text).run(decimate=60)
    assert len(p.F) <= 60 and len(p.paint["faces"]) == len(p.F) == p.warnings["COLORS_COARSE"]["faces"]
    for (x, y, _), colors in p.colors().items():
        for c in colors:
            assert c == pytest.approx((x, y, 0.25, 1.0), abs=0.02)


def test_hard_colour_edges_stay_hard(project):
    """Two materials with a colour each, meeting on a line: no corner may take the colour of the other side."""
    V, F = grid(12, 12)
    left = V[F].mean(axis=1)[:, 0] < 0.5
    text = ""
    for k, t in enumerate(F.tolist()):
        text += verts([V[i].tolist() for i in t], [RED if left[k] else BLUE] * 3)
    text += "".join(f"usemtl {'l' if left[k] else 'r'}\nf {3 * k + 1} {3 * k + 2} {3 * k + 3}\n" for k in range(len(F)))
    p = project("m.obj", text).run(decimate=20)
    assert len(p.F) <= 20 and len(p.paint["faces"]) == len(p.F)
    for f in p.paint["faces"]:
        want = RED if p.V[p.F[f["face"]]].mean(axis=0)[0] < 0.5 else BLUE
        assert np.allclose(f["colors"], [opaque(want)[0]] * 3, atol=1e-6)


def test_coarse_colors_warn_only_when_there_are_some(project):
    V, F = grid(8, 8)
    faces = "".join("f %d %d %d\n" % tuple(t + 1) for t in F)
    assert "COLORS_COARSE" not in project("m.obj", verts(V.tolist()) + faces).run(decimate=40).warnings
    p = project("m.obj", verts(V.tolist(), V.tolist()) + faces)
    assert "COLORS_COARSE" not in p.run().warnings and "COLORS_COARSE" not in p.run(decimate=5000).warnings
    p = project("m.obj", verts(V.tolist(), [GREY] * len(V)) + faces).run(decimate=40)
    assert "COLORS_COARSE" not in p.warnings and {c for v in p.colors().values() for c in v} == set(opaque(GREY))
    # one colour on some of the faces: the shape of the coloured part gets coarser
    text = "".join(verts([v], [GREY] if k < len(V) // 2 else None) for k, v in enumerate(V.tolist()))
    assert "COLORS_COARSE" in project("m.obj", text + faces).run(decimate=40).warnings


def test_drop_uv_drops_colors_too(project):
    V, F = grid(8, 8)
    text = verts(V.tolist(), V.tolist()) + "".join("f %d %d %d\n" % tuple(t + 1) for t in F)
    p = project("m.obj", text).run(decimate=40, drop_uv=True)
    assert p.paint is None and "vertex colours" in p.warnings["UV_DROPPED"]["message"]


# --------------------------------------------------------------------------
# Topic: bake
# --------------------------------------------------------------------------

@pytest.fixture
def patched(project):
    """The cylinder whose lower half has a UV chart per face, so its UVs block a reduction."""
    def make(mtl="newmtl mat0\nmap_Kd t.png\nnewmtl mat1\nmap_Kd u.png\n"):
        return project("m.obj", "mtllib m.mtl\n" + obj_text(*patchwork()),
                       {"m.mtl": mtl, "t.png": png((200, 40, 40)), "u.png": png((40, 40, 200))})
    return make


def test_bake(patched):
    from PIL import Image
    p = patched().run(decimate=100, bake=True)
    d = p.res["summary"]["decimation"]
    assert len(p.F) == d["faces_after"] <= 100 and d["baked"] is True and d["released_uv_faces"] == 0
    assert not set(p.warnings) & {"DECIMATE_LIMITED", "UV_DROPPED", "UV_RELEASED"}
    w = p.warnings["TEXTURE_BAKED"]
    image = Image.open(p.paths.baked)
    assert w["faces"] == len(p.F) and w["size"] == list(image.size)
    assert p.uv is None and p.paint["baked"] is True and [f["face"] for f in p.paint["faces"]] == list(range(len(p.F)))
    assert p.paint["materials"] == [{"name": "baked", "image": "work/baked.png", "base_color": None}]
    assert {"work/paint.json", "work/baked.png"} <= set(p.res["files"])
    # the lower half is red, the upper half blue: look up the middle of faces that lie well inside one half
    pixels, seen = np.asarray(image.convert("RGB")), set()
    for f in p.paint["faces"]:
        z, (u, v) = p.V[p.F[f["face"]]][:, 2], np.mean(f["uv"], axis=0)
        if z.max() <= 0.9 or z.min() >= 1.1:
            seen.add(z.max() <= 0.9)
            got = pixels[int((1 - v) * image.height), int(u * image.width)]
            assert np.abs(got.astype(int) - ((200, 40, 40) if z.max() <= 0.9 else (40, 40, 200))).max() <= 2
    assert seen == {True, False}
    files = [q.read_bytes() for q in (p.paths.normalized, p.paths.paint, p.paths.baked)]
    p.run(decimate=100, bake=True)
    assert files == [q.read_bytes() for q in (p.paths.normalized, p.paths.paint, p.paths.baked)]
    p.run()                                                  # back to the source: nothing of the bake is left
    assert not p.paths.baked.exists() and p.paint is None and len(p.uv["faces"]) == len(p.F)


def test_bake_only_when_needed(patched):
    p = patched().run(decimate=450, bake=True)
    assert p.res["summary"]["decimation"]["baked"] is False and not p.paths.baked.exists()
    assert p.uv is not None and "TEXTURE_BAKED" not in p.warnings and len(p.F) <= 450


def test_bake_is_suggested_first(patched):
    p = patched().run(decimate=100, up="z")
    text = p.warnings["DECIMATE_LIMITED"]["message"]
    bake, drop = (f"/prep {p.name} --decimate 100 {flag} --up z." for flag in ("--bake", "--drop-uv"))
    assert 0 < text.index(bake) < text.index(drop)


def badge(uv=False) -> str:
    """A fine sheet, red with a blue square in the middle, that needs only a few faces."""
    V, F = grid(16, 16)
    mid = V[F].mean(axis=1)[:, :2]
    inside = (np.abs(mid - 0.5) < 0.25).all(axis=1)
    text = "".join(verts([V[i].tolist() for i in t], [BLUE if inside[k] else RED] * 3) for k, t in enumerate(F))
    if uv:
        text += "".join(f"vt {V[i][0]} {V[i][1]}\n" for t in F for i in t)
    return text + "".join("f " + " ".join(f"{3 * k + i}/{3 * k + i}" if uv else str(3 * k + i) for i in (1, 2, 3)) + "\n"
                          for k in range(len(F)))


@pytest.mark.parametrize("uv", [False, True])
def test_bake_keeps_vertex_colors(project, uv):
    """The target is reached either way, but only the bake still shows the square."""
    from PIL import Image
    p = project("m.obj", badge(uv)).run(decimate=8, up="z")
    assert f"/prep {p.name} --decimate 8 --bake --up z." in p.warnings["COLORS_COARSE"]["message"]
    plain = p.paths.normalized.read_bytes()
    assert p.res["summary"]["decimation"]["baked"] is False and len(p.F) <= 8
    p.run(decimate=8, up="z", bake=True)
    assert p.paths.normalized.read_bytes() == plain          # the normally reduced mesh
    d = p.res["summary"]["decimation"]
    assert d["baked"] is True and d["released_uv_faces"] == 0 and p.uv is None and p.paint["baked"] is True
    assert "TEXTURE_BAKED" in p.warnings and not set(p.warnings) & {"COLORS_COARSE", "UV_RELEASED", "UV_DROPPED", "DECIMATE_LIMITED"}
    image = Image.open(p.paths.baked).convert("RGB")
    seen = set()
    for f in p.paint["faces"]:
        for bary in np.random.default_rng(f["face"]).dirichlet([1, 1, 1], 60):
            x, y, _ = bary @ p.V[p.F[f["face"]]]
            u, v = bary @ np.array(f["uv"])
            off = max(abs(x - 0.5), abs(y - 0.5))
            if abs(off - 0.25) > 0.03:
                want = BLUE if off < 0.25 else RED
                seen.add(want)
                got = image.getpixel((int(u * image.width), int((1 - v) * image.height)))
                assert np.abs(np.array(got) - 255 * np.array(want)).max() <= 3, (x, y)
    assert seen == {RED, BLUE}


@pytest.mark.parametrize("source, named", [("uv", True), ("material", True), ("parts", False), ("auto", False)])
def test_bake_names_the_way_to_unfold(project, source, named):
    p = project("m.obj", badge())
    state = json.loads(p.paths.state.read_text(encoding="utf-8"))
    state["settings"]["seam_source"] = source
    p.paths.state.write_text(json.dumps(state), encoding="utf-8")
    text = p.run(decimate=8, bake=True).warnings["TEXTURE_BAKED"]["message"]
    assert (f"/unfold {p.name} --seams auto" in text) == named


@pytest.mark.parametrize("bake", [False, True])
def test_nothing_to_bake(project, bake):
    """UVs, but neither image nor colour: --bake is a normal reduction and is not suggested."""
    V, F, UV, _ = patchwork()
    p = project("m.obj", "mtllib m.mtl\nusemtl a\n" + obj_text(V, F, UV), {"m.mtl": "newmtl a\n"})
    # stop the reduction early whatever the UVs of a flat material allow
    from unittest import mock

    import decimate
    real = decimate.decimate

    def limited(V, F, UV, MAT, target, *a, **kw):
        if UV is None:
            return real(V, F, UV, MAT, target, *a, **kw)
        out = real(V, F, UV, MAT, 300, *a, **kw)
        out[4]["limited"] = True
        return out
    with mock.patch.object(decimate, "decimate", limited):
        p.run(decimate=100, bake=bake)
    text = p.warnings["DECIMATE_LIMITED"]["message"]
    assert "--drop-uv" in text and "--bake" not in text and p.res["summary"]["decimation"]["baked"] is False


def test_bake_bad_usage(patched, capsys):
    for extra in ([], ["--decimate", "100", "--decimator", "blender"], ["--decimate", "100", "--drop-uv"]):
        with pytest.raises(SystemExit) as err:
            mesh_prep.main(["x", "--bake", *extra])
        assert err.value.code == 2
    assert capsys.readouterr().out == ""
    p = patched()
    state = p.paths.state.read_bytes()
    for kw in ({}, {"decimate": 100, "decimator": "blender"}, {"decimate": 100, "blender": "/x"}, {"decimate": 100, "drop_uv": True}):
        with pytest.raises(common.UnfoldError) as err:
            p.run(bake=True, **kw)
        assert err.value.code == "BAD_DECIMATE"
    assert p.paths.state.read_bytes() == state and not p.paths.normalized.exists()
