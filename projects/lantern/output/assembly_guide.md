# Assembly guide: lantern

## Overview

- Number of pieces: 3 (`I1`, `I2`, `I3`); number of pages: 3 (A4); number of glue seam pairs: 193; model height: 150.0 mm.
- Page 1: `I3`; page 2: `I1`; page 3: `I2`. A closed mesh (a lantern), cut along UV/material boundaries.
- Pairs by piece: `I1`-`I1` 41, `I3`-`I3` 34, `I2`-`I2` 13 (edges within the same piece); `I1`-`I3` 67, `I1`-`I2` 20, `I2`-`I3` 18 (between two pieces).
- There are 3 auto-hidden glue flaps (FLAP_AUTO_HIDDEN, edge too short): `P003` (4.6 mm), `P008` (4.5 mm), `P179` (3.7 mm). All three are in `I3`.
- Short pairs under 5.0 mm: 73 pairs (glue flaps at most 2.9 mm high, TINY_FLAP type); you need tweezers and little glue.

## Preparation

- Print at **100%** (Actual size) with Fit to page / Scale to fit turned off. Measure the 50 mm ruler on every page; any deviation means the printer scaled the output, so print again.
- Suggested paper: 180 gsm (about 160-200 gsm for a model 150.0 mm tall); do not use thicker paper because there are many short fold edges.
- Lightly score the fold lines with a dried-out ballpoint pen or the tip of a knife, using a metal ruler, before cutting out. Cut along the 0.35 mm solid black lines; cut the glue flaps along the three free edges (thin light lines).
- Glue: thick PVA or gel paper glue, dabbed with a toothpick onto the glue flap; use tweezers to press the short flaps. For very small glue flaps use little glue so it does not ooze onto the printed face.
- Tools: craft knife, metal ruler, tweezers, toothpicks, small paper clips to hold edges while the glue is not yet dry.

## Folding

Fold all the fold lines within each piece **before gluing**. A total of 220 visible fold lines: 28 valley folds (evenly dashed line) and 192 mountain folds (dash-dot line). Seen from the printed side: a mountain fold rises toward the viewer, a valley fold dips away. Fold the valley lines (large angles) first, then the mountain folds, and within each group go from large angles to small angles.

| Piece | Page | Valley folds (count, largest to smallest angle) | Mountain folds (count, largest to smallest angle) |
|---|---|---|---|
| `I1` | 2 | 13: 69.5 to 3.2 degrees | 81: 39.5 to 3.2 degrees |
| `I2` | 3 | 3: 69.4 to 5.3 degrees | 33: 36.9 to 5.1 degrees |
| `I3` | 1 | 12: 69.4 to 3.2 degrees | 78: 41.8 to 3.2 degrees |

Fold lines with an angle under the 3.0 degree threshold are not drawn; the pairs `P088`, `P116`, `P118`, `P145`, `P155` have a flat angle (under the threshold): just glue them, do not fold.

Fold order for each piece: (1) valley folds, large angles first (about 65-69 degrees); (2) mountain folds, from large to small angles; (3) the very small creases (under 10 degrees) only need a light press, not a sharp fold.

## Gluing order

Principle: build the largest piece `I1` (22036.7 mm2) first, then `I3` (adjacent to `I1` through 67 pairs), and last `I2` (adjacent to `I1` through 20 pairs, adjacent to `I3` through 18 pairs). In each phase go by increasing ID; pairs that lie next to each other on the printout are glued one after the other. Each line gives: pair, the two pieces, the piece holding the glue flap, length, fold type. For a pair within a single piece, both edges are on the same sheet.

### Phase A. Build I1 (page 2, the largest piece) (41 pairs)

1. `P015`: I1 closed with I1 itself, flap on I1, 4.8 mm, valley fold
2. `P016`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
3. `P021`: I1 closed with I1 itself, flap on I1, 12.5 mm, valley fold
4. `P022`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
5. `P032`: I1 closed with I1 itself, flap on I1, 4.6 mm, valley fold
6. `P033`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
7. `P061`: I1 closed with I1 itself, flap on I1, 70.0 mm, mountain fold
8. `P062`: I1 closed with I1 itself, flap on I1, 4.8 mm, mountain fold
9. `P063`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
10. `P064`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
11. `P066`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
12. `P067`: I1 closed with I1 itself, flap on I1, 4.8 mm, mountain fold
13. `P068`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
14. `P069`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
15. `P077`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
16. `P095`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
17. `P096`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
18. `P097`: I1 closed with I1 itself, flap on I1, 16.6 mm, mountain fold
19. `P098`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
20. `P099`: I1 closed with I1 itself, flap on I1, 25.4 mm, mountain fold
21. `P100`: I1 closed with I1 itself, flap on I1, 16.4 mm, mountain fold
22. `P101`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
23. `P102`: I1 closed with I1 itself, flap on I1, 4.6 mm, mountain fold
24. `P103`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
25. `P104`: I1 closed with I1 itself, flap on I1, 28.7 mm, mountain fold
26. `P105`: I1 closed with I1 itself, flap on I1, 25.4 mm, mountain fold
27. `P106`: I1 closed with I1 itself, flap on I1, 28.7 mm, mountain fold
28. `P107`: I1 closed with I1 itself, flap on I1, 5.1 mm, mountain fold
29. `P108`: I1 closed with I1 itself, flap on I1, 5.7 mm, mountain fold
30. `P113`: I1 closed with I1 itself, flap on I1, 25.4 mm, mountain fold
31. `P114`: I1 closed with I1 itself, flap on I1, 28.8 mm, mountain fold
32. `P117`: I1 closed with I1 itself, flap on I1, 28.4 mm, mountain fold
33. `P119`: I1 closed with I1 itself, flap on I1, 12.2 mm, mountain fold
34. `P120`: I1 closed with I1 itself, flap on I1, 12.2 mm, mountain fold
35. `P121`: I1 closed with I1 itself, flap on I1, 2.4 mm, mountain fold
36. `P124`: I1 closed with I1 itself, flap on I1, 2.7 mm, mountain fold
37. `P160`: I1 closed with I1 itself, flap on I1, 12.7 mm, valley fold
38. `P161`: I1 closed with I1 itself, flap on I1, 12.4 mm, mountain fold
39. `P163`: I1 closed with I1 itself, flap on I1, 12.5 mm, mountain fold
40. `P165`: I1 closed with I1 itself, flap on I1, 12.2 mm, mountain fold
41. `P187`: I1 closed with I1 itself, flap on I1, 3.7 mm, mountain fold

### Phase B. Build I3 (page 1) (34 pairs)

42. `P003`: I3 closed with I3 itself, **no glue flap, glue edge to edge**, 4.6 mm, mountain fold
43. `P005`: I3 closed with I3 itself, flap on I3, 2.4 mm, mountain fold
44. `P006`: I3 closed with I3 itself, flap on I3, 12.7 mm, mountain fold
45. `P007`: I3 closed with I3 itself, flap on I3, 4.5 mm, mountain fold
46. `P008`: I3 closed with I3 itself, **no glue flap, glue edge to edge**, 4.5 mm, mountain fold
47. `P009`: I3 closed with I3 itself, flap on I3, 2.4 mm, mountain fold
48. `P012`: I3 closed with I3 itself, flap on I3, 12.0 mm, mountain fold
49. `P017`: I3 closed with I3 itself, flap on I3, 4.5 mm, mountain fold
50. `P018`: I3 closed with I3 itself, flap on I3, 2.7 mm, mountain fold
51. `P020`: I3 closed with I3 itself, flap on I3, 4.5 mm, mountain fold
52. `P024`: I3 closed with I3 itself, flap on I3, 12.0 mm, mountain fold
53. `P027`: I3 closed with I3 itself, flap on I3, 12.0 mm, mountain fold
54. `P028`: I3 closed with I3 itself, flap on I3, 2.4 mm, mountain fold
55. `P029`: I3 closed with I3 itself, flap on I3, 4.6 mm, mountain fold
56. `P035`: I3 closed with I3 itself, flap on I3, 2.6 mm, mountain fold
57. `P036`: I3 closed with I3 itself, flap on I3, 5.0 mm, valley fold
58. `P089`: I3 closed with I3 itself, flap on I3, 4.5 mm, mountain fold
59. `P091`: I3 closed with I3 itself, flap on I3, 12.0 mm, mountain fold
60. `P092`: I3 closed with I3 itself, flap on I3, 2.4 mm, mountain fold
61. `P093`: I3 closed with I3 itself, flap on I3, 12.7 mm, mountain fold
62. `P166`: I3 closed with I3 itself, flap on I3, 3.7 mm, mountain fold
63. `P167`: I3 closed with I3 itself, flap on I3, 3.7 mm, mountain fold
64. `P168`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
65. `P169`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
66. `P170`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
67. `P171`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
68. `P172`: I3 closed with I3 itself, flap on I3, 3.7 mm, mountain fold
69. `P173`: I3 closed with I3 itself, flap on I3, 3.7 mm, mountain fold
70. `P174`: I3 closed with I3 itself, flap on I3, 3.7 mm, mountain fold
71. `P175`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
72. `P176`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
73. `P177`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
74. `P178`: I3 closed with I3 itself, flap on I3, 11.1 mm, mountain fold
75. `P179`: I3 closed with I3 itself, **no glue flap, glue edge to edge**, 3.7 mm, mountain fold

### Phase C. Join I3 to I1 (66 pairs)

76. `P010`: I3 and I1, flap on I1, 12.5 mm, valley fold
77. `P011`: I3 and I1, flap on I1, 5.1 mm, mountain fold
78. `P013`: I3 and I1, flap on I1, 11.5 mm, mountain fold
79. `P014`: I1 and I3, flap on I1, 4.8 mm, mountain fold
80. `P019`: I1 and I3, flap on I1, 4.8 mm, mountain fold
81. `P023`: I1 and I3, flap on I1, 12.5 mm, mountain fold
82. `P025`: I1 and I3, flap on I3, 11.5 mm, mountain fold
83. `P026`: I3 and I1, flap on I3, 12.7 mm, valley fold
84. `P030`: I3 and I1, flap on I3, 4.6 mm, valley fold
85. `P031`: I3 and I1, flap on I3, 11.5 mm, mountain fold
86. `P034`: I1 and I3, flap on I3, 4.6 mm, mountain fold
87. `P054`: I3 and I1, flap on I1, 5.7 mm, mountain fold
88. `P065`: I1 and I3, flap on I1, 25.4 mm, mountain fold
89. `P071`: I1 and I3, flap on I1, 25.4 mm, mountain fold
90. `P072`: I1 and I3, flap on I1, 5.1 mm, mountain fold
91. `P078`: I3 and I1, flap on I3, 2.4 mm, mountain fold
92. `P079`: I1 and I3, flap on I1, 12.0 mm, mountain fold
93. `P080`: I1 and I3, flap on I3, 11.5 mm, mountain fold
94. `P081`: I3 and I1, flap on I3, 12.5 mm, mountain fold
95. `P082`: I3 and I1, flap on I3, 12.5 mm, valley fold
96. `P083`: I1 and I3, flap on I1, 12.0 mm, mountain fold
97. `P084`: I3 and I1, flap on I3, 4.8 mm, mountain fold
98. `P085`: I3 and I1, flap on I1, 4.8 mm, valley fold
99. `P086`: I1 and I3, flap on I1, 4.5 mm, mountain fold
100. `P087`: I3 and I1, flap on I1, 4.8 mm, mountain fold
101. `P088`: I1 and I3, flap on I1, 5.1 mm, flat fold
102. `P115`: I1 and I3, flap on I3, 16.6 mm, mountain fold
103. `P116`: I1 and I3, flap on I3, 14.2 mm, flat fold
104. `P118`: I3 and I1, flap on I3, 16.5 mm, flat fold
105. `P122`: I1 and I3, flap on I3, 4.5 mm, mountain fold
106. `P123`: I3 and I1, flap on I3, 2.8 mm, mountain fold
107. `P125`: I1 and I3, flap on I1, 12.2 mm, mountain fold
108. `P126`: I1 and I3, flap on I1, 2.4 mm, mountain fold
109. `P127`: I1 and I3, flap on I3, 2.8 mm, mountain fold
110. `P140`: I3 and I1, flap on I1, 2.4 mm, mountain fold
111. `P144`: I1 and I3, flap on I1, 4.5 mm, mountain fold
112. `P145`: I1 and I3, flap on I1, 5.1 mm, flat fold
113. `P146`: I1 and I3, flap on I3, 12.2 mm, mountain fold
114. `P147`: I3 and I1, flap on I1, 12.4 mm, mountain fold
115. `P148`: I1 and I3, flap on I1, 12.0 mm, mountain fold
116. `P149`: I3 and I1, flap on I1, 12.2 mm, mountain fold
117. `P150`: I1 and I3, flap on I1, 12.7 mm, valley fold
118. `P151`: I1 and I3, flap on I3, 12.2 mm, mountain fold
119. `P152`: I3 and I1, flap on I3, 4.6 mm, valley fold
120. `P153`: I3 and I1, flap on I3, 4.6 mm, valley fold
121. `P154`: I3 and I1, flap on I1, 2.7 mm, mountain fold
122. `P155`: I1 and I3, flap on I1, 12.0 mm, flat fold
123. `P156`: I3 and I1, flap on I1, 2.4 mm, mountain fold
124. `P157`: I3 and I1, flap on I1, 4.6 mm, mountain fold
125. `P158`: I1 and I3, flap on I1, 4.5 mm, mountain fold
126. `P159`: I3 and I1, flap on I3, 12.2 mm, mountain fold
127. `P162`: I1 and I3, flap on I1, 12.0 mm, mountain fold
128. `P164`: I1 and I3, flap on I1, 12.0 mm, mountain fold
129. `P180`: I3 and I1, flap on I3, 3.7 mm, mountain fold
130. `P181`: I3 and I1, flap on I3, 3.7 mm, mountain fold
131. `P182`: I3 and I1, flap on I3, 11.1 mm, mountain fold
132. `P183`: I3 and I1, flap on I3, 11.1 mm, mountain fold
133. `P184`: I3 and I1, flap on I3, 11.1 mm, mountain fold
134. `P185`: I3 and I1, flap on I3, 3.7 mm, mountain fold
135. `P186`: I1 and I3, flap on I1, 3.7 mm, mountain fold
136. `P188`: I3 and I1, flap on I3, 3.7 mm, mountain fold
137. `P189`: I3 and I1, flap on I3, 11.1 mm, mountain fold
138. `P190`: I3 and I1, flap on I3, 11.1 mm, mountain fold
139. `P191`: I3 and I1, flap on I3, 11.1 mm, mountain fold
140. `P192`: I3 and I1, flap on I3, 3.7 mm, mountain fold
141. `P193`: I3 and I1, flap on I3, 3.7 mm, mountain fold

### Phase D. Build I2 (page 3) (13 pairs)

142. `P037`: I2 closed with I2 itself, flap on I2, 28.4 mm, mountain fold
143. `P038`: I2 closed with I2 itself, flap on I2, 4.6 mm, mountain fold
144. `P039`: I2 closed with I2 itself, flap on I2, 16.6 mm, mountain fold
145. `P040`: I2 closed with I2 itself, flap on I2, 70.0 mm, mountain fold
146. `P041`: I2 closed with I2 itself, flap on I2, 28.4 mm, mountain fold
147. `P042`: I2 closed with I2 itself, flap on I2, 16.4 mm, mountain fold
148. `P043`: I2 closed with I2 itself, flap on I2, 28.4 mm, mountain fold
149. `P044`: I2 closed with I2 itself, flap on I2, 5.7 mm, mountain fold
150. `P047`: I2 closed with I2 itself, flap on I2, 70.0 mm, mountain fold
151. `P048`: I2 closed with I2 itself, flap on I2, 28.7 mm, mountain fold
152. `P130`: I2 closed with I2 itself, flap on I2, 12.2 mm, mountain fold
153. `P132`: I2 closed with I2 itself, flap on I2, 4.6 mm, mountain fold
154. `P135`: I2 closed with I2 itself, flap on I2, 12.7 mm, mountain fold

### Phase E. Join I2 to the I1+I3 cluster (38 pairs)

155. `P001`: I3 and I2, flap on I2, 4.6 mm, valley fold
156. `P002`: I2 and I3, flap on I2, 5.7 mm, mountain fold
157. `P004`: I3 and I2, flap on I3, 4.6 mm, valley fold
158. `P045`: I2 and I1, flap on I2, 16.6 mm, mountain fold
159. `P046`: I2 and I1, flap on I1, 5.7 mm, mountain fold
160. `P049`: I2 and I1, flap on I2, 16.4 mm, mountain fold
161. `P050`: I2 and I1, flap on I2, 4.8 mm, mountain fold
162. `P051`: I2 and I1, flap on I1, 70.0 mm, mountain fold
163. `P052`: I2 and I3, flap on I2, 4.8 mm, mountain fold
164. `P053`: I2 and I3, flap on I2, 5.7 mm, mountain fold
165. `P055`: I2 and I1, flap on I2, 4.8 mm, mountain fold
166. `P056`: I2 and I1, flap on I2, 4.8 mm, mountain fold
167. `P057`: I1 and I2, flap on I1, 4.8 mm, mountain fold
168. `P058`: I2 and I1, flap on I2, 4.8 mm, mountain fold
169. `P059`: I1 and I2, flap on I2, 4.8 mm, mountain fold
170. `P060`: I2 and I1, flap on I2, 4.8 mm, mountain fold
171. `P073`: I3 and I2, flap on I3, 28.4 mm, mountain fold
172. `P074`: I3 and I2, flap on I3, 70.0 mm, mountain fold
173. `P075`: I3 and I2, flap on I3, 5.7 mm, mountain fold
174. `P076`: I3 and I2, flap on I3, 28.4 mm, mountain fold
175. `P090`: I3 and I2, flap on I2, 12.5 mm, valley fold
176. `P094`: I3 and I2, flap on I3, 12.7 mm, valley fold
177. `P109`: I2 and I1, flap on I2, 16.4 mm, mountain fold
178. `P110`: I2 and I1, flap on I2, 28.7 mm, mountain fold
179. `P111`: I2 and I1, flap on I2, 25.4 mm, mountain fold
180. `P112`: I2 and I1, flap on I2, 28.4 mm, mountain fold
181. `P128`: I3 and I2, flap on I3, 12.2 mm, mountain fold
182. `P129`: I3 and I2, flap on I2, 2.4 mm, mountain fold
183. `P131`: I2 and I3, flap on I2, 4.5 mm, mountain fold
184. `P133`: I2 and I3, flap on I2, 4.5 mm, mountain fold
185. `P134`: I2 and I1, flap on I1, 12.7 mm, valley fold
186. `P136`: I2 and I3, flap on I2, 12.0 mm, mountain fold
187. `P137`: I2 and I3, flap on I2, 2.4 mm, mountain fold
188. `P138`: I2 and I3, flap on I2, 12.5 mm, mountain fold
189. `P139`: I2 and I1, flap on I2, 12.5 mm, valley fold
190. `P141`: I2 and I1, flap on I2, 4.8 mm, mountain fold
191. `P142`: I2 and I1, flap on I2, 4.8 mm, valley fold
192. `P143`: I2 and I1, flap on I2, 12.2 mm, mountain fold

### Phase F. Last glue seam

193. `P070`: I1 and I3, flap on I1, 70.0 mm, mountain fold  (see the next section)


## Last glue seam

Choose `P070`: `I1` and `I3`, 70.0 mm (the longest pair, equal to `P051` and `P074`), mountain fold of only 10.6 degrees so nearly flat and straight, with a 5.0 mm high glue flap on `I1`. The model is closed, so the last seam needs to be on the underside/back; reasons for choosing `P070`: it is long, straight, with a small angle so the flap presses flat easily, and the 5.0 mm flap is the widest kind.
Note: the `project.py show` data does not say which pair is on the underside. Before gluing, check on the printout that `P070` is on the underside/back; if not, use `P051` (`I1`-`I2`, flap on `I1`) or `P074` (`I3`-`I2`, flap on `I3`), both 70.0 mm, as the last seam and glue `P070` earlier.
How to glue: brush glue onto the flap, slip tweezers or a toothpick in to press from the outside, and hold with a clip for 1-2 minutes. Wait for all the other edges to dry completely before gluing the last seam.

## Tips

- Pairs with auto-hidden flaps (`P003`, `P008`, `P179`, all in `I3`): there is no glue flap, so glue edge to edge. Use thin paper tape on the back (inside face), or glue a thin strip of paper; no glue directly between the two edges. You can ask for a glue flap with `/edit-flap lantern show P003` (likewise `P008`, `P179`) and then export again.
- Short pairs (under 5.0 mm) with very small flaps: use tweezers, little glue, press 10-15 seconds and move on; glue the short pairs of the cluster you are building at the same time to avoid having to put tweezers into a closed cavity.
- Cut each flap along the thin light line; do not cut through the flap's base fold line. Fold the flap before applying glue.
- The `P…` labels are printed next to the glue edges: glue `P…` to the matching `P…`, apply glue on the flap of whichever piece holds it; check the ID on both sides before pressing.
- After finishing each phase A-E, let it dry before moving to the next phase so the shape does not buckle.
