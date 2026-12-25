# UNFOLD: 3D model to papercraft pattern (replaces Pepakura Designer)

No web UI. Everything runs through Claude Code and headless Python scripts in `scripts/`.
Detailed contract (scripts, flags, files, JSON fields, error codes): `docs/CONTRACT.md`. Read that file when needed; do not import it with `@`.

## Language

The workspace language is **English**: code, JSON, messages, printed text, generated guides and docs. Claude replies in English by default (reply in the user's language only if they ask for it).

## HARD RULE: never compute numbers yourself

Claude **never** computes by hand or invents 2D coordinates, edge lengths, fold angles or glue flap positions.
Every number must come from a script in `scripts/`, then be checked against the JSON report (stdout, `work/*.json`) and the PNG preview.
Look up an ID (edge, seam pair, piece): `project.py show <name> <ID…|pairs|islands|folds>`; do not read or analyse `work/*.json` yourself (see `.claude/rules/token-efficiency.md`).
If you need a number that is not available, run a script or query the JSON (see `.claude/rules/token-efficiency.md`); do not estimate.
Also forbidden: hand-editing `state.json` or any file in `work/`; editing `projects/*/input/` (read-only, `chmod a-w`).
Every change of user intent goes through an `/edit-*` command (i.e. `scripts/project.py`).

## Architecture

| Folder | Role |
|---|---|
| `scripts/` | Python: `common.py`, `mesh_prep.py`, `unfold.py`, `pack_layout.py`, `render_preview.py`, `export_print.py`, `project.py`, `decimate.py`, `intersect.py`, `artwork.py`, `bake.py`, `sample_meshes.py` |
| `projects/<name>/input/` | original 3D file, read-only |
| `projects/<name>/state.json` | user intent: `settings` and `overrides`; only scripts write it |
| `projects/<name>/work/` | intermediate products (`normalized.obj`, `mesh_report.json`, `unfold.json`, `layout.json`, PNGs); regenerable |
| `projects/<name>/output/` | `pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`, `assembly_guide.md` |
| `.claude/commands/` | slash commands |
| `.claude/agents/` | `mesh-inspector`, `unfolder-optimizer`, `print-qa`, `assembly-guide` |
| `.claude/skills/` | `mesh-prep`, `unfold-engine`, `pack-export`, `artwork-print` |
| `.claude/rules/` | geometry, print standards, token efficiency |
| `tests/` | pytest; `tests/fixtures/` sample meshes |

## Coordinate conventions

- 3D: right-handed, up axis is **+Z**. glTF/GLB (Y-up) is rotated to Z-up in `mesh_prep`; OBJ/STL are taken as Z-up unless `--up y`.
- Every 2D coordinate and length from `unfold.py` onwards is in **mm**.
- Front faces are CCW (seen from outside) in both 3D and 2D; never mirrored. The printed side is the **outside** of the model.
- Page coordinates: origin at the bottom-left, x right, y up. SVG flips y only at draw time.
- IDs: `E001` mesh edge, `P001` seam pair (glued edge pair), `I1` piece (island). Face/vertex indices are 0-based.

## Running Python

Always run from the repo root:
- macOS/Linux: `.venv/bin/python scripts/<script>.py <name> ...`
- Windows: `.venv/Scripts/python.exe scripts/<script>.py <name> ...`

Each script prints exactly one JSON object to stdout (`ok`, `summary`, `warnings`, `files`). When `"ok": false` there is `error.code` and `error.message`; stop, report to the user, do not patch around it. A failing command leaves `state.json` untouched.

## Running tests

`.venv/bin/python -m pytest tests -q` (Windows: `.venv/Scripts/python.exe -m pytest tests -q`). The `UNFOLD_PROJECTS_DIR` variable changes the projects folder for tests.

## Workflow from input/ to output/

1. `/new-model <name> <path_3d>`: create the project, copy the file into `input/`.
2. `/prep <name>`: normalise the mesh, report complexity (agent `mesh-inspector`). `--decimate N` reduces faces (built in, keeps UVs); `--bake` with it repaints the picture onto the reduced mesh when UVs or vertex colours would otherwise get in the way.
3. `/unfold <name> [--height 150] [--flap-width 5] [--fold-threshold 3] [--seams auto|uv|material|parts] [--reset]`: unfold, then look at `work/unfold_preview.png`. `--seams uv` cuts along UV seams and material boundaries (needs a source file with UVs; pieces are tidier when the UVs are split tidily). `--seams parts` makes many whole, recognisable pieces like a hand-made pattern (with or without UVs; more pieces and pages); default is `auto` (fewest pieces).
4. Refine (repeat as needed, one change at a time):
   - `/edit-seam <name> <cut|join|auto> <edge_id>`
   - `/edit-flap <name> <flip|hide|show> <pair_id>`
   - `/edit-layout <name> <island_id> [--page N] [--rotate DEG] [--move X Y]`
   - `/edit-artwork <name> <on|off> [--dpi N] [--bleed MM]`: print the model's texture or colours (off by default; a picture needs UVs; export again afterwards).
5. `/pack <name> [--paper A4|Letter] [--margin 10]`: lay pieces out on pages, look at `work/page_NN.png`.
6. `/qa <name>`: pre-print check (agent `print-qa`); fix each suggested command, then run QA again.
7. `/export-pattern <name>`: export PDF/SVG, then agent `assembly-guide` writes `output/assembly_guide.md`.
8. `/model-status <name>` any time: summary, warnings, next step.

`/export-pattern` and `/model-status` are deliberately named differently because `/export` and `/status` are built-in Claude Code commands.

## Working notes

- Read the stdout JSON summary first; open a PNG only for QA or when the user asks.
- If a command parameter is missing, ask; do not guess.
- Terms: glue flap, mountain fold, valley fold, piece (island), seam pair.
- The user is a papercraft maker: reply in English, briefly, name concrete IDs (`E012`, `P003`, `I2`) and the command to type.
- Detailed rules: `.claude/rules/geometry-invariants.md`, `print-standards.md`, `token-efficiency.md`.
