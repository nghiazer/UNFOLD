# UNFOLD interface contract

Single source of truth for how the scripts talk to each other. Code, tests and
the `.claude/` docs all follow this file. If something here is wrong or missing,
say so and have it changed here first; do not diverge silently.

## 1. Conventions

- 3D is right-handed, up axis = **+Z**. glTF/GLB (Y-up) is rotated to Z-up in `mesh_prep`. OBJ/STL are taken as Z-up unless `--up y`.
- Every 2D coordinate and length written by `unfold.py` and later is in **mm**.
- Front faces are CCW in 3D seen from outside, and CCW in 2D (positive signed area). Never mirrored. The printed side is the **outside** of the model.
- Page coordinates: origin at the **bottom-left** of the sheet, x right, y up. SVG output flips y at draw time only.
- IDs: `E001` mesh edge, `P001` seam pair, `I1` island. Zero-padded to at least 3 digits for E/P, none for I. Face and vertex indices are 0-based ints.
- Python 3.10+, `pathlib` everywhere, UTF-8 everywhere, English everywhere: code, JSON keys, user-facing `message` strings, printed text (legend, page labels, notes), generated assembly guides and documentation. English is the workspace's preferred language.
- Run as `.venv/bin/python scripts/<script>.py …` from the repo root (`.venv\Scripts\python.exe` on Windows). Scripts must also work from any cwd: resolve the repo root from `__file__`.
- Tests: `.venv/bin/python -m pytest tests -q`.
- Env var `UNFOLD_PROJECTS_DIR` overrides `<repo>/projects` (used by tests). Env var `UNFOLD_BLENDER` names the Blender to use (section 5).

## 2. Layout of a project

```
projects/<name>/
  input/<original file>           read-only copy, never modified
  state.json                      user intent: settings and overrides
  work/normalized.obj             v/f only, welded, outward normals, source units, Z-up
  work/uv_source.json             UV/material metadata (only if the input had it): seams for --seams uv|material; texture printing later
  work/paint.json                 what to print on faces that uv_source.json cannot describe (section 5b); only if there are any
  work/baked.png                  baked texture atlas (section 5c); only after a bake
  work/mesh_report.json
  work/preview_3d.png             4 views
  work/unfold.json
  work/unfold_cache.json          optional, safe to delete
  work/unfold_preview.png         all islands, unpacked, with IDs
  work/layout.json
  work/page_01.png …              one per page
  output/pattern.pdf
  output/pattern.svg              all pages stacked vertically, page 1 on top; equals the sheet size when there is one page
  output/pattern_p01.svg …        one exact sheet each
  output/assembly_guide.md
```
Name: `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`.

## 3. Script output protocol

- stdout: exactly **one** JSON object, short (no vertex/face dumps), at least:
  `{"ok": true, "script": "unfold", "project": "x", "summary": {…}, "warnings": [W…], "files": ["work/unfold.json"]}`
- On failure: `{"ok": false, "script": …, "project": …, "error": {"code": "JOIN_OVERLAP", "message": "…", "details": {…}}, "warnings": []}` and exit code 1. Bad usage exits 2 (argparse).
- Logs go to stderr. At most 20 warnings on stdout, then `"warnings_total"`; the full list is in the JSON file.
- Warning object: `{"code": "FLAP_OVERLAP", "message": "…", "edge": "E012"?, "pair": "P003"?, "island": "I1"?, "page": 1?, …}`.
- JSON files are written atomically (temp file in the same folder, then `os.replace`), indent 2, `ensure_ascii=False`.
- Each script exposes `main(argv: list[str] | None = None) -> int`, and a pure `run(...)` that raises `common.UnfoldError(code, message, details)`.

## 4. `state.json`

```json
{
  "version": 1,
  "name": "demo",
  "source_file": "input/model.obj",
  "mesh_hash": null,
  "settings": {
    "height_mm": 150.0, "flap_width_mm": 5.0, "fold_threshold_deg": 3.0,
    "paper": "A4", "margin_mm": 10.0, "padding_mm": 4.0, "weld_epsilon": 1e-5
  },
  "pair_registry": {"E012": "P001"},
  "next_pair": 2,
  "overrides": {
    "edges": {"E012": "force_cut"},
    "flaps": {"E012": {"flip_side": true, "hidden": false}},
    "islands": [
      {"faces": [0, 1, 2], "page": 1, "x": 20.0, "y": 30.0, "anchor_angle": 90.0}
    ]
  }
}
```
- `edges` values: `force_cut` | `force_join`. `flaps` is keyed by **edge ID** (pair IDs are resolved through the registry), so an override survives a seam that disappears and comes back. For edges with 3+ faces the key is the registry key (`E012#1`).
- Pair IDs are allocated once per edge and never reused. Edges with 3+ faces use registry keys `E012#1`, `E012#2`.
- Island lock: matched by exact face set. `x`,`y` = lower-left corner of the rotated footprint bbox (faces + visible flaps) on the sheet, mm. `anchor_angle` = page direction of the island's anchor edge (section 6), so a lock survives re-orientation after a height or paper change: page rotation = `anchor_angle - anchor_deg`, normalised to [0, 360). A legacy lock with `rotation` instead is read as a page rotation. `project.py island --rotate DEG` takes the page rotation the user sees in layout.json and stores the matching `anchor_angle`. A lock whose face set matches no island is **stale**: kept in state, skipped, warning `LOCK_STALE`.
- `load_state` fills missing keys with defaults and **keeps unknown keys**. A corrupt file raises `STATE_CORRUPT`; never overwrite it with defaults.
- `mesh_hash`: sha256 of `normalized.obj` bytes. Set by `unfold.py` when null. If it differs from the current mesh and any override exists → error `MESH_CHANGED` (needs `--reset`); with no overrides, the registry is restarted and the hash updated.
- `--reset` clears `overrides`, `pair_registry`, `next_pair`, `mesh_hash`; it keeps `settings`.
- `height_mm` is the model's extent along +Z: `scale = height_mm / size[2]`. A flat model (zero z-extent) → error `FLAT_MODEL`.
- CLI flags such as `--height` are persisted into `settings`.
- `settings.seam_source`: `auto` | `uv` | `material` | `parts`, written only once `unfold.py --seams` has been given; a missing key means `auto`. See sections 6a and 6b.
- `settings.artwork`: `none` | `texture`, `settings.artwork_dpi` (int, 72–600, default 300) and `settings.artwork_bleed_mm` (0–2, default 1.0): written only once `project.py artwork` has been used; missing keys mean `none`, 300 and 1.0. They are not in `DEFAULT_SETTINGS`. See section 8a.
- **A command that fails must leave `state.json` byte-identical.** Save state only after success.

## 5. `mesh_report.json`

```json
{
  "version": 1, "source_file": "input/model.obj", "mesh_hash": "…", "up_axis": "z",
  "vertices": 12, "faces": 20, "edges": 30, "bodies": 1,
  "bbox_min": [0,0,0], "bbox_max": [2,1,2], "size": [2,1,2],
  "surface_area": 14.0, "volume": 3.0,
  "watertight": true, "winding_consistent": true, "euler": 2,
  "fixes": {"welded_vertices": 0, "degenerate_faces_removed": 0, "duplicate_faces_removed": 0, "normals_flipped": 0},
  "boundary_edges": ["E001"], "boundary_loops": 0, "non_manifold_edges": [],
  "has_uv": false, "has_material": false,
  "complexity": {"level": "easy|medium|hard|too_many", "recommended_max_faces": 600, "needs_decimation": false},
  "decimation": null,
  "warnings": []
}
```
Levels by non-coplanar face groups (connected triangles within 0.5°): ≤40 easy, ≤200 medium, ≤600 hard, else too_many. Source units are unknown until a height is chosen, so nothing here is in mm.

`mesh_prep` runs only when called; nothing re-runs it automatically. `project.py status` reports `normalized.obj` older than the input as stale.

`uv_source.json` (written only if the input has UVs; indices refer to `normalized.obj`):
`{"version": 1, "mesh_hash": "…", "source_file": "input/model.glb", "materials": [{"name": "…", "image": "path relative to the project or null", "base_color": [r,g,b,a] or null}], "faces": [{"face": 0, "material": 0, "uv": [[u,v],[u,v],[u,v]]}]}`. `uv` follows the vertex order of the normalized face; a face without UVs is left out. For glTF/GLB sources each material also has `alpha_mode` (`OPAQUE`|`MASK`|`BLEND`, default `OPAQUE`) and `alpha_cutoff` (default 0.5); `base_color` keeps the file's linear values; and `uv` is what the base colour texture really uses: the UV set named by its `texCoord` with `KHR_texture_transform` (offset, rotation, scale, its own `texCoord`) applied. If that UV set is missing, the faces have no UVs and prep warns `UV_SET_MISSING` (details `material`, `texcoord`). A material also has `wrap: ["repeat"|"clamp"|"mirror", …]` for u and v, only when either is not `repeat`: from the glTF sampler's `wrapS`/`wrapT`, or `-clamp on` before the name in an OBJ's `map_Kd` (both `clamp`). When a material used by a face names an image file that is not found (any format), its `image` is null, the material gets `missing_image` (the name as written in the source; the key is absent otherwise) and prep warns `TEXTURE_MISSING` (details `material`, `image`). Percent-encoded relative glTF URIs (`my%20tex.png`) are decoded for images and buffers; a file whose real name contains the encoded text is still found. The built-in decimator keeps UVs and materials; decimating with Blender or with `--drop-uv` drops them with warning `UV_DROPPED`.

Details: `volume` is null when not watertight. `up_axis` is the source axis (GLB: `"y"`), `normalized_up` is always `"z"`. `fixes.t_junctions_split` and `complexity.coplanar_groups` are also written. `decimation` is null or `{method: "builtin"|"blender", target, faces_before, faces_after, applied, released_uv_faces, baked, intersections_before, intersections_after, blender, blender_version}` (`blender*` null for `builtin`; `baked` true only after a bake, section 5c; the two counts are numbers of intersecting face pairs, section 5a, null when `applied` is false). Flags are not persisted: re-running prep with other flags changes the mesh hash. Errors: `MESH_EMPTY`, `MESH_UNREADABLE`, `UNSUPPORTED_FORMAT`, `INPUT_NOT_FOUND`, `BLENDER_NOT_FOUND`, `BLENDER_FAILED`, `BAD_UP`, `BAD_EPSILON`, `BAD_DECIMATE` (also an invalid decimator choice passed to `run`). Warnings: `OPEN_MESH`, `ORIENTATION_GUESSED`, `NON_MANIFOLD`, `T_JUNCTION`, `UV_DROPPED`, `DECIMATE_SKIPPED`, `DECIMATE_LIMITED`, `UV_RELEASED`, `UV_SET_MISSING`, `TEXTURE_MISSING`, `TEXTURE_BAKED`, `COLORS_COARSE`, `DECIMATE_INTERSECTS`, `UP_AXIS_SUSPECT` (after normalization Y is the longest axis and ≥ 1.15× Z, so the model probably lies down; details `size`, `suggested_flag` = `--up y` for a Z-up-assumed source or `--up z` for a source taken as Y-up (glTF or `--up y`), `up_explicit`; the message names the exact `/prep <ten> <flag>`; also fires, with the same text, when the user chose the axis explicitly; never rotates automatically).

CLI: `mesh_prep.py <name> [--weld-epsilon 1e-5] [--up z|y]` (default: glTF is Y-up, everything else Z-up; `--up z` on a glTF skips the Y→Z rotation). Full form: `[--decimate N] [--decimator builtin|blender] [--drop-uv | --bake]`. Epsilon is relative to the bbox diagonal. `--decimator` defaults to `builtin`; With `blender`, the program is the one named by the env var `UNFOLD_BLENDER` (an executable, or a folder such as `Blender.app`), else the first one on `PATH`, else in the usual install folders. No flag takes a path to a program: the command is pre-approved in `.claude/settings.json`, so such a flag would run any program without a prompt. `BLENDER_NOT_FOUND` / `BLENDER_FAILED` occur only with the `blender` decimator.

### 5a. Built-in decimation (`scripts/decimate.py`)

Pure numpy/scipy, no external program: `decimate(V, F, UV, MAT, target, flat_materials=()) -> (V2, F2, UV2, MAT2, info)`, called by `mesh_prep` on the cleaned mesh. The result is cleaned again, except that the face winding of the first cleaning is kept (guessing the outside of open patches a second time could turn them inside out).
- Quadric-error edge collapse. Deterministic: ties are broken by vertex indices; a rerun is byte-identical.
- Topology is preserved: a collapse that would create a non-manifold edge, a duplicate or degenerate face, or flip a face normal is refused. A closed body stays closed and keeps its Euler number; a body never disappears. Existing non-manifold edges are tolerated and never multiplied.
- Open borders, material boundaries and UV seams are held in place by constraint quadrics: they may lose vertices along their own line but do not drift. `MAT` of a surviving face never changes.
- UVs are per face corner. A collapse never mixes UVs across a seam: corners on each side of a seam get their UV from their own side, so the texture lands in the same place on the surface as before, up to the geometric error.
- Vertices where such lines cross or end are never removed, so a model with many tiny UV charts can stop early.
- **Flat materials**: only if the target is not reached, a second pass ignores the UV seams inside materials that have no image (`flat_materials`; a face without a material counts as one). Their colour is flat, so nothing visible is lost. Material boundaries still hold. In that pass every face of those materials gets UV (0, 0) at all corners, so it keeps its `uv_source.json` entry (and `base_color`) and creates no false UV seam. `info` and `decimation.released_uv_faces` count them (0 when the pass did not run or its result was not kept: it restarts from the original mesh and is kept only if it gives fewer faces). When faces are released, warning `UV_RELEASED` (details `faces`, `materials`: names) says so, and names any image file that was referenced but not found, since restoring that file would keep the UVs.
- `--drop-uv` (only with `--decimate` and the built-in decimator, otherwise bad usage) discards UVs and materials first, as Blender does, with warning `UV_DROPPED`. Never applied automatically.
- `target` is a face count. The result is ≤ `target` whenever the rules above allow it; otherwise it stops early with warning `DECIMATE_LIMITED` (details `target`, `faces`), which suggests `--drop-uv` when a trial run without UVs and materials gives fewer faces.
- When that trial helps and the model has something to bake (section 5c), `DECIMATE_LIMITED` suggests `--bake` first and `--drop-uv` second, each as an exact `/prep` command.
- **Self-intersections** (`scripts/intersect.py`, pure numpy/scipy/shapely): `intersecting_pairs(V, F) -> ndarray (k, 2)` lists the face pairs (i < j, sorted) that really cut through each other. Faces that only touch, that share a vertex or an edge without passing through each other, or that lie flush in one plane without overlapping do not count; coplanar faces overlapping with positive area do. The tolerance is relative to the bounding box diagonal.
- The first pass runs without any intersection test, exactly as before. If its result has more intersecting pairs than the mesh it started from, the reduction is run again refusing every collapse that would make a face cut one it did not cut before. The guarded result is kept when it has fewer intersecting pairs and either reaches the target or has no more faces than the first result; otherwise the first result stays. Numbers of pairs are compared, not the pairs themselves; surfaces that cross exactly along mesh edges only touch and are not found. A mesh that gains no intersections therefore decimates byte-identically to before. `decimate(..., guard=False)` skips the test and the second run; `mesh_prep` uses it for the trial without UVs when only its face count matters.
- If the kept result still has more pairs than the source mesh, warning `DECIMATE_INTERSECTS` (details `before`, `after`, `faces`: at most 20 face indices of `normalized.obj`). Intersections the source already had are never warned about. With the `blender` decimator the counts and the warning apply too, without the second run.

### 5b. `paint.json`

Extra print data for artwork only. `unfold.py`, `--seams` and `NO_UV` of section 6a never look at it, so it cannot change a pattern's geometry, and `uv_source.json` keeps its exact format. Written by `mesh_prep` when at least one face qualifies, deleted otherwise (like `uv_source.json`):
`{"version": 1, "mesh_hash": "…", "source_file": "input/model.glb", "baked": false, "materials": [same entries as uv_source.json], "faces": [{"face": 0, "material": 0, "uv": [[u,v]×3] or absent, "colors": [[r,g,b,a]×3] or absent}]}`
- A face listed here is printed from here, complete; `uv_source.json` is not consulted for it. Its `material` indexes the `materials` of this file.
- Which faces are listed: (a) faces without UVs whose material has a `base_color`; (b) faces with vertex or face colours, with their `uv` if they have one; (c) after a bake, every face. A face without UVs and without any colour stays blank paper, as before; one without UVs never warns `TEXTURE_MISSING`.
- `colors` follow the vertex order of the normalized face, floats 0–1, as stored in the source: linear for glTF (`COLOR_0`, normalised integers decoded, RGB gets alpha 1), sRGB for every other format. Sources: glTF `COLOR_0`; OBJ `v x y z r g b` (values over 1 anywhere in the file mean 0–255); PLY/OFF vertex colours, or face colours given to all three corners. In formats other than glTF they are listed only for faces whose material has no image, because there the image is what the author sees. A model whose vertex colours are all opaque white has none, nor has a glTF whose `COLOR_0` is black everywhere (exporters write such unused sets; multiplying by them would print solid black). Sparse `COLOR_0` accessors are ignored.
- Vertex colours survive the built-in decimator: `mesh_prep` takes them for each corner of the reduced mesh from the closest point of the surface before the reduction (same material, normals within 90°), sampled just inside the corner so that hard colour edges stay hard. Detail between the corners is lost, so prep then warns `COLORS_COARSE` unless the whole source has one single colour (details `faces`), which suggests `--bake` as an exact `/prep` command. `--drop-uv` and Blender discard them together with UVs and materials (`UV_DROPPED`).

### 5c. Baking (`--bake`)

`--bake` (only with `--decimate` and the built-in decimator, never with `--drop-uv`; otherwise `BAD_DECIMATE`) keeps the picture when the reduction alone would lose it. It bakes in two cases, and otherwise changes nothing:
- UVs and materials stop the normal reduction above the target, and giving them up gives fewer faces: the mesh is reduced as with `--drop-uv`.
- The mesh before the reduction has vertex or face colours that are printed (section 5b). They never hold the reduction back, but one colour per corner of a coarse mesh cannot carry what many small faces did. The mesh is the one of the case above if that applies, else the normally reduced one.

Then `scripts/bake.py` paints the old look onto the new faces:
- `bake(V0, F0, look, V1, F1, *, max_side=4096) -> (PIL.Image RGB, uv (m,3,2))`; `look` is an `artwork.Look` (section 8a) of the mesh before the reduction. For every texel the colour is that of the closest point on the old surface whose normal is within 90° of the new face (without such a point: the closest point).
- `closest(V0, F0, points, normals, allowed=None) -> (face (n,), bary (n,3))` is the shared closest-point search; `allowed(point_index, face_index) -> bool array` restricts the candidates (`mesh_prep` uses it to stay within a material when it transfers vertex colours). Ties go to the lowest face index; a point without any allowed face gets face -1. "Within 90°" excludes exactly 90°, so the sides of a box keep their own colours.
- One chart per new face, in one square atlas written to `work/baked.png`. The texel density follows the source texture, lowered evenly until the atlas fits `max_side`. Charts are padded with repeated edge colours, so bilinear sampling and bleed do not reach a neighbour's chart in any print whose surface is at least that of a 150 mm square, down to 72 dpi. More faces than the atlas can hold → `BAD_DECIMATE`. Deterministic: same input, same bytes.
- `uv_source.json` is not written (the source's UV seams no longer exist on this mesh, so `--seams uv|material` gives `NO_UV`; `auto` and `parts` work). `paint.json` has `baked: true`, one material with `image: "work/baked.png"` and `base_color: null`, and every face.
- Warning `TEXTURE_BAKED` (details `faces`, `size`: `[width, height]` in pixels) says that the picture was repainted and that `--seams uv|material` is not available; if the project's `seam_source` is one of them, it names `/unfold <name> --seams auto`. `decimation.baked` is true. If the model has nothing to print, `--bake` acts as the normal reduction and `DECIMATE_LIMITED` suggests only `--drop-uv`.


## 6. `unfold.json`

```json
{
  "version": 1, "mesh_hash": "…", "scale": 75.0,
  "settings": {"height_mm": 150.0, "flap_width_mm": 5.0, "fold_threshold_deg": 3.0, "paper": "A4", "margin_mm": 10.0},
  "stats": {
    "faces": 20, "islands": 2, "seam_pairs": 12, "folds": {"mountain": 9, "valley": 1, "flat": 8},
    "area_3d_mm2": 0.0, "area_2d_mm2": 0.0, "max_edge_error_mm": 0.0, "cut_length_mm": 0.0,
    "strategy": "flat_first", "overlap_cuts": 0
  },
  "islands": [
    {
      "id": "I1", "faces": [0, 1], "area_mm2": 0.0, "anchor_deg": 0.0,
      "bbox": [0, 0, 100, 80],
      "outline": [[[x, y], "…closed ring without repeating the first point, CCW; holes CW follow"]],
      "triangles": [
        {"face": 0, "vertices": [0, 1, 2], "points": [[x, y], [x, y], [x, y]]}
      ]
    }
  ],
  "edges": [
    {
      "id": "E001", "vertices": [0, 1], "length_mm": 75.0,
      "kind": "fold|seam|boundary",
      "fold": "mountain|valley|flat", "visible": true,
      "angle_deg": 90.0, "dihedral_deg": 90.0,
      "pair": null, "override": null,
      "cut_reason": null,
      "sides": [{"island": "I1", "face": 0, "a": [x, y], "b": [x, y]}]
    }
  ],
  "pairs": [
    {
      "id": "P001", "edge": "E003", "fold": "mountain", "angle_deg": 90.0, "length_mm": 75.0,
      "sides": [{"island": "I1", "face": 0, "a": [x,y], "b": [x,y]}, {"island": "I2", "face": 7, "a": [x,y], "b": [x,y]}],
      "flap": {
        "side": 0, "face": 0, "island": "I1", "hidden": false, "flipped": false,
        "polygon": [[x,y],[x,y],[x,y],[x,y]], "height_mm": 5.0, "taper_deg": 45.0, "overlaps": [], "auto_hidden": false
      }
    }
  ],
  "warnings": []
}
```
- Numbers in the example are illustrative and need not add up.
- Strategy choice: minimise `islands + 0.25 × (visible flaps that still overlap something)`, then cut length. A pattern with a few more pieces and usable flaps beats one long spiral whose flaps cannot be cut out.
- Edits are local. The automatic solution depends only on mesh and settings; overrides are applied on top of it as local changes, so cutting or joining one edge leaves unrelated islands exactly as they were, and removing the override (`auto`) restores the previous result byte for byte. The automatic solution may be cached in `work/unfold_cache.json`, keyed by mesh hash, settings and a code version; a missing, stale or corrupt cache is recomputed silently and never changes the result.
- `force_join` may re-route automatic cuts. `JOIN_CYCLE` is raised only when the join is impossible given the other forced edges and the geometry.
- Coordinates are per island, full float precision; the bbox (faces + visible flaps) starts at (0, 0).
- `sides[].a → b` follows the CCW direction of that face, so outward is to the right of a→b. The two sides of a pair therefore run in opposite mesh directions.
- `angle_deg` is the fold angle away from flat, 0–180 (cube edge = 90). `dihedral_deg` is the interior angle (cube = 90, reflex corner of the L = 270).
- Sign: for a face with outward normal n1 and a point p on the shared edge, neighbour centroid c2: `dot(c2 - p, n1) < 0` → mountain, `> 0` → valley. `|angle_deg| < fold_threshold_deg` → `flat`, `visible: false`. Seams and pairs carry the sign too, so glued edges are known to be convex or concave.
- `kind`: `fold` = joined in 2D (tree edges and edges whose two sides coincide in 2D); `seam` = cut, has a pair; `boundary` = single face, cut, no pair, no flap.
- `cut_reason`: `tree` | `overlap` | `page_size` | `force_cut` | `non_manifold` | `uv_seam` | `material` | `part` | `dart` | null. Precedence: `non_manifold`, `force_cut`, then `uv_seam`/`material` (section 6a), then `part`/`dart` (section 6b), then the rest.
- Edge IDs: unique undirected vertex pairs `(min, max)` of `normalized.obj`, sorted lexicographically, numbered from `E001`. `common.edge_table(faces)` is the only implementation.
- `anchor_deg`: direction (degrees CCW from +x, in island coordinates) of the 2D edge from vertex `F[f0][0]` to `F[f0][1]`, where f0 is the island's lowest face index. It ties a rotation to the faces rather than to how unfold happened to orient the island.
- Island IDs: sorted by descending area, ties by lowest face index.
- Each pair has exactly one flap object, even if hidden. Polygon = `a, b, b', a'` with the base on side `side`, pointing outward. `flipped: true` means the override moved it off the automatically chosen side. `auto_hidden: true` means the automatic choice found no room for a flap on either side (see below); the flap is hidden unless an override shows or flips it, and `auto_hidden` stays true while it does.
- Flap height starts at `flap_width_mm`, taper 45°. Short edges: reduce height and increase taper so the top stays ≥ 30 % of the base. A flap that overlaps a face of its own island or another flap there (positive area beyond tolerance): first try the other side (unless overridden), then shrink to no less than 2 mm, then tilt the two sides independently around what is in the way (each side may be shallower than the corner rules; the side at an unblocked end may be steeper, up to 90°, only as far as the top needs; the top stays ≥ 30 % of the base and parallel to it; height down to 1 mm; the tallest such flap on either side wins). If nothing fits: on a seam of at most 10 mm the flap is hidden automatically (`auto_hidden: true`, warning `FLAP_AUTO_HIDDEN`: glue edge to edge; `/edit-flap <ten> show <pair>` brings it back overlapping); on a longer seam it is kept at the smallest size, with `overlaps` + warning `FLAP_OVERLAP`. The polygon is always the 4-point trapezoid `a, b, b', a'`. For the strategy score an automatically hidden flap counts like an overlapping one.

CLI: `unfold.py <name> [--height MM] [--flap-width MM] [--fold-threshold DEG] [--paper A4|Letter] [--margin MM] [--seams auto|uv|material|parts] [--reset]`.
Error codes: `NO_UV` (section 6a), `MESH_CHANGED`, `JOIN_OVERLAP` (details: edge, overlapping face pairs), `JOIN_CYCLE` (details: edge; joining closes a loop that cannot lie flat), `JOIN_TOO_LARGE`, `JOIN_INVALID` (boundary/non-manifold), `FACE_TOO_LARGE` (details: `max_height_mm`, `longest_axis_not_z`; when true the message adds a `/prep <ten> --up y|z` hint), `NOT_PREPARED`, `FLAT_MODEL`, `BAD_SETTING`, `BAD_OVERRIDE`, `UNKNOWN_ID`, `DEGENERATE_FACE`, `EMPTY_MESH`, `INTERNAL_CHECK`. Warnings: `FLAP_OVERLAP`, `FLAP_AUTO_HIDDEN`, `NON_MANIFOLD`, `SLIT`, `NO_SOURCE_SEAMS` (section 6a).

- `force_cut` really separates the two faces. If forced joins prevent that, the cut is a slit inside one island: its flap is hidden and `SLIT` is warned.
- `cut_reason: overlap` also covers merges refused because flaps would have no room.
- Edges with 3+ faces carry `pairs: [ids]`; their pairs carry `key: "E012#1"`.

Island size: at some rotation, the footprint with flaps must fit the printable area reduced by the furniture strip (section 7).

### 6a. Seams from the source model (`--seams uv|material`)

Hand-made papercraft is cut along the artist's UV charts and material boundaries: compact, recognisable pieces instead of the few sprawling islands of `auto`.
- `seam_source` (`settings`, CLI `--seams`): `auto` (default; nothing below applies and `unfold.json` is byte-identical to what it was before this setting existed) | `uv` (UV seams + material boundaries) | `material` (material boundaries only).
- Source: `work/uv_source.json` (section 5). Over joinable edges only (2 faces, consistent winding): **material boundary** = the two faces have different `material` (a face missing from the file counts as material -1); **UV seam** (mode `uv`) = for one of the two shared vertices the faces give UVs differing by more than `1e-4` in u or v, or only one face has UVs. Boundary and non-manifold edges are cut anyway and keep their own reasons.
- **Charts** = faces connected across joinable edges that are not source seams. **Small chart merging**: a chart with fewer than 3 faces or under 150 mm² of paper (at the current scale) is merged into one neighbour, smallest first: the neighbour across UV seams only if there is one (material boundaries stay cut when possible), then the largest Σ length × (1 − angle/180) over the common border (long, flat borders first), then the lowest face. All source seams on that border are *released*. A merged chart that is still small merges again; a body that is one small chart stays alone. One neighbour per merge, so a small chart never bridges two large ones.
- The automatic solution then runs as in `auto`, except that kept source seams are not joined (only the rescue below may): each (merged) chart is unfolded on its own, with extra cuts only where it would overlap itself or exceed the page (`cut_reason` `overlap` / `page_size`, or `tree` for the edges a spanning tree leaves open). Released seams are ordinary candidates, but come last in every edge order, so a loop is closed (left cut) on a seam rather than elsewhere; they are joined only without overlap and within the page.
- **Small island rescue**: after that, an island still under the same thresholds (a small chart whose released seams could not be joined, or a scrap left by overlap cuts) is joined to any neighbouring island if a merge fits (no overlap, page, flap room as usual), across a kept seam if need be: UV seams before material boundaries, then the longest flattest edge. A body made of one small chart stays alone. Edges joined this way are part of the automatic solution (folds), and an edit rebuilds them like any automatic fold.
- Every cut edge that is a source seam (kept or released) has `cut_reason` `uv_seam` or `material` (unless `force_cut` / `non_manifold`). A source seam whose two sides coincide on paper is a fold like any other.
- `unfold.json` (non-auto only): `settings.seam_source`; `stats.charts = {"source": charts found, "merged": charts after merging, "released_seams": n, "small_faces": 3, "small_area_mm2": 150.0}`; `stats.source_cuts` = cut edges with reason `uv_seam`/`material`. Stdout summary: `seam_source` always; `charts` {source, merged, released_seams} and `source_cuts` when not auto.
- Overrides work as in `auto` and stay local: `force_cut` cuts, `force_join` may join across a kept source seam, `auto` restores. Rebuilding an edited group never joins a kept source seam on its own. The cache key includes `seam_source` and the kept seams.
- No usable `uv_source.json` (missing, e.g. no UVs in the input or dropped by Blender decimation or `--drop-uv` with `UV_DROPPED`; corrupt; or its `mesh_hash` differs from `normalized.obj`) with `uv` or `material` → error `NO_UV` (details `seam_source`, `reason`: `missing|stale|invalid`); `state.json` untouched. UV data but no source seam at all (e.g. `material` on a one-material model) → warning `NO_SOURCE_SEAMS`; the result equals `auto` apart from the new keys.

### 6b. Whole parts (`--seams parts`)

The way a maker cuts by hand: many whole, recognisable pieces, closed along their borders, without long slits running into them. More pieces and more pages than `auto`, but each one is easy to fold and artwork stays in one piece. `auto`, `uv` and `material` are untouched by this mode: their `unfold.json` and `layout.json` stay byte-identical.

- **Barriers**: with a usable `uv_source.json`, the source seams of mode `uv` that remain kept after small chart merging (section 6a). Without one (`missing`) there are no barriers and geometry alone decides; this is not an error. `stale` or `invalid` → `NO_UV` as in 6a. `NO_SOURCE_SEAMS` is never warned in this mode.
- **Planning** starts with every face as its own part and merges two neighbouring parts at a time, never across a barrier. Every merge must leave no overlap between faces and must fit the page with flaps like any automatic merge; too little room for a flap does **not** refuse a merge (the flap pass shrinks or hides that flap as usual), except on guarded seams (below).
  1. *Whole borders*. The common border of two parts is split into connected runs of edges. They merge only if **every** edge of the longest run coincides on paper (both ends within `WELD_MM`). Other runs may stay open, so a closed ring gets exactly one cut across it. The common border (all runs) must be at least 0.15 of the smaller perimeter of the two, so that two long strips do not hang together by a short edge; a border that is coplanar throughout is exempt. Highest score first: Σ length × (1 − angle/180)² over the common border ÷ the smaller perimeter of the two; ties by lowest faces. Repeat until nothing merges.
  2. *Small parts*. A part under 1.2 % of the total paper area, smallest first, joins its best neighbour along the edges that coincide. Runs that do not coincide stay open as **darts**, allowed only if each run is at most 0.3 × 2 × √(area of the merged part). Best = joined length ÷ perimeter of the small part + 0.5 × (area ÷ convex hull area of the result) − total dart length ÷ √(merged area); ties by lowest faces.
  3. The small island rescue of 6a (including its check for flap room), for what is still under its thresholds, and also for parts whose mean width (2 × face area / outline perimeter) is under 3 mm, the limit `qa` uses for `ISLAND_TOO_THIN`. A part that would overlap its neighbour however it is joined stays alone.
- **Guarded seams**: if automatic flaps of the finished plan would still get `FLAP_OVERLAP` (seams over 10 mm with no room on either side), the parts are planned again from the start with those seams guarded: a merge that would leave a guarded seam without room for even the slimmest flap on both sides is refused, in all three steps (merges along a coplanar edge are exempt, so flat faces stay whole). Seams that newly get into trouble are guarded too, for at most 6 rounds. A new plan replaces the best one so far only if fewer flaps overlap and it leaves no more parts under the thresholds of step 3. A plan without such seams is not touched.
- **The islands of the automatic solution are exactly these parts**: no other strategy, no improvement pass, no further cut. `stats.strategy` is `"parts"`.
- `cut_reason`: source seams as in 6a; `part` = a cut between two parts that is not a source seam; `dart` = an edge left open inside a part.
- `unfold.json`: `settings.seam_source: "parts"`; `stats.parts = {"planned": parts, "darts": open edges inside parts, "uv": bool, "border_share": 0.15, "small_share": 0.012, "dart_share": 0.3}` (`darts` counts the `cut_reason: dart` edges; source seams left open inside a part count in `source_cuts`); `stats.charts` and `stats.source_cuts` as in 6a when UVs were used, absent otherwise. Stdout summary: `parts` {planned, darts, uv}. `project.py status` reports `parts` the same way.
- Overrides as in 6a: local, and rebuilding an edited group never joins across a part border, a dart or a kept seam on its own; `force_join` may, and where the two parts do not fit together as wholes the rebuilt group can have more pieces than before. Removing the override restores the planned parts exactly.
- The cache key includes everything the plan depends on; `project.py qa` can try its suggestions in this mode, with and without UVs.

## 7. `layout.json`

```json
{
  "version": 1, "mesh_hash": "…", "unfold_hash": "sha256 of unfold.json",
  "paper": {"name": "A4", "width_mm": 210.0, "height_mm": 297.0}, "margin_mm": 10.0, "padding_mm": 4.0,
  "pages": [{"number": 1, "islands": ["I1"], "fill_ratio": 0.41}],
  "placements": [
    {"island": "I1", "page": 1, "rotation": 90.0, "tx": 0.0, "ty": 0.0, "x": 20.0, "y": 30.0, "w": 100.0, "h": 80.0, "locked": false}
  ],
  "warnings": []
}
```
- `page_point = R(rotation, CCW about the origin) · island_point + (tx, ty)`. `x, y, w, h` = resulting footprint bbox.
- Packing nests islands by their true shape (faces + visible flaps), not by bounding boxes: a small island may sit in the concave space of another. `padding_mm` is the minimum distance between the true footprint polygons of two islands on a page (bboxes may overlap). Footprints must also stay inside the printable rectangle and out of the furniture strip. Goal: few pages first, then compact pages; deterministic; byte-identical on re-run.
- **Tidy pages**: when `unfold.json` has `settings.seam_source: "parts"`, pages are laid out the way a maker would. Every other mode packs as before, byte-identical.
  - *Straight pieces*: an unlocked island is only placed at the four turns of its **own axis**, the angle at which the minimum-area rectangle around its faces (without flaps) is parallel to the page; when rectangles within 1 % of the smallest compete, the one with the most outline length parallel to the page wins, then the smallest angle. Only an island that does not fit the page at any of these four turns may take another angle.
  - *Matching pieces together*: islands with the same face area and the same rectangle (both within 0.5 %) form a family. Families are placed as a group, largest pieces first, next to each other and turned the same way where that costs no page. Families whose rectangles are within 10 % of each other share a reference turn and line up too.
  - Quality order: fewest pages; then fewest pages over which families are spread (Σ pages used by a family − 1); then fewest different turns inside families on one page; then fewest pieces out of line with their family on a page; then fewest turns of a family over all pages; then compact pages. Padding, margins, furniture strip, locks and determinism as always.
- Speed: packing runs after every edit, so a typical model (up to about 10 islands) should pack in about 2 s, and 60 islands within about 20 s.
- Every island from `unfold.json` fits a page at some rotation, not necessarily a multiple of 90°; packing must find it.
- Furniture strip: the bottom `common.FURNITURE_MM` (12 mm) inside the margin holds the 50 mm ruler and page label; on page 1 also the legend. Automatic packing never uses it.
- Warnings: `OUT_OF_MARGIN`, `ISLAND_OVERLAP` (true polygons of two placed footprints), `LOCK_STALE` (also for an invalid or duplicate lock), `ON_FURNITURE` (a locked footprint touches the furniture strip and may cover the ruler), `EMPTY_PAGE` (a lock names a page beyond the count; pages in between stay empty; lock pages are capped at 99). Locked placements are honoured even when they warn.
- Invalid settings (margin, padding, height…) → `BAD_SETTING`, here and in unfold.
- CLI: `pack_layout.py <name> [--paper A4|Letter] [--margin MM] [--padding MM] [--height MM]`. If height, paper or margin differ from those in `unfold.json`, it re-runs unfold first through `unfold.run`. Stale or missing `unfold.json` → `NOT_UNFOLDED`.

## 8. Rendering and export

- Page drawing is computed once by `common_draw` helpers inside `render_preview.py` and reused by `export_print.py`, so the preview and the print cannot disagree. Function: `page_primitives(unfold, layout, page_number) -> list[dict]` in page mm, y up: `{"type": "line|polygon|text", "role": "cut|mountain|valley|flap|label_island|label_edge|label_pair|ruler|legend|page_label", …}`.
- Line styles (from `common.LINE_STYLES`): cut solid 0.35 mm black; mountain dash-dot 0.25 mm; valley even dash 0.25 mm; flap thin light 0.15 mm. Colours in preview: cut black, mountain red, valley blue, flap grey/green fill. Print keeps the same dash patterns so it survives greyscale.
- A cut edge carrying a visible flap: the base line is a fold line (it is folded, not cut); the flap's three free sides are drawn in the thin light `flap` style (role `flap`, solid), which is also where the scissors go. The side without the flap is a cut line. The base line's style follows the pair's fold sign.
- Every cut side is drawn: both sides of each pair, every boundary edge, and the unpaired leftover side of an edge with 3+ faces.
- Both sides of a seam show the pair ID (`P001`), inside the face next to the edge. Edge IDs (`E012`) appear in the preview for seams and visible folds. The printed PDF/SVG shows pair and island IDs but not edge IDs.
- Pair labels on print, in order of preference: (1) inside the face next to the edge; (2) on the flap itself, for the side that carries the flap; (3) a leader line from the edge to free space on the same island (faces or its own flaps), first without crossing a fold line, then crossing; (4) text crossing a fold line next to the edge; (5) last resort, 0.92 mm cap height (`PAIR_TINY` 1.25 em) instead of the usual minimum 1.2 mm (`PAIR_MIN` 1.65 em), beside the edge or by a leader. A label may never sit on waste paper outside the island, because it is lost when the piece is cut out, nor touch a cut or flap line; a leader keeps clear of every drawn line it does not start on. The goal is that every pair shows its ID on at least one side (priority), then on both sides, then as large as room allows: every label is placed at the minimum size first, then grown up to 3.2 em (2.4 mm cap) where it still fits. Short edges and crowded sheets are handled first; a sheet where some pair stays unlabelled is relabelled with that pair first (up to 3 attempts), and a pair still without a label gets a dense search (turned label, leader through a narrow strip) that may lift nearby labels and re-place them. A pair split over two sheets is chased on the sheet of its side 0. A label counts for the side it lies nearest to (relevant when both sides of a slit sit on one island). The unfold preview (not printed) uses a single quick attempt.
- Renderers write `work/labels.json`: `{"version": 1, "layout_hash": "…", "pages": {"1": {"pairs": {"P001": {"sides": [true, false], "methods": ["face", "flap"]}}, "islands": {"I1": true}}}}`, one entry per pair side actually printed (print variant, not preview). `layout_hash` = sha256 of the bytes of `work/layout.json` (same as `common.file_hash`). `common.ProjectPaths.labels` is its path. `project.py show … --all | --offset N --limit N` lists beyond the default cap of 200. Both `render_preview` and `export_print` write it from the same placement code (print variant), so they always produce identical content for the same layout; whichever runs last leaves the same file.
- Labels are rotated to stay readable (never upside down), shrink on short edges, and have a leader or are omitted with warning `LABEL_OMITTED` if below the minimum readable size.
- Preview: 150 dpi, faint 20 mm grid with coordinates, margin box.
- SVG: `width="210mm" height="297mm" viewBox="0 0 210 297"`; one ruler group per page, `id="ruler-50mm-p1"`, `ruler-50mm-p2`… with `class="ruler"` and `data-page`, containing a main line of exactly 50 units. Groups with `class` = role. Page groups `id="page-1"`.
- Dashes are real dash patterns (`stroke-dasharray`, PDF `d` operator), never separate short segments.
- PDF: reportlab, MediaBox = sheet size in points, ruler line exactly 50 mm, text "50 mm" extractable. Embedded DejaVu Sans from matplotlib.
- CLI: `render_preview.py <name>`; `export_print.py <name>`. Stale layout (hash mismatch) → `LAYOUT_STALE`; unfold.json whose `mesh_hash` differs from the current normalized.obj → `MESH_CHANGED` (export never writes an outdated pattern).
- Speed: after an edit, `render_preview.run` should take at most about 3 s for a 320-face model with artwork off (goal: 2 s); redraw only what changed if needed, but the output must stay identical to a full redraw.

### 8a. Artwork (`settings.artwork: texture`)

With `none` (default) every output is the same as before this setting existed: identical bytes for PDF, SVG and `labels.json`, identical pixels for PNGs (their metadata carries a code key).
- `scripts/artwork.py` rasterises one image per sheet: `page_artwork(paths, unfold, layout, page_number, dpi, bleed_mm) -> PIL.Image | None` (RGBA, transparent where there is no artwork, None if the sheet has none). All geometry comes from `unfold.json` and `layout.json`; UVs, materials and images from `uv_source.json`. No new dependency (numpy, scipy, shapely, Pillow).
- Per 2D triangle an affine map from page mm to UV, sampled bilinearly. UV origin is the **bottom-left** of the image (`row = (1 - v) * height`), for every source format as written by `mesh_prep`; outside 0–1 u and v follow the material's `wrap` (missing = repeat); `clamp` holds the border texel, `mirror` flips every other copy; a face lying within one copy of the image does not blend in the opposite border. When the image has more pixels than the print needs, it is area-averaged first (no aliasing). The printed side is the outside: artwork is never mirrored.
- glTF: `base_color` is linear. It multiplies the image in linear light and the result is converted back to sRGB; a flat `base_color` is converted to sRGB. Alpha follows `alpha_mode` (missing = `OPAQUE`): `OPAQUE` ignores the alpha of image and colour, `MASK` prints a pixel fully or as white paper by `alpha_cutoff`, `BLEND` composites over white (in sRGB, as for OBJ). Vertex colours (`paint.json`) are interpolated linearly over the face and multiply the result in linear light, alpha included, before `alpha_mode` applies. Any other format: image × `base_color` in sRGB. OBJ (`source_file` ends in `.obj`): the image is printed as it is and `base_color` is ignored, colour and alpha, because exporters write an average or arbitrary `Kd` next to `map_Kd`. In every format a null or unusable image gives a flat `base_color`; both null = white. In formats other than glTF vertex colours take the place of the flat `base_color`, in sRGB. For OBJ, image alpha is composited over white. Faces in neither `uv_source.json` nor `paint.json` stay blank paper.
- `artwork.Look(materials, fmt, faces, open_image)` is the shared colour source: `faces` maps a face to `(material, uv or None, colors or None)`, `open_image(rel)` finds an image file, and `look.colours(face, bary, texels) -> uint8 RGB (n, 3)` gives the printed colour at barycentric positions, area-averaged for `texels` source texels per sample. `bake.py` uses it, so baked and directly printed colours agree.
- Bleed: artwork extends `artwork_bleed_mm` beyond **cut** sides and onto the base of flaps by repeating the colours at the edge, and never over another face of the island or within half of `padding_mm` of another island. The rest of a flap stays blank for glue. Between joined faces there is no gap and no visible seam line.
- Layer order: artwork, then line work and text. The flap fill is drawn first, under the artwork. Fold lines and labels stay legible on dark artwork: they get a thin white halo, drawn only when the artwork is on; cut lines get a white rim on their outer side (where two cut sides lie flush it falls on the neighbouring face). In SVG the text halo is a second copy of the text in a group with `class="halo"`. Label positions, sizes and `labels.json` are the same with artwork on and off.
- Outputs: page PNGs show the artwork at preview resolution; the PDF and the SVGs embed the image at `artwork_dpi`, placed in exact mm (SVG: `<image>` with a data URI inside a group with `class="artwork"`, so each file stands alone). `unfold_preview.png` stays line work only.
- Artwork settings are part of the page PNG cache key, together with the hashes of `uv_source.json`, `paint.json` and of every image used.
- `export_print` with artwork on writes `work/export.json`: `{"version": 1, "layout_hash": "…", "artwork": {"mode": "texture", "dpi": 300, "bleed_mm": 1.0, "source_hash": "…"}}`, and deletes the file when artwork is off. `source_hash` covers `uv_source.json`, `paint.json` and the images: `artwork.source_hash(paths)`. Without a `paint.json` the hash is the same as before that file existed, so older exports stay current.
- Artwork needs `uv_source.json` or `paint.json`; one of them is enough, and one that is present but stale or invalid is an error even when the other is fine. Artwork on without a usable source → error `NO_UV` (same details as section 6a) in `project.py artwork … on` and `export_print`; `render_preview` draws line work and warns `NO_UV`. A referenced image that is missing (including a material with `missing_image`) or unreadable → warning `TEXTURE_MISSING` (details `material`, `image`), and the material is drawn as flat `base_color`. Images are only read from inside the project folder. An image of more than 100 megapixels is area-averaged by the smallest whole factor that brings it under that limit (JPEG is decoded reduced where possible) and used without a warning; one of more than 400 megapixels is not decoded and counts as unusable (`TEXTURE_MISSING`; the message gives the size). The SVG image reference is `xlink:href`, which older programs also read.

## 9. `project.py`

```
project.py new <name> <path_3d>
project.py seam <name> cut|join|auto <edge_id>
project.py flap <name> flip|hide|show <pair_id>
project.py island <name> <island_id> [--page N] [--rotate DEG] [--move X Y] [--unlock]
project.py artwork <name> on|off [--dpi N] [--bleed MM]
                                              # section 8a
project.py status <name>
project.py qa <name>
project.py show <name> <what> [<what> …]     # what: E012 | P003 | I2 | pairs | islands | folds
```
- `show`: read-only lookup, so nobody needs `python -c` or jq. `{"items": […]}` with compact records and **no coordinates**: edge → id, kind, fold, angle_deg, length_mm, pair, override, cut_reason, islands; pair → id, edge, fold, angle_deg, length_mm, islands `[a, b]`, cut_reason (of its edge), flap `{island, hidden, flipped, height_mm, overlaps}` plus `auto_hidden: true` when set; island → id, number of faces, area_mm2, size_mm, pairs, neighbours `{island: [pair ids]}`, and page/x/y/w/h/rotation/locked when packed. `folds` lists only visible folds. Unknown ID → `ID_NOT_FOUND`. Lists are capped at 200 items with `"total"`.
- `new`: fails with `PROJECT_EXISTS` if present. Copies the file (and for `.obj` its `.mtl`/textures if found), then `chmod a-w`. An `mtllib` line may name several files; `common.mtllib_files(folder, text) -> list[Path]` splits it for both `project.py new` and `mesh_prep`: the whole text if that is a file, otherwise quoted names and the longest runs of words that are files, left to right, unknown words skipped. For a material defined in several files of one line the first file wins. `mesh_prep` reads only files whose real path lies inside the project folder. Companion files are copied only if their real path, after following symlinks, lies inside the folder of the source file.
- `seam`: builds the new state in memory, calls `unfold.run` with it; saves state only if it succeeds. Accepts a pair ID too and resolves it. `auto` removes the override.
- `flap flip` toggles `flip_side`. `hide`/`show` set `hidden`. Then re-runs unfold. An entry back at `flip_side: false, hidden: false` is removed (default), except after `show` on a pair whose flap unfold.json marks `auto_hidden`: that entry is kept, because it is what keeps the flap visible.
- `island`: starts from the current placement in `layout.json`. `--move X Y` sets the absolute lower-left corner on the sheet in mm. `--rotate` sets the absolute rotation, keeping the footprint centre when no `--move`. Saves the lock, re-runs pack.
- `artwork`: checks the source (`NO_UV`) and the values (`BAD_SETTING`; the bleed may not exceed half of `padding_mm`), saves the settings, then re-renders the page PNGs if a fresh layout exists. `off` keeps `artwork_dpi` and `artwork_bleed_mm`. It never touches `unfold.json`, `layout.json` or the overrides.
- After `seam`/`flap`, if `layout.json` existed it re-runs pack too, then previews.
- After a successful export with nothing stale and `qa` passing, `status.next_step` is null and the summary says the pattern is ready to print. If everything is fresh but `qa` reports errors, `next_step` is `/qa <ten>`, `ready_to_print` is false and `qa_errors` counts the error codes.
- `qa` reads `work/labels.json` (if missing or stale: info `LABELS_NOT_RENDERED`). A pair with no printed ID on either side → error `PAIR_UNLABELED`; a pair between two different islands missing its ID on one side → warning `PAIR_HALF_LABELED`; same island, one side missing → info. An island without its ID → error `ISLAND_UNLABELED`. Suggestions: a larger `--height`, or `/edit-seam … join` for very short seams.
- An island without its printed ID whose mean width (2 × face area / perimeter of its outline) is under 3 mm is too thin to fold or label: `qa` reports one error `ISLAND_TOO_THIN` (details `width_mm`) in place of `ISLAND_UNLABELED` and of `PAIR_UNLABELED` for pairs lying wholly on such islands. A narrow island that does carry its ID is not reported, and without a fresh `labels.json` the check is not made. A wider island without its ID stays `ISLAND_UNLABELED`, with a larger `--height` as suggestion. The suggestion is a `--height` that reaches 3 mm if every face still fits the page at that height, otherwise to thicken or remove that body in the source model.
- A suggestion must be able to work. `FLAP_OVERLAP`: `/edit-flap … flip` only when the other side is actually free; otherwise the seam's `join` only if it reduces the overlaps without adding an island or hiding a flap; otherwise a larger `--height`, or trimming that flap by hand when no larger height fits. Edits are tried in memory, without writing any file, at most 8 per run; a suggestion that was not tried is worded as conditional. `status` runs the same checks without these trials.
- `qa` must never suggest hiding the only flap of a seam as a routine fix; for tiny flaps it suggests a larger `--flap-width`, a larger `--height`, or `/edit-seam … join` where the join is possible.
- When artwork is on but there is no usable artwork source (section 8a), `status` is not ready to print, says why, and `next_step` is `/edit-artwork <name> off`, or `/prep <name>` when the file is stale or invalid. The `NO_UV` message of export names the same way out.
- `status` also reports `artwork` (`none`|`texture`); the exported pattern is stale when `work/export.json` (missing = no artwork) disagrees with the artwork settings, or its `source_hash` with the current source.
- `status`: stage reached, pages, islands, pairs, override counts, `seam_source` (and `charts` / `parts` when `unfold.json` has them), outstanding warnings, stale files (unfold.json is stale when its `seam_source` differs from the settings), `next_step` (a slash command).
- `qa`: machine checks over the JSON files, independent of the numbers the scripts reported: triangle areas and orientation, edge lengths against normalized.obj × scale, intra-island overlap, flap overlaps, page overflow, island overlap on a page, narrow corners (< 10°), short edges (< 3 mm), tiny flaps. Output `{"pass": bool, "issues": [{"severity": "error|warning|info", "code", "message", ids…, "suggestion": "/edit-flap … "}]}`.
- Unknown project → `PROJECT_NOT_FOUND`. `status` never fails on missing files: it reports the stage. `qa` without `normalized.obj` → `NOT_PREPARED`, without `unfold.json` → `NOT_UNFOLDED`; without `layout.json` it checks the unfold only and adds an info issue `NOT_PACKED`.
- `project.py` imports the other scripts lazily, inside functions.

## 10. `common.py` public API

```python
ROOT, PAPER_SIZES, LINE_STYLES, FURNITURE_MM = 12.0, DEFAULT_SETTINGS, EPS_AREA_MM2 = 1e-6
class UnfoldError(Exception): code, message, details
@dataclass(frozen=True) class ProjectPaths: root, input, work, output, state, normalized, uv_source, paint, baked, mesh_report, unfold, layout …
projects_dir() -> Path
get_paths(name, must_exist=True) -> ProjectPaths          # validates the name
default_state(name, source_file) -> dict
load_state(paths) -> dict
save_state(paths, state) -> None
clear_overrides(state) -> None
has_overrides(state) -> bool
write_json(path, obj), read_json(path)                    # atomic write
file_hash(path) -> str
load_normalized(paths) -> (vertices float64 (n,3), faces int64 (m,3))   # exact text parse, no trimesh processing
write_normalized(path, vertices, faces)                    # repr-precision floats
edge_table(faces) -> EdgeTable                             # .edges (k,2), .ids [str], .edge_faces: list[list[(face, local_edge)]], .index {(a,b): i}
resolve_registry_key(state, any_id), resolve_edge_id(state, any_id)   # P/E id, case-insensitive; see docstrings
warn(code, message, **ids) -> dict
emit_ok(script, project, summary, warnings, files) -> int
emit_error(script, project, err) -> int
cli(script, fn) -> wrapper turning UnfoldError into the protocol above
paper_size(name) -> (w, h)
printable_rect(paper, margin, furniture=True) -> (x0, y0, x1, y1)
mtllib_files(folder, text) -> [Path]                      # files named by an OBJ `mtllib` line, see section 9 (`new`)
polygon_union(polys) -> geometry                          # plain GEOS union, or one on a 1e-7 mm grid when the plain one lost area; use it for faces and flaps
```
`local_edge` i joins face vertices i and (i+1)%3.

`run` signatures:
```python
mesh_prep.run(name, weld_epsilon=None, up=None, decimate=None, blender=None, decimator=None, drop_uv=False, bake=False) -> dict   # returns the stdout summary payload
unfold.run(name, state=None, *, height=None, flap_width=None, fold_threshold=None, paper=None, margin=None, reset=False, seams=None) -> dict
    # state given → use it instead of the file; always saves state on success
pack_layout.run(name, state=None, *, height=None, paper=None, margin=None, padding=None) -> dict
render_preview.run(name, which="auto") -> dict             # "unfold" | "pages" | "auto" (whatever exists and is fresh)
export_print.run(name) -> dict
```
All return `{"summary": …, "warnings": […], "files": […]}`.

## 11. Fixtures

`sample_meshes.py [--out DIR]` writes OBJ files with outward normals, resting on z = 0, centred is not required:
- `cube.obj` 1×1×1, 8 v, 12 f. `tetrahedron.obj` regular, 4 v, 4 f.
- `house.obj` box with a gable roof, closed, 10 v, 16 f, convex.
- `l_shape.obj` extruded L (outer 2×2, thickness 1, depth 1), standing upright so the profile is in XZ, 12 v, 20 f, exactly one concave dihedral edge (270° interior), watertight.

Functions `cube()`, `tetrahedron()`, `house()`, `l_shape()` return `(vertices, faces)`; `FIXTURES` maps name → function.

## 12. File ownership

| Files | Owner task |
|---|---|
| `docs/`, `requirements.txt`, `.gitignore` | orchestrator |
| `scripts/common.py`, `scripts/project.py` | 1 |
| `scripts/sample_meshes.py`, `tests/fixtures/` | 2 |
| `CLAUDE.md`, `.claude/**/*.md` | 3 |
| `.claude/settings.json`, `.claude/hooks/`, `tests/test_guard.py` | 4 |
| `scripts/mesh_prep.py`, `tests/test_gltf_materials.py`, `tests/test_paint.py` | 5 |
| `scripts/decimate.py`, `scripts/intersect.py`, `tests/test_decimate.py`, `tests/test_intersect.py` | 10 |
| `scripts/unfold.py` | 6 |
| `tests/test_invariants.py`, `tests/conftest.py` | 7 |
| `scripts/pack_layout.py` | 8 |
| `scripts/render_preview.py`, `scripts/export_print.py`, `scripts/artwork.py`, `scripts/bake.py`, `tests/test_artwork.py`, `tests/test_bake.py` | 9 |
| `tests/test_qa_suggestions.py`, `tests/test_mtllib.py` | 1 |
| `tests/test_seams_parts.py` | 6 |
| `tests/test_pack_tidy.py` | 8 |
