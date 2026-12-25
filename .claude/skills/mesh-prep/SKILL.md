---
name: mesh-prep
description: Normalises a 3D mesh (weld vertices, drop degenerate faces, unify normals, Z-up axis) with scripts/mesh_prep.py and reads mesh_report.json. Use when creating a new project, on /prep, or when the mesh has defects.
---

# mesh-prep

Command: `.venv/bin/python scripts/mesh_prep.py <name> [--weld-epsilon 1e-5] [--up z|y] [--decimate N] [--decimator builtin|blender] [--drop-uv | --bake]`

- Input: `projects/<name>/input/<file>` (OBJ, STL, glTF/GLB). Output: `work/normalized.obj` (only `v`/`f`, welded, outward normals, source units, Z-up), `work/mesh_report.json`, `work/preview_3d.png` (4 views), and `work/uv_source.json` if the source file has UV/materials.
- `--weld-epsilon` is relative to the bbox diagonal. `--up y` for Y-up OBJ/STL; glTF is rotated automatically.
- `--decimate N`: reduce to at most N faces. Default `--decimator builtin` (no other software; keeps UVs, materials, borders and topology). `--decimator blender` drops UVs and materials (`UV_DROPPED`); only it can give `BLENDER_NOT_FOUND`/`BLENDER_FAILED`. Blender is found automatically or through the env var `UNFOLD_BLENDER`, which the user sets; there is no flag for its path.
- `--drop-uv` (built-in only, with `--decimate`): discard UVs and materials first so they cannot limit the reduction. Never add it unasked.
- `--bake` (built-in only, with `--decimate`, not with `--drop-uv`): when UVs block the target, or the model has vertex colours, repaint the old look onto the reduced mesh (`work/baked.png`, `TEXTURE_BAKED`, `decimation.baked`). Then `--seams uv|material` give `NO_UV`; `auto` and `parts` work. Slow with large textures (a minute or more). Suggest it before `--drop-uv`.
- `UV_SET_MISSING` (glTF): a material's texture uses a UV set the file does not contain; those faces have no UVs and print blank.
- Decimation warnings: `DECIMATE_SKIPPED` (already at or below N); `DECIMATE_LIMITED` (stopped above N; the message suggests `--bake` and `--drop-uv` when they would help); `UV_RELEASED` (UVs of materials without an image given up to reach N); `COLORS_COARSE` (vertex colours are kept only at the corners of the reduced mesh; suggest `--bake`).
- `DECIMATE_INTERSECTS`: the reduction made faces cut through each other that did not before, and could not avoid it within the target (`decimation.intersections_before/after`). Look at `preview_3d.png`; suggest a higher `--decimate` target.
- The source unit is unknown until `--height` is chosen at `/unfold`, so this report has no mm.

Reading results: the stdout `summary` first. Main fields in `mesh_report.json`: `watertight`, `winding_consistent`, `boundary_edges`, `non_manifold_edges`, `bodies`, `fixes`, `complexity.level` (`easy` ≤40 planar face groups, `medium` ≤200, `hard` ≤600, `too_many`), `complexity.needs_decimation`.

Handling:
- Holes or non-manifold edges: it can still be unfolded (boundary edges get no glue flap), but tell the user the edge IDs; fix the mesh in 3D software and `/new-model` again under another name.
- `needs_decimation: true`: suggest `--decimate N` or decimating externally.
- If the mesh changes after overrides exist, `unfold.py` reports `MESH_CHANGED`; `--reset` is needed (overrides lost, settings kept).

Never hand-edit `normalized.obj`. Never read whole vertex/face lists.
