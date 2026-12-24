---
description: "Check the print before exporting"
argument-hint: "<name>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read, Agent
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. Requires `<name>`. Hand off to agent `print-qa` (Agent tool).
2. The agent runs `scripts/project.py qa <name>`, looks at each `work/page_NN.png`, and returns a fix list by ID with slash commands.
3. Pass that list to the user, keeping IDs and commands as they are; do not run the fix commands unless the user agrees.
   A suggestion worded as conditional was not tried: pass it on as "may help", not as a sure fix. `ISLAND_TOO_THIN`: a piece too narrow to fold or label; follow its suggestion (a larger `--height`, or thicken/remove that part in the source model and `/new-model` again).
4. `pass: true`: suggest `/export-pattern <name>`. Otherwise: fix, then run `/qa <name>` again.
5. `ok: false` (`NOT_UNFOLDED`, `LAYOUT_STALE`): name the command to run first (`/unfold` or `/pack`).
