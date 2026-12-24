---
description: "Lay pieces out on paper pages and draw a preview of each page"
argument-hint: "<name> [--paper A4|Letter] [--margin 10]"
allowed-tools: Bash(.venv/bin/python scripts/pack_layout.py:*), Bash(.venv/Scripts/python.exe scripts/pack_layout.py:*), Bash(.venv/bin/python scripts/render_preview.py:*), Bash(.venv/Scripts/python.exe scripts/render_preview.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. Pass only the flags the user typed. If the project was unfolded with `--seams parts`, pieces are set straight and matching pieces are kept together automatically (no extra flag); `/edit-layout` locks still win.
2. Run `scripts/pack_layout.py <name> [--paper ...] [--margin ...]`, then `scripts/render_preview.py <name>`.
3. Report from the JSON: page count, `fill_ratio` per page, warnings (`OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `LOCK_STALE`) with IDs. Open `work/page_NN.png` only if there are warnings or the user asks.
4. `NOT_UNFOLDED`: tell the user to run `/unfold <name>`. Changing paper/margin may re-run unfold; overrides are kept.
5. Next step: `/qa <name>`.
