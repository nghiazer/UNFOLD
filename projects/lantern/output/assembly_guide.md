# Hướng dẫn lắp ráp: lantern

## Tổng quan

- Số mảnh: 3 (`I1`, `I2`, `I3`); số trang: 3 (A4); số cặp mép dán: 193; chiều cao mô hình: 150.0 mm.
- Trang 1: `I3`; trang 2: `I1`; trang 3: `I2`. Lưới kín (đèn lồng), cắt theo ranh giới UV/vật liệu.
- Cặp theo mảnh: `I1`-`I1` 41, `I3`-`I3` 34, `I2`-`I2` 13 (mép trong cùng một mảnh); `I1`-`I3` 67, `I1`-`I2` 20, `I2`-`I3` 18 (giữa hai mảnh).
- Có 3 tai dán tự ẩn (FLAP_AUTO_HIDDEN, cạnh quá ngắn): `P003` (4.6 mm), `P008` (4.5 mm), `P179` (3.7 mm). Cả ba đều nằm trong `I3`.
- Cặp ngắn dưới 5.0 mm: 73 cặp (tai dán cao tối đa 2.9 mm, dạng TINY_FLAP); cần nhíp và keo ít.

## Chuẩn bị

- In ở **100%** (Actual size), tắt Fit to page / Scale to fit. Đo thước 50 mm trên mỗi trang; lệch nghĩa là máy in đã co/giãn, in lại.
- Giấy gợi ý: 180 gsm (khoảng 160-200 gsm cho mô hình cao 150.0 mm); không dùng giấy dày hơn vì có nhiều cạnh gập ngắn.
- Rạch đường gập nhẹ bằng bút bi hết mực hoặc đầu dao, có thước kim loại, trước khi cắt rời. Cắt theo nét liền đen 0.35 mm; tai dán cắt theo ba cạnh tự do nét mảnh nhạt.
- Keo: PVA đặc hoặc keo dán giấy gel, chấm bằng tăm lên tai dán; dùng nhíp để ép các tai ngắn. Tai dán rất nhỏ thì bôi keo ít để không trào ra mặt in.
- Dụng cụ: dao rọc giấy, thước kim loại, nhíp, tăm, kẹp giấy nhỏ để giữ mép khi keo chưa khô.

## Gập

Gập toàn bộ đường gập trong từng mảnh **trước khi dán**. Tổng 220 đường gập nhìn thấy: 28 gập lõm (nét đứt đều) và 192 gập lồi (nét chấm gạch). Nhìn từ mặt in: gập lồi nhô lên về phía người nhìn, gập lõm lõm xuống. Gập các đường lõm (góc lớn) trước, rồi mới gập lồi, trong mỗi nhóm đi từ góc lớn đến góc nhỏ.

| Mảnh | Trang | Gập lõm (số, góc lớn nhất đến nhỏ nhất) | Gập lồi (số, góc lớn nhất đến nhỏ nhất) |
|---|---|---|---|
| `I1` | 2 | 13: 69.5 đến 3.2 độ | 81: 39.5 đến 3.2 độ |
| `I2` | 3 | 3: 69.4 đến 5.3 độ | 33: 36.9 đến 5.1 độ |
| `I3` | 1 | 12: 69.4 đến 3.2 độ | 78: 41.8 đến 3.2 độ |

Đường gập có góc dưới ngưỡng 3.0 độ không được vẽ; các cặp `P088`, `P116`, `P118`, `P145`, `P155` có góc phẳng (dưới ngưỡng): chỉ dán, không gập.

Thứ tự gập mỗi mảnh: (1) gập lõm, góc lớn trước (khoảng 65-69 độ); (2) gập lồi, từ góc lớn đến nhỏ; (3) các nếp rất nhỏ (dưới 10 độ) chỉ ấn nhẹ, không gập sắc.

## Thứ tự dán

Nguyên tắc: dựng mảnh lớn nhất `I1` (22036.7 mm2) trước, rồi `I3` (kề `I1` qua 67 cặp), sau cùng `I2` (kề `I1` qua 20 cặp, kề `I3` qua 18 cặp). Trong mỗi giai đoạn đi theo ID tăng dần; cặp nào có vị trí kề nhau trên bản in thì dán liền nhau. Mỗi dòng ghi: cặp, hai mảnh, mảnh chứa tai dán, độ dài, kiểu gập. Với cặp trong cùng một mảnh, hai mép nằm trên cùng một tờ.

### Giai đoạn A. Dựng I1 (trang 2, mảnh lớn nhất) (41 cặp)

1. `P015`: I1 khép với chính I1, tai ở I1, 4.8 mm, gập lõm
2. `P016`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
3. `P021`: I1 khép với chính I1, tai ở I1, 12.5 mm, gập lõm
4. `P022`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
5. `P032`: I1 khép với chính I1, tai ở I1, 4.6 mm, gập lõm
6. `P033`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
7. `P061`: I1 khép với chính I1, tai ở I1, 70.0 mm, gập lồi
8. `P062`: I1 khép với chính I1, tai ở I1, 4.8 mm, gập lồi
9. `P063`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
10. `P064`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
11. `P066`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
12. `P067`: I1 khép với chính I1, tai ở I1, 4.8 mm, gập lồi
13. `P068`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
14. `P069`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
15. `P077`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
16. `P095`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
17. `P096`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
18. `P097`: I1 khép với chính I1, tai ở I1, 16.6 mm, gập lồi
19. `P098`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
20. `P099`: I1 khép với chính I1, tai ở I1, 25.4 mm, gập lồi
21. `P100`: I1 khép với chính I1, tai ở I1, 16.4 mm, gập lồi
22. `P101`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
23. `P102`: I1 khép với chính I1, tai ở I1, 4.6 mm, gập lồi
24. `P103`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
25. `P104`: I1 khép với chính I1, tai ở I1, 28.7 mm, gập lồi
26. `P105`: I1 khép với chính I1, tai ở I1, 25.4 mm, gập lồi
27. `P106`: I1 khép với chính I1, tai ở I1, 28.7 mm, gập lồi
28. `P107`: I1 khép với chính I1, tai ở I1, 5.1 mm, gập lồi
29. `P108`: I1 khép với chính I1, tai ở I1, 5.7 mm, gập lồi
30. `P113`: I1 khép với chính I1, tai ở I1, 25.4 mm, gập lồi
31. `P114`: I1 khép với chính I1, tai ở I1, 28.8 mm, gập lồi
32. `P117`: I1 khép với chính I1, tai ở I1, 28.4 mm, gập lồi
33. `P119`: I1 khép với chính I1, tai ở I1, 12.2 mm, gập lồi
34. `P120`: I1 khép với chính I1, tai ở I1, 12.2 mm, gập lồi
35. `P121`: I1 khép với chính I1, tai ở I1, 2.4 mm, gập lồi
36. `P124`: I1 khép với chính I1, tai ở I1, 2.7 mm, gập lồi
37. `P160`: I1 khép với chính I1, tai ở I1, 12.7 mm, gập lõm
38. `P161`: I1 khép với chính I1, tai ở I1, 12.4 mm, gập lồi
39. `P163`: I1 khép với chính I1, tai ở I1, 12.5 mm, gập lồi
40. `P165`: I1 khép với chính I1, tai ở I1, 12.2 mm, gập lồi
41. `P187`: I1 khép với chính I1, tai ở I1, 3.7 mm, gập lồi

### Giai đoạn B. Dựng I3 (trang 1) (34 cặp)

42. `P003`: I3 khép với chính I3, **không có tai dán, dán mép chạm mép**, 4.6 mm, gập lồi
43. `P005`: I3 khép với chính I3, tai ở I3, 2.4 mm, gập lồi
44. `P006`: I3 khép với chính I3, tai ở I3, 12.7 mm, gập lồi
45. `P007`: I3 khép với chính I3, tai ở I3, 4.5 mm, gập lồi
46. `P008`: I3 khép với chính I3, **không có tai dán, dán mép chạm mép**, 4.5 mm, gập lồi
47. `P009`: I3 khép với chính I3, tai ở I3, 2.4 mm, gập lồi
48. `P012`: I3 khép với chính I3, tai ở I3, 12.0 mm, gập lồi
49. `P017`: I3 khép với chính I3, tai ở I3, 4.5 mm, gập lồi
50. `P018`: I3 khép với chính I3, tai ở I3, 2.7 mm, gập lồi
51. `P020`: I3 khép với chính I3, tai ở I3, 4.5 mm, gập lồi
52. `P024`: I3 khép với chính I3, tai ở I3, 12.0 mm, gập lồi
53. `P027`: I3 khép với chính I3, tai ở I3, 12.0 mm, gập lồi
54. `P028`: I3 khép với chính I3, tai ở I3, 2.4 mm, gập lồi
55. `P029`: I3 khép với chính I3, tai ở I3, 4.6 mm, gập lồi
56. `P035`: I3 khép với chính I3, tai ở I3, 2.6 mm, gập lồi
57. `P036`: I3 khép với chính I3, tai ở I3, 5.0 mm, gập lõm
58. `P089`: I3 khép với chính I3, tai ở I3, 4.5 mm, gập lồi
59. `P091`: I3 khép với chính I3, tai ở I3, 12.0 mm, gập lồi
60. `P092`: I3 khép với chính I3, tai ở I3, 2.4 mm, gập lồi
61. `P093`: I3 khép với chính I3, tai ở I3, 12.7 mm, gập lồi
62. `P166`: I3 khép với chính I3, tai ở I3, 3.7 mm, gập lồi
63. `P167`: I3 khép với chính I3, tai ở I3, 3.7 mm, gập lồi
64. `P168`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
65. `P169`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
66. `P170`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
67. `P171`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
68. `P172`: I3 khép với chính I3, tai ở I3, 3.7 mm, gập lồi
69. `P173`: I3 khép với chính I3, tai ở I3, 3.7 mm, gập lồi
70. `P174`: I3 khép với chính I3, tai ở I3, 3.7 mm, gập lồi
71. `P175`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
72. `P176`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
73. `P177`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
74. `P178`: I3 khép với chính I3, tai ở I3, 11.1 mm, gập lồi
75. `P179`: I3 khép với chính I3, **không có tai dán, dán mép chạm mép**, 3.7 mm, gập lồi

### Giai đoạn C. Ghép I3 vào I1 (66 cặp)

76. `P010`: I3 và I1, tai ở I1, 12.5 mm, gập lõm
77. `P011`: I3 và I1, tai ở I1, 5.1 mm, gập lồi
78. `P013`: I3 và I1, tai ở I1, 11.5 mm, gập lồi
79. `P014`: I1 và I3, tai ở I1, 4.8 mm, gập lồi
80. `P019`: I1 và I3, tai ở I1, 4.8 mm, gập lồi
81. `P023`: I1 và I3, tai ở I1, 12.5 mm, gập lồi
82. `P025`: I1 và I3, tai ở I3, 11.5 mm, gập lồi
83. `P026`: I3 và I1, tai ở I3, 12.7 mm, gập lõm
84. `P030`: I3 và I1, tai ở I3, 4.6 mm, gập lõm
85. `P031`: I3 và I1, tai ở I3, 11.5 mm, gập lồi
86. `P034`: I1 và I3, tai ở I3, 4.6 mm, gập lồi
87. `P054`: I3 và I1, tai ở I1, 5.7 mm, gập lồi
88. `P065`: I1 và I3, tai ở I1, 25.4 mm, gập lồi
89. `P071`: I1 và I3, tai ở I1, 25.4 mm, gập lồi
90. `P072`: I1 và I3, tai ở I1, 5.1 mm, gập lồi
91. `P078`: I3 và I1, tai ở I3, 2.4 mm, gập lồi
92. `P079`: I1 và I3, tai ở I1, 12.0 mm, gập lồi
93. `P080`: I1 và I3, tai ở I3, 11.5 mm, gập lồi
94. `P081`: I3 và I1, tai ở I3, 12.5 mm, gập lồi
95. `P082`: I3 và I1, tai ở I3, 12.5 mm, gập lõm
96. `P083`: I1 và I3, tai ở I1, 12.0 mm, gập lồi
97. `P084`: I3 và I1, tai ở I3, 4.8 mm, gập lồi
98. `P085`: I3 và I1, tai ở I1, 4.8 mm, gập lõm
99. `P086`: I1 và I3, tai ở I1, 4.5 mm, gập lồi
100. `P087`: I3 và I1, tai ở I1, 4.8 mm, gập lồi
101. `P088`: I1 và I3, tai ở I1, 5.1 mm, gập phẳng
102. `P115`: I1 và I3, tai ở I3, 16.6 mm, gập lồi
103. `P116`: I1 và I3, tai ở I3, 14.2 mm, gập phẳng
104. `P118`: I3 và I1, tai ở I3, 16.5 mm, gập phẳng
105. `P122`: I1 và I3, tai ở I3, 4.5 mm, gập lồi
106. `P123`: I3 và I1, tai ở I3, 2.8 mm, gập lồi
107. `P125`: I1 và I3, tai ở I1, 12.2 mm, gập lồi
108. `P126`: I1 và I3, tai ở I1, 2.4 mm, gập lồi
109. `P127`: I1 và I3, tai ở I3, 2.8 mm, gập lồi
110. `P140`: I3 và I1, tai ở I1, 2.4 mm, gập lồi
111. `P144`: I1 và I3, tai ở I1, 4.5 mm, gập lồi
112. `P145`: I1 và I3, tai ở I1, 5.1 mm, gập phẳng
113. `P146`: I1 và I3, tai ở I3, 12.2 mm, gập lồi
114. `P147`: I3 và I1, tai ở I1, 12.4 mm, gập lồi
115. `P148`: I1 và I3, tai ở I1, 12.0 mm, gập lồi
116. `P149`: I3 và I1, tai ở I1, 12.2 mm, gập lồi
117. `P150`: I1 và I3, tai ở I1, 12.7 mm, gập lõm
118. `P151`: I1 và I3, tai ở I3, 12.2 mm, gập lồi
119. `P152`: I3 và I1, tai ở I3, 4.6 mm, gập lõm
120. `P153`: I3 và I1, tai ở I3, 4.6 mm, gập lõm
121. `P154`: I3 và I1, tai ở I1, 2.7 mm, gập lồi
122. `P155`: I1 và I3, tai ở I1, 12.0 mm, gập phẳng
123. `P156`: I3 và I1, tai ở I1, 2.4 mm, gập lồi
124. `P157`: I3 và I1, tai ở I1, 4.6 mm, gập lồi
125. `P158`: I1 và I3, tai ở I1, 4.5 mm, gập lồi
126. `P159`: I3 và I1, tai ở I3, 12.2 mm, gập lồi
127. `P162`: I1 và I3, tai ở I1, 12.0 mm, gập lồi
128. `P164`: I1 và I3, tai ở I1, 12.0 mm, gập lồi
129. `P180`: I3 và I1, tai ở I3, 3.7 mm, gập lồi
130. `P181`: I3 và I1, tai ở I3, 3.7 mm, gập lồi
131. `P182`: I3 và I1, tai ở I3, 11.1 mm, gập lồi
132. `P183`: I3 và I1, tai ở I3, 11.1 mm, gập lồi
133. `P184`: I3 và I1, tai ở I3, 11.1 mm, gập lồi
134. `P185`: I3 và I1, tai ở I3, 3.7 mm, gập lồi
135. `P186`: I1 và I3, tai ở I1, 3.7 mm, gập lồi
136. `P188`: I3 và I1, tai ở I3, 3.7 mm, gập lồi
137. `P189`: I3 và I1, tai ở I3, 11.1 mm, gập lồi
138. `P190`: I3 và I1, tai ở I3, 11.1 mm, gập lồi
139. `P191`: I3 và I1, tai ở I3, 11.1 mm, gập lồi
140. `P192`: I3 và I1, tai ở I3, 3.7 mm, gập lồi
141. `P193`: I3 và I1, tai ở I3, 3.7 mm, gập lồi

### Giai đoạn D. Dựng I2 (trang 3) (13 cặp)

142. `P037`: I2 khép với chính I2, tai ở I2, 28.4 mm, gập lồi
143. `P038`: I2 khép với chính I2, tai ở I2, 4.6 mm, gập lồi
144. `P039`: I2 khép với chính I2, tai ở I2, 16.6 mm, gập lồi
145. `P040`: I2 khép với chính I2, tai ở I2, 70.0 mm, gập lồi
146. `P041`: I2 khép với chính I2, tai ở I2, 28.4 mm, gập lồi
147. `P042`: I2 khép với chính I2, tai ở I2, 16.4 mm, gập lồi
148. `P043`: I2 khép với chính I2, tai ở I2, 28.4 mm, gập lồi
149. `P044`: I2 khép với chính I2, tai ở I2, 5.7 mm, gập lồi
150. `P047`: I2 khép với chính I2, tai ở I2, 70.0 mm, gập lồi
151. `P048`: I2 khép với chính I2, tai ở I2, 28.7 mm, gập lồi
152. `P130`: I2 khép với chính I2, tai ở I2, 12.2 mm, gập lồi
153. `P132`: I2 khép với chính I2, tai ở I2, 4.6 mm, gập lồi
154. `P135`: I2 khép với chính I2, tai ở I2, 12.7 mm, gập lồi

### Giai đoạn E. Ghép I2 vào cụm I1+I3 (38 cặp)

155. `P001`: I3 và I2, tai ở I2, 4.6 mm, gập lõm
156. `P002`: I2 và I3, tai ở I2, 5.7 mm, gập lồi
157. `P004`: I3 và I2, tai ở I3, 4.6 mm, gập lõm
158. `P045`: I2 và I1, tai ở I2, 16.6 mm, gập lồi
159. `P046`: I2 và I1, tai ở I1, 5.7 mm, gập lồi
160. `P049`: I2 và I1, tai ở I2, 16.4 mm, gập lồi
161. `P050`: I2 và I1, tai ở I2, 4.8 mm, gập lồi
162. `P051`: I2 và I1, tai ở I1, 70.0 mm, gập lồi
163. `P052`: I2 và I3, tai ở I2, 4.8 mm, gập lồi
164. `P053`: I2 và I3, tai ở I2, 5.7 mm, gập lồi
165. `P055`: I2 và I1, tai ở I2, 4.8 mm, gập lồi
166. `P056`: I2 và I1, tai ở I2, 4.8 mm, gập lồi
167. `P057`: I1 và I2, tai ở I1, 4.8 mm, gập lồi
168. `P058`: I2 và I1, tai ở I2, 4.8 mm, gập lồi
169. `P059`: I1 và I2, tai ở I2, 4.8 mm, gập lồi
170. `P060`: I2 và I1, tai ở I2, 4.8 mm, gập lồi
171. `P073`: I3 và I2, tai ở I3, 28.4 mm, gập lồi
172. `P074`: I3 và I2, tai ở I3, 70.0 mm, gập lồi
173. `P075`: I3 và I2, tai ở I3, 5.7 mm, gập lồi
174. `P076`: I3 và I2, tai ở I3, 28.4 mm, gập lồi
175. `P090`: I3 và I2, tai ở I2, 12.5 mm, gập lõm
176. `P094`: I3 và I2, tai ở I3, 12.7 mm, gập lõm
177. `P109`: I2 và I1, tai ở I2, 16.4 mm, gập lồi
178. `P110`: I2 và I1, tai ở I2, 28.7 mm, gập lồi
179. `P111`: I2 và I1, tai ở I2, 25.4 mm, gập lồi
180. `P112`: I2 và I1, tai ở I2, 28.4 mm, gập lồi
181. `P128`: I3 và I2, tai ở I3, 12.2 mm, gập lồi
182. `P129`: I3 và I2, tai ở I2, 2.4 mm, gập lồi
183. `P131`: I2 và I3, tai ở I2, 4.5 mm, gập lồi
184. `P133`: I2 và I3, tai ở I2, 4.5 mm, gập lồi
185. `P134`: I2 và I1, tai ở I1, 12.7 mm, gập lõm
186. `P136`: I2 và I3, tai ở I2, 12.0 mm, gập lồi
187. `P137`: I2 và I3, tai ở I2, 2.4 mm, gập lồi
188. `P138`: I2 và I3, tai ở I2, 12.5 mm, gập lồi
189. `P139`: I2 và I1, tai ở I2, 12.5 mm, gập lõm
190. `P141`: I2 và I1, tai ở I2, 4.8 mm, gập lồi
191. `P142`: I2 và I1, tai ở I2, 4.8 mm, gập lõm
192. `P143`: I2 và I1, tai ở I2, 12.2 mm, gập lồi

### Giai đoạn F. Mép dán cuối

193. `P070`: I1 và I3, tai ở I1, 70.0 mm, gập lồi  (xem mục sau)

## Mép dán cuối

Chọn `P070`: `I1` và `I3`, 70.0 mm (cặp dài nhất, ngang với `P051`, `P074`), gập lồi chỉ 10.6 độ nên gần phẳng và thẳng, tai dán cao 5.0 mm nằm ở `I1`. Mô hình kín, nên mép cuối cần nằm ở phía đáy/lưng; lý do chọn `P070`: dài, thẳng, góc nhỏ nên tai ép phẳng dễ, và tai 5.0 mm là loại rộng nhất.
Lưu ý: dữ liệu `project.py show` không cho biết cặp nào nằm ở đáy. Trước khi dán, kiểm lại trên bản in rằng `P070` ở phía đáy/lưng; nếu không, dùng `P051` (`I1`-`I2`, tai ở `I1`) hoặc `P074` (`I3`-`I2`, tai ở `I3`), cùng 70.0 mm, làm mép cuối và dán `P070` trước.
Cách dán: quét keo lên tai, luồn nhíp hoặc đưa que tăm vào ép từ ngoài, giữ bằng kẹp 1-2 phút. Chờ các mép khác khô hẳn trước khi dán mép cuối.

## Mẹo

- Cặp tự ẩn tai (`P003`, `P008`, `P179`, đều trong `I3`): không có tai dán, dán mép chạm mép. Dùng băng keo giấy mỏng dán phía sau (mặt trong), hoặc dán một dải giấy mỏng; không có keo trực tiếp giữa hai mép. Có thể xin tai dán bằng `/edit-flap lantern show P003` (tương tự `P008`, `P179`) rồi xuất lại.
- Các cặp ngắn (dưới 5.0 mm) có tai rất nhỏ: dùng nhíp, keo ít, ép 10-15 giây rồi đi tiếp; dán các cặp ngắn ở nhóm đang dựng cùng lúc để tránh phải đưa nhíp vào khoang kín.
- Cắt từng tai theo nét mảnh nhạt; không cắt qua đường gập gốc tai. Gập tai trước khi bôi keo.
- Nhãn `P…` in cạnh mép dán: dán `P…` khớp `P…`, tai ở mảnh nào thì phết keo ở tai đó; kiểm ID hai bên trước khi ép.
- Dán xong mỗi giai đoạn A-E, để khô trước khi sang giai đoạn tiếp để hình khối không bị xô.
