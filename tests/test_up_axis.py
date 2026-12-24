"""UP_AXIS_SUSPECT warning in mesh_prep and the orientation hint of FACE_TOO_LARGE."""
from __future__ import annotations

import numpy as np

import sample_meshes


def _box(sx, sy, sz):
    V, F = sample_meshes.cube()
    V = np.asarray(V, float)
    V = (V - V.min(0)) / (V.max(0) - V.min(0)) * np.array([sx, sy, sz])
    return V, F


def _codes(res):
    return [w["code"] for w in res["warnings"]]


def _prep(new_project, name, dims, **kw):
    p = new_project(name, _box(*dims), 50.0)
    return p, p.run("mesh_prep", **kw)


def test_box_tall_along_y_warns_with_flag(new_project):
    _, res = _prep(new_project, "up_y_tall", (20, 60, 20))
    w = [w for w in res["warnings"] if w["code"] == "UP_AXIS_SUSPECT"]
    assert len(w) == 1 and w[0]["suggested_flag"] == "--up y"
    assert "/prep up_y_tall --up y" in w[0]["message"]


def test_up_y_option_clears_warning(new_project):
    _, res = _prep(new_project, "up_y_fixed", (20, 60, 20), up="y")
    assert "UP_AXIS_SUSPECT" not in _codes(res)


def test_cube_and_z_tall_do_not_warn(new_project):
    assert "UP_AXIS_SUSPECT" not in _codes(_prep(new_project, "up_cube", (30, 30, 30))[1])
    assert "UP_AXIS_SUSPECT" not in _codes(_prep(new_project, "up_z_tall", (20, 20, 60))[1])


def test_explicit_wrong_up_still_warns_and_suggests_back(new_project):
    # Z-tall box forced to --up y lies along Y: warn and point back at --up z
    _, res = _prep(new_project, "up_wrong", (20, 20, 60), up="y")
    w = [w for w in res["warnings"] if w["code"] == "UP_AXIS_SUSPECT"]
    assert w and w[0]["suggested_flag"] == "--up z" and w[0]["up_explicit"] is True
