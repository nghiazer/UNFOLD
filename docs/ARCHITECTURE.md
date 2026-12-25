# UNFOLD architecture

This document explains what the workspace is made of, where data flows and why it is designed this way. The exact contract (flags, JSON fields, error codes) is in [CONTRACT.md](CONTRACT.md); when the two documents disagree, CONTRACT.md is right.

## 1. Two layers

```mermaid
flowchart TB
    U["User<br/>(English, slash commands)"] --> CC

    subgraph CC["Claude Code layer (.claude/)"]
        direction LR
        CMD["commands/<br/>/new-model … /export-pattern"]
        AG["agents/<br/>mesh-inspector · unfolder-optimizer<br/>print-qa · assembly-guide"]
        SK["skills/<br/>mesh-prep · unfold-engine<br/>pack-export · artwork-print"]
        RU["rules/ + CLAUDE.md<br/>hard rules"]
        HK["hooks/guard_input.py<br/>settings.json"]
    end

    CC -- "calls .venv/bin/python scripts/…<br/>reads JSON stdout" --> PY

    subgraph PY["Python layer (scripts/)"]
        direction LR
        MP[mesh_prep.py] --> UF[unfold.py] --> PK[pack_layout.py] --> RP[render_preview.py] --> EX[export_print.py]
        PR["project.py<br/>new · seam · flap · island<br/>artwork · status · qa · show"]
        CM[common.py]
        DC[decimate.py] -.-> MP
        AW[artwork.py] -.-> RP
        AW -.-> EX
    end

    PY --> FS[("projects/&lt;name&gt;/<br/>input · state.json · work · output")]
```

**The Python layer** does all the geometry and is the only place numbers are produced. The scripts run headless, need no Claude, and give deterministic results.

**The Claude Code layer** understands the user's request, chooses scripts and parameters, reads the JSON results, explains them in English, and hands long jobs to specialist agents.

The boundary between the two layers is a hard rule in `CLAUDE.md`: **Claude never computes, estimates or invents any coordinate, length, fold angle or flap position.** A language model doing geometry in its head will be wrong in ways that are hard to spot; a script with tests will not. Any number Claude states must be traceable to a script's stdout or to `project.py show`.

## 2. Data flow

```mermaid
flowchart LR
    IN["input/model.*<br/>(read-only)"] --> MP[mesh_prep]
    MP --> NO["work/normalized.obj<br/>work/mesh_report.json<br/>work/preview_3d.png<br/>work/uv_source.json · paint.json<br/>work/baked.png"]
    NO --> UF[unfold]
    ST["state.json<br/>settings + overrides"] --> UF
    UF --> UJ["work/unfold.json<br/>work/unfold_cache.json"]
    UJ --> PK[pack_layout]
    ST --> PK
    PK --> LJ[work/layout.json]
    UJ --> RP[render_preview]
    LJ --> RP
    RP --> PNG["work/unfold_preview.png<br/>work/page_NN.png<br/>work/labels.json"]
    UJ --> EX[export_print]
    LJ --> EX
    EX --> OUT["output/pattern.pdf<br/>output/pattern.svg<br/>output/pattern_pNN.svg"]
    UJ -. "project.py show" .-> AGD[assembly-guide agent]
    AGD --> GUIDE[output/assembly_guide.md]
```

Each file in `work/` carries the hash of the file it depends on (`mesh_hash`, `unfold_hash`, `layout_hash`). A later step detects that an earlier one is stale and refuses to run (`MESH_CHANGED`, `LAYOUT_STALE`, `NOT_UNFOLDED`) instead of exporting a mismatched printout. `project.py status` lists the stale files and the command to run next.

## 3. Intent and products

| Kind | Where | Who writes it | Can it be regenerated? |
|---|---|---|---|
| Source file | `input/` | `project.py new`, then `chmod a-w` | no, and nobody may edit it |
| User intent | `state.json` | only `project.py`, `unfold.py`, `pack_layout.py` | no, it is the source of truth |
| Intermediate products | `work/` | the scripts | yes, delete freely |
| Printout | `output/` | `export_print.py`, the `assembly-guide` agent | yes |

`state.json` holds only settings (`settings`) and manual edits (`overrides`: edges forced to cut/join, flaps flipped/hidden, pieces locked in place), plus the `pair_registry` that keeps pair IDs stable. Everything else is recomputed from the mesh and `state.json`.

Some commitments that come with this:

- **A failing command does not change state.** `project.py seam/flap/island` builds a new state in memory, runs unfold/pack with it, and writes only on success. On failure `state.json` is identical byte for byte.
- **Atomic writes.** Every JSON file is written to a temporary file in the same folder and then `os.replace`d.
- **Overrides anchor to edges, not to pair IDs.** Flap choices are keyed by edge ID, so an edge that disappears and reappears keeps its earlier choice. A piece lock anchors to the set of faces and the angle of a reference edge, so it survives changes of height or paper size.

## 4. The Python layer

### Common protocol

- Each script prints **exactly one** JSON object to stdout: `ok`, `summary`, `warnings` (at most 20, the full list is in the file), `files`. On failure: `ok: false`, `error.code`, `error.message` (English), `error.details`, exit code 1. Logs go to stderr.
- Each script has `main(argv)` for the CLI and a pure `run(...)` function that raises `common.UnfoldError(code, message, details)`. `project.py` calls the other scripts' `run` directly.
- Runs from any folder (the repo root is derived from `__file__`). `UNFOLD_PROJECTS_DIR` changes the projects folder (used by tests).

### `mesh_prep.py`: mesh normalization

1. Reads OBJ with its own parser (concave n-gons are cut by ear clipping); STL, glTF/GLB, PLY and OFF go through trimesh. A glTF scene is flattened using the node transforms, mirroring transforms flip the face winding, and then Y-up is rotated to Z-up.
2. Welds vertices with an epsilon relative to the bounding box diagonal, drops degenerate and duplicate faces, splits T-junctions.
3. Makes face winding consistent on each patch; every closed shell gets outward normals (a shell nested inside another is kept as a hollow cavity); open patches get the most plausible guess.
4. Optional face reduction, followed by another cleanup. The default is `decimate.py` (quadric-error edge collapse in numpy/scipy, deterministic, keeps UVs, materials, borders and topology). If the reduced mesh has more faces cutting through each other than before (`intersect.py`), it is reduced again refusing such collapses. With `--bake`, `bake.py` repaints the old look onto the reduced mesh, one chart per face, with the colours of the closest points of the old surface. Blender running in the background is an alternative that drops UVs and materials.
5. Rates complexity by the number of coplanar face groups (adjacent triangles that differ by less than 0.5°).

The output mesh keeps its source units; only choosing `--height` at the unfold step gives mm.

### `unfold.py`: unfolding

1. Each triangle is laid flat from its own 3D shape. After that it is only rotated and translated, at most O(log n) times (always moving the smaller piece), so lengths and areas are correct up to rounding error.
2. Pieces grow Kruskal-style on the dual graph (faces are vertices, shared edges are edges). A merge is rejected when it makes faces overlap, when the piece with its flaps no longer fits the page, or when it would close a `force_cut` edge.
3. The automatic solution depends only on the mesh and the settings: it tries several deterministic edge orders (coplanar edges always first), improves the most promising order with simulated annealing using a fixed seed, and keeps the solution with the lowest score: `number of pieces + 0.25 × number of flaps that still overlap`, then the shortest total cut length. A pattern with a few more pieces but cuttable flaps beats one long twisted strip with flaps overlapping each other. The result is cached in `work/unfold_cache.json`.
4. An edge override rebuilds only the affected pieces; other pieces keep their coordinates. Removing an override (`auto`) gives back exactly the earlier result.
5. Flaps are placed as if there were no flap overrides, and the flip/hide is applied afterwards. When a flap overlaps, the order of attempts is: switch sides, shrink down to 2 mm, angle each side edge around the obstacle (up to 1 mm high, the tip always ≥ 30 % of the base). If nothing works: an edge ≤ 10 mm gets its flap hidden automatically (`FLAP_AUTO_HIDDEN`), a longer edge keeps the smallest size and reports `FLAP_OVERLAP`.
6. Fold sign: for a face with outward normal n1, a point p on the shared edge and the neighboring face's centroid c2, `dot(c2 − p, n1) < 0` is a mountain fold and `> 0` is a valley fold; an angle below the threshold is flat and not drawn.

Seam modes (`--seams`): `auto` (default) is the search above. `uv` and `material` first cut along the source model's UV seams and material boundaries. `parts` replaces the search with a planner that merges faces into whole parts, never across a kept UV seam or material boundary when the model has UVs: pieces close along their borders, with at most short open cuts (darts).

### `pack_layout.py`: page packing

- The footprint of a piece is its triangles plus the flaps currently shown. Pieces are nested by their true shape: `padding_mm` is the minimum distance between two polygons, and bounding boxes are allowed to overlap.
- Each page is a square-cell grid (0.5 mm when the compute budget allows, coarser for large models). The cell grid is made conservative, so a free spot on the grid is also free geometrically. All free positions of a piece on a page are computed with one FFT correlation.
- Rotation angles tried: 0/90/180/270, the four angles of the smallest bounding rectangle, the four angles that align the longest edge of the convex hull with the page axes; a finer search if none fits.
- With `--seams parts`, unlocked pieces are turned only to sit straight on the page (another angle only if a piece fits no other way), and matching pieces are placed together. Locks still win.
- Greedy first-fit across pages, with a few orderings and placement rules inside a deterministic budget; picks the fewest pages, then the most compact. The final positions are re-checked with exact geometry (shapely). A rerun gives identical bytes.

### `render_preview.py` and `export_print.py`: drawing and export

- The drawing of a page is computed **once** (`page_primitives`) and shared by the PNG preview, the PDF and the SVG, so the preview cannot differ from the printout.
- Line styles follow `common.LINE_STYLES`: cut solid 0.35 mm; mountain fold dash-dot 0.25 mm; valley fold evenly dashed 0.25 mm; flap thin 0.15 mm. A dashed line is a real dash pattern (`stroke-dasharray`, the PDF `d` operator), not many short segments.
- Pair labels `P…` are placed in this order of preference: inside the face next to the edge; on the flap; a leader line to free space on the same piece; text straddling a fold line; finally size 0.92 mm. A label never sits on discarded paper. Short edges and crowded pages are handled first; every label is placed at the smallest size first and enlarged where there is room. The result is written to `work/labels.json` so `qa` can check it.
- The PDF is made with reportlab and embeds the DejaVu Sans font (it covers non-English piece and project names); the 50 mm ruler is exact; the SVG has the exact sheet size (`width="210mm"`, `viewBox="0 0 210 297"`).

### `artwork.py`: the artwork layer

Off by default. When on, it paints one image per page from `unfold.json`, `layout.json`, `uv_source.json` and `paint.json` (colours of faces that UVs do not describe; unfolding never reads it): each triangle is mapped to its UVs or gets its own colours, the colours bleed past cut lines and onto flap bases, and the image lies under the line work, which gets a thin white halo. `render_preview.py` and `export_print.py` both use it; `export_print.py` records what it exported in `work/export.json` so `status` can tell when the pattern is out of date.

### `project.py`: entry point for edits and lookups

| Subcommand | Role |
|---|---|
| `new` | Create a project, copy and lock the source file |
| `seam`, `flap`, `island` | Change intent: build a new state, rerun unfold/pack/preview, write the state on success |
| `artwork` | Turn texture printing on or off, set resolution and bleed, redraw the previews |
| `status` | Stage, summary numbers, stale files, `next_step` |
| `qa` | Independent check on the JSON: triangle areas and orientation, edge lengths against the mesh × scale, overlap, flaps, page overflow, narrow corners, short edges, missing labels, pieces too thin to fold. Returns `pass` and `issues[]` with a `suggestion` that is a slash command |
| `show` | Look up one or more IDs, with no coordinates, so Claude does not have to read large JSON files |

`qa` deliberately does not trust the numbers the other scripts report: it recomputes from `normalized.obj` and the JSON files.

## 5. The Claude Code layer

### `CLAUDE.md` and `rules/`

`CLAUDE.md` is loaded by Claude Code every session: role, hard rules, coordinate conventions, how to call Python, workflow. Three files in `.claude/rules/`:

- `geometry-invariants.md`: the eight invariants every result must satisfy (area, length, no mirroring, no overlap, fold sign, exactly one flap per pair, flaps do not overlap, boundary edges have no flap);
- `print-standards.md`: paper sizes, margin, line styles, ruler, suggested paper;
- `token-efficiency.md`: read summaries first, never print vertex/face lists, look up with `project.py show`.

### Slash commands (`commands/`)

Each file is one command: a description, an argument hint, the list of allowed tools (only the scripts it needs) and the steps. Every command opens with the same block: do not compute numbers yourself, do not edit `state.json`/`work/`, ask when a parameter is missing, report the error code and stop on `ok: false`.

### Agents (`agents/`)

| Agent | Model | Used by | Permissions | Job |
|---|---|---|---|---|
| `mesh-inspector` | sonnet | `/prep` | Bash, Read | Runs `mesh_prep`, assesses the mesh, concludes suitable / hard / needs face reduction |
| `unfolder-optimizer` | opus | on request | Bash, Read | Reduces the piece count: tries joining edges one at a time, keeps or reverts, at most 15 changes |
| `print-qa` | sonnet | `/qa` | Bash, Read | Runs `qa`, looks at each page PNG, returns a fix list by ID with commands; does not change state |
| `assembly-guide` | sonnet | `/export-pattern` | Bash, Read, Write | Builds the piece graph from `show islands`, writes `assembly_guide.md`; may write only that file |

Handing work to agents keeps the main session short (an agent reads PNGs and runs many lookups) and lets you pick a model that fits the difficulty.

### Skills (`skills/`)

Background knowledge loaded when needed: `mesh-prep`, `unfold-engine` and `pack-export` describe the scripts, JSON fields and error codes of each stage. `artwork-print` describes texture printing.

### Protecting the source file: three layers

1. File system: `project.py new` applies `chmod a-w` to the files in `input/`.
2. Claude Code permissions: `settings.json` has `deny: Edit(/projects/*/input/**)`.
3. A `PreToolUse` hook (`hooks/guard_input.py`): blocks Bash/Edit/Write aimed at `input/` (delete, move, overwrite, `chmod`…). This is a guard against accidents, not a sandbox: it splits simple shell commands and can be bypassed by a deliberate command. The hook uses only the standard library and runs with the system `python3` before `.venv` exists.

`settings.json` also pre-allows the `.venv/bin/python scripts/<script>.py …` commands that the slash commands use (in Windows form too), so the workflow does not keep asking for permission. Those scripts take no flag that names a program to run or an output path. Two more commands are allowed only exactly as written: `scripts/sample_meshes.py` (its `--out` writes anywhere) and `-m pytest tests -q` (pytest runs any file it is given or finds, so it is kept to `tests/`).

## 6. Design principles

- **Numbers only from scripts.** Claude orchestrates and explains; it does not compute.
- **Deterministic.** Same mesh, same settings, same overrides: the same result byte for byte. Annealing uses a fixed seed; a wrong or missing cache is recomputed and never changes the result.
- **Local, reversible edits.** A change only touches the pieces involved; removing it restores the earlier result exactly.
- **No forcing.** A change that is geometrically invalid is rejected with an error code (`JOIN_OVERLAP`…) and never produces a wrong pattern.
- **The preview is the printout.** The same drawing code produces the PNG, PDF and SVG.
- **Independent checking.** `qa` does not trust numbers that other scripts report themselves.
- **Contract first.** Any change to an interface between scripts edits `CONTRACT.md` first, then the code and tests follow.

## 7. Coordinate conventions

- 3D: right-handed, up axis **+Z**. Front faces are CCW seen from outside.
- 2D: mm, front faces are still CCW (positive signed area), never mirrored. The printed side is the outside of the model.
- Page: origin at the bottom-left, x to the right, y up. SVG flips y only at draw time.
- Face and vertex indices start at 0. IDs: `E001` (edge, by sorted vertex pair), `P001` (pair, issued once, never reused), `I1` (piece, by decreasing area).

## 8. Possible extensions

- Adding a paper size: `common.PAPER_SIZES`, then the contract and tests.
