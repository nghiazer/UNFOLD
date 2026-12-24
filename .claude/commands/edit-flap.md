---
description: "Flip side, hide or show the glue flap of a seam pair"
argument-hint: "<name> <flip|hide|show> <pair_id>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Conventions: call Python as `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) from the repo root. Do not compute numbers yourself; do not edit `state.json` or `work/`. User arguments: $ARGUMENTS. If a required argument is missing, ask; do not guess. If stdout has `"ok": false`: report `error.code` and `error.message`, give the fix per `docs/CONTRACT.md`, and stop.

1. All three arguments are required: name, `flip|hide|show`, pair ID (`P003`). Ask if any is missing.
2. Run `scripts/project.py flap <name> <flip|hide|show> <pair_id>`.
3. On `ok`: run `scripts/project.py show <name> <pair_id>` and report `flap.island`, `flap.flipped`, `flap.hidden`, `flap.overlaps`, and any remaining `FLAP_OVERLAP` warning. Remind the user: each pair must keep exactly one glue flap; after `hide` the other side does not get a flap, so the user must know that edge is joined another way.
4. If `flip` still leaves `overlaps`, suggest `hide` or changing the cut with `/edit-seam`.
   A pair with `flap.auto_hidden: true` (warning `FLAP_AUTO_HIDDEN`) was hidden by unfold because there is no room on either side; `show` or `flip` makes the flap visible again but it will usually overlap (`FLAP_OVERLAP`), and another `flip` returns it to auto-hidden.
5. `ok: false`: report the error code and stop (state unchanged).
