# Hướng dẫn lắp ráp: helm (mũ giáp)

## Tổng quan

- Số mảnh: 6 (I1 đến I6). Số trang in: 4 (A4, in 100%).
- Số cặp mép dán: 165 (140 cặp nối hai mảnh khác nhau, 25 cặp nội bộ trong cùng một mảnh). Tai dán ẩn: 0.
- Chiều cao mô hình: 150 mm. Số mặt: 350.
- Đường gập nhìn thấy bên trong mảnh: 275 (192 gập lồi, 83 gập lõm). Trên 165 cặp: 108 cặp gập lồi, 46 gập lõm, 11 phẳng.
- Dạng mô hình: vỏ mỏng **hở**, 2 vòng biên (miệng mũ và lỗ mặt), không phải khối kín. Khi dán, tay và nhíp vào được từ miệng mũ và lỗ mặt.
- Vị trí mảnh trên trang: trang 1 có I4 và I5; trang 2 có I2 và I6; trang 3 có I1; trang 4 có I3.

| Mảnh | Trang | Diện tích (mm²) | Số mặt |
|---|---|---|---|
| I1 | 3 | 13020.2 | 65 |
| I2 | 2 | 10742.7 | 44 |
| I3 | 4 | 8061.6 | 89 |
| I4 | 1 | 7208.1 | 61 |
| I5 | 1 | 6003.0 | 50 |
| I6 | 2 | 4609.1 | 41 |

Ghép nối giữa các mảnh (số cặp chung): I3-I6 36, I3-I4 28, I1-I5 21, I4-I5 21, I1-I2 16, I2-I5 7, I4-I6 7, I1-I4 4.

## Chuẩn bị

- Giấy: **200 gsm** (mô hình cao 150 mm nhưng 350 mặt nhỏ và nhiều góc gập sắc, vỏ hở nên cần độ cứng; khoảng 200-250 gsm theo chuẩn in cho mô hình nhiều mặt). Mực in nên khô hẳn trước khi rạch.
- In ở **100%** (Actual size), tắt Fit to page. Sau khi in, đo thước 50 mm ở mỗi trang; lệch nghĩa là máy in đã co/giãn, in lại.
- Cắt theo nét liền 0.35 mm. Tai dán cắt theo hai cạnh bên và cạnh tự do nét mảnh nhạt; cạnh gốc tai dán là đường gập.
- Rạch nhẹ mọi đường gập (kim đan hoặc bút hết mực, thước kim loại, chỉ ấn lõm, không cắt xuyên). Rạch cả cạnh gốc tai dán.
- Keo: keo sữa (PVA) đặc, bôi mỏng bằng tăm; tai nhỏ dưới 3 mm cần chấm keo bằng đầu tăm. Chuẩn bị nhíp, kẹp giấy nhỏ, que tre dài để ép từ trong lòng mũ.
- Kiểm tra hướng mặt: mặt in là mặt **ngoài** mô hình. Cảnh báo `ORIENTATION_GUESSED` cho 1 mảnh (chiều pháp tuyến chọn theo quy tắc hướng ra xa tâm); đối chiếu `work/preview_3d.png` (mặt cam là mặt trong) trước khi dán hàng loạt. Cảnh báo `OPEN_MESH` (32 cạnh biên, 2 vòng) là đúng với mũ hở.
- Đánh dấu ID cặp trên bản in (`P001`...) và ID mảnh (`I1`...) để dò bước dán; ID cạnh `E…` không có trên bản in.

## Gập

Gập trước khi dán, từng mảnh một, **góc lớn trước** (`angle_deg` giảm dần). Nhìn từ mặt in: gập lồi (nét chấm gạch) nhô lên về phía người nhìn; gập lõm (nét đứt đều) lõm xuống. Gập tai dán về mặt sau tờ giấy (vào trong mô hình).

| Mảnh | Gập lồi | Gập lõm | Ba đường góc lớn nhất (ID, loại, góc) |
|---|---|---|---|
| I1 | 19 | 32 | `E502` lõm 135.6°; `E337` lồi 125.8°; `E497` lõm 107.6° |
| I2 | 21 | 16 | `E070` lồi 123.6°; `E477` lõm 123.4°; `E400` lồi 111.0° |
| I3 | 53 | 13 | `E222` lõm 63.0°; `E474` lõm 63.0°; `E306` lồi 62.6° |
| I4 | 46 | 5 | `E044` lồi 110.2°; `E108` lồi 72.2°; `E111` lồi 72.2° |
| I5 | 29 | 12 | `E335` lồi 128.0°; `E084` lồi 126.4°; `E389` lõm 45.5° |
| I6 | 24 | 5 | `E263` lồi 63.3°; `E221` lõm 54.5°; `E215` lõm 53.8° |

Tổng: 192 gập lồi, 83 gập lõm (275 đường). Thứ tự gập các mảnh: theo thứ tự dán I1, I5, I4, I3, I6, I2. Đường góc nhỏ (vài độ) chỉ cần miết nhẹ để tạo cong; đường trên 100° (như `E502`, `E335`, `E084`, `E337`) gập dứt khoát rồi miết lại.
Các cặp mép dán phẳng (`flat`: P017, P036, P047, P050, P063, P087, P127, P131, P160, P161, P165): hai mảnh nối thẳng hàng, dán phẳng, không gập.

## Thứ tự dán

Quy tắc: bắt đầu từ mảnh lớn nhất (I1, 13020.2 mm²), mỗi lần thêm mảnh kề có nhiều cặp chung nhất với phần đã dựng (I5: 21 cặp với I1; I4: 25 cặp với I1+I5; I3: 28 cặp với I4; I6: 43 cặp với I3+I4; I2 sau cùng: 23 cặp với I1+I5). Trong mỗi giai đoạn dán cặp dài trước để định hình, cặp tai nhỏ để sau. Mỗi dòng: ID cặp, hai mảnh nối, mảnh giữ tai dán, độ dài, loại gập và góc sau khi dán.

### Giai đoạn A. I1 (khởi đầu, trang 3): đóng các cặp nội bộ của I1

1. `P154`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 83.6 mm; gập lõm (31.3°).
2. `P155`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 76.1 mm; gập lõm (32.6°).
3. `P152`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 73.7 mm; gập lõm (25.8°).
4. `P027`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 21.0 mm; gập lõm (26.0°).
5. `P028`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 19.7 mm; gập lồi (168.7°).
6. `P164`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 13.6 mm; gập lõm (15.6°).
7. `P149`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 13.6 mm; gập lõm (45.2°).
8. `P153`: I1 với I1 (cặp nội bộ, cùng một mảnh); tai dán ở I1; dài 9.0 mm; gập lõm (139.4°).

### Giai đoạn B. Gắn I5 (trang 1) vào I1

9. `P006`: I5 với I1; tai dán ở I1; dài 28.5 mm; gập lồi (7.7°).
10. `P010`: I5 với I1; tai dán ở I1; dài 22.7 mm; gập lồi (31.8°).
11. `P025`: I1 với I5; tai dán ở I5; dài 20.7 mm; gập lõm (9.5°).
12. `P054`: I5 với I1; tai dán ở I5; dài 20.3 mm; gập lõm (45.5°).
13. `P130`: I5 với I1; tai dán ở I5; dài 18.9 mm; gập lồi (52.1°).
14. `P021`: I5 với I1; tai dán ở I5; dài 18.2 mm; gập lõm (30.5°).
15. `P022`: I5 với I1; tai dán ở I5; dài 18.2 mm; gập lõm (30.5°).
16. `P083`: I5 với I1; tai dán ở I5; dài 17.5 mm; gập lồi (12.0°).
17. `P122`: I1 với I5; tai dán ở I1; dài 16.1 mm; gập lõm (23.2°).
18. `P048`: I1 với I5; tai dán ở I1; dài 16.1 mm; gập lõm (23.2°).
19. `P103`: I1 với I5; tai dán ở I1; dài 15.8 mm; gập lõm (7.3°).
20. `P029`: I5 với I1; tai dán ở I5; dài 15.4 mm; gập lồi (27.6°).
21. `P024`: I1 với I5; tai dán ở I5; dài 14.5 mm; gập lõm (28.3°).
22. `P026`: I1 với I5; tai dán ở I1; dài 13.8 mm; gập lồi (125.7°).
23. `P161`: I1 với I5; tai dán ở I1; dài 11.7 mm; phẳng, không gập (góc 1.7°).
24. `P105`: I5 với I1; tai dán ở I1; dài 11.2 mm; gập lồi (14.7°).
25. `P121`: I1 với I5; tai dán ở I1; dài 10.0 mm; gập lồi (23.6°).
26. `P023`: I1 với I5; tai dán ở I1; dài 9.8 mm; gập lồi (130.4°).
27. `P160`: I1 với I5; tai dán ở I5; dài 9.6 mm; phẳng, không gập (góc 0.6°).
28. `P104`: I5 với I1; tai dán ở I5; dài 9.6 mm; gập lõm (29.6°).
29. `P007`: I1 với I5; tai dán ở I1; dài 9.3 mm; gập lồi (38.4°).

### Giai đoạn C1. Gắn I4 (trang 1) vào I5

30. `P090`: I4 với I5; tai dán ở I4; dài 25.4 mm; gập lồi (18.8°).
31. `P003`: I4 với I5; tai dán ở I4; dài 25.4 mm; gập lồi (18.8°).
32. `P034`: I5 với I4; tai dán ở I5; dài 18.2 mm; gập lồi (6.6°).
33. `P089`: I5 với I4; tai dán ở I5; dài 18.2 mm; gập lồi (6.6°).
34. `P035`: I4 với I5; tai dán ở I4; dài 17.7 mm; gập lồi (10.5°).
35. `P094`: I4 với I5; tai dán ở I4; dài 17.7 mm; gập lồi (10.5°).
36. `P004`: I5 với I4; tai dán ở I4; dài 16.2 mm; gập lõm (37.1°).
37. `P109`: I5 với I4; tai dán ở I4; dài 16.2 mm; gập lõm (37.1°).
38. `P037`: I4 với I5; tai dán ở I4; dài 15.8 mm; gập lồi (4.1°).
39. `P106`: I4 với I5; tai dán ở I4; dài 14.8 mm; gập lồi (9.5°).
40. `P055`: I4 với I5; tai dán ở I5; dài 14.8 mm; gập lồi (11.7°).
41. `P096`: I5 với I4; tai dán ở I5; dài 14.6 mm; gập lồi (11.2°).
42. `P033`: I5 với I4; tai dán ở I5; dài 14.6 mm; gập lồi (11.2°).
43. `P057`: I4 với I5; tai dán ở I4; dài 13.4 mm; gập lồi (11.0°).
44. `P128`: I5 với I4; tai dán ở I5; dài 13.0 mm; gập lồi (102.2°).
45. `P030`: I4 với I5; tai dán ở I4; dài 12.9 mm; gập lõm (51.5°).
46. `P031`: I4 với I5; tai dán ở I4; dài 12.9 mm; gập lõm (51.5°).
47. `P032`: I5 với I4; tai dán ở I5; dài 12.4 mm; gập lồi (18.1°).
48. `P100`: I5 với I4; tai dán ở I5; dài 12.4 mm; gập lồi (18.1°).
49. `P108`: I5 với I4; tai dán ở I4; dài 12.4 mm; gập lồi (110.1°).
50. `P107`: I4 với I5; tai dán ở I5; dài 11.5 mm; gập lồi (11.8°).

### Giai đoạn C2. Nối tiếp I4 với I1

51. `P056`: I4 với I1; tai dán ở I4; dài 14.3 mm; gập lõm (41.1°).
52. `P014`: I1 với I4; tai dán ở I1; dài 14.0 mm; gập lõm (25.1°).
53. `P013`: I1 với I4; tai dán ở I1; dài 13.0 mm; gập lồi (102.1°).
54. `P165`: I4 với I1; tai dán ở I4; dài 11.4 mm; phẳng, không gập (góc 1.8°).

### Giai đoạn D1. I3 (trang 4): đóng các cặp nội bộ của I3 trước khi gắn

55. `P075`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 28.3 mm; gập lồi (39.2°).
56. `P095`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 27.5 mm; gập lồi (49.0°).
57. `P069`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 25.5 mm; gập lồi (56.7°).
58. `P070`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 25.4 mm; gập lồi (46.2°).
59. `P073`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 25.1 mm; gập lồi (44.7°).
60. `P085`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 24.7 mm; gập lồi (56.1°).
61. `P086`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 24.7 mm; gập lồi (60.2°).
62. `P088`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 24.1 mm; gập lồi (61.4°).
63. `P087`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 13.3 mm; phẳng, không gập (góc 1.8°).
64. `P071`: I3 với I3 (cặp nội bộ, cùng một mảnh); tai dán ở I3; dài 3.4 mm; gập lồi (27.9°). **tai rất nhỏ (2.1 mm), dùng nhíp và một chấm keo**

### Giai đoạn D2. Gắn I3 vào I4

65. `P038`: I3 với I4; tai dán ở I3; dài 21.7 mm; gập lồi (8.2°).
66. `P043`: I3 với I4; tai dán ở I3; dài 20.9 mm; gập lồi (5.0°).
67. `P136`: I3 với I4; tai dán ở I3; dài 20.9 mm; gập lồi (5.0°).
68. `P040`: I3 với I4; tai dán ở I3; dài 20.4 mm; gập lồi (8.1°).
69. `P005`: I3 với I4; tai dán ở I3; dài 19.3 mm; gập lồi (23.4°).
70. `P093`: I3 với I4; tai dán ở I3; dài 19.3 mm; gập lồi (23.4°).
71. `P012`: I4 với I3; tai dán ở I4; dài 18.9 mm; gập lồi (11.1°).
72. `P002`: I3 với I4; tai dán ở I4; dài 18.3 mm; gập lồi (12.0°).
73. `P092`: I3 với I4; tai dán ở I4; dài 18.3 mm; gập lồi (12.0°).
74. `P008`: I4 với I3; tai dán ở I4; dài 17.4 mm; gập lồi (22.1°).
75. `P097`: I3 với I4; tai dán ở I3; dài 17.3 mm; gập lồi (21.7°).
76. `P009`: I3 với I4; tai dán ở I3; dài 17.3 mm; gập lồi (21.7°).
77. `P050`: I3 với I4; tai dán ở I4; dài 15.3 mm; phẳng, không gập (góc 0.6°).
78. `P091`: I3 với I4; tai dán ở I3; dài 15.1 mm; gập lồi (31.8°).
79. `P001`: I3 với I4; tai dán ở I3; dài 15.1 mm; gập lồi (31.8°).
80. `P036`: I3 với I4; tai dán ở I4; dài 14.6 mm; phẳng, không gập (góc 1.8°).
81. `P039`: I3 với I4; tai dán ở I4; dài 11.9 mm; gập lồi (8.2°).
82. `P137`: I4 với I3; tai dán ở I3; dài 11.3 mm; gập lồi (16.7°).
83. `P044`: I4 với I3; tai dán ở I3; dài 11.3 mm; gập lồi (16.7°).
84. `P011`: I4 với I3; tai dán ở I3; dài 11.2 mm; gập lồi (15.7°).
85. `P015`: I4 với I3; tai dán ở I4; dài 10.4 mm; gập lồi (70.1°).
86. `P045`: I4 với I3; tai dán ở I4; dài 10.1 mm; gập lồi (60.4°).
87. `P046`: I4 với I3; tai dán ở I4; dài 9.1 mm; gập lồi (61.5°).
88. `P047`: I3 với I4; tai dán ở I4; dài 6.1 mm; phẳng, không gập (góc 0.8°).
89. `P066`: I4 với I3; tai dán ở I4; dài 5.8 mm; gập lồi (7.9°).
90. `P138`: I4 với I3; tai dán ở I4; dài 5.8 mm; gập lồi (7.9°).
91. `P081`: I4 với I3; tai dán ở I4; dài 2.9 mm; gập lồi (26.1°). **tai rất nhỏ (1.8 mm), dùng nhíp và một chấm keo**
92. `P082`: I4 với I3; tai dán ở I4; dài 2.9 mm; gập lồi (26.1°). **tai rất nhỏ (1.8 mm), dùng nhíp và một chấm keo**

### Giai đoạn E1. Gắn I6 (trang 2) vào I3

93. `P074`: I6 với I3; tai dán ở I6; dài 32.2 mm; gập lồi (62.6°).
94. `P076`: I6 với I3; tai dán ở I3; dài 27.5 mm; gập lồi (49.0°).
95. `P101`: I3 với I6; tai dán ở I3; dài 26.3 mm; gập lồi (51.6°).
96. `P063`: I6 với I3; tai dán ở I3; dài 26.0 mm; phẳng, không gập (góc 2.7°).
97. `P141`: I3 với I6; tai dán ở I3; dài 25.4 mm; gập lõm (53.7°).
98. `P059`: I6 với I3; tai dán ở I6; dài 25.4 mm; gập lõm (53.7°).
99. `P068`: I6 với I3; tai dán ở I6; dài 24.7 mm; gập lồi (56.1°).
100. `P067`: I6 với I3; tai dán ở I6; dài 24.7 mm; gập lồi (60.2°).
101. `P072`: I3 với I6; tai dán ở I6; dài 24.1 mm; gập lồi (61.4°).
102. `P062`: I6 với I3; tai dán ở I3; dài 24.1 mm; gập lõm (56.5°).
103. `P143`: I3 với I6; tai dán ở I3; dài 24.1 mm; gập lõm (56.6°).
104. `P144`: I3 với I6; tai dán ở I3; dài 23.4 mm; gập lõm (53.8°).
105. `P132`: I6 với I3; tai dán ở I3; dài 21.3 mm; gập lồi (22.3°).
106. `P041`: I6 với I3; tai dán ở I6; dài 21.2 mm; gập lồi (9.4°).
107. `P133`: I6 với I3; tai dán ở I6; dài 21.2 mm; gập lồi (9.4°).
108. `P135`: I3 với I6; tai dán ở I6; dài 21.1 mm; gập lồi (8.9°).
109. `P145`: I3 với I6; tai dán ở I3; dài 20.4 mm; gập lõm (54.5°).
110. `P146`: I3 với I6; tai dán ở I6; dài 20.1 mm; gập lõm (58.9°).
111. `P065`: I6 với I3; tai dán ở I3; dài 20.1 mm; gập lõm (58.9°).
112. `P134`: I6 với I3; tai dán ở I6; dài 18.4 mm; gập lồi (13.6°).
113. `P142`: I3 với I6; tai dán ở I3; dài 18.0 mm; gập lõm (62.3°).
114. `P061`: I6 với I3; tai dán ở I6; dài 18.0 mm; gập lõm (62.3°).
115. `P049`: I6 với I3; tai dán ở I3; dài 17.7 mm; gập lồi (17.8°).
116. `P042`: I3 với I6; tai dán ở I3; dài 17.4 mm; gập lồi (25.5°).
117. `P099`: I6 với I3; tai dán ở I3; dài 17.4 mm; gập lồi (22.1°).
118. `P016`: I6 với I3; tai dán ở I6; dài 15.1 mm; gập lồi (100.5°).
119. `P084`: I3 với I6; tai dán ở I6; dài 14.1 mm; gập lồi (20.2°).
120. `P058`: I6 với I3; tai dán ở I3; dài 12.9 mm; gập lồi (86.1°).
121. `P060`: I6 với I3; tai dán ở I6; dài 12.9 mm; gập lõm (52.5°).
122. `P140`: I3 với I6; tai dán ở I3; dài 12.9 mm; gập lõm (57.8°).
123. `P102`: I3 với I6; tai dán ở I3; dài 12.3 mm; gập lồi (28.4°).
124. `P080`: I6 với I3; tai dán ở I6; dài 12.3 mm; gập lồi (23.7°).
125. `P064`: I6 với I3; tai dán ở I6; dài 8.3 mm; gập lồi (5.0°).
126. `P077`: I3 với I6; tai dán ở I3; dài 2.2 mm; gập lồi (22.0°). **tai rất nhỏ (1.4 mm), dùng nhíp và một chấm keo**
127. `P078`: I3 với I6; tai dán ở I3; dài 2.2 mm; gập lồi (23.1°). **tai rất nhỏ (1.4 mm), dùng nhíp và một chấm keo**
128. `P079`: I3 với I6; tai dán ở I3; dài 2.1 mm; gập lồi (12.8°). **tai rất nhỏ (1.3 mm), dùng nhíp và một chấm keo**

### Giai đoạn E2. Nối tiếp I6 với I4

129. `P131`: I6 với I4; tai dán ở I4; dài 21.7 mm; phẳng, không gập (góc 1.5°).
130. `P017`: I6 với I4; tai dán ở I6; dài 21.0 mm; phẳng, không gập (góc 3.0°).
131. `P127`: I6 với I4; tai dán ở I4; dài 15.3 mm; phẳng, không gập (góc 0.6°).
132. `P126`: I4 với I6; tai dán ở I4; dài 13.9 mm; gập lồi (15.9°).
133. `P129`: I6 với I4; tai dán ở I6; dài 13.7 mm; gập lồi (18.5°).
134. `P098`: I6 với I4; tai dán ở I6; dài 11.5 mm; gập lồi (3.1°).
135. `P125`: I4 với I6; tai dán ở I6; dài 11.2 mm; gập lồi (15.7°).

### Giai đoạn F1. I2 (trang 2): đóng các cặp nội bộ của I2 trước khi gắn

136. `P157`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 19.8 mm; gập lõm (46.3°).
137. `P123`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 19.7 mm; gập lồi (169.8°).
138. `P148`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 19.6 mm; gập lõm (145.4°).
139. `P139`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 17.2 mm; gập lồi (141.5°).
140. `P156`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 16.5 mm; gập lõm (67.6°).
141. `P124`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 16.4 mm; gập lồi (146.8°).
142. `P147`: I2 với I2 (cặp nội bộ, cùng một mảnh); tai dán ở I2; dài 16.4 mm; gập lõm (134.0°).

### Giai đoạn F2. Gắn I2 vào I5

143. `P118`: I2 với I5; tai dán ở I2; dài 35.9 mm; gập lõm (28.8°).
144. `P111`: I5 với I2; tai dán ở I5; dài 28.5 mm; gập lồi (7.7°).
145. `P117`: I2 với I5; tai dán ở I2; dài 22.8 mm; gập lồi (16.8°).
146. `P112`: I5 với I2; tai dán ở I2; dài 15.4 mm; gập lồi (27.6°).
147. `P119`: I2 với I5; tai dán ở I5; dài 10.6 mm; gập lồi (27.3°).
148. `P110`: I2 với I5; tai dán ở I2; dài 9.3 mm; gập lồi (38.4°).
149. `P120`: I5 với I2; tai dán ở I5; dài 6.7 mm; gập lồi (6.6°).

### Giai đoạn F3. Gắn I2 vào I1 (chừa hai cặp dài P151, P150 đến cuối)

150. `P053`: I1 với I2; tai dán ở I2; dài 22.8 mm; gập lồi (16.8°).
151. `P113`: I1 với I2; tai dán ở I1; dài 22.7 mm; gập lồi (31.8°).
152. `P114`: I2 với I1; tai dán ở I1; dài 20.7 mm; gập lõm (9.5°).
153. `P158`: I1 với I2; tai dán ở I2; dài 20.4 mm; gập lõm (30.4°).
154. `P163`: I1 với I2; tai dán ở I2; dài 19.9 mm; gập lõm (45.1°).
155. `P052`: I2 với I1; tai dán ở I1; dài 19.2 mm; gập lồi (16.2°).
156. `P162`: I1 với I2; tai dán ở I1; dài 16.5 mm; gập lõm (56.1°).
157. `P019`: I1 với I2; tai dán ở I1; dài 16.4 mm; gập lồi (144.0°).
158. `P116`: I2 với I1; tai dán ở I2; dài 16.3 mm; gập lõm (45.6°).
159. `P020`: I1 với I2; tai dán ở I1; dài 15.2 mm; gập lõm (22.9°).
160. `P018`: I1 với I2; tai dán ở I2; dài 15.0 mm; gập lồi (29.6°).
161. `P115`: I2 với I1; tai dán ở I1; dài 13.8 mm; gập lồi (129.2°).
162. `P159`: I1 với I2; tai dán ở I2; dài 13.7 mm; gập lõm (19.5°).
163. `P051`: I1 với I2; tai dán ở I1; dài 10.6 mm; gập lồi (27.3°).
164. `P151`: I1 với I2; tai dán ở I2; dài 78.6 mm; gập lồi (88.0°).
165. `P150`: I1 với I2; tai dán ở I1; dài 82.8 mm; gập lồi (87.4°).

## Mép dán cuối

- Cặp **P150**, bước 165: I1 với I2, dài 82.8 mm, gập lồi 87.4°, tai dán ở I1 (cao 5.0 mm).
- Lý do: đây là cặp dài nhất trong các cặp nối hai mảnh khác nhau (kế tiếp: P151 78.6 mm, P118 35.9 mm; chỉ cặp nội bộ P154 của I1, 83.6 mm, dài hơn nhưng đã dán ở giai đoạn A), là một cạnh thẳng, và cả I1 lẫn I2 đều có cạnh biên hở (có trong danh sách cạnh biên của `OPEN_MESH`: I1 và I2 đều xuất hiện) nên có thể đưa tay hoặc nhíp vào từ miệng mũ hoặc lỗ mặt để ép tai dán từ phía trong. Vỏ hở nên không cần chọn cặp ở đáy hay lưng như mô hình kín.
- Trước khi dán thử khô: tìm P150 trên trang 3 (mảnh I1) và trang 2 (mảnh I2) để chắc cạnh nằm sát miệng mũ hoặc lỗ mặt. Nếu thực tế P150 nằm sâu trong khoang không với tới, đổi sang P151 (78.6 mm, tai ở I2) làm cặp cuối và dán P150 trước; phương án dự phòng thứ hai là P118 (35.9 mm, I2 với I5, tai ở I2).
- Bôi keo lên tai dán ở I1 trước, rồi đưa I2 vào ép từ ngoài, tay kia đỡ phía trong bằng que tre. Giữ ép khoảng 30 giây.

## Mẹo

- Dán thử khô từng giai đoạn (không keo) để kiểm tra khớp trước khi bôi keo.
- Cặp có góc rất lớn (P123 169.8°, P028 168.7°, P124 146.8°, P148 145.4°, P019 144.0°, P139 141.5°, P153 139.4°, P147 134.0°, P023 130.4°): hai mặt gần gập sát vào nhau; gập tai dán thật sắc, kẹp giấy giữ đến khô.
- Tai rất nhỏ (cao dưới 3 mm): P071, P077, P078, P079, P081, P082; chấm keo bằng đầu tăm, giữ bằng nhíp 20 đến 30 giây.
- Các cặp P069, P070, P073, P075, P085, P086, P088, P095 (I3 với I3, dài 24.1 đến 28.3 mm, gập lồi 39.2° đến 61.4°) là sườn chính của I3: dán đủ, ép chắc.
- Keo khô chậm ở giấy 200 gsm: mỗi giai đoạn dán xong nên chờ keo se rồi mới sang giai đoạn kế để vỏ không méo.
- Lệch thước 50 mm trên bản in nghĩa là sai tỷ lệ: không dán, in lại ở 100%.
