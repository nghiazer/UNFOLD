---
name: unfold-engine
description: Unfolds a normalised mesh into 2D pieces in mm with scripts/unfold.py; explains unfold.json, fold/seam/boundary edges, seam pairs, glue flaps, overrides and the JOIN_* error codes. Use on /unfold, /edit-seam, /edit-flap.
---

# unfold-engine

Command: `.venv/bin/python scripts/unfold.py <name> [--height MM] [--flap-width MM] [--fold-threshold DEG] [--paper A4|Letter] [--margin MM] [--seams auto|uv|material|parts] [--reset]`
Flags are saved to `settings` in `state.json`. Defaults: height 150, flap 5, fold-threshold 3, seams auto.

Cut source (`--seams`, stored as `settings.seam_source`; contract sections 6a, 6b):
- `auto` (default): automatic cuts (fewest pieces, possibly long and winding).
- `uv`: cut along the source model's UV seams and material boundaries, like a hand papercraft maker: tidy, recognisable pieces, but usually more of them. UV charts that are too small (< 3 faces or < 150 mm²) are merged into a neighbour (preferring across a UV seam, long and flat edge; keeping material boundaries when possible). A UV chart can still be cut further if it self-overlaps or exceeds the paper size.
- `material`: cut only along material boundaries. With a single material the warning `NO_SOURCE_SEAMS` is raised and the result equals `auto`.
- `parts`: whole, recognisable pieces like a hand-made pattern, closed along their borders, without long slits; artwork stays in one piece; more pieces and pages than `auto`. Choose it over `auto` when that matters more than a low piece count. A larger `--height` helps: big whole pieces need room and small flaps get easier. Works with and without UVs (with UVs, pieces stay inside the UV seams and material boundaries); a stale or invalid `uv_source.json` gives `NO_UV`: run `/prep` again. Stdout has `parts` {planned, darts, uv} (`project.py status` too). `join` can still join two parts by hand; `auto` restores the planned part.
- `uv` and `material` need `work/uv_source.json` (source file has UVs; the built-in decimator keeps them, Blender, `--drop-uv` and `--bake` do not); otherwise error `NO_UV`, state unchanged: use `--seams auto`.
- Stdout has `seam_source`; when UVs or materials are used also `charts` (`source` = UV chart count, `merged` = after merging small ones, `released_seams`), `source_cuts`.

Output `work/unfold.json` (full structure: `docs/CONTRACT.md` section 6; look things up via `project.py show <name> <ID…|pairs|islands|folds>`, do not read the file directly):
- `islands[]`: `id` (`I1` largest), `faces`, `area_mm2`, `bbox`, `outline`, `triangles` (do not read).
- `edges[]`: `kind` = `fold` (joined in 2D) | `seam` (cut, has a pair) | `boundary` (cut, no pair); `fold` = mountain|valley|flat; `visible`; `angle_deg`; `cut_reason` = tree|overlap|page_size|force_cut|non_manifold|uv_seam|material|part|dart (`part` = border between two pieces, `dart` = short open cut inside a piece).
- `pairs[]`: `id` (`P001`, never reused), `edge`, `fold`, `sides[]` (two sides), `flap` (exactly one: `island`, `hidden`, `flipped`, `overlaps`).
- `stats`: `islands`, `seam_pairs`, `folds`, `max_edge_error_mm`, `cut_length_mm`, `overlap_cuts`, `strategy`.

Overrides in `state.json` (change only via `project.py`): `edges` (`force_cut`/`force_join`), `flaps` (`flip_side`, `hidden`, keyed by edge ID), `islands` (position locks keyed by face set).

User changes:
- `project.py seam <name> cut|join|auto <edge_id>` (pair IDs accepted too). `join` is rejected with `JOIN_OVERLAP` (details: edge, overlapping face pairs), `JOIN_CYCLE`, `JOIN_TOO_LARGE`, `JOIN_INVALID`; on error the state is intact.
- `project.py flap <name> flip|hide|show <pair_id>`.
- Other errors: `NO_UV` (no UV/material data for `--seams uv|material`: use `--seams auto`; with `--seams parts`, stale or invalid `uv_source.json`: run `/prep` again), `NOT_PREPARED` (run `/prep`), `FACE_TOO_LARGE` (details `max_height_mm`: reduce `--height`), `MESH_CHANGED` (needs `--reset`).
- Common warnings: `FLAP_OVERLAP`, `FLAP_AUTO_HIDDEN` (short edge ≤ 10 mm with no room for a glue flap on either side: unfold hides it automatically, `flap.auto_hidden: true`; glue the edges edge-to-edge, or `/edit-flap <name> show <pair>` if you still want the flap), `LOCK_STALE`.

After `seam`/`flap`, if `layout.json` exists, pack and preview re-run automatically. Check the result in `work/unfold_preview.png` (150 dpi, with edge/pair/piece IDs).
