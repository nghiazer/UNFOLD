---
description: "Create a new project from a 3D file"
argument-hint: "<name> <path_3d>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Both arguments are required: name (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`) and the path to the 3D file. Ask if missing.
2. Run: `scripts/project.py new <name> <path_3d>`.
3. Error `PROJECT_EXISTS`: ask the user whether to use another name or keep working on the existing project; delete nothing.
4. On `ok`: report the file copied into `input/` (read-only) and the next step `/prep <name>`.
