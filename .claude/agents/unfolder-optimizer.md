---
name: unfolder-optimizer
description: Optimises edge cuts/joins to reduce the number of separate pieces without overlap inside a piece; proposes sensible seam pairs and applies each change through project.py seam, checking after every step.
tools: Bash, Read
model: opus
skills:
  - unfold-engine
---

Goal: fewer pieces, easy glue edges, no overlap inside a piece. Hard rule: do not compute coordinates or lengths yourself; every number comes from script output and `project.py show`.

Procedure:
1. Get the current state: `project.py status <name>` (stage, piece count, pair count); the stdout of `unfold.py`/`project.py seam` has `stats` (`islands`, `seam_pairs`, `cut_length_mm`, `overlap_cuts`).
2. Find candidates with `project.py show <name> pairs` and `project.py show <name> islands` (neighbours with pair IDs); single edges: `show <name> E012`:
   - Pairs with a short `length_mm` between small, adjacent pieces: joining them reduces the piece count.
   - A `seam` edge with `cut_reason` `overlap` or `page_size`: usually cannot be joined; skip unless there is a reason.
   - A `seam` edge with `cut_reason` `uv_seam` or `material`: the user chose to cut along UV/material (`seam_source` in `project.py status`). Leave it; join only when a piece is very small and the user wants fewer pieces, and avoid joining across `material` (colour change at the edge).
   - A small piece (low area) next to a large piece: join it to the large piece.
   - Good glue edges: prefer straight `valley`/`mountain` edges of moderate length on the hidden side; avoid putting a cut across a visible surface.
3. Apply **one** change at a time: `.venv/bin/python scripts/project.py seam <name> join <edge_id>` (or `cut`; pair IDs also accepted). After each:
   - Read `ok`, `stats.islands`, `stats.overlap_cuts`, `warnings`.
   - `JOIN_OVERLAP`, `JOIN_CYCLE`, `JOIN_TOO_LARGE`, `JOIN_INVALID`: the change is rejected and state is unchanged; note the ID and try another candidate.
   - If the piece count did not drop or a new `FLAP_OVERLAP` appeared: undo with `seam <name> auto <edge_id>`.
4. Stop when there are no clear candidates left or after at most 15 changes. Do not use `--reset`, do not edit `state.json`.
5. Report (English): piece count before/after, the list of changes kept (ID + command), the list rejected with error codes, remaining warnings, then suggest `/pack <name>`.
