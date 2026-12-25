---
description: "Export PDF/SVG and write the assembly guide"
argument-hint: "<name>"
allowed-tools: Bash(.venv/bin/python scripts/export_print.py:*), Bash(.venv/Scripts/python.exe scripts/export_print.py:*), Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read, Agent
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. `/qa` should have passed; if it was not run, say so and ask whether to continue.
2. Run `scripts/export_print.py <name>`. `LAYOUT_STALE`: tell the user to run `/pack <name>` and retry. `NO_UV` (artwork is on but there are no usable UVs or colours): `/prep <name>` again, or `/edit-artwork <name> off`.
3. On `ok`: hand off to agent `assembly-guide` to write `output/assembly_guide.md`.
4. Report the files in `files` (`output/pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`, `assembly_guide.md`), the page count, warnings (`LABEL_OMITTED`, `TEXTURE_MISSING` if any), and `summary.artwork` (dpi, bleed) when artwork is on. Artwork is switched with `/edit-artwork`; this command must be run again after switching it.
5. Remind: print at 100%, turn off scale-to-fit, measure the 50 mm ruler on every page. With artwork, print in colour.
