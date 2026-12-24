# Assembly guide: din097

## Overview

- Number of pieces: 13 (I1 to I13), 2 A4 pages, 192 glue seam pairs (P001 to P192), 323 visible fold lines (204 mountain folds, 119 valley folds).
- Model height: 150.0 mm. Glue flaps are 5.0 mm wide, with no hidden glue flaps.
- Open mesh: 10 separate bodies, 34 boundary edges. Assemble each body separately, then fit them together following the image `work/preview_3d.png`.
- The normal direction of 4 open-mesh pieces was guessed with the "pointing away from the centre" rule; in `work/preview_3d.png`, the orange face is the inside face. If you see the printed face on the inside, report it before cutting.

The bodies:

| Body | Pieces | Page | Glue seam pairs |
|---|---|---|---|
| A (main body) | I1, I2, I3, I4 | I1 and I4 on page 1; I2 and I3 on page 2 | 178 |
| B | I7 | 1 | 5 (P188 to P192) |
| C | I8 | 1 | 5 (P179 to P183) |
| D | I9 | 1 | 4 (P184 to P187) |
| E to J | I5, I6, I10, I11, I12, I13 | 1 | 0 (no glue seams) |

## Preparation

- Paper: 200 gsm (between the 160-200 gsm for a small model and the 200-250 gsm for many flat faces). Body A has 4 pieces and 178 seam pairs, so use 200 gsm so the pieces keep their shape.
- Print at 100% (Actual size) with "Fit to page" turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Lightly score the fold lines with a dried-out ballpoint pen or a scoring knife, along a ruler, before cutting. Score only on the printed side, without cutting through the paper.
- Cut along the solid lines (black). Cut the glue flaps along their three free edges; the flap's base edge is a fold line.
- Glue: thick paper glue (thick PVA) or thin candle-wax-free craft glue for the long edges; the glue flaps are only 5.0 mm wide, so apply glue thinly, without overflow. For short seam pairs (under 5 mm) press with a small clip or tweezers.
- Also prepare: tweezers, toothpicks, small paper clips, a metal ruler.
- I1 (page 1) and I2 (page 2) are on two different pages; pair P169 joins them, so cut out both pages before gluing.

## Folding

Do this before gluing, within each piece. Seen from the printed side: a mountain fold (dash-dot line) rises toward you; a valley fold (evenly dashed line) dips away. Fold the large angles first, then decreasing. Lines with `angle_deg` under 3 degrees are not drawn (flat); ignore them.

| Piece | Mountain folds | Valley folds | Largest-angle lines (fold first) |
|---|---|---|---|
| I1 | 78 | 54 | E039 valley 124.3 degrees, E436 mountain 112.4, E510 mountain 110.2, E432 mountain 98.6 |
| I2 | 54 | 33 | E236 mountain 127.8, E522 mountain 110.2, E399 mountain 100.2, E402 mountain 94.8 |
| I3 | 33 | 17 | E243 valley 118.1, E445 mountain 115.0, E447 mountain 109.1, E175 mountain 105.8 |
| I4 | 11 | 10 | E520 mountain 110.2, E343 mountain 95.2, E332 mountain 88.0, E341 mountain 84.2 |
| I5 | 7 | 0 | E533 mountain 81.0, E527 mountain 35.1, E586 mountain 28.8, E532 mountain 27.0 |
| I6 | 3 | 0 | E550 mountain 80.1, E551 mountain 17.5, E548 mountain 17.5 |
| I7 | 6 | 1 | E574 mountain 157.8, E572 mountain 64.5, E568 mountain 48.8, E571 mountain 31.0 |
| I8 | 6 | 1 | E534 mountain 121.8, E544 mountain 48.7, E539 mountain 38.3, E545 mountain 31.0 |
| I9 | 4 | 1 | E557 mountain 125.3, E556 mountain 105.4, E562 mountain 30.4, E558 mountain 13.0 |
| I12 | 1 | 1 | E596 mountain 16.4, E594 valley 6.5 |
| I13 | 1 | 1 | E602 mountain 16.4, E601 valley 6.5 |
| I10, I11 | 0 | 0 | no fold lines (each piece is 2 flat faces) |

E codes appear only in `work/unfold_preview.png` and are not printed on the paper; on paper, find the lines by angle size and position in the preview. I1 (132) and I2 (87) have a large number of folds: fold them cluster by cluster, checking against the preview after each cluster.

## Gluing order

### Body A (I1, I2, I3, I4)

Start with I1 (largest area, 13024.5 mm2), then add I2 (28 pairs shared with I1), I3 (28 pairs shared with I2), I4 (13 pairs shared with I1). Form each piece on its own (edges within the piece) before joining another piece. For a pair between two pieces, "flap Ix" tells you which piece the glue flap is on.

1. Close I1 on its own: glue 59 edges within the piece, flaps on I1 itself: P010 (8.7 mm), P011 (8.2 mm), P012 (7.8 mm), P013 (13.2 mm), P014 (15.0 mm), P015 (11.3 mm), P016 (14.9 mm), P017 (15.5 mm), P018 (19.6 mm), P019 (13.7 mm), P020 (20.5 mm), P037 (5.0 mm), P039 (9.9 mm), P040 (21.0 mm), P041 (2.5 mm), P042 (8.6 mm), P043 (14.3 mm), P044 (2.4 mm), P045 (3.2 mm), P046 (9.9 mm), P047 (6.5 mm), P048 (7.6 mm), P051 (23.3 mm), P052 (5.1 mm), P077 (14.9 mm), P078 (21.4 mm), P079 (12.4 mm), P080 (20.4 mm), P103 (7.8 mm), P104 (7.7 mm), P105 (18.9 mm), P106 (8.1 mm), P107 (7.2 mm), P108 (4.2 mm), P109 (5.4 mm), P110 (8.3 mm), P111 (5.7 mm), P112 (6.7 mm), P113 (8.4 mm), P114 (5.9 mm), P115 (4.4 mm), P125 (7.7 mm), P138 (14.6 mm), P139 (15.7 mm), P140 (3.4 mm), P141 (8.6 mm), P142 (6.6 mm), P143 (6.5 mm), P144 (10.0 mm), P153 (8.8 mm), P154 (6.2 mm), P155 (5.4 mm), P156 (17.6 mm), P157 (3.0 mm), P158 (11.3 mm), P159 (8.2 mm), P160 (25.5 mm), P175 (6.6 mm), P176 (9.7 mm).
2. Close I2 on its own: 24 edges, flaps on I2: P028 (17.2 mm), P030 (20.4 mm), P031 (21.4 mm), P032 (20.5 mm), P033 (9.0 mm), P036 (3.1 mm), P069 (7.4 mm), P081 (11.2 mm), P082 (5.0 mm), P086 (5.5 mm), P098 (11.2 mm), P126 (3.2 mm), P127 (5.7 mm), P128 (3.4 mm), P129 (3.0 mm), P130 (6.6 mm), P131 (6.6 mm), P132 (10.2 mm), P133 (6.4 mm), P134 (8.8 mm), P135 (6.1 mm), P145 (8.6 mm), P146 (5.4 mm), P178 (9.7 mm).
3. Close I3 on its own: 13 edges, flaps on I3: P059 (11.6 mm), P062 (11.2 mm), P084 (13.9 mm), P088 (14.3 mm), P090 (11.3 mm), P094 (12.0 mm), P102 (9.7 mm), P148 (17.5 mm), P149 (22.8 mm), P150 (26.3 mm), P151 (20.9 mm), P152 (24.0 mm), P166 (13.0 mm).
4. Close I4 on its own: 9 edges, flaps on I4: P071 (5.9 mm), P116 (14.4 mm), P117 (18.7 mm), P121 (7.6 mm), P122 (8.3 mm), P124 (5.5 mm), P164 (5.7 mm), P165 (6.2 mm), P177 (8.4 mm).
5. Attach I2 to I1 (28 pairs). Start with the long pair P003 (32.7 mm, flap I2), then the remaining pairs: P001 (8.9 mm, flap I2), P002 (13.9 mm, flap I1), P003 (32.7 mm, flap I2), P004 (10.2 mm, flap I2), P005 (14.6 mm, flap I2), P006 (12.6 mm, flap I1), P021 (10.0 mm, flap I2), P022 (21.6 mm, flap I2), P023 (10.0 mm, flap I2), P024 (14.6 mm, flap I1), P025 (15.7 mm, flap I1), P026 (10.2 mm, flap I1), P027 (12.5 mm, flap I1), P029 (17.4 mm, flap I1), P034 (15.0 mm, flap I2), P035 (21.0 mm, flap I2), P038 (24.7 mm, flap I1), P049 (17.4 mm, flap I2), P050 (7.6 mm, flap I2), P053 (12.5 mm, flap I2), P054 (20.5 mm, flap I1), P055 (21.9 mm, flap I1), P067 (20.0 mm, flap I2), P068 (15.9 mm, flap I2), P136 (24.8 mm, flap I2, flat), P137 (10.2 mm, flap I1), P169 (26.4 mm, flap I1), P172 (25.1 mm, flap I1). Note: P169 joins two different pages (I1 on page 1, I2 on page 2); P136 is a flat pair (no fold line); P023 is an inner edge of the cut tree between these two pieces.
6. Attach I3 to I2 (28 pairs). Start with the long pair P009 (32.7 mm, flap I3), P101 (26.3 mm, flap I3), then: P007 (8.9 mm, flap I3), P008 (14.9 mm, flap I3), P009 (32.7 mm, flap I3), P056 (16.2 mm, flap I3), P057 (8.1 mm, flap I2), P058 (20.3 mm, flap I3), P060 (20.6 mm, flap I3), P061 (14.1 mm, flap I3), P063 (19.3 mm, flap I3), P064 (14.1 mm, flap I2), P065 (11.3 mm, flap I3), P066 (20.3 mm, flap I3), P083 (19.0 mm, flap I2), P085 (14.4 mm, flap I3), P087 (2.6 mm, flap I3), P092 (10.2 mm, flap I2), P093 (9.7 mm, flap I2), P095 (11.6 mm, flap I3), P096 (14.7 mm, flap I3), P097 (4.4 mm, flap I3), P099 (3.0 mm, flap I2), P100 (6.7 mm, flap I2), P101 (26.3 mm, flap I3), P147 (10.2 mm, flap I3), P167 (7.7 mm, flap I3, flat), P170 (21.0 mm, flap I2), P173 (22.8 mm, flap I3), P174 (17.5 mm, flap I3). P167 is a flat pair.
7. Attach I4 to I1 (13 pairs). Start with P070 (22.5 mm, flap I4), then: P070 (22.5 mm, flap I4), P072 (16.0 mm, flap I4), P073 (16.7 mm, flap I4), P074 (20.8 mm, flap I4, flat), P075 (13.5 mm, flap I4), P076 (15.9 mm, flap I4, flat), P118 (13.5 mm, flap I4, flat), P119 (6.4 mm, flap I1), P120 (7.6 mm, flap I1), P123 (4.4 mm, flap I4), P161 (3.7 mm, flap I4), P162 (4.6 mm, flap I4), P163 (16.5 mm, flap I4). P074, P076, P118 are flat pairs.
8. Close the ring of I1 with I3 (4 pairs), gluing the first three in this order: P168 (24.0 mm, flap I1), P171 (22.8 mm, flap I3), P089 (4.7 mm, flap I1). Leave the fourth pair P091 for last (see the next section).

### The separate bodies

9. Body B (I7), close 5 edges on its own, flaps on I7: P188 (8.1 mm), P189 (6.1 mm), P190 (8.9 mm), P191 (16.0 mm), P192 (8.0 mm). Fold E574 (157.8 degrees) tightly before gluing.
10. Body C (I8), close 5 edges on its own, flaps on I8: P179 (8.0 mm), P180 (8.1 mm), P181 (18.9 mm), P182 (12.0 mm), P183 (16.0 mm).
11. Body D (I9), close 4 edges on its own, flaps on I9: P184 (21.1 mm), P185 (18.3 mm), P186 (19.3 mm), P187 (18.4 mm).
12. I5, I6, I10, I11, I12, I13 have no glue seam pairs: just fold the lines in the table above (I5: 7 mountain folds; I6: 3; I12 and I13: 1 mountain and 1 valley each; I10 and I11 are flat) then place them in position using `work/preview_3d.png`. The seam pair data does not say which body these pieces attach to, or where; do not guess, check the preview.

## Last glue seam

Pair **P091**: the I3 edge with I1, mountain fold 102.4 degrees, 26.3 mm long, flap on I1.

Why it was chosen: P091 is the longest of the only 4 pairs joining I1 with I3, so it is the pair that closes the I1, I2, I3 ring last; the flap is on I1 (the piece that is already firmly built). The mesh is open (34 boundary edges), so there is no sealed cavity, and a hand or tweezers can usually reach in. The pair data does not say which pair is on the underside or back, so whether a hand can reach it needs a dry fit; if P091 is covered, switch to P168 (24.0 mm, flap I1) as the last pair.

## Tips

- Dry fit (no glue) each pair first to be sure the flap goes onto the right edge; the flap sits inside, and the outer edge fits flush with the cut line.
- Pairs under 5 mm (for example P041 2.5 mm, P044 2.4 mm, P087 2.6 mm) slip easily: use tweezers and apply the glue with a toothpick.
- Glue at most 3 to 4 adjacent pairs at a time, then let the glue tack for 1 minute before moving to the next cluster.
- With so many pairs: cut out all the pieces on both pages first, and match the piece ID labels (`I1`...) and pair ID labels (`P001`...) printed on the paper when joining.
- If a glue flap overlaps another face or a piece does not fit: stop, report the pair ID so it can be adjusted with `/edit-flap`, and do not cut anything more.
