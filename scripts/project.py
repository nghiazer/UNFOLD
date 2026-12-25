"""Project management and QA: new / seam / flap / island / artwork / status / qa / show (contract section 9).

Run:  .venv/bin/python scripts/project.py <command> …

The other pipeline scripts (unfold, pack_layout, render_preview) are imported
lazily, inside functions, through their ``run`` signatures (contract section 10).
A failed command leaves state.json (and unfold.json / layout.json) byte-identical.
"""
from __future__ import annotations

import argparse
import copy
import importlib
import json
import math
import re
import shutil
import stat
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import numpy as np  # noqa: E402

import common  # noqa: E402
from common import UnfoldError, warn  # noqa: E402

SCRIPT = "project"

# Slash commands suggested in ``next_step`` / QA suggestions (names from .claude/commands).
SLASH = {
    "prepare": "/prep",
    "unfold": "/unfold",
    "layout": "/pack",
    "export": "/export-pattern",
    "qa": "/qa",
    "seam": "/edit-seam",
    "flap": "/edit-flap",
    "island": "/edit-layout",
    "artwork": "/edit-artwork",
}

MESH_EXTENSIONS = {".obj", ".stl", ".glb", ".gltf", ".ply", ".off"}

# QA thresholds
NARROW_CORNER_DEG = 10.0
SHORT_EDGE_MM = 3.0
TINY_FLAP_MM = 3.0
THIN_ISLAND_MM = 3.0          # mean width; an island below this and without its ID is too thin to build
THIN_HEIGHT_RESERVE = 1.05    # suggested height aims a little past it: a longer strip may be cut in two
ROOMIER_HEIGHT = 1.2          # height tried in suggestions that hope for more room around a flap
QA_MAX_TRIALS = 8             # edits computed in memory per qa run (about 0.3 s each at 500 faces)
LEN_TOL_MM = 1e-4
COORD_TOL_MM = 1e-6
ANGLE_TOL_DEG = 1e-3
OVERLAP_DEPTH_TOL_MM = 1e-6   # interpenetration below this is float noise, not overlap
QA_MAX_PER_CODE = 15
SHOW_MAX_ITEMS = 200

# Limits of the artwork settings (contract section 4)
ARTWORK_DPI = (72, 600)
ARTWORK_BLEED_MM = (0.0, 2.0)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _script(modname: str):
    """Lazy import of a sibling pipeline script."""
    try:
        return importlib.import_module(modname)
    except ModuleNotFoundError as exc:
        if exc.name == modname:
            raise UnfoldError(
                "MODULE_MISSING", f"scripts/{modname}.py is missing; this step cannot run.", {"module": modname}
            ) from None
        raise


class _Transaction:
    """Snapshot state.json, unfold.json and layout.json; restore them if the body raises."""

    def __init__(self, paths: common.ProjectPaths):
        self.files = [paths.state, paths.unfold, paths.layout]
        self.snap: dict[Path, bytes | None] = {}

    def __enter__(self):
        for p in self.files:
            self.snap[p] = p.read_bytes() if p.exists() else None
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            return False
        for p, data in self.snap.items():
            try:
                if data is None:
                    if p.exists():
                        p.unlink()
                elif not p.exists() or p.read_bytes() != data:
                    common._atomic_write_bytes(p, data)
            except OSError:  # pragma: no cover - best effort
                pass
        return False


class _Result:
    """Accumulates warnings and files from several run() calls."""

    def __init__(self):
        self.warnings: list[dict] = []
        self.files: list[str] = []

    def add(self, res: dict | None) -> dict:
        res = res or {}
        self.warnings += list(res.get("warnings") or [])
        for f in res.get("files") or []:
            if f not in self.files:
                self.files.append(f)
        return res.get("summary") or {}

    def payload(self, name: str, summary: dict) -> dict:
        return {"project": name, "summary": summary, "warnings": self.warnings, "files": self.files}


def _commit(paths: common.ProjectPaths, apply) -> None:
    """Make sure the override is in state.json after a successful run.

    ``unfold.run(state=…)`` saves state itself; this reloads from disk, re-applies the
    (idempotent) change and saves only if something differs.
    """
    cur = common.load_state(paths)
    new = copy.deepcopy(cur)
    apply(new)
    if new != cur:
        common.save_state(paths, new)


def _preview(name: str, res: _Result, which: str = "auto") -> bool:
    """Refresh previews; a failure here is a warning, not a failure of the edit."""
    try:
        res.add(_script("render_preview").run(name, which))
        return True
    except UnfoldError as err:
        res.warnings.append(warn("PREVIEW_FAILED", f"Could not update the preview image: {err.message}", reason=err.code))
        return False


def _check_edge_exists(paths: common.ProjectPaths, edge_id: str) -> None:
    _, faces = common.load_normalized(paths)
    et = common.edge_table(faces)
    n = int(edge_id[1:])
    if not (1 <= n <= len(et.ids)):
        raise UnfoldError(
            "UNKNOWN_ID", f"Edge {edge_id} does not exist (the model has {len(et.ids)} edges).",
            {"edge": edge_id, "edges": len(et.ids)},
        )


def _pair_of(state: dict, key: str) -> str | None:
    return (state.get("pair_registry") or {}).get(key)


# --------------------------------------------------------------------------
# new
# --------------------------------------------------------------------------

def _companions(src: Path) -> list[Path]:
    """Extra files next to the source that the model needs (mtl, textures, gltf buffers)."""
    out: list[Path] = []
    base = src.parent
    real_base = base.resolve()

    def add(rel: str) -> Path | None:
        """Take a file if its name and, after following symlinks, its real path stay in the source folder."""
        rel = rel.strip().strip('"')
        if not rel or "://" in rel or rel.startswith("data:"):
            return None
        rp = Path(rel.replace("\\", "/"))
        if rp.is_absolute() or ".." in rp.parts:
            return None
        cand = base / rp
        if cand.is_file() and cand not in out and cand != src and cand.resolve().is_relative_to(real_base):
            out.append(cand)
            return cand
        return None

    ext = src.suffix.lower()
    if ext == ".obj":
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return out
        mtls: list[Path] = []
        # line continuations, joined as mesh_prep does
        for line in text.replace("\\\r\n", " ").replace("\\\n", " ").splitlines():
            line = line.strip()
            if line.lower().startswith("mtllib"):
                rest = line[6:].strip()
                named = rest.replace("\\", "/")
                # A name written as an absolute path stays refused, even one that points into the folder:
                # take those out first, so that the same file named relatively is still found
                for found in sorted(common.mtllib_files(base, rest), key=lambda f: -len(f.as_posix())):
                    if found.is_absolute():
                        named = re.sub(rf'(?<![^\s"]){re.escape(found.as_posix())}(?![^\s"])', "", named)
                for found in common.mtllib_files(base, named):
                    if not found.is_relative_to(base):
                        continue
                    got = add(found.relative_to(base).as_posix())
                    if got:
                        mtls.append(got)
        for mtl in mtls:
            try:
                mlines = mtl.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in mlines:
                parts = line.strip().split(None, 1)
                if len(parts) == 2 and parts[0].lower().startswith(("map_", "bump", "disp", "decal", "refl")):
                    rest = parts[1].strip()
                    if not add(rest):
                        add(rest.split()[-1])
                    # The file mesh_prep will look for (options and spaces); add() keeps it inside the folder
                    found = _script("mesh_prep")._find_map(base, rest)
                    if found is not None and found.is_relative_to(base):
                        add(found.relative_to(base).as_posix())
    elif ext == ".gltf":
        try:
            doc = json.loads(src.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return out
        from urllib.parse import unquote
        for key in ("buffers", "images"):
            for item in doc.get(key, []) or []:
                uri = item.get("uri") if isinstance(item, dict) else None
                if uri:
                    add(unquote(uri))
    return out


def cmd_new(name: str, path_3d: str) -> dict:
    paths = common.get_paths(name, must_exist=False)
    if paths.root.exists():
        raise UnfoldError("PROJECT_EXISTS", f"Project '{name}' already exists.", {"name": name, "path": str(paths.root)})
    src = Path(path_3d).expanduser()
    if not src.is_file():
        raise UnfoldError("INPUT_NOT_FOUND", f"3D file not found: {path_3d}", {"path": str(path_3d)})
    if src.suffix.lower() not in MESH_EXTENSIONS:
        raise UnfoldError(
            "UNSUPPORTED_FORMAT",
            f"Format {src.suffix or '(none)'} is not supported (use {', '.join(sorted(MESH_EXTENSIONS))}).",
            {"suffix": src.suffix},
        )
    src = src.resolve()
    paths.root.parent.mkdir(parents=True, exist_ok=True)
    try:
        paths.root.mkdir()
    except FileExistsError:
        raise UnfoldError("PROJECT_EXISTS", f"Project '{name}' already exists.", {"name": name}) from None
    try:
        paths.input.mkdir()
        paths.work.mkdir()
        paths.output.mkdir()
        copied: list[Path] = []
        dest = paths.input / src.name
        shutil.copyfile(src, dest)
        copied.append(dest)
        companions: list[str] = []
        for extra in _companions(src):
            rel = extra.relative_to(src.parent)
            d = paths.input / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(extra, d)
            copied.append(d)
            companions.append(f"input/{rel.as_posix()}")
        state = common.default_state(name, f"input/{src.name}")
        common.save_state(paths, state)
        for f in copied:  # read-only copy: chmod a-w
            f.chmod(f.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    except BaseException:
        shutil.rmtree(paths.root, ignore_errors=True)
        raise
    res = _Result()
    res.files = ["state.json", f"input/{src.name}"] + companions
    summary = {
        "source_file": f"input/{src.name}", "companions": companions,
        "settings": state["settings"], "next_step": f"{SLASH['prepare']} {name}",
    }
    return res.payload(name, summary)


# --------------------------------------------------------------------------
# seam / flap
# --------------------------------------------------------------------------

def _rebuild(paths: common.ProjectPaths, name: str, new_state: dict, res: _Result) -> tuple[dict, dict | None, bool]:
    """unfold → (pack if a layout existed) → preview.  Returns (unfold summary, pack summary, previewed)."""
    had_layout = paths.layout.exists()
    unfold_sum = res.add(_script("unfold").run(name, state=new_state))
    pack_sum = None
    if had_layout:
        pack_sum = res.add(_script("pack_layout").run(name, state=common.load_state(paths)))
    return unfold_sum, pack_sum, _preview(name, res)


def cmd_seam(name: str, action: str, ident: str) -> dict:
    paths = common.get_paths(name)
    state = common.load_state(paths)
    edge = common.resolve_edge_id(state, ident)
    _check_edge_exists(paths, edge)
    value = {"cut": "force_cut", "join": "force_join", "auto": None}[action]
    old = state["overrides"]["edges"].get(edge)
    new_state = copy.deepcopy(state)

    def apply(st: dict) -> None:
        if value is None:
            st["overrides"]["edges"].pop(edge, None)
        else:
            st["overrides"]["edges"][edge] = value

    apply(new_state)
    res = _Result()
    with _Transaction(paths):
        unfold_sum, pack_sum, previewed = _rebuild(paths, name, new_state, res)
        _commit(paths, apply)
    final = common.load_state(paths)
    summary = {
        "edge": edge, "pair": _pair_of(final, edge), "action": action, "override": value,
        "changed": old != value, "unfold": unfold_sum, "pack": pack_sum, "previewed": previewed,
    }
    return res.payload(name, summary)


def _no_room(paths: common.ProjectPaths, state: dict, key: str) -> bool:
    """Does the current unfold.json say the automatic choice hides this pair's flap?"""
    pid = _pair_of(state, key)
    try:
        pairs = common.read_json(paths.unfold).get("pairs", [])
    except (common.UnfoldError, OSError, ValueError, AttributeError):
        return False
    return any(p.get("id") == pid and (p.get("flap") or {}).get("auto_hidden") for p in pairs)


def _set_flap(state: dict, key: str, flip: bool, hidden: bool, keep: bool = False) -> None:
    """Write a flap override; one that is back at the defaults is dropped unless ``keep``."""
    flaps = state["overrides"]["flaps"]
    entry = {**(flaps.get(key) or {}), "flip_side": flip, "hidden": hidden}
    if set(entry) <= {"flip_side", "hidden"} and not flip and not hidden and not keep:
        flaps.pop(key, None)
    else:
        flaps[key] = entry


def cmd_flap(name: str, action: str, ident: str) -> dict:
    paths = common.get_paths(name)
    state = common.load_state(paths)
    key = common.resolve_registry_key(state, ident)
    cur = dict(state["overrides"]["flaps"].get(key) or {})
    flip = bool(cur.get("flip_side", False))
    hidden = bool(cur.get("hidden", False))
    if action == "flip":
        flip = not flip
    elif action == "hide":
        hidden = True
    else:
        hidden = False
    # A flap that unfold hides by itself (no room on either side) needs an explicit "show" entry
    keep = action == "show" and _no_room(paths, state, key)

    def apply(st: dict) -> None:
        _set_flap(st, key, flip, hidden, keep)

    new_state = copy.deepcopy(state)
    apply(new_state)
    res = _Result()
    with _Transaction(paths):
        unfold_sum, pack_sum, previewed = _rebuild(paths, name, new_state, res)
        _commit(paths, apply)
    final = common.load_state(paths)
    summary = {
        "key": key, "pair": _pair_of(final, key) or _pair_of(state, key), "action": action,
        "flip_side": flip, "hidden": hidden, "unfold": unfold_sum, "pack": pack_sum, "previewed": previewed,
    }
    return res.payload(name, summary)


# --------------------------------------------------------------------------
# island
# --------------------------------------------------------------------------

def _island_points(unfold: dict, island: dict) -> np.ndarray:
    """Footprint points of an island in its own frame: triangle corners + visible flap polygons."""
    pts = [np.asarray(t["points"], dtype=float).reshape(-1, 2) for t in island.get("triangles", [])]
    for pair in unfold.get("pairs", []) or []:
        fl = pair.get("flap")
        if fl and fl.get("island") == island["id"] and not fl.get("hidden"):
            pts.append(np.asarray(fl["polygon"], dtype=float).reshape(-1, 2))
    return np.vstack(pts) if pts else np.zeros((0, 2))


def _rot(points: np.ndarray, deg: float) -> np.ndarray:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return points @ np.array([[c, s], [-s, c]])  # row vectors: p' = R p


def cmd_island(name: str, island_arg: str, page: int | None, rotate: float | None,
               move: list[float] | None, unlock: bool) -> dict:
    paths = common.get_paths(name)
    state = common.load_state(paths)
    iid = common.normalize_id(island_arg)
    if not iid.startswith("I"):
        raise UnfoldError("BAD_ID", f"Expected an island ID (I1, I2…), got {island_arg!r}.", {"id": island_arg})
    if not paths.unfold.exists():
        raise UnfoldError("NOT_UNFOLDED", "work/unfold.json is missing; run unfold first.")
    if not paths.layout.exists():
        raise UnfoldError("NOT_PACKED", "work/layout.json is missing; run pack_layout first.")
    unfold = common.read_json(paths.unfold)
    layout = common.read_json(paths.layout)
    island = next((i for i in unfold.get("islands", []) if i["id"] == iid), None)
    if island is None:
        raise UnfoldError("ID_NOT_FOUND", f"Island {iid} does not exist.", {"island": iid, "islands": [i["id"] for i in unfold.get("islands", [])]})
    faces = sorted(int(f) for f in island["faces"])
    fset = set(faces)
    place = next((p for p in layout.get("placements", []) if p["island"] == iid), None)
    if place is None:
        raise UnfoldError("NOT_PACKED", f"Island {iid} is not in layout.json; re-run pack_layout.", {"island": iid})

    new_state = copy.deepcopy(state)
    locks: list = new_state["overrides"]["islands"]
    idx = next((k for k, lk in enumerate(locks) if set(lk.get("faces", [])) == fset), None)
    res = _Result()

    if unlock:
        if idx is None:
            res.warnings.append(warn("NOT_LOCKED", f"Island {iid} is not locked; nothing to unlock.", island=iid))
            return res.payload(name, {"island": iid, "locked": False, "changed": False})
        del locks[idx]
        lock = None
    else:
        cur_rot = float(place.get("rotation", 0.0))
        new_rot = cur_rot if rotate is None else float(rotate) % 360.0
        new_page = int(place["page"]) if page is None else int(page)
        if move is not None:
            x, y = float(move[0]), float(move[1])
        elif rotate is not None:
            pts = _island_points(unfold, island)
            if len(pts) == 0:
                raise UnfoldError("ISLAND_EMPTY", f"Island {iid} has no geometry.", {"island": iid})
            rp = _rot(pts, new_rot)
            w, h = (rp.max(axis=0) - rp.min(axis=0))
            cx = float(place["x"]) + float(place["w"]) / 2.0
            cy = float(place["y"]) + float(place["h"]) / 2.0
            x, y = cx - w / 2.0, cy - h / 2.0
        else:
            x, y = float(place["x"]), float(place["y"])
        anchor_deg = float(island.get("anchor_deg", 0.0) or 0.0)
        lock = {"faces": faces, "page": new_page, "x": round(x, 6), "y": round(y, 6),
                "anchor_angle": round((new_rot + anchor_deg) % 360.0, 6)}
        if idx is None:
            locks.append(lock)
        else:
            locks[idx] = {k: v for k, v in {**locks[idx], **lock}.items() if k != "rotation"}  # legacy key replaced

    def apply(st: dict) -> None:
        ls = st["overrides"]["islands"]
        k = next((j for j, lk in enumerate(ls) if set(lk.get("faces", [])) == fset), None)
        if lock is None:
            if k is not None:
                del ls[k]
        elif k is None:
            ls.append(dict(lock))
        else:
            ls[k] = {kk: v for kk, v in {**ls[k], **lock}.items() if kk != "rotation"}

    with _Transaction(paths):
        pack_sum = res.add(_script("pack_layout").run(name, state=new_state))
        _commit(paths, apply)
        previewed = _preview(name, res)
    summary = {"island": iid, "locked": lock is not None, "lock": lock, "pack": pack_sum, "previewed": previewed}
    return res.payload(name, summary)


# --------------------------------------------------------------------------
# artwork
# --------------------------------------------------------------------------

def _check_artwork_values(state: dict, dpi, bleed) -> None:
    """BAD_SETTING unless the values given (None = not given) are allowed."""
    lo, hi = ARTWORK_DPI
    if dpi is not None and not lo <= dpi <= hi:
        raise UnfoldError("BAD_SETTING", f"Invalid artwork_dpi value: {dpi!r} ({lo} to {hi}).", {"setting": "artwork_dpi"})
    if bleed is None:
        return
    lo, hi = ARTWORK_BLEED_MM
    if not lo <= bleed <= hi:       # also refuses nan
        raise UnfoldError("BAD_SETTING", f"Invalid artwork_bleed_mm value: {bleed!r} ({lo:g} to {hi:g} mm).",
                          {"setting": "artwork_bleed_mm"})
    half = float(state["settings"]["padding_mm"]) / 2.0
    if bleed > half:
        raise UnfoldError(
            "BAD_SETTING",
            f"A bleed of {bleed:g} mm is more than half the {2 * half:g} mm padding between pieces; use --bleed {half:g} or less.",
            {"setting": "artwork_bleed_mm", "max_bleed_mm": half},
        )


def cmd_artwork(name: str, action: str, dpi: int | None = None, bleed: float | None = None) -> dict:
    paths = common.get_paths(name)
    state = common.load_state(paths)
    art = _script("artwork")
    on = action == "on"
    _check_artwork_values(state, dpi, bleed)
    _, old_dpi, old_bleed = art.settings_of(state)
    dpi = int(old_dpi if dpi is None else dpi)
    bleed = float(old_bleed if bleed is None else bleed)
    if on:  # stored values count too: the padding may have changed since
        _check_artwork_values(state, dpi, bleed)
        art.check_source(paths)
    new = copy.deepcopy(state)
    new["settings"].update(artwork="texture" if on else "none", artwork_dpi=dpi, artwork_bleed_mm=bleed)
    changed = new != state
    res = _Result()
    previewed = False
    with _Transaction(paths):
        if changed:
            common.save_state(paths, new)
        if _layout_is_fresh(paths):
            previewed = _preview(name, res, "pages")
    summary = {"artwork": new["settings"]["artwork"], "artwork_dpi": dpi, "artwork_bleed_mm": bleed,
               "changed": changed, "previewed": previewed}
    return res.payload(name, summary)


def _layout_is_fresh(paths: common.ProjectPaths) -> bool:
    if not (paths.unfold.exists() and paths.layout.exists()):
        return False
    try:
        layout = common.read_json(paths.layout)
    except UnfoldError:
        return False
    return isinstance(layout, dict) and layout.get("unfold_hash") == common.file_hash(paths.unfold)


def _artwork_source_problem(paths: common.ProjectPaths, state: dict) -> dict | None:
    """Warning when artwork is on but its source cannot be used, so that every export would fail; else None."""
    if state["settings"].get("artwork", "none") == "none":
        return None
    try:
        _script("artwork").check_source(paths)
    except UnfoldError as err:
        return warn(err.code, err.message, reason=err.details.get("reason"), source="artwork")
    except Exception as err:  # noqa: BLE001 - status reports a broken source, it never fails on one
        return warn("NO_UV", f"The artwork source cannot be read: {err}", reason="invalid", source="artwork")
    return None


def _artwork_export_problem(paths: common.ProjectPaths, state: dict) -> str | None:
    """Why the exported pattern does not show the artwork the settings ask for; None if it does.

    ``work/export.json`` records what was exported; no file means no artwork.
    """
    record = paths.work / "export.json"
    was: dict = {}
    if record.exists():
        try:
            data = common.read_json(record)
            was = data["artwork"]
            old = (was["mode"], was["dpi"], was["bleed_mm"])
        except (UnfoldError, KeyError, TypeError):
            return "work/export.json is unreadable"
    else:
        old = ("none", None, None)
    mode = state["settings"].get("artwork", "none")
    if old[0] != mode:
        return f"artwork: {old[0]} → {mode}"
    if mode == "none":
        return None
    try:
        art = _script("artwork")
        _, dpi, bleed = art.settings_of(state)
        if not _close(old[1], dpi):
            return f"artwork_dpi: {old[1]} → {dpi}"
        if not _close(old[2], bleed):
            return f"artwork_bleed_mm: {old[2]} → {bleed}"
        if was.get("source_hash") != art.source_hash(paths):
            return "the artwork source (UVs, colours or images) changed"
    except (UnfoldError, OSError) as err:
        return f"the artwork source cannot be read: {getattr(err, 'message', err)}"
    return None


# --------------------------------------------------------------------------
# status
# --------------------------------------------------------------------------

def _close(a, b, tol=1e-9) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return a == b


def _count_codes(items: list[dict]) -> dict:
    out: dict[str, int] = {}
    for w in items:
        out[w.get("code", "?")] = out.get(w.get("code", "?"), 0) + 1
    return out


def cmd_status(name: str) -> dict:
    paths = common.get_paths(name)
    state = common.load_state(paths)
    s = state["settings"]
    stale: list[dict] = []
    outstanding: list[dict] = []

    def add_stale(p: Path, reason: str) -> None:
        stale.append({"file": paths.rel(p), "reason": reason})

    def collect(source: str, items) -> None:
        for w in items or []:
            if isinstance(w, dict):
                outstanding.append({**w, "source": source})

    have = {k: getattr(paths, k).exists() for k in ("normalized", "mesh_report", "unfold", "layout", "unfold_preview", "pdf", "svg")}
    norm_hash = common.file_hash(paths.normalized) if have["normalized"] else None
    mesh_changed = bool(state.get("mesh_hash") and norm_hash and state["mesh_hash"] != norm_hash)

    report: dict = {}
    if have["mesh_report"]:
        try:
            report = common.read_json(paths.mesh_report)
        except UnfoldError:
            add_stale(paths.mesh_report, "unreadable")
        else:
            if norm_hash and report.get("mesh_hash") != norm_hash:
                add_stale(paths.mesh_report, "does not match normalized.obj")
            collect("mesh_report", report.get("warnings"))
            cx = report.get("complexity") or {}
            if cx.get("needs_decimation") and not report.get("decimation"):
                outstanding.append(warn("NEEDS_DECIMATION", "The model has too many faces; decimate it before unfolding.", source="mesh_report"))

    unfold: dict = {}
    unfold_fresh = False
    if have["unfold"]:
        try:
            unfold = common.read_json(paths.unfold)
        except UnfoldError:
            add_stale(paths.unfold, "unreadable")
        else:
            reasons = []
            if not have["normalized"]:
                reasons.append("normalized.obj is missing")
            elif unfold.get("mesh_hash") != norm_hash:
                reasons.append("mesh changed")
            us = unfold.get("settings") or {}
            for key in ("height_mm", "flap_width_mm", "fold_threshold_deg", "margin_mm"):
                if key in us and not _close(us[key], s.get(key)):
                    reasons.append(f"{key}: {us[key]} → {s.get(key)}")
            if "paper" in us and str(us["paper"]).lower() != str(s.get("paper")).lower():
                reasons.append(f"paper: {us['paper']} → {s.get('paper')}")
            if us.get("seam_source", "auto") != s.get("seam_source", "auto"):
                reasons.append(f"seam_source: {us.get('seam_source', 'auto')} → {s.get('seam_source', 'auto')}")
            planned = (unfold.get("stats") or {}).get("parts")
            if planned and bool(planned.get("uv")) != paths.uv_source.exists():
                # Mode "parts" works with and without UVs, but plans differently
                reasons.append("planned with UV seams that are gone" if planned.get("uv") else "planned without the UV seams there are now")
            if reasons:
                add_stale(paths.unfold, "; ".join(reasons))
            else:
                unfold_fresh = True
            collect("unfold", unfold.get("warnings"))

    layout: dict = {}
    layout_fresh = False
    if have["layout"]:
        try:
            layout = common.read_json(paths.layout)
        except UnfoldError:
            add_stale(paths.layout, "unreadable")
        else:
            reasons = []
            if not have["unfold"]:
                reasons.append("unfold.json is missing")
            elif not unfold_fresh:
                reasons.append("unfold.json is out of date")
            elif layout.get("unfold_hash") != common.file_hash(paths.unfold):
                reasons.append("does not match unfold.json")
            lp = (layout.get("paper") or {}).get("name")
            if lp and str(lp).lower() != str(s.get("paper")).lower():
                reasons.append(f"paper: {lp} → {s.get('paper')}")
            for key in ("margin_mm", "padding_mm"):
                if key in layout and not _close(layout[key], s.get(key)):
                    reasons.append(f"{key}: {layout[key]} → {s.get(key)}")
            if reasons:
                add_stale(paths.layout, "; ".join(reasons))
            else:
                layout_fresh = True
            collect("layout", layout.get("warnings"))

    pages = [p.get("number") for p in layout.get("pages", [])] if layout else []

    def older(target: Path, ref: Path) -> bool:
        return target.stat().st_mtime < ref.stat().st_mtime

    # unfold preview (drawn by /unfold) and page previews (drawn by /pack)
    unfold_preview_fresh = False
    if have["unfold"]:
        if not have["unfold_preview"]:
            stale.append({"file": paths.rel(paths.unfold_preview), "reason": "missing"})
        elif older(paths.unfold_preview, paths.unfold):
            add_stale(paths.unfold_preview, "older than unfold.json")
        else:
            unfold_preview_fresh = True
    pages_preview_fresh = bool(layout) and layout_fresh
    if layout:
        for n in pages:
            png = paths.page_png(int(n))
            if not png.exists():
                pages_preview_fresh = False
                stale.append({"file": paths.rel(png), "reason": "missing"})
            elif older(png, paths.layout):
                pages_preview_fresh = False
                add_stale(png, "older than layout.json")

    export_fresh = have["pdf"] and have["svg"]
    no_source = _artwork_source_problem(paths, state) if have["normalized"] else None
    artwork_problem = None
    if no_source:
        outstanding.append(no_source)
        artwork_problem = f"the artwork source cannot be used: {no_source['message']}"
    elif have["pdf"] or have["svg"]:
        artwork_problem = _artwork_export_problem(paths, state)
    for p in (paths.pdf, paths.svg):
        if p.exists() and have["layout"]:
            if not layout_fresh:
                add_stale(p, "layout is out of date")
                export_fresh = False
            elif older(p, paths.layout):
                add_stale(p, "older than layout.json")
                export_fresh = False
            elif artwork_problem:
                add_stale(p, artwork_problem)
                export_fresh = False
    if not have["layout"]:
        export_fresh = False

    if have["pdf"] and have["svg"]:
        stage = "exported"
    elif have["layout"]:
        stage = "packed"
    elif have["unfold"]:
        stage = "unfolded"
    elif have["normalized"]:
        stage = "prepared"
    else:
        stage = "new"

    n = name
    if not have["normalized"]:
        next_step = f"{SLASH['prepare']} {n}"
    elif no_source:     # before anything else: /export-pattern can only fail
        redo = no_source.get("reason") in ("stale", "invalid")
        next_step = f"{SLASH['prepare']} {n}" if redo else f"{SLASH['artwork']} {n} off"
    elif not unfold_fresh or not unfold_preview_fresh:
        next_step = f"{SLASH['unfold']} {n}"
    elif not layout_fresh or not pages_preview_fresh:
        next_step = f"{SLASH['layout']} {n}"
    elif not export_fresh:
        next_step = f"{SLASH['export']} {n}"
    elif stale:
        next_step = f"{SLASH['qa']} {n}"
    else:
        next_step = None  # everything fresh and exported
    qa_errors: dict[str, int] = {}
    if next_step is None:
        # Fresh files are not enough: a pattern that fails qa (e.g. PAIR_UNLABELED) is not ready.
        qa_sum = cmd_qa(name)["summary"]
        if not qa_sum["pass"]:
            qa_errors = {i["code"]: 0 for i in qa_sum["issues"] if i["severity"] == "error"}
            for i in qa_sum["issues"]:
                if i["severity"] == "error":
                    qa_errors[i["code"]] += 1
            next_step = f"{SLASH['qa']} {n}"
    ready = next_step is None

    ov = state["overrides"]
    stale_locks = sum(1 for w in layout.get("warnings", []) if isinstance(w, dict) and w.get("code") == "LOCK_STALE") if layout else 0
    summary = {
        "stage": stage,
        "settings": s,
        "pages": len(pages) if layout else 0,
        "islands": len(unfold.get("islands", [])) if unfold else 0,
        "pairs": len(unfold.get("pairs", [])) if unfold else 0,
        "faces": (unfold.get("stats") or {}).get("faces") if unfold else report.get("faces"),
        "seam_source": s.get("seam_source", "auto"),
        "artwork": s.get("artwork", "none"),
        "overrides": {"edges": len(ov["edges"]), "flaps": len(ov["flaps"]), "islands": len(ov["islands"]), "stale_locks": stale_locks},
        "mesh_changed": mesh_changed,
        "stale": stale,
        "warning_counts": _count_codes(outstanding),
        "next_step": next_step,
        "ready_to_print": ready,
    }
    charts = (unfold.get("stats") or {}).get("charts") if unfold else None
    if charts:
        summary["charts"] = {k: charts.get(k) for k in ("source", "merged", "released_seams")}
    parts = (unfold.get("stats") or {}).get("parts") if unfold else None
    if parts:
        summary["parts"] = {k: parts.get(k) for k in ("planned", "darts", "uv")}
    if qa_errors:
        summary["qa_errors"] = qa_errors
        summary["message"] = "Exported, but QA still reports errors; do not print yet. Run /qa to see the fix commands."
    if no_source:
        summary["message"] = f"Artwork is on, but it cannot be printed, so export will fail. {no_source['message']}"
    if ready:
        summary["message"] = "The pattern is ready to print (print at 100%, then measure the 50 mm ruler)."
    files = [paths.rel(getattr(paths, k)) for k, v in have.items() if v]
    return {"project": name, "summary": summary, "warnings": outstanding, "files": files}


# --------------------------------------------------------------------------
# show
# --------------------------------------------------------------------------

def _r(x, nd=3):
    return round(float(x), nd) if isinstance(x, (int, float)) else x


def cmd_show(name: str, what: list[str], show_all: bool = False, offset: int = 0, limit: int | None = None) -> dict:
    paths = common.get_paths(name)
    if not paths.unfold.exists():
        raise UnfoldError("NOT_UNFOLDED", "work/unfold.json is missing; run /unfold first.")
    unfold = common.read_json(paths.unfold)
    layout = common.read_json(paths.layout) if paths.layout.exists() else None
    edges = {e["id"]: e for e in unfold.get("edges", [])}
    pairs = {p["id"]: p for p in unfold.get("pairs", [])}
    islands = {i["id"]: i for i in unfold.get("islands", [])}
    places = {p["island"]: p for p in (layout or {}).get("placements", [])}

    def pair_islands(p: dict) -> list[str]:
        return [s["island"] for s in p.get("sides", [])]

    def edge_rec(e: dict) -> dict:
        isl: list[str] = []
        for s in e.get("sides", []):
            if s["island"] not in isl:
                isl.append(s["island"])
        return {
            "kind": "edge", "id": e["id"], "edge_kind": e.get("kind"), "fold": e.get("fold"),
            "angle_deg": _r(e.get("angle_deg")), "length_mm": _r(e.get("length_mm")), "pair": e.get("pair"),
            "override": e.get("override"), "cut_reason": e.get("cut_reason"), "islands": isl,
        }

    def pair_rec(p: dict) -> dict:
        fl = p.get("flap") or {}
        return {
            "kind": "pair", "id": p["id"], "edge": p.get("edge"), "fold": p.get("fold"),
            "angle_deg": _r(p.get("angle_deg")), "length_mm": _r(p.get("length_mm")), "islands": pair_islands(p),
            "cut_reason": (edges.get(p.get("edge")) or {}).get("cut_reason"),
            "flap": {
                "island": fl.get("island"), "hidden": fl.get("hidden"), "flipped": fl.get("flipped"),
                "height_mm": _r(fl.get("height_mm")), "overlaps": fl.get("overlaps", []),
                **({"auto_hidden": True} if fl.get("auto_hidden") else {}),
            } if fl else None,
        }

    def island_rec(i: dict) -> dict:
        iid = i["id"]
        bb = i.get("bbox") or [0, 0, 0, 0]
        mine, neigh = [], {}
        for p in unfold.get("pairs", []):
            isl = pair_islands(p)
            if iid in isl:
                mine.append(p["id"])
                for o in isl:
                    if o != iid:
                        neigh.setdefault(o, []).append(p["id"])
        rec = {
            "kind": "island", "id": iid, "faces": len(i.get("faces", [])), "area_mm2": _r(i.get("area_mm2")),
            "size_mm": [_r(bb[2] - bb[0]), _r(bb[3] - bb[1])], "pairs": mine, "neighbours": neigh,
        }
        pl = places.get(iid)
        if pl:
            for k in ("page", "x", "y", "w", "h", "rotation", "locked"):
                if k in pl:
                    rec[k] = _r(pl[k]) if k not in ("page", "locked") else pl[k]
        return rec

    items: list[dict] = []
    for w in what:
        key = w.strip().lower()
        if key == "pairs":
            items += [pair_rec(p) for p in pairs.values()]
        elif key == "islands":
            items += [island_rec(i) for i in islands.values()]
        elif key == "folds":
            items += [edge_rec(e) for e in edges.values() if e.get("kind") == "fold" and e.get("visible")]
        else:
            try:
                nid = common.normalize_id(w)
            except UnfoldError:
                raise UnfoldError("ID_NOT_FOUND", f"Unrecognised '{w}' (use E012, P003, I2, pairs, islands, folds).", {"id": w}) from None
            table, fn = {"E": (edges, edge_rec), "P": (pairs, pair_rec), "I": (islands, island_rec)}[nid[0]]
            if nid not in table:
                raise UnfoldError("ID_NOT_FOUND", f"{nid} is not in unfold.json.", {"id": nid})
            items.append(fn(table[nid]))
    total = len(items)
    offset = max(0, int(offset or 0))
    if show_all:
        page = items[offset:]
    else:
        cap = SHOW_MAX_ITEMS if limit is None else max(1, int(limit))
        page = items[offset:offset + cap]
    summary = {"items": page, "total": total, "shown": len(page), "offset": offset}
    if offset + len(page) < total:
        summary["truncated"] = True
        summary["next_offset"] = offset + len(page)
        summary["hint"] = f"{total - offset - len(page)} more items: add --all, or --offset {offset + len(page)}."
    return {"project": name, "summary": summary, "warnings": [], "files": []}


# --------------------------------------------------------------------------
# qa
# --------------------------------------------------------------------------

class _Issues:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, severity: str, code: str, message: str, suggestion: str | None = None, **ids) -> None:
        d = {"severity": severity, "code": code, "message": message}
        d.update({k: v for k, v in ids.items() if v is not None})
        if suggestion:
            d["suggestion"] = suggestion
        self.items.append(d)


def _tri_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(ln > 0, ln, 1.0)


def _interior_angles(ring: np.ndarray) -> np.ndarray:
    """Interior angle (deg) at every vertex of a ring whose material lies to the left of travel."""
    prev = np.roll(ring, 1, axis=0)
    nxt = np.roll(ring, -1, axis=0)
    d_in = ring - prev
    d_out = nxt - ring
    turn = np.arctan2(d_in[:, 0] * d_out[:, 1] - d_in[:, 1] * d_out[:, 0], (d_in * d_out).sum(axis=1))
    return np.degrees(np.pi - turn) % 360.0


def _clip_convex(subject: np.ndarray, clip: np.ndarray) -> np.ndarray:
    """Sutherland-Hodgman clip of convex CCW ``subject`` by convex CCW ``clip``."""
    out = [tuple(p) for p in subject]
    n = len(clip)
    for i in range(n):
        a, b = clip[i], clip[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        inp, out = out, []
        if not inp:
            break
        for k in range(len(inp)):
            cur, prv = inp[k], inp[k - 1]
            dc = ex * (cur[1] - a[1]) - ey * (cur[0] - a[0])
            dp = ex * (prv[1] - a[1]) - ey * (prv[0] - a[0])
            if dc >= 0:
                if dp < 0:
                    t = dp / (dp - dc)
                    out.append((prv[0] + t * (cur[0] - prv[0]), prv[1] + t * (cur[1] - prv[1])))
                out.append(cur)
            elif dp >= 0:
                t = dp / (dp - dc)
                out.append((prv[0] + t * (cur[0] - prv[0]), prv[1] + t * (cur[1] - prv[1])))
    return np.asarray(out, dtype=float).reshape(-1, 2)


def _ccw(poly: np.ndarray) -> np.ndarray:
    x, y = poly[:, 0], poly[:, 1]
    return poly if 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) >= 0 else poly[::-1]


def _convex_overlap_area(P, Q, tol: float = OVERLAP_DEPTH_TOL_MM) -> float:
    """Overlap area of two convex polygons; 0 unless they interpenetrate by more than ``tol`` mm.

    Separating-axis test with a tolerance first, so polygons that merely share an
    edge (with float noise) never report a spurious area; the area itself comes from an
    exact convex clip, not from a general polygon overlay.
    """
    P = _ccw(np.asarray(P, dtype=float).reshape(-1, 2))
    Q = _ccw(np.asarray(Q, dtype=float).reshape(-1, 2))
    for poly in (P, Q):
        edge = np.roll(poly, -1, axis=0) - poly
        ln = np.hypot(edge[:, 0], edge[:, 1])
        for e, l in zip(edge, ln):
            if l < 1e-12:
                continue
            axis = np.array([e[1], -e[0]]) / l
            pp, qq = P @ axis, Q @ axis
            if min(pp.max(), qq.max()) - max(pp.min(), qq.min()) <= tol:
                return 0.0
    clipped = _clip_convex(P, Q)
    if len(clipped) < 3:
        return 0.0
    x, y = clipped[:, 0], clipped[:, 1]
    return abs(0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _mean_widths(et: common.EdgeTable, tri_pts: dict[int, np.ndarray], island_tris: dict[str, list[int]]) -> dict[str, float]:
    """Island -> 2 × face area / outline perimeter, mm: about the width of a long strip.

    An edge is on the outline unless two faces of the island meet there on paper.
    """
    island_of = {f: iid for iid, faces in island_tris.items() for f in faces if f in tri_pts}
    perimeter = {iid: 0.0 for iid in island_tris}
    for ef in et.edge_faces:
        ends = [(island_of[f], tri_pts[f][i], tri_pts[f][(i + 1) % 3]) for f, i in ef if f in island_of]
        if (len(ef) == 2 and len(ends) == 2 and ends[0][0] == ends[1][0]
                and np.abs(ends[0][1] - ends[1][2]).max() <= LEN_TOL_MM
                and np.abs(ends[0][2] - ends[1][1]).max() <= LEN_TOL_MM):
            continue
        for iid, a, b in ends:
            perimeter[iid] += float(np.hypot(*(b - a)))
    area = {iid: 0.0 for iid in island_tris}
    for f, iid in island_of.items():
        (ax, ay), (bx, by), (cx, cy) = tri_pts[f]
        area[iid] += abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / 2.0
    return {iid: 2.0 * area[iid] / per for iid, per in perimeter.items() if per > 0}


def _height_limit(V: np.ndarray, F: np.ndarray, settings: dict, height: float) -> float:
    """``height`` if unfold accepts every face at that height, else the largest height it accepts.

    Asks unfold's own check, because that is what the suggested command will run into.
    """
    unfold = _script("unfold")
    x0, y0, x1, y1 = common.printable_rect(settings["paper"], float(settings["margin_mm"]))
    try:
        geo = unfold.Geometry(V, F, height / float(np.ptp(V[:, 2])))
        unfold._check_single_faces(geo, unfold.Sheet(x1 - x0, y1 - y0, float(settings["flap_width_mm"])), height)
    except UnfoldError as err:
        return float(err.details.get("max_height_mm") or 0.0)
    return height


def _flap_overlaps(tri_pts: dict[int, np.ndarray], island_tris: dict[str, list[int]],
                   flaps: dict[str, tuple[str, np.ndarray]]) -> list[tuple[str, int | None, str | None]]:
    """[(pair, face, None) | (pair, None, other pair)] for visible flaps ``pair -> (island, polygon)``.

    One entry per flap that covers faces of its island, one per two flaps that cover each other.
    """
    boxes = {pid: (*pts.min(axis=0), *pts.max(axis=0)) for pid, (_, pts) in flaps.items()}
    face_boxes = {f: (*pts.min(axis=0), *pts.max(axis=0)) for f, pts in tri_pts.items()}

    def apart(p, q) -> bool:
        return p[0] > q[2] or q[0] > p[2] or p[1] > q[3] or q[1] > p[3]

    found: list[tuple[str, int | None, str | None]] = []
    for pid, (iid, pts) in flaps.items():
        for f in island_tris.get(iid, []):
            if (f in tri_pts and not apart(boxes[pid], face_boxes[f])
                    and _convex_overlap_area(pts, tri_pts[f]) > common.EPS_AREA_MM2):
                found.append((pid, f, None))
                break
    items = list(flaps.items())
    for x, (p1, (i1, pts1)) in enumerate(items):
        for p2, (i2, pts2) in items[x + 1:]:
            if i1 == i2 and not apart(boxes[p1], boxes[p2]) and _convex_overlap_area(pts1, pts2) > common.EPS_AREA_MM2:
                found.append((p1, None, p2))
    return found


class _CachedSolution:
    """Stands in for the path of unfold_cache.json: readable, but there is no file to write to."""

    def __init__(self, data: bytes):
        self.read_bytes = lambda: data


class _Trials:
    """Tries an edit in memory, so that qa only suggests edits that help.  Writes nothing.

    ``unfold.compute`` has no side effects; its slow part, the automatic solution, is taken from
    the cache unfold.run left behind.  Without that cache, or if the cache does not reproduce the
    current unfold.json, nothing is tried (``ready`` is False) and suggestions stay conditional.
    """

    def __init__(self, paths: common.ProjectPaths, state: dict, unfold: dict, V: np.ndarray, F: np.ndarray):
        self.state, self.V, self.F = state, V, F
        self.left = QA_MAX_TRIALS
        self.ready = False
        self.mod = _script("unfold")
        self.mesh_hash = common.file_hash(paths.normalized)
        try:
            cached = common.read_json(paths.work / self.mod.CACHE_NAME)
            mode = state["settings"].get("seam_source", "auto")
            # Mode "parts" does without UVs when there are none; the others fail, as unfold.run does
            self.uv = (common.read_json(paths.uv_source)
                       if mode != "auto" and (mode != "parts" or paths.uv_source.exists()) else None)
            # Any other solution would have to be computed, which is too slow here.  The code version
            # may differ, though: what counts is that the result matches unfold.json.
            if {k: v for k, v in cached["key"].items() if k != "code"} != self._cache_key(float(unfold["scale"])):
                return
            cached["key"]["code"] = self.mod._code_version()
            self.cache = _CachedSolution(json.dumps(cached).encode())
            now = self._compute(state)
        except (UnfoldError, KeyError, TypeError, ValueError, AttributeError):
            return      # missing, damaged or foreign cache
        self.ready = all(now[k] == unfold.get(k) for k in ("mesh_hash", "scale", "islands", "pairs"))
        self.before = self._score(now)

    def _cache_key(self, scale: float) -> dict:
        """What unfold.compute asks its cache for, without the code version."""
        st = self.state["settings"]
        mode = st.get("seam_source", "auto")
        key = {"mesh_hash": self.mesh_hash, "paper": st["paper"], "seam_source": mode,
               **{k: float(st[k]) for k in ("height_mm", "flap_width_mm", "fold_threshold_deg", "margin_mm")}}
        if mode != "auto":
            geo = self.mod.Geometry(self.V, self.F, scale)
            key.update(self.mod.seam_plan(geo, self.uv, self.mesh_hash, mode)[3])
        return key

    def _compute(self, state: dict) -> dict:
        return self.mod.compute(self.V, self.F, copy.deepcopy(state), self.mesh_hash, self.cache, self.uv)

    @staticmethod
    def _score(u: dict) -> tuple[list, int, int]:
        """(flap overlaps, islands, seams without a visible flap), measured on the 2D geometry."""
        tris = {isl["id"]: [t["face"] for t in isl["triangles"]] for isl in u["islands"]}
        pts = {t["face"]: np.asarray(t["points"], dtype=float) for isl in u["islands"] for t in isl["triangles"]}
        flaps = {p["id"]: (p["flap"]["island"], np.asarray(p["flap"]["polygon"], dtype=float))
                 for p in u["pairs"] if not p["flap"]["hidden"]}
        return _flap_overlaps(pts, tris, flaps), len(tris), len(u["pairs"]) - len(flaps)

    def helps(self, pair: dict, action: str) -> bool | None:
        """Does ``flip`` or ``join`` of this pair leave fewer overlaps at no other cost?  None: not tried."""
        if not self.ready or self.left <= 0:
            return None
        self.left -= 1
        st = copy.deepcopy(self.state)
        if action == "join":
            st["overrides"]["edges"][pair["edge"]] = "force_join"
        else:
            key = pair.get("key") or pair["edge"]
            cur = st["overrides"]["flaps"].get(key) or {}
            _set_flap(st, key, not cur.get("flip_side", False), bool(cur.get("hidden", False)))
        try:
            overlaps, islands, bare = self._score(self._compute(st))
        except UnfoldError:
            return False
        if action == "flip" and any(pair["id"] in (p, q) for p, _, q in overlaps):
            return False
        return len(overlaps) < len(self.before[0]) and islands <= self.before[1] and bare <= self.before[2]


def _flap_suggestion(name: str, pairs: list[dict], trials: _Trials | None, roomier: str | None) -> str:
    """What to do about a flap (or two flaps) covering something: an edit that was tried and helps,
    else a larger model, worded as the unchecked hope it is.  ``roomier``: that /unfold command."""
    untried = False
    for action in ("flip", "join"):
        for p in pairs:
            helps = trials.helps(p, action) if trials else None
            if helps:
                return f"{SLASH['flap']} {name} flip {p['id']}" if action == "flip" else f"{SLASH['seam']} {name} join {p['edge']}"
            untried |= helps is None
    if untried:
        text = "flipping or joining was not checked"
        join = f"; or, if the join is possible: {SLASH['seam']} {name} join {pairs[0]['edge']}"
    else:
        text, join = "neither flipping nor joining clears it", ""
    if roomier:
        return f"{roomier} may leave room for the flap ({text}; the height is not checked either){join}"
    return f"Cut the face complete and trim the flap where they overlap ({text}){join}"


def _fresh_labels(paths: common.ProjectPaths) -> dict | None:
    """work/labels.json if it belongs to the current layout.json, else None."""
    if not (paths.labels.exists() and paths.layout.exists()):
        return None
    try:
        labels = common.read_json(paths.labels)
    except UnfoldError:
        return None
    fresh = isinstance(labels, dict) and labels.get("layout_hash") == common.file_hash(paths.layout)
    return labels if fresh else None


def _labelled_islands(labels: dict) -> set[str]:
    return {iid for pg in (labels.get("pages") or {}).values()
            for iid, ok in ((pg or {}).get("islands") or {}).items() if ok}


def _check_labels(labels: dict | None, unfold: dict, name: str, iss: "_Issues", thin: set[str]) -> None:
    """Every pair must show its ID on at least one side (both, between islands); every island its ID.

    ``thin``: islands already reported as ISLAND_TOO_THIN; their missing labels are not news.
    """
    if labels is None:
        iss.add("info", "LABELS_NOT_RENDERED", "No printed labels match the current layout (work/labels.json missing or out of date); labels were not checked.",
                f"{SLASH['layout']} {name}")
        return
    pair_sides: dict[str, list[bool]] = {}
    island_ok = _labelled_islands(labels)
    for pg in (labels.get("pages") or {}).values():
        for pid, rec in ((pg or {}).get("pairs") or {}).items():
            flags = list((rec or {}).get("sides") or [])
            cur = pair_sides.setdefault(pid, [False, False])
            for k, v in enumerate(flags[:2]):
                cur[k] = cur[k] or bool(v)
    for p in unfold.get("pairs", []):
        pid, eid = p["id"], p.get("edge")
        flags = pair_sides.get(pid, [False, False])
        sides = p.get("sides", [])
        if all(flags):
            continue
        length = float(p.get("length_mm") or 0.0)
        sug = f"{SLASH['unfold']} {name} --height <larger>"
        if length < 10.0 and eid:
            sug += f"; or join the short edge: {SLASH['seam']} {name} join {eid}"
        isl = [s_.get("island") for s_ in sides]
        if not any(flags):
            if isl and set(isl) <= thin:
                continue
            iss.add("error", "PAIR_UNLABELED", f"{pid} (edge {eid}, {length:.2f} mm long) has no printed ID on either side.", sug,
                    pair=pid, edge=eid, islands=isl)
        else:
            missing = [k for k, v in enumerate(flags) if not v]
            same = len(isl) == 2 and isl[0] == isl[1]
            iss.add("info" if same else "warning", "PAIR_HALF_LABELED",
                    f"{pid} is missing its ID on one side ({'same island' if same else 'between two different islands'}).", None if same else sug,
                    pair=pid, edge=eid, islands=isl, missing_side=missing[0])
    for isl in unfold.get("islands", []):
        if isl["id"] not in island_ok and isl["id"] not in thin:
            iss.add("error", "ISLAND_UNLABELED", f"Island {isl['id']} has no printed ID.",
                    f"{SLASH['unfold']} {name} --height <larger>", island=isl["id"])


def cmd_qa(name: str, trials: bool = False) -> dict:
    """``trials``: try edits in memory to find suggestions for overlapping flaps (up to a few seconds)."""
    import shapely
    import shapely.affinity
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree

    paths = common.get_paths(name)
    V, F = common.load_normalized(paths)  # NOT_PREPARED
    if not paths.unfold.exists():
        raise UnfoldError("NOT_UNFOLDED", "work/unfold.json is missing; run /unfold first.")
    unfold = common.read_json(paths.unfold)
    layout = common.read_json(paths.layout) if paths.layout.exists() else None
    state = common.load_state(paths)
    iss = _Issues()
    eps = common.EPS_AREA_MM2

    norm_hash = common.file_hash(paths.normalized)
    if unfold.get("mesh_hash") != norm_hash:
        iss.add("error", "UNFOLD_STALE", "unfold.json does not match the current normalized.obj.", f"{SLASH['unfold']} {name}")
    scale = float(unfold.get("scale") or 0.0)
    if not scale > 0:
        iss.add("error", "BAD_SCALE", f"Invalid scale: {unfold.get('scale')!r}.")
        scale = 1.0
    thr = float((unfold.get("settings") or {}).get("fold_threshold_deg", state["settings"]["fold_threshold_deg"]))
    zext = float(V[:, 2].max() - V[:, 2].min()) if len(V) else 0.0
    h_mm = (unfold.get("settings") or {}).get("height_mm")
    if zext > 0 and h_mm and abs(h_mm / zext - scale) > 1e-6 * max(1.0, scale):
        iss.add("warning", "SCALE_VS_HEIGHT", f"scale={scale:g} does not equal height_mm / Z height = {h_mm / zext:g}.")

    et = common.edge_table(F)
    nF = len(F)
    normals = _tri_normals(V, F)
    area3 = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) if nF else np.zeros(0)

    # ---- triangles: coverage, vertices, orientation, area, edge lengths
    tri_pts: dict[int, np.ndarray] = {}
    island_tris: dict[str, list[int]] = {}
    for isl in unfold.get("islands", []):
        iid = isl["id"]
        listed = sorted(int(f) for f in isl.get("faces", []))
        got = []
        for tri in isl.get("triangles", []):
            f = int(tri["face"])
            got.append(f)
            if not (0 <= f < nF):
                iss.add("error", "TRIANGLE_FACE_RANGE", f"A triangle references face {f}, which is out of range.", island=iid, face=f)
                continue
            pts = np.asarray(tri["points"], dtype=float).reshape(3, 2)
            if f in tri_pts:
                iss.add("error", "FACE_DUPLICATE", f"Face {f} appears more than once.", island=iid, face=f)
            tri_pts[f] = pts
            if [int(v) for v in tri["vertices"]] != [int(v) for v in F[f]]:
                iss.add("error", "TRIANGLE_VERTICES", f"Vertices of face {f} do not match normalized.obj.", island=iid, face=f)
            a2 = 0.5 * ((pts[1, 0] - pts[0, 0]) * (pts[2, 1] - pts[0, 1]) - (pts[1, 1] - pts[0, 1]) * (pts[2, 0] - pts[0, 0]))
            a3 = area3[f] * scale * scale
            if a2 <= 0:
                iss.add("error", "TRIANGLE_ORIENTATION", f"Face {f} is flipped/degenerate in 2D (signed area {a2:.6g}).", island=iid, face=f)
            if abs(abs(a2) - a3) > 1e-4 * a3 + eps:
                iss.add("error", "AREA_MISMATCH", f"Face {f}: 2D area {abs(a2):.6g} ≠ 3D×scale² {a3:.6g} mm².", island=iid, face=f)
            for k in range(3):
                l2 = float(np.linalg.norm(pts[(k + 1) % 3] - pts[k]))
                l3 = float(np.linalg.norm(V[F[f][(k + 1) % 3]] - V[F[f][k]])) * scale
                if abs(l2 - l3) > LEN_TOL_MM:
                    iss.add("error", "EDGE_LENGTH", f"Face {f} edge {k}: 2D {l2:.6f} ≠ 3D×scale {l3:.6f} mm.", island=iid, face=f)
        island_tris[iid] = got
        if sorted(got) != listed:
            iss.add("error", "ISLAND_FACES_MISMATCH", f"The faces list of island {iid} does not match its triangles.", island=iid)
    missing = sorted(set(range(nF)) - set(tri_pts))
    if missing:
        iss.add("error", "FACE_MISSING", f"{len(missing)} faces are in no island (e.g. {missing[:5]}).", faces=missing[:20])

    # ---- edges: table, length, fold sign/angle (recomputed from the mesh)
    edges = unfold.get("edges", [])
    by_id = {e["id"]: e for e in edges}
    if len(edges) != len(et.ids):
        iss.add("error", "EDGE_COUNT", f"unfold.json has {len(edges)} edges, the mesh has {len(et.ids)}.")
    registry_pairs = set((state.get("pair_registry") or {}).values())
    id_index = {eid: k for k, eid in enumerate(et.ids)}
    for e in edges:
        eid = e["id"]
        if eid not in id_index:
            iss.add("error", "EDGE_UNKNOWN", f"Edge {eid} is not in the mesh edge table.", edge=eid)
            continue
        k = id_index[eid]
        a, b = (int(x) for x in et.edges[k])
        if [int(x) for x in e.get("vertices", [])] != [a, b]:
            iss.add("error", "EDGE_VERTICES", f"Edge {eid}: vertices {e.get('vertices')} ≠ ({a}, {b}).", edge=eid)
        elen = float(np.linalg.norm(V[a] - V[b])) * scale
        if abs(e.get("length_mm", -1) - elen) > LEN_TOL_MM:
            iss.add("error", "EDGE_LENGTH_REPORTED", f"Edge {eid}: length_mm {e.get('length_mm')} ≠ {elen:.6f}.", edge=eid)
        ef = et.edge_faces[k]
        sides = e.get("sides", [])
        if len(ef) in (1, 2) and sorted(s["face"] for s in sides) != sorted(f for f, _ in ef):
            iss.add("error", "SIDE_FACE_MISMATCH", f"Edge {eid}: the faces in sides do not match the mesh.", edge=eid)
        for s in sides:
            f = int(s["face"])
            loc = next((l for ff, l in ef if ff == f), None)
            if loc is None or f not in tri_pts:
                continue
            p0, p1 = tri_pts[f][loc], tri_pts[f][(loc + 1) % 3]
            if np.abs(np.asarray(s["a"]) - p0).max() > COORD_TOL_MM or np.abs(np.asarray(s["b"]) - p1).max() > COORD_TOL_MM:
                iss.add("error", "SIDE_COORD_MISMATCH", f"Edge {eid}: the a→b coordinates of face {f} do not match the triangle (wrong CCW direction?).", edge=eid, island=s.get("island"))
        kind = e.get("kind")
        if kind == "fold" and len(sides) == 2:
            s0, s1 = sides
            same = (s0["island"] == s1["island"]
                    and np.abs(np.asarray(s0["a"]) - np.asarray(s1["b"])).max() <= 1e-6
                    and np.abs(np.asarray(s0["b"]) - np.asarray(s1["a"])).max() <= 1e-6)
            if not same:
                iss.add("error", "FOLD_NOT_JOINED", f"Edge {eid} is a fold but its two sides do not coincide in 2D.", edge=eid)
        if kind == "seam" and not e.get("pair"):
            iss.add("error", "SEAM_NO_PAIR", f"Edge {eid} is a seam but has no pair.", edge=eid)
        if kind == "seam" and e.get("pair") and registry_pairs and e["pair"] not in registry_pairs:
            iss.add("warning", "PAIR_NOT_REGISTERED", f"{e['pair']} is not in the pair_registry of state.json.", edge=eid, pair=e["pair"])
        if len(ef) == 2:
            f0, f1 = ef[0][0], ef[1][0]
            n0, n1 = normals[f0], normals[f1]
            ang = math.degrees(math.acos(max(-1.0, min(1.0, float(n0 @ n1)))))
            mid = 0.5 * (V[a] + V[b])
            d = float((V[F[f1]].mean(axis=0) - mid) @ n0)
            if abs(e.get("angle_deg", -1) - ang) > ANGLE_TOL_DEG:
                iss.add("error", "ANGLE_MISMATCH", f"Edge {eid}: angle_deg {e.get('angle_deg')} ≠ {ang:.4f}.", edge=eid)
            if abs(ang - thr) > 1e-6:
                exp_fold = "flat" if ang < thr else ("mountain" if d < 0 else "valley")
                if e.get("fold") != exp_fold:
                    iss.add("error", "FOLD_MISMATCH", f"Edge {eid}: fold={e.get('fold')} but recomputed as {exp_fold} (angle {ang:.2f}°).", edge=eid)
                if bool(e.get("visible")) != (exp_fold != "flat"):
                    iss.add("error", "VISIBLE_MISMATCH", f"Edge {eid}: visible={e.get('visible')} does not match fold={exp_fold}.", edge=eid)
            if abs(d) > 1e-12 and "dihedral_deg" in e:
                exp_d = 180.0 - ang if d < 0 else 180.0 + ang
                if abs(e["dihedral_deg"] - exp_d) > ANGLE_TOL_DEG:
                    iss.add("error", "DIHEDRAL_MISMATCH", f"Edge {eid}: dihedral_deg {e['dihedral_deg']} ≠ {exp_d:.4f}.", edge=eid)

    # ---- islands too thin to fold or label
    settings = {**state["settings"], **(unfold.get("settings") or {})}
    height = float(settings["height_mm"])
    thin: set[str] = set()
    labels = _fresh_labels(paths)
    bare = set(island_tris) - _labelled_islands(labels) if labels else set()
    for iid, width in (_mean_widths(et, tri_pts, island_tris) if bare else {}).items():
        if iid not in bare or width >= THIN_ISLAND_MM:
            continue
        thin.add(iid)
        need = math.ceil(height * THIN_ISLAND_MM / width) if width > 0 else math.inf
        goal = math.ceil(height * THIN_ISLAND_MM * THIN_HEIGHT_RESERVE / width) if width > 0 else math.inf
        limit = _height_limit(V, F, settings, goal) if goal < math.inf else 0.0
        if need <= limit:
            sug = f"{SLASH['unfold']} {name} --height {min(goal, math.floor(limit))}"
        else:
            mine = set(island_tris[iid])
            whole = all(len({f in mine for f, _ in ef}) == 1 for ef in et.edge_faces)
            sug = f"Thicken or remove this {'body' if whole else 'part'} in the source model, then import it again with /new-model"
            if limit > 0:
                sug += f" (it needs a height of {need} mm, but the largest face only fits the page up to {limit:g} mm)"
        iss.add("error", "ISLAND_TOO_THIN",
                f"Island {iid} is only {width:.2f} mm wide on average (< {THIN_ISLAND_MM:g}): too thin to fold or to carry its ID.",
                sug, island=iid, width_mm=round(width, 3))

    # ---- pairs and flaps
    def tiny_sug(pid: str, eid: str) -> str | None:
        if {s["island"] for s in pair_by_id[pid]["sides"]} <= thin:
            return None     # nothing helps there but the fix for ISLAND_TOO_THIN
        # Never suggest hiding: that would remove the only glue tab of the seam.
        return (f"Increase --flap-width or --height (for example {SLASH['unfold']} {name} --height <larger>); "
                f"or join the edge if possible: {SLASH['seam']} {name} join {eid}")
    flap_pts: dict[str, np.ndarray] = {}
    pair_by_id = {p["id"]: p for p in unfold.get("pairs", [])}
    flap_polys: dict[str, tuple[str, str, Polygon]] = {}  # pair -> (island, edge, polygon) for visible flaps
    for p in unfold.get("pairs", []):
        pid, eid = p["id"], p.get("edge")
        sides = p.get("sides", [])
        if len(sides) != 2:
            iss.add("error", "PAIR_SIDES", f"{pid}: exactly 2 sides are required, found {len(sides)}.", pair=pid, edge=eid)
            continue
        lens = [float(np.linalg.norm(np.asarray(s["b"]) - np.asarray(s["a"]))) for s in sides]
        ref = by_id.get(eid)
        want = ref["length_mm"] if ref else p.get("length_mm", lens[0])
        if abs(lens[0] - lens[1]) > LEN_TOL_MM or any(abs(l - want) > LEN_TOL_MM for l in lens):
            iss.add("error", "PAIR_LENGTH_MISMATCH", f"{pid}: the two glue edges are {lens[0]:.4f} and {lens[1]:.4f} mm long (edge {want:.4f}).", pair=pid, edge=eid)
        if ref is None or ref.get("kind") != "seam":
            iss.add("error", "PAIR_EDGE_KIND", f"{pid}: edge {eid} is not a seam.", pair=pid, edge=eid)
        elif ref.get("fold") != p.get("fold"):
            iss.add("warning", "PAIR_FOLD_MISMATCH", f"{pid}: fold {p.get('fold')} ≠ edge {ref.get('fold')}.", pair=pid, edge=eid)
        fl = p.get("flap")
        if not fl:
            iss.add("error", "PAIR_NO_FLAP", f"{pid}: flap object missing (every pair must have exactly one).", pair=pid, edge=eid)
            continue
        poly_pts = np.asarray(fl["polygon"], dtype=float).reshape(-1, 2)
        side = sides[int(fl["side"])]
        a, b = np.asarray(side["a"], float), np.asarray(side["b"], float)
        if np.abs(poly_pts[0] - a).max() > 1e-6 or np.abs(poly_pts[1] - b).max() > 1e-6:
            iss.add("error", "FLAP_BASE_MISMATCH", f"{pid}: the flap base does not coincide with the edge of {side['island']}.", pair=pid, edge=eid, island=side["island"])
        cen = poly_pts.mean(axis=0)
        if float((b - a)[0] * (cen - a)[1] - (b - a)[1] * (cen - a)[0]) >= 0:
            iss.add("error", "FLAP_INWARD", f"{pid}: the flap lies on the inside of the face (it must point outward).", f"{SLASH['flap']} {name} flip {pid}", pair=pid, edge=eid, island=side["island"])
        if fl.get("island") != side["island"] or fl.get("face") != side["face"]:
            iss.add("error", "FLAP_SIDE_MISMATCH", f"{pid}: the flap's island/face does not match side {fl['side']}.", pair=pid, edge=eid)
        hgt = float(fl.get("height_mm", 0.0))
        if not fl.get("hidden"):
            if hgt < TINY_FLAP_MM:
                iss.add("warning", "TINY_FLAP", f"{pid}: the flap is only {hgt:.2f} mm tall, hard to glue.", tiny_sug(pid, eid), pair=pid, edge=eid, island=side["island"])
            if len(poly_pts) >= 4:
                base = float(np.linalg.norm(poly_pts[1] - poly_pts[0]))
                top = float(np.linalg.norm(poly_pts[2] - poly_pts[3]))
                if base > 0 and top < 0.3 * base - 1e-6:
                    iss.add("warning", "TINY_FLAP", f"{pid}: the flap tip is only {100 * top / base:.0f}% of its base.", tiny_sug(pid, eid), pair=pid, edge=eid, island=side["island"])
            poly = Polygon(poly_pts)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.area > 0:
                flap_polys[pid] = (side["island"], eid, poly)
                flap_pts[pid] = poly_pts

    # ---- narrow corners on island outlines
    for isl in unfold.get("islands", []):
        for ring in isl.get("outline", []):
            r = np.asarray(ring, dtype=float).reshape(-1, 2)
            if len(r) < 3:
                continue
            ang = _interior_angles(r)
            for k in np.nonzero((ang > 0.0) & (ang < NARROW_CORNER_DEG))[0]:
                iss.add("warning", "NARROW_CORNER", f"Island {isl['id']}: sharp corner {ang[k]:.1f}° at ({r[k][0]:.2f}, {r[k][1]:.2f}) mm, hard to fold/cut.",
                        f"{SLASH['seam']} {name} join <edge> (join some edges) or reduce the face count", island=isl["id"],
                        angle_deg=round(float(ang[k]), 2), at=[round(float(r[k][0]), 3), round(float(r[k][1]), 3)])

    # ---- short edges (anything visible: seam, boundary, visible fold)
    for e in edges:
        k = id_index.get(e["id"])
        if k is None:
            continue
        a, b = (int(x) for x in et.edges[k])
        elen = float(np.linalg.norm(V[a] - V[b])) * scale
        visible = len(et.edge_faces[k]) != 2 or e.get("fold") != "flat"
        if visible and elen < SHORT_EDGE_MM:
            on_thin = {s["island"] for s in e.get("sides", [])} <= thin
            sug = f"{SLASH['seam']} {name} join {e['id']}" if e.get("kind") == "seam" and not on_thin else None
            iss.add("warning", "SHORT_EDGE", f"Edge {e['id']} is only {elen:.2f} mm long (< {SHORT_EDGE_MM:g}).", sug,
                    edge=e["id"], pair=e.get("pair"), length_mm=round(elen, 3))

    # ---- overlaps inside islands (faces; flaps vs faces and flaps)
    tri_polys: dict[str, list[tuple[int, Polygon]]] = {
        iid: [(f, Polygon(tri_pts[f])) for f in faces if f in tri_pts] for iid, faces in island_tris.items()
    }
    for iid, items in tri_polys.items():
        if len(items) < 2:
            continue
        geoms = [g for _, g in items]
        left, right = STRtree(geoms).query(geoms, predicate="intersects")
        for i, j in zip(left.tolist(), right.tolist()):
            if i < j:
                ar = _convex_overlap_area(tri_pts[items[i][0]], tri_pts[items[j][0]])
                if ar > eps:
                    iss.add("error", "FACE_OVERLAP", f"Island {iid}: faces {items[i][0]} and {items[j][0]} overlap by {ar:.4g} mm².",
                            island=iid, faces=[items[i][0], items[j][0]], area_mm2=round(ar, 6))
    overlaps = _flap_overlaps(tri_pts, island_tris, {pid: (flap_polys[pid][0], pts) for pid, pts in flap_pts.items()})
    tryout = _Trials(paths, state, unfold, V, F) if overlaps and trials else None
    roomier = None
    if overlaps:
        larger = math.floor(_height_limit(V, F, settings, math.ceil(ROOMIER_HEIGHT * height - 1e-9)))
        if larger > height:
            roomier = f"{SLASH['unfold']} {name} --height {larger}"
    for pid, f, other in overlaps:
        iid, eid, _ = flap_polys[pid]
        sug = _flap_suggestion(name, [pair_by_id[q] for q in (pid, other) if q], tryout, roomier)
        if other is None:
            iss.add("warning", "FLAP_OVERLAP", f"{pid}: the flap overlaps face {f} (island {iid}).", sug,
                    pair=pid, edge=eid, island=iid, face=f)
        else:
            iss.add("warning", "FLAP_OVERLAP", f"Flaps {pid} and {other} overlap (island {iid}).", sug,
                    pair=pid, other_pair=other, island=iid)

    # ---- island footprint + bbox convention
    foot_local: dict[str, object] = {}
    for isl in unfold.get("islands", []):
        iid = isl["id"]
        parts = [g for _, g in tri_polys.get(iid, [])]
        parts += [poly for _pid, (ii, _, poly) in flap_polys.items() if ii == iid]
        if parts:
            # On a fine grid: without one GEOS may drop pieces that almost touch, and with them the overflow they cause
            foot_local[iid] = shapely.union_all(parts, grid_size=1e-9)
            minx, miny, maxx, maxy = foot_local[iid].bounds
            bb = isl.get("bbox")
            if bb and (abs(minx) > 1e-6 or abs(miny) > 1e-6 or abs(bb[2] - maxx) > 1e-4 or abs(bb[3] - maxy) > 1e-4):
                iss.add("warning", "ISLAND_BBOX_MISMATCH",
                        f"Island {iid}: bbox {bb} does not match the geometry (min=({minx:.3f}, {miny:.3f}), max=({maxx:.3f}, {maxy:.3f})).", island=iid)

    # ---- page level
    if layout is None:
        iss.add("info", "NOT_PACKED", "layout.json is missing; only the unfold part was checked.", f"{SLASH['layout']} {name}")
    else:
        if layout.get("unfold_hash") != common.file_hash(paths.unfold):
            iss.add("error", "LAYOUT_STALE", "layout.json does not match the current unfold.json.", f"{SLASH['layout']} {name}")
        lp = layout.get("paper") or {}
        pw, ph = lp.get("width_mm"), lp.get("height_mm")
        if pw is None or ph is None:
            pw, ph = common.paper_size(lp.get("name", state["settings"]["paper"]))
        margin = float(layout.get("margin_mm", state["settings"]["margin_mm"]))
        px0, py0, px1, py1 = common.printable_rect((pw, ph), margin, furniture=True)
        placed: dict[int, list[tuple[str, object]]] = {}
        seen = set()
        tol = 1e-6
        for pl in layout.get("placements", []):
            iid = pl["island"]
            seen.add(iid)
            if iid not in foot_local:
                iss.add("error", "PLACEMENT_UNKNOWN_ISLAND", f"Placement of {iid} has no matching island.", island=iid)
                continue
            rot = math.radians(float(pl.get("rotation", 0.0)))
            c, s_ = math.cos(rot), math.sin(rot)
            tx, ty = float(pl.get("tx", 0.0)), float(pl.get("ty", 0.0))
            geom = shapely.affinity.affine_transform(foot_local[iid], [c, -s_, s_, c, tx, ty])
            minx, miny, maxx, maxy = geom.bounds
            for key, val in (("x", minx), ("y", miny), ("w", maxx - minx), ("h", maxy - miny)):
                if key in pl and abs(pl[key] - val) > 1e-3:
                    iss.add("warning", "PLACEMENT_BBOX_MISMATCH", f"Island {iid}: {key}={pl[key]} but recomputed as {val:.3f}.", island=iid, page=pl.get("page"))
                    break
            page = int(pl.get("page", 1))
            if page < 1:
                iss.add("error", "BAD_PAGE", f"Island {iid} is on page {page}.", island=iid)
            bounds = [round(minx, 3), round(miny, 3), round(maxx, 3), round(maxy, 3)]
            if minx < -tol or miny < -tol or maxx > pw + tol or maxy > ph + tol:
                iss.add("error", "PAGE_OVERFLOW", f"Island {iid} (page {page}) overflows the {pw:g}×{ph:g} mm sheet.",
                        f"{SLASH['island']} {name} {iid} --rotate 90 (or --page N)", island=iid, page=page, bounds=bounds)
            elif minx < px0 - tol or miny < py0 - tol or maxx > px1 + tol or maxy > py1 + tol:
                in_furn = (miny < py0 - tol and miny >= margin - tol
                           and minx >= px0 - tol and maxx <= px1 + tol and maxy <= py1 + tol)
                iss.add("warning", "OUT_OF_MARGIN", f"Island {iid} (page {page}) {'covers the ruler/label strip' if in_furn else 'crosses the margin'}.",
                        f"{SLASH['island']} {name} {iid} --move X Y", island=iid, page=page, bounds=bounds)
            placed.setdefault(page, []).append((iid, geom))
        for iid in foot_local:
            if iid not in seen:
                iss.add("error", "ISLAND_UNPLACED", f"Island {iid} is not in the layout.", f"{SLASH['layout']} {name}", island=iid)
        for page, lst in placed.items():
            for x in range(len(lst)):
                for y in range(x + 1, len(lst)):
                    (i1, g1), (i2, g2) = lst[x], lst[y]
                    if g1.intersects(g2):
                        ar = g1.intersection(g2).area
                        if ar > eps and g1.buffer(-OVERLAP_DEPTH_TOL_MM).intersection(g2.buffer(-OVERLAP_DEPTH_TOL_MM)).area > eps:
                            iss.add("error", "ISLAND_OVERLAP", f"Islands {i1} and {i2} overlap by {ar:.4g} mm² on page {page}.",
                                    f"{SLASH['island']} {name} {i2} --move X Y", island=i1, other_island=i2, page=page, area_mm2=round(float(ar), 4))

        # ---- printed labels (work/labels.json, written by the renderers)
        _check_labels(labels, unfold, name, iss, thin)

    # ---- assemble
    order = {"error": 0, "warning": 1, "info": 2}
    all_issues = sorted(iss.items, key=lambda d: order[d["severity"]])
    counts_by_code: dict[str, int] = {}
    shown: list[dict] = []
    for d in all_issues:
        counts_by_code[d["code"]] = counts_by_code.get(d["code"], 0) + 1
        if counts_by_code[d["code"]] <= QA_MAX_PER_CODE:
            shown.append(d)
    for code, cnt in counts_by_code.items():
        if cnt > QA_MAX_PER_CODE:
            shown.append({"severity": "info", "code": "TRUNCATED", "message": f"{code}: showing only {QA_MAX_PER_CODE}/{cnt} items.", "of": code, "total": cnt})
    sev = {k: sum(1 for d in all_issues if d["severity"] == k) for k in order}
    summary = {"pass": sev["error"] == 0, "counts": sev, "counts_by_code": counts_by_code, "issues": shown}
    return {"project": name, "summary": summary, "warnings": [], "files": []}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="project.py", description="UNFOLD project management and QA")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new", help="create a project from a 3D file")
    p.add_argument("name")
    p.add_argument("path_3d")
    p = sub.add_parser("seam", help="force a seam cut/join, or remove the override")
    p.add_argument("name")
    p.add_argument("action", choices=["cut", "join", "auto"])
    p.add_argument("edge_id", help="edge ID (E012) or pair ID (P003)")
    p = sub.add_parser("flap", help="flip/hide/show a flap")
    p.add_argument("name")
    p.add_argument("action", choices=["flip", "hide", "show"])
    p.add_argument("pair_id", help="pair ID (P003) or edge ID (E012)")
    p = sub.add_parser("island", help="lock/move/rotate an island on the sheet")
    p.add_argument("name")
    p.add_argument("island_id")
    p.add_argument("--page", type=int)
    p.add_argument("--rotate", type=float, metavar="DEG")
    p.add_argument("--move", type=float, nargs=2, metavar=("X", "Y"))
    p.add_argument("--unlock", action="store_true")
    p = sub.add_parser("artwork", help="print the model's texture or colours on the pattern, or go back to line work only")
    p.add_argument("name")
    p.add_argument("action", choices=["on", "off"])
    p.add_argument("--dpi", type=int, metavar="N", help=f"image resolution in the export ({ARTWORK_DPI[0]} to {ARTWORK_DPI[1]}, default 300)")
    p.add_argument("--bleed", type=float, metavar="MM",
                   help=f"how far the artwork runs past cut lines ({ARTWORK_BLEED_MM[0]:g} to {ARTWORK_BLEED_MM[1]:g} mm, default 1)")
    p = sub.add_parser("status", help="stage, counts, stale files, next step")
    p.add_argument("name")
    p = sub.add_parser("qa", help="independent machine checks")
    p.add_argument("name")
    p = sub.add_parser("show", help="read-only lookup of edges, pairs, islands")
    p.add_argument("name")
    p.add_argument("what", nargs="+", help="E012 | P003 | I2 | pairs | islands | folds")
    p.add_argument("--all", action="store_true", help=f"no cap (default cap {SHOW_MAX_ITEMS} items)")
    p.add_argument("--offset", type=int, default=0, help="skip the first N items (paging)")
    p.add_argument("--limit", type=int, help=f"items per page (default {SHOW_MAX_ITEMS})")
    return ap


def _dispatch(argv: list[str]) -> dict:
    ap = _build_parser()
    a = ap.parse_args(argv)
    if a.cmd == "new":
        return cmd_new(a.name, a.path_3d)
    if a.cmd == "seam":
        return cmd_seam(a.name, a.action, a.edge_id)
    if a.cmd == "flap":
        return cmd_flap(a.name, a.action, a.pair_id)
    if a.cmd == "island":
        if a.unlock and (a.page is not None or a.rotate is not None or a.move is not None):
            ap.error("--unlock cannot be combined with --page/--rotate/--move")
        if not a.unlock and a.page is None and a.rotate is None and a.move is None:
            ap.error("at least one of --page, --rotate, --move, --unlock is required")
        for v in (a.rotate, *(a.move or ())):
            if v is not None and not math.isfinite(v):
                ap.error("the value must be a finite number")
        if a.page is not None and a.page < 1:
            ap.error("--page must be ≥ 1")
        return cmd_island(a.name, a.island_id, a.page, a.rotate, a.move, a.unlock)
    if a.cmd == "artwork":
        return cmd_artwork(a.name, a.action, a.dpi, a.bleed)
    if a.cmd == "status":
        return cmd_status(a.name)
    if a.cmd == "show":
        if a.offset < 0 or (a.limit is not None and a.limit < 1):
            ap.error("--offset must be ≥ 0 and --limit must be ≥ 1")
        return cmd_show(a.name, a.what, a.all, a.offset, a.limit)
    return cmd_qa(a.name, trials=True)


main = common.cli(SCRIPT, _dispatch)

if __name__ == "__main__":
    sys.exit(main())
