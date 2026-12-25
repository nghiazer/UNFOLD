# Workflow

A reference for each UNFOLD command: what it does, what it produces, how to read the result, and how to handle common errors. The exact file formats and JSON fields are in [CONTRACT.md](CONTRACT.md).

## Contents

1. [Basic concepts](#1-basic-concepts)
2. [Commands](#2-commands)
3. [Refining: common strategies](#3-refining-common-strategies)
4. [What is kept and what is deleted](#4-what-is-kept-and-what-is-deleted)
5. [Common error codes and warnings](#5-common-error-codes-and-warnings)
6. [Quick lookup with `project.py show`](#6-quick-lookup-with-projectpy-show)
7. [Talking to Claude](#7-talking-to-claude)

## 1. Basic concepts

| Term | ID | Meaning |
|---|---|---|
| Edge | `E001` | An edge of the normalized triangle mesh. Appears only in previews, never printed |
| Piece (island) | `I1` | One connected part of the pattern, cut out as one sheet of paper. `I1` is the largest piece |
| Seam pair (pair) | `P001` | One cut edge, which appears in two places on the pattern; glue the two edges with the same ID together |
| Glue flap (flap) | per pair | A trapezoid strip of paper that takes glue. Each pair has exactly one flap, on one of the two sides |
| Mountain fold | | The crease points toward the person looking at the printed side. Dash-dot line, red in previews |
| Valley fold | | The crease sinks away. Evenly dashed line, blue in previews |
| Flat | | Fold angle smaller than `--fold-threshold`: not drawn |

Edge classes in `unfold.json`:

- `fold`: the two faces are adjacent on the paper, so this is a fold line;
- `seam`: cut, has a pair `P…` and a flap;
- `boundary`: a boundary edge of an open mesh, with only one face, no pair and no flap.

Reason an edge was cut (`cut_reason`): `tree` (cut naturally during unfolding), `overlap` (joining would overlap faces or leave no room for a flap), `page_size` (joining would exceed the paper size), `force_cut` (you asked for it), `non_manifold` (an edge with 3 or more faces), `uv_seam` / `material` (a UV seam or material boundary of the source model), `part` (border between two pieces, `--seams parts`), `dart` (short open cut inside a piece, `--seams parts`).

A pair ID is issued once per edge and never reused, so `P007` is still `P007` after many edits.

## 2. Commands

Every command has the form `/command <name> …`. If a required parameter is missing, Claude asks instead of guessing.

### `/new-model <name> <path_to_3d_file>`

Creates `projects/<name>/`, copies the 3D file (plus every `.mtl` it names and their textures for an OBJ) into `input/`, makes it read-only, and creates `state.json` with default settings.

- `PROJECT_EXISTS`: the name is taken. Pick another name or continue the existing project; nothing is deleted.
- `UNSUPPORTED_FORMAT`: only `.obj`, `.stl`, `.glb`, `.gltf`, `.ply`, `.off` are accepted.

### `/prep <name> [--up z|y] [--weld-epsilon E] [--decimate N] [--decimator builtin|blender] [--drop-uv | --bake]`

The `mesh-inspector` agent runs `mesh_prep.py`: reads the file, welds duplicate vertices, drops degenerate and duplicate faces, splits T-junctions, makes normals consistently point outward, and rotates to Z-up. It produces `work/normalized.obj`, `work/mesh_report.json`, `work/preview_3d.png` (4 views), and `work/uv_source.json` if the source file has UVs.

Reading the report:

| Field | Meaning |
|---|---|
| `watertight` | The mesh is closed. A mesh that is not closed can still be unfolded; boundary edges have no flaps |
| `non_manifold_edges` | Edges shared by 3+ faces; still unfoldable, but the mesh should be fixed |
| `bodies` | Number of separate bodies |
| `complexity.level` | `easy` ≤ 40 planar face groups, `medium` ≤ 200, `hard` ≤ 600, `too_many` |
| `needs_decimation` | Faces should be reduced before unfolding |

Flags:

- `--up y`: the OBJ/STL file uses Y as up. `--up z` with glTF: skip the default Y→Z rotation. The `UP_AXIS_SUSPECT` warning says the model seems to be lying down and prints the exact command to type; the script never rotates by itself.
- `--decimate N`: reduce to at most N faces. The built-in decimator (default) needs no extra software and keeps UVs and materials. It does not change the topology or move open borders, material boundaries or UV seams out of line, so it may stop above N (`DECIMATE_LIMITED`).
- `--bake`: with `--decimate`, reach N even where many small UV charts block it, and keep the painted detail of vertex colours: the old look is repainted onto the reduced mesh as one image (`work/baked.png`, warning `TEXTURE_BAKED`). It can take a minute or more with large textures. Afterwards `--seams uv` and `--seams material` are not available; `auto` and `parts` are.
- `--drop-uv`: with `--decimate`, throw away UVs and materials first so that they cannot limit the reduction. The texture can then no longer be printed.
- `--decimator blender`: use Blender instead, if you have it. It drops UVs and materials. Blender is found automatically; if yours is in an unusual place, set the environment variable `UNFOLD_BLENDER` to its path before you start Claude Code.
- `--weld-epsilon`: vertex weld threshold, relative to the bounding box diagonal (default `1e-5`).

`/prep` only runs when you call it. If you rerun it with different flags after editing, the mesh changes and `/unfold` reports `MESH_CHANGED` (see section 4).

### `/unfold <name> [--height MM] [--flap-width MM] [--fold-threshold DEG] [--seams auto|uv|material|parts] [--reset]`

Unfolds the mesh into 2D pieces measured in mm, chooses the cut lines, places the glue flaps, and determines mountain/valley folds. Produces `work/unfold.json` and `work/unfold_preview.png`.

| Flag | Default | Meaning |
|---|---|---|
| `--height` | 150 | Model height along the Z axis, mm. Sets the scale |
| `--flap-width` | 5 | Flap width, mm |
| `--fold-threshold` | 3 | Fold angles (degrees) below this are treated as flat and not drawn |
| `--seams` | `auto` | `uv` cuts along UV seams and material boundaries, `material` along material boundaries only, `parts` into whole, recognisable pieces |
| `--reset` | | Delete all manual edits, keep the settings |

Flags are saved in `state.json`. Rerunning `/unfold` without `--reset` **keeps** your edits.

Reading the result: `islands` (number of pieces), `seam_pairs` (number of glue pairs), `folds` (number of mountain/valley/flat folds), `max_edge_error_mm` (must be approximately 0), `overlap_cuts` (number of edges that had to be cut because of overlap), and the warnings.

**Whole parts (`--seams parts`).** Choose it when you want many whole, recognisable pieces like a hand-made pattern, with no long slits and with artwork staying in one piece. It gives more pieces and pages than `auto`, which remains the default and suits you if you want the fewest pieces. A larger `--height` helps: big whole pieces need room, and small flaps get easier.

- It works with and without UVs; with UVs, pieces stay inside the UV seams and material boundaries. A stale or invalid `uv_source.json` gives `NO_UV`: run `/prep` again.
- The result adds `parts`: `planned` (pieces planned), `darts` (short open cuts inside pieces), `uv` (whether UVs were used). `/model-status` shows it too.
- `/edit-seam … join` can still join two parts by hand; `auto` restores the planned part.

### `/edit-seam <name> <cut|join|auto> <edge_id>`

- `cut`: force this edge to be cut (separates two faces, creates a new seam pair).
- `join`: force it to be joined (the two faces are adjacent on the paper, one seam pair fewer).
- `auto`: remove the request and return to the automatic choice.

Accepts both an edge ID `E012` and a pair ID `P003`. Only the pieces involved are recomputed; other pieces keep their coordinates. `auto` restores exactly the previous result.

Rejected (the project stays unchanged):

| Code | Meaning |
|---|---|
| `JOIN_OVERLAP` | Joining would make faces overlap on the paper |
| `JOIN_CYCLE` | Joining would close a loop that cannot lie flat |
| `JOIN_TOO_LARGE` | The joined piece would not fit the paper size |
| `JOIN_INVALID` | A boundary or non-manifold edge, cannot be joined |

### `/edit-flap <name> <flip|hide|show> <pair_id>`

- `flip`: move the flap to the other side of the pair.
- `hide`: remove the flap (glue edge to edge, or handle it another way).
- `show`: bring back a hidden flap.

Flaps are placed automatically so they do not cover faces or other flaps: the other side is tried, then shrinking (down to 2 mm), then angling the two side edges (down to 1 mm). On a short edge (≤ 10 mm) with no room on either side, the flap is **hidden automatically** with the warning `FLAP_AUTO_HIDDEN`; `show` brings it back but it will usually overlap (`FLAP_OVERLAP`).

### `/pack <name> [--paper A4|Letter] [--margin MM]`

Packs pieces onto pages by their true shape (a small piece may sit in a concave part of a large one), using the fewest pages first and then the most compact layout. Produces `work/layout.json` and `work/page_NN.png`.

- After `/unfold --seams parts`, pieces are set straight and matching pieces are kept together, automatically; no extra flag. `/edit-layout` locks still win.
- The default margin is 10 mm. A 12 mm strip at the bottom of the page is reserved for the 50 mm ruler, the page label and (on page 1) the legend; automatically placed pieces are never put there.
- Minimum gap between two pieces: `padding_mm` (default 4 mm).
- Changing the paper size or margin may rerun `/unfold`; edits are still kept.
- `fill_ratio` for each page shows how full the page is.

### `/edit-layout <name> <island_id> [--page N] [--rotate DEG] [--move X Y] [--unlock]`

Locks a piece: puts it on page N, rotates it to an absolute DEG degrees, and moves its bottom-left corner to (X, Y) mm on the sheet (origin at the bottom-left of the page). `--unlock` returns the piece to automatic packing. The other pieces are repacked around it.

A locked piece is always respected, even when it causes an `OUT_OF_MARGIN`, `ISLAND_OVERLAP` or `ON_FURNITURE` warning; Claude will say so. The lock is tied to the piece's set of faces: if editing the cut lines changes the piece's shape, the lock becomes `LOCK_STALE` (still stored but ignored).

### `/edit-artwork <name> <on|off> [--dpi N] [--bleed MM]`

Prints the model's own texture or colours on the pieces. Off by default.

- A picture needs a model with UVs and its image file; without them a material prints as its flat colour. Vertex colours are printed too. A model with none of these gives `NO_UV`.
- `--dpi` (72 to 600, default 300): image resolution in the PDF/SVG.
- `--bleed` (0 to 2 mm, default 1): how far the colours run past cut lines, at most half the gap between pieces. The rest of each glue flap stays blank.
- The page previews are redrawn if the pages are already packed. Run `/export-pattern` again: a PDF exported earlier does not change by itself.

### `/qa <name>`

The `print-qa` agent does two things:

1. `project.py qa`: a machine check over the JSON files, independent of the numbers the scripts report themselves: triangle areas and orientation, edge lengths against the mesh × scale, overlap within a piece, overlapping flaps, page overflow, overlapping pieces, narrow corners (< 10°), short edges (< 3 mm), tiny flaps, pairs missing a label, pieces too thin to fold or label. A suggested fix worded as conditional ("if…") has not been tried and may not work.
2. Looks at each `work/page_NN.png` to catch problems by eye, then confirms them with numbers.

Result: a list of `severity | page | ID | problem | fix command`, with a last line of `PASS` or `FAIL`. Claude only applies a fix command when you agree.

### `/export-pattern <name>`

Exports `output/pattern.pdf`, `output/pattern.svg` and `output/pattern_pNN.svg`, then the `assembly-guide` agent writes `output/assembly_guide.md`. The preview and the printout share the same drawing code, so they cannot drift apart. A layout older than the unfold data gives `LAYOUT_STALE`: run `/pack` again.

### `/model-status <name>`

It also shows whether artwork is on.

The stage reached (`new`, `prepared`, `unfolded`, `packed`, `exported`), the number of pages/pieces/pairs, the number of edits, remaining warnings, stale files, and `next_step`: the command to run next. Use it any time you come back to a project.

## 3. Refining: common strategies

| Situation | What to do |
|---|---|
| Too many small pieces | Ask Claude to use the `unfolder-optimizer` agent ("reduce the number of pieces for project X"): it tries joining edges one at a time, keeps good changes, reverts bad ones, up to 15 steps |
| Pieces are long, winding or hard to recognise | `/unfold <name> --seams parts` (more pieces and pages); a larger `--height` helps |
| A cut line runs across a visible area (face, chest…) | `/edit-seam <name> join <E…>` there, then `cut` a less visible edge (back, bottom) |
| A flap covers a face | `/edit-flap <name> flip <P…>`; if it still overlaps, change the cut line with `/edit-seam` |
| A flap is too small to glue | Increase `--height` or `--flap-width` in `/unfold`; or join that edge if possible |
| A pair missing its label `PAIR_UNLABELED` | Increase `--height`, or `/edit-seam … join` for an edge that is too short |
| A piece does not fit the page (`FACE_TOO_LARGE`) | Reduce `--height` according to `max_height_mm` in the message; if the message mentions the axis, run `/prep <name> --up y` or `--up z` |
| Want fewer pages for the same pieces | Try a smaller `--margin`, or Letter paper; lock pieces with `/edit-layout` |
| Want to start over | `/unfold <name> --reset` (see section 4) |

Tip: make one change at a time, look at the result, then make the next. Every change is reversible (`auto`, `flip` again, `show`, `--unlock`).

## 4. What is kept and what is deleted

`state.json` stores your **intent**; `work/` and `output/` are products that can be regenerated.

| In `state.json` | Meaning |
|---|---|
| `settings` | Height, flap width, fold threshold, paper size, margin, piece spacing |
| `overrides.edges` | Edges forced to be cut (`force_cut`) or joined (`force_join`) |
| `overrides.flaps` | Flaps that were flipped/hidden/shown, by edge ID |
| `overrides.islands` | Pieces locked to a page, rotation angle, position |
| `pair_registry` | Edge → pair ID table, so `P…` IDs stay stable |

- A failing command does **not** change `state.json` (it stays byte-for-byte the same).
- `--reset` deletes `overrides` and `pair_registry` (`P…` IDs are issued again) and keeps `settings`. Claude must say clearly what will be lost and wait for your agreement before adding `--reset` on its own.
- `MESH_CHANGED`: the mesh changed (you reran `/prep` with other flags) while edits exist. Edits are tied to edges of the old mesh and cannot be applied; you need `/unfold <name> --reset`.
- Never edit `state.json` or files in `work/` by hand. Deleting `work/` is safe: rerun the steps to regenerate it.

## 5. Common error codes and warnings

An error (`"ok": false`) stops the command and changes nothing. A warning lets you continue but deserves a look.

| Code | Where | What to do |
|---|---|---|
| `PROJECT_NOT_FOUND` | every command | Check the name, or `/new-model` |
| `NOT_PREPARED` | unfold, qa | `/prep <name>` |
| `NOT_UNFOLDED` | pack, qa | `/unfold <name>` |
| `LAYOUT_STALE` | export | `/pack <name>` |
| `MESH_CHANGED` | unfold, export | `/unfold <name> --reset` (edits are lost) |
| `FACE_TOO_LARGE` | unfold | Reduce `--height`, or fix the axis in `/prep` |
| `FLAT_MODEL` | unfold | The model has no height along Z; try `/prep <name> --up y` |
| `BLENDER_NOT_FOUND`, `BLENDER_FAILED` | prep with the Blender decimator | Leave out `--decimator blender` to use the built-in one, or set `UNFOLD_BLENDER` to the path of Blender |
| `BAD_DECIMATE` | prep | Check the number and the decimation flags |
| `NO_UV` | unfold `--seams uv\|material\|parts`, edit-artwork, export | The model has no usable UVs (for artwork: nor any colours; after `--bake` there are no UV seams to cut along): rerun `/prep`, or use `--seams auto` / turn artwork off. With `--seams parts` it only means stale or invalid UV data: rerun `/prep` |
| `BAD_SETTING` | edit-artwork | Use a value within the range in the message |
| `DECIMATE_LIMITED` (warning) | prep | Stopped above the target; the message says when `--bake` (keeps the picture) or `--drop-uv` (loses it) would go further |
| `DECIMATE_INTERSECTS` (warning) | prep | After the reduction more faces cut through each other than before; look at `work/preview_3d.png` and try a higher `--decimate` target |
| `COLORS_COARSE` (warning) | prep | The reduced mesh keeps vertex colours only at its corners, so detail in between is lost; add `--bake` to keep it |
| `TEXTURE_BAKED` (warning) | prep | The picture was repainted onto the reduced mesh; unfold with `--seams auto` or `parts` |
| `UV_RELEASED` (warning) | prep | UVs of untextured materials were given up; they keep their flat colour |
| `UV_DROPPED` (warning) | prep | UVs and materials are gone (Blender or `--drop-uv`) |
| `UV_SET_MISSING` (warning) | prep | The glTF file lacks the UVs its texture needs; those faces print blank. Export the model again with its UVs |
| `TEXTURE_MISSING` (warning) | prep, edit-artwork, preview, export | The image is missing, unreadable or over 400 megapixels, so the flat colour is printed. Fix it in the source model and create the project again |
| `JOIN_*` | edit-seam | See the table under `/edit-seam`; pick another edge |
| `ID_NOT_FOUND`, `UNKNOWN_ID` | show, edit-* | The ID does not exist; check the preview again |
| `UP_AXIS_SUSPECT` (warning) | prep | Type the exact command in the message if the model is lying down |
| `OPEN_MESH`, `NON_MANIFOLD` (warning) | prep | You can continue; fix the mesh if you want it closed |
| `FLAP_OVERLAP` (warning) | unfold | `/edit-flap … flip`, or change the cut line |
| `FLAP_AUTO_HIDDEN` (warning) | unfold | Glue edge to edge, or `/edit-flap … show` |
| `SLIT` (warning) | unfold | A cut edge lies inside a piece; the flap is hidden |
| `LOCK_STALE` (warning) | pack | The piece changed shape; lock it again with `/edit-layout` |
| `OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `ON_FURNITURE` (warning) | pack | Caused by a locked piece; move it or `--unlock` |
| `LABEL_OMITTED` (warning) | preview, export | The label is too small to print; increase `--height` |
| `ISLAND_TOO_THIN` (QA error) | qa | Follow the suggestion: a larger `--height`, or thicken/remove that part in the source model |
| `PAIR_UNLABELED`, `ISLAND_UNLABELED` (QA error) | qa | Increase `--height` or join the short edge |

Full list: [CONTRACT.md](CONTRACT.md), sections 5 to 9.

## 6. Quick lookup with `project.py show`

A read-only command that returns compact records without coordinates. Claude uses it instead of reading JSON files itself; you can also call it directly:

```bash
.venv/bin/python scripts/project.py show <name> E012        # one edge: kind, fold, angle, length, pair, cut reason
.venv/bin/python scripts/project.py show <name> P003 I2     # several IDs at once
.venv/bin/python scripts/project.py show <name> pairs       # every seam pair
.venv/bin/python scripts/project.py show <name> islands     # every piece: area, size, neighbors, position on the page
.venv/bin/python scripts/project.py show <name> folds       # only the visible fold lines
```

Lists are cut off at 200 entries; add `--all`, or `--offset N --limit N`. For an overview: `project.py status <name>`.

## 7. Talking to Claude

You do not have to type slash commands. You can say:

- "Create a new project called robot from ~/Downloads/robot.glb and prepare it right away."
- "Unfold again with a height of 200 mm."
- "Piece I4 is too small, can you join it to the piece next to it?"
- "The flap of P012 covers a face, please fix it."
- "Put I2 on page 3."
- "Do a final check and then export the PDF."

Claude turns this into the matching command and names the specific IDs and the command it ran. Claude does not compute coordinates or lengths itself: if you say "move I3 a bit to the right", Claude will ask for a number (mm), or look up the current position and then propose one.
