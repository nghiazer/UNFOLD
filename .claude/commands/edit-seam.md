---
description: "Cut, join or return an edge to automatic"
argument-hint: "<name> <cut|join|auto> <edge_id>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. All three arguments are required: name, action `cut|join|auto`, edge ID (`E012`; pair ID `P003` also works). Ask if missing or the action is wrong.
2. Run `scripts/project.py seam <name> <cut|join|auto> <edge_id>`. `auto` removes the override on that edge.
3. On `ok`: report `stats.islands` before/after (get the earlier value with `project.py status` if needed), and new warnings (especially `FLAP_OVERLAP`). If a layout exists, pack and preview were re-run automatically; suggest looking at `work/unfold_preview.png` or `/qa <name>`.
4. On `ok: false`, **report immediately**; state is unchanged:
   - `JOIN_OVERLAP`: joining would make faces overlap in 2D; give the edge and the face pairs from `details`, and say it cannot be joined.
   - `JOIN_CYCLE`: joining creates a loop that cannot be flattened.
   - `JOIN_TOO_LARGE`: the piece would exceed the paper size.
   - `JOIN_INVALID`: boundary or non-manifold edge.
   Suggest another edge or leave it; do not retry the same command.
