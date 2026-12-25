---
description: "Print the model's texture on the pattern, or go back to line work only"
argument-hint: "<name> <on|off> [--dpi N] [--bleed MM]"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. `<name>` and `on|off` are required. Ask if either is missing. Pass `--dpi` (72 to 600, default 300) and `--bleed` (mm, 0 to 2, default 1) only if the user typed them; both are remembered, also after `off`.
2. Run `scripts/project.py artwork <name> <on|off> [--dpi N] [--bleed MM]`. It saves the setting and, if the layout is up to date, redraws `work/page_NN.png`. Unfolding, layout and manual edits are not touched.
3. On `ok`: report `artwork`, `artwork_dpi`, `artwork_bleed_mm` and the warnings. `previewed: false` means no page was redrawn: run `/pack <name>` to see it. `TEXTURE_MISSING`: name the material and image; it prints in its flat colour until the image is there.
4. Errors: `NO_UV`: the model has nothing usable to print, neither UVs nor colours (`details.reason`: `missing`, `stale` or `invalid`); `stale`/`invalid`: `/prep <name>` again; `missing`: the source has no UVs or colours, or Blender or `--drop-uv` decimation dropped them. `BAD_SETTING`: report the message (the bleed may not exceed half the gap between pieces).
5. Next step: look at the pages (`/qa <name>`), then run `/export-pattern <name>` again: an earlier PDF/SVG does not change by itself.
