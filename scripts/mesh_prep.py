"""mesh_prep: load a 3D file, clean it up and write ``work/normalized.obj``.

Usage:
    .venv/bin/python scripts/mesh_prep.py <name> [--weld-epsilon 1e-5] [--up z|y]
                                          [--decimate N] [--blender PATH]

Pipeline (see docs/CONTRACT.md sections 1, 2, 5):

1. load .obj (own parser, concave n-gons by ear clipping) / .stl / .glb / .gltf
   (scene flattened with node transforms, mirrored transforms re-wound,
   Y-up -> Z-up) / .ply / .off (through trimesh);
2. weld vertices (epsilon relative to the bbox diagonal), drop degenerate and
   duplicate faces, split T-junctions;
3. make the winding consistent per patch, outward per closed shell (a shell
   nested inside another one is kept as a cavity), best guess for open patches;
4. optional ``--decimate N`` through Blender in background mode, then cleaned again;
5. write normalized.obj, uv_source.json (if the input had UVs), mesh_report.json
   and preview_3d.png.

Never writes into ``input/`` and never touches ``state.json``.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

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

def _parse_mtl(path: Path) -> dict[str, dict]:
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
                    cur["map"] = parts[-1].replace("\\", "/")
            except ValueError:
                pass
    return out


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
                for fn in s.split(None, 1)[1:]:
                    cand = path.parent / fn.strip().replace("\\", "/")
                    if cand.is_file():
                        mtl_defs.update(_parse_mtl(cand))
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

    materials: list[dict] = []
    for name in mat_names:
        d = mtl_defs.get(name)
        image = None
        color = None
        if d:
            if d["kd"] is not None:
                color = [float(d["kd"][0]), float(d["kd"][1]), float(d["kd"][2]), float(d["d"])]
            if d["map"]:
                cand = (path.parent / d["map"])
                if cand.is_file():
                    try:
                        image = cand.resolve().relative_to(root.resolve()).as_posix()
                    except ValueError:
                        image = None
        materials.append({"name": name, "image": image, "base_color": color})
    return RawMesh(
        V, F, uv_arr, np.array(tri_m, dtype=np.int64), materials,
        has_uv=has_uv, has_material=saw_usemtl, source_up="z", notes=notes,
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


def _load_trimesh_scene(path: Path, ext: str) -> RawMesh:
    trimesh = _import_trimesh()
    try:
        loaded = trimesh.load(str(path), force="scene", process=False)
    except Exception as exc:  # noqa: BLE001
        raise _err_unreadable(path, f"{type(exc).__name__}: {exc}") from None

    graph_items: list[tuple[str, np.ndarray, object]] = []
    try:
        if ext in (".glb", ".gltf"):
            for node in sorted(loaded.graph.nodes_geometry):
                T, gname = loaded.graph[node]
                graph_items.append((node, np.asarray(T, dtype=np.float64), loaded.geometry[gname]))
        else:
            for gname in sorted(loaded.geometry):
                graph_items.append((gname, np.eye(4), loaded.geometry[gname]))
    except Exception as exc:  # noqa: BLE001
        raise _err_unreadable(path, f"cannot traverse the scene: {type(exc).__name__}: {exc}") from None

    Vs, Fs, UVs, Ms = [], [], [], []
    materials: list[dict] = []
    has_uv = False
    has_mat = False
    mirrored = 0
    base = 0
    for _node, T, geom in graph_items:
        if not hasattr(geom, "faces") or not hasattr(geom, "vertices"):
            continue
        faces = np.asarray(geom.faces, dtype=np.int64).reshape(-1, 3)
        verts = np.asarray(geom.vertices, dtype=np.float64).reshape(-1, 3)
        if len(faces) == 0:
            continue
        uv, minfo = _trimesh_visual(geom, faces)
        verts = verts @ T[:3, :3].T + T[:3, 3]
        if np.linalg.det(T[:3, :3]) < 0:        # mirrored node: winding flips
            faces = faces[:, [0, 2, 1]]
            if uv is not None:
                uv = uv[:, [0, 2, 1], :]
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
    up = "y" if ext in (".glb", ".gltf") else "z"
    return RawMesh(
        V, F, np.concatenate(UVs) if has_uv else None, np.concatenate(Ms), materials,
        has_uv=has_uv, has_material=has_mat, source_up=up, notes=notes,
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
    """Split boundary edges at vertices lying inside them. Returns (F, UV, MAT, n_vertices, n_edges)."""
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


def _clean(V, F, UV, MAT, eps_rel: float) -> Cleaned:
    """Weld, drop degenerate/duplicate faces, split T-junctions, fix winding. Pure and deterministic."""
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
    return Cleaned(V[used2], newidx[F5], UV5, MAT4, fixes, info)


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


def _write_uv_source(paths, raw: RawMesh, cl: Cleaned, mesh_hash: str, source_rel: str) -> bool:
    """Write work/uv_source.json; returns True if written (and extracts embedded images)."""
    UV = cl.UV
    if UV is None:
        return False
    ok = np.isfinite(UV).all(axis=(1, 2))
    if not ok.any():
        return False
    mats = []
    for k, mat in enumerate(raw.materials):
        entry = {"name": mat.get("name") or f"material{k}", "image": mat.get("image"),
                 "base_color": mat.get("base_color")}
        pil = mat.get("_pil")
        if pil is not None and entry["image"] is None:
            try:
                paths.work.mkdir(parents=True, exist_ok=True)
                img_path = paths.work / f"texture_{k}.png"
                import io  # noqa: PLC0415

                buf = io.BytesIO()
                pil.save(buf, format="PNG")
                common._atomic_write_bytes(img_path, buf.getvalue())
                entry["image"] = paths.rel(img_path)
            except Exception:  # noqa: BLE001 - texture is optional
                entry["image"] = None
        mats.append(entry)
    mat_idx = cl.MAT.copy()
    if (mat_idx[ok] < 0).any():
        mats.append({"name": "default", "image": None, "base_color": None})
        mat_idx[mat_idx < 0] = len(mats) - 1
    faces = [
        {"face": int(i), "material": int(mat_idx[i]), "uv": UV[i].tolist()}
        for i in np.nonzero(ok)[0].tolist()
    ]
    common.write_json(paths.uv_source, {
        "version": 1, "mesh_hash": mesh_hash, "source_file": source_rel, "materials": mats, "faces": faces,
    })
    return True


def run(name, weld_epsilon=None, up=None, decimate=None, blender=None) -> dict:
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
    exe = find_blender(blender) if decimate is not None else None   # fail early

    src = _locate_source(paths, state)
    source_rel = paths.rel(src)
    raw = _load_mesh(src, paths.root, up)
    warnings: list[dict] = list(raw.notes)

    MAT = raw.material if raw.material is not None else np.full(len(raw.faces), -1, dtype=np.int64)
    cl = _clean(raw.vertices, raw.faces, raw.uv, MAT, eps_rel)
    fixes = dict(cl.fixes)
    oinfo = cl.info

    decimation = None
    uv_dropped = False
    if decimate is not None:
        before = len(cl.F)
        if before <= decimate:
            decimation = {"target": decimate, "faces_before": before, "faces_after": before, "applied": False,
                          "blender": None, "blender_version": None}
            warnings.append(warn("DECIMATE_SKIPPED", f"The model has only {before} faces (≤ {decimate}); no decimation needed."))
        else:
            V2, F2, binfo = _blender_decimate(cl.V, cl.F, decimate, exe)
            cl2 = _clean(V2, F2, None, np.full(len(F2), -1, dtype=np.int64), eps_rel)
            for k, v in cl2.fixes.items():
                fixes[k] = fixes.get(k, 0) + v
            uv_dropped = raw.has_uv
            cl = cl2
            oinfo = cl2.info
            decimation = {"target": decimate, "faces_before": before, "faces_after": int(len(cl.F)), "applied": True,
                          "blender": binfo["blender"], "blender_version": binfo["blender_version"]}
            if uv_dropped:
                warnings.append(warn("UV_DROPPED", "UV/materials dropped because Blender decimation changed the mesh."))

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
        uv_written = _write_uv_source(paths, raw, cl, mesh_hash, source_rel)
    if uv_written:
        files.append(paths.rel(paths.uv_source))
    elif paths.uv_source.exists():
        paths.uv_source.unlink()       # stale from an earlier run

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
    ap.add_argument("--decimate", type=int, default=None, metavar="N", help="decimate to about N faces with Blender")
    ap.add_argument("--blender", default=None, metavar="PATH", help="path to Blender (found automatically by default)")
    ns = ap.parse_args(argv)
    return run(ns.name, weld_epsilon=ns.weld_epsilon, up=ns.up, decimate=ns.decimate, blender=ns.blender)


main = common.cli(SCRIPT, _cli)

if __name__ == "__main__":
    sys.exit(main())
