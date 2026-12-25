---
name: artwork-print
description: Prints the model's own texture, material colours or vertex colours on the pattern (project.py artwork on|off, scripts/artwork.py). Use on /edit-artwork, or when the user asks about texture, colour, UV, bleed, or errors NO_UV / TEXTURE_MISSING.
---

# artwork-print

Command: `.venv/bin/python scripts/project.py artwork <name> on|off [--dpi N] [--bleed MM]` (slash command `/edit-artwork`). Off by default. Contract section 8a.

## Inputs
- `/prep` writes what can be printed: `work/uv_source.json` when the source has UVs (`mesh_report.json`: `has_uv`), and `work/paint.json` for faces without UVs that have a material colour, and for vertex or face colours. With neither file: `NO_UV`. `paint.json` never affects unfolding.
- Per material: an image (kept in the project folder) and/or a flat `base_color`. In a glTF/GLB model the colour tints the image, as that format defines it; an OBJ image is printed as it is. Without an image the material prints as a flat colour; with neither it is white. A picture therefore needs UVs and an image.
- Vertex colours (glTF `COLOR_0`, OBJ `v x y z r g b`, PLY, OFF; also PLY/OFF face colours) blend across each face. In glTF they tint the texture; in the other formats an image hides them.
- UVs and vertex colours survive the built-in decimator, vertex colours with one value per corner only (`COLORS_COARSE`); `/prep --decimate N --bake` repaints the whole picture onto the reduced mesh instead (`TEXTURE_BAKED`). Blender decimation and `--drop-uv` remove them (`UV_DROPPED`). `UV_RELEASED`: the decimator gave up the UVs of materials without an image; those still print in their flat colour.

## Settings (`state.json`, written only by `project.py artwork`)
- `artwork`: `none` | `texture`; `artwork_dpi` 72 to 600 (default 300), used in the PDF/SVG; `artwork_bleed_mm` 0 to 2 (default 1), at most half of `padding_mm`, else `BAD_SETTING`.

## What it draws
- The artwork lies under the line work, on the outside of the model, never mirrored. Fold lines and labels get a thin white halo so they read on dark areas.
- Bleed: colours run past cut lines and onto the base of glue flaps, so a slightly off cut shows no white edge. The rest of each flap stays blank for glue.
- Page PNGs show it at preview resolution; `output/pattern.pdf` and the SVGs embed it at `artwork_dpi`. `work/unfold_preview.png` stays line work only.
- Turning it off gives the same output as before it was ever on.

## After switching
Run `/export-pattern <name>` again. `project.py status` shows `artwork` and lists the export as stale when the settings, UVs or images no longer match it.

## Errors and warnings
- `NO_UV` (details `reason`: `missing|stale|invalid`): nothing to print, or data of an older mesh; error from `artwork ... on` and from export; the preview draws line work and warns.
- `TEXTURE_MISSING` (details `material`, `image`): image missing or unreadable; flat colour is printed.
- `BAD_SETTING`: value out of range.

## Limits
- Faces with neither UVs nor a colour stay blank paper.
- Outside 0-1, textures repeat, clamp or mirror as the model says (glTF sampler, `-clamp on` in an MTL file).
- An image over 100 megapixels is shrunk while loading; one over 400 is not used (`TEXTURE_MISSING`, the message gives the size): scale it down in the source model and create the project again.
- Cutting along the UV charts is separate: `/unfold <name> --seams uv` (skill `unfold-engine`); it gives tidier textured pieces, usually more of them.
