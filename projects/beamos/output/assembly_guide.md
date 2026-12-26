# Assembly guide: beamos

> **Warning: do not print this expecting a finished model. Piece I3 is too thin to build.**
> I3 is only 0.55 mm wide on average (QA error `ISLAND_TOO_THIN`; the limit is 3 mm). It carries all 37 seam pairs, its shortest edges are 0.3 mm and its smallest flaps are 0.2 mm tall. It cannot realistically be folded or glued, and there is no room on it for most labels.
> QA suggests thickening or removing this body in the source model and importing it again with `/new-model`. A larger `--height` does not solve it: I3 would need 813 mm, but the largest face only fits the page up to 382.74 mm.
> Only I1 and I2 are practical to make. The steps for I3 below are recorded for completeness.

## Overview

- Pieces: 3 (I1 and I3 on page 1, I2 on page 2), 2 A4 pages.
- Glue seam pairs: 37 (P001 to P037), all within I3. Model height: 150.0 mm.
- The model is 3 separate bodies and is an open mesh: I1 and I2 are flat strips (7.25 x 149.554 mm each, no seams, no flaps); I3 is the thin many-sided core.
- The 3D preview (`work/preview_3d.png`) shows the two strips crossing each other around the core. The pattern has no slits or flaps for joining I1, I2 and I3 to one another.

## Preparation

- Print `output/pattern.pdf` at **100%** (Actual size) with "Fit to page" off. Measure the 50 mm ruler on both pages; any deviation means the printer scaled the page.
- Paper: **160-200 gsm** (small model). Lightly score fold lines before cutting.
- Cut along solid lines; cut glue flaps along their three free edges.
- For I3 you would need a sharp knife, a steel ruler, tweezers, and thin PVA applied with a needle.
- Keep `work/unfold_preview.png` open: many pair IDs are left off the printed page.

## Folding

- I1 and I2: no folds. Just cut them out.
- I3: 23 visible fold lines, all mountain (the line ridges up toward you, seen from the printed side); no valley folds. Fold before gluing, largest angle first:
  - 90° (0.3 mm each): E001, E004, E007, E010, E013, E017, E085, E122.
  - 30°: E025, E030, E033, E036, E039 (75.0 mm); E063, E066, E069, E072, E075 (48.3 mm); E109, E112, E115, E118, E121 (26.7 mm).
- The root of each glue flap on I3 is also a fold line; all 37 seam pairs are mountain folds.

## Glue order

Each entry: pair ID (flap location, length, fold type, angle). Every pair joins I3 to itself.

1. **I1** (page 1): cut out. Nothing to glue.
2. **I2** (page 2): cut out. Nothing to glue.
3. **I3, 75.0 mm seams** (they shape the longest part; keep P001 open for the end): P002 (flap on I3, 75.0 mm, mountain 30°); P003 (flap on I3, 75.0 mm, mountain 30°); P004 (flap on I3, 75.0 mm, mountain 30°); P005 (flap on I3, 75.0 mm, mountain 30°); P012 (flap on I3, 75.0 mm, mountain 30°); P013 (flap on I3, 75.0 mm, mountain 30°).
4. **I3, 48.3 mm seams**: P014 (flap on I3, 48.3 mm, mountain 30°); P015 (flap on I3, 48.3 mm, mountain 30°); P016 (flap on I3, 48.3 mm, mountain 30°); P017 (flap on I3, 48.3 mm, mountain 30°); P018 (flap on I3, 48.3 mm, mountain 30°); P019 (flap on I3, 48.3 mm, mountain 30°); P020 (flap on I3, 48.3 mm, mountain 30°).
5. **I3, 26.7 mm seams**: P022 (flap on I3, 26.7 mm, mountain 30°); P024 (flap on I3, 26.7 mm, mountain 30°); P026 (flap on I3, 26.7 mm, mountain 30°); P028 (flap on I3, 26.7 mm, mountain 30°); P030 (flap on I3, 26.7 mm, mountain 30°); P036 (flap on I3, 26.7 mm, mountain 30°); P037 (flap on I3, 26.7 mm, mountain 30°).
6. **I3, 0.3 mm edges** (90°): P006 (no flap (hidden), 0.3 mm, mountain 90°); P007 (flap on I3, 0.3 mm, mountain 90°); P008 (flap on I3, 0.3 mm, mountain 90°); P009 (flap on I3, 0.3 mm, mountain 90°); P010 (flap on I3, 0.3 mm, mountain 90°); P011 (flap on I3, 0.3 mm, mountain 90°); P021 (flap on I3, 0.3 mm, mountain 90°); P023 (flap on I3, 0.3 mm, mountain 90°); P025 (flap on I3, 0.3 mm, mountain 90°); P027 (flap on I3, 0.3 mm, mountain 90°); P029 (flap on I3, 0.3 mm, mountain 90°); P031 (flap on I3, 0.3 mm, mountain 90°); P032 (flap on I3, 0.3 mm, mountain 90°); P033 (flap on I3, 0.3 mm, mountain 90°); P034 (flap on I3, 0.3 mm, mountain 90°); P035 (flap on I3, 0.3 mm, mountain 90°). These are too small to glue properly; a touch of glue on the edges, or leaving them open, is the realistic option. P006 has no flap at all.
7. **Close P001** (below).

## Last glued edge

**P001 (flap on I3, 75.0 mm, mountain 30°)**.

It is one of the longest, straight seams and lies on the outer surface of the core, so it can be pressed from outside along its whole length. Nothing can reach inside I3, so press it gently against a flat table.

## Tips

- TINY_FLAP (0.2 mm flaps): P007, P008, P009, P010, P011, P021, P023, P025, P027, P029, P031, P032, P033, P034, P035.
- If you only want a display piece, make I1 and I2 and use a length of thin wire or a toothpick-like rod in place of I3 (a substitute, not part of the pattern).
- The inside/outside direction of the two flat strips was kept from the source file (ORIENTATION_GUESSED): check the orientation against `work/preview_3d.png` if it matters.
