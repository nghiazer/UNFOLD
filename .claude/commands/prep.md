---
description: "Normalise the mesh and assess complexity"
argument-hint: "<name> [--up z|y] [--weld-epsilon E] [--decimate N]"
allowed-tools: Bash(.venv/bin/python scripts/mesh_prep.py:*), Bash(.venv/Scripts/python.exe scripts/mesh_prep.py:*), Read, Agent
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. Hand off to agent `mesh-inspector` (Agent tool), passing the project name and the flags the user typed (`--up`, `--weld-epsilon`, `--decimate`, `--blender`).
2. The agent runs `scripts/mesh_prep.py <name> ...` and reads `work/mesh_report.json`.
3. Report: vertex/face counts, `watertight`, `complexity.level`, `needs_decimation`, holes/non-manifold edges with IDs, conclusion.
4. `ok: false` (e.g. `BLENDER_NOT_FOUND`, `NOT_PREPARED`): report the error code and stop.
5. Next step: `/unfold <name>` (or decimate if the agent concluded it is needed).
