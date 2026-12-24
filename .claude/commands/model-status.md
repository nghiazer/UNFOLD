---
description: "Summarise project status: warnings, page count, piece count, next step"
argument-hint: "<name>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. Run `scripts/project.py status <name>`.
2. Report briefly (under 10 lines): stage reached, page count, piece (island) count, seam pair count, override count, `artwork` (`texture` or `none`), remaining warnings (code and ID), stale files, and `next_step` exactly as the script returns it.
3. Do not open PNGs or read more files unless the user asks for detail.
