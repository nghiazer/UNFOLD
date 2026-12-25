"""mesh_prep: load a 3D file, clean it up and write ``work/normalized.obj``.

Usage:
    .venv/bin/python scripts/mesh_prep.py <name> [--weld-epsilon 1e-5] [--up z|y]
                                          [--decimate N] [--decimator builtin|blender]
                                          [--blender PATH] [--drop-uv | --bake]

Pipeline (see docs/CONTRACT.md sections 1, 2, 5):

1. load .obj (own parser, concave n-gons by ear clipping) / .stl / .glb / .gltf
   (scene flattened with node transforms, mirrored transforms re-wound,
   Y-up -> Z-up) / .ply / .off (through trimesh);
2. weld vertices (epsilon relative to the bbox diagonal), drop degenerate and
   duplicate faces, split T-junctions;
3. make the winding consistent per patch, outward per closed shell (a shell
   nested inside another one is kept as a cavity), best guess for open patches;
4. optional ``--decimate N``, then cleaned again: built in (scripts/decimate.py, keeps UVs
   and materials) or, on request, through Blender in background mode (drops them);
   With ``--bake`` the picture is repainted if UVs and materials keep the target out of reach or
   the mesh has colours of its own (scripts/bake.py);
5. write normalized.obj, uv_source.json (if the input had UVs), paint.json (vertex colours, flat
   colours without UVs, or a baked picture), mesh_report.json and preview_3d.png.

Never writes into ``input/`` and never touches ``state.json``.
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import common  # noqa: E402
from common import UnfoldError, warn  # noqa: E402

SCRIPT = "mesh_prep"
SUPPORTED = (".obj", ".stl", ".glb", ".gltf", ".ply", ".off")
COPLANAR_DEG = 0.5            # contract section 5
LEVELS = (("easy", 40), ("medium", 200), ("hard", 600))
RECOMMENDED_MAX_FACES = 600
FEATURE_DEG = 10.0            # preview: edges sharper than this are drawn dark
BLENDER_TIMEOUT_S = 900
DECIMATORS = ("builtin", "blender")


# ==========================================================================
# Raw mesh container
# ==========================================================================

@dataclass
class RawMesh:
    vertices: np.ndarray                    # (n, 3) float64
    faces: np.ndarray                       # (m, 3) int64
    uv: np.ndarray | None = None            # (m, 3, 2) per-corner, NaN where a face has no UV
    material: np.ndarray | None = None      # (m,) int64, -1 = none
    materials: list = field(default_factory=list)   # {"name", "image", "base_color", "_pil"?}
    has_uv: bool = False
    has_material: bool = False
    colors: np.ndarray | None = None        # (m, 3, 4) RGBA 0-1 per corner as in the source, NaN = none
    source_up: str = "z"
    notes: list = field(default_factory=list)       # warnings produced while loading


def _err_unreadable(path: Path, why: str) -> UnfoldError:
    return UnfoldError(
        "MESH_UNREADABLE",
        f"Cannot read 3D file '{path.name}': {why}",
        {"path": str(path), "reason": why},
    )


def _err_empty(path: Path, why: str) -> UnfoldError:
    return UnfoldError("MESH_EMPTY", f"3D file '{path.name}' is empty or has no faces ({why}).",
                       {"path": str(path), "reason": why})


# --------------------------------------------------------------------------
# Vertex and face colours (contract section 5b)
# --------------------------------------------------------------------------

def _rgba(values, top: float | None = None) -> np.ndarray:
    """RGB or RGBA rows as RGBA 0-1.  ``top``: the value that means 1; None = 255 if any value is over 1."""
    C = np.asarray(values, dtype=np.float64)
    if top is None:
        top = 255.0 if (C[np.isfinite(C)] > 1.0).any() else 1.0
    C = np.clip(C / top, 0.0, 1.0)
    if C.shape[1] == 3:
        C = np.column_stack([C, np.full(len(C), np.nan)])
    C[np.isfinite(C[:, :3]).all(axis=1) & np.isnan(C[:, 3]), 3] = 1.0
    return C


def _real_colors(C: np.ndarray, multiply: bool = False) -> np.ndarray | None:
    """``C`` unless no face has colours or all of them are opaque white, as exporters like to write.

    ``multiply``: the colours are factors (glTF).  If all of them are black, they are data for some
    game's shader and not a picture: they would only print the whole model black.
    """
    given = C[np.isfinite(C).all(axis=(1, 2))]
    if (given == 1.0).all() or (multiply and not given[..., :3].any()):
        return None
    return C


# --------------------------------------------------------------------------
# Polygon triangulation (OBJ n-gons)
# --------------------------------------------------------------------------

def _triangulate_polygon(P: np.ndarray) -> list[tuple[int, int, int]]:
    """Triangulate a (possibly concave) planar polygon given as (n, 3) points.

    Returns triples of local indices keeping the polygon's winding.  Convex
    polygons use a fan from vertex 0 (same as common DCC tools); concave ones
    use ear clipping in the plane of the Newell normal.
    """
    n = len(P)
    if n == 3:
        return [(0, 1, 2)]
    fan = [(0, i, i + 1) for i in range(1, n - 1)]
    Pc = P - P.mean(axis=0)
    scale = float(np.ptp(P, axis=0).max())
    if scale <= 0:
        return fan
    nrm = np.zeros(3)
    for i in range(n):
        nrm += np.cross(Pc[i], Pc[(i + 1) % n])
    ln = float(np.linalg.norm(nrm))
    tol = 1e-12 * scale * scale
    if ln <= tol:
        return fan
    nrm /= ln
    helper = np.eye(3)[int(np.argmin(np.abs(nrm)))]
    u = np.cross(helper, nrm)
    u /= np.linalg.norm(u)
    v = np.cross(nrm, u)
    p2 = np.stack([Pc @ u, Pc @ v], axis=1)

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    # convex? (all turns left within tolerance)
    if all(cr(p2[i], p2[(i + 1) % n], p2[(i + 2) % n]) >= -tol for i in range(n)):
        return fan

    idx = list(range(n))
    tris: list[tuple[int, int, int]] = []
    near = 1e-9 * scale
    while len(idx) > 3:
        m = len(idx)
        best_k, best_cr = -1, -1.0
        ear = -1
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = p2[i0], p2[i1], p2[i2]
            area = cr(a, b, c)
            if area > best_cr:
                best_cr, best_k = area, k
            if area <= tol:
                continue
            ok = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                q = p2[j]
                if (np.hypot(*(q - a)) < near or np.hypot(*(q - b)) < near or np.hypot(*(q - c)) < near):
                    continue
                if cr(a, b, q) >= -tol and cr(b, c, q) >= -tol and cr(c, a, q) >= -tol:
                    ok = False
                    break
            if ok:
                ear = k
                break
        k = ear if ear >= 0 else best_k   # no ear (self-touching polygon): clip the most convex corner
        tris.append((idx[k - 1], idx[k], idx[(k + 1) % m]))
        del idx[k]
    tris.append((idx[0], idx[1], idx[2]))
    return tris


# --------------------------------------------------------------------------
# OBJ
# --------------------------------------------------------------------------

# Texture map options of the MTL format -> how many values follow (at most)
_MAP_OPTIONS = {"-blendu": 1, "-blendv": 1, "-cc": 1, "-clamp": 1, "-imfchan": 1, "-type": 1, "-texres": 1,
                "-bm": 1, "-boost": 1, "-mm": 2, "-o": 3, "-s": 3, "-t": 3}


def _clean_ref(text: str) -> str:
    """File name as written in an .obj/.mtl -> relative path (same rules as project.py new)."""
    return text.strip().strip('"').strip().replace("\\", "/")


def _shown_name(ref: str) -> str:
    """A file name from the source as shown in messages and files: an absolute path, which would
    give away folders of somebody's computer, is cut down to the file name."""
    ref = ref.replace("\\", "/")
    if re.search(r"(?:^|\s)(?:/|~|[a-z]:|file:)", ref, re.IGNORECASE):
        return ref.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    return re.sub(r"(?<!:)/{2,}", "/", ref)      # some exporters double their backslashes


def _map_name(text: str) -> str:
    """File name of a ``map_*`` statement without its options; it may contain spaces."""
    return _split_map(text)[0]


def _map_wrap(text: str) -> list[str] | None:
    """``wrap`` of a ``map_*`` statement: both axes clamp with ``-clamp on``, None = repeat."""
    return ["clamp", "clamp"] if _split_map(text)[1].get("-clamp", "").lower() == "on" else None


def _split_map(text: str) -> tuple[str, dict[str, str]]:
    """(file name, option -> its first value) of a ``map_*`` statement."""
    rest = text.strip()
    options: dict[str, str] = {}
    while rest.startswith("-"):
        opt, _, tail = rest.partition(" ")
        count = _MAP_OPTIONS.get(opt.lower())
        if count is None or not tail.strip():
            break
        rest = tail.strip()
        for k in range(count):
            word, _, tail = rest.partition(" ")
            if not tail.strip():
                break
            if not k:
                options[opt.lower()] = word
            if count > 1 and k:              # -mm, -o, -s, -t: the later numbers are optional
                try:
                    float(word)
                except ValueError:
                    break
            rest = tail.strip()
    return _clean_ref(rest), options


def _find_map(folder: Path, text: str) -> Path | None:
    """The existing file a ``map_*`` statement means: the longest ending of the line that is a file.

    That covers names with spaces, any options before the name, and both guesses of
    ``project.py new`` (the whole text, then the last word).
    """
    text = text.strip()
    for k in [0] + [m.end() for m in re.finditer(r"\s+", text)]:
        ref = _clean_ref(text[k:])
        if ref and (folder / ref).is_file():
            return folder / ref
    return None


def _parse_mtl(path: Path) -> dict[str, dict]:
    """Material name -> kd, d and ``map`` (text after ``map_Kd``: options and file name)."""
    out: dict[str, dict] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    cur = None
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts or parts[0].startswith("#"):
            continue
        key = parts[0].lower()
        if key == "newmtl" and len(parts) > 1:
            cur = out.setdefault(" ".join(parts[1:]), {"kd": None, "d": 1.0, "map": None})
        elif cur is not None:
            try:
                if key == "kd" and len(parts) >= 4:
                    cur["kd"] = [float(parts[1]), float(parts[2]), float(parts[3])]
                elif key == "d" and len(parts) >= 2:
                    cur["d"] = float(parts[1])
                elif key == "tr" and len(parts) >= 2:
                    cur["d"] = 1.0 - float(parts[1])
                elif key == "map_kd" and len(parts) >= 2:
                    cur["map"] = line.strip().split(None, 1)[1]
            except ValueError:
                pass
    return out


def _obj_color(words: list[str]) -> tuple[float, float, float] | None:
    """The colour after the position of a ``v`` line; None if it is something else."""
    try:
        r, g, b = (float(w) for w in words)
    except ValueError:
        return None
    return (r, g, b) if math.isfinite(r + g + b) else None


def _load_mtllib(folder: Path, text: str, root: Path) -> dict[str, dict]:
    """The materials of the files one ``mtllib`` line names; the first file that defines one wins.

    A file whose real path lies outside the project (``root``) is not read.
    """
    defs: dict[str, dict] = {}
    for path in common.mtllib_files(folder, text):
        if path.resolve().is_relative_to(root.resolve()):
            for name, mtl in _parse_mtl(path).items():
                defs.setdefault(name, mtl)
    return defs


def _load_obj(path: Path, root: Path) -> RawMesh:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise _err_unreadable(path, str(exc)) from None
    # line continuations
    if "\\\n" in text:
        text = text.replace("\\\r\n", " ").replace("\\\n", " ")

    verts: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    vert_rgb: dict[int, tuple[float, float, float]] = {}
    tri_v: list[tuple[int, int, int]] = []
    tri_t: list[tuple[int, int, int]] = []
    tri_m: list[int] = []
    mtl_defs: dict[str, dict] = {}
    mat_index: dict[str, int] = {}
    mat_names: list[str] = []
    cur_mat = -1
    saw_usemtl = False
    short_faces = 0
    poly_faces = 0

    for lineno, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s[0] == "#":
            continue
        parts = s.split()
        tag = parts[0]
        try:
            if tag == "v":
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
                if len(parts) == 7:              # x y z r g b; four numbers are x y z w
                    rgb = _obj_color(parts[4:])
                    if rgb is not None:
                        vert_rgb[len(verts) - 1] = rgb
            elif tag == "vt":
                uvs.append((float(parts[1]), float(parts[2]) if len(parts) > 2 else 0.0))
            elif tag == "f":
                nv, nt = len(verts), len(uvs)
                vi: list[int] = []
                ti: list[int] = []
                for tok in parts[1:]:
                    sp = tok.split("/")
                    i = int(sp[0])
                    vi.append(i - 1 if i > 0 else nv + i)
                    if len(sp) > 1 and sp[1] != "":
                        j = int(sp[1])
                        ti.append(j - 1 if j > 0 else nt + j)
                    else:
                        ti.append(-1)
                # drop consecutive duplicates (including wrap-around)
                keep = [k for k in range(len(vi)) if vi[k] != vi[k - 1]]
                vi = [vi[k] for k in keep]
                ti = [ti[k] for k in keep]
                if len(vi) < 3:
                    short_faces += 1
                    continue
                for v_ in vi:
                    if v_ < 0:
                        raise IndexError("negative vertex index out of range")
                if len(vi) == 3:
                    local = [(0, 1, 2)]
                else:
                    poly_faces += 1
                    for v_ in vi:
                        if v_ >= nv:
                            raise IndexError("vertex index not yet declared")
                    local = _triangulate_polygon(np.array([verts[v_] for v_ in vi], dtype=np.float64))
                for a, b, c in local:
                    tri_v.append((vi[a], vi[b], vi[c]))
                    tri_t.append((ti[a], ti[b], ti[c]))
                    tri_m.append(cur_mat)
            elif tag == "usemtl":
                name = " ".join(parts[1:]) or "default"
                saw_usemtl = True
                if name not in mat_index:
                    mat_index[name] = len(mat_names)
                    mat_names.append(name)
                cur_mat = mat_index[name]
            elif tag == "mtllib":
                for text_ in s.split(None, 1)[1:]:
                    mtl_defs.update(_load_mtllib(path.parent, text_, root))
        except (ValueError, IndexError) as exc:
            raise _err_unreadable(path, f"line {lineno} is invalid ({exc})") from None

    if not tri_v:
        raise _err_empty(path, "no f faces" if verts else "no v vertices")
    V = np.array(verts, dtype=np.float64).reshape(-1, 3)
    F = np.array(tri_v, dtype=np.int64).reshape(-1, 3)
    if not np.isfinite(V).all():
        raise _err_unreadable(path, "vertex coordinates contain NaN/Inf")
    if F.max() >= len(V):
        raise _err_unreadable(path, "a face references a vertex that does not exist")

    notes: list[dict] = []
    if poly_faces:
        notes.append(warn("NGON_TRIANGULATED", f"{poly_faces} polygon faces (n>3) were split into triangles (ear clipping if concave)."))
    if short_faces:
        notes.append(warn("SHORT_FACES_DROPPED", f"Dropped {short_faces} faces with fewer than 3 distinct vertices."))

    T = np.array(tri_t, dtype=np.int64).reshape(-1, 3)
    uv_arr = None
    has_uv = False
    if uvs and (T >= 0).all(axis=1).any():
        U = np.array(uvs, dtype=np.float64).reshape(-1, 2)
        ok = (T >= 0).all(axis=1) & (T < len(U)).all(axis=1)
        uv_arr = np.full((len(F), 3, 2), np.nan)
        uv_arr[ok] = U[T[ok]]
        has_uv = bool(ok.any())

    colors = None
    if vert_rgb:
        C = np.full((len(V), 3), np.nan)
        C[list(vert_rgb)] = list(vert_rgb.values())
        colors = _real_colors(_rgba(C)[F])

    materials: list[dict] = []
    for name in mat_names:
        d = mtl_defs.get(name)
        image = None
        color = None
        missing = None
        wrap = None
        if d:
            if d["kd"] is not None:
                color = [float(d["kd"][0]), float(d["kd"][1]), float(d["kd"][2]), float(d["d"])]
            if d["map"]:
                wrap = _map_wrap(d["map"])
                cand = _find_map(path.parent, d["map"])
                if cand is not None:
                    try:
                        image = cand.resolve().relative_to(root.resolve()).as_posix()
                    except ValueError:
                        image = None         # outside the project: never copied, never read
                if image is None:
                    missing = _shown_name(_map_name(d["map"]))
        materials.append({"name": name, "image": image, "base_color": color, "_missing": missing, "_wrap": wrap})
    return RawMesh(
        V, F, uv_arr, np.array(tri_m, dtype=np.int64), materials,
        has_uv=has_uv, has_material=saw_usemtl, colors=colors, source_up="z", notes=notes,
    )


# --------------------------------------------------------------------------
# trimesh based formats
# --------------------------------------------------------------------------

def _import_trimesh():
    try:
        import trimesh  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        raise UnfoldError("DEPENDENCY_MISSING", f"The trimesh library is missing: {exc}", {}) from None
    return trimesh


def _trimesh_visual(geom, faces):
    """(uv per corner (m,3,2) or None, material dict or None) from a trimesh geometry."""
    vis = getattr(geom, "visual", None)
    if vis is None or getattr(vis, "kind", None) != "texture":
        return None, None
    uv = getattr(vis, "uv", None)
    mat = getattr(vis, "material", None)
    info = {"name": getattr(mat, "name", None) or "material", "image": None, "base_color": None, "_pil": None}
    if mat is not None:
        factor = getattr(mat, "baseColorFactor", None)
        if factor is None:
            factor = getattr(mat, "diffuse", None)
        if factor is not None:
            f = np.asarray(factor, dtype=np.float64).ravel()
            if f.size >= 3:
                f = f / 255.0 if f.max() > 1.0 else f
                info["base_color"] = [float(x) for x in (list(f[:4]) + [1.0])[:4]]
        img = getattr(mat, "baseColorTexture", None)
        if img is None:
            img = getattr(mat, "image", None)
        info["_pil"] = img
    corners = None
    if uv is not None and len(uv) == len(geom.vertices):
        corners = np.asarray(uv, dtype=np.float64)[faces]
    return corners, info


# -- Colours of PLY and OFF files ----------------------------------------------
#
# trimesh rounds PLY colours to 8 bits, loses them next to UVs and never reads those of OFF files.  So
# they are taken from the raw data, and the faces are triangulated the way trimesh does it to match.

def _ply_colors(element: dict) -> np.ndarray | None:
    data, props = element["data"], element["properties"]
    for prefix in ("", "diffuse_"):
        keys = [prefix + k for k in ("red", "green", "blue", "alpha")]
        if all(k in props for k in keys[:3]):
            cols = [np.asarray(data[k]).reshape(-1) for k in keys if k in props]
            kind = cols[0].dtype
            return _rgba(np.column_stack(cols), float(np.iinfo(kind).max) if kind.kind == "u" else None)
    return None


def _read_ply(geom) -> tuple | None:
    """(vertices, polygons, vertex colours, face colours) of a PLY file as trimesh parsed it."""
    raw = geom.metadata["_ply_raw"]
    vertex, face = raw["vertex"], raw["face"]
    vc, fc = _ply_colors(vertex), _ply_colors(face)
    if vc is None and fc is None:
        return None
    key = next(k for k in ("vertex_index", "vertex_indices", *face["properties"]) if k in face["properties"])
    polys = face["data"][key]
    if getattr(polys, "dtype", None) is not None and polys.dtype.names:
        polys = polys["f1"]                       # binary: (count, indices)
    return np.column_stack([vertex["data"][k] for k in "xyz"]), polys, vc, fc


def _read_off(path: Path) -> tuple | None:
    """The same for an OFF file: ``x y z [normal] [r g b [a]]``, then ``n i1 .. in [r g b [a]]``."""
    text = re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8", errors="replace"))
    kind, body = re.search(r"([A-Za-z0-9]*?)OFF(.*)", text, re.DOTALL).groups()
    lines = [ln.split() for ln in body.splitlines() if ln.strip()]
    nv, nf = int(lines[0][0]), int(lines[0][1])
    rows, faces = lines[1:nv + 1], lines[nv + 1:nv + nf + 1]
    skip = 6 if "N" in kind else 3
    polys = [[int(i) for i in r[1:int(r[0]) + 1]] for r in faces]

    def colors(tails):
        if not any(len(t) in (3, 4) for t in tails):          # one number is an index into a colour table
            return None
        return _rgba([[*map(float, t), np.nan][:4] if len(t) in (3, 4) else [np.nan] * 4 for t in tails])
    return np.array([r[:3] for r in rows], dtype=np.float64), polys, colors([r[skip:] for r in rows]), \
        colors([r[int(r[0]) + 1:] for r in faces])


def _file_colors(trimesh, path: Path, ext: str, geom, faces: np.ndarray) -> np.ndarray | None:
    """Colours per face corner of a PLY or OFF file; vertex colours win over face colours."""
    if ext not in (".ply", ".off"):
        return None
    try:
        got = _read_ply(geom) if ext == ".ply" else _read_off(path)
        if got is None:
            return None
        points, polys, vert, face = got
        if vert is None and face is None:
            return None
        count = np.array([len(p) for p in polys], dtype=np.int64)
        ends = np.cumsum(count)
        # corners of the polygons numbered 0, 1, 2 .. go through the same triangulation as the vertices
        corner = trimesh.geometry.triangulate_quads([list(range(e - n, e)) for e, n in zip(ends.tolist(), count.tolist())])
        vertex_of = np.concatenate([np.asarray(p, dtype=np.int64) for p in polys])[corner]
        if not np.array_equal(points[vertex_of], np.asarray(geom.vertices)[faces]):
            return None                  # not the same triangles after all
        if vert is not None:
            return vert[vertex_of]
        return np.repeat(face[np.repeat(np.arange(len(count)), count)[corner[:, 0]]][:, None], 3, axis=1)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, StopIteration):
        return None                      # colours are optional


# -- glTF data that trimesh drops -------------------------------------------
#
# trimesh always reads TEXCOORD_0, ignores KHR_texture_transform and integer UV encodings, and
# rounds colours to 8 bits.  So the JSON is read here as well, and every primitive gets a custom
# attribute "_UNFOLD_<mesh>_<primitive>" that points to the UV set its material uses: trimesh hands
# custom attributes through unchanged, which ties each geometry to its primitive and its raw UVs.

_GLTF_TAG = "_UNFOLD_"
_GLB_MAGIC, _GLB_JSON = 0x46546C67, 0x4E4F534A


def _read_gltf(path: Path, ext: str) -> tuple[dict, bytes] | None:
    """(JSON document, GLB chunks after the JSON) or None if it cannot be read that way."""
    try:
        data = path.read_bytes()
        rest = b""
        if ext == ".glb":
            magic, version, _total, size, kind = struct.unpack("<5I", data[:20])
            if magic != _GLB_MAGIC or version != 2 or kind != _GLB_JSON:
                return None
            data, rest = data[20:20 + size], data[20 + size:]
        doc = json.loads(data.decode("utf-8-sig"))
        return (doc, rest) if isinstance(doc, dict) else None
    except (OSError, ValueError, struct.error):
        return None                  # trimesh reports what is wrong with the file


def _gltf_file(folder: Path, uri: str) -> Path | None:
    """The file in ``folder`` that a relative glTF URI means, or None.

    URIs are percent-encoded; a file whose real name is the encoded text is taken when there is no
    decoded one.  Checked after decoding, with the rules of ``project.py new``: no absolute path, no
    "..", and the real path, symlinks followed, stays in the folder.
    """
    if uri.startswith("data:") or "://" in uri:
        return None
    for name in dict.fromkeys((unquote(uri), uri)):
        ref = Path(_clean_ref(name))
        try:
            if not ref.parts or ref.is_absolute() or ".." in ref.parts:
                continue
            found = folder / ref
            if found.is_file() and found.resolve().is_relative_to(folder.resolve()):
                return found
        except (OSError, ValueError):        # a name no file can have
            continue
    return None


def _gltf_resolver(trimesh, path: Path):
    """Gives trimesh the buffers and images next to ``path``."""
    class Resolver(trimesh.resolvers.FilePathResolver):
        def get(self, name):
            found = _gltf_file(path.parent, name)
            if found is not None:
                return found.read_bytes()
            try:
                return super().get(name)     # looks for the bare file name too; stays in the folder
            except (OSError, ValueError):
                raise FileNotFoundError(f"{_shown_name(unquote(name))} not found next to the model") from None
    return Resolver(str(path))


_GLTF_WRAP = {33071: "clamp", 33648: "mirror"}         # anything else repeats


def _gltf_wrap(doc: dict, tex: dict) -> list[str] | None:
    """``wrap`` of a texture reference from its sampler, None if both axes repeat."""
    try:
        sampler = doc["samplers"][doc["textures"][tex["index"]]["sampler"]]
        wrap = [_GLTF_WRAP.get(sampler.get(key), "repeat") for key in ("wrapS", "wrapT")]
    except (KeyError, IndexError, TypeError, AttributeError):
        return None                  # no sampler, or a malformed texture
    return None if wrap == ["repeat", "repeat"] else wrap


def _gltf_material(doc: dict, prim: dict, folder: Path) -> dict | None:
    """What the material of a primitive says about its base colour (None = no material)."""
    index = prim.get("material")
    if index is None:
        return None
    mat = doc["materials"][index]
    pbr = mat.get("pbrMetallicRoughness") or {}
    tex, factor = pbr.get("baseColorTexture"), pbr.get("baseColorFactor")
    gloss = (mat.get("extensions") or {}).get("KHR_materials_pbrSpecularGlossiness")
    if gloss is not None:            # trimesh uses it instead, and converts its colour
        tex, factor = gloss.get("diffuseTexture"), None
    out = {
        "textured": tex is not None, "texcoord": 0, "transform": None, "missing": None, "base_color": None,
        "wrap": None if tex is None else _gltf_wrap(doc, tex),
        "alpha_mode": mat.get("alphaMode") if mat.get("alphaMode") in ("MASK", "BLEND") else "OPAQUE",
        "alpha_cutoff": float(mat.get("alphaCutoff", 0.5)),
    }
    if factor is not None and len(factor) >= 3:
        out["base_color"] = [float(x) for x in [*factor, 1.0][:4]]
    if tex is not None:
        tr = (tex.get("extensions") or {}).get("KHR_texture_transform") or {}
        out["texcoord"] = int(tr.get("texCoord", tex.get("texCoord", 0)))
        ox, oy = tr.get("offset", (0.0, 0.0))
        sx, sy = tr.get("scale", (1.0, 1.0))
        transform = (float(ox), float(oy), float(tr.get("rotation", 0.0)), float(sx), float(sy))
        if transform != (0.0, 0.0, 0.0, 1.0, 1.0):
            out["transform"] = transform
        try:
            texture = doc["textures"][tex["index"]]
            webp = (texture.get("extensions") or {}).get("EXT_texture_webp") or {}
            uri = doc["images"][webp.get("source", texture.get("source"))].get("uri")
            if uri and not uri.startswith("data:") and _gltf_file(folder, uri) is None:
                out["missing"] = _shown_name(unquote(uri))       # unless trimesh finds it after all
        except (KeyError, IndexError, TypeError, AttributeError):
            pass                     # malformed texture: trimesh ignores it too
    return out


def _gltf_primitives(doc: dict, folder: Path) -> dict[str, dict]:
    """Tag -> {"material": see _gltf_material, "uv": accessor of the UV set in use or None, "color": that
    of COLOR_0 or None}.

    Also adds the tag attributes to ``doc``; the one of the colours is the tag + "_COLOR".
    """
    out: dict[str, dict] = {}
    for i, mesh in enumerate(doc.get("meshes", [])):
        for k, prim in enumerate(mesh["primitives"]):
            attributes = prim["attributes"]
            if prim.get("mode", 4) not in (4, 5) or "POSITION" not in attributes:
                continue             # not triangles
            mat = _gltf_material(doc, prim, folder)
            uv = attributes.get(f"TEXCOORD_{mat['texcoord'] if mat else 0}")
            out[f"{_GLTF_TAG}{i}_{k}"] = {"material": mat, "uv": None if uv is None else doc["accessors"][uv]}
            prim["attributes"] = {**attributes, f"{_GLTF_TAG}{i}_{k}": attributes["POSITION"] if uv is None else uv}
            color = attributes.get("COLOR_0")
            out[f"{_GLTF_TAG}{i}_{k}"]["color"] = None if color is None else doc["accessors"][color]
            if color is not None:
                prim["attributes"][f"{_GLTF_TAG}{i}_{k}_COLOR"] = color
    return out


def _gltf_stream(doc: dict, rest: bytes, ext: str) -> io.BytesIO:
    text = json.dumps(doc).encode("utf-8")
    if ext == ".glb":
        text += b" " * (-len(text) % 4)
        text = struct.pack("<5I", _GLB_MAGIC, 2, 20 + len(text) + len(rest), len(text), _GLB_JSON) + text + rest
    return io.BytesIO(text)


def _gltf_uv(raw: np.ndarray, accessor: dict, transform: tuple | None) -> np.ndarray:
    """UVs per vertex as the texture is really sampled, origin at the bottom left.

    glTF UVs have their origin at the top left (v down), and KHR_texture_transform is defined
    there: translation * rotation * scale.  A positive rotation turns the UVs counter-clockwise as
    seen on the image, which with v down is u' = cu + sv, v' = -su + cv.  (The specification's text,
    its worked example and the Khronos viewer agree on this; the sign in its GLSL snippet does not.)
    """
    uv = np.asarray(raw, dtype=np.float64).reshape(-1, 2)
    if accessor.get("normalized"):
        top = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}.get(accessor.get("componentType"), 1.0)
        uv = np.maximum(uv / top, -1.0)
    u, v = uv[:, 0], uv[:, 1]
    if transform is not None:
        ox, oy, angle, sx, sy = transform
        c, s = math.cos(angle), math.sin(angle)
        u, v = sx * u, sy * v
        u, v = ox + c * u + s * v, oy - s * u + c * v
    return np.stack([u, 1.0 - v], axis=1)


def _gltf_colors(geom, tag: str | None, prims: dict) -> np.ndarray | None:
    """COLOR_0 per vertex as RGBA 0-1, linear as in the file."""
    accessor = prims[tag]["color"] if tag else None
    raw = geom.vertex_attributes.get(f"{tag}_COLOR") if accessor else None
    if raw is None or "sparse" in accessor or len(raw) != len(geom.vertices):      # trimesh ignores sparse data
        return None
    raw = np.asarray(raw).reshape(len(raw), -1)
    if raw.shape[1] not in (3, 4):
        return None
    return _rgba(raw, {5121: 255.0, 5123: 65535.0}.get(accessor.get("componentType"), 1.0))


def _load_trimesh_scene(path: Path, ext: str) -> RawMesh:
    trimesh = _import_trimesh()
    is_gltf = ext in (".glb", ".gltf")
    prims: dict[str, dict] = {}
    try:
        gltf = _read_gltf(path, ext) if is_gltf else None
        if gltf is not None:
            prims = _gltf_primitives(gltf[0], path.parent)
            loaded = trimesh.load(_gltf_stream(*gltf, ext), file_type=ext[1:], force="scene", process=False,
                                  resolver=_gltf_resolver(trimesh, path))
        else:
            loaded = trimesh.load(str(path), force="scene", process=False)
    except Exception as exc:  # noqa: BLE001
        raise _err_unreadable(path, f"{type(exc).__name__}: {exc}") from None

    graph_items: list[tuple[str, np.ndarray, object]] = []
    try:
        if is_gltf:
            for node in sorted(loaded.graph.nodes_geometry):
                T, gname = loaded.graph[node]
                graph_items.append((node, np.asarray(T, dtype=np.float64), loaded.geometry[gname]))
        else:
            for gname in sorted(loaded.geometry):
                graph_items.append((gname, np.eye(4), loaded.geometry[gname]))
    except Exception as exc:  # noqa: BLE001
        raise _err_unreadable(path, f"cannot traverse the scene: {type(exc).__name__}: {exc}") from None

    Vs, Fs, UVs, Ms = [], [], [], []
    Cs = []
    materials: list[dict] = []
    has_uv = False
    has_mat = False
    mirrored = 0
    base = 0
    no_set: dict[tuple[str, int], int] = {}      # (material, UV set that is missing) -> faces
    for _node, T, geom in graph_items:
        if not hasattr(geom, "faces") or not hasattr(geom, "vertices"):
            continue
        faces = np.asarray(geom.faces, dtype=np.int64).reshape(-1, 3)
        verts = np.asarray(geom.vertices, dtype=np.float64).reshape(-1, 3)
        if len(faces) == 0:
            continue
        uv, minfo = _trimesh_visual(geom, faces)
        tag = next((k for k in geom.vertex_attributes if k in prims), None) if prims else None
        gmat = prims[tag]["material"] if tag else None
        if gmat is not None and minfo is not None:
            minfo.update(alpha_mode=gmat["alpha_mode"], alpha_cutoff=gmat["alpha_cutoff"], _wrap=gmat["wrap"])
            if gmat["base_color"] is not None:
                minfo["base_color"] = gmat["base_color"]
            if minfo["_pil"] is None:
                minfo["_missing"] = gmat["missing"]
            accessor, raw_uv = prims[tag]["uv"], geom.vertex_attributes[tag]
            if accessor is None:
                uv = None
                if gmat["textured"]:
                    key = (minfo["name"], gmat["texcoord"])
                    no_set[key] = no_set.get(key, 0) + len(faces)
            elif (gmat["texcoord"] or gmat["transform"] or accessor.get("componentType") != 5126) \
                    and len(raw_uv) == len(verts):       # otherwise trimesh read exactly this
                uv = _gltf_uv(raw_uv, accessor, gmat["transform"])[faces]
        if is_gltf:
            colors = _gltf_colors(geom, tag, prims)
            colors = None if colors is None else colors[faces]
        else:
            colors = _file_colors(trimesh, path, ext, geom, faces)
        verts = verts @ T[:3, :3].T + T[:3, 3]
        if np.linalg.det(T[:3, :3]) < 0:        # mirrored node: winding flips
            faces = faces[:, [0, 2, 1]]
            if uv is not None:
                uv = uv[:, [0, 2, 1], :]
            if colors is not None:
                colors = colors[:, [0, 2, 1], :]
            mirrored += 1
        mi = -1
        if minfo is not None:
            materials.append(minfo)
            mi = len(materials) - 1
            has_mat = True
        if uv is not None:
            has_uv = True
        Vs.append(verts)
        Fs.append(faces + base)
        UVs.append(uv if uv is not None else np.full((len(faces), 3, 2), np.nan))
        Ms.append(np.full(len(faces), mi, dtype=np.int64))
        Cs.append(colors if colors is not None else np.full((len(faces), 3, 4), np.nan))
        base += len(verts)
    if not Fs:
        raise _err_empty(path, "no triangle mesh")
    V = np.concatenate(Vs)
    F = np.concatenate(Fs)
    if not np.isfinite(V).all():
        raise _err_unreadable(path, "vertex coordinates contain NaN/Inf")
    notes = []
    if mirrored:
        notes.append(warn("MIRRORED_NODES", f"{mirrored} nodes have a mirroring transform; the corresponding faces were flipped."))
    for (mat_name, texcoord), count in no_set.items():
        notes.append(warn("UV_SET_MISSING", f"Material {mat_name}: its texture uses UV set {texcoord} (TEXCOORD_{texcoord}), which {count} "
                          "of its faces do not have; they are treated as faces without UVs.",
                          material=mat_name, texcoord=texcoord))
    up = "y" if is_gltf else "z"
    return RawMesh(
        V, F, np.concatenate(UVs) if has_uv else None, np.concatenate(Ms), materials,
        has_uv=has_uv, has_material=has_mat, colors=_real_colors(np.concatenate(Cs), is_gltf), source_up=up, notes=notes,
    )


def _load_mesh(path: Path, root: Path, up: str) -> RawMesh:
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise UnfoldError(
            "UNSUPPORTED_FORMAT",
            f"Format '{ext}' is not supported (use {', '.join(SUPPORTED[:4])}).",
            {"path": str(path), "supported": list(SUPPORTED)},
        )
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise _err_unreadable(path, str(exc)) from None
    if size == 0:
        raise _err_empty(path, "file 0 byte")
    if ext == ".obj":
        raw = _load_obj(path, root)
    else:
        raw = _load_trimesh_scene(path, ext)
    # axes: glTF is Y-up by specification; OBJ/STL are Z-up unless --up y
    # --up z on a glTF means "the file is really Z-up": skip the rotation
    if (raw.source_up == "y" and up != "z") or up == "y":
        raw.vertices = np.stack([raw.vertices[:, 0], -raw.vertices[:, 2], raw.vertices[:, 1]], axis=1)
        raw.source_up = "y"
    else:
        raw.source_up = "z"
    return raw


# ==========================================================================
# Cleaning
# ==========================================================================

def _half_edges(F: np.ndarray, nverts: int):
    """Per half-edge (row = face*3 + local): lo, hi, sign (+1 if stored a<b), inverse index, count per edge."""
    a = F.reshape(-1)
    b = np.roll(F, -1, axis=1).reshape(-1)
    lo = np.minimum(a, b)
    hi = np.maximum(a, b)
    sign = np.where(a < b, 1, -1).astype(np.int8)
    key = lo * np.int64(nverts) + hi
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    return lo, hi, sign, np.asarray(inv).reshape(-1), cnt


def _weld_clusters(pts: np.ndarray, eps: float) -> np.ndarray:
    """Representative (lowest index) of each point's weld cluster."""
    n = len(pts)
    rep = np.arange(n)
    if n < 2:
        return rep
    from scipy.sparse import coo_matrix  # noqa: PLC0415
    from scipy.sparse.csgraph import connected_components  # noqa: PLC0415
    from scipy.spatial import cKDTree  # noqa: PLC0415

    tree = cKDTree(pts)
    pairs = tree.query_pairs(max(eps, 0.0), output_type="ndarray")
    if len(pairs) == 0:
        return rep
    g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    _, labels = connected_components(g, directed=False)
    first = np.full(labels.max() + 1, n, dtype=np.int64)
    np.minimum.at(first, labels, np.arange(n))
    return first[labels]


def _find_tjunctions(V: np.ndarray, F: np.ndarray, eps: float) -> dict[tuple[int, int], list[int]]:
    """Boundary edges (a, b) (a<b) -> vertices lying strictly inside them, ordered a -> b."""
    lo, hi, _sign, inv, cnt = _half_edges(F, len(V))
    bmask = cnt[inv] == 1
    if not bmask.any():
        return {}
    bl, bh = lo[bmask], hi[bmask]
    bverts = np.unique(np.concatenate([bl, bh]))
    from scipy.spatial import cKDTree  # noqa: PLC0415

    tree = cKDTree(V[bverts])
    A = V[bl]
    B = V[bh]
    D = B - A
    L = np.linalg.norm(D, axis=1)
    mids = (A + B) / 2
    cand = tree.query_ball_point(mids, L / 2 + eps)
    out: dict[tuple[int, int], list[tuple[float, int]]] = {}
    for e, cl in enumerate(cand):
        if len(cl) <= 2 or L[e] <= 0:
            continue
        a, b = int(bl[e]), int(bh[e])
        d = D[e]
        l2 = float(d @ d)
        for ci in cl:
            p = int(bverts[ci])
            if p == a or p == b:
                continue
            t = float((V[p] - A[e]) @ d) / l2
            if t * L[e] <= eps or (1 - t) * L[e] <= eps:
                continue
            dist = float(np.linalg.norm(V[p] - (A[e] + t * d)))
            if dist <= eps:
                out.setdefault((a, b), []).append((t, p))
    return {k: [p for _, p in sorted(v)] for k, v in out.items()}


def _split_tjunctions(V, F, UV, MAT, eps):
    """Split boundary edges at vertices lying inside them. Returns (F, UV, MAT, n_vertices, n_edges).

    ``UV`` may hold more values per corner than u and v (see ``_clean``).
    """
    tmap = _find_tjunctions(V, F, eps)
    if not tmap:
        return F, UV, MAT, 0, 0
    newF: list[tuple[int, int, int]] = []
    newUV: list[np.ndarray] = []
    newM: list[int] = []
    nan_uv = np.full((3, 2), np.nan)

    def lerp_uv(uu, vv, p, uv_u, uv_v):
        d = V[vv] - V[uu]
        t = float((V[p] - V[uu]) @ d) / float(d @ d)
        return uv_u + t * (uv_v - uv_u)

    for fi in range(len(F)):
        tri = (int(F[fi, 0]), int(F[fi, 1]), int(F[fi, 2]))
        uv = UV[fi] if UV is not None else nan_uv
        stack = [(tri, uv)]
        while stack:
            t3, uv3 = stack.pop()
            split = False
            for i in range(3):
                u, v = t3[i], t3[(i + 1) % 3]
                pts = tmap.get((min(u, v), max(u, v)))
                if not pts:
                    continue
                w = t3[(i + 2) % 3]
                seq = pts if u < v else pts[::-1]
                chain = [u] + list(seq) + [v]
                uvc = {u: uv3[i], v: uv3[(i + 1) % 3], w: uv3[(i + 2) % 3]}
                for p in seq:
                    uvc[p] = lerp_uv(u, v, p, uv3[i], uv3[(i + 1) % 3])
                pieces = []
                for j in range(len(chain) - 1):
                    q0, q1 = chain[j], chain[j + 1]
                    pieces.append(((q0, q1, w), np.stack([uvc[q0], uvc[q1], uvc[w]])))
                for pc in reversed(pieces):     # LIFO -> pieces come out in order
                    stack.append(pc)
                split = True
                break
            if not split:
                newF.append(t3)
                newUV.append(uv3)
                newM.append(int(MAT[fi]) if MAT is not None else -1)
    nF = np.array(newF, dtype=np.int64).reshape(-1, 3)
    nUV = np.stack(newUV) if UV is not None else None
    nM = np.array(newM, dtype=np.int64)
    verts = {p for pts in tmap.values() for p in pts}
    return nF, nUV, nM, len(verts), len(tmap)


def _signed_volumes(V: np.ndarray, F: np.ndarray, patch: np.ndarray, npatch: int):
    """Signed volume and area-weighted score per patch, origin at each patch centroid."""
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cen = (a + b + c) / 3
    cnt = np.bincount(patch, minlength=npatch).astype(np.float64)
    o = np.zeros((npatch, 3))
    for k in range(3):
        o[:, k] = np.bincount(patch, weights=cen[:, k], minlength=npatch) / np.maximum(cnt, 1)
    oo = o[patch]
    vol = np.einsum("ij,ij->i", a - oo, np.cross(b - oo, c - oo)) / 6.0
    return np.bincount(patch, weights=vol, minlength=npatch)


def _ray_parity_inside(points: np.ndarray, V: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Parity of ray crossings of a closed triangle soup, one ray per point (irrational direction)."""
    d = np.array([0.5773502691896258, 0.3711447631829813, 0.7266355103414092])
    d /= np.linalg.norm(d)
    v0 = V[tris[:, 0]]
    e1 = V[tris[:, 1]] - v0
    e2 = V[tris[:, 2]] - v0
    pvec = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, pvec)
    good = np.abs(det) > 1e-14 * max(1.0, float(np.abs(det).max()))
    inv_det = np.zeros_like(det)
    inv_det[good] = 1.0 / det[good]
    out = np.zeros(len(points), dtype=bool)
    step = max(1, int(3_000_000 // max(len(tris), 1)))
    for s in range(0, len(points), step):
        o = points[s:s + step]
        tvec = o[:, None, :] - v0[None]
        u = np.einsum("kmj,mj->km", tvec, pvec) * inv_det
        q = np.cross(tvec, e1[None])
        v = np.einsum("j,kmj->km", d, q) * inv_det
        t = np.einsum("mj,kmj->km", e2, q) * inv_det
        hit = good[None] & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-12)
        out[s:s + step] = (hit.sum(axis=1) % 2) == 1
    return out


def _orient(V: np.ndarray, F: np.ndarray, diag: float):
    """Return (flip mask (m,), info).  Winding made consistent per patch, then outward per closed shell."""
    m = len(F)
    lo, hi, sign, inv, cnt = _half_edges(F, len(V))
    c = cnt[inv]
    two = np.nonzero(c == 2)[0]
    two = two[np.argsort(inv[two], kind="stable")]
    h1, h2 = two[0::2], two[1::2]
    f1, f2 = (h1 // 3).tolist(), (h2 // 3).tolist()
    rel = (-(sign[h1].astype(np.int64)) * sign[h2]).tolist()
    adj: list[list[tuple[int, int]]] = [[] for _ in range(m)]
    for f, g, r in zip(f1, f2, rel):
        adj[f].append((g, r))
        adj[g].append((f, r))
    orient = [0] * m
    patch = [-1] * m
    npatch = 0
    conflicts = 0
    for seed in range(m):
        if orient[seed]:
            continue
        orient[seed] = 1
        patch[seed] = npatch
        stack = [seed]
        while stack:
            f = stack.pop()
            of = orient[f]
            for g, r in adj[f]:
                want = r * of
                if orient[g] == 0:
                    orient[g] = want
                    patch[g] = npatch
                    stack.append(g)
                elif orient[g] != want:
                    conflicts += 1
        npatch += 1
    orient_a = np.array(orient, dtype=np.int8)
    patch_a = np.array(patch, dtype=np.int64)

    # faces as oriented by the BFS
    Fo = F.copy()
    fl = orient_a < 0
    Fo[fl] = Fo[fl][:, [0, 2, 1]]

    boundary_face = np.zeros(m, dtype=bool)
    boundary_face[(np.nonzero(c == 1)[0]) // 3] = True
    open_patch = np.bincount(patch_a, weights=boundary_face.astype(float), minlength=npatch) > 0

    vols = _signed_volumes(V, Fo, patch_a, npatch)
    a, b, cc = V[Fo[:, 0]], V[Fo[:, 1]], V[Fo[:, 2]]
    area = np.linalg.norm(np.cross(b - a, cc - a), axis=1) / 2
    parea = np.bincount(patch_a, weights=area, minlength=npatch)

    # nesting depth of closed shells (cavities point inwards)
    closed_ids = [p for p in range(npatch) if not open_patch[p] and abs(vols[p]) > 1e-12 * diag ** 3]
    faces_of = {p: np.nonzero(patch_a == p)[0] for p in closed_ids}
    bbox = {}
    for p in closed_ids:
        vs = np.unique(F[faces_of[p]])
        bbox[p] = (V[vs].min(axis=0), V[vs].max(axis=0), vs)
    depth = {p: 0 for p in closed_ids}
    tol = 1e-9 * diag
    for p in closed_ids:
        pmin, pmax, pv = bbox[p]
        sample = pv if len(pv) <= 48 else pv[np.linspace(0, len(pv) - 1, 48).astype(int)]
        for q in closed_ids:
            if q == p:
                continue
            qmin, qmax, _ = bbox[q]
            if (pmin >= qmin - tol).all() and (pmax <= qmax + tol).all():
                if _ray_parity_inside(V[sample], V, F[faces_of[q]]).all():
                    depth[p] += 1

    pflip = np.ones(npatch, dtype=np.int8)
    cavities = guessed = ambiguous = 0
    for p in range(npatch):
        if p in depth:
            want = -1 if depth[p] % 2 else 1
            if depth[p] % 2:
                cavities += 1
            if vols[p] * want < 0:
                pflip[p] = -1
        elif open_patch[p]:
            if parea[p] <= 0:
                continue
            score = 3 * vols[p]       # == sum(area * n . (c - centroid))
            if abs(score) / (parea[p] * diag) > 1e-6:
                guessed += 1
                if score < 0:
                    pflip[p] = -1
            else:
                ambiguous += 1
    final = orient_a * pflip[patch_a]
    info = {
        "patches": npatch, "closed": int((~open_patch).sum()), "open": int(open_patch.sum()),
        "conflicts": conflicts, "cavities": cavities, "guessed": guessed, "ambiguous": ambiguous,
    }
    return final < 0, info


@dataclass
class Cleaned:
    V: np.ndarray
    F: np.ndarray
    UV: np.ndarray | None
    MAT: np.ndarray
    fixes: dict
    info: dict
    COL: np.ndarray | None = None


def _clean(V, F, UV, MAT, eps_rel: float, keep_winding: bool = False, COL=None) -> Cleaned:
    """Weld, drop degenerate/duplicate faces, split T-junctions, fix winding. Pure and deterministic.

    ``COL`` (m, 3, 4): colours per corner or None; they take the same way as the UVs.

    ``keep_winding``: the faces are already oriented (they come from an earlier cleaning), so only
    report on the winding.  The best guess for an open patch can tip over when the patch gets coarser.
    """
    uv_width = 0 if UV is None else UV.shape[2]
    if COL is not None:                  # one array of corner values through all the steps below
        UV = COL if UV is None else np.concatenate([UV, COL], axis=2)
    used = np.unique(F)
    pts = V[used]
    diag = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))
    if not diag > 0:
        raise UnfoldError("MESH_DEGENERATE", "The model has no size (all vertices coincide).", {})
    eps = eps_rel * diag

    rep = _weld_clusters(pts, eps)
    remap = np.arange(len(V))
    remap[used] = used[rep]
    welded = int(len(used) - len(np.unique(rep)))
    F2 = remap[F]
    UV2, MAT2 = UV, MAT

    a, b, c = V[F2[:, 0]], V[F2[:, 1]], V[F2[:, 2]]
    repeated = (F2[:, 0] == F2[:, 1]) | (F2[:, 1] == F2[:, 2]) | (F2[:, 0] == F2[:, 2])
    area2 = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    maxedge = np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)])
    with np.errstate(divide="ignore", invalid="ignore"):
        height = np.where(maxedge > 0, area2 / maxedge, 0.0)
    degenerate = repeated | (height <= eps)
    n_degenerate = int(degenerate.sum())
    keep = np.nonzero(~degenerate)[0]

    F3 = F2[keep]
    keys = np.sort(F3, axis=1)
    _, first = np.unique(keys, axis=0, return_index=True)
    first = np.sort(first)
    n_duplicate = int(len(F3) - len(first))
    keep = keep[first]
    F3 = F2[keep]
    UV3 = UV2[keep] if UV2 is not None else None
    MAT3 = MAT2[keep]
    if len(F3) == 0:
        raise UnfoldError("MESH_EMPTY", "No faces are left after removing degenerate faces.", {})

    F4, UV4, MAT4, tj_verts, tj_edges = _split_tjunctions(V, F3, UV3, MAT3, eps)

    flip, oinfo = _orient(V, F4, diag)
    if keep_winding:
        flip[:] = False
    F5 = F4.copy()
    F5[flip] = F5[flip][:, [0, 2, 1]]
    UV5 = UV4
    if UV4 is not None:
        UV5 = UV4.copy()
        UV5[flip] = UV5[flip][:, [0, 2, 1], :]

    used2 = np.unique(F5)
    newidx = np.full(len(V), -1, dtype=np.int64)
    newidx[used2] = np.arange(len(used2))
    fixes = {
        "welded_vertices": welded,
        "degenerate_faces_removed": n_degenerate,
        "duplicate_faces_removed": n_duplicate,
        "normals_flipped": int(flip.sum()),
        "t_junctions_split": tj_verts,
    }
    info = dict(oinfo)
    info.update({"diag": diag, "eps_abs": eps, "t_junction_edges": tj_edges})
    COL5 = None
    if COL is not None:
        UV5, COL5 = UV5[..., :uv_width] if uv_width else None, UV5[..., uv_width:]
    return Cleaned(V[used2], newidx[F5], UV5, MAT4, fixes, info, COL5)


# ==========================================================================
# Analysis of the final mesh
# ==========================================================================

def _analyze(V: np.ndarray, F: np.ndarray) -> dict:
    tab = common.edge_table(F)
    counts = np.array([len(x) for x in tab.edge_faces], dtype=np.int64)
    boundary = np.nonzero(counts == 1)[0]
    nonman = np.nonzero(counts >= 3)[0]

    # winding consistency over edges with exactly two faces
    consistent = True
    for k in np.nonzero(counts == 2)[0].tolist():
        (f1, l1), (f2, l2) = tab.edge_faces[k]
        d1 = (int(F[f1, l1]), int(F[f1, (l1 + 1) % 3]))
        d2 = (int(F[f2, l2]), int(F[f2, (l2 + 1) % 3]))
        if d1 == d2:
            consistent = False
            break

    # bodies: faces connected through shared edges (any multiplicity)
    from scipy.sparse import coo_matrix  # noqa: PLC0415
    from scipy.sparse.csgraph import connected_components  # noqa: PLC0415

    rows, cols = [], []
    for fl in tab.edge_faces:
        if len(fl) >= 2:
            f0 = fl[0][0]
            for f, _ in fl[1:]:
                rows.append(f0)
                cols.append(f)
    m = len(F)
    if rows:
        g = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(m, m))
        bodies, _ = connected_components(g, directed=False)
    else:
        bodies = m

    # boundary loops = connected components of the boundary-edge graph
    loops = 0
    if len(boundary):
        be = tab.edges[boundary]
        verts, inv = np.unique(be, return_inverse=True)
        inv = inv.reshape(-1, 2)
        g = coo_matrix((np.ones(len(inv)), (inv[:, 0], inv[:, 1])), shape=(len(verts), len(verts)))
        loops, _ = connected_components(g, directed=False)

    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cr = np.cross(b - a, c - a)
    area = np.linalg.norm(cr, axis=1) / 2
    ctr = V.mean(axis=0)
    volume = float(np.einsum("ij,ij->i", a - ctr, np.cross(b - ctr, c - ctr)).sum() / 6.0)
    watertight = bool(len(boundary) == 0 and len(nonman) == 0 and consistent)
    normals = cr / np.maximum(np.linalg.norm(cr, axis=1), 1e-300)[:, None]
    return {
        "tab": tab, "counts": counts, "boundary": boundary, "nonmanifold": nonman,
        "consistent": consistent, "bodies": int(bodies), "loops": int(loops),
        "area": float(area.sum()), "volume": volume, "watertight": watertight,
        "normals": normals,
    }


def _complexity(F: np.ndarray, tab, normals: np.ndarray) -> dict:
    """Groups of connected triangles whose normals stay within 0.5 degrees of the group's first face."""
    m = len(F)
    adj: list[list[int]] = [[] for _ in range(m)]
    for fl in tab.edge_faces:
        if len(fl) == 2:
            f, g = fl[0][0], fl[1][0]
            adj[f].append(g)
            adj[g].append(f)
    cos_t = math.cos(math.radians(COPLANAR_DEG))
    seen = np.zeros(m, dtype=bool)
    groups = 0
    for s in range(m):
        if seen[s]:
            continue
        groups += 1
        seen[s] = True
        ns = normals[s]
        dq = deque([s])
        while dq:
            f = dq.popleft()
            for g in adj[f]:
                if not seen[g] and float(normals[g] @ ns) >= cos_t:
                    seen[g] = True
                    dq.append(g)
    level = "too_many"
    for name, limit in LEVELS:
        if groups <= limit:
            level = name
            break
    return {
        "level": level, "recommended_max_faces": RECOMMENDED_MAX_FACES,
        "needs_decimation": level == "too_many", "coplanar_groups": groups,
    }


# ==========================================================================
# Preview
# ==========================================================================

_VIEWS = (
    ("iso front", 35.0, 28.0),
    ("iso back", 215.0, 28.0),
    ("front (from -Y)", 0.0, 0.0),
    ("top (from +Z)", 0.0, 90.0),
)


def _camera(az_deg: float, el_deg: float):
    az, el = math.radians(az_deg), math.radians(el_deg)
    w = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    r = np.cross([0.0, 0.0, 1.0], w)
    if np.linalg.norm(r) < 1e-9:
        r = np.array([1.0, 0.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(w, r)
    return w, r, u


def _render_preview(path: Path, V, F, an: dict, title: str) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: PLC0415
    from matplotlib.collections import LineCollection, PolyCollection  # noqa: PLC0415
    from matplotlib.figure import Figure  # noqa: PLC0415

    tab = an["tab"]
    counts = an["counts"]
    normals = an["normals"]
    m = len(F)
    edges = tab.edges

    # edge classes
    feature = np.zeros(len(edges), dtype=bool)
    cos_f = math.cos(math.radians(FEATURE_DEG))
    for k in np.nonzero(counts == 2)[0].tolist():
        (f1, _), (f2, _) = tab.edge_faces[k]
        if float(normals[f1] @ normals[f2]) < cos_f:
            feature[k] = True
    boundary = counts == 1
    nonman = counts >= 3
    face_lists = [np.array([f for f, _ in fl], dtype=np.int64) for fl in tab.edge_faces]

    fig = Figure(figsize=(14, 10.5), dpi=100, facecolor="white")
    FigureCanvasAgg(fig)
    front_rgb = np.array([0.62, 0.75, 0.92])
    back_rgb = np.array([0.96, 0.66, 0.30])
    nchunks = int(min(max(m, 1), 300))
    chunk = int(math.ceil(m / nchunks))

    for vi, (vname, az, el) in enumerate(_VIEWS):
        w, r, u = _camera(az, el)
        P = np.stack([V @ r, V @ u], axis=1)
        depth = V @ w
        fdepth = depth[F].mean(axis=1)
        order = np.argsort(fdepth, kind="stable")           # far -> near
        rank = np.empty(m, dtype=np.int64)
        rank[order] = np.arange(m)
        facing = normals @ w
        light = 0.5 * w - 0.45 * r + 0.6 * u
        light /= np.linalg.norm(light)
        lam = np.abs(normals @ light)
        base = np.where((facing >= 0)[:, None], front_rgb[None], back_rgb[None])
        colors = np.clip(base * (0.40 + 0.60 * lam)[:, None], 0, 1)
        tri2 = P[F]

        ax = fig.add_subplot(2, 2, vi + 1)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(vname, fontsize=11)
        lo, hi = P.min(axis=0), P.max(axis=0)
        mid = (lo + hi) / 2
        half = float(max((hi - lo).max(), 1e-9)) / 2 * 1.08
        ax.set_xlim(mid[0] - half, mid[0] + half)
        ax.set_ylim(mid[1] - half, mid[1] + half)

        edge_rank = np.array([rank[fl].max() for fl in face_lists], dtype=np.int64)
        edge_chunk = edge_rank // chunk
        seg = np.stack([P[edges[:, 0]], P[edges[:, 1]]], axis=1)
        kinds = (
            (feature, "#1a1a1a", 0.9),
            (boundary, "#d62728", 1.6),
            (nonman, "#c000c0", 1.8),
        )
        for ci in range((m + chunk - 1) // chunk):
            ids = order[ci * chunk:(ci + 1) * chunk]
            ax.add_collection(PolyCollection(
                tri2[ids], facecolors=colors[ids], edgecolors=colors[ids], linewidths=0.4, zorder=2 * ci,
            ))
            for mask, col, lw in kinds:
                sel = mask & (edge_chunk == ci)
                if sel.any():
                    ax.add_collection(LineCollection(seg[sel], colors=col, linewidths=lw, zorder=2 * ci + 1))

    fig.suptitle(title, fontsize=12)
    fig.text(
        0.5, 0.012,
        "dark line = fold/feature edge   red = open (boundary) edge   magenta = non-manifold edge   orange = back-facing side",
        ha="center", fontsize=9, color="#444444",
    )
    fig.subplots_adjust(left=0.01, right=0.99, top=0.93, bottom=0.04, wspace=0.02, hspace=0.08)
    import io  # noqa: PLC0415

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, facecolor="white")
    common._atomic_write_bytes(path, buf.getvalue())


# ==========================================================================
# Blender decimation
# ==========================================================================

_BLENDER_DRIVER = r'''
import json, sys
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
inp, outp, target = argv[0], argv[1], int(argv[2])
data = json.load(open(inp, encoding="utf-8"))

mesh = bpy.data.meshes.new("unfold_in")
mesh.from_pydata(data["vertices"], [], data["faces"])
mesh.update()
obj = bpy.data.objects.new("unfold_in", mesh)
bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj

n0 = len(mesh.polygons)
mod = obj.modifiers.new("unfold_decimate", "DECIMATE")
mod.decimate_type = "COLLAPSE"
mod.use_collapse_triangulate = True
ratio = max(min(target / float(n0), 1.0), 0.0001)
best = None
for attempt in range(6):
    mod.ratio = ratio
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    tris = []
    for p in me.polygons:
        vs = list(p.vertices)
        for i in range(1, len(vs) - 1):
            tris.append([vs[0], vs[i], vs[i + 1]])
    verts = [[v.co.x, v.co.y, v.co.z] for v in me.vertices]
    ev.to_mesh_clear()
    n = len(tris)
    if best is None or abs(n - target) < abs(len(best[1]) - target):
        best = (verts, tris)
    if n == 0 or abs(n - target) <= max(2, 0.03 * target):
        break
    ratio = max(min(ratio * target / float(max(n, 1)), 1.0), 0.0001)

verts, tris = best
json.dump({"vertices": verts, "faces": tris, "blender_version": bpy.app.version_string,
           "faces_in": n0}, open(outp, "w", encoding="utf-8"))
'''


def find_blender(explicit: str | None = None) -> Path:
    """Locate the Blender executable (explicit path, $UNFOLD_BLENDER, PATH, usual install folders)."""
    tried: list[str] = []
    if explicit:
        p = Path(explicit).expanduser()
        tried.append(str(p))
        if p.is_dir():   # allow pointing to Blender.app
            for sub in ("Contents/MacOS/Blender", "blender", "blender.exe"):
                if (p / sub).is_file():
                    p = p / sub
                    break
        if p.is_file():
            return p
        raise UnfoldError(
            "BLENDER_NOT_FOUND", f"Blender not found at '{explicit}'.", {"tried": tried},
        )
    env = os.environ.get("UNFOLD_BLENDER")
    if env:
        tried.append(env)
        if Path(env).is_file():
            return Path(env)
    for name in ("blender", "Blender"):
        hit = shutil.which(name)
        tried.append(f"PATH:{name}")
        if hit:
            return Path(hit)
    cands = ["/Applications/Blender.app/Contents/MacOS/Blender",
             str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"),
             "/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender", "/opt/blender/blender",
             str(Path.home() / "blender/blender")]
    for pf in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), r"C:\Program Files"):
        if pf:
            cands += sorted(glob.glob(str(Path(pf) / "Blender Foundation" / "Blender*" / "blender.exe")), reverse=True)
    for cand in cands:
        tried.append(cand)
        if Path(cand).is_file():
            return Path(cand)
    raise UnfoldError(
        "BLENDER_NOT_FOUND",
        "Blender not found for decimation. Install Blender or pass its path with --blender.",
        {"tried": tried},
    )


def _blender_decimate(V: np.ndarray, F: np.ndarray, target: int, exe: Path) -> tuple[np.ndarray, np.ndarray, dict]:
    with tempfile.TemporaryDirectory(prefix="unfold_blender_") as td:
        tdp = Path(td)
        driver = tdp / "decimate_driver.py"
        inp = tdp / "in.json"
        outp = tdp / "out.json"
        driver.write_text(_BLENDER_DRIVER, encoding="utf-8")
        inp.write_text(json.dumps({"vertices": V.tolist(), "faces": F.tolist()}), encoding="utf-8")
        cmd = [str(exe), "-b", "--factory-startup", "--python-exit-code", "1",
               "--python", str(driver), "--", str(inp), str(outp), str(int(target))]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 timeout=BLENDER_TIMEOUT_S, cwd=td)
        except subprocess.TimeoutExpired:
            raise UnfoldError("BLENDER_FAILED", f"Blender ran longer than {BLENDER_TIMEOUT_S}s during decimation.",
                              {"blender": str(exe)}) from None
        except OSError as exc:
            raise UnfoldError("BLENDER_FAILED", f"Cannot run Blender: {exc}", {"blender": str(exe)}) from None
        if res.returncode != 0 or not outp.exists():
            tail = ((res.stderr or "") + "\n" + (res.stdout or "")).strip()[-1200:]
            raise UnfoldError(
                "BLENDER_FAILED",
                f"Blender decimation failed (exit code {res.returncode}).",
                {"blender": str(exe), "returncode": res.returncode, "output_tail": tail},
            )
        try:
            out = json.loads(outp.read_text(encoding="utf-8"))
            V2 = np.array(out["vertices"], dtype=np.float64).reshape(-1, 3)
            F2 = np.array(out["faces"], dtype=np.int64).reshape(-1, 3)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            raise UnfoldError("BLENDER_FAILED", f"Cannot read the Blender result: {exc}", {"blender": str(exe)}) from None
        if len(F2) == 0 or not np.isfinite(V2).all():
            raise UnfoldError("BLENDER_FAILED", "Blender returned an empty mesh after decimation.", {"blender": str(exe)})
        return V2, F2, {"blender_version": out.get("blender_version"), "blender": str(exe)}


# ==========================================================================
# run
# ==========================================================================

UP_RATIO = 1.15


def _up_axis_suspect(V: np.ndarray, name: str, source_up: str, explicit: bool):
    """Warn when the normalized model is much longer along Y than along Z (probably lying down).

    Y-tall only: the fix is a single flag (the source's Z becomes Y after the swap, and back).
    """
    ext = V.max(axis=0) - V.min(axis=0)
    x, y, z = (float(e) for e in ext)
    if not (y >= UP_RATIO * z and y >= x):
        return None
    flag = "--up z" if source_up == "y" else "--up y"
    src = "Y-up" if source_up == "y" else "Z-up"
    how = "you chose this axis" if explicit else "this is the default for the file format"
    msg = (f"The model is much longer along Y ({y:.4g}) than along Z ({z:.4g}); it may be lying on its side "
           f"(the file is treated as {src}; {how}). If the real up axis is "
           f"{'Z of the source file' if source_up == 'y' else 'Y of the source file'}, re-run: /prep {name} {flag}. "
           f"Otherwise ignore this warning; /unfold --height will scale to the current Z height.")
    return warn("UP_AXIS_SUSPECT", msg, size=[x, y, z], suggested_flag=flag, up_explicit=explicit, source_up=source_up)


def _locate_source(paths, state) -> Path:
    rel = state.get("source_file")
    cands: list[Path] = []
    if rel:
        cands.append(paths.root / rel)
    if paths.input.is_dir():
        cands += [p for p in sorted(paths.input.iterdir()) if p.suffix.lower() in SUPPORTED]
    for p in cands:
        if p.is_file():
            return p
    raise UnfoldError(
        "INPUT_NOT_FOUND", "Source 3D file not found in the project's input folder.",
        {"source_file": rel, "input_dir": str(paths.input)},
    )


def _level_message(level: str, groups: int) -> str:
    return f"Complexity: {level} ({groups} non-coplanar face groups; recommended ≤ {RECOMMENDED_MAX_FACES})."


def _embedded_png(mat: dict) -> bytes | None:
    """PNG bytes of the image embedded in the source file, None if there is none or it is unreadable."""
    if "_png" not in mat:
        mat["_png"] = None
        if mat.get("_pil") is not None and mat.get("image") is None:
            try:
                buf = io.BytesIO()
                mat["_pil"].save(buf, format="PNG")
                mat["_png"] = buf.getvalue()
            except Exception:  # noqa: BLE001 - texture is optional
                pass
    return mat["_png"]


def _flat_materials(raw: RawMesh) -> list[int]:
    """Materials that get ``image: null`` in uv_source.json."""
    return [k for k, mat in enumerate(raw.materials) if mat.get("image") is None and _embedded_png(mat) is None]


def _uv_released_warning(raw: RawMesh, mat_idx: np.ndarray, flat: list[int], faces: int) -> dict:
    """UV_RELEASED: the decimator gave up the UVs of the ``flat`` materials (and of faces without one)."""
    present = set(mat_idx.tolist())
    mats = [(k, raw.materials[k]) for k in flat if k in present]
    names = list(dict.fromkeys(m.get("name") or f"material{k}" for k, m in mats))
    msg = f"To reach the target, the UVs of {faces} faces were given up because no image uses them"
    if names:
        msg += f" (materials: {', '.join(names)}" + ("; and faces without a material)" if -1 in present else ")")
    msg += "."
    gone = list(dict.fromkeys(m["_missing"] for _, m in mats if m.get("_missing")))
    if gone:
        msg += (f" Image files that the model refers to were not found: {', '.join(gone)}. To keep these UVs, restore them "
                "next to the original model and create the project again with /new-model.")
    return warn("UV_RELEASED", msg, faces=faces, materials=names)


def _material_entries(paths, raw: RawMesh, used: set) -> tuple[list[dict], list[dict]]:
    """(``materials`` of uv_source.json and paint.json, TEXTURE_MISSING warnings); extracts embedded images.

    ``used``: materials of faces with UVs.  Only for them a lost image matters: without UVs a texture
    cannot be printed, whether its file is there or not.
    """
    lost: list[dict] = []
    mats = []
    for k, mat in enumerate(raw.materials):
        entry = {"name": mat.get("name") or f"material{k}", "image": mat.get("image"),
                 "base_color": mat.get("base_color")}
        png = _embedded_png(mat)
        if png is not None:
            try:
                paths.work.mkdir(parents=True, exist_ok=True)
                img_path = paths.work / f"texture_{k}.png"
                common._atomic_write_bytes(img_path, png)
                entry["image"] = paths.rel(img_path)
            except Exception:  # noqa: BLE001 - texture is optional
                entry["image"] = None
        if "alpha_mode" in mat:
            entry.update(alpha_mode=mat["alpha_mode"], alpha_cutoff=mat["alpha_cutoff"])
        if mat.get("_wrap"):
            entry["wrap"] = mat["_wrap"]
        gone = mat.get("_missing")
        if gone and k in used and entry["image"] is None:
            entry["missing_image"] = gone
            one = warn("TEXTURE_MISSING", f"Image {gone} of material {entry['name']} was not found, so the material has only its "
                       "flat colour. To print the texture, restore the file next to the original model and create the project "
                       "again with /new-model.", material=entry["name"], image=gone)
            if one not in lost:              # primitives that share a material have an entry each
                lost.append(one)
        mats.append(entry)
    return mats, lost


def _name_default(mats: list[dict], rows: list[dict], source_rel: str) -> None:
    """Give the faces without a material (-1) a colourless one at the end of ``mats``."""
    if any(r["material"] < 0 for r in rows):
        mats.append({"name": "default", "image": None, "base_color": None})
        if _is_gltf(source_rel):
            mats[-1].update(alpha_mode="OPAQUE", alpha_cutoff=0.5)
        for r in rows:
            if r["material"] < 0:
                r["material"] = len(mats) - 1


def _is_gltf(source_rel: str) -> bool:
    return source_rel.lower().endswith((".glb", ".gltf"))


def _uv_mask(cl: Cleaned) -> np.ndarray:
    """Which faces have UVs."""
    return np.zeros(len(cl.F), dtype=bool) if cl.UV is None else np.isfinite(cl.UV).all(axis=(1, 2))


def _uv_rows(cl: Cleaned) -> list[dict]:
    """``faces`` of uv_source.json."""
    return [{"face": i, "material": int(cl.MAT[i]), "uv": cl.UV[i].tolist()} for i in np.nonzero(_uv_mask(cl))[0].tolist()]


def _write_uv_source(paths, raw: RawMesh, cl: Cleaned, mesh_hash: str, source_rel: str) -> list[dict] | None:
    """Write work/uv_source.json (and extract embedded images); returns the TEXTURE_MISSING warnings.

    None if there are no UVs and so nothing was written.
    """
    rows = _uv_rows(cl)
    if not rows:
        return None
    mats, lost = _material_entries(paths, raw, {r["material"] for r in rows})
    _name_default(mats, rows, source_rel)
    common.write_json(paths.uv_source, {
        "version": 1, "mesh_hash": mesh_hash, "source_file": source_rel, "materials": mats, "faces": rows,
    })
    return lost


# --------------------------------------------------------------------------
# paint.json (contract section 5b)
# --------------------------------------------------------------------------

CORNER_INSET = 1e-3           # colours are looked up this far from a corner towards the middle of its face


def _hide_colors(raw: RawMesh, source_rel: str) -> None:
    """Outside glTF an image hides the colours of the mesh, because there it is what the author sees."""
    if raw.colors is None or _is_gltf(source_rel):
        return
    raw.colors[~np.isin(raw.material, [-1, *_flat_materials(raw)])] = np.nan
    if not np.isfinite(raw.colors).all(axis=(1, 2)).any():
        raw.colors = None


def _colored(cl: Cleaned) -> np.ndarray:
    """Which faces have vertex or face colours."""
    return np.zeros(len(cl.F), dtype=bool) if cl.COL is None else np.isfinite(cl.COL).all(axis=(1, 2))


def _paint_rows(raw: RawMesh, cl: Cleaned) -> list[dict]:
    """``faces`` of paint.json: flat colours without UVs, and vertex or face colours."""
    has_uv = _uv_mask(cl)
    tinted = [k for k, mat in enumerate(raw.materials) if mat.get("base_color") is not None]
    flat = ~has_uv & np.isin(cl.MAT, tinted)
    colored = _colored(cl)
    rows = []
    for i in np.nonzero(flat | colored)[0].tolist():
        row = {"face": i, "material": int(cl.MAT[i])}
        if has_uv[i]:
            row["uv"] = cl.UV[i].tolist()
        if colored[i]:
            row["colors"] = cl.COL[i].tolist()
        rows.append(row)
    return rows


def _write_paint(paths, raw: RawMesh, cl: Cleaned, mesh_hash: str, source_rel: str) -> bool:
    """Write work/paint.json if a face needs it, else delete the one of an earlier run."""
    rows = _paint_rows(raw, cl)
    if not rows:
        paths.paint.unlink(missing_ok=True)
        return False
    mats, _ = _material_entries(paths, raw, set(cl.MAT[_uv_mask(cl)].tolist()))
    _name_default(mats, rows, source_rel)
    _write_paint_json(paths, mesh_hash, source_rel, mats, rows)
    return True


def _write_paint_json(paths, mesh_hash: str, source_rel: str, mats: list[dict], rows: list[dict], baked: bool = False) -> None:
    common.write_json(paths.paint, {
        "version": 1, "mesh_hash": mesh_hash, "source_file": source_rel, "baked": baked, "materials": mats, "faces": rows,
    })


def _transfer_colors(old: Cleaned, new: Cleaned) -> np.ndarray | None:
    """Colours of ``old`` for every corner of the reduced mesh ``new``, from the closest point of the old surface.

    The point is taken slightly inside the new face: exactly on a corner, faces of different colours
    meet and any of them is as close as the right one.
    """
    if old.COL is None:
        return None
    from bake import closest  # noqa: PLC0415

    P = new.V[new.F]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
    points = P + CORNER_INSET * (P.mean(axis=1, keepdims=True) - P)
    face, bary = closest(old.V, old.F, points.reshape(-1, 3), np.repeat(n, 3, axis=0),
                         allowed=lambda point, f: old.MAT[f] == new.MAT[point // 3])
    C = np.clip(np.einsum("nk,nkc->nc", bary, old.COL[face]), 0.0, 1.0)
    C[face < 0] = np.nan                 # no face of that material
    return C.reshape(-1, 3, 4)


def _coarse_warnings(old: Cleaned, cl: Cleaned, hint: str = "") -> list[dict]:
    """[COLORS_COARSE] if the reduced mesh ``cl`` has colours, which are now one per corner.

    Not if all of ``old`` has one single colour: then nothing is lost.
    """
    count = int(_colored(cl).sum())
    if not count or (_colored(old).all() and (np.ptp(old.COL.reshape(-1, 4), axis=0) == 0).all()):
        return []
    return [warn("COLORS_COARSE", f"The vertex or face colours were carried over to the corners of the {count} coloured faces of the "
                 "reduced mesh; detail between the corners is lost." + hint, faces=count)]


# --------------------------------------------------------------------------
# Baking (contract section 5c)
# --------------------------------------------------------------------------

def _can_bake(raw: RawMesh, cl: Cleaned) -> bool:
    """Is there anything to print: an image, a flat colour or colours of the mesh?"""
    blank = [k for k in _flat_materials(raw) if raw.materials[k].get("base_color") is None]
    shown = _uv_mask(cl) & ~np.isin(cl.MAT, [-1, *blank])
    return bool(shown.any()) or bool(_paint_rows(raw, cl))


def _bake(paths, raw: RawMesh, old: Cleaned, new: Cleaned, source_rel: str, seam_source: str) -> tuple:
    """(atlas image, its UVs, warnings): the look of ``old`` painted onto the faces of ``new``.

    ``seam_source``: the project's setting, which may ask for seams that a baked mesh does not have.
    """
    from artwork import Look  # noqa: PLC0415
    from bake import bake as paint_atlas  # noqa: PLC0415

    rows = {r["face"]: r for r in _uv_rows(old)}
    mats, lost = _material_entries(paths, raw, {r["material"] for r in rows.values()})
    rows.update({r["face"]: r for r in _paint_rows(raw, old)})
    _name_default(mats, list(rows.values()), source_rel)
    faces = {f: (r["material"], np.array(r["uv"]) if "uv" in r else None, np.array(r["colors"]) if "colors" in r else None)
             for f, r in sorted(rows.items())}
    look = Look(mats, Path(source_rel).suffix.lower(), faces, lambda rel: _project_file(paths, rel))
    image, uv = paint_atlas(old.V, old.F, look, new.V, new.F)
    auto = ""
    if seam_source in ("uv", "material"):
        auto = f" This project is set to --seams {seam_source}, so run: /unfold {paths.name} --seams auto."
    return image, uv, [*lost, warn(
        "TEXTURE_BAKED", f"The picture was repainted onto the {len(new.F)} faces of the reduced mesh (work/baked.png, "
        f"{image.size[0]} x {image.size[1]} pixels). The reduced mesh has no UV seams, so /unfold --seams uv and "
        "--seams material are not available; auto and parts work." + auto, faces=int(len(new.F)), size=list(image.size))]


def _project_file(paths, rel: str) -> Path | None:
    """An existing file inside the project folder, else None."""
    p = (paths.root / rel).resolve()
    return p if p.is_relative_to(paths.root.resolve()) and p.is_file() else None


def _write_baked(paths, image, uv: np.ndarray, mesh_hash: str, source_rel: str) -> None:
    """Write work/baked.png and the paint.json that puts it on every face."""
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    common._atomic_write_bytes(paths.baked, buf.getvalue())
    _write_paint_json(paths, mesh_hash, source_rel, [{"name": "baked", "image": paths.rel(paths.baked), "base_color": None}],
                      [{"face": i, "material": 0, "uv": t} for i, t in enumerate(np.asarray(uv).tolist())], baked=True)


# --------------------------------------------------------------------------
# Self-intersections after a reduction (contract section 5a)
# --------------------------------------------------------------------------

def _compare_intersections(old: Cleaned, new: Cleaned) -> tuple[dict, list[dict]]:
    """(the two counts of ``decimation``, [DECIMATE_INTERSECTS] if the reduction added some)."""
    from intersect import intersecting_pairs  # noqa: PLC0415

    before, pairs = len(intersecting_pairs(old.V, old.F)), intersecting_pairs(new.V, new.F)
    counts = {"intersections_before": before, "intersections_after": len(pairs)}
    if len(pairs) <= before:
        return counts, []
    return counts, [warn(
        "DECIMATE_INTERSECTS", f"After the reduction {len(pairs)} pairs of faces cut through each other (before: {before}), so "
        "the paper would collide there. Look at preview_3d.png; a higher --decimate target usually helps.",
        before=before, after=len(pairs), faces=np.unique(pairs)[:20].tolist())]


def _pick_decimator(decimator: str | None, blender: str | None) -> str:
    """Default is the built-in one; a Blender path alone means Blender."""
    if decimator is None:
        return "blender" if blender else "builtin"
    if decimator not in DECIMATORS:
        raise UnfoldError("BAD_DECIMATE", f"--decimator accepts only {' or '.join(DECIMATORS)}, got {decimator!r}.",
                          {"decimator": decimator})
    if blender and decimator == "builtin":
        raise UnfoldError("BAD_DECIMATE", "--blender cannot be combined with --decimator builtin.",
                          {"decimator": decimator, "blender": str(blender)})
    return decimator


def run(name, weld_epsilon=None, up=None, decimate=None, blender=None, decimator=None,
        drop_uv=False, bake=False) -> dict:
    paths = common.get_paths(name)
    state = common.load_state(paths)
    settings = state.get("settings") or {}
    eps_rel = weld_epsilon if weld_epsilon is not None else settings.get("weld_epsilon", common.DEFAULT_SETTINGS["weld_epsilon"])
    try:
        eps_rel = float(eps_rel)
    except (TypeError, ValueError):
        eps_rel = float("nan")
    if not (0 <= eps_rel < 0.1):
        raise UnfoldError("BAD_EPSILON", f"weld_epsilon must be in [0, 0.1) (relative to the bbox diagonal), got {weld_epsilon!r}.",
                          {"weld_epsilon": weld_epsilon})
    explicit_up = up is not None          # None = automatic (glTF Y-up, others Z-up)
    up = str(up).lower() if explicit_up else None
    if explicit_up and up not in ("z", "y"):
        raise UnfoldError("BAD_UP", f"--up accepts only z or y, got {up!r}.", {"up": up})
    if decimate is not None:
        if isinstance(decimate, bool) or int(decimate) != decimate or decimate < 4:
            raise UnfoldError("BAD_DECIMATE", f"--decimate needs an integer ≥ 4 (target face count), got {decimate!r}.", {"decimate": decimate})
        decimate = int(decimate)
    method = _pick_decimator(decimator, blender)
    if drop_uv and (decimate is None or method != "builtin"):
        raise UnfoldError("BAD_DECIMATE", "--drop-uv works only together with --decimate and the built-in decimator.",
                          {"drop_uv": True, "decimate": decimate, "decimator": method})
    if bake and (decimate is None or method != "builtin" or drop_uv):
        raise UnfoldError("BAD_DECIMATE", "--bake works only together with --decimate and the built-in decimator, "
                          "and not with --drop-uv.", {"bake": True, "decimate": decimate, "decimator": method, "drop_uv": bool(drop_uv)})
    exe = find_blender(blender) if decimate is not None and method == "blender" else None   # fail early

    src = _locate_source(paths, state)
    source_rel = paths.rel(src)
    raw = _load_mesh(src, paths.root, up)
    warnings: list[dict] = list(raw.notes)
    _hide_colors(raw, source_rel)

    MAT = raw.material if raw.material is not None else np.full(len(raw.faces), -1, dtype=np.int64)
    cl = _clean(raw.vertices, raw.faces, raw.uv, MAT, eps_rel, COL=raw.colors)
    fixes = dict(cl.fixes)
    oinfo = cl.info

    decimation = None
    uv_dropped = False
    picture = None                        # (image, UVs) of a bake
    if decimate is not None:
        before = len(cl.F)
        if before <= decimate:
            decimation = {"method": method, "target": decimate, "faces_before": before, "faces_after": before,
                          "applied": False, "released_uv_faces": 0,
                          "baked": False,
                          "intersections_before": None, "intersections_after": None,
                          "blender": None, "blender_version": None}
            warnings.append(warn("DECIMATE_SKIPPED", f"The model has only {before} faces (≤ {decimate}); no decimation needed."))
        else:
            released = 0
            lower = None                  # face count without UVs and materials, if that would help
            can_bake = baking = False
            flags = (f" --up {up}" if explicit_up else "") + (          # for the commands that warnings suggest
                f" --weld-epsilon {eps_rel:g}" if weld_epsilon is not None else "")
            if method == "blender":
                V2, F2, binfo = _blender_decimate(cl.V, cl.F, decimate, exe)
                UV2, MAT2 = None, np.full(len(F2), -1, dtype=np.int64)
                uv_dropped = raw.has_uv or bool(_paint_rows(raw, cl))
            else:
                from decimate import decimate as builtin_decimate  # noqa: PLC0415

                # new faces stay well above the height that the second cleaning deletes
                min_height = max(4 * eps_rel, 1e-9)
                if drop_uv:
                    V2, F2, UV2, MAT2, _ = builtin_decimate(cl.V, cl.F, None, None, decimate, min_height=min_height)
                    uv_dropped = raw.has_uv or raw.has_material or raw.colors is not None
                else:
                    flat = _flat_materials(raw)
                    V2, F2, UV2, MAT2, dinfo = builtin_decimate(cl.V, cl.F, cl.UV, cl.MAT, decimate, flat,
                                                                min_height=min_height)
                    released = dinfo["released_uv_faces"]
                    if dinfo["limited"]:
                        bare = builtin_decimate(cl.V, cl.F, None, None, decimate, min_height=min_height, guard=bake)
                        n = len(bare[1])
                        lower = n if n < len(F2) else None
                        can_bake = lower is not None and _can_bake(raw, cl)
                        baking = bake and can_bake
                        if baking:
                            (V2, F2, UV2, MAT2, _), released, lower = bare, 0, None
                    if bake and not baking and _colored(cl).any():      # one colour per corner would be too few
                        baking, released, UV2, MAT2 = True, 0, None, np.full(len(F2), -1, dtype=np.int64)
                binfo = {"blender": None, "blender_version": None}
            cl2 = _clean(V2, F2, UV2, MAT2, eps_rel, keep_winding=method == "builtin")
            for k, v in cl2.fixes.items():
                fixes[k] = fixes.get(k, 0) + v
            before_mesh = cl
            cl = cl2
            oinfo = cl2.info
            if released:                  # the second cleaning may have changed the count
                released = int(np.isin(cl.MAT, [-1, *flat]).sum())
            if not uv_dropped and not baking:
                cl.COL = _transfer_colors(before_mesh, cl)
                keep = f" To keep it, re-run: /prep {name} --decimate {decimate} --bake{flags}."
                warnings += _coarse_warnings(before_mesh, cl, keep)
            if baking:
                *picture, notes = _bake(paths, raw, before_mesh, cl, source_rel, settings.get("seam_source", "auto"))
                warnings += notes
            crossings, notes = _compare_intersections(before_mesh, cl)
            warnings += notes
            decimation = {"method": method, "target": decimate, "faces_before": before, "faces_after": int(len(cl.F)),
                          "applied": True, "released_uv_faces": released,
                          "baked": baking,
                          **crossings,
                          "blender": binfo["blender"], "blender_version": binfo["blender_version"]}
            if released:
                warnings.append(_uv_released_warning(raw, cl.MAT, flat, released))
            if uv_dropped:
                what = "UV/materials" if raw.colors is None else "UV/materials/vertex colours"
                warnings.append(warn("UV_DROPPED", f"{what} dropped as requested with --drop-uv." if drop_uv else
                                     f"{what} dropped because Blender decimation changed the mesh."))
            if method == "builtin" and len(cl.F) > decimate:
                hint = ""
                if lower is not None:
                    hint = (f" UVs and materials are what blocks it: without them about {lower} faces are possible, "
                            f"re-run: /prep {name} --decimate {decimate} --drop-uv{flags}.")
                    if can_bake:
                        hint = (f" UVs and materials are what blocks it: without them about {lower} faces are possible. "
                                f"To repaint the picture onto the reduced mesh, re-run: /prep {name} --decimate {decimate} --bake{flags}. "
                                f"To give the picture up, re-run: /prep {name} --decimate {decimate} --drop-uv{flags}.")
                warnings.append(warn(
                    "DECIMATE_LIMITED",
                    f"Decimation stopped at {len(cl.F)} faces (target {decimate}): going further would change the topology, "
                    "turn faces over or move an open border, material boundary or UV seam." + hint,
                    target=decimate, faces=int(len(cl.F)),
                ))

    V, F = cl.V, cl.F
    an = _analyze(V, F)
    tab = an["tab"]
    cx = _complexity(F, tab, an["normals"])

    # ---- warnings from the cleaning stage ----
    if fixes.get("t_junctions_split"):
        warnings.append(warn(
            "T_JUNCTION",
            f"Found {fixes['t_junctions_split']} vertices lying in the middle of another edge (T-junctions) that made false open edges; the edges were split to reconnect them.",
            count=int(fixes["t_junctions_split"]),
        ))
    if oinfo.get("conflicts"):
        warnings.append(warn(
            "NON_ORIENTABLE",
            f"The mesh has {oinfo['conflicts']} places where face orientation cannot be made consistent (non-orientable surface, Moebius-strip style).",
            count=int(oinfo["conflicts"]),
        ))
    if oinfo.get("guessed") or oinfo.get("ambiguous"):
        warnings.append(warn(
            "ORIENTATION_GUESSED",
            f"{oinfo.get('guessed', 0)} open mesh patches had their normal direction chosen by the 'point away from the patch centre' rule; "
            f"{oinfo.get('ambiguous', 0)} flat patches kept their original direction. Check preview_3d.png (orange faces are inner faces).",
            guessed=int(oinfo.get("guessed", 0)), ambiguous=int(oinfo.get("ambiguous", 0)),
        ))
    if oinfo.get("cavities"):
        warnings.append(warn("CAVITY_SHELL", f"{oinfo['cavities']} shells lying inside another shell were kept as hollow cavities (normals point into the cavity).",
                             count=int(oinfo["cavities"])))
    bnd_ids = [tab.ids[i] for i in an["boundary"].tolist()]
    nm_ids = [tab.ids[i] for i in an["nonmanifold"].tolist()]
    if bnd_ids:
        warnings.append(warn(
            "OPEN_MESH",
            f"Open mesh: {len(bnd_ids)} boundary edges in {an['loops']} loops (for example {', '.join(bnd_ids[:5])}). A closed mesh is needed to fold into a model.",
            edge=bnd_ids[0], edges=bnd_ids[:20], count=len(bnd_ids), loops=an["loops"],
        ))
    for i in an["nonmanifold"].tolist()[:100]:
        warnings.append(warn(
            "NON_MANIFOLD",
            f"Edge {tab.ids[i]} is shared by {int(an['counts'][i])} faces (non-manifold).",
            edge=tab.ids[i], faces=int(an["counts"][i]),
        ))
    if len(nm_ids) > 100:
        warnings.append(warn("NON_MANIFOLD", f"{len(nm_ids)} non-manifold edges in total (only the first 100 are listed).", count=len(nm_ids)))
    if cx["level"] == "too_many":
        warnings.append(warn("TOO_COMPLEX", _level_message(cx["level"], cx["coplanar_groups"]) + " Consider --decimate.",
                             groups=cx["coplanar_groups"]))
    if an["bodies"] > 1:
        warnings.append(warn("MULTIPLE_BODIES", f"The mesh consists of {an['bodies']} separate bodies.", count=an["bodies"]))

    sus = _up_axis_suspect(V, name, raw.source_up, explicit_up)
    if sus:
        warnings.append(sus)

    # ---- write files ----
    paths.work.mkdir(parents=True, exist_ok=True)
    common.write_normalized(paths.normalized, V, F)
    mesh_hash = common.file_hash(paths.normalized)

    files = [paths.rel(paths.normalized)]
    uv_written = False
    if raw.has_uv and not uv_dropped:
        lost = _write_uv_source(paths, raw, cl, mesh_hash, source_rel)
        uv_written = lost is not None
        warnings += lost or []
    if uv_written:
        files.append(paths.rel(paths.uv_source))
    elif paths.uv_source.exists():
        paths.uv_source.unlink()       # stale from an earlier run
    if picture is None:
        paths.baked.unlink(missing_ok=True)
        if _write_paint(paths, raw, cl, mesh_hash, source_rel):
            files.append(paths.rel(paths.paint))
    else:
        _write_baked(paths, *picture, mesh_hash, source_rel)
        files += [paths.rel(paths.paint), paths.rel(paths.baked)]

    vmin, vmax = V.min(axis=0), V.max(axis=0)
    report = {
        "version": 1, "source_file": source_rel, "mesh_hash": mesh_hash,
        "up_axis": raw.source_up, "normalized_up": "z",
        "weld_epsilon": eps_rel, "weld_distance": oinfo.get("eps_abs"),
        "vertices": int(len(V)), "faces": int(len(F)), "edges": int(len(tab.edges)), "bodies": an["bodies"],
        "bbox_min": vmin.tolist(), "bbox_max": vmax.tolist(), "size": (vmax - vmin).tolist(),
        "surface_area": an["area"], "volume": an["volume"] if an["watertight"] else None,
        "watertight": an["watertight"], "winding_consistent": an["consistent"],
        "euler": int(len(V) - len(tab.edges) + len(F)),
        "fixes": fixes,
        "boundary_edges": bnd_ids, "boundary_loops": an["loops"], "non_manifold_edges": nm_ids,
        "has_uv": bool(raw.has_uv), "has_material": bool(raw.has_material), "uv_source_written": uv_written,
        "complexity": cx, "decimation": decimation,
        "warnings": warnings,
    }
    common.write_json(paths.mesh_report, report)
    files.append(paths.rel(paths.mesh_report))

    title = (f"{name}: {len(V)} vertices, {len(F)} faces, {an['bodies']} body(ies), "
             f"{'watertight' if an['watertight'] else 'NOT watertight'}, complexity {cx['level']}")
    _render_preview(paths.preview_3d, V, F, an, title)
    files.append(paths.rel(paths.preview_3d))

    summary = {
        "vertices": report["vertices"], "faces": report["faces"], "edges": report["edges"], "bodies": an["bodies"],
        "size": report["size"], "surface_area": report["surface_area"], "volume": report["volume"],
        "watertight": an["watertight"], "winding_consistent": an["consistent"], "euler": report["euler"],
        "boundary_edges": len(bnd_ids), "boundary_loops": an["loops"], "non_manifold_edges": len(nm_ids),
        "fixes": fixes, "complexity": cx, "decimation": decimation,
        "has_uv": report["has_uv"], "has_material": report["has_material"],
        "up_axis": raw.source_up, "mesh_hash": mesh_hash, "weld_epsilon": eps_rel,
    }
    return {"project": name, "summary": summary, "warnings": warnings, "files": files}


# ==========================================================================
# CLI
# ==========================================================================

def _cli(argv: list[str]) -> dict:
    ap = argparse.ArgumentParser(
        prog="mesh_prep.py",
        description="Normalize a 3D mesh into work/normalized.obj (weld vertices, drop degenerate faces, outward normals, Z-up).",
    )
    ap.add_argument("name", help="project name")
    ap.add_argument("--weld-epsilon", type=float, default=None,
                    help="vertex weld threshold, relative to the bbox diagonal (default from state.json, 1e-5)")
    ap.add_argument("--up", choices=["z", "y"], default=None,
                    help="up axis of the source file: glTF defaults to Y-up, everything else to Z-up; use --up z for a glTF that is really Z-up")
    ap.add_argument("--decimate", type=int, default=None, metavar="N", help="decimate to at most N faces (keeps UVs and materials)")
    ap.add_argument("--decimator", choices=DECIMATORS, default=None,
                    help="builtin (default, no extra software) or blender (drops UVs and materials)")
    ap.add_argument("--blender", default=None, metavar="PATH", help="path to Blender (found automatically by default); implies --decimator blender")
    ap.add_argument("--drop-uv", action="store_true",
                    help="discard UVs and materials before the built-in decimation, so that they cannot limit it")
    ap.add_argument("--bake", action="store_true",
                    help="repaint the picture on the reduced mesh, if UVs and materials stop the built-in decimation or the model has vertex or face colours")
    ns = ap.parse_args(argv)
    if ns.blender is not None and ns.decimator == "builtin":
        ap.error("--blender cannot be combined with --decimator builtin")
    if ns.drop_uv and (ns.decimate is None or ns.blender is not None or ns.decimator == "blender"):
        ap.error("--drop-uv works only together with --decimate and the built-in decimator")
    if ns.bake and (ns.decimate is None or ns.blender is not None or ns.decimator == "blender" or ns.drop_uv):
        ap.error("--bake works only together with --decimate and the built-in decimator, and not with --drop-uv")
    return run(ns.name, weld_epsilon=ns.weld_epsilon, up=ns.up, decimate=ns.decimate, blender=ns.blender,
               decimator=ns.decimator, drop_uv=ns.drop_uv, bake=ns.bake)


main = common.cli(SCRIPT, _cli)

if __name__ == "__main__":
    sys.exit(main())
