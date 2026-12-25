"""Shared helpers for the UNFOLD papercraft toolchain (see docs/CONTRACT.md).

Public API: section 10 of the contract, plus ``resolve_registry_key`` /
``resolve_edge_id`` / ``normalize_id`` (registry id helpers).
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------

ROOT: Path = Path(__file__).resolve().parent.parent

PAPER_SIZES: dict[str, tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "Letter": (215.9, 279.4),
}

FURNITURE_MM = 12.0
EPS_AREA_MM2 = 1e-6
UNION_GRID_MM = 1e-7        # polygon_union: grid that keeps GEOS from dropping faces
UNION_LOSS_MM2 = 1e-3       # ... used when the plain union is smaller by more than this (rounding is far below)

STATE_VERSION = 1
MAX_STDOUT_WARNINGS = 20

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

# Line styles shared by preview and print. ``dash`` is in mm (on, off, on, off…);
# an empty list means solid.  Print keeps the same dash patterns so it survives
# greyscale; only the preview uses ``preview_color``.
LINE_STYLES: dict[str, dict[str, Any]] = {
    "cut": {
        "width_mm": 0.35, "dash": [], "dash_name": "solid",
        "preview_color": "#000000", "print_color": "#000000",
    },
    "mountain": {
        "width_mm": 0.25, "dash": [4.0, 1.0, 0.8, 1.0], "dash_name": "dash-dot",
        "preview_color": "#d62728", "print_color": "#000000",
    },
    "valley": {
        "width_mm": 0.25, "dash": [2.5, 1.5], "dash_name": "dash",
        "preview_color": "#1f77b4", "print_color": "#000000",
    },
    "flap": {
        "width_mm": 0.15, "dash": [], "dash_name": "solid",
        "preview_color": "#7f7f7f", "print_color": "#808080",
        "fill_color": "#d9ead3",
    },
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "height_mm": 150.0,
    "flap_width_mm": 5.0,
    "fold_threshold_deg": 3.0,
    "paper": "A4",
    "margin_mm": 10.0,
    "padding_mm": 4.0,
    "weld_epsilon": 1e-5,
}


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------

class UnfoldError(Exception):
    """Failure with a machine-readable code (see contract section 3)."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = dict(details) if details else {}
        self.project: str | None = None  # optional; filled by cli() if unknown

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "details": self.details}


# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

_LAST_PROJECT: str | None = None  # remembered by get_paths for the cli wrapper


@dataclass(frozen=True)
class ProjectPaths:
    name: str
    root: Path
    input: Path
    work: Path
    output: Path
    state: Path
    normalized: Path
    uv_source: Path
    paint: Path
    baked: Path
    mesh_report: Path
    preview_3d: Path
    unfold: Path
    unfold_preview: Path
    layout: Path
    labels: Path
    pdf: Path
    svg: Path
    guide: Path

    def page_png(self, number: int) -> Path:
        return self.work / f"page_{number:02d}.png"

    def page_svg(self, number: int) -> Path:
        return self.output / f"pattern_p{number:02d}.svg"

    def rel(self, path: Path | str) -> str:
        """Path relative to the project root, with forward slashes."""
        p = Path(path)
        try:
            return p.relative_to(self.root).as_posix()
        except ValueError:
            return p.as_posix()


def projects_dir() -> Path:
    env = os.environ.get("UNFOLD_PROJECTS_DIR")
    if env:
        return Path(env).expanduser()
    return ROOT / "projects"


def _build_paths(name: str, root: Path) -> ProjectPaths:
    work = root / "work"
    output = root / "output"
    return ProjectPaths(
        name=name, root=root, input=root / "input", work=work, output=output,
        state=root / "state.json",
        normalized=work / "normalized.obj",
        uv_source=work / "uv_source.json",
        paint=work / "paint.json",
        baked=work / "baked.png",
        mesh_report=work / "mesh_report.json",
        preview_3d=work / "preview_3d.png",
        unfold=work / "unfold.json",
        unfold_preview=work / "unfold_preview.png",
        layout=work / "layout.json",
        labels=work / "labels.json",
        pdf=output / "pattern.pdf",
        svg=output / "pattern.svg",
        guide=output / "assembly_guide.md",
    )


def get_paths(name: str, must_exist: bool = True) -> ProjectPaths:
    """Validate ``name`` and return the project paths.

    ``must_exist=True`` raises PROJECT_NOT_FOUND when the folder is missing.
    """
    global _LAST_PROJECT
    _LAST_PROJECT = name if isinstance(name, str) else None
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise UnfoldError(
            "BAD_NAME",
            f"Invalid project name: {name!r} (letters, digits, '_' or '-' only, at most 64 characters, starting with a letter or digit).",
            {"name": name},
        )
    paths = _build_paths(name, projects_dir() / name)
    if must_exist and not paths.root.is_dir():
        raise UnfoldError(
            "PROJECT_NOT_FOUND",
            f"Project '{name}' not found.",
            {"name": name, "path": str(paths.root)},
        )
    return paths


# --------------------------------------------------------------------------
# JSON I/O (atomic)
# --------------------------------------------------------------------------

def _json_default(o: Any) -> Any:
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return o.as_posix()
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def write_json(path: Path | str, obj: Any) -> None:
    """Atomic write: temp file in the same folder, then ``os.replace``."""
    text = json.dumps(obj, indent=2, ensure_ascii=False, default=_json_default)
    _atomic_write_bytes(Path(path), (text + "\n").encode("utf-8"))


def read_json(path: Path | str) -> Any:
    p = Path(path)
    try:
        raw = p.read_bytes()
    except FileNotFoundError:
        raise UnfoldError("FILE_MISSING", f"File {p.name} not found.", {"path": str(p)}) from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UnfoldError("JSON_INVALID", f"File {p.name} is not valid JSON: {exc}", {"path": str(p)}) from None


def file_hash(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------

def _fresh_overrides() -> dict:
    return {"edges": {}, "flaps": {}, "islands": []}


def default_state(name: str, source_file: str | None) -> dict:
    return {
        "version": STATE_VERSION,
        "name": name,
        "source_file": source_file,
        "mesh_hash": None,
        "settings": copy.deepcopy(DEFAULT_SETTINGS),
        "pair_registry": {},
        "next_pair": 1,
        "overrides": _fresh_overrides(),
    }


def _guess_source_file(paths: ProjectPaths) -> str | None:
    if paths.input.is_dir():
        files = sorted(p for p in paths.input.iterdir() if p.is_file())
        meshes = [p for p in files if p.suffix.lower() in (".obj", ".stl", ".glb", ".gltf", ".ply", ".off")]
        pick = (meshes or files)[:1]
        if pick:
            return f"input/{pick[0].name}"
    return None


def load_state(paths: ProjectPaths) -> dict:
    """Read state.json, fill missing keys with defaults, keep unknown keys.

    A missing file yields defaults (not written).  A corrupt file raises
    STATE_CORRUPT and is never touched.
    """
    if not paths.state.exists():
        return default_state(paths.name, _guess_source_file(paths))

    def corrupt(why: str) -> UnfoldError:
        return UnfoldError(
            "STATE_CORRUPT",
            f"state.json is corrupted ({why}). The file was left untouched; fix it by hand or restore a backup.",
            {"path": str(paths.state), "reason": why},
        )

    try:
        raw = json.loads(paths.state.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
        raise corrupt(str(exc)) from None
    if not isinstance(raw, dict):
        raise corrupt("top level is not an object")

    state = default_state(paths.name, _guess_source_file(paths))
    # Top level: copy everything (unknown keys survive), then repair/validate known ones.
    for key, value in raw.items():
        if key not in ("settings", "overrides", "pair_registry"):
            state[key] = value

    ver = state.get("version")
    if isinstance(ver, bool) or not isinstance(ver, int):
        raise corrupt("version is not an integer")
    if ver > STATE_VERSION:
        raise corrupt(f"version {ver} is newer than supported {STATE_VERSION}")

    if "settings" in raw:
        if not isinstance(raw["settings"], dict):
            raise corrupt("settings is not an object")
        state["settings"].update(raw["settings"])
    if "pair_registry" in raw:
        reg = raw["pair_registry"]
        if not isinstance(reg, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in reg.items()):
            raise corrupt("pair_registry must map strings to strings")
        state["pair_registry"] = dict(reg)
    if "overrides" in raw:
        ov = raw["overrides"]
        if not isinstance(ov, dict):
            raise corrupt("overrides is not an object")
        merged = dict(ov)
        merged.setdefault("edges", {})
        merged.setdefault("flaps", {})
        merged.setdefault("islands", [])
        if not isinstance(merged["edges"], dict):
            raise corrupt("overrides.edges is not an object")
        if not isinstance(merged["flaps"], dict):
            raise corrupt("overrides.flaps is not an object")
        if not isinstance(merged["islands"], list):
            raise corrupt("overrides.islands is not a list")
        state["overrides"] = merged

    np_ = state.get("next_pair")
    if isinstance(np_, bool) or not isinstance(np_, int) or np_ < 1:
        raise corrupt("next_pair must be an integer >= 1")
    mh = state.get("mesh_hash")
    if mh is not None and not isinstance(mh, str):
        raise corrupt("mesh_hash must be a string or null")
    return state


def save_state(paths: ProjectPaths, state: dict) -> None:
    write_json(paths.state, state)


def clear_overrides(state: dict) -> None:
    """``--reset``: clear overrides, registry, next_pair, mesh_hash; keep settings."""
    state["overrides"] = _fresh_overrides()
    state["pair_registry"] = {}
    state["next_pair"] = 1
    state["mesh_hash"] = None


def has_overrides(state: dict) -> bool:
    ov = state.get("overrides") or {}
    return bool(ov.get("edges") or ov.get("flaps") or ov.get("islands"))


# --------------------------------------------------------------------------
# Registry ID helpers (shared by project.py and unfold.py)
# --------------------------------------------------------------------------

_ID_RE = re.compile(r"^([EPI])0*(\d+)(?:#(\d+))?$", re.IGNORECASE)


def normalize_id(ident: str) -> str:
    """'e12' -> 'E012', 'p3#2' -> 'P003#2', 'i2' -> 'I2'.  Raises BAD_ID."""
    m = _ID_RE.match(str(ident).strip())
    if not m:
        raise UnfoldError("BAD_ID", f"Invalid ID: {ident!r} (for example E012, P003, I1).", {"id": ident})
    kind = m.group(1).upper()
    num = int(m.group(2))
    text = kind + (f"{num:03d}" if kind in "EP" else str(num))
    if m.group(3) is not None:
        text += f"#{int(m.group(3))}"
    return text


def resolve_registry_key(state: dict, ident: str) -> str:
    """Resolve a pair ID (P001) or edge ID (E012) to a ``pair_registry`` key.

    Case-insensitive, zero padding optional.  A plain edge ID of an edge that
    has several registry keys (``E012#1``, ``E012#2``) is ambiguous.
    Raises BAD_ID, UNKNOWN_ID or AMBIGUOUS_ID.
    """
    nid = normalize_id(ident)
    reg = state.get("pair_registry") or {}
    if nid.startswith("P"):
        base, _, suffix = nid.partition("#")
        hits = [k for k, v in reg.items() if str(v).upper() == base]
        if not hits:
            raise UnfoldError("UNKNOWN_ID", f"Glue pair {nid} does not exist in the project.", {"id": nid})
        return hits[0]
    if nid.startswith("E"):
        if nid in reg:
            return nid
        multi = sorted(k for k in reg if k.startswith(nid + "#"))
        if len(multi) == 1:
            return multi[0]
        if multi:
            raise UnfoldError(
                "AMBIGUOUS_ID", f"Edge {nid} has several glue pairs; name one of {', '.join(multi)}.",
                {"id": nid, "candidates": multi},
            )
        raise UnfoldError("UNKNOWN_ID", f"Edge {nid} has never been a glue seam (no pair ID yet).", {"id": nid})
    raise UnfoldError("BAD_ID", f"Expected an edge ID (E…) or a pair ID (P…), got {ident!r}.", {"id": ident})


def resolve_edge_id(state: dict, ident: str) -> str:
    """Pair ID or edge ID -> mesh edge ID (no ``#n`` suffix).

    Edge IDs need not be in the registry (a tree edge can be forced to cut);
    pair IDs must be.
    """
    nid = normalize_id(ident)
    if nid.startswith("E"):
        return nid.split("#", 1)[0]
    if nid.startswith("P"):
        return resolve_registry_key(state, nid).split("#", 1)[0]
    raise UnfoldError("BAD_ID", f"Expected an edge ID (E…) or a pair ID (P…), got {ident!r}.", {"id": ident})


# --------------------------------------------------------------------------
# Mesh I/O
# --------------------------------------------------------------------------

def load_normalized(paths: ProjectPaths) -> tuple[np.ndarray, np.ndarray]:
    """Exact text parse of work/normalized.obj -> (vertices float64 (n,3), faces int64 (m,3), 0-based)."""
    p = paths.normalized
    if not p.exists():
        raise UnfoldError("NOT_PREPARED", "work/normalized.obj is missing; run mesh_prep first.", {"path": str(p)})
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    with open(p, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            parts = line.split()
            if not parts or parts[0].startswith("#"):
                continue
            tag = parts[0]
            try:
                if tag == "v":
                    verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
                elif tag == "f":
                    idx = [int(tok.split("/")[0]) for tok in parts[1:]]
                    if len(idx) != 3:
                        raise ValueError("face is not a triangle")
                    n = len(verts)
                    idx = [i - 1 if i > 0 else n + i for i in idx]
                    faces.append((idx[0], idx[1], idx[2]))
            except (ValueError, IndexError) as exc:
                raise UnfoldError(
                    "NORMALIZED_INVALID", f"normalized.obj line {lineno} is invalid: {exc}",
                    {"path": str(p), "line": lineno},
                ) from None
    v = np.array(verts, dtype=np.float64).reshape(-1, 3)
    f = np.array(faces, dtype=np.int64).reshape(-1, 3)
    if f.size and (f.min() < 0 or f.max() >= len(v)):
        raise UnfoldError("NORMALIZED_INVALID", "normalized.obj has a vertex index out of range.", {"path": str(p)})
    return v, f


def write_normalized(path: Path | str, vertices, faces) -> None:
    """Write v/f only, with repr-precision floats (exact round trip)."""
    v = np.asarray(vertices, dtype=np.float64).reshape(-1, 3)
    f = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    lines = [f"v {float(x)!r} {float(y)!r} {float(z)!r}" for x, y, z in v.tolist()]
    lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in f.tolist()]
    _atomic_write_bytes(Path(path), ("\n".join(lines) + "\n").encode("utf-8"))


def mtllib_files(folder: Path | str, text: str) -> list[Path]:
    """The existing files an OBJ ``mtllib`` line names; ``text`` is what follows the word ``mtllib``.

    The whole text is tried first, so one name with spaces needs no quotes.  Otherwise quoted names
    and the longest runs of words that are files, left to right; unknown words are skipped.
    This only finds files: whether one may be read or copied is for the caller to decide.
    """
    folder = Path(folder)

    def find(name: str) -> Path | None:
        name = name.strip().strip('"').replace("\\", "/")
        if not name:
            return None
        cand = folder / name
        try:
            return cand if cand.is_file() else None
        except (OSError, ValueError):      # e.g. a long line is too long to be a file name
            return None

    whole = find(text)
    if whole is not None:
        return [whole]
    tokens = list(re.finditer(r'"([^"]*)"(?!\S)|\S+', text))
    out: list[Path] = []
    i = 0
    while i < len(tokens):
        end = i + 1
        while tokens[i].group(1) is None and end < len(tokens) and tokens[end].group(1) is None:
            end += 1
        for j in range(end, i, -1):
            found = find(text[tokens[i].start():tokens[j - 1].end()])
            if found is not None:
                if found not in out:
                    out.append(found)
                i = j
                break
        else:
            i += 1
    return out


# --------------------------------------------------------------------------
# Edge table
# --------------------------------------------------------------------------

@dataclass
class EdgeTable:
    edges: np.ndarray                      # (k, 2) int64, each row (min, max), lexicographically sorted
    ids: list[str]                         # 'E001', …
    edge_faces: list[list[tuple[int, int]]]  # per edge: [(face, local_edge), …] in face order
    index: dict[tuple[int, int], int]      # (min, max) -> edge index
    face_edges: np.ndarray = field(default=None)  # (m, 3) int64: edge index of local edge i of each face

    def edge_id(self, a: int, b: int) -> str:
        return self.ids[self.index[(min(a, b), max(a, b))]]


def edge_table(faces) -> EdgeTable:
    """The only implementation of edge numbering (contract section 6).

    ``local_edge`` i joins face vertices i and (i+1)%3.
    """
    f = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    m = len(f)
    if m == 0:
        return EdgeTable(np.zeros((0, 2), dtype=np.int64), [], [], {}, np.zeros((0, 3), dtype=np.int64))
    a = f  # local edge i: f[:, i] -> f[:, (i+1)%3]
    b = np.roll(f, -1, axis=1)
    pairs = np.stack([np.minimum(a, b), np.maximum(a, b)], axis=-1).reshape(-1, 2)  # row = face*3 + local
    edges, inverse = np.unique(pairs, axis=0, return_inverse=True)
    inverse = np.asarray(inverse).reshape(-1)
    edge_faces: list[list[tuple[int, int]]] = [[] for _ in range(len(edges))]
    for flat, e in enumerate(inverse.tolist()):
        edge_faces[e].append((flat // 3, flat % 3))
    ids = [f"E{i + 1:03d}" for i in range(len(edges))]
    index = {(int(x), int(y)): i for i, (x, y) in enumerate(edges.tolist())}
    return EdgeTable(
        edges=edges.astype(np.int64), ids=ids, edge_faces=edge_faces, index=index,
        face_edges=inverse.reshape(m, 3).astype(np.int64),
    )


# --------------------------------------------------------------------------
# Paper
# --------------------------------------------------------------------------

def paper_size(name: str) -> tuple[float, float]:
    if isinstance(name, str):
        for key, val in PAPER_SIZES.items():
            if key.lower() == name.strip().lower():
                return val
    raise UnfoldError(
        "BAD_PAPER", f"Unsupported paper size: {name!r} (choose {', '.join(PAPER_SIZES)}).",
        {"paper": name, "supported": list(PAPER_SIZES)},
    )


def printable_rect(paper, margin: float, furniture: bool = True) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) in page mm, y up.  ``paper`` is a name or a (w, h) pair.

    With ``furniture`` the bottom FURNITURE_MM inside the margin is excluded.
    """
    w, h = paper_size(paper) if isinstance(paper, str) else (float(paper[0]), float(paper[1]))
    y0 = margin + (FURNITURE_MM if furniture else 0.0)
    return (float(margin), float(y0), float(w - margin), float(h - margin))


# --------------------------------------------------------------------------
# Polygon union
# --------------------------------------------------------------------------

def polygon_union(polys):
    """Union of polygons that never silently loses area.

    GEOS (seen with 3.14) now and then drops faces from a plain union when edges almost coincide,
    as they do between the faces of a piece.  On a fine grid it does not.  The plain result is
    kept when it is complete, so that sound results stay exactly what they were.
    """
    import shapely
    polys = [p if p.is_valid else shapely.make_valid(p) for p in polys]
    plain = shapely.union_all(polys)
    grid = shapely.union_all(polys, grid_size=UNION_GRID_MM)
    return grid if grid.area > plain.area + UNION_LOSS_MM2 else plain


# --------------------------------------------------------------------------
# Output protocol
# --------------------------------------------------------------------------

def warn(code: str, message: str, **ids) -> dict:
    """Warning object: code, message, plus edge/pair/island/page/… (None values dropped)."""
    out = {"code": code, "message": message}
    out.update({k: v for k, v in ids.items() if v is not None})
    return out


def _print_json(obj: dict) -> None:
    text = json.dumps(obj, ensure_ascii=False, default=_json_default)
    out = _REAL_STDOUT or sys.stdout
    reconfigure = getattr(out, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(Exception):
            reconfigure(encoding="utf-8")
    out.write(text + "\n")
    out.flush()


_REAL_STDOUT = None  # set by cli() while fn runs, so stray prints cannot corrupt stdout


def _warnings_block(warnings) -> dict:
    ws = list(warnings or [])
    block: dict[str, Any] = {"warnings": ws[:MAX_STDOUT_WARNINGS]}
    if len(ws) > MAX_STDOUT_WARNINGS:
        block["warnings_total"] = len(ws)
    return block


def emit_ok(script: str, project: str | None, summary: dict, warnings=None, files=None) -> int:
    obj: dict[str, Any] = {"ok": True, "script": script, "project": project, "summary": summary}
    obj.update(_warnings_block(warnings))
    obj["files"] = list(files or [])
    _print_json(obj)
    return 0


def emit_error(script: str, project: str | None, err) -> int:
    if isinstance(err, UnfoldError):
        error = err.to_dict()
    else:
        error = {"code": "INTERNAL_ERROR", "message": str(err), "details": {"type": type(err).__name__}}
    obj = {"ok": False, "script": script, "project": project, "error": error, "warnings": []}
    _print_json(obj)
    return 1


def cli(script: str, fn: Callable[[list[str]], dict]) -> Callable[[list[str] | None], int]:
    """Wrap ``fn(argv) -> {"summary", "warnings", "files", ["project"]}`` as ``main(argv=None) -> int``.

    * UnfoldError (and any unexpected exception) becomes the failure JSON, exit code 1.
    * argparse ``SystemExit(2)`` passes through untouched.
    * Anything ``fn`` prints to stdout is redirected to stderr, so stdout carries exactly one JSON object.
    * The project name comes from ``fn``'s payload, ``err.project`` or the last ``get_paths`` call.
    """
    def main(argv: list[str] | None = None) -> int:
        global _REAL_STDOUT, _LAST_PROJECT
        args = list(sys.argv[1:] if argv is None else argv)
        _LAST_PROJECT = None
        _REAL_STDOUT = sys.stdout
        try:
            with contextlib.redirect_stdout(sys.stderr):
                payload = fn(args) or {}
            project = payload.get("project") or _LAST_PROJECT
            return emit_ok(
                script, project, payload.get("summary", {}), payload.get("warnings"), payload.get("files"),
            )
        except UnfoldError as err:
            return emit_error(script, err.project or _LAST_PROJECT, err)
        except Exception as err:  # noqa: BLE001 - protocol requires a JSON object
            traceback.print_exc(file=sys.stderr)
            return emit_error(script, _LAST_PROJECT, err)
        finally:
            _REAL_STDOUT = None
    return main
