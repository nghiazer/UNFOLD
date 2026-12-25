# Getting started with UNFOLD

This guide takes you from downloading the repo to your first PDF pattern.

## 1. What you need

| Component | Required | Notes |
|---|---|---|
| Python 3.10 or later | yes | The protective hook only needs the system `python3` (3.9 also works) |
| [Claude Code](https://claude.com/claude-code) | yes, if you want to drive it with slash commands | The CLI, desktop app or VS Code/JetBrains extension all work |
| Blender | no | Optional alternative for face reduction (`--decimator blender`); the built-in one needs nothing extra. Set `UNFOLD_BLENDER` to its path if it is not found automatically |
| A printer and 160-250 gsm paper | to build the model | See "Printing and assembly" below |

Python libraries (`requirements.txt`): trimesh, numpy, scipy, shapely, networkx, reportlab, matplotlib, pillow, pytest, pypdf.

## 2. Installation

### macOS / Linux

```bash
git clone https://github.com/nghiazer/UNFOLD.git
cd UNFOLD
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
git clone https://github.com/nghiazer/UNFOLD.git
cd UNFOLD
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

The virtual environment folder must be named exactly `.venv` at the repo root: the slash commands, the permissions in `.claude/settings.json` and `CLAUDE.md` all call `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`).

### Verify the installation

```bash
.venv/bin/python -m pytest tests -q
```

The test suite checks the geometry invariants (edge lengths, areas, no mirroring, no overlap), the labels on the printout, the glue flaps and the protective hook. It takes a few minutes.

## 3. Open the workspace in Claude Code

```bash
cd UNFOLD
claude
```

When opened in the repo folder, Claude Code automatically reads:

- `CLAUDE.md`: role, hard rules, workflow;
- `.claude/settings.json`: allows the pattern scripts and the full test run to run without prompting, forbids editing `projects/*/input/`, enables the `guard_input.py` hook;
- `.claude/commands/`, `.claude/agents/`, `.claude/skills/`: UNFOLD's slash commands, agents and skills.

Type `/` to see the commands `/new-model`, `/prep`, `/unfold`, `/pack`, `/qa`, `/export-pattern`, `/model-status`, `/edit-seam`, `/edit-flap`, `/edit-layout`, `/edit-artwork`.

## 4. Look at the included example

The repo ships with a complete project, `demo_l_shape` (an L-shaped block, 20 faces). Ask Claude:

```
/model-status demo_l_shape
```

Claude will report that the project is exported and ready to print. Files worth a look:

- `projects/demo_l_shape/work/unfold_preview.png`: all pieces before page packing, with edge (`E…`), pair (`P…`) and piece (`I…`) IDs;
- `projects/demo_l_shape/work/page_01.png` … `page_03.png`: a preview of each page;
- `projects/demo_l_shape/output/pattern.pdf`: the printout;
- `projects/demo_l_shape/output/assembly_guide.md`: the assembly guide.

## 5. Your first project, step by step

The example below uses the sample mesh `tests/fixtures/house.obj` (a house with a pitched roof, 16 faces). Replace it with your own file once you are comfortable.

### Step 1: create the project

```
/new-model nha tests/fixtures/house.obj
```

The file is copied into `projects/nha/input/` and made read-only. A project name may only contain letters, digits, `_` and `-` (at most 64 characters). For OBJ files, the accompanying `.mtl` and textures are copied too.

### Step 2: normalize the mesh

```
/prep nha
```

The `mesh-inspector` agent runs `mesh_prep.py` and reports: vertex/face counts, whether the mesh is closed (`watertight`), the complexity level (`easy` ≤ 40 planar face groups, `medium` ≤ 200, `hard` ≤ 600, `too_many`), and the defects it fixed. The sample house comes out as `easy`.

If the model lies on its side after normalization, the script warns `UP_AXIS_SUSPECT` and gives the exact command to type, for example `/prep nha --up y`.

### Step 3: unfold

```
/unfold nha --height 120
```

`--height` is the real height of the model along the Z axis, in mm. Other parameters: `--flap-width` (flap width, default 5 mm), `--fold-threshold` (angles below this are treated as flat and not drawn, default 3°). Parameters are saved in `state.json`, so you do not need to type them again next time.

Claude reports the number of pieces, the number of glue seam pairs, the number of mountain/valley fold lines, and the largest edge-length error (it must be approximately 0). For the house at 120 mm tall: 3 pieces, 11 seam pairs.

### Step 4: refine (optional)

Open `work/unfold_preview.png` to look. To change where the cuts or flaps are, use the IDs in the image:

```
/edit-seam nha join P001      # join the two pieces along the edge of pair P001
/edit-seam nha auto P001      # return that edge to the automatic choice
/edit-flap nha flip P003      # move the flap of P003 to the other piece
```

Or just say it: "join edge P001", "the flap of P003 covers a face, flip it to the other side". Claude will turn it into the matching command. A command that cannot be done (for example a join that would make faces overlap) is refused with an error code and the project stays unchanged.

### Step 5: pack the pages

```
/pack nha
```

The default is A4 with a 10 mm margin. Use `--paper Letter` or `--margin 8` if needed. Look at `work/page_01.png`… To move one piece: `/edit-layout nha I3 --page 2`.

If your model has a texture or colours (the sample house does not), `/edit-artwork <name> on` prints them on the pieces.

### Step 6: check

```
/qa nha
```

The `print-qa` agent runs the machine check (`project.py qa`) and then looks at each page PNG. The result is a list of problems by ID with a fix command, for example `error | page 2 | P007 | flap covers a face | /edit-flap nha flip P007`. Claude does not fix anything until you agree. After fixing, run `/qa` again until it passes.

### Step 7: export the pattern

```
/export-pattern nha
```

The result is in `projects/nha/output/`:

| File | Contents |
|---|---|
| `pattern.pdf` | All pages, at true size |
| `pattern_p01.svg` … | One SVG file per page, at exact sheet size |
| `pattern.svg` | All pages stacked vertically in one file |
| `assembly_guide.md` | Fold order, glue order, last glue edge, paper and glue suggestions |

## 6. Printing and assembly

- Print at **100%** (Actual size). Turn off "Fit to page" / "Scale to fit".
- Measure the **50 mm ruler** at the bottom of each page. If it is off, the printer has scaled the page: fix the setting and print again.
- Use 160-200 gsm paper for small models, 200-250 gsm for large models or ones with wide flat faces.
- Symbols on the printout:

| Line | Meaning |
|---|---|
| Solid, heavy | Cut line |
| Dash-dot | Mountain fold: the crease points toward you when you look at the printed side |
| Evenly dashed | Valley fold: the crease sinks away from you |
| Thin, light, with a fill | Glue flap: cut along the three free edges, fold along the base edge |
| `P001` | Seam pair ID: glue the two edges that carry the same ID together |
| `I1` | Piece ID |

- Score the fold lines lightly (a dried-out pen, the back of a knife) before folding.
- Follow `assembly_guide.md`: test-fold each piece, then glue in the numbered order; the last glue edge is chosen to be easy to reach by hand.

## 7. Using your own model

- Formats: `.obj`, `.stl`, `.glb`, `.gltf`, `.ply`, `.off`.
- Low-poly models give the best results. A model with many curved faces produces a great many small pieces; when `/prep` reports `needs_decimation`, reduce the faces with `/prep <name> --decimate N` (built in; it keeps UVs and materials) or reduce them in your 3D software and create a new project.
- To print the texture, use a model with UVs and its image files, then `/edit-artwork <name> on`. Print in colour.
- An open mesh can still be unfolded: boundary edges have no glue flaps.
- Up axis: glTF/GLB is treated as Y-up and rotated; OBJ/STL is treated as Z-up. If that is wrong, use `--up y` or `--up z` with `/prep`.

Next step: read [WORKFLOW.md](WORKFLOW.md) for each command in detail and how to handle errors.
