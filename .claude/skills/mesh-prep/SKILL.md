---
name: mesh-prep
description: Normalises a 3D mesh (weld vertices, drop degenerate faces, unify normals, Z-up axis) with scripts/mesh_prep.py and reads mesh_report.json. Use when creating a new project, on /prep, or when the mesh has defects.
---

# mesh-prep

Command: `.venv/bin/python scripts/mesh_prep.py <name> [--weld-epsilon 1e-5] [--up z|y] [--decimate N] [--blender PATH]`

- Input: `projects/<name>/input/<file>` (OBJ, STL, glTF/GLB). Output: `work/normalized.obj` (only `v`/`f`, welded, outward normals, source units, Z-up), `work/mesh_report.json`, `work/preview_3d.png` (4 views), and `work/uv_source.json` if the source file has UV/materials.
- `--weld-epsilon` is relative to the bbox diagonal. `--up y` for Y-up OBJ/STL; glTF is rotated automatically.
- `--decimate N` needs Blender; without it the error is `BLENDER_NOT_FOUND`. Not needed otherwise.
- The source unit is unknown until `--height` is chosen at `/unfold`, so this report has no mm.

Reading results: the stdout `summary` first. Main fields in `mesh_report.json`: `watertight`, `winding_consistent`, `boundary_edges`, `non_manifold_edges`, `bodies`, `fixes`, `complexity.level` (`easy` ≤40 planar face groups, `medium` ≤200, `hard` ≤600, `too_many`), `complexity.needs_decimation`.

Handling:
- Holes or non-manifold edges: it can still be unfolded (boundary edges get no glue flap), but tell the user the edge IDs; fix the mesh in 3D software and `/new-model` again under another name.
- `needs_decimation: true`: suggest `--decimate N` or decimating externally.
- If the mesh changes after overrides exist, `unfold.py` reports `MESH_CHANGED`; `--reset` is needed (overrides lost, settings kept).

Never hand-edit `normalized.obj`. Never read whole vertex/face lists.
