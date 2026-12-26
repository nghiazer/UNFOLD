# Assembly guide: blimp

## Overview

- 11 pieces (islands) on 4 A4 pages, 160 glue seam pairs, model height 150.0 mm (measured vertically, with the blimp in level flight and the engine assembly underneath).
- The mesh consists of **8 separate bodies**: the airship envelope (`I1`, `I2`, `I3`, `I4`, 60 pairs) and 7 secondary bodies, `I5` to `I11` (100 pairs).
- Page 1: `I2`, `I7`, `I10`. Page 2: `I1`, `I9`, `I11`. Page 3: `I3`, `I5`. Page 4: `I4`, `I6`, `I8`.
- The mesh is open (46 boundary edges, 6 open loops), so the model is not fully closed.
- The data has **no seam pair between a secondary body and the envelope**, so there is no `P…` ID for attaching them (see "Attaching the secondary bodies").
- No glue flap is hidden and none overlaps.

## Preparation

- Print at **100%** (Actual size) with "Fit to page" off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Paper: 200-220 gsm for the envelope (`I1` to `I4` have large flat faces); 160-200 gsm for the small bodies so they fold easily. `I1` shares page 2 with `I9` and `I11`, `I2` shares page 1 with `I7` and `I10`, and `I3`, `I4` share pages 3 and 4 with small pieces; if you want two weights, print those pages twice and cut each piece from the matching sheet.
- Cut along the solid black lines and along the three free edges of each glue flap; the flap's base edge is a fold line.
- Score the fold lines lightly on the printed side with a blunt point and a metal ruler.
- Glue: thick PVA, applied thinly with a toothpick. Have tweezers for `P096`, `P100`, `P101`, `P070`, `P078` (2.3 mm) and `P089` (2.0 mm).

## Folding

Fold everything on a piece before gluing it, largest angle first. Seen from the printed side, a **mountain fold** (dash-dot) rises toward you and a **valley fold** (even dashes) dips away. Also fold the base of each glue flap. There are 168 visible fold lines: 153 mountain, 15 valley.

| Piece | Page | Mountain | Valley | Largest angle (mountain / valley) |
|---|---|---|---|---|
| `I1` | 2 | 18 | 0 | 44.8° / none |
| `I2` | 1 | 17 | 0 | 42.7° / none |
| `I3` | 3 | 17 | 0 | 44.8° / none |
| `I4` | 4 | 8 | 0 | 31.7° / none |
| `I5` | 3 | 14 | 0 | 92.2° / none |
| `I6` | 4 | 14 | 0 | 92.2° / none |
| `I7` | 1 | 14 | 0 | 91.3° / none |
| `I8` | 4 | 15 | 6 | 77.9° / 10.5° |
| `I9` | 2 | 6 | 1 | 94.5° / 24.8° |
| `I10` | 1 | 15 | 4 | 129.3° / 107.4° |
| `I11` | 2 | 15 | 4 | 129.3° / 107.4° |

The envelope folds are gentle curves: do not crease them sharply. `I10` and `I11` have very sharp folds (107.4° and 129.3°): fold them tight before gluing.

## Glue order

"flap `I1`" means the glue flap is on piece `I1`: put glue on that flap and press it onto the matching edge. All envelope seams are mountain folds.

### A. Envelope

1. **Close `I1` on itself** (flap `I1`): `P005`, `P025`, `P035` (47.5 mm); `P021`, `P036` (42.5 mm); `P019`, `P022` (34.1 mm); `P040` (39.8 mm); `P020` (19.2 mm).
2. **Add `I3` to `I1`**, flap `I3`: `P008` (47.5 mm); `P031`, `P044` (42.5 mm); `P032` (34.1 mm); `P051` (39.8 mm); `P048` (13.8 mm).
3. Finish the `I1`-`I3` join, flap `I1`: `P009` (47.5 mm), `P045` (46.3 mm), `P059` (19.2 mm).
4. **Close `I3` on itself** (flap `I3`): `P010` (47.5 mm); `P006`, `P054` (42.5 mm); `P050`, `P056` (39.8 mm); `P055` (13.8 mm); `P052` (35.4 mm); `P007` (46.3 mm).
5. **Close `I2` on itself** (flap `I2`): `P024`, `P033` (47.5 mm); `P043`, `P046` (39.8 mm); `P041` (13.8 mm); `P049`, `P028` (35.4 mm); `P011` (46.3 mm).
6. **Add `I2` to `I3`**, flap `I2`: `P013`, `P029` (42.5 mm); `P026` (34.1 mm); `P053` (39.8 mm); `P047`, `P128` (19.2 mm).
7. Flap `I3`: `P012`, `P030` (47.5 mm).
8. **Join `I2` to `I1`**: `P037` (42.5 mm, flap `I1`), `P038` (39.8 mm, flap `I1`), `P042` (13.8 mm, flap `I2`).
9. **Add `I4` to `I1`**, flap `I1`: `P001`, `P002` (47.5 mm); `P015` (42.5 mm); `P014` (34.1 mm); `P016` (19.2 mm).
10. Flap `I4`: `P057`, `P058` (26.7 mm).
11. **Join `I4` to `I3`**: `P027` (19.2 mm, flap `I4`).
12. **Join `I4` to `I2`**, flap `I2`: `P017` (34.1 mm), `P018` (19.2 mm).
13. Flap `I4`: `P004`, `P034` (47.5 mm); `P003` (42.5 mm); `P023` (19.2 mm).
14. Last envelope seam: `P039` (46.3 mm, flap `I4`), see "Last glued edge".

### B. Secondary bodies

Build each one on its own. All flaps are on the piece being built. Glue the sharp folds first and leave the last-named pair to the end.

15. **`I5`** (page 3). Mountain: `P156` (9.6 mm); `P159`, `P160` (13.5 mm); `P155` (16.1 mm); `P147`, `P151` (9.6 mm). Then the nearly flat pairs: `P154`, `P157` (8.2 mm); `P153` (11.7 mm); `P143`, `P145` (12.5 mm); `P144`, `P146` (12.8 mm); `P158` (13.5 mm); `P148`, `P150` (14.8 mm). Last: `P149`, `P152` (15.0 mm).
16. **`I6`** (page 4). Mountain: `P121` (9.6 mm); `P112` (13.4 mm); `P111` (13.5 mm); `P120` (16.1 mm); `P126`, `P127` (9.6 mm). Nearly flat: `P119` (8.2 mm); `P118` (11.7 mm); `P106`, `P107` (12.5 mm); `P108`, `P116` (12.8 mm); `P114`, `P117` (13.5 mm); `P109`, `P115` (14.8 mm). Last: `P110`, `P113` (15.0 mm).
17. **`I7`** (page 1). Mountain: `P134`, `P142` (9.6 mm); `P133`, `P141` (13.5 mm); `P137`, `P138` (9.6 mm). Nearly flat: `P135` (8.2 mm); `P136`, `P140` (11.7 mm); `P124` (12.5 mm); `P122`, `P125` (12.8 mm); `P139` (13.5 mm); `P129`, `P130` (14.8 mm); `P131`, `P132` (15.0 mm). Last: `P123` (16.2 mm).
18. **`I8`** (page 4), all mountain: `P087` (9.8 mm); `P062` (14.8 mm); `P061`, `P082` (6.6 mm); `P060`, `P063` (16.5 mm); `P068` (10.0 mm). Last: `P071`, `P084` (22.9 mm).
19. **`I9`** (page 2): `P073` (27.0 mm), `P088` (25.7 mm), `P089` (2.0 mm, **valley**), `P072` (25.7 mm). Last: `P083` (27.0 mm).
20. **`I10`** (page 1). `P097`, `P098`, `P099` (8.2 mm, mountain); `P103`, `P104`, `P105` (5.8 mm, **valley**); `P102` (14.7 mm); `P091`, `P092` (6.1 mm); `P096`, `P100`, `P101` (2.3 mm, **valley**). Last: `P090`, `P093`, `P094`, `P095` (16.3 mm, mountain).
21. **`I11`** (page 2). `P075`, `P076`, `P077` (8.2 mm, mountain); `P079`, `P080`, `P085`, `P086` (5.8 mm, **valley**); `P081` (14.7 mm); `P064`, `P065` (6.1 mm); `P070`, `P078` (2.3 mm, **valley**). Last: `P066`, `P067`, `P069`, `P074` (16.3 mm, mountain).

### Attaching the secondary bodies

22. After the envelope is closed, use `work/preview_3d.png` to see where each secondary body sits (the engine assembly goes underneath, the fins at the tail) and glue it along the contact edge. There are no `P…` IDs for these joins.

## Last glued edge

`P039` joins `I4` to `I2` (46.3 mm, mountain 12.6°, flap on `I4`). It is long, straight and nearly flat, on the outside of the envelope, so you can press it from outside without reaching in. The data does not say which side of the blimp it faces: find the `P039` label on the print before you start, and if a secondary body would cover it, attach that body afterwards.

## Tips

- Dry fit each envelope piece before gluing: the curved seams come together one short section at a time.
- `I5`, `I6` and `I7` have long thin strips: cut them last within each outline and handle them flat.
- One side of `P097`, `P101` and `P104` on `I10` has no printed label (no room); match it by the labelled side and the outline.
- Some envelope flaps in narrow V-shaped cuts (for example `P005`, `P025`, `P036`, `P010`) are only 2.6 mm tall: cut them carefully and use little glue.
- To look up a pair: `project.py show blimp P039`.
