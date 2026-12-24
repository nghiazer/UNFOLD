# Assembly guide: bunny

## Overview

- 6 pieces (islands), 2 A4 pages, 277 glue seam pairs (`P001`-`P277`), 542 faces, model height 150.0 mm.
- The mesh consists of **3 separate bodies**, with no glue pair between them:
  - Body A: I1, I3, I4, I6 (joined by 96 shared pairs; the main body, I1 has the largest area, 6233.1 mm²).
  - Body B: I2, a single piece (30 pairs, 5905.4 mm²).
  - Body C: I5, a single piece (7 pairs, a long thin bar, 23.0 x 226.7 mm when unfolded flat).
- Position on the pages: page 1 has I2, I3, I4, I6; page 2 has I1, I5.
- The data does not say which body is the character and which is the weapon; check against `work/preview_3d.png` before joining them.
- 69 glue flaps are under 3.0 mm high (`TINY_FLAP` warning), marked `*` in the lists below. QA: passed, 0 errors.

## Preparation

- Paper: 180-200 gsm. The model is 150.0 mm tall (small) but has 542 small faces and 412 fold lines; paper above 200 gsm makes the small glue flaps hard to fold. Bodies B and C have wide flat faces, so prefer 200 gsm.
- Print `output/pattern.pdf` at **100%** (Actual size) with Fit to page turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Lightly score the fold lines with a dried-out pen or the spine of a knife, along a ruler, without cutting through. Cut along the solid black lines, including all three free edges of the glue flaps.
- Glue: thick PVA (white glue), dabbed with a toothpick in a thin layer; hold with tweezers for 5-10 seconds. For flaps < 2 mm use fast-drying gel glue.
- Tools: small utility knife, tweezers, toothpicks, metal ruler, cutting mat.
- I2 has a sharp 7.0° corner (`NARROW_CORNER`); cut it with the tip of a knife, not scissors.

## Folding

Fold **before gluing**, within each piece, **largest angles first**. Seen from the printed side: a valley fold (evenly dashed line) dips away; a mountain fold (dash-dot line) rises toward the viewer. Visible fold lines (`show folds`): 279 mountain + 133 valley = 412.

| Piece | Mountain folds | Valley folds | 3 largest angles (edge ID, type, angle, length mm) |
|---|---|---|---|
| I1 | 103 | 52 | E337 valley 121.1° 11.2; E435 valley 109.5° 6.3; E069 mountain 106.3° 18.5 |
| I2 | 13 | 7 | E557 mountain 170.0° 21.3; E541 mountain 163.3° 30.4; E528 mountain 94.5° 6.1 |
| I3 | 82 | 41 | E226 valley 143.7° 6.3; E059 valley 117.6° 7.6; E298 mountain 102.5° 5.0 |
| I4 | 64 | 25 | E720 mountain 145.7° 8.6; E722 mountain 128.1° 16.9; E735 mountain 116.6° 15.9 |
| I5 | 5 | 0 | E611 mountain 90.0° 107.4; E605 mountain 90.0° 4.6; E622 mountain 90.0° 4.6 |
| I6 | 12 | 8 | E744 valley 68.0° 3.7; E765 mountain 45.5° 10.5; E669 mountain 45.3° 10.5 |

- The printout does not show edge IDs (`E…`); the IDs above are only for matching against `work/unfold_preview.png`. On paper, tell them apart by line style.
- The base of each glue flap is also a fold line: fold the flap the same way as the fold line of its pair (the pairs have 232 mountain, 41 valley, 4 flat). The 4 flat pairs (P192, P193, P195, P196, all on I2) have no fold line, only the flap is folded.

## Gluing order

Convention: `P… length` is in mm; `*` = flap under 3.0 mm. In each step glue the long pairs first and the short pairs after; glue each pair by the `P…` label printed on both edges. Each pair has exactly one flap, and the text says which piece the flap is on.

**Body A (I1, I3, I4, I6).** Start with I1 because it has the largest area, then add the neighbouring piece that shares the most pairs with what is already built (I3: 51 pairs, then I4: 19 pairs, last I6: 26 pairs).

1. **I1: glue the edges within I1 itself** (70 pairs) This forms the base block.
   - Flaps on I1 (70 pairs, ID then length in mm): P118 21.4; P044 19.4; P147 17.0; P148 16.9; P123 16.2; P152 16.1; P151 16.0; P134 15.0; P127 14.9; P133 14.6; P104 12.7; P024 12.4; P079 12.1*; P013 11.6; P131 11.6; P119 11.2; P130 11.0; P026 10.9; P045 10.8; P106 10.7; P071 10.6; P068 10.0; P033 9.8; P011 9.7*; P096 9.7; P093 9.7; P094 9.6; P095 9.5; P046 9.5; P034 9.3; P115 8.8; P091 8.8; P009 8.0; P087 7.9; P150 7.8; P149 7.7; P080 7.6; P027 7.5; P082 7.5; P035 7.2; P117 7.1; P037 7.0; P085 6.4; P084 6.2; P036 6.1; P070 6.0; P088 5.8; P124 5.5; P047 5.5; P129 5.4; P105 5.3; P012 5.1; P032 4.9*; P016 4.8*; P017 4.8*; P025 4.7*; P092 4.7*; P107 4.5*; P069 4.5*; P052 4.4*; P089 4.3*; P146 4.2*; P145 4.1*; P097 3.9*; P090 3.4*; P099 3.2*; P098 3.0*; P010 2.4*; P086 1.7*; P083 1.5*
2. **I3: glue the edges within I3 itself** (43 pairs)
   - Flaps on I3 (43 pairs, ID then length in mm): P077 17.0; P078 17.0; P271 16.9; P102 16.2; P103 16.1; P059 14.9; P067 13.8; P153 13.5; P272 13.1; P063 12.5; P066 12.3; P064 12.1; P051 11.5; P139 10.6; P169 9.9; P170 9.7*; P172 9.6; P171 9.5; P112 8.7; P270 8.6; P155 8.3; P157 8.2; P113 8.1; P162 7.9; P101 7.8; P100 7.7; P049 7.4; P216 6.9; P156 6.8; P154 6.7; P159 6.2; P164 6.0; P122 6.0; P163 5.9; P222 5.8; P061 5.3; P275 5.0; P075 4.3*; P076 4.2*; P168 3.7*; P174 3.5*; P173 3.0*; P158 1.5*
3. **Attach I3 to I1** (51 pairs) Start with the longest pair `P020` (valley 102.3°); the small pairs after.
   - Flaps on I1 (21 pairs, ID then length in mm): P019 17.7; P022 15.7; P023 14.0; P031 13.3; P138 13.1; P062 12.7; P021 10.5; P053 10.1; P060 8.9; P073 8.7; P166 8.0; P128 8.0; P029 7.6*; P120 6.8; P160 6.5; P039 5.8; P114 5.6; P109 4.7*; P072 4.6*; P165 3.3*; P161 1.4*
   - Flaps on I3 (30 pairs, ID then length in mm): P020 22.3; P126 17.1; P050 15.0; P058 14.8; P121 12.9; P132 12.3; P055 12.2; P125 12.1; P057 10.9; P074 10.4; P065 10.2; P110 9.8; P108 8.6; P043 8.3; P054 7.7; P111 7.6; P028 7.3; P081 6.8; P137 6.6; P038 6.2; P030 6.1; P056 5.9; P015 5.7; P014 5.6; P167 5.2; P136 5.0; P135 4.9*; P042 4.6*; P048 4.1*; P018 2.8*
4. **I4: glue the edges within I4 itself** (31 pairs)
   - Flaps on I4 (31 pairs, ID then length in mm): P220 20.4; P245 13.3; P246 13.1; P223 10.3; P249 9.8; P241 9.7*; P239 9.4*; P140 9.2; P219 8.8; P247 8.7; P252 8.7*; P242 8.0; P006 7.8; P218 7.4; P217 7.2; P232 6.3*; P008 5.7; P005 5.7; P235 5.5; P236 5.4; P248 5.0; P212 5.0; P237 4.9*; P238 4.6*; P240 4.1*; P231 4.1*; P003 4.1*; P251 4.0*; P233 3.3*; P250 2.1*; P234 1.6*
5. **Attach I4 to I3 and I1** (19 pairs) Glue the 16 I3-I4 pairs first (P276 is the longest, mountain 116.9°), then the 3 I1-I4 pairs (P040, P041, P116).
   - Flaps on I1 (2 pairs, ID then length in mm): P041 5.6; P116 5.3
   - Flaps on I3 (4 pairs, ID then length in mm): P277 9.9*; P256 9.3; P007 8.8; P257 7.2
   - Flaps on I4 (13 pairs, ID then length in mm): P276 16.3; P274 10.0; P001 7.7; P221 7.2; P002 7.2; P143 7.1; P243 6.7; P040 5.6; P141 5.2; P213 4.9*; P144 4.6*; P142 4.6*; P004 4.1*
6. **Attach I6 to I3** (3 pairs) Only 3 pairs; they position I6.
   - Flaps on I3 (2 pairs, ID then length in mm): P253 6.9; P215 4.9*
   - Flaps on I6 (1 pair, ID then length in mm): P273 13.5
7. **Attach I6 to I4, except the last pair** (22 pairs) Glue in turn from long to short pairs; leave `P255` for later.
   - Flaps on I4 (10 pairs, ID then length in mm): P268 9.3; P262 6.1; P260 5.3; P229 5.3; P265 4.9*; P259 4.6*; P244 3.9*; P230 3.9*; P263 3.3*; P225 2.8*
   - Flaps on I6 (12 pairs, ID then length in mm): P227 11.9; P269 10.0; P267 9.7; P254 9.5; P214 8.1; P228 6.0; P258 5.6; P226 5.6; P264 5.4; P266 4.1*; P261 4.1*; P224 2.8*
8. **Last glue seam of body A: `P255`** (I4-I6, 19.4 mm, flap on I6, mountain fold 72.7°); see the "Last glue seam" section.

**Body B (I2).** One piece; no neighbouring pieces. Glue 29 pairs first, `P195` last.

9. **I2: glue the edges within the piece** (29 pairs) The 90° pairs (P176, P178, P179, P181, P197, P198...) first to raise the block; the three pairs folded to nearly 170° (P184, P189, P194) are sharp edges, fold them carefully before gluing.
   - Flaps on I2 (29 pairs, ID then length in mm): P193 28.4; P196 28.3; P192 25.5; P189 21.0; P194 21.0; P184 20.1; P200 19.5; P201 19.5; P203 18.9; P182 16.1; P183 16.1; P185 15.3; P186 15.3; P202 15.2; P191 13.1; P190 13.1; P176 12.5; P178 12.5; P197 12.5; P198 12.5; P179 12.5; P181 12.5; P187 11.9; P188 11.9; P204 11.1; P175 7.7; P177 7.7; P199 6.9; P180 6.1
10. **Last glue seam of body B: `P195`** (I2, 28.5 mm, flap on I2, flat 1.0°).

**Body C (I5).** A long bar, one piece.

11. **I5: short pairs then the long pair** (6 pairs) Short pairs (P206-P210, 4.6 mm, flap 2.8 mm) first; `P211` (107.4 mm) after; leave `P205`.
   - Flaps on I5 (6 pairs, ID then length in mm): P211 107.4; P206 4.6*; P207 4.6*; P208 4.6*; P209 4.6*; P210 4.6*
12. **Last glue seam of body C: `P205`** (I5, 107.4 mm, flap on I5, mountain fold 90.0°).

13. **Joining the three bodies:** no `P…` pair connects A, B, C, so there are no figures for the joining edges. Position them using `work/preview_3d.png`, then glue the contact points with gel glue, holding for 30 seconds. Do not guess the joining position.

## Last glue seam

- **Body A: `P255`** (I4-I6, 19.4 mm, mountain fold 72.7°, flap on I6). Why: I6 is the smallest piece (517.3 mm²) so the gap still open at the end is the smallest, and P255 is the longest of the 23 I4-I6 pairs (fold 72.7°, not too sharp). The model is closed, so the last flap sits inside the cavity: apply glue to the flap first, slip the flap into the gap, then press from outside with a toothpick or tweezers.
- The data has no 3D coordinates, so it is not known whether P255 is on the underside or the back. Check `work/preview_3d.png`; if P255 is on the visible front, switch the last seam to a long pair on the underside or back, candidates: `P020` (I1-I3, 22.3 mm, valley 102.3°, flap on I3) or `P118` (I1, 21.4 mm, valley 84.0°). In that case glue `P255` at step 7 and keep the chosen pair as the last pair of body A.
- **Body B: `P195`** (28.5 mm, flat). The longest on I2, with no fold line so it is straight and easy to press.
- **Body C: `P205`** (107.4 mm, angle 90.0°). The longest and straight; the 5.0 mm flap is wider than the bar's 4.6 mm short edge, so trim the flap shorter if it gets in the way.

## Tips

- Small glue flaps (`*`, 69 pairs): glue with tweezers, glue dabbed with a toothpick. Under 2.0 mm (16 pairs: P010 1.5, P018 1.7, P083 0.9, P086 1.0, P098 1.8, P099 1.9, P158 0.9, P161 0.9, P173 1.8, P224 1.7, P225 1.7, P233 2.0, P234 1.0, P239 1.4, P250 1.3, P263 2.0 mm): glue a thin strip of paper on the inside in place of the flap, or glue edge to edge.
- 22 short edges under 3 mm (`SHORT_EDGE`) and 28 pairs missing a label on one side (`PAIR_HALF_LABELED`). The missing labels are at: P137, P141, P229, P261, P262, P263, P264, P265, P266, P069, P085, P097, P099, P115, P171 (15/28 pairs listed by QA); find the others by the label on the other side.
- Fold all the lines within each piece before gluing any pair; they are hard to refold after gluing.
- Dry fit (no glue) each group of pairs to check the flap direction, then apply glue.
- The model has 3 separate bodies; build body A first to get a size reference when joining.
- Let the glue dry 1-2 minutes between steps, especially after the 51 I1-I3 pairs.
