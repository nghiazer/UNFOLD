"""What mesh_prep takes from glTF materials (contract section 5, uv_source.json).

The files are written by hand here, byte by byte, and the expected UVs are worked out by hand
(see the comments), not with the code under test.  File UVs have v pointing down from the top
left; uv_source.json has v pointing up from the bottom left, so v_out = 1 - v_file.
"""
from __future__ import annotations

import json
import math
import struct

import numpy as np
import pytest

import common

QUAD = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]          # corners A B C D
UV0 = [(0.1, 0.2), (0.5, 0.2), (0.5, 0.6), (0.1, 0.6)]
UV1 = [(0.0, 0.0), (0.25, 0.0), (0.25, 0.75), (0.0, 0.75)]
PLAIN0 = [(0.1, 0.8), (0.5, 0.8), (0.5, 0.4), (0.1, 0.4)]    # UV0 with v_out = 1 - v
PLAIN1 = [(0.0, 1.0), (0.25, 1.0), (0.25, 0.25), (0.0, 0.25)]
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
                    "53de0000000c4944415408d763f8cfc000000301010018dd8db00000000049454e44ae426082")


class Doc:
    """Minimal glTF writer."""

    def __init__(self):
        self.bin = b""
        self.json = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
                     "materials": [], "accessors": [], "bufferViews": [],
                     "images": [{"uri": "tex.png"}], "textures": [{"source": 0}]}

    def accessor(self, rows, fmt="f", **extra) -> int:
        rows = [tuple(r) for r in rows]
        self.bin += b"\0" * (-len(self.bin) % 4)
        data = b"".join(struct.pack("<" + fmt * len(r), *r) for r in rows)
        self.json["bufferViews"].append({"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)})
        self.bin += data
        self.json["accessors"].append({
            "bufferView": len(self.json["bufferViews"]) - 1, "count": len(rows),
            "componentType": {"f": 5126, "B": 5121, "H": 5123, "I": 5125}[fmt],
            "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[len(rows[0])], **extra})
        return len(self.json["accessors"]) - 1

    def material(self, name, *, tex=True, color=None, **extra) -> int:
        """``tex``: True, or the extra fields of the baseColorTexture; False = no texture."""
        pbr = {}
        if tex is not False:
            pbr["baseColorTexture"] = {"index": 0, **(tex if isinstance(tex, dict) else {})}
        if color is not None:
            pbr["baseColorFactor"] = color
        self.json["materials"].append({"name": name, "pbrMetallicRoughness": pbr, **extra})
        return len(self.json["materials"]) - 1

    def quad(self, material, sets, dx=0.0, colors=None) -> dict:
        """A primitive; ``sets``: {set number: accessor index or UV rows}; ``colors``: accessor of COLOR_0."""
        attributes = {"POSITION": self.accessor([(x + dx, y, z) for x, y, z in QUAD])}
        for n, uv in sets.items():
            attributes[f"TEXCOORD_{n}"] = uv if isinstance(uv, int) else self.accessor(uv)
        if colors is not None:
            attributes["COLOR_0"] = colors
        return {"attributes": attributes, "indices": self.accessor([(i,) for i in (0, 1, 2, 0, 2, 3)], "I"),
                "material": material}

    def mesh(self, *primitives, nodes=({},)):
        self.json["meshes"].append({"primitives": list(primitives)})
        for node in nodes:
            self.json["nodes"].append({"mesh": len(self.json["meshes"]) - 1, **node})
            self.json["scenes"][0]["nodes"].append(len(self.json["nodes"]) - 1)

    def write(self, folder, ext):
        doc = json.loads(json.dumps(self.json))
        if ext == "gltf":
            (folder / "tex.png").write_bytes(PNG)
            (folder / "model.bin").write_bytes(self.bin)
            doc["buffers"] = [{"uri": "model.bin", "byteLength": len(self.bin)}]
            (folder / "model.gltf").write_text(json.dumps(doc), encoding="utf-8")
            return folder / "model.gltf"
        data = self.bin + b"\0" * (-len(self.bin) % 4)
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(PNG)})
        doc["images"] = [{"bufferView": len(doc["bufferViews"]) - 1, "mimeType": "image/png"}]
        data += PNG + b"\0" * (-len(PNG) % 4)
        doc["buffers"] = [{"byteLength": len(data)}]
        text = json.dumps(doc).encode()
        text += b" " * (-len(text) % 4)
        (folder / "model.glb").write_bytes(
            struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(data)) + struct.pack("<II", len(text), 0x4E4F534A)
            + text + struct.pack("<II", len(data), 0x004E4942) + data)
        return folder / "model.glb"


_n = iter(range(1, 1000))


@pytest.fixture(params=["gltf", "glb"])
def prep(request, projects_root, tmp_path):
    """prep(doc) -> (result, uv_source or None, lookup(x, y) -> [(material name, uv)])."""
    def run(doc: Doc):
        name = f"gltfmat{next(_n)}"
        root = projects_root / name
        for sub in ("input", "work", "output"):
            (root / sub).mkdir(parents=True)
        src = doc.write(root / "input", request.param)
        (root / "state.json").write_text(json.dumps(common.default_state(name, f"input/{src.name}")), encoding="utf-8")
        import mesh_prep
        res = mesh_prep.run(name, up="z")                    # keep the file's axes
        paths = common.get_paths(name)
        V, F = common.load_normalized(paths)
        data = json.loads(paths.uv_source.read_text(encoding="utf-8")) if paths.uv_source.exists() else None

        def at(x, y):
            out = {(data["materials"][f["material"]]["name"], tuple(f["uv"][i]))
                   for f in data["faces"] for i, v in enumerate(F[f["face"]]) if np.allclose(V[v][:2], (x, y))}
            return sorted(out)
        return res, data, at
    return run


def check(at, expected, name="m", dx=0.0, places=6):
    for (x, y, _), uv in zip(QUAD, expected):
        got = [u for m, u in at(x + dx, y) if m == name]
        assert got, (x, y)
        for u in got:
            assert u == pytest.approx(uv, abs=10 ** -places)


def transform(**kw) -> dict:
    return {"extensions": {"KHR_texture_transform": kw}}


QUARTER_TURN = math.pi / 2          # with v down: (u, v) -> (v, -u)


@pytest.mark.parametrize("tex, expected", [
    ({}, PLAIN0),
    # (u + 0.5, v + 0.25)
    (transform(offset=[0.5, 0.25]), [(0.6, 0.55), (1.0, 0.55), (1.0, 0.15), (0.6, 0.15)]),
    # (2u, v / 2)
    (transform(scale=[2, 0.5]), [(0.2, 0.9), (1.0, 0.9), (1.0, 0.7), (0.2, 0.7)]),
    # (v, -u)
    (transform(rotation=QUARTER_TURN), [(0.2, 1.1), (0.2, 1.5), (0.6, 1.5), (0.6, 1.1)]),
    # scale, then turn, then move: (v / 2 + 0.5, -2u + 0.25)
    (transform(offset=[0.5, 0.25], rotation=QUARTER_TURN, scale=[2, 0.5]),
     [(0.6, 0.95), (0.6, 1.75), (0.8, 1.75), (0.8, 0.95)]),
    # 30 degrees: A = (0.1 * 0.8660254 + 0.2 * 0.5, -0.1 * 0.5 + 0.2 * 0.8660254) = (0.1866025, 0.1232051)
    #             C = (0.5 * 0.8660254 + 0.6 * 0.5, -0.5 * 0.5 + 0.6 * 0.8660254) = (0.7330127, 0.2696152)
    #             B = (0.5330127, -0.0767949), D = (0.3866025, 0.4696152)
    (transform(rotation=math.pi / 6),
     [(0.1866025, 0.8767949), (0.5330127, 1.0767949), (0.7330127, 0.7303848), (0.3866025, 0.5303848)]),
    ({"texCoord": 1}, PLAIN1),
    # the extension's own texCoord wins, both ways
    ({"texCoord": 0, **transform(texCoord=1)}, PLAIN1),
    ({"texCoord": 1, **transform(texCoord=0, offset=[0, 0])}, PLAIN0),
    # set 1 and a transform: (u + 0.5, v)
    ({"texCoord": 1, **transform(offset=[0.5, 0])}, [(0.5, 1.0), (0.75, 1.0), (0.75, 0.25), (0.5, 0.25)]),
])
def test_uv_of_base_texture(prep, tex, expected):
    d = Doc()
    d.mesh(d.quad(d.material("m", tex=tex), {0: UV0, 1: UV1}))
    res, data, at = prep(d)
    assert len(data["faces"]) == 2 and "UV_SET_MISSING" not in {w["code"] for w in res["warnings"]}
    check(at, expected)


def test_worked_example_of_the_specification(prep):
    """KHR_texture_transform README: "utilizes only the lower left quadrant of the source image,
    rotated clockwise 90 degrees"."""
    d = Doc()
    d.mesh(d.quad(d.material("m", tex=transform(offset=[0, 1], rotation=1.57079632679, scale=[0.5, 0.5])),
                  {0: [(0, 0), (1, 0), (1, 1), (0, 1)]}))
    _, data, at = prep(d)
    uv = np.array([f["uv"] for f in data["faces"]]).reshape(-1, 2)
    assert np.allclose([uv.min(axis=0), uv.max(axis=0)], [[0, 0], [0.5, 0.5]], atol=1e-9)
    # the image turns clockwise: what was its lower left corner is now at the top left (file UV 0, 0)
    check(at, [(0.0, 0.0), (0.0, 0.5), (0.5, 0.5), (0.5, 0.0)])


def test_integer_uvs(prep):
    """Normalised 16-bit UVs are fractions of 65535."""
    d = Doc()
    rows = [(0, 13107), (65535, 13107), (65535, 52428), (0, 52428)]          # 13107 / 65535 = 0.2
    d.mesh(d.quad(d.material("m"), {0: d.accessor(rows, "H", normalized=True)}))
    check(prep(d)[2], [(0, 0.8), (1, 0.8), (1, 0.2), (0, 0.2)])


def test_missing_uv_set(prep):
    d = Doc()
    gone, fine = d.material("gone", tex={"texCoord": 2}), d.material("fine")
    d.mesh(d.quad(gone, {0: UV0}), d.quad(fine, {0: UV0}, dx=2))
    d.mesh(d.quad(gone, {0: UV0}, dx=4))
    res, data, at = prep(d)
    w = [w for w in res["warnings"] if w["code"] == "UV_SET_MISSING"]
    assert len(w) == 1 and w[0]["material"] == "gone" and w[0]["texcoord"] == 2
    assert res["summary"]["faces"] == 6 and len(data["faces"]) == 2 and at(0, 0) == []
    check(at, PLAIN0, "fine", dx=2)


def test_missing_uv_set_everywhere(prep):
    d = Doc()
    d.mesh(d.quad(d.material("m", tex=transform(texCoord=1)), {0: UV0}))
    res, data, _ = prep(d)
    assert data is None and [w["texcoord"] for w in res["warnings"] if w["code"] == "UV_SET_MISSING"] == [1]
    assert not res["summary"]["has_uv"]


def test_untextured_material_does_not_warn(prep):
    d = Doc()
    d.mesh(d.quad(d.material("flat", tex=False, color=[1, 0, 0, 1]), {}), d.quad(d.material("m"), {0: UV0}, dx=2))
    res, data, _ = prep(d)
    assert "UV_SET_MISSING" not in {w["code"] for w in res["warnings"]} and len(data["faces"]) == 2


def test_alpha_and_colour(prep):
    """Colours are the file's numbers, not rounded to 8 bits; alpha fields always present."""
    color = [0.1, 0.2, 0.3, 0.4]
    d = Doc()
    d.mesh(d.quad(d.material("none", color=color), {0: UV0}),
           d.quad(d.material("opaque", alphaMode="OPAQUE", color=[1, 1, 1, 1]), {0: UV0}, dx=2),
           d.quad(d.material("mask", alphaMode="MASK"), {0: UV0}, dx=4),
           d.quad(d.material("mask2", alphaMode="MASK", alphaCutoff=0.25, tex=False, color=color), {0: UV0}, dx=6),
           d.quad(d.material("blend", alphaMode="BLEND"), {0: UV0}, dx=8))
    _, data, _ = prep(d)
    got = {m["name"]: (m["alpha_mode"], m["alpha_cutoff"], m["base_color"], m["image"] is not None)
           for m in data["materials"]}
    assert got == {"none": ("OPAQUE", 0.5, color, True), "opaque": ("OPAQUE", 0.5, [1, 1, 1, 1], True),
                   "mask": ("MASK", 0.5, None, True), "mask2": ("MASK", 0.25, color, False),
                   "blend": ("BLEND", 0.5, None, True)}


def test_primitives_keep_their_own_material(prep):
    """Same mesh, same buffers, three materials that read the UVs differently."""
    d = Doc()
    a = d.quad(d.material("a"), {0: UV0, 1: UV1})
    b = d.quad(d.material("b", tex={"texCoord": 1}, alphaMode="BLEND"), {0: UV0, 1: UV1}, dx=2)
    c = d.quad(d.material("c", tex=transform(offset=[0.5, 0.25])), {0: UV0, 1: UV1}, dx=4)
    line = {"attributes": {"POSITION": d.accessor(QUAD)}, "mode": 1}         # no geometry of its own
    d.mesh(line, a, b, c)
    _, data, at = prep(d)
    check(at, PLAIN0, "a")
    check(at, PLAIN1, "b", dx=2)
    check(at, [(0.6, 0.55), (1.0, 0.55), (1.0, 0.15), (0.6, 0.15)], "c", dx=4)
    assert {m["name"]: m["alpha_mode"] for m in data["materials"]} == {"a": "OPAQUE", "b": "BLEND", "c": "OPAQUE"}


def test_mesh_used_by_two_nodes_and_shared_material(prep):
    """One mesh in two nodes (one mirrored), and one material whose UV set only one mesh has."""
    d = Doc()
    m = d.material("m", tex={"texCoord": 1})
    d.mesh(d.quad(m, {0: UV0, 1: UV1}), nodes=({}, {"translation": [9, 0, 0], "scale": [-1, 1, 1]}))
    d.mesh(d.quad(m, {0: UV0}, dx=4))
    res, data, at = prep(d)
    assert res["summary"]["faces"] == 6 and len(data["faces"]) == 4
    check(at, PLAIN1)
    for (x, y, _), uv in zip(QUAD, PLAIN1):                  # mirrored copy: x -> 9 - x, same UV per corner
        assert [u for _, u in at(9 - x, y)] == [pytest.approx(uv)]
    assert [w["texcoord"] for w in res["warnings"] if w["code"] == "UV_SET_MISSING"] == [1]


def test_obj_has_no_gltf_fields(new_project, tmp_path):
    src = tmp_path / "m.obj"
    src.write_text("v 0 0 0\nv 1 0 0\nv 0 1 1\nvt 0 0\nvt 1 0\nvt 0 1\nusemtl a\nf 1/1 2/2 3/3\n", encoding="utf-8")
    p = new_project(f"gltfmat{next(_n)}", src, 40.0)
    p.run("mesh_prep")
    data = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    assert [sorted(m) for m in data["materials"]] == [["base_color", "image", "name"]]


# --------------------------------------------------------------------------
# Files next to a .gltf: missing images, percent-encoded names
# --------------------------------------------------------------------------

@pytest.fixture
def prep_files(projects_root):
    """prep_files(doc, image uri, buffer uri, {path below input/: bytes}) -> (result or error, materials)."""
    def run(d: Doc, image, buffer="model.bin", files=None):
        import mesh_prep
        name = f"gltfmat{next(_n)}"
        root = projects_root / name
        for sub in ("input", "work", "output"):
            (root / sub).mkdir(parents=True)
        d.json["images"] = [{"uri": image}]
        d.write(root / "input", "gltf")
        for f in ("tex.png", "model.bin"):
            (root / "input" / f).unlink()
        doc = json.loads((root / "input" / "model.gltf").read_text(encoding="utf-8"))
        doc["buffers"][0]["uri"] = buffer
        (root / "input" / "model.gltf").write_text(json.dumps(doc), encoding="utf-8")
        for rel, data in ({"model.bin": d.bin} | (files or {})).items():
            (root / "input" / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / "input" / rel).write_bytes(data)
        (root / "state.json").write_text(json.dumps(common.default_state(name, "input/model.gltf")), encoding="utf-8")
        try:
            res = mesh_prep.run(name, up="z")
        except common.UnfoldError as err:
            return err, None
        return res, json.loads((root / "work" / "uv_source.json").read_text(encoding="utf-8"))["materials"]
    return run


def one_quad() -> Doc:
    d = Doc()
    d.mesh(d.quad(d.material("m"), {0: UV0}))
    return d


def lost(res) -> list[tuple]:
    return [(w["material"], w["image"]) for w in res["warnings"] if w["code"] == "TEXTURE_MISSING"]


def test_missing_image_is_reported_once_per_material(prep_files):
    d = Doc()
    shared, spare = d.material("shared"), d.material("spare")
    no_uv = d.material("no uv", tex={"texCoord": 3})
    d.mesh(d.quad(shared, {0: UV0}), d.quad(shared, {0: UV0}, dx=2), d.quad(no_uv, {0: UV0}, dx=4),
           nodes=({}, {"translation": [0, 5, 0]}))
    assert spare == 1                                        # in the file, on no face
    res, materials = prep_files(d, "my%20tex.png")
    assert lost(res) == [("shared", "my tex.png")]
    assert {(m["name"], m.get("missing_image")) for m in materials} == {("shared", "my tex.png"), ("no uv", None)}
    assert all("missing_image" not in m for m in materials if m["name"] == "no uv")


@pytest.mark.parametrize("uri, file", [
    ("my%20tex.png", "my tex.png"), ("my tex.png", "my tex.png"),
    ("t%C3%AAn%20%E1%BA%A3nh/caf%C3%A9.png", "tên ảnh/café.png"),
    ("100%25.png", "100%.png"), ("100%.png", "100%.png"),
    ("my%20tex.png", "my%20tex.png"), ("a%2Fb.png", "a%2Fb.png"),        # really called that
    ("maps%5Ctex.png", "maps/tex.png"),                                  # as project.py new reads it
])
def test_encoded_image_names(prep_files, uri, file):
    res, materials = prep_files(one_quad(), uri, files={file: PNG})
    assert materials[0]["image"] == "work/texture_0.png" and "missing_image" not in materials[0] and lost(res) == []


@pytest.mark.parametrize("uri, file", [("my%20data.bin", "my data.bin"), ("d%E1%BB%AF%20li%E1%BB%87u.bin", "dữ liệu.bin"),
                                       ("my%20data.bin", "my%20data.bin")])
def test_encoded_buffer_names(prep_files, uri, file):
    d = one_quad()
    res, _ = prep_files(d, "tex.png", uri, {file: d.bin, "tex.png": PNG})
    assert not isinstance(res, Exception), res
    assert res["summary"]["faces"] == 2 and lost(res) == []


def test_decoded_name_wins_over_the_literal_one(prep_files):
    d = one_quad()
    broken = b"\0" * len(d.bin)
    res, _ = prep_files(d, "tex.png", "my%20data.bin", {"my data.bin": d.bin, "my%20data.bin": broken, "tex.png": PNG})
    assert not isinstance(res, Exception) and res["summary"]["faces"] == 2


def test_data_uris_are_untouched(prep_files):
    import base64
    d = one_quad()
    res, materials = prep_files(d, "data:image/png;base64," + base64.b64encode(PNG).decode(),
                                "data:application/octet-stream;base64," + base64.b64encode(d.bin).decode())
    assert materials[0]["image"] == "work/texture_0.png" and lost(res) == []


ESCAPES = ["../secret", "%2e%2e%2fsecret", "%2E%2E/secret", "..%2Fsecret", "..%5Csecret", "%2e%2e%5csecret", "..\\secret",
           "sub%2F..%2F..%2Fsecret", "{abs}", "%2F{abs}", "file://{abs}", "link", "li%6Ek", "secret%00", "%252e%252e%252fsecret"]


@pytest.mark.parametrize("uri", ESCAPES)
@pytest.mark.parametrize("what", ["image", "buffer"])
def test_no_way_out_of_the_folder(prep_files, projects_root, monkeypatch, uri, what):
    """The file outside is a perfectly good image or buffer, so reading it would show."""
    d = one_quad()
    outside = projects_root / f"outside{next(_n)}"
    outside.write_bytes(PNG if what == "image" else d.bin)
    uri = uri.replace("{abs}", outside.as_posix().replace("/", "%2F"))
    write = Doc.write

    def write_and_plant(self, folder, ext):                  # input/../secret, and a link that leads there
        out = write(self, folder, ext)
        (folder.parent / "secret").write_bytes(outside.read_bytes())
        (folder / "sub").mkdir()
        (folder / "link").symlink_to(outside)
        return out
    monkeypatch.setattr(Doc, "write", write_and_plant)
    if what == "image":
        res, materials = prep_files(d, uri)
        assert materials[0]["image"] is None and materials[0]["missing_image"] and len(lost(res)) == 1
        text = json.dumps([res, materials])
    else:
        res, _ = prep_files(d, "tex.png", uri, {"tex.png": PNG})
        assert isinstance(res, common.UnfoldError) and res.code == "MESH_UNREADABLE"
        text = res.message
    assert str(projects_root) not in text and projects_root.as_posix().replace("/", "%2F") not in text


# --------------------------------------------------------------------------
# Texture wrap modes
# --------------------------------------------------------------------------

@pytest.mark.parametrize("sampler, expected", [
    ({}, None), ({"wrapS": 10497, "wrapT": 10497}, None), (None, None),
    ({"wrapS": 33071}, ["clamp", "repeat"]), ({"wrapT": 33648}, ["repeat", "mirror"]),
    ({"wrapS": 33648, "wrapT": 33071}, ["mirror", "clamp"]),
])
def test_wrap_modes(prep, sampler, expected):
    d = Doc()
    if sampler is not None:
        d.json["samplers"] = [{"magFilter": 9729}, sampler]
        d.json["textures"] = [{"source": 0, "sampler": 1}]
    d.mesh(d.quad(d.material("m"), {0: UV0}), d.quad(d.material("flat", tex=False, color=[1, 0, 0, 1]), {0: UV0}, dx=2))
    _, data, _ = prep(d)
    m, flat = data["materials"]
    assert m.get("wrap") == expected and ("wrap" in m) == (expected is not None) and "wrap" not in flat


# --------------------------------------------------------------------------
# Vertex colours (paint.json)
# --------------------------------------------------------------------------

RGBA = [(1.0, 0.0, 0.0, 1.0), (0.0, 0.5, 0.0, 0.25), (0.25, 0.75, 1.0, 1.0), (0.0, 0.0, 0.0, 0.0)]       # corners A B C D


def paint_of(res):
    path = common.get_paths(res["project"]).paint
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def color_at(res, x, y) -> list[tuple]:
    """The different colours of the face corners at (x, y)."""
    V, F = common.load_normalized(common.get_paths(res["project"]))
    return sorted({tuple(round(c, 6) for c in f["colors"][i]) for f in paint_of(res)["faces"] if "colors" in f
                   for i, v in enumerate(F[f["face"]]) if np.allclose(V[v][:2], (x, y))})


@pytest.mark.parametrize("fmt, top, alpha", [("f", 1, True), ("f", 1, False), ("B", 255, True), ("H", 65535, True), ("H", 65535, False)])
def test_vertex_colors(prep, fmt, top, alpha):
    """Every encoding of COLOR_0 gives fractions; RGB gets alpha 1; the numbers stay linear."""
    rows = [c if alpha else c[:3] for c in RGBA]
    if top > 1:
        rows = [tuple(round(x * top) for x in c) for c in rows]
    d = Doc()
    extra = {"normalized": True} if top > 1 else {}
    d.mesh(d.quad(d.material("m"), {0: UV0}, colors=d.accessor(rows, fmt, **extra)))
    res, data, _ = prep(d)
    paint = paint_of(res)
    assert [f["face"] for f in paint["faces"]] == [0, 1] and paint["mesh_hash"] == data["mesh_hash"] and paint["baked"] is False
    assert [f["uv"] for f in paint["faces"]] == [f["uv"] for f in data["faces"]] and paint["materials"] == data["materials"]
    for (x, y, _), c, row in zip(QUAD, RGBA, rows):
        assert color_at(res, x, y) == [pytest.approx([v / top for v in row] + ([] if alpha else [1.0]), abs=1e-6)]
        assert color_at(res, x, y)[0][:3] == pytest.approx(c[:3], abs=1 / 255)
    assert "work/paint.json" in res["files"]


def test_vertex_colors_of_mirrored_node_and_plain_neighbour(prep):
    d = Doc()
    m = d.material("m")
    d.mesh(d.quad(m, {0: UV0}, colors=d.accessor(RGBA)), nodes=({"translation": [9, 0, 0], "scale": [-1, 1, 1]},))
    d.mesh(d.quad(m, {0: UV0}, dx=20))                       # no colours: stays in uv_source.json alone
    res, data, _ = prep(d)
    assert len(data["faces"]) == 4 and len(paint_of(res)["faces"]) == 2 and color_at(res, 20, 0) == []
    for (x, y, _), c in zip(QUAD, RGBA):
        assert color_at(res, 9 - x, y) == [pytest.approx(c)]


def test_vertex_colors_without_material_or_uv(prep):
    d = Doc()
    prim = d.quad(0, {}, colors=d.accessor(RGBA))
    del prim["material"]
    d.mesh(prim)
    res, data, _ = prep(d)
    paint = paint_of(res)
    assert data is None and all("uv" not in f for f in paint["faces"])
    assert paint["materials"] == [{"name": "default", "image": None, "base_color": None, "alpha_mode": "OPAQUE", "alpha_cutoff": 0.5}]
    assert color_at(res, 1, 1) == [RGBA[2]]


@pytest.mark.parametrize("rows", [[(1, 1, 1, 1)] * 4,            # factor 1
                                  [(0, 0, 0, 1), (0, 0, 0, 0)] * 2])      # shader data: would print everything black
def test_vertex_colors_that_say_nothing(prep, rows):
    d = Doc()
    d.mesh(d.quad(d.material("m"), {0: UV0}, colors=d.accessor(rows)))
    res, data, _ = prep(d)
    assert paint_of(res) is None and len(data["faces"]) == 2


def test_flat_colour_without_uvs(prep):
    """Only the material with a colour is listed; the textured one without UVs stays blank."""
    d = Doc()
    d.mesh(d.quad(d.material("red", tex=False, color=[1, 0, 0, 1]), {}), d.quad(d.material("bare", tex=False), {}, dx=2),
           d.quad(d.material("m"), {0: UV0}, dx=4))
    res, data, _ = prep(d)
    paint = paint_of(res)
    assert [paint["materials"][f["material"]]["name"] for f in paint["faces"]] == ["red", "red"] and len(data["faces"]) == 2
    assert all(set(f) == {"face", "material"} for f in paint["faces"])
    assert next(m for m in paint["materials"] if m["name"] == "red")["base_color"] == [1, 0, 0, 1]
