---
description: "Unfold the model into 2D pieces (mm) and draw a preview"
argument-hint: "<name> [--height 150] [--flap-width 5] [--fold-threshold 3] [--seams auto|uv|material] [--reset]"
allowed-tools: Bash(.venv/bin/python scripts/unfold.py:*), Bash(.venv/Scripts/python.exe scripts/unfold.py:*), Bash(.venv/bin/python scripts/render_preview.py:*), Bash(.venv/Scripts/python.exe scripts/render_preview.py:*), Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. Pass only the flags the user typed; flags are saved to `settings` (including `--seams`: later runs keep that cut source). `--seams uv` cuts along UV seams + material boundaries (tidy pieces like hand-made papercraft, usually more pieces); `--seams material` follows materials only; `--seams auto` returns to automatic.
2. By default overrides (cut/join, glue flaps, position locks) are **kept**. They are cleared only with `--reset`.
3. If `$ARGUMENTS` has `--reset` typed by the user, run it. If you intend to add `--reset` yourself (e.g. because of `MESH_CHANGED`) you must say **before running** what will be lost: all edge overrides (`force_cut`/`force_join`), flipped/hidden glue flaps, locked piece positions, and `pair_registry` (`P…` IDs are reissued); `settings` are kept. Wait for the user to agree. Counts are available from `scripts/project.py status <name>`.
4. Run `scripts/unfold.py <name> [flags]`, then `scripts/render_preview.py <name>`.
5. Report from the JSON: `stats.islands`, `seam_pairs`, `folds`, `max_edge_error_mm`, `overlap_cuts`, warnings (with IDs). With `--seams uv|material` also report `seam_source`, `charts.source` → `charts.merged` (UV charts before/after merging small ones) and `source_cuts`. Open `work/unfold_preview.png` only when a visual check is needed or the user wants to see it.
6. Errors: `NO_UV`: the model has no UV/material data (or Blender or `--drop-uv` decimation dropped it), suggest `/unfold <name> --seams auto`; `NOT_PREPARED`: `/prep <name>`; `FACE_TOO_LARGE`: give `details.max_height_mm` and suggest a smaller `--height`; `MESH_CHANGED`: explain that `--reset` is needed (apply step 3).
7. Next step: refine with `/edit-seam`, `/edit-flap`, or `/pack <name>`.
