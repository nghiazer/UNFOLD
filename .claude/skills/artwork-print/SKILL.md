---
name: artwork-print
description: Prints the model's own texture or material colours on the pattern (project.py artwork on|off, scripts/artwork.py). Use on /edit-artwork, or when the user asks about texture, colour, UV, bleed, or errors NO_UV / TEXTURE_MISSING.
---

# artwork-print

Command: `.venv/bin/python scripts/project.py artwork <name> on|off [--dpi N] [--bleed MM]` (slash command `/edit-artwork`). Off by default. Contract section 8a.

## Inputs
- UVs are required: `work/uv_source.json`, written by `/prep` when the source file has UVs (`mesh_report.json`: `has_uv`). Without it: `NO_UV`.
- Per material: an image (kept in the project folder) and/or a flat `base_color`. In a glTF/GLB model the colour tints the image, as that format defines it; an OBJ image is printed as it is. Without an image the material prints as a flat colour; with neither it is white. A picture therefore needs an image. Vertex colours are not printed.
- UVs survive the built-in decimator. Blender decimation and `--drop-uv` remove them (`UV_DROPPED`). `UV_RELEASED`: the decimator gave up the UVs of materials without an image; those still print in their flat colour.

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
- `NO_UV` (details `reason`: `missing|stale|invalid`): error from `artwork ... on` and from export; the preview draws line work and warns.
- `TEXTURE_MISSING` (details `material`, `image`): image missing or unreadable; flat colour is printed.
- `BAD_SETTING`: value out of range.

## Limits
- Faces without UVs stay blank paper.
- glTF clamp and mirror wrap modes are ignored: textures always repeat.
- An image over 100 megapixels is not used (`TEXTURE_MISSING`, the message gives the size): scale it down in the source model and create the project again.
- OBJ files naming two material files on one `mtllib` line get no materials.
- Cutting along the UV charts is separate: `/unfold <name> --seams uv` (skill `unfold-engine`); it gives tidier textured pieces, usually more of them.
