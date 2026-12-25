---
description: "Normalise the mesh and assess complexity"
argument-hint: "<name> [--up z|y] [--weld-epsilon E] [--decimate N] [--decimator builtin|blender] [--drop-uv|--bake]"
allowed-tools: Bash(.venv/bin/python scripts/mesh_prep.py:*), Bash(.venv/Scripts/python.exe scripts/mesh_prep.py:*), Read, Agent
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. Hand off to agent `mesh-inspector` (Agent tool), passing the project name and the flags the user typed (`--up`, `--weld-epsilon`, `--decimate`, `--decimator`, `--blender`, `--drop-uv`, `--bake`). `--decimate N` uses the built-in decimator, which needs no other software and keeps UVs and materials. Never add `--drop-uv` or `--decimator blender` yourself: both remove UVs and materials.
2. The agent runs `scripts/mesh_prep.py <name> ...` and reads `work/mesh_report.json`.
3. Report: vertex/face counts, `watertight`, `complexity.level`, `needs_decimation`, holes/non-manifold edges with IDs, `UV_DROPPED`/`UV_RELEASED`/`UV_SET_MISSING`/`TEXTURE_MISSING`/`COLORS_COARSE`/`TEXTURE_BAKED`/`DECIMATE_LIMITED`/`DECIMATE_INTERSECTS` messages (with the command they suggest), conclusion.
4. `ok: false` (e.g. `BAD_DECIMATE`; `BLENDER_NOT_FOUND` only with the Blender decimator): report the error code and stop.
5. Next step: `/unfold <name>` (or decimate if the agent concluded it is needed).
