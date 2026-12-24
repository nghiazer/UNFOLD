# Assembly guide: sheep

## Overview

- Number of pieces: 9 (I1 to I9), 4 A4 pages in total; number of glue seam pairs: 249; model height: 150.0 mm.
- The mesh is open and consists of 6 separate bodies: the main body is assembled from I1, I2, I3, I4 (which share seam pairs); I5, I6, I7, I8, I9 are 5 separate bodies, with no pair connecting them to the main body. The data does not say where the separate bodies attach: check `work/preview_3d.png` and then glue them directly.
- Pages: I4 and I5 to I9 on page 1, I1 on page 2, I3 on page 3, I2 on page 4.
- Warnings to know about: 3 glue flaps overlap an adjacent face (P153, P165, P168), 3 glue flaps are auto-hidden (P213, P237, P247), the normal direction of 5 open pieces was guessed (check that the printed face is the outside).

## Preparation

- Print at 100% (Actual size) with Fit to page turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Paper: 200 gsm (about 160 to 250 gsm). The model is 150.0 mm tall but has 526 faces and many narrow glue flaps (flap height is typically 2.0 mm), so use paper stiff enough yet still able to fold sharply; I5 to I9 are small pieces, and 160 gsm is still fine.
- Lightly score the fold lines with a scoring pen or the tip of a knitting needle, along a metal ruler, before cutting out. Score on the printed side for valley folds; for mountain folds score on the back, or score lightly and then trial-fold. For small angles (under 20°) only a very light score is needed.
- Cut along the solid black lines; cut the glue flaps along the thin light lines. Cut the small pieces (I6 to I9) with a pointed knife.
- Glue: gel paper glue or thick PVA, applied thinly with a toothpick onto the glue flap, holding with a clip for 10 to 20 seconds per edge. The 2.0 mm glue flaps are very narrow: use little glue so it does not ooze onto the printed face.
- The printout shows the pair IDs (P…) and piece IDs (I…); edge IDs (E…) appear only in the preview, so the Folding section gives only counts and angles.

## Folding

A total of 408 visible fold lines: 325 mountain folds (dash-dot line), 83 valley folds (evenly dashed line). Seen from the printed side: a mountain fold rises toward you, a valley fold dips away. Finish folding each piece before gluing; do the large angles first, the small angles after.

| Piece | Fold lines | Mountain | Valley | Largest angle (degrees) | Lines of 60° or more |
|---|---|---|---|---|---|
| I1 | 118 | 98 | 20 | 61.1 | 1 |
| I2 | 46 | 44 | 2 | 39.0 | 0 |
| I3 | 100 | 71 | 29 | 102.8 | 1 |
| I4 | 36 | 29 | 7 | 113.2 | 1 |
| I5 | 76 | 55 | 21 | 87.9 | 4 |
| I6 | 10 | 9 | 1 | 100.2 | 5 |
| I7 | 11 | 9 | 2 | 100.2 | 4 |
| I8 | 6 | 5 | 1 | 96.3 | 4 |
| I9 | 5 | 5 | 0 | 100.6 | 4 |

Order within each piece: (1) the lines of 60° or more, (2) the lines from 20° to under 60°, (3) the remaining lines (with a light hand; the flat threshold is 3.0°). Fold lines below this threshold are not drawn.
The seam pairs also have their own fold type (mountain/valley/flat, with the angle in the tables below): fold the glue flaps before gluing, while the fold of the pair forms when the two edges are brought together.

## Gluing order

Start with I1 (largest area, 12090.5 mm², page 2). Add, one at a time, the neighbouring piece that shares the most pairs with what is already built: I3 (73 pairs shared with I1), then I4 (24 pairs with I3, 2 with I1), then I2 (25 pairs with I4, 9 with I1). Glue the edges within a single piece before attaching the piece to the cluster.
1. **Close I1 internally** (32 pairs). Glue the edges within the same piece so I1 becomes a block first.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P172 | I1 with I1 | I1 | 22.9 | mountain 20.7° |  |
   | P179 | I1 with I1 | I1 | 22.6 | mountain 23.4° |  |
   | P157 | I1 with I1 | I1 | 21.5 | mountain 31.4° |  |
   | P153 | I1 with I1 | I1 | 20.6 | mountain 27.1° | flap overlaps adjacent face, trim |
   | P158 | I1 with I1 | I1 | 19.2 | mountain 17.1° |  |
   | P173 | I1 with I1 | I1 | 18.4 | mountain 20.5° |  |
   | P165 | I1 with I1 | I1 | 10.3 | mountain 8.3° | flap overlaps adjacent face, trim |

   The remaining pairs (4.2 to 17.6 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I1: P082, P083, P085, P087, P088, P090, P091, P092, P093, P094, P095, P096, P151, P152, P167, P169, P178, P183, P187, P188, P189, P191, P192, P193, P194

2. **Close I3 internally** (14 pairs).

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P034 | I3 with I3 | I3 | 18.9 | mountain 38.0° |  |
   | P032 | I3 with I3 | I3 | 18.7 | valley 15.7° |  |
   | P106 | I3 with I3 | I3 | 17.9 | flat 0.9° |  |
   | P168 | I3 with I3 | I3 | 17.5 | mountain 23.3° | flap overlaps adjacent face, trim |
   | P161 | I3 with I3 | I3 | 16.8 | mountain 25.4° |  |
   | P100 | I3 with I3 | I3 | 16.4 | mountain 9.4° |  |
   | P213 | I3 with I3 | - | 5.8 | mountain 29.8° | no flap, glue edge to edge |

   The remaining pairs (7.4 to 16.2 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I3: P033, P105, P107, P114, P200, P202, P214

3. **Attach I3 to I1** (73 pairs). The longest, flat pair (P171) serves as the guide line; glue from the long pairs to the short pairs.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P171 | I3 with I1 | I1 | 24.0 | flat 1.0° |  |
   | P181 | I1 with I3 | I3 | 19.6 | mountain 23.7° |  |
   | P185 | I1 with I3 | I3 | 18.6 | mountain 24.5° |  |
   | P180 | I1 with I3 | I3 | 18.2 | mountain 24.7° |  |
   | P212 | I3 with I1 | I3 | 17.4 | valley 17.9° |  |
   | P070 | I3 with I1 | I3 | 17.3 | mountain 31.7° |  |

   The remaining pairs (3.3 to 17.3 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I1: P035, P036, P080, P081, P084, P101, P115, P116, P121, P130, P133, P135, P136, P137, P138, P141, P142, P143, P154, P160, P166, P176, P186, P201, P208, P209, P210, P215
   - flap on I3: P078, P079, P089, P097, P117, P118, P119, P120, P122, P123, P124, P125, P126, P127, P128, P129, P131, P132, P134, P139, P140, P150, P155, P156, P159, P177, P182, P190, P195, P196, P199, P203, P205, P206, P207, P211, P216, P217, P218

4. **Attach I4 to I3** (24 pairs).

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P031 | I4 with I3 | I4 | 25.1 | flat 0.7° |  |
   | P071 | I3 with I4 | I4 | 24.2 | valley 16.4° |  |
   | P068 | I4 with I3 | I4 | 20.5 | flat 1.6° |  |
   | P049 | I4 with I3 | I4 | 17.7 | mountain 24.0° |  |
   | P098 | I4 with I3 | I4 | 17.4 | valley 83.1° |  |
   | P055 | I4 with I3 | I4 | 15.9 | mountain 21.5° |  |

   The remaining pairs (6.8 to 15.4 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I3: P029, P061, P073, P074, P075, P077, P108
   - flap on I4: P030, P067, P072, P076, P086, P099, P109, P110, P113, P184, P204

5. **Attach I4 to I1** (2 pairs).

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P069 | I4 with I1 | I1 | 30.6 | flat 1.2° |  |
   | P147 | I1 with I4 | I1 | 17.7 | mountain 14.6° |  |

6. **Close I2 internally** (15 pairs).

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P042 | I2 with I2 | I2 | 25.8 | mountain 38.4° |  |
   | P027 | I2 with I2 | I2 | 23.0 | flat 0.8° |  |
   | P063 | I2 with I2 | I2 | 22.6 | mountain 13.0° |  |
   | P044 | I2 with I2 | I2 | 22.5 | mountain 34.4° |  |
   | P056 | I2 with I2 | I2 | 20.2 | mountain 28.7° |  |
   | P059 | I2 with I2 | I2 | 18.9 | mountain 18.8° |  |

   The remaining pairs (14.4 to 18.7 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I2: P038, P041, P043, P045, P047, P051, P052, P053, P058

7. **Attach I2 to I1** (9 pairs).

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P149 | I2 with I1 | I1 | 25.8 | mountain 15.6° |  |
   | P164 | I1 with I2 | I1 | 25.8 | mountain 37.7° |  |
   | P175 | I1 with I2 | I2 | 20.2 | mountain 23.2° |  |
   | P162 | I1 with I2 | I1 | 18.7 | mountain 23.2° |  |
   | P174 | I2 with I1 | I1 | 17.7 | mountain 19.8° |  |
   | P170 | I1 with I2 | I2 | 17.7 | mountain 38.9° |  |

   The remaining pairs (12.4 to 14.4 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I2: P163
   - flap on I1: P197, P198

8. **Attach I2 to I4 (except P148)** (24 pairs). Leave P148, the last glue seam.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P057 | I2 with I4 | I2 | 27.3 | valley 5.1° |  |
   | P040 | I2 with I4 | I2 | 27.1 | mountain 18.5° |  |
   | P025 | I4 with I2 | I4 | 25.0 | flat 0.6° |  |
   | P048 | I2 with I4 | I2 | 24.9 | flat 2.3° |  |
   | P144 | I2 with I4 | I2 | 23.4 | flat 1.9° |  |
   | P028 | I2 with I4 | I2 | 22.1 | flat 2.0° |  |

   The remaining pairs (7.2 to 21.3 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I4: P026, P037, P046, P050, P102, P103, P104, P146
   - flap on I2: P039, P054, P060, P062, P064, P065, P066, P111, P112, P145

9. **Close I5 (separate body, page 1)** (31 pairs). No pair connects to another piece.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P238 | I5 with I5 | I5 | 12.5 | mountain 42.0° |  |
   | P248 | I5 with I5 | I5 | 8.1 | mountain 51.2° |  |
   | P240 | I5 with I5 | I5 | 7.4 | valley 8.4° |  |
   | P232 | I5 with I5 | I5 | 7.1 | mountain 57.1° |  |
   | P221 | I5 with I5 | I5 | 6.7 | mountain 4.3° |  |
   | P222 | I5 with I5 | I5 | 6.4 | mountain 19.5° |  |
   | P237 | I5 with I5 | - | 4.9 | mountain 36.7° | no flap, glue edge to edge |
   | P247 | I5 with I5 | - | 2.3 | mountain 18.4° | no flap, glue edge to edge |

   The remaining pairs (0.5 to 6.4 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I5: P219, P220, P223, P224, P225, P226, P227, P228, P229, P230, P231, P233, P234, P235, P236, P239, P241, P242, P243, P244, P245, P246, P249

10. **Close I6 (separate body, page 1)** (8 pairs). No pair connects to another piece.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P004 | I6 with I6 | I6 | 17.6 | mountain 99.5° |  |
   | P006 | I6 with I6 | I6 | 16.0 | mountain 71.8° |  |
   | P007 | I6 with I6 | I6 | 12.7 | mountain 88.3° |  |
   | P008 | I6 with I6 | I6 | 10.7 | mountain 86.5° |  |
   | P002 | I6 with I6 | I6 | 10.6 | mountain 94.9° |  |
   | P005 | I6 with I6 | I6 | 9.9 | mountain 16.8° |  |

   The remaining pairs (5.8 to 7.2 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I6: P001, P003

11. **Close I7 (separate body, page 1)** (8 pairs). No pair connects to another piece.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P016 | I7 with I7 | I7 | 16.7 | mountain 99.5° |  |
   | P014 | I7 with I7 | I7 | 16.0 | mountain 71.8° |  |
   | P020 | I7 with I7 | I7 | 15.8 | mountain 92.2° |  |
   | P018 | I7 with I7 | I7 | 12.7 | mountain 88.3° |  |
   | P013 | I7 with I7 | I7 | 10.7 | mountain 71.3° |  |
   | P015 | I7 with I7 | I7 | 10.6 | mountain 94.9° |  |

   The remaining pairs (7.2 to 7.2 mm long; look up the length of each pair with `project.py show sheep <P…>`):
   - flap on I7: P017, P019

12. **Close I8 (separate body, page 1)** (4 pairs). No pair connects to another piece.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P023 | I8 with I8 | I8 | 20.9 | mountain 97.6° |  |
   | P022 | I8 with I8 | I8 | 7.2 | mountain 82.7° |  |
   | P024 | I8 with I8 | I8 | 7.2 | mountain 83.3° |  |
   | P021 | I8 with I8 | I8 | 5.8 | mountain 80.5° |  |

13. **Close I9 (separate body, page 1)** (4 pairs). No pair connects to another piece.

   | Pair | Joins | Flap on | Length (mm) | Fold | Notes |
   |---|---|---|---|---|---|
   | P010 | I9 with I9 | I9 | 24.7 | mountain 68.5° |  |
   | P011 | I9 with I9 | I9 | 21.2 | mountain 93.3° |  |
   | P012 | I9 with I9 | I9 | 7.2 | mountain 83.6° |  |
   | P009 | I9 with I9 | I9 | 5.8 | mountain 80.5° |  |

14. **Last glue seam: P148** (see the next section).


## Last glue seam

- Pair **P148**: I2 with I4, 34.5 mm long (the longest pair between I2 and I4), flat fold 2.3° meaning nearly flat, so it is a straight line, glued in one go without bending. The glue flap is on I4, 5.0 mm high, with nothing overlapping it.
- Why it was chosen: it is long, straight, and at the very last step only the two pieces I2 and I4 remain to be closed. The mesh is open, so you can reach through the open boundary to press the edge from the inside. The data has no 3D coordinates to confirm the underside/back position, so before gluing check `work/preview_3d.png`: if P148 lies in a cavity you cannot reach into, switch to P069 (I1 with I4, 30.6 mm, flat 1.2°) or P031 (I3 with I4, 25.1 mm, flat 0.7°) as the last seam.
- How to glue: apply glue to the glue flap, bring the edges together from one end to the other, press with a finger or a pen barrel from the outside; hold for 20 seconds.

## Tips

- Glue flaps overlapping an adjacent face (FLAP_OVERLAP): trim with scissors before gluing, cutting off the part of the flap that lies over the adjacent face and keeping the part that does not overlap.
  - P153: flap on I1, edge 20.6 mm long, overlap 19.7 mm² on face 10.
  - P165: flap on I1, edge 10.3 mm long, overlap 14.5 mm² on face 23.
  - P168: flap on I3, edge 17.5 mm long, overlap 14.0 mm² on face 119.
- Auto-hidden glue flaps (FLAP_AUTO_HIDDEN, edge too short): there is no flap; glue edge to edge or use clear tape on the back.
  - P213: I3, 5.8 mm long.
  - P237: I5, 4.9 mm long.
  - P247: I5, 2.3 mm long.
- To get a flap on the hidden pairs, run `/edit-flap sheep show <P…>` then `/pack` and `/export-pattern` again; not needed if you can use tape.
- The printed face is the outside. Check the guessed-direction inside face on 5 open pieces (ORIENTATION_GUESSED) with `work/preview_3d.png` (the orange face is the inside) before cutting.
- Dry fit (no glue) each cluster to check the fit, especially I1 with I3 (73 pairs).
- Open pieces hold their shape poorly: rest the cluster on a round form (for example a cup) while the glue dries.
