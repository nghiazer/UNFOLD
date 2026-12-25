"""project.py artwork, its staleness rule in status, and qa suggestions that can work (contract section 9).

Also the texture files that ``project.py new`` brings along.  How the artwork is drawn is tested in
tests/test_artwork.py.
"""
from __future__ import annotations

import importlib
import itertools
import json
import math
import re
import shutil

import numpy as np
import pytest

import common
import sample_meshes
from conftest import Project
from test_flap_room import umbrella
from test_invariants import project_cmd, qa_issues, tree_snapshot
from test_seams_uv import cylinder_obj

_number = itertools.count(1)


def textured_source(folder, image="tex.png", map_line=None):
    """Cylinder with UVs, an .mtl and its image; returns the .obj."""
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.obj").write_text("mtllib model.mtl\n" + cylinder_obj(), encoding="utf-8")
    (folder / "model.mtl").write_text(f"newmtl body\nKd 1 1 1\n{map_line or 'map_Kd ' + image}\n", encoding="utf-8")
    (folder / image).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (16, 16), (200, 30, 30)).save(folder / image)
    return folder / "model.obj"


# ==========================================================================
# artwork
# ==========================================================================

@pytest.fixture(scope="module")
def textured_base(projects_root, tmp_path_factory):
    src = textured_source(tmp_path_factory.mktemp("textured"))
    code, out = project_cmd("new", "textured", src)
    assert code == 0, out
    p = Project("textured")
    p.run("mesh_prep")
    p.run("unfold", height=30.0)
    p.run("pack_layout")
    return p


@pytest.fixture
def textured(projects_root, textured_base):
    """A packed project with a texture that the test may modify."""
    name = f"textured_c{next(_number)}"
    shutil.copytree(textured_base.root, projects_root / name)
    return Project(name)


@pytest.fixture
def drawn(monkeypatch):
    """Calls to render_preview.run, which is replaced: [(name, which)]."""
    calls: list = []

    def run(name, which="auto"):
        calls.append((name, which))
        return {"summary": {}, "warnings": [], "files": []}

    monkeypatch.setattr(importlib.import_module("render_preview"), "run", run)
    return calls


def artwork_settings(p):
    return {k: v for k, v in p.state()["settings"].items() if k.startswith("artwork")}


def test_artwork_on_and_off(textured, drawn):
    p = textured
    before = p.state()
    data = {q: q.read_bytes() for q in (p.paths.unfold, p.paths.layout)}
    code, out = project_cmd("artwork", p.name, "on")
    assert code == 0 and out["ok"], out
    assert out["summary"] == {"artwork": "texture", "artwork_dpi": 300, "artwork_bleed_mm": 1.0,
                              "changed": True, "previewed": True}
    assert artwork_settings(p) == {"artwork": "texture", "artwork_dpi": 300, "artwork_bleed_mm": 1.0}
    assert drawn == [(p.name, "pages")]

    code, out = project_cmd("artwork", p.name, "on", "--dpi", 150, "--bleed", 0.5)
    assert code == 0 and out["ok"], out
    assert artwork_settings(p) == {"artwork": "texture", "artwork_dpi": 150, "artwork_bleed_mm": 0.5}

    p.paths.uv_source.unlink()                           # off must work without a source
    code, out = project_cmd("artwork", p.name, "off")
    assert code == 0 and out["ok"], out
    assert artwork_settings(p) == {"artwork": "none", "artwork_dpi": 150, "artwork_bleed_mm": 0.5}
    assert data == {q: q.read_bytes() for q in data}

    after = p.state()
    for key in artwork_settings(p):
        del after["settings"][key]
    assert after == before, "the command changed something else in state.json"


def test_artwork_draws_only_a_fresh_layout(textured, drawn):
    p = textured
    p.paths.layout.unlink()
    code, out = project_cmd("artwork", p.name, "on")
    assert code == 0 and out["summary"]["previewed"] is False and not drawn, out
    p.run("pack_layout")
    layout = p.read_layout()
    common.write_json(p.paths.layout, {**layout, "unfold_hash": "old"})
    code, out = project_cmd("artwork", p.name, "on", "--dpi", 100)
    assert code == 0 and out["summary"]["previewed"] is False and not drawn, out


@pytest.mark.parametrize("flags", [
    ("--dpi", 71), ("--dpi", 601), ("--bleed", -0.1), ("--bleed", 2.1), ("--bleed", "nan"),
])
def test_artwork_refuses_bad_values(textured, drawn, flags):
    p = textured
    before = tree_snapshot(p.root)
    for action in ("on", "off"):
        code, out = project_cmd("artwork", p.name, action, *flags)
        assert code == 1 and out["error"]["code"] == "BAD_SETTING", out
        assert out["error"]["details"]["setting"] == {"--dpi": "artwork_dpi", "--bleed": "artwork_bleed_mm"}[flags[0]]
    assert tree_snapshot(p.root) == before and not drawn


def test_artwork_bleed_stays_within_half_the_padding(textured, drawn):
    p = textured
    st = p.state()
    st["settings"]["padding_mm"] = 1.0
    p.write_state(st)
    before = tree_snapshot(p.root)
    for flags in ((), ("--bleed", 0.6)):                 # the default of 1 mm is too much as well
        code, out = project_cmd("artwork", p.name, "on", *flags)
        assert code == 1 and out["error"]["code"] == "BAD_SETTING", out
        assert out["error"]["details"]["max_bleed_mm"] == 0.5
    assert tree_snapshot(p.root) == before
    code, out = project_cmd("artwork", p.name, "off")    # switching off never hits that limit
    assert code == 0, out
    code, out = project_cmd("artwork", p.name, "on", "--bleed", 0.5)
    assert code == 0, out


def test_artwork_failures_leave_the_state_alone(clone, textured, monkeypatch):
    p = clone("cube", "pack")                            # no UVs
    before = tree_snapshot(p.root)
    code, out = project_cmd("artwork", p.name, "on")
    assert code == 1 and out["error"]["code"] == "NO_UV" and out["error"]["details"]["reason"] == "missing", out
    assert tree_snapshot(p.root) == before

    def crash(name, which="auto"):
        raise RuntimeError("drawing failed")

    monkeypatch.setattr(importlib.import_module("render_preview"), "run", crash)
    data = textured.paths.state.read_bytes()
    code, out = project_cmd("artwork", textured.name, "on")
    assert code == 1 and out["error"]["code"] == "INTERNAL_ERROR", out
    assert textured.paths.state.read_bytes() == data


def test_status_follows_artwork_and_export(textured):
    """The real chain: command, page images, export, status."""
    p = textured
    p.run("render_preview")
    p.run("export_print")
    record = p.paths.work / "export.json"

    def look():
        code, out = project_cmd("status", p.name)
        assert code == 0 and out["ok"], out
        s = out["summary"]
        return s["artwork"], {x["file"]: x["reason"] for x in s["stale"]}, s["next_step"]

    def artwork(*args):
        code, out = project_cmd("artwork", p.name, *args)
        assert code == 0 and out["summary"]["previewed"], out

    def expect_stale(mode, word):
        got, stale, step = look()
        assert got == mode and set(stale) == {"output/pattern.pdf", "output/pattern.svg"}, (got, stale)
        assert all(word in r for r in stale.values()), stale
        assert step == f"/export-pattern {p.name}"

    assert not record.exists() and artwork_settings(p) == {}
    assert look() == ("none", {}, None)                  # a project that never used the command
    artwork("on", "--dpi", 100)
    expect_stale("texture", "artwork: none → texture")
    p.run("export_print")
    assert record.exists() and look() == ("texture", {}, None)
    artwork("on", "--dpi", 90)
    expect_stale("texture", "artwork_dpi: 100 → 90")
    artwork("on", "--dpi", 100, "--bleed", 0.5)
    expect_stale("texture", "artwork_bleed_mm: 1.0 → 0.5")
    p.run("export_print")
    assert look() == ("texture", {}, None)

    image = p.paths.input / "tex.png"                    # a re-coloured texture
    image.chmod(0o644)
    image.write_bytes(image.read_bytes() + b"changed")
    expect_stale("texture", "source")
    uv = p.paths.uv_source.read_bytes()
    p.paths.uv_source.unlink()                           # status reports, never fails
    mode, stale, step = look()
    assert mode == "texture" and len(stale) == 2 and all("cannot be used" in r for r in stale.values()), stale
    assert step == f"/edit-artwork {p.name} off"
    p.paths.uv_source.write_bytes(uv)

    artwork("off")
    expect_stale("none", "artwork: texture → none")
    record.write_text("{", encoding="utf-8")
    expect_stale("none", "unreadable")
    p.run("export_print")
    assert not record.exists() and look() == ("none", {}, None)


def test_status_shows_the_way_out_when_the_uvs_are_gone(textured):
    """Artwork on, then --drop-uv: everything else is in order, but no export can succeed."""
    p = textured
    code, out = project_cmd("artwork", p.name, "on", "--dpi", 72)
    assert code == 0, out
    p.run("mesh_prep", decimate=30, drop_uv=True)
    p.run("unfold")
    p.run("pack_layout")
    p.run("render_preview")
    with pytest.raises(common.UnfoldError) as err:
        p.run("export_print")
    assert err.value.code == "NO_UV"
    code, out = project_cmd("status", p.name)
    s = out["summary"]
    assert code == 0 and s["ready_to_print"] is False, out
    assert s["next_step"] == f"/edit-artwork {p.name} off" and "work/uv_source.json and work/paint.json are missing" in s["message"], s
    assert [w["reason"] for w in out["warnings"] if w["code"] == "NO_UV"] == ["missing"], out["warnings"]

    code, out = project_cmd("artwork", p.name, "off")            # and it works
    assert code == 0, out
    code, out = project_cmd("status", p.name)
    assert out["summary"]["next_step"] == f"/export-pattern {p.name}" and "NO_UV" not in out["summary"]["warning_counts"]
    p.run("export_print")


@pytest.mark.parametrize("reason", ["stale", "invalid", "crash"])
def test_status_sends_a_bad_uv_source_back_to_prep(textured, monkeypatch, reason):
    p = textured
    code, out = project_cmd("artwork", p.name, "on", "--dpi", 72)
    assert code == 0, out
    if reason == "stale":
        common.write_json(p.paths.uv_source, {**common.read_json(p.paths.uv_source), "mesh_hash": "old"})
    elif reason == "invalid":
        p.paths.uv_source.write_text("{", encoding="utf-8")
    else:
        def crash(paths):
            raise RuntimeError("unexpected")
        monkeypatch.setattr(importlib.import_module("artwork"), "check_source", crash)
    code, out = project_cmd("status", p.name)
    assert code == 0 and out["ok"], out
    s = out["summary"]
    assert s["next_step"] == f"/prep {p.name}" and not s["ready_to_print"] and "Artwork is on" in s["message"], s
    if reason != "crash":
        p.run("mesh_prep")
        code, out = project_cmd("status", p.name)
        assert "NO_UV" not in out["summary"]["warning_counts"] and "/prep" not in out["summary"]["next_step"], out


# ==========================================================================
# new: texture files
# ==========================================================================

@pytest.mark.parametrize("image, map_line", [
    ("tex.png", "map_Kd tex.png"),
    ("my tex.png", "map_Kd my tex.png"),
    ("my tex.png", "map_Kd -s 1 1 1 my tex.png"),
    ("my tex.png", 'map_Kd -clamp on -o 0.5 0 "my tex.png"'),
    ("sub dir/my tex.png", "map_Kd -bm 0.2 sub dir\\my tex.png"),
])
def test_new_brings_the_image_that_prep_looks_for(projects_root, tmp_path, image, map_line):
    name = f"images_{next(_number)}"
    code, out = project_cmd("new", name, textured_source(tmp_path / "src", image, map_line))
    assert code == 0 and f"input/{image}" in out["summary"]["companions"], out
    p = Project(name)
    p.run("mesh_prep")
    data = json.loads(p.paths.uv_source.read_text(encoding="utf-8"))
    assert [m["image"] for m in data["materials"]] == [f"input/{image}"]


@pytest.mark.parametrize("ref", ["../secret tex.png", "sub/../../secret tex.png", "{outside}/secret tex.png"])
def test_new_copies_nothing_from_outside_the_source_folder(projects_root, tmp_path, ref):
    (tmp_path / "secret tex.png").write_bytes(b"secret")
    (tmp_path / "src" / "sub").mkdir(parents=True)
    line = "map_Kd -s 1 1 1 " + ref.format(outside=tmp_path.as_posix())
    name = f"outside_{next(_number)}"
    code, out = project_cmd("new", name, textured_source(tmp_path / "src", "unused.png", line))
    assert code == 0 and out["summary"]["companions"] == ["input/model.mtl"], out
    assert sorted(q.name for q in Project(name).paths.input.rglob("*")) == ["model.mtl", "model.obj"]


def new_companions(source) -> list[str]:
    name = f"links_{next(_number)}"
    code, out = project_cmd("new", name, source)
    assert code == 0, out
    root = Project(name).root
    copied = sorted(q.relative_to(root).as_posix() for q in (root / "input").rglob("*") if q.is_file())
    assert copied == sorted([out["summary"]["source_file"], *out["summary"]["companions"]])
    assert not any((root / q).read_bytes() == b"secret" for q in copied)
    return out["summary"]["companions"]


@pytest.fixture
def folder(tmp_path):
    """Source folder with ``dir`` linked to its parent, where the secret files are."""
    (tmp_path / "secret.png").write_bytes(b"secret")
    src = tmp_path / "src"
    src.mkdir()
    (src / "dir").symlink_to("..", target_is_directory=True)
    return src


@pytest.mark.parametrize("ref", ["link.png", "dir/secret.png", "my link.png"])
def test_new_refuses_textures_linked_from_outside(projects_root, folder, ref):
    for link in ("link.png", "my link.png"):
        (folder / link).symlink_to("../secret.png")
    source = textured_source(folder, "unused.png", f"map_Kd -s 1 1 1 {ref}")
    assert new_companions(source) == ["input/model.mtl"]


def test_new_does_not_read_a_refused_mtl(projects_root, folder):
    source = textured_source(folder)
    (folder / "model.mtl").rename(folder.parent / "elsewhere.mtl")
    (folder / "model.mtl").symlink_to("../elsewhere.mtl")
    assert new_companions(source) == []                  # tex.png is inside, but only that .mtl names it


def test_new_refuses_gltf_files_linked_from_outside(projects_root, folder):
    (folder / "ok.bin").write_bytes(b"data")
    (folder / "link.bin").symlink_to("../secret.png")
    doc = {"asset": {"version": "2.0"}, "buffers": [{"uri": "ok.bin"}, {"uri": "link.bin"}],
           "images": [{"uri": "dir/secret.png"}]}
    (folder / "model.gltf").write_text(json.dumps(doc), encoding="utf-8")
    assert new_companions(folder / "model.gltf") == ["input/ok.bin"]


def test_new_follows_links_that_stay_inside(projects_root, tmp_path):
    src = tmp_path / "src"
    textured_source(src, "textures/real.png", "map_Kd alias/tex link.png")
    (src / "alias").symlink_to("textures", target_is_directory=True)
    (src / "textures" / "tex link.png").symlink_to("real.png")
    (tmp_path / "shortcut").symlink_to("src", target_is_directory=True)
    assert new_companions(tmp_path / "shortcut" / "model.obj") == ["input/model.mtl", "input/alias/tex link.png"]


# ==========================================================================
# qa: islands too thin to build
# ==========================================================================

LABEL_ERRORS = {"PAIR_UNLABELED", "ISLAND_UNLABELED"}


def cube_and_band(band: float, sides: int = 8):
    """Unit cube plus a separate open loop of ``sides`` 0.3-long quads, ``band`` units high."""
    V, F = sample_meshes.cube()
    r = 0.15 / math.sin(math.pi / sides)
    ring = [[3 + r * math.cos(2 * math.pi * k / sides), r * math.sin(2 * math.pi * k / sides)] for k in range(sides)]
    n = len(V)
    W = [[x, y, z] for z in (0.4, 0.4 + band) for x, y in ring]
    G = []
    for k in range(sides):
        a, b = n + k, n + (k + 1) % sides
        G += [[a, b, b + sides], [a, b + sides, a + sides]]
    return np.vstack([V, W]), np.vstack([F, G])


def codes(issues):
    return [i["code"] for i in issues]


def test_thin_island_is_one_error_and_the_height_works(new_project):
    p = new_project("thin_band", cube_and_band(0.02), 40.0)
    p.render()
    labels = json.loads(p.paths.labels.read_text(encoding="utf-8"))
    issues = qa_issues(p.name)
    thin = [i for i in issues if i["code"] == "ISLAND_TOO_THIN"]
    assert len(thin) == 1 and thin[0]["severity"] == "error", issues
    iid = thin[0]["island"]
    # The strip is 0.8 mm × 96 mm: 2 × area / perimeter
    assert thin[0]["width_mm"] == pytest.approx(0.8 * 96 / 96.8, abs=2e-3)
    assert not any(pg["islands"].get(iid) for pg in labels["pages"].values()), "the test needs an unlabelled island"
    assert not LABEL_ERRORS & set(codes(issues)), issues
    for i in issues:                                     # nothing else sends the user after a dead end
        if i is not thin[0] and i.get("island") == iid:
            assert "suggestion" not in i, i

    m = re.fullmatch(rf"/unfold {p.name} --height (\d+)", thin[0]["suggestion"])
    assert m, thin[0]
    p.run("pack_layout", height=float(m[1]))
    p.run("render_preview")
    assert not {"ISLAND_TOO_THIN", *LABEL_ERRORS} & set(codes(qa_issues(p.name)))


def test_thin_island_no_height_can_save(new_project):
    p = new_project("thinner_band", cube_and_band(0.004), 40.0)
    p.render()
    issues = qa_issues(p.name)
    errors = [i for i in issues if i["severity"] == "error"]
    assert codes(errors) == ["ISLAND_TOO_THIN"], errors
    assert "--height" not in errors[0]["suggestion"] and "source model" in errors[0]["suggestion"], errors


def test_narrow_island_that_carries_its_id_is_fine(new_project):
    p = new_project("narrow_band", cube_and_band(0.07), 40.0)
    p.unfold()
    assert "ISLAND_TOO_THIN" not in codes(qa_issues(p.name))         # labels not known yet: not checked
    p.render()
    issues = qa_issues(p.name)
    assert not {"ISLAND_TOO_THIN", *LABEL_ERRORS} & set(codes(issues)), issues

    # the same strip, 2.7 mm wide, is an error as soon as its ID is missing
    labels = json.loads(p.paths.labels.read_text(encoding="utf-8"))
    assert all(ok for pg in labels["pages"].values() for ok in pg["islands"].values())
    iid = min(p.read_unfold()["islands"], key=lambda i: i["area_mm2"])["id"]
    for pg in labels["pages"].values():
        if iid in pg["islands"]:
            pg["islands"][iid] = False
    common.write_json(p.paths.labels, labels)
    thin = [i for i in qa_issues(p.name) if i["severity"] == "error"]
    assert codes(thin) == ["ISLAND_TOO_THIN"] and thin[0]["island"] == iid, thin
    assert thin[0]["width_mm"] == pytest.approx(2.8 * 96 / 98.8, abs=2e-3)
    labels["layout_hash"] = "old"
    common.write_json(p.paths.labels, labels)
    issues = qa_issues(p.name)
    assert "ISLAND_TOO_THIN" not in codes(issues) and "LABELS_NOT_RENDERED" in codes(issues), issues


def test_wide_island_without_its_id_keeps_its_own_error(clone):
    p = clone("cube", "pack")
    p.run("render_preview")
    labels = json.loads(p.paths.labels.read_text(encoding="utf-8"))
    labels["pages"]["1"]["islands"]["I1"] = False
    common.write_json(p.paths.labels, labels)
    errors = [i for i in qa_issues(p.name) if i["severity"] == "error"]
    assert codes(errors) == ["ISLAND_UNLABELED"] and "--height" in errors[0]["suggestion"], errors


@pytest.mark.parametrize("case", ["cube", "house", "l_shape"])
def test_normal_models_have_no_thin_island(case, get_case):
    p = get_case(case)
    p.render()
    assert "ISLAND_TOO_THIN" not in codes(qa_issues(p.name))


# ==========================================================================
# qa: flaps that overlap something
# ==========================================================================

def overlaps(p):
    """FLAP_OVERLAP issues; checks on the way that qa wrote nothing."""
    before = tree_snapshot(p.root)
    out = [i for i in qa_issues(p.name) if i["code"] == "FLAP_OVERLAP"]
    assert tree_snapshot(p.root) == before, "qa changed the project"
    return out


def follow(suggestion):
    """Run a /edit-… suggestion."""
    m = re.fullmatch(r"/edit-(flap|seam) (\S+) (flip|join) (\S+)", suggestion)
    assert m, suggestion
    code, out = project_cmd(*m.groups())
    assert code == 0 and out["ok"], out


def test_flip_is_suggested_when_the_other_side_is_free(clone):
    p = clone("l_shape")
    pair = next(q for q in p.read_unfold()["pairs"] if q["edge"] == "E011")
    assert not overlaps(p)
    code, out = project_cmd("flap", p.name, "flip", pair["id"])      # onto the blocked side
    assert code == 0, out
    found = overlaps(p)
    assert [i["pair"] for i in found] == [pair["id"]]
    assert found[0]["suggestion"] == f"/edit-flap {p.name} flip {pair['id']}"
    follow(found[0]["suggestion"])
    assert not overlaps(p)


def test_join_is_suggested_when_both_sides_are_blocked(clone):
    p = clone("l_shape")
    code, out = project_cmd("seam", p.name, "cut", "E013")
    assert code == 0, out
    found = overlaps(p)
    assert len(found) == 1, found
    assert found[0]["suggestion"] == f"/edit-seam {p.name} join {found[0]['edge']}"

    # the flip that used to be suggested would not have helped
    code, out = project_cmd("flap", p.name, "flip", found[0]["pair"])
    assert code == 0 and overlaps(p), out
    code, out = project_cmd("flap", p.name, "flip", found[0]["pair"])
    assert code == 0, out
    follow(found[0]["suggestion"])
    assert not overlaps(p)


def test_larger_height_when_neither_edit_helps(new_project):
    p = new_project("blocked_dart", umbrella(12, 0.25), 1.5)
    p.unfold()
    pid = p.read_unfold()["pairs"][0]["id"]
    code, out = project_cmd("flap", p.name, "show", pid)             # no room on either side
    assert code == 0, out
    found = overlaps(p)
    assert len(found) == 1, found
    text = found[0]["suggestion"]
    m = re.match(rf"/unfold {p.name} --height (\d+) may leave room", text)
    assert m and "/edit-" not in text, text
    p.run("unfold", height=float(m[1]))
    assert not overlaps(p)


def test_flap_suggestion_without_the_cache_is_conditional(clone):
    p = clone("l_shape")
    code, out = project_cmd("flap", p.name, "flip", "E011")
    assert code == 0, out
    (p.paths.work / "unfold_cache.json").unlink()
    text = overlaps(p)[0]["suggestion"]
    assert "not checked" in text and "if the join is possible" in text and "flip P" not in text, text


@pytest.mark.parametrize("cache", ["good", "missing", "corrupt", "other settings", "bad solution"])
def test_qa_writes_nothing_and_leaves_unfold_alone(clone, cache):
    p = clone("l_shape")
    code, out = project_cmd("flap", p.name, "flip", "E011")
    assert code == 0, out
    path = p.paths.work / "unfold_cache.json"
    if cache == "missing":
        path.unlink()
    elif cache == "corrupt":
        path.write_text("{", encoding="utf-8")
    elif cache != "good":
        data = json.loads(path.read_text(encoding="utf-8"))
        if cache == "other settings":
            data["key"]["height_mm"] += 1
        else:
            data["solution"] = {}
            data["sha256"] = importlib.import_module("unfold")._digest({})
        common.write_json(path, data)
    unfold = importlib.import_module("unfold")
    names = dict(vars(unfold))
    text = overlaps(p)[0]["suggestion"]                  # compares contents and mtimes of the whole folder
    assert ("/edit-flap" in text) == (cache == "good"), text
    assert vars(unfold) == names


def test_status_counts_overlaps_without_trying_edits(clone, monkeypatch):
    p = clone("l_shape")
    code, out = project_cmd("flap", p.name, "flip", "E011")
    assert code == 0, out
    p.run("pack_layout")
    p.run("render_preview")
    p.run("export_print")
    before = tree_snapshot(p.root)

    def no_trials(*args):
        raise AssertionError("status tried an edit")

    monkeypatch.setattr(importlib.import_module("project"), "_Trials", no_trials)
    code, out = project_cmd("status", p.name)
    assert code == 0 and out["ok"] and out["summary"]["ready_to_print"], out
    assert tree_snapshot(p.root) == before


def test_edits_are_tried_with_source_seams_too(new_project, tmp_path):
    """``--seams uv`` adds a field to the key of unfold's cache."""
    from test_seams_uv import cylinder_obj
    src = tmp_path / "cylinder.obj"
    src.write_text(cylinder_obj(), encoding="utf-8")
    p = new_project("trial_uv", src, 60.0)
    p.prep()
    p.run("unfold", seams="uv")
    project = importlib.import_module("project")
    V, F = common.load_normalized(p.paths)
    assert project._Trials(p.paths, common.load_state(p.paths), p.read_unfold(), V, F).ready
