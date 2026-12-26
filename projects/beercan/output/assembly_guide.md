# Assembly guide: beercan (beer can)

## Overview

| Item | Value |
|---|---|
| Model height | 150.0 mm (`settings.height_mm`) |
| Number of pieces (islands) | 8 (I1 to I8) |
| Number of pages | 3 (A4, 10 mm margin) |
| Number of glue seam pairs | 244 (P001 to P244) |
| Number of faces | 499 (reduced with Blender) |
| Visible fold lines | 308: 204 mountain folds, 104 valley folds |

Pieces by page:

| Page | Pieces |
|---|---|
| 1 | I2, I5, I7, I8 |
| 2 | I3, I4, I6 |
| 3 | I1 |

The data shows three separate clusters (no seam pair connects one cluster to another):

- **Cluster A** (body): I1, I2, I3, I5, I6. I1 is the large body (43 faces, 28533.7 mm²).
- **Cluster B** (lid and rim): I4, I7, joined by 12 seam pairs P102 to P113. It sits on top of I5 and hides it; no seam pair joins it to the body (see step 14).
- **I8**: the ring tab, 72 faces, 691.2 mm², with no seam pair to any other piece.

Warnings to know about:

- `UV_DROPPED`: the printout has no colour or texture, only cut and fold lines.
- `NON_MANIFOLD` / `NON_MANIFOLD_LEFTOVER`: 25 pairs between I2 and I5 (P053 to P079, except P066 and P070, which belong to I7) lie on the ring where the shoulder, the disc I5 and the rim meet. Three faces share each of these edges, and only two can be paired: I2 with I5. The third always belongs to I7, so the lower edge of I7 has no flap and no pair ID. The pairs are small (8.7 to 9.1 mm, and P065 only 0.4 mm); glue them one at a time.
- I8 consists of many very small triangles (see the Tips section). You can leave the ring tab out.

## Preparation

1. Print `output/pattern.pdf` at **100%** (Actual size) with "Fit to page" turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
2. Paper: the 150 mm height and the I1 body is a wide flat piece (139.4 x 242.1 mm), so use **200-220 gsm** for every piece except I8. Paper thinner than 160 gsm will sag on the body.
3. I8 (ring tab): if you make it, print an extra copy on **160 gsm** paper; thick paper is hard to fold at creases of 140° or more.
4. Lightly score (do not cut through) every fold line with a dried-out ballpoint pen or the tip of a knife, using a ruler.
5. Cut along the solid black lines; cut the glue flaps along the thin light lines, keeping the flap's base edge as a fold line.
6. Glue: fast-drying paper glue (thick PVA or liquid paste), applied thinly with a toothpick. For short pairs (under 3 mm) use gel glue, one small dot. Have tweezers and a bone folder ready.

## Folding

Before gluing, fold every line within each piece. Fold the large angles first, the small angles after. Seen from the printed side: a **mountain fold** (dash-dot line) rises toward you, a **valley fold** (evenly dashed line) dips away.

| Piece | Fold lines | Mountain folds | Valley folds | Largest angles (fold first) |
|---|---|---|---|---|
| I1 | 21 | 21 | 0 | E035 mountain 47.2°, then E074 mountain 15.0°, E012 mountain 14.9° |
| I2 | 26 | 26 | 0 | E062 mountain 34.4°, then E050, E057 mountain 14.9° |
| I3 | 67 | 57 | 10 | E526 mountain 55.5°, E558 mountain 45.1°, E451 valley 28.6° |
| I4 | 43 | 15 | 28 | E396 valley 134.9°, E407 valley 134.5°, E382 valley 103.9° |
| I5 | 0 | 0 | 0 | no visible fold lines (flat piece) |
| I6 | 25 | 1 | 24 | E628 valley 45.1°, E624 valley 44.1°, E570 mountain 43.7° |
| I7 | 60 | 47 | 13 | E333, E307, E325 mountain 75.2°, E289 valley 64.2° |
| I8 | 66 | 37 | 29 | E648 valley 142.9°, E644 mountain 127.6°, E728 valley 117.0° |
| Total | 308 | 204 | 104 | |

Edge IDs `E…` appear only in the preview, not on the printed sheet. On paper, find them by line style and position. Full list: `project.py show beercan folds --all`.

## Gluing order

Start with I1 because it has the largest area (28533.7 mm²). Then add the neighbouring piece that shares the most pairs with what is already built: I2 (23 pairs shared with I1), I3 (22 pairs with I1 and 3 pairs with I2), I5 (25 pairs with I2), I6 (27 pairs with I3). Lengths are rounded to 1 decimal place.

**Cluster A (main body)**

1. **I2 self-glue** (flaps on I2): 3 pairs, angles 12.2 to 34.4°. P021 (13.4 mm); P017, P019 (11.0 mm).
2. **Attach I2 to I1** (flaps on I1; **leave P022 open**): 22 pairs, angles 14.9 to 34.5°. P014 (122.7 mm, mountain 14.9°, glue it first as the locating edge); P024 (11.1 mm); P003, P004, P005, P009, P011, P013, P026, P028, P030, P032, P034, P036, P038, P040, P042, P044, P046, P048, P050, P052 (11.0 mm each).
3. **I3 self-glue** (flaps on I3): 39 pairs, angles 2.9 to 72.8°. Glue the long pairs first: P008 (19.1 mm, flat 2.9°); P136, P139, P141, P144, P146, P148, P150 (13.5 mm); P137, P138, P140, P142, P145, P147, P149 (12.9 mm); P143 (5.1 mm); then 23 pairs of 8.4 mm: P151, P152, P155, P156, P157, P158, P159, P160, P161, P162, P163, P164, P165, P166, P167, P168, P169, P170, P171, P172, P173, P174, P175. **P167** in particular has a hidden flap (2.0 mm high): glue edge to edge, backing it with a thin strip of paper on the inside.
4. **Attach I3 to I1** (flaps on I1): 22 pairs, angles 1.8 to 49.2°. P012 (15.4 mm, flat 1.8°); P016 (11.8 mm); 20 pairs of 11.0 mm: P001, P002, P006, P007, P010, P023, P025, P027, P029, P031, P033, P035, P037, P039, P041, P043, P045, P047, P049, P051.
5. **Attach I3 to I2** (flaps on I2): 3 pairs of 11.0 mm, angles 45.2 to 49.2°: P015, P018, P020.
6. **Attach I5 to I2** (flaps on I2): 25 pairs, angles 55.5 to 55.6°. 23 pairs of 9.1 mm: P053 to P064, P068, P069, P071 to P079; P067 (8.7 mm); P065 is only 0.4 mm (flap 0.2 mm): skip the flap and put a small dot of glue. Glue symmetrically (alternating opposite pairs) so I5 does not warp.
7. **I6 self-glue** (flaps on I6): 7 pairs, angles 12.9 to 46.9°. P204, P205, P206 (15.9 mm); P203 (13.1 mm); P201, P202 (10.6 mm); P182 (10.4 mm). The P202 flap is only 1.4 mm high.
8. **Attach I6 to I3, flaps on I3**: 21 pairs, angles 44.2 to 51.3°. P207 (15.9 mm); 20 pairs of 6.9 mm: P178 to P181, P183 to P198.
9. **Attach I6 to I3, flaps on I6**: 6 pairs. P153 (16.1 mm, flat 1.7°); P177 (11.1 mm, valley 11.7°); P200 (10.3 mm, valley 12.5°); P154 (9.5 mm, flat 1.5°); P176, P199 (6.9 mm, mountain 50.5° and 50.9°).
10. **Last glue seam of cluster A: P022** (see the next section).

**Cluster B (lid and rim)**

11. **I7 self-glue** (flaps on I7): 24 pairs, angles 29.9 to 75.8°. P093 to P101 (17.7 mm); P080, P082, P083, P085, P086, P088, P090, P091, P092 (17.6 mm); P089 (17.4 mm); P081, P087 (10.8 mm); P084 (8.2 mm); P066 (5.7 mm); P070 (5.5 mm).
12. **I4 self-glue** (flaps on I4): 22 pairs, angles 15.0 to 130.3°. P133 (23.2 mm); P128, P132, P135 (19.7 mm); P129, P134 (19.1 mm); P115, P116, P118, P119, P120, P122, P124, P125, P126 (16.6 mm); P130, P131 (15.5 mm); P114 (9.2 mm); P117 (8.2 mm); P127 (5.2 mm); P121, P123 (2.5 mm, flap 1.5 mm high, use a dot of glue).
13. **Attach I7 to I4** (flaps on I7): 12 pairs of 16.6 mm, angle 100.5° (close to 90°, easy to fit): P102 to P113. Glue them one after another around the ring; glue P113 last.
14. **Set the lid on the body** (after P022 is closed). The free lower edge of I7 follows the outline of I5, but there are no flaps or pair IDs here. Test the fit dry, then put glue on top of I5 and a thin line along the free edge of I7, and press down. In the model the lid surface of I4 passes slightly through I5; on paper it rests on it. If it holds the rim up, cut an opening in the middle of I5 and glue around the edge only.

**Ring tab (optional)**

15. **I8 self-glue** (flaps on I8): 37 pairs, angles 16.9 to 176.0°. Glue the long pairs first: P224, P226 (21.9 mm); P214 (19.0 mm); P237 (18.7 mm); P209 (10.1 mm); P227 (9.0 mm); P216 (8.1 mm); P225, P244 (7.3 mm); P223 (6.1 mm); then the short ones: P210 (5.5 mm), P213 (5.2 mm), P218 (5.2 mm), P219 (5.0 mm), P234 (5.0 mm), P221 (4.8 mm), P233 (4.8 mm), P240 (4.5 mm), P229 (4.3 mm), P212 (4.1 mm), P220 (4.1 mm), P211 (3.9 mm), P235 (3.8 mm), P217 (3.8 mm), P238 (3.8 mm), P208 (3.5 mm), P215 (3.4 mm), P239 (3.4 mm), P236 (3.3 mm), P228 (2.8 mm), P232 (2.7 mm), P230 (2.2 mm), P231 (1.9 mm), P242 (1.8 mm), P243 (1.4 mm), P241 (1.2 mm), P222 (1.2 mm). Eight pairs have flaps under 2 mm high: P222, P228, P230, P231, P232, P241, P242, P243: use a dot of gel glue and do not use the flaps.
16. I8 has no seam pair to any other piece. Attach it on top of the lid by eye (a dot of glue); there is no pair ID to guide you.

## Last glue seam

**P022**: 122.8 mm, mountain 14.8°, joins I2 to I1, **flap on I1**.

Why it was chosen:

- Together with P014 (122.7 mm) it is one of only two pairs longer than 25 mm among all 244 pairs; every other pair in cluster A is 19.1 mm or shorter.
- It is a straight line with a small fold angle (14.8°), so it is easy to press with a bone folder.
- The model is closed, so you cannot reach inside once everything is shut. That is why P022 stays open until the end: this gap lets tweezers and fingers reach inside to glue I5 (step 6) and I6 (steps 8 and 9). When steps 1 to 9 are done, apply glue to the I1 flap of P022 and press from the outside along the 122.8 mm.

If the gap is too narrow to reach I5/I6 while gluing, glue those pairs before applying any glue to the other I1 pairs on the P022 side; do not switch the last seam to a short pair.

## Tips

- Dry fit each group of pairs before applying glue. For I3 (128 faces) and I7 (85 faces), glue in small clusters and wait for the glue to tack before gluing the next cluster.
- Very low flaps (P065 0.2 mm on I2, P101 2.6 mm on I7, P121 1.5 mm on I4, P123 1.5 mm on I4, P154 2.0 mm on I6, P168 2.0 mm on I3, P202 1.4 mm on I6, and most pairs on I8) do not give enough gluing area; use a small dot of gel glue.
- **Ring tab I8**: 72 faces covering only 691.2 mm² (75.1 x 45.6 mm), with glue flaps under 2 mm high in many places. If you are not patient enough you can leave the ring tab out; the can is still complete because I8 is not connected to any piece. If you make it, use 160 gsm paper, tweezers and gel glue, and glue the long pairs first.
- On I8, 23 pairs have their ID printed on one side only, because there was no room for the second label: P208, P209, P210, P212, P218, P219, P220, P221, P222, P223, P224, P225, P228, P229, P231, P232, P233, P234, P235, P240, P241, P242, P243. Match these by elimination.
- The non-manifold edges under the rim (25 I2–I5 pairs: P053 to P079, except P066, P070) stack several creases at the same 55.6° angle; fold evenly and avoid pressing hard, which would crumple I5.
- After printing, measure the 50 mm ruler on every page; if it is off, the pieces will not match at long seams such as P014 and P022.
- Glue on a flat table over baking paper; wipe off excess glue immediately, because the printout has no texture and glue marks show easily.
