# Print standards

- Paper: A4 210×297 mm, Letter 215.9×279.4 mm. Default A4.
- Safe margin: 10 mm each side (`--margin`). The bottom 12 mm strip inside the margin is for the ruler and page label; pieces must not be placed there.
- Line styles (kept when printing in black and white):
  - Cut: solid 0.35 mm, black.
  - Mountain fold: dash-dot 0.25 mm, red in preview.
  - Valley fold: even dashes 0.25 mm, blue in preview.
  - Glue flap: thin light line 0.15 mm; the flap's root edge is a fold line, the three free edges are drawn thin and light and are cut along that line.
- Printed legend text: "Cut line", "Mountain fold", "Valley fold", "Glue flap (cut along outline)".
- Artwork (off by default, `/edit-artwork`): under the line work, lines and labels get a thin white halo, colours bleed past cut lines and onto flap bases; the rest of each flap stays blank for glue.
- Every page has a 50 mm ruler (`ruler-50mm`) and a page label. Page 1 also has the legend.
- Print at **100%** (Actual size), with "Fit to page"/"Scale to fit" off. Tell the user to measure the 50 mm ruler after printing; any deviation means the printer scaled the page.
- Suggested paper: 160-200 gsm for small models, 200-250 gsm for large models or models with wide flat faces; lightly score the fold lines first.
- The print carries seam pair IDs (`P001`) and piece IDs (`I1`), not edge IDs (`E012`); edge IDs appear only in the preview.
- Size figures, margin overflow and piece overlap checks: take them from `project.py show` and `project.py qa`, never estimate.
