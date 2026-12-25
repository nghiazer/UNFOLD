"""An OBJ ``mtllib`` line may name several files (contract section 9, ``new``).

common.mtllib_files splits the line; project.py new copies what it finds, mesh_prep reads the materials.
"""
from __future__ import annotations

import itertools
import json

import pytest

import common
import mesh_prep
from conftest import Project
from test_invariants import project_cmd

_number = itertools.count(1)


def files(folder, *names):
    for name in names:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("newmtl m\n", encoding="utf-8")


def found(folder, text):
    return [p.relative_to(folder).as_posix() for p in common.mtllib_files(folder, text)]


@pytest.mark.parametrize("names, text, expected", [
    (["a.mtl"], "a.mtl", ["a.mtl"]),
    (["LON BIA.mtl", "LON", "BIA.mtl"], "LON BIA.mtl", ["LON BIA.mtl"]),       # the whole text wins
    (["a  b.mtl"], "a  b.mtl", ["a  b.mtl"]),
    (["a.mtl", "b.mtl"], "a.mtl b.mtl", ["a.mtl", "b.mtl"]),
    (["a.mtl", "b.mtl"], "b.mtl\ta.mtl b.mtl", ["b.mtl", "a.mtl"]),             # order kept, no duplicates
    (["body paint.mtl", "tin lid.mtl"], "body paint.mtl tin lid.mtl", ["body paint.mtl", "tin lid.mtl"]),
    (["a.mtl", "a.mtl b.mtl", "b.mtl", "c.mtl"], "a.mtl b.mtl c.mtl", ["a.mtl b.mtl", "c.mtl"]),   # longest run
    (["body paint.mtl", "lid.mtl"], '"body paint.mtl" "lid.mtl"', ["body paint.mtl", "lid.mtl"]),
    (["body paint.mtl", "tin lid.mtl"], 'tin lid.mtl "body paint.mtl"', ["tin lid.mtl", "body paint.mtl"]),
    (["a.mtl"], '"a.mtl"', ["a.mtl"]),
    (["a.mtl", "c.mtl"], "a.mtl gone.mtl c.mtl", ["a.mtl", "c.mtl"]),
    (["a.mtl"], '"gone.mtl" a.mtl', ["a.mtl"]),
    (["sub/a.mtl", "sub/b c.mtl"], "sub\\a.mtl sub\\b c.mtl", ["sub/a.mtl", "sub/b c.mtl"]),
    (["a.mtl"], "", []),
    (["a.mtl"], "gone.mtl " * 100, []),                                          # too long for one file name
])
def test_mtllib_files(tmp_path, names, text, expected):
    files(tmp_path, *names)
    assert found(tmp_path, text) == expected


def new(source):
    """project.py new on ``source``; the companions it reports, checked against input/."""
    name = f"mtllib_{next(_number)}"
    code, out = project_cmd("new", name, source)
    assert code == 0, out
    root = Project(name).root
    copied = sorted(p.relative_to(root).as_posix() for p in (root / "input").rglob("*") if p.is_file())
    assert copied == sorted([out["summary"]["source_file"], *out["summary"]["companions"]])
    return out["summary"]["companions"]


def obj(folder, mtllib):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.obj").write_text(f"mtllib {mtllib}\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
    return folder / "model.obj"


@pytest.mark.parametrize("line", ["body paint.mtl tin lid.mtl", '"body paint.mtl" gone.mtl "tin lid.mtl"'])
def test_new_copies_every_mtl_and_its_textures(projects_root, tmp_path, line):
    source = obj(tmp_path, line)
    files(tmp_path, "red label.png", "lid.png")
    (tmp_path / "body paint.mtl").write_text("newmtl body\nmap_Kd red label.png\n", encoding="utf-8")
    (tmp_path / "tin lid.mtl").write_text("newmtl lid\nmap_Kd lid.png\n", encoding="utf-8")
    assert new(source) == ["input/body paint.mtl", "input/tin lid.mtl", "input/red label.png", "input/lid.png"]


@pytest.mark.parametrize("ref", ["../secret.mtl", "sub/../../secret.mtl", "sub\\..\\..\\secret.mtl",
                                 '"../secret.mtl"', "{outside}/secret.mtl", "{src}/abs.mtl"])
def test_new_copies_no_mtl_from_outside(projects_root, tmp_path, ref):
    src = tmp_path / "src"
    files(tmp_path, "secret.mtl")
    files(src, "ok.mtl", "abs.mtl", "sub/unused.mtl")
    source = obj(src, ref.format(outside=tmp_path.resolve().as_posix(), src=src.resolve().as_posix()) + " ok.mtl")
    assert new(source) == ["input/ok.mtl"]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_new_joins_continued_mtllib_lines(projects_root, tmp_path, newline):
    files(tmp_path, "a.mtl", "b.mtl")
    source = obj(tmp_path, "a.mtl \\\nb.mtl")
    source.write_bytes(source.read_bytes().replace(b"\n", newline.encode()))
    assert new(source) == ["input/a.mtl", "input/b.mtl"]


@pytest.mark.parametrize("line", ["{src}/a.mtl a.mtl b.mtl", 'a.mtl "{src}/a.mtl" b.mtl'])
def test_new_takes_a_file_also_named_by_an_absolute_path(projects_root, tmp_path, line):
    files(tmp_path, "a.mtl", "b.mtl")
    assert new(obj(tmp_path, line.format(src=tmp_path.resolve().as_posix()))) == ["input/a.mtl", "input/b.mtl"]


def test_new_refuses_an_mtl_linked_from_outside(projects_root, tmp_path):
    src = tmp_path / "src"
    files(tmp_path, "secret.mtl")
    files(src, "ok.mtl")
    (src / "link.mtl").symlink_to("../secret.mtl")
    assert new(obj(src, "link.mtl ok.mtl")) == ["input/ok.mtl"]


# -- mesh_prep ----------------------------------------------------------

def base_colors(projects_root, lines, mtls, prepare=lambda root: None):
    """Material -> Kd after /prep of a model with materials a and b; ``mtls``: name below input/ -> text."""
    name = f"mtlprep{next(_number)}"
    root = projects_root / name
    (root / "input").mkdir(parents=True)
    for rel, text in mtls.items():
        (root / "input" / rel).write_text(text, encoding="utf-8")
    (root / "input" / "m.obj").write_text("\n".join(lines) + "\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 2 0 0\nv 3 0 0\nv 3 1 0\n"
                                          "vt 0 0\nvt 1 0\nvt 1 1\nusemtl a\nf 1/1 2/2 3/3\nusemtl b\nf 4/1 5/2 6/3\n", encoding="utf-8")
    (root / "state.json").write_text(json.dumps(common.default_state(name, "input/m.obj")), encoding="utf-8")
    prepare(root)
    mesh_prep.run(name)
    source = json.loads((root / "work" / "uv_source.json").read_text(encoding="utf-8"))
    return {m["name"]: m["base_color"] and m["base_color"][:3] for m in source["materials"]}


@pytest.mark.parametrize("lines, a", [
    (["mtllib one.mtl my two.mtl"], [1, 0, 0]),                 # the first file wins
    (["mtllib my two.mtl one.mtl"], [0, 1, 0]),
    (["mtllib one.mtl", "mtllib my two.mtl"], [0, 1, 0]),       # a later line wins, as before
])
def test_prep_reads_every_file(projects_root, lines, a):
    mtls = {"one.mtl": "newmtl a\nKd 1 0 0\n", "my two.mtl": "newmtl a\nKd 0 1 0\nnewmtl b\nKd 0 0 1\n"}
    assert base_colors(projects_root, lines, mtls) == {"a": a, "b": [0, 0, 1]}


def test_prep_reads_nothing_outside_the_project(projects_root, tmp_path):
    outside = tmp_path / "outside.mtl"
    outside.write_text("newmtl a\nKd 1 0 0\n", encoding="utf-8")
    (projects_root / "secret.mtl").write_text("newmtl a\nKd 1 0 0\n", encoding="utf-8")
    line = f"mtllib {outside} link.mtl ../../secret.mtl ../side.mtl"
    got = base_colors(projects_root, [line], {"../side.mtl": "newmtl b\nKd 0 0 1\n"},
                      lambda root: (root / "input" / "link.mtl").symlink_to(outside))
    assert got == {"a": None, "b": [0, 0, 1]}                   # ../side.mtl is still in the project
