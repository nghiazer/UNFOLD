# Assembly guide: tiki

## Overview

- Number of pieces: 6 (I1 to I6), 3 A4 pages (I1, I5, I6 on page 1; I2 on page 2; I3 and I4 on page 3).
- Number of glue seam pairs: 121 (P001 to P121). Model height: 150.0 mm.
- The model is an **open mesh**: the base is open, and it consists of **3 separate bodies**.
  - Main body: I1 + I2 + I3 + I4 (40 pairs joining pieces, 81 pairs within single pieces).
  - Separate bodies: I5 (9 pairs) and I6 (9 pairs), each an independent single piece, not glued to the main body.
- The open base is intended by the mesh (warning OPEN_MESH): there is no need to close the base, and you can reach inside through the base.
- The preview images in `work/` are older than `layout.json`; check against `pattern.pdf` and the P/I labels printed on the paper.

## Preparation

- Print `output/pattern.pdf` at **100%** (Actual size) with "Fit to page" turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Paper: **200 gsm** (the model is 150.0 mm tall with many small faces; between the 160-200 and 200-250 gsm ranges). Do not use paper thinner than 160 gsm because there are many small glue flaps.
- Lightly score all fold lines with a scoring pen or the tip of a knitting needle, along a ruler, before cutting out the pieces. Cut along the solid lines; cut the glue flaps along their three free edges.
- Glue: thick PVA or quick-drying paper glue, applied thinly on the **glue flaps**, not on the printed face. You need tweezers and a toothpick or small stick to press the tiny glue flaps.
- Line styles: a mountain fold is a dash-dot line; a valley fold is an evenly dashed line.

## Folding

Fold **before gluing**, within each piece, looking at the printed side. Mountain fold: the fold line rises toward the viewer. Valley fold: the fold line dips away.
Fold in order of the largest `angle_deg` first (listed with `project.py show tiki folds`). Fold lines with an angle under 3.0° are not drawn.

| Piece | Mountain folds | Valley folds | Three largest angles (edge, type, degrees) |
|---|---|---|---|
| I1 | 21 | 8 | E179 mountain 125.6; E184 mountain 125.6; E192 mountain 115.2 |
| I2 | 39 | 25 | E196 valley 120.2; E085 mountain 109.4; E091 mountain 96.0 |
| I3 | 35 | 22 | E365 mountain 117.0; E376 mountain 111.6; E342 mountain 109.2 |
| I4 | 12 | 13 | E331 valley 79.3; E220 mountain 76.4; E360 valley 75.8 |
| I5 | 16 | 0 | E245 mountain 54.8; E275 mountain 44.4; E238 mountain 44.0 |
| I6 | 15 | 1 | E303 mountain 48.0; E295 mountain 43.8; E290 mountain 43.7 |
| Total | 138 | 69 | 207 visible fold lines |

In addition, the base of each glue flap is a fold line; the mountain/valley pairs close up when glued (in total 68 mountain pairs, 47 valley pairs, 6 flat pairs: P003, P009, P010, P069, P097, P106).
The deepest-folded pair is P104 (valley 165.4°, 26.7 mm, within I3): fold it fully flat, pressing with a fingernail before gluing.

## Gluing order

Convention for each entry: `pair ID (which piece the glue flap is on, length, fold type, angle)`. For a pair joining two pieces, the piece with the glue flap is the one you apply glue to. Glue each piece into a cluster first, then join the clusters; the large I1 + I2 cluster is the base (I1 area 20954.2 mm2, I2 17520.8 mm2, 15 shared pairs plus P003).

1. **Main body, piece I1 (page 1).** Glue the pairs within I1, all glue flaps on I1: P034 (flap I1, 27.0 mm, valley 15.3°); P035 (flap I1, 34.1 mm, mountain 45.6°); P036 (flap I1, 27.0 mm, valley 15.3°); P037 (flap I1, 43.0 mm, mountain 4.7°); P043 (flap I1, 14.6 mm, valley 16.7°); P045 (flap I1, 40.3 mm, valley 25.4°); P046 (flap I1, 12.1 mm, mountain 41.1°); P052 (flap I1, 18.9 mm, valley 25.8°); P053 (flap I1, 13.0 mm, mountain 25.1°); P054 (flap I1, 47.4 mm, mountain 124.1°); P055 (flap I1, 22.8 mm, mountain 125.4°); P056 (flap I1, 28.0 mm, mountain 125.9°); P057 (flap I1, 33.9 mm, mountain 118.4°); P059 (flap I1, 22.8 mm, mountain 125.4°).
2. **Main body, piece I2 (page 2).** Glue the pairs within I2, all glue flaps on I2: P017 (flap I2, 13.5 mm, valley 47.9°); P018 (flap I2, 6.9 mm, mountain 28.9°); P019 (flap I2, 22.9 mm, valley 24.7°); P020 (flap I2, 26.2 mm, valley 27.5°); P021 (flap I2, 21.3 mm, valley 113.2°); P022 (flap I2, 22.5 mm, mountain 108.6°); P023 (flap I2, 16.9 mm, valley 18.2°); P024 (flap I2, 18.6 mm, mountain 58.5°); P025 (flap I2, 18.6 mm, mountain 57.2°); P026 (flap I2, 29.0 mm, mountain 67.7°); P027 (flap I2, 29.0 mm, mountain 68.4°); P030 (flap I2, 33.6 mm, mountain 15.0°); P039 (flap I2, 23.5 mm, mountain 76.6°); P040 (flap I2, 9.8 mm, valley 94.4°); P041 (flap I2, 17.7 mm, valley 81.5°); P042 (flap I2, 7.7 mm, valley 10.7°); P060 (flap I2, 31.0 mm, valley 81.1°); P061 (flap I2, 19.8 mm, mountain 38.4°).
3. **Attach I1 to I2.** Glue 15 I1–I2 pairs (except P003, to be glued last): P001 (flap I1, 37.6 mm, valley 15.2°); P002 (flap I1, 31.2 mm, valley 23.8°); P007 (flap I1, 43.6 mm, valley 15.8°); P028 (flap I1, 16.7 mm, mountain 4.3°); P029 (flap I2, 25.1 mm, valley 25.9°); P031 (flap I1, 13.8 mm, valley 40.1°); P038 (flap I2, 34.4 mm, mountain 33.1°); P044 (flap I2, 22.2 mm, mountain 79.0°); P047 (flap I2, 18.9 mm, valley 25.8°); P048 (flap I2, 25.9 mm, valley 25.2°); P049 (flap I2, 32.7 mm, valley 25.9°); P050 (flap I1, 11.0 mm, mountain 29.3°); P051 (flap I2, 19.6 mm, mountain 43.8°); P058 (flap I2, 36.1 mm, mountain 125.8°); P062 (flap I1, 12.1 mm, mountain 36.5°). Start with the pair with the largest fold angle, P058.
4. **Build I4 (page 3).** Glue the pairs within I4, glue flaps on I4: P016 (flap I4, 14.1 mm, mountain 30.6°); P069 (flap I4, 17.6 mm, flat 1.4°); P070 (flap I4, 4.1 mm, valley 86.9°); P099 (flap I4, 7.5 mm, valley 32.5°); P101 (flap I4, 6.9 mm, valley 47.0°); P102 (flap I4, 55.9 mm, valley 21.7°).
5. **Attach I4 to I2.** Glue 11 I2–I4 pairs: P008 (flap I4, 21.0 mm, valley 14.2°); P009 (flap I2, 8.4 mm, flat 1.0°); P015 (flap I4, 28.4 mm, valley 25.9°); P032 (flap I4, 11.2 mm, valley 86.1°); P033 (flap I4, 9.9 mm, mountain 54.5°); P065 (flap I2, 10.7 mm, mountain 105.8°); P067 (flap I4, 10.9 mm, valley 86.3°); P068 (flap I4, 8.8 mm, mountain 50.0°); P071 (flap I2, 42.8 mm, mountain 96.9°); P072 (flap I2, 10.5 mm, mountain 109.1°); P073 (flap I4, 7.3 mm, mountain 103.5°).
6. **Build I3 (page 3).** Glue the pairs within I3, glue flaps on I3: P010 (flap I3, 29.8 mm, flat 2.1°); P011 (flap I3, 22.7 mm, mountain 23.7°); P012 (flap I3, 6.1 mm, mountain 13.8°); P093 (flap I3, 55.7 mm, valley 10.7°); P095 (flap I3, 13.5 mm, valley 71.5°); P096 (flap I3, 31.4 mm, valley 54.3°); P098 (flap I3, 16.7 mm, valley 14.9°); P103 (flap I3, 4.1 mm, valley 84.8°); P104 (flap I3, 26.7 mm, valley 165.4°); P105 (flap I3, 2.3 mm, valley 80.2°); P106 (flap I3, 17.5 mm, flat 1.3°); P107 (flap I3, 13.6 mm, mountain 108.8°); P109 (flap I3, 9.3 mm, mountain 61.6°); P110 (flap I3, 6.7 mm, mountain 78.4°); P111 (flap I3, 10.5 mm, mountain 73.4°); P112 (flap I3, 3.4 mm, mountain 46.8°); P113 (flap I3, 10.1 mm, mountain 57.2°); P114 (flap I3, 10.4 mm, mountain 84.1°); P115 (flap I3, 14.6 mm, mountain 49.2°); P116 (flap I3, 11.8 mm, valley 27.9°); P117 (flap I3, 11.4 mm, mountain 89.5°); P118 (flap I3, 23.8 mm, valley 3.2°); P119 (flap I3, 26.7 mm, mountain 80.0°); P120 (flap I3, 8.5 mm, valley 56.1°); P121 (flap I3, 21.7 mm, mountain 50.3°).
7. **Attach I3 to I2 and I4.** Glue 5 I2–I3 pairs: P004 (flap I3, 37.0 mm, mountain 37.1°); P005 (flap I3, 40.1 mm, valley 18.1°); P006 (flap I2, 7.9 mm, valley 8.4°); P063 (flap I2, 6.0 mm, mountain 100.4°); P064 (flap I2, 42.5 mm, mountain 103.1°). Then 8 I3–I4 pairs: P013 (flap I4, 11.4 mm, mountain 34.0°); P014 (flap I3, 12.4 mm, mountain 38.3°); P066 (flap I4, 2.1 mm, valley 59.4°); P092 (flap I3, 8.0 mm, valley 52.9°); P094 (flap I3, 16.0 mm, valley 80.0°); P097 (flap I3, 23.2 mm, flat 1.1°); P100 (flap I3, 31.3 mm, valley 52.5°); P108 (flap I4, 2.3 mm, valley 75.6°).
8. **Separate body I5 (page 1).** Glue 9 pairs, glue flaps on I5: P074 (flap I5, 9.2 mm, mountain 54.9°); P075 (flap I5, 9.2 mm, mountain 48.8°); P076 (flap I5, 14.4 mm, mountain 42.3°); P077 (flap I5, 9.2 mm, mountain 41.5°); P078 (flap I5, 13.0 mm, mountain 17.4°); P079 (flap I5, 14.4 mm, mountain 42.3°); P080 (flap I5, 9.2 mm, mountain 48.9°); P081 (flap I5, 9.2 mm, mountain 54.3°); P082 (flap I5, 9.2 mm, mountain 54.8°).
9. **Separate body I6 (page 1).** Glue 9 pairs, glue flaps on I6: P083 (flap I6, 8.4 mm, mountain 44.0°); P084 (flap I6, 8.4 mm, mountain 48.6°); P085 (flap I6, 8.4 mm, mountain 40.9°); P086 (flap I6, 8.4 mm, mountain 52.0°); P087 (flap I6, 8.4 mm, mountain 52.0°); P088 (flap I6, 12.0 mm, mountain 18.9°); P089 (flap I6, 16.6 mm, mountain 46.4°); P090 (flap I6, 8.4 mm, mountain 44.0°); P091 (flap I6, 8.4 mm, mountain 40.9°).
10. **Last glue seam of the main body: P003** (see the section below). I5 and I6 do not depend on this order; do them at any time.

## Last glue seam

**P003**, joining I2 with I1, glue flap on I1, **79.5 mm** long, fold angle 2.4° (flat).

Why it was chosen: it is the longest pair of all 121 pairs, and nearly flat so the glue line is straight; the glue flap does not have to bend, so you can press it with a finger along its whole length. The other 15 I1–I2 pairs hold the two pieces in the right position, so P003 is just the closing edge. The model is open at the base, so you can pass a finger or a pressing stick in from the base to press the glue flap from the inside. Check on the printout of pages 1 and 2 that pair P003 is on the outer edge/base side before you start gluing; if you find it inside a cavity your hand cannot reach, switch to P071 (I4–I2, flap on I2, 42.8 mm, mountain 96.9°) or P064 (I3–I2, flap on I2, 42.5 mm, mountain 103.1°).

How to glue: apply a thin layer of glue to the I1 glue flap along P003, wait 10-20 seconds for the glue to tack, bring it against the I2 edge, press from one end to the other, and hold for 30 seconds.

## Tips

- **Pairs that need attention (warning TINY_FLAP, flap under 3 mm high, hard to glue)**: use tweezers, apply glue with a toothpick, and hold with tweezers until dry.
  - Very small (under 1.5 mm): P066 (flap I4, 1.3 mm; edge E208 is only 2.1 mm), P105 (flap I3, 1.4 mm; edge E349 is only 2.3 mm), P108 (flap I4, 1.4 mm; edge E354 is only 2.3 mm). You can skip the glue flap, apply glue to the edge and hold the two pieces touching, or glue an extra strip of paper on the inside.
  - Small: P074 (flap I5, 2.0 mm), P082 (flap I5, 2.0 mm), P112 (flap I3, 2.0 mm), P070 (flap I4, 2.5 mm), P103 (flap I3, 2.5 mm), P078 (flap I5, 2.6 mm), P088 (flap I6, 2.6 mm), P101 (flap I4, 2.9 mm).
- **SHORT_EDGE (edges under 3 mm)**: E206 (2.3 mm, I3, valley fold 46.9°), E234 (2.0 mm, I4, valley fold 41.1°), E236 (2.2 mm, I4, valley fold 68.8°) are short fold lines; score them lightly and do not score too hard or they will tear. E208, E349, E354 coincide with P066, P105, P108 above.
- P105 is within I3: glue it in step 6. P066 and P108 join I3 with I4: glue them in step 7, while the base is still open and tweezers can still go in; do these two pairs before the other I3–I4 pairs.
- With an open mesh the normal direction is guessed (ORIENTATION_GUESSED, 3 pieces): if after folding you see the printed face turned inward, report it and do not keep gluing.
- Dry fit (no glue) each cluster to check the fit before applying glue.
- Glue only one pair at a time, hold it until dry before moving to the next pair; do the pairs with large fold angles first (for example P058 125.8°, P104 165.4°) because they shape the model.
- I5 and I6 are two small separate objects; make them on their own, and the last pair of each body should be the longest pair so it is easy to reach: P076 or P079 (14.4 mm) for I5, P089 (16.6 mm) for I6.
