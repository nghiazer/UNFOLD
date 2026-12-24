# Assembly guide: helm (helmet)

## Overview

- Number of pieces: 6 (I1 to I6). Number of printed pages: 4 (A4, print at 100%).
- Number of glue seam pairs: 165 (140 pairs joining two different pieces, 25 internal pairs within a single piece). Hidden glue flaps: 0.
- Model height: 150 mm. Number of faces: 350.
- Visible fold lines within pieces: 275 (192 mountain folds, 83 valley folds). Across the 165 pairs: 108 mountain pairs, 46 valley, 11 flat.
- Model type: a thin **open** shell, 2 boundary loops (the helmet opening and the face opening), not a closed solid. While gluing, hands and tweezers can reach in through the helmet opening and the face opening.
- Piece positions on the pages: page 1 has I4 and I5; page 2 has I2 and I6; page 3 has I1; page 4 has I3.

| Piece | Page | Area (mm²) | Faces |
|---|---|---|---|
| I1 | 3 | 13020.2 | 65 |
| I2 | 2 | 10742.7 | 44 |
| I3 | 4 | 8061.6 | 89 |
| I4 | 1 | 7208.1 | 61 |
| I5 | 1 | 6003.0 | 50 |
| I6 | 2 | 4609.1 | 41 |

Joins between pieces (number of shared pairs): I3-I6 36, I3-I4 28, I1-I5 21, I4-I5 21, I1-I2 16, I2-I5 7, I4-I6 7, I1-I4 4.

## Preparation

- Paper: **200 gsm** (the model is 150 mm tall but has 350 small faces and many sharp fold angles, and the open shell needs stiffness; about 200-250 gsm by the print standard for models with many faces). Let the printed ink dry completely before scoring.
- Print at **100%** (Actual size) with Fit to page turned off. After printing, measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Cut along the 0.35 mm solid lines. Cut the glue flaps along the two side edges and the free edge (thin light lines); the flap's base edge is a fold line.
- Lightly score every fold line (knitting needle or dried-out pen, metal ruler, press a dent only, do not cut through). Also score the base edge of the glue flaps.
- Glue: thick PVA white glue, applied thinly with a toothpick; small flaps under 3 mm need glue dabbed with the tip of a toothpick. Prepare tweezers, small paper clips, and a long bamboo stick to press from inside the helmet.
- Check the face direction: the printed face is the **outside** of the model. Warning `ORIENTATION_GUESSED` for 1 piece (normal direction chosen by the pointing-away-from-centre rule); check `work/preview_3d.png` (the orange face is the inside) before mass gluing. Warning `OPEN_MESH` (32 boundary edges, 2 loops) is correct for an open helmet.
- Mark the pair IDs on the printout (`P001`...) and piece IDs (`I1`...) to track the gluing steps; the edge IDs `E…` are not on the printout.

## Folding

Fold before gluing, one piece at a time, **largest angles first** (`angle_deg` decreasing). Seen from the printed side: a mountain fold (dash-dot line) rises toward the viewer; a valley fold (evenly dashed line) dips away. Fold the glue flaps to the back of the sheet (into the inside of the model).

| Piece | Mountain folds | Valley folds | Three largest lines (ID, type, angle) |
|---|---|---|---|
| I1 | 19 | 32 | `E502` valley 135.6°; `E337` mountain 125.8°; `E497` valley 107.6° |
| I2 | 21 | 16 | `E070` mountain 123.6°; `E477` valley 123.4°; `E400` mountain 111.0° |
| I3 | 53 | 13 | `E222` valley 63.0°; `E474` valley 63.0°; `E306` mountain 62.6° |
| I4 | 46 | 5 | `E044` mountain 110.2°; `E108` mountain 72.2°; `E111` mountain 72.2° |
| I5 | 29 | 12 | `E335` mountain 128.0°; `E084` mountain 126.4°; `E389` valley 45.5° |
| I6 | 24 | 5 | `E263` mountain 63.3°; `E221` valley 54.5°; `E215` valley 53.8° |

Total: 192 mountain folds, 83 valley folds (275 lines). Order for folding the pieces: follow the gluing order I1, I5, I4, I3, I6, I2. Lines with small angles (a few degrees) only need a light stroke to make a curve; lines over 100° (such as `E502`, `E335`, `E084`, `E337`) fold decisively and then press again.
The flat seam pairs (`flat`: P017, P036, P047, P050, P063, P087, P127, P131, P160, P161, P165): the two pieces connect in a straight line, glue them flat, with no fold.

## Gluing order

Rule: start with the largest piece (I1, 13020.2 mm²), and each time add the neighbouring piece that shares the most pairs with what is already built (I5: 21 pairs with I1; I4: 25 pairs with I1+I5; I3: 28 pairs with I4; I6: 43 pairs with I3+I4; I2 last: 23 pairs with I1+I5). In each phase glue the long pairs first to set the shape, and the pairs with small flaps after. Each line: pair ID, the two pieces joined, the piece holding the glue flap, length, fold type and angle after gluing.

### Phase A. I1 (start, page 3): close the internal pairs of I1

1. `P154`: I1 with I1 (internal pair, same piece); flap on I1; length 83.6 mm; valley fold (31.3°).
2. `P155`: I1 with I1 (internal pair, same piece); flap on I1; length 76.1 mm; valley fold (32.6°).
3. `P152`: I1 with I1 (internal pair, same piece); flap on I1; length 73.7 mm; valley fold (25.8°).
4. `P027`: I1 with I1 (internal pair, same piece); flap on I1; length 21.0 mm; valley fold (26.0°).
5. `P028`: I1 with I1 (internal pair, same piece); flap on I1; length 19.7 mm; mountain fold (168.7°).
6. `P164`: I1 with I1 (internal pair, same piece); flap on I1; length 13.6 mm; valley fold (15.6°).
7. `P149`: I1 with I1 (internal pair, same piece); flap on I1; length 13.6 mm; valley fold (45.2°).
8. `P153`: I1 with I1 (internal pair, same piece); flap on I1; length 9.0 mm; valley fold (139.4°).

### Phase B. Attach I5 (page 1) to I1

9. `P006`: I5 with I1; flap on I1; length 28.5 mm; mountain fold (7.7°).
10. `P010`: I5 with I1; flap on I1; length 22.7 mm; mountain fold (31.8°).
11. `P025`: I1 with I5; flap on I5; length 20.7 mm; valley fold (9.5°).
12. `P054`: I5 with I1; flap on I5; length 20.3 mm; valley fold (45.5°).
13. `P130`: I5 with I1; flap on I5; length 18.9 mm; mountain fold (52.1°).
14. `P021`: I5 with I1; flap on I5; length 18.2 mm; valley fold (30.5°).
15. `P022`: I5 with I1; flap on I5; length 18.2 mm; valley fold (30.5°).
16. `P083`: I5 with I1; flap on I5; length 17.5 mm; mountain fold (12.0°).
17. `P122`: I1 with I5; flap on I1; length 16.1 mm; valley fold (23.2°).
18. `P048`: I1 with I5; flap on I1; length 16.1 mm; valley fold (23.2°).
19. `P103`: I1 with I5; flap on I1; length 15.8 mm; valley fold (7.3°).
20. `P029`: I5 with I1; flap on I5; length 15.4 mm; mountain fold (27.6°).
21. `P024`: I1 with I5; flap on I5; length 14.5 mm; valley fold (28.3°).
22. `P026`: I1 with I5; flap on I1; length 13.8 mm; mountain fold (125.7°).
23. `P161`: I1 with I5; flap on I1; length 11.7 mm; flat, no fold (angle 1.7°).
24. `P105`: I5 with I1; flap on I1; length 11.2 mm; mountain fold (14.7°).
25. `P121`: I1 with I5; flap on I1; length 10.0 mm; mountain fold (23.6°).
26. `P023`: I1 with I5; flap on I1; length 9.8 mm; mountain fold (130.4°).
27. `P160`: I1 with I5; flap on I5; length 9.6 mm; flat, no fold (angle 0.6°).
28. `P104`: I5 with I1; flap on I5; length 9.6 mm; valley fold (29.6°).
29. `P007`: I1 with I5; flap on I1; length 9.3 mm; mountain fold (38.4°).

### Phase C1. Attach I4 (page 1) to I5

30. `P090`: I4 with I5; flap on I4; length 25.4 mm; mountain fold (18.8°).
31. `P003`: I4 with I5; flap on I4; length 25.4 mm; mountain fold (18.8°).
32. `P034`: I5 with I4; flap on I5; length 18.2 mm; mountain fold (6.6°).
33. `P089`: I5 with I4; flap on I5; length 18.2 mm; mountain fold (6.6°).
34. `P035`: I4 with I5; flap on I4; length 17.7 mm; mountain fold (10.5°).
35. `P094`: I4 with I5; flap on I4; length 17.7 mm; mountain fold (10.5°).
36. `P004`: I5 with I4; flap on I4; length 16.2 mm; valley fold (37.1°).
37. `P109`: I5 with I4; flap on I4; length 16.2 mm; valley fold (37.1°).
38. `P037`: I4 with I5; flap on I4; length 15.8 mm; mountain fold (4.1°).
39. `P106`: I4 with I5; flap on I4; length 14.8 mm; mountain fold (9.5°).
40. `P055`: I4 with I5; flap on I5; length 14.8 mm; mountain fold (11.7°).
41. `P096`: I5 with I4; flap on I5; length 14.6 mm; mountain fold (11.2°).
42. `P033`: I5 with I4; flap on I5; length 14.6 mm; mountain fold (11.2°).
43. `P057`: I4 with I5; flap on I4; length 13.4 mm; mountain fold (11.0°).
44. `P128`: I5 with I4; flap on I5; length 13.0 mm; mountain fold (102.2°).
45. `P030`: I4 with I5; flap on I4; length 12.9 mm; valley fold (51.5°).
46. `P031`: I4 with I5; flap on I4; length 12.9 mm; valley fold (51.5°).
47. `P032`: I5 with I4; flap on I5; length 12.4 mm; mountain fold (18.1°).
48. `P100`: I5 with I4; flap on I5; length 12.4 mm; mountain fold (18.1°).
49. `P108`: I5 with I4; flap on I4; length 12.4 mm; mountain fold (110.1°).
50. `P107`: I4 with I5; flap on I5; length 11.5 mm; mountain fold (11.8°).

### Phase C2. Continue joining I4 with I1

51. `P056`: I4 with I1; flap on I4; length 14.3 mm; valley fold (41.1°).
52. `P014`: I1 with I4; flap on I1; length 14.0 mm; valley fold (25.1°).
53. `P013`: I1 with I4; flap on I1; length 13.0 mm; mountain fold (102.1°).
54. `P165`: I4 with I1; flap on I4; length 11.4 mm; flat, no fold (angle 1.8°).

### Phase D1. I3 (page 4): close the internal pairs of I3 before attaching

55. `P075`: I3 with I3 (internal pair, same piece); flap on I3; length 28.3 mm; mountain fold (39.2°).
56. `P095`: I3 with I3 (internal pair, same piece); flap on I3; length 27.5 mm; mountain fold (49.0°).
57. `P069`: I3 with I3 (internal pair, same piece); flap on I3; length 25.5 mm; mountain fold (56.7°).
58. `P070`: I3 with I3 (internal pair, same piece); flap on I3; length 25.4 mm; mountain fold (46.2°).
59. `P073`: I3 with I3 (internal pair, same piece); flap on I3; length 25.1 mm; mountain fold (44.7°).
60. `P085`: I3 with I3 (internal pair, same piece); flap on I3; length 24.7 mm; mountain fold (56.1°).
61. `P086`: I3 with I3 (internal pair, same piece); flap on I3; length 24.7 mm; mountain fold (60.2°).
62. `P088`: I3 with I3 (internal pair, same piece); flap on I3; length 24.1 mm; mountain fold (61.4°).
63. `P087`: I3 with I3 (internal pair, same piece); flap on I3; length 13.3 mm; flat, no fold (angle 1.8°).
64. `P071`: I3 with I3 (internal pair, same piece); flap on I3; length 3.4 mm; mountain fold (27.9°). **very small flap (2.1 mm), use tweezers and a dot of glue**

### Phase D2. Attach I3 to I4

65. `P038`: I3 with I4; flap on I3; length 21.7 mm; mountain fold (8.2°).
66. `P043`: I3 with I4; flap on I3; length 20.9 mm; mountain fold (5.0°).
67. `P136`: I3 with I4; flap on I3; length 20.9 mm; mountain fold (5.0°).
68. `P040`: I3 with I4; flap on I3; length 20.4 mm; mountain fold (8.1°).
69. `P005`: I3 with I4; flap on I3; length 19.3 mm; mountain fold (23.4°).
70. `P093`: I3 with I4; flap on I3; length 19.3 mm; mountain fold (23.4°).
71. `P012`: I4 with I3; flap on I4; length 18.9 mm; mountain fold (11.1°).
72. `P002`: I3 with I4; flap on I4; length 18.3 mm; mountain fold (12.0°).
73. `P092`: I3 with I4; flap on I4; length 18.3 mm; mountain fold (12.0°).
74. `P008`: I4 with I3; flap on I4; length 17.4 mm; mountain fold (22.1°).
75. `P097`: I3 with I4; flap on I3; length 17.3 mm; mountain fold (21.7°).
76. `P009`: I3 with I4; flap on I3; length 17.3 mm; mountain fold (21.7°).
77. `P050`: I3 with I4; flap on I4; length 15.3 mm; flat, no fold (angle 0.6°).
78. `P091`: I3 with I4; flap on I3; length 15.1 mm; mountain fold (31.8°).
79. `P001`: I3 with I4; flap on I3; length 15.1 mm; mountain fold (31.8°).
80. `P036`: I3 with I4; flap on I4; length 14.6 mm; flat, no fold (angle 1.8°).
81. `P039`: I3 with I4; flap on I4; length 11.9 mm; mountain fold (8.2°).
82. `P137`: I4 with I3; flap on I3; length 11.3 mm; mountain fold (16.7°).
83. `P044`: I4 with I3; flap on I3; length 11.3 mm; mountain fold (16.7°).
84. `P011`: I4 with I3; flap on I3; length 11.2 mm; mountain fold (15.7°).
85. `P015`: I4 with I3; flap on I4; length 10.4 mm; mountain fold (70.1°).
86. `P045`: I4 with I3; flap on I4; length 10.1 mm; mountain fold (60.4°).
87. `P046`: I4 with I3; flap on I4; length 9.1 mm; mountain fold (61.5°).
88. `P047`: I3 with I4; flap on I4; length 6.1 mm; flat, no fold (angle 0.8°).
89. `P066`: I4 with I3; flap on I4; length 5.8 mm; mountain fold (7.9°).
90. `P138`: I4 with I3; flap on I4; length 5.8 mm; mountain fold (7.9°).
91. `P081`: I4 with I3; flap on I4; length 2.9 mm; mountain fold (26.1°). **very small flap (1.8 mm), use tweezers and a dot of glue**
92. `P082`: I4 with I3; flap on I4; length 2.9 mm; mountain fold (26.1°). **very small flap (1.8 mm), use tweezers and a dot of glue**

### Phase E1. Attach I6 (page 2) to I3

93. `P074`: I6 with I3; flap on I6; length 32.2 mm; mountain fold (62.6°).
94. `P076`: I6 with I3; flap on I3; length 27.5 mm; mountain fold (49.0°).
95. `P101`: I3 with I6; flap on I3; length 26.3 mm; mountain fold (51.6°).
96. `P063`: I6 with I3; flap on I3; length 26.0 mm; flat, no fold (angle 2.7°).
97. `P141`: I3 with I6; flap on I3; length 25.4 mm; valley fold (53.7°).
98. `P059`: I6 with I3; flap on I6; length 25.4 mm; valley fold (53.7°).
99. `P068`: I6 with I3; flap on I6; length 24.7 mm; mountain fold (56.1°).
100. `P067`: I6 with I3; flap on I6; length 24.7 mm; mountain fold (60.2°).
101. `P072`: I3 with I6; flap on I6; length 24.1 mm; mountain fold (61.4°).
102. `P062`: I6 with I3; flap on I3; length 24.1 mm; valley fold (56.5°).
103. `P143`: I3 with I6; flap on I3; length 24.1 mm; valley fold (56.6°).
104. `P144`: I3 with I6; flap on I3; length 23.4 mm; valley fold (53.8°).
105. `P132`: I6 with I3; flap on I3; length 21.3 mm; mountain fold (22.3°).
106. `P041`: I6 with I3; flap on I6; length 21.2 mm; mountain fold (9.4°).
107. `P133`: I6 with I3; flap on I6; length 21.2 mm; mountain fold (9.4°).
108. `P135`: I3 with I6; flap on I6; length 21.1 mm; mountain fold (8.9°).
109. `P145`: I3 with I6; flap on I3; length 20.4 mm; valley fold (54.5°).
110. `P146`: I3 with I6; flap on I6; length 20.1 mm; valley fold (58.9°).
111. `P065`: I6 with I3; flap on I3; length 20.1 mm; valley fold (58.9°).
112. `P134`: I6 with I3; flap on I6; length 18.4 mm; mountain fold (13.6°).
113. `P142`: I3 with I6; flap on I3; length 18.0 mm; valley fold (62.3°).
114. `P061`: I6 with I3; flap on I6; length 18.0 mm; valley fold (62.3°).
115. `P049`: I6 with I3; flap on I3; length 17.7 mm; mountain fold (17.8°).
116. `P042`: I3 with I6; flap on I3; length 17.4 mm; mountain fold (25.5°).
117. `P099`: I6 with I3; flap on I3; length 17.4 mm; mountain fold (22.1°).
118. `P016`: I6 with I3; flap on I6; length 15.1 mm; mountain fold (100.5°).
119. `P084`: I3 with I6; flap on I6; length 14.1 mm; mountain fold (20.2°).
120. `P058`: I6 with I3; flap on I3; length 12.9 mm; mountain fold (86.1°).
121. `P060`: I6 with I3; flap on I6; length 12.9 mm; valley fold (52.5°).
122. `P140`: I3 with I6; flap on I3; length 12.9 mm; valley fold (57.8°).
123. `P102`: I3 with I6; flap on I3; length 12.3 mm; mountain fold (28.4°).
124. `P080`: I6 with I3; flap on I6; length 12.3 mm; mountain fold (23.7°).
125. `P064`: I6 with I3; flap on I6; length 8.3 mm; mountain fold (5.0°).
126. `P077`: I3 with I6; flap on I3; length 2.2 mm; mountain fold (22.0°). **very small flap (1.4 mm), use tweezers and a dot of glue**
127. `P078`: I3 with I6; flap on I3; length 2.2 mm; mountain fold (23.1°). **very small flap (1.4 mm), use tweezers and a dot of glue**
128. `P079`: I3 with I6; flap on I3; length 2.1 mm; mountain fold (12.8°). **very small flap (1.3 mm), use tweezers and a dot of glue**

### Phase E2. Continue joining I6 with I4

129. `P131`: I6 with I4; flap on I4; length 21.7 mm; flat, no fold (angle 1.5°).
130. `P017`: I6 with I4; flap on I6; length 21.0 mm; flat, no fold (angle 3.0°).
131. `P127`: I6 with I4; flap on I4; length 15.3 mm; flat, no fold (angle 0.6°).
132. `P126`: I4 with I6; flap on I4; length 13.9 mm; mountain fold (15.9°).
133. `P129`: I6 with I4; flap on I6; length 13.7 mm; mountain fold (18.5°).
134. `P098`: I6 with I4; flap on I6; length 11.5 mm; mountain fold (3.1°).
135. `P125`: I4 with I6; flap on I6; length 11.2 mm; mountain fold (15.7°).

### Phase F1. I2 (page 2): close the internal pairs of I2 before attaching

136. `P157`: I2 with I2 (internal pair, same piece); flap on I2; length 19.8 mm; valley fold (46.3°).
137. `P123`: I2 with I2 (internal pair, same piece); flap on I2; length 19.7 mm; mountain fold (169.8°).
138. `P148`: I2 with I2 (internal pair, same piece); flap on I2; length 19.6 mm; valley fold (145.4°).
139. `P139`: I2 with I2 (internal pair, same piece); flap on I2; length 17.2 mm; mountain fold (141.5°).
140. `P156`: I2 with I2 (internal pair, same piece); flap on I2; length 16.5 mm; valley fold (67.6°).
141. `P124`: I2 with I2 (internal pair, same piece); flap on I2; length 16.4 mm; mountain fold (146.8°).
142. `P147`: I2 with I2 (internal pair, same piece); flap on I2; length 16.4 mm; valley fold (134.0°).

### Phase F2. Attach I2 to I5

143. `P118`: I2 with I5; flap on I2; length 35.9 mm; valley fold (28.8°).
144. `P111`: I5 with I2; flap on I5; length 28.5 mm; mountain fold (7.7°).
145. `P117`: I2 with I5; flap on I2; length 22.8 mm; mountain fold (16.8°).
146. `P112`: I5 with I2; flap on I2; length 15.4 mm; mountain fold (27.6°).
147. `P119`: I2 with I5; flap on I5; length 10.6 mm; mountain fold (27.3°).
148. `P110`: I2 with I5; flap on I2; length 9.3 mm; mountain fold (38.4°).
149. `P120`: I5 with I2; flap on I5; length 6.7 mm; mountain fold (6.6°).

### Phase F3. Attach I2 to I1 (leave the two long pairs P151, P150 until the end)

150. `P053`: I1 with I2; flap on I2; length 22.8 mm; mountain fold (16.8°).
151. `P113`: I1 with I2; flap on I1; length 22.7 mm; mountain fold (31.8°).
152. `P114`: I2 with I1; flap on I1; length 20.7 mm; valley fold (9.5°).
153. `P158`: I1 with I2; flap on I2; length 20.4 mm; valley fold (30.4°).
154. `P163`: I1 with I2; flap on I2; length 19.9 mm; valley fold (45.1°).
155. `P052`: I2 with I1; flap on I1; length 19.2 mm; mountain fold (16.2°).
156. `P162`: I1 with I2; flap on I1; length 16.5 mm; valley fold (56.1°).
157. `P019`: I1 with I2; flap on I1; length 16.4 mm; mountain fold (144.0°).
158. `P116`: I2 with I1; flap on I2; length 16.3 mm; valley fold (45.6°).
159. `P020`: I1 with I2; flap on I1; length 15.2 mm; valley fold (22.9°).
160. `P018`: I1 with I2; flap on I2; length 15.0 mm; mountain fold (29.6°).
161. `P115`: I2 with I1; flap on I1; length 13.8 mm; mountain fold (129.2°).
162. `P159`: I1 with I2; flap on I2; length 13.7 mm; valley fold (19.5°).
163. `P051`: I1 with I2; flap on I1; length 10.6 mm; mountain fold (27.3°).
164. `P151`: I1 with I2; flap on I2; length 78.6 mm; mountain fold (88.0°).
165. `P150`: I1 with I2; flap on I1; length 82.8 mm; mountain fold (87.4°).


## Last glue seam

- Pair **P150**, step 165: I1 with I2, 82.8 mm long, mountain fold 87.4°, flap on I1 (5.0 mm high).
- Why: it is the longest of the pairs joining two different pieces (next: P151 78.6 mm, P118 35.9 mm; only the internal pair P154 of I1, 83.6 mm, is longer but it was already glued in phase A), it is a straight edge, and both I1 and I2 have open boundary edges (they are in the `OPEN_MESH` boundary edge list: both I1 and I2 appear), so you can pass a hand or tweezers in through the helmet opening or the face opening to press the glue flap from the inside. The shell is open, so there is no need to choose a pair on the underside or back as for a closed model.
- Before dry fitting: find P150 on page 3 (piece I1) and page 2 (piece I2) to be sure the edge is right next to the helmet opening or the face opening. If in practice P150 lies deep in a cavity you cannot reach, switch to P151 (78.6 mm, flap on I2) as the last pair and glue P150 earlier; the second fallback is P118 (35.9 mm, I2 with I5, flap on I2).
- Apply glue to the glue flap on I1 first, then bring I2 in and press from outside, with the other hand supporting from the inside with a bamboo stick. Hold the pressure for about 30 seconds.

## Tips

- Dry fit each phase (no glue) to check the fit before applying glue.
- Pairs with very large angles (P123 169.8°, P028 168.7°, P124 146.8°, P148 145.4°, P019 144.0°, P139 141.5°, P153 139.4°, P147 134.0°, P023 130.4°): the two faces fold almost flat against each other; fold the glue flap very sharply and hold with a paper clip until dry.
- Very small flaps (under 3 mm high): P071, P077, P078, P079, P081, P082; dab glue with the tip of a toothpick and hold with tweezers for 20 to 30 seconds.
- Pairs P069, P070, P073, P075, P085, P086, P088, P095 (I3 with I3, 24.1 to 28.3 mm long, mountain fold 39.2° to 61.4°) are the main ribs of I3: glue them all and press firmly.
- Glue dries slowly on 200 gsm paper: after finishing each phase, wait for the glue to tack before moving to the next phase so the shell does not distort.
- A deviation of the 50 mm ruler on the printout means the scale is wrong: do not glue, print again at 100%.
