# UNFOLD

[![Licence: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)

**Turn a 3D model into a papercraft pattern, driven by plain language through Claude Code.**

UNFOLD is a workspace for [Claude Code](https://claude.com/claude-code) that replaces Pepakura Designer. There is no graphical interface: you type slash commands (`/unfold`, `/edit-seam`, `/qa`…) or just describe what you want in English, and Claude calls headless Python scripts to unfold the mesh, lay out pages, check the result and export a PDF/SVG pattern with an assembly guide.

> *Summary: UNFOLD turns a 3D mesh (OBJ, STL, glTF/GLB, PLY, OFF) into a printable papercraft pattern. Deterministic headless Python scripts do all the geometry; Claude orchestrates them through slash commands and subagents, and is forbidden from inventing any number itself. User-facing text is in English.*

| Unfold (`work/unfold_preview.png`) | A4 page (`work/page_01.png`) |
|---|---|
| ![Unfold preview of the L-shaped block](projects/demo_l_shape/work/unfold_preview.png) | ![Page 1 of the L-shaped block pattern](projects/demo_l_shape/work/page_01.png) |

*Example included in the repo: [`projects/demo_l_shape/`](projects/demo_l_shape/), an L-shaped block with 20 faces, 150 mm tall, 3 pieces, 13 seam pairs, 3 A4 pages. Pattern: [`pattern.pdf`](projects/demo_l_shape/output/pattern.pdf), guide: [`assembly_guide.md`](projects/demo_l_shape/output/assembly_guide.md).*

## Features

- **Reads many formats**: OBJ (including concave n-gons), STL, glTF/GLB (Y-up is rotated to Z-up automatically), PLY, OFF. Welds vertices, drops degenerate faces, fixes flipped normals, splits T-junctions, rates complexity.
- **Automatic unfolding**: splits the model into pieces (islands) so that no face overlaps another, pieces fit the paper, and there are few pieces and cuttable glue flaps. Edge lengths and areas are preserved up to rounding error.
- **Whole parts** (optional): `/unfold <name> --seams parts` cuts many whole, recognisable pieces, like a hand-made pattern, with no long slits and artwork in one piece; matching pieces sit straight and together on the pages. It uses more pieces and pages than the default `auto`, which is best when you want the fewest pieces. A larger `--height` helps.
- **Correct mountain/valley folds**: mountain folds are dash-dot lines, valley folds are evenly dashed lines, still distinguishable when printed in black and white.
- **Smart glue flaps**: exactly one flap per seam pair, with automatic side switching, shrinking and angled trimming so flaps do not cover other faces; an edge that is too short gets its flap hidden automatically, with a warning.
- **Texture printing** (optional, off by default): `/edit-artwork <name> on` prints the model's texture, material colours or vertex colours on the pieces, with bleed past the cut lines. A picture needs a model with UVs; plain colours do not.
- **Built-in face reduction**: `/prep <name> --decimate N` needs no extra software and keeps UVs and materials. Where many small UV charts block the target, `--bake` repaints the picture onto the reduced mesh.
- **Local manual edits**: cut or join single edges, flip or hide flaps, lock a page, rotate or move a piece. Each change only affects the pieces involved, and undoing it restores the exact previous result.
- **Shape-aware page packing**: small pieces nest into the concave parts of larger ones, using as few pages as possible; the result is deterministic (a rerun produces identical bytes).
- **Print-ready output**: PDF and SVG at true size, a 50 mm ruler to check the print scale, a legend, seam pair IDs `P001` on both sides of each glue edge, and piece IDs `I1`.
- **Pre-print checks**: `/qa` re-checks the geometry independently of the numbers the scripts report, and an agent looks at each page PNG and proposes specific fix commands.
- **Assembly guide**: an agent writes `assembly_guide.md` with the fold order, the glue order, and a last glue edge that is easy to reach by hand.

## Quick start

Requirements: Python 3.10 or later, [Claude Code](https://claude.com/claude-code). Nothing else is needed; Blender is an optional alternative for face reduction.

```bash
git clone https://github.com/nghiazer/UNFOLD.git
cd UNFOLD
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip install -r requirements.txt
.venv/bin/python -m pytest tests -q            # optional: verify the installation
claude                                         # open Claude Code in the repo folder
```

In Claude Code:

```
/new-model con_meo ~/Downloads/cat.obj
/prep con_meo
/unfold con_meo --height 150
/pack con_meo
/qa con_meo
/export-pattern con_meo
```

The result is in `projects/con_meo/output/`. Print at **100%** (Actual size), turn off "Fit to page", then measure the 50 mm ruler on the paper.

Full installation instructions and a step-by-step example: [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md).

## Workflow

```mermaid
flowchart LR
    A["/new-model"] --> B["/prep"]
    B --> C["/unfold"]
    C --> D{"Refine?"}
    D -- "/edit-seam<br/>/edit-flap" --> C
    D -- no --> E["/pack"]
    E --> F["/qa"]
    F -- "fails:<br/>/edit-*" --> E
    F -- passes --> G["/export-pattern"]
```

| Command | What it does | Main products |
|---|---|---|
| `/new-model <name> <file>` | Create a project, copy the 3D file into `input/` (read-only) | `state.json` |
| `/prep <name>` | Normalize the mesh, rate its complexity | `work/normalized.obj`, `mesh_report.json`, `preview_3d.png` |
| `/unfold <name> [--height MM] [--seams MODE]` | Unfold into 2D pieces (mm), glue flaps, fold lines | `work/unfold.json`, `unfold_preview.png` |
| `/edit-seam`, `/edit-flap` | Cut/join edges, flip/hide/show flaps | updates `state.json` |
| `/pack <name> [--paper A4\|Letter]` | Lay the pieces out on pages | `work/layout.json`, `page_NN.png` |
| `/edit-layout <name> <I…>` | Lock the page, rotate or move one piece | updates `state.json` |
| `/edit-artwork <name> <on\|off>` | Print the texture, or line work only | updates `state.json`, page previews |
| `/qa <name>` | Check the printout, propose fix commands | list of problems by ID |
| `/export-pattern <name>` | Export the pattern and the assembly guide | `output/pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`, `assembly_guide.md` |
| `/model-status <name>` | Summarize the state and the next step | |

Details for each command, how to read the results and how to handle common errors: [docs/WORKFLOW.md](docs/WORKFLOW.md).

## How it works, in brief

UNFOLD has two layers:

- **The Python layer (`scripts/`)** does all the geometry. Each script reads files, writes files, and prints exactly one JSON object to stdout. Results are deterministic: the same mesh and the same settings always produce the same pattern.
- **The Claude Code layer (`.claude/`)** orchestrates: slash commands, specialist agents (`mesh-inspector`, `unfolder-optimizer`, `print-qa`, `assembly-guide`), skills, rules and a protective hook.

Hard rule: **Claude never computes or invents numbers** (coordinates, lengths, fold angles, flap positions). Every number comes from a script and is re-checked with `project.py qa`. User intent changes only through commands and is stored in `state.json`; everything in `work/` and `output/` can be regenerated.

Detailed architecture, data flow and algorithms: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Folder layout

```
UNFOLD/
├── CLAUDE.md               instructions for Claude Code (read automatically each session)
├── docs/
│   ├── GETTING_STARTED.md  installation and first example
│   ├── WORKFLOW.md         each command, reading results, handling errors
│   ├── ARCHITECTURE.md     architecture, data flow, algorithms
│   └── CONTRACT.md         contract between the scripts (source of truth)
├── scripts/                headless Python: mesh_prep, unfold, pack_layout, render_preview, export_print, project, decimate, intersect, artwork, bake
├── .claude/
│   ├── commands/           slash commands /new-model … /model-status
│   ├── agents/             mesh-inspector, unfolder-optimizer, print-qa, assembly-guide
│   ├── skills/             mesh-prep, unfold-engine, pack-export, artwork-print
│   ├── rules/              geometry invariants, print standards, token efficiency
│   ├── hooks/              guard_input.py: blocks accidental writes to input/
│   └── settings.json       script permissions, hook
├── projects/<name>/        input/ (read-only), state.json, work/, output/
├── tests/                  pytest and sample meshes
├── requirements.txt
├── LICENSE                 MIT licence for the code and documentation
└── THIRD_PARTY_NOTICES.md  what the licence does not cover: the models in projects/
```

## Use without Claude Code

The scripts run on their own, which is useful for automation or CI:

```bash
.venv/bin/python scripts/project.py new demo tests/fixtures/house.obj
.venv/bin/python scripts/mesh_prep.py demo
.venv/bin/python scripts/unfold.py demo --height 120
.venv/bin/python scripts/pack_layout.py demo --paper A4
.venv/bin/python scripts/render_preview.py demo
.venv/bin/python scripts/project.py qa demo
.venv/bin/python scripts/export_print.py demo
```

Change the folder that holds the projects with the environment variable `UNFOLD_PROJECTS_DIR`.

## Language

Script messages, printed text and Claude's replies are in English.

## Current limitations

- With `--decimate`, a model whose textured parts have many small UV charts may stop above the target unless `--bake` (repaints the picture onto the reduced mesh, but gives up cutting along UV seams) or `--drop-uv` (loses the picture) is given.
- With texture printing, a face with neither UVs nor any colour stays blank, and images over 400 megapixels are not used. Vertex colours keep one value per corner when `--decimate` reduces the mesh; `--bake` keeps the painted detail in between.
- Decimation checks for faces that newly cut through each other and avoids them where it can (`DECIMATE_INTERSECTS` reports the rest), but surfaces that cross exactly along mesh edges are not found.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

UNFOLD is released under the [MIT License](LICENSE). The licence does not cover the third-party 3D models in `projects/`; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
