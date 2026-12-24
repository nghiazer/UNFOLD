---
description: "Lock the page, rotate or move a piece on the sheet"
argument-hint: "<name> <island_id> [--page N] [--rotate DEG] [--move X Y]"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Bash(.venv/bin/python scripts/render_preview.py:*), Bash(.venv/Scripts/python.exe scripts/render_preview.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`, `<island_id>` (`I2`) and at least one of `--page`, `--rotate`, `--move`. Ask if missing. `--move X Y` is the absolute lower-left corner on the sheet (mm); do not choose X, Y yourself: if the user only says "move it right", ask for numbers or read the piece's `placements` from `layout.json` and ask again. `--unlock` removes the lock if the user wants.
2. Run `scripts/project.py island <name> <island_id> [flags]` (stores the lock and re-packs), then `scripts/render_preview.py <name>`.
3. Report the piece's new position (`page`, `x`, `y`, `rotation` from `layout.json`) and the warnings `OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `LOCK_STALE`. A locked piece is kept even with warnings, so say so clearly.
4. No layout yet (`NOT_UNFOLDED`/missing `layout.json`): tell the user to run `/pack <name>` first.
5. Look at `work/page_NN.png` of the page concerned only if there are warnings or the user wants it.
