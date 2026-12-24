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
