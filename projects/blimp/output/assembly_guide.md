# Assembly guide: blimp

## Overview

- 9 pieces (islands) on 2 A4 pages, 158 glue seam pairs (`P001`-`P158`), model height 150.0 mm.
- The open mesh consists of **8 separate bodies**: the airship envelope (assembled from `I1` on page 1 and `I2` on page 2) and 7 secondary bodies `I3`, `I4`, `I5`, `I6`, `I7`, `I8`, `I9`. `I1` and `I2` are one body split in two because of the paper size, so they must be glued back together (26 shared pairs).
- `I3`, `I4`, `I5` are identical (906.7 mm² each); `I8` and `I9` are identical (315.0 mm² each). Identify them by the `I…` labels printed on the sheet.
- Page 1: `I1`, `I3`, `I4`, `I6`, `I7`, `I8`, `I9`. Page 2: `I2`, `I5`.
- Warnings from the data: `OPEN_MESH` (46 boundary edges, 6 open loops), so the model is not fully closed; `MULTIPLE_BODIES` (8 bodies). The data has **no seam pair connecting a secondary body to the airship envelope**, so there is no `P…` ID for the body-joining step (see the "Joining the bodies" section).
- Glue flaps: 158 flaps, none hidden, none overlapping (`overlaps` empty). There are 36 pairs with a `flat` fold (angle under 3.0°), on `I3`, `I4`, `I5`.

## Preparation

- Print at **100%** (Actual size) with "Fit to page" turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Use 200 gsm paper for the whole set (between the 160-200 gsm of a small model and the 200-250 gsm of a model with many faces; the model is 150.0 mm tall, and the airship envelope is the largest sheet, 184.5 x 252.6 mm). For a stiffer envelope use 220-250 gsm for pages 1-2 of that body; keep the small secondary bodies at 160-200 gsm so they fold easily.
- Cut along the solid black lines. Also cut the three free edges of each glue flap (thin light lines); the flap's base edge is a fold line.
- Lightly score the fold lines with a dried-out pen or a blunt point, using a metal ruler, on the printed side, without cutting through the paper.
- Glue: thick PVA white glue, applied thinly with a toothpick. Use tweezers for the short pairs: `P069` (1.2 mm), `P075`, `P085`, `P097`, `P099` (1.4 mm), and the 3.4 mm pairs of `I8`/`I9`.
- Hold temporarily with small paper clips, or hold each edge for 10-15 seconds.

## Folding

Do this before gluing, on each piece, **largest angles first**. Seen from the printed side: a **mountain fold** (dash-dot line) rises toward you, a **valley fold** (evenly dashed line) dips away. Also fold the base of the glue flaps. Figures from `show folds` (170 visible lines: 156 mountain, 14 valley):

| Piece | Page | Mountain folds | Valley folds | Largest angle (mountain / valley) |
|---|---|---|---|---|
| `I1` | 1 | 43 | 0 | 44.8° (`E031`) / none |
| `I2` | 2 | 19 | 0 | 44.8° (`E016`) / none |
| `I3` | 1 | 14 | 0 | 92.2° (`E533`) / none |
| `I4` | 1 | 14 | 0 | 92.2° (`E384`) / none |
| `I5` | 2 | 14 | 0 | 91.3° (`E418`) / none |
| `I6` | 1 | 16 | 5 | 77.9° (`E179`) / 10.5° (`E267`) |
| `I7` | 1 | 6 | 1 | 94.5° (`E215`) / 23.6° (`E272`) |
| `I8` | 1 | 15 | 4 | 129.3° (`E308`) / 107.4° (`E322`) |
| `I9` | 1 | 15 | 4 | 129.3° (`E210`) / 107.4° (`E237`) |

- The airship envelope (`I1`, `I2`) has only mountain folds with small angles (a gentle curve): fold lightly, do not crease sharply.
- `I8`, `I9` have angles of 107.4° and 129.3°: fold them really tight before gluing.
- To see each line: `project.py show blimp folds`.

## Gluing order

Build each body separately, the larger bodies first: the airship envelope, then `I3`, `I4`, `I5`, `I6`, `I7`, `I8`, `I9`. Within each body, glue the large fold angles first and leave the longest, straightest pair for last. Lengths are rounded to 0.1 mm. "Flap: I1" means the glue flap is on piece `I1`: apply glue to the flap and press it onto the edge of the pair.

### A. Airship envelope

**A1. Close `I1` on its own** (24 pairs, all flaps on `I1`, all mountain folds):
1. `P004`, `P030`, `P033`, `P034`: 27.8 mm, 44.8°.
2. `P003`, `P012`, `P023`, `P052`: 24.9 mm, 42.7°.
3. `P017`, `P027`: 20.0 mm, 36.0°.
4. `P046`: 23.3 mm, 32.5°.
5. `P018`, `P022`: 11.2 mm, 31.7°.
6. `P047`, `P056`: 8.1 mm, 25.0°.
7. `P029`: 20.7 mm, 18.1°.
8. `P053`, `P055`: 11.3 mm, 16.6°; `P057`: 15.7 mm, 16.6°.
9. `P011`, `P024`, `P040`, `P051`: 27.1 mm, 12.6°.
10. `P041`: 29.3 mm, 11.1°.

**A2. Close `I2` on its own** (8 pairs, flaps on `I2`, mountain folds):
11. `P005`, `P035`: 27.8 mm, 44.8°.
12. `P021`, `P036`, `P045`: 24.9 mm, 42.7°.
13. `P015`: 20.7 mm, 18.1°.
14. `P037`: 27.1 mm, 12.6°.
15. `P006`: 29.3 mm, 11.1°.

**A3. Join `I1` to `I2`** (26 pairs, `I1` to `I2`, all mountain folds). Glue in this order; the flap is on the piece named in parentheses:
16. `P001`, `P002`, `P007` (flap `I2`), `P010` (flap `I1`): 27.8 mm, 44.8°.
17. `P014` (flap `I2`); `P008`, `P025`, `P031`, `P038`, `P049` (flap `I1`): 24.9 mm, 42.7°.
18. `P013`, `P019`, `P028`, `P032`: flap `I2`, 20.0 mm, 36.0°.
19. `P044` (flap `I2`), `P050` (flap `I1`): 23.3 mm, 32.5°.
20. `P016`, `P020`, `P058`: flap `I2`, 11.2 mm, 31.7°.
21. `P042` (flap `I2`); `P043`, `P048`, `P054` (flap `I1`): 8.1 mm, 25.0°.
22. `P039`: flap `I2`, 20.7 mm, 24.8°.
23. `P026`: flap `I1`, 27.1 mm, 12.6°.
24. `P009`: flap `I1`, 29.3 mm, 11.1°. This is the **last glue seam of the envelope** (see "Last glue seam").

### B. Secondary bodies

**B1. `I3`** (18 pairs, flaps on `I3`; page 1):
25. Mountain folds close to 90°: `P155` (5.6 mm, 92.2°); `P157`, `P158` (7.9 mm, 91.2°); `P154` (9.4 mm, 90.2°); `P145`, `P149` (5.6 mm, 87.3°).
26. `flat` pairs (angle under 3.0°), from short to long: `P153` (4.8 mm), `P152` (6.9 mm), `P140`, `P142` (7.3 mm), `P141`, `P143` (7.5 mm), `P156` (7.9 mm), `P146`, `P148` (8.7 mm), `P147`, `P151` (8.8 mm).
27. Last, `P150` (10.5 mm, flat).

**B2. `I4`** (18 pairs, flaps on `I4`; page 1):
28. Mountain folds: `P112` (5.6 mm, 92.2°); `P109`, `P110` (7.9 mm, 91.2°); `P121` (9.4 mm, 90.2°); `P125`, `P126` (5.6 mm, 87.3°).
29. `flat` pairs: `P117`, `P118` (4.8 mm), `P122` (6.9 mm), `P105` (7.3 mm), `P106`, `P115` (7.5 mm), `P116` (7.9 mm), `P113` (8.5 mm), `P107`, `P114` (8.7 mm), `P111` (8.8 mm).
30. Last, `P108` (8.8 mm, flat; as long as `P111`, the longest in the `flat` group of `I4`).

**B3. `I5`** (18 pairs, flaps on `I5`; page 2):
31. Mountain folds: `P132`, `P139` (5.6 mm, 92.2°); `P131`, `P138` (7.9 mm, 91.2°); `P144` (9.4 mm, 90.2°); `P135` (5.6 mm, 87.3°).
32. `flat` pairs: `P133`, `P137` (4.8 mm), `P134` (6.9 mm), `P119` (7.3 mm), `P120`, `P124` (7.5 mm), `P123` (8.5 mm), `P127`, `P128` (8.7 mm), `P129`, `P130` (8.8 mm).
33. Last, `P136` (10.5 mm, flat).

**B4. `I6`** (9 pairs, flaps on `I6`; page 1):
34. `P079` (5.7 mm, mountain 65.5°); `P061` (8.7 mm, mountain 50.8°); `P086` (9.1 mm, mountain 49.5°); `P060`, `P081` (3.9 mm, mountain 46.5°); `P059` (7.0 mm, mountain 43.5°); `P065` (6.2 mm, **valley** 6.8°).
35. Last, `P068`, `P082` (13.4 mm, mountain 46.5°).

**B5. `I7`** (5 pairs, flaps on `I7`; page 1):
36. `P080`, `P087` (15.1 mm, mountain 92.5°); `P069` (1.2 mm, mountain 42.7°, use tweezers); `P070` (10.8 mm, **valley** 24.8°).
37. Last, `P088` (15.1 mm, mountain 87.5°).

**B6. `I8`** (16 pairs, flaps on `I8`; page 1):
38. `P094`, `P095`, `P096`: 4.8 mm, mountain 129.3°.
39. `P101`, `P102`, `P103`, `P104`: 3.4 mm, **valley** 107.4°.
40. `P091`, `P092`, `P093`: 9.5 mm, mountain 71.6°; `P100`: 8.6 mm, mountain 68.8°.
41. `P089`: 3.6 mm, mountain 46.2°; `P090`: 3.4 mm, mountain 42.3°; `P097`, `P099`: 1.4 mm, **valley** 37.8°.
42. Last, `P098` (9.5 mm, mountain 71.6°).

**B7. `I9`** (16 pairs, flaps on `I9`; page 1):
43. `P067`, `P072`, `P073`: 4.8 mm, mountain 129.3°.
44. `P076`, `P077`, `P083`, `P084`: 3.4 mm, **valley** 107.4°.
45. `P063`, `P064`, `P066`, `P071`: 9.5 mm, mountain 71.6°; `P078`: 8.6 mm, mountain 68.8°.
46. `P062`: 3.6 mm, mountain 46.2°; `P075`, `P085`: 1.4 mm, **valley** 37.8°.
47. Last, `P074` (9.5 mm, mountain 71.6°).

### Joining the bodies

48. The data has no seam pair between the bodies (the `neighbours` of `I3`-`I9` are empty), so the attachment points have no `P…` ID and no shared flap. Once the envelope is closed (step 24), look at `work/preview_3d.png` to see which secondary body attaches where, then attach each body with glue along the contact edge. Follow the preview image only; do not guess the position.

## Last glue seam

- The last seam of the whole model is **`P009`** (pair `I1`-`I2`, 29.3 mm, mountain fold 11.1°, flap on `I1`). Why: it is the longest pair (29.3 mm, equal to `P006` and `P041`), the fold angle is only 11.1° so the two edges are nearly flat, the glue flap is clearly exposed and easy to press with a finger; it joins the two sheets, so it sits on the outside and you do not need to reach into the inner cavity.
- The mesh is open and has 8 bodies, and the data gives no information about a "belly" or "back". Before gluing, look at the `P009` label on the printout and at `work/preview_3d.png` to be sure it is on the belly or back side, not inside a cavity covered by a secondary body. If it is covered, switch to `P041` (`I1`, 29.3 mm, 11.1°) or `P006` (`I2`, 29.3 mm, 11.1°) and glue `P009` earlier.
- Secondary bodies attach to the envelope **after** `P009` is glued; if a secondary body would cover `P009`, glue `P009` first.

## Tips

- Dry fit (no glue) one pair in each angle group to see which way the glue flap folds.
- For `I3`, `I4`, `I5`: `flat` pairs join two faces that are almost coplanar, so the glue flap lies flat like a strip; press with the edge of a ruler and do not apply thick glue.
- For `I8`, `I9`: the 1.4 mm and 3.4 mm pairs leave almost no room for glue; dab with the tip of a toothpick, do not use a stick.
- `I1` and `I2` are printed on two different pages: cut out both before gluing step A3, and match the `P…` labels on both sides of the edge.
- Boundary edges (no pair) have no glue flap; there is nothing to glue.
- To look up a pair again: `project.py show blimp P009`.
