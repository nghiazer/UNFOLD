# Hướng dẫn lắp ráp: din097

## Tổng quan

- Số mảnh: 13 (I1 đến I13), 2 trang A4, 192 cặp mép dán (P001 đến P192), 323 đường gập nhìn thấy (204 gập lồi, 119 gập lõm).
- Chiều cao mô hình: 150.0 mm. Tai dán rộng 5.0 mm, không có tai dán ẩn.
- Lưới hở: 10 thân rời nhau, 34 cạnh biên. Lắp từng thân riêng, rồi đặt ghép lại theo ảnh `work/preview_3d.png`.
- Chiều pháp tuyến của 4 mảnh lưới hở được đoán theo quy tắc "hướng ra xa tâm"; nhìn `work/preview_3d.png`, mặt cam là mặt trong. Nếu thấy mặt in nằm bên trong thì báo lại trước khi cắt.

Các thân:

| Thân | Mảnh | Trang | Cặp mép dán |
|---|---|---|---|
| A (thân chính) | I1, I2, I3, I4 | I1 và I4 trang 1; I2 và I3 trang 2 | 178 |
| B | I7 | 1 | 5 (P188 đến P192) |
| C | I8 | 1 | 5 (P179 đến P183) |
| D | I9 | 1 | 4 (P184 đến P187) |
| E đến J | I5, I6, I10, I11, I12, I13 | 1 | 0 (không có mép dán) |

## Chuẩn bị

- Giấy: 200 gsm (khoảng giữa 160-200 gsm cho mô hình nhỏ và 200-250 gsm cho nhiều mặt phẳng). Thân A có 4 mảnh và 178 cặp mép nên nên dùng 200 gsm để mảnh giữ dáng.
- In ở 100% (Actual size), tắt "Fit to page". Đo thước 50 mm trên mỗi trang; lệch nghĩa là máy in đã co giãn, in lại.
- Rạch đường gập nhẹ bằng bút bi hết mực hoặc dao rạch, theo thước, trước khi cắt. Chỉ rạch trên mặt in, không xuyên giấy.
- Cắt theo nét liền (đen). Tai dán cắt theo ba cạnh tự do; cạnh gốc tai dán là đường gập.
- Keo: keo dán giấy đặc (PVA đặc) hoặc keo nến mỏng cho mép dài; tai dán chỉ rộng 5.0 mm nên bôi keo mỏng, không tràn. Cặp mép ngắn (dưới 5 mm) dùng kẹp nhỏ hoặc nhíp ép.
- Chuẩn bị thêm: nhíp, tăm, kẹp giấy nhỏ, thước kim loại.
- I1 (trang 1) và I2 (trang 2) nằm ở hai trang khác nhau; cặp P169 nối chúng, nên cắt cả hai trang trước khi dán.

## Gập

Làm trước khi dán, trong từng mảnh. Nhìn từ mặt in: gập lồi (nét chấm gạch) nhô lên về phía bạn; gập lõm (nét đứt đều) lõm xuống. Gập góc lớn trước, rồi giảm dần. Đường có `angle_deg` dưới 3 độ không vẽ (phẳng), bỏ qua.

| Mảnh | Gập lồi | Gập lõm | Các đường góc lớn nhất (gập trước) |
|---|---|---|---|
| I1 | 78 | 54 | E039 lõm 124.3 độ, E436 lồi 112.4, E510 lồi 110.2, E432 lồi 98.6 |
| I2 | 54 | 33 | E236 lồi 127.8, E522 lồi 110.2, E399 lồi 100.2, E402 lồi 94.8 |
| I3 | 33 | 17 | E243 lõm 118.1, E445 lồi 115.0, E447 lồi 109.1, E175 lồi 105.8 |
| I4 | 11 | 10 | E520 lồi 110.2, E343 lồi 95.2, E332 lồi 88.0, E341 lồi 84.2 |
| I5 | 7 | 0 | E533 lồi 81.0, E527 lồi 35.1, E586 lồi 28.8, E532 lồi 27.0 |
| I6 | 3 | 0 | E550 lồi 80.1, E551 lồi 17.5, E548 lồi 17.5 |
| I7 | 6 | 1 | E574 lồi 157.8, E572 lồi 64.5, E568 lồi 48.8, E571 lồi 31.0 |
| I8 | 6 | 1 | E534 lồi 121.8, E544 lồi 48.7, E539 lồi 38.3, E545 lồi 31.0 |
| I9 | 4 | 1 | E557 lồi 125.3, E556 lồi 105.4, E562 lồi 30.4, E558 lồi 13.0 |
| I12 | 1 | 1 | E596 lồi 16.4, E594 lõm 6.5 |
| I13 | 1 | 1 | E602 lồi 16.4, E601 lõm 6.5 |
| I10, I11 | 0 | 0 | không có đường gập (mỗi mảnh 2 mặt phẳng) |

Mã E chỉ có trong `work/unfold_preview.png`, không in trên giấy; trên giấy hãy tìm theo độ lớn góc và vị trí trong preview. Số lượng gập của I1 (132) và I2 (87) lớn: gập theo từng cụm, đối chiếu preview sau mỗi cụm.

## Thứ tự dán

### Thân A (I1, I2, I3, I4)

Bắt đầu từ I1 (diện tích lớn nhất, 13024.5 mm2), sau đó thêm I2 (28 cặp chung với I1), I3 (28 cặp chung với I2), I4 (13 cặp chung với I1). Mỗi mảnh được tạo hình riêng (mép trong mảnh) trước khi nối mảnh khác. Với cặp giữa hai mảnh, "tai Ix" cho biết tai dán nằm ở mảnh nào.

1. I1 tự khép: dán 59 mép trong mảnh, tai nằm ở chính I1: P010 (8.7 mm), P011 (8.2 mm), P012 (7.8 mm), P013 (13.2 mm), P014 (15.0 mm), P015 (11.3 mm), P016 (14.9 mm), P017 (15.5 mm), P018 (19.6 mm), P019 (13.7 mm), P020 (20.5 mm), P037 (5.0 mm), P039 (9.9 mm), P040 (21.0 mm), P041 (2.5 mm), P042 (8.6 mm), P043 (14.3 mm), P044 (2.4 mm), P045 (3.2 mm), P046 (9.9 mm), P047 (6.5 mm), P048 (7.6 mm), P051 (23.3 mm), P052 (5.1 mm), P077 (14.9 mm), P078 (21.4 mm), P079 (12.4 mm), P080 (20.4 mm), P103 (7.8 mm), P104 (7.7 mm), P105 (18.9 mm), P106 (8.1 mm), P107 (7.2 mm), P108 (4.2 mm), P109 (5.4 mm), P110 (8.3 mm), P111 (5.7 mm), P112 (6.7 mm), P113 (8.4 mm), P114 (5.9 mm), P115 (4.4 mm), P125 (7.7 mm), P138 (14.6 mm), P139 (15.7 mm), P140 (3.4 mm), P141 (8.6 mm), P142 (6.6 mm), P143 (6.5 mm), P144 (10.0 mm), P153 (8.8 mm), P154 (6.2 mm), P155 (5.4 mm), P156 (17.6 mm), P157 (3.0 mm), P158 (11.3 mm), P159 (8.2 mm), P160 (25.5 mm), P175 (6.6 mm), P176 (9.7 mm).
2. I2 tự khép: 24 mép, tai ở I2: P028 (17.2 mm), P030 (20.4 mm), P031 (21.4 mm), P032 (20.5 mm), P033 (9.0 mm), P036 (3.1 mm), P069 (7.4 mm), P081 (11.2 mm), P082 (5.0 mm), P086 (5.5 mm), P098 (11.2 mm), P126 (3.2 mm), P127 (5.7 mm), P128 (3.4 mm), P129 (3.0 mm), P130 (6.6 mm), P131 (6.6 mm), P132 (10.2 mm), P133 (6.4 mm), P134 (8.8 mm), P135 (6.1 mm), P145 (8.6 mm), P146 (5.4 mm), P178 (9.7 mm).
3. I3 tự khép: 13 mép, tai ở I3: P059 (11.6 mm), P062 (11.2 mm), P084 (13.9 mm), P088 (14.3 mm), P090 (11.3 mm), P094 (12.0 mm), P102 (9.7 mm), P148 (17.5 mm), P149 (22.8 mm), P150 (26.3 mm), P151 (20.9 mm), P152 (24.0 mm), P166 (13.0 mm).
4. I4 tự khép: 9 mép, tai ở I4: P071 (5.9 mm), P116 (14.4 mm), P117 (18.7 mm), P121 (7.6 mm), P122 (8.3 mm), P124 (5.5 mm), P164 (5.7 mm), P165 (6.2 mm), P177 (8.4 mm).
5. Gắn I2 vào I1 (28 cặp). Bắt đầu bằng cặp dài P003 (32.7 mm, tai I2), rồi các cặp còn lại: P001 (8.9 mm, tai I2), P002 (13.9 mm, tai I1), P003 (32.7 mm, tai I2), P004 (10.2 mm, tai I2), P005 (14.6 mm, tai I2), P006 (12.6 mm, tai I1), P021 (10.0 mm, tai I2), P022 (21.6 mm, tai I2), P023 (10.0 mm, tai I2), P024 (14.6 mm, tai I1), P025 (15.7 mm, tai I1), P026 (10.2 mm, tai I1), P027 (12.5 mm, tai I1), P029 (17.4 mm, tai I1), P034 (15.0 mm, tai I2), P035 (21.0 mm, tai I2), P038 (24.7 mm, tai I1), P049 (17.4 mm, tai I2), P050 (7.6 mm, tai I2), P053 (12.5 mm, tai I2), P054 (20.5 mm, tai I1), P055 (21.9 mm, tai I1), P067 (20.0 mm, tai I2), P068 (15.9 mm, tai I2), P136 (24.8 mm, tai I2, phẳng), P137 (10.2 mm, tai I1), P169 (26.4 mm, tai I1), P172 (25.1 mm, tai I1). Lưu ý: P169 nối hai trang khác nhau (I1 trang 1, I2 trang 2); P136 là cặp phẳng (không có đường gập); P023 là mép trong cây cắt giữa hai mảnh này.
6. Gắn I3 vào I2 (28 cặp). Bắt đầu bằng cặp dài P009 (32.7 mm, tai I3), P101 (26.3 mm, tai I3), rồi: P007 (8.9 mm, tai I3), P008 (14.9 mm, tai I3), P009 (32.7 mm, tai I3), P056 (16.2 mm, tai I3), P057 (8.1 mm, tai I2), P058 (20.3 mm, tai I3), P060 (20.6 mm, tai I3), P061 (14.1 mm, tai I3), P063 (19.3 mm, tai I3), P064 (14.1 mm, tai I2), P065 (11.3 mm, tai I3), P066 (20.3 mm, tai I3), P083 (19.0 mm, tai I2), P085 (14.4 mm, tai I3), P087 (2.6 mm, tai I3), P092 (10.2 mm, tai I2), P093 (9.7 mm, tai I2), P095 (11.6 mm, tai I3), P096 (14.7 mm, tai I3), P097 (4.4 mm, tai I3), P099 (3.0 mm, tai I2), P100 (6.7 mm, tai I2), P101 (26.3 mm, tai I3), P147 (10.2 mm, tai I3), P167 (7.7 mm, tai I3, phẳng), P170 (21.0 mm, tai I2), P173 (22.8 mm, tai I3), P174 (17.5 mm, tai I3). P167 là cặp phẳng.
7. Gắn I4 vào I1 (13 cặp). Bắt đầu bằng P070 (22.5 mm, tai I4), rồi: P070 (22.5 mm, tai I4), P072 (16.0 mm, tai I4), P073 (16.7 mm, tai I4), P074 (20.8 mm, tai I4, phẳng), P075 (13.5 mm, tai I4), P076 (15.9 mm, tai I4, phẳng), P118 (13.5 mm, tai I4, phẳng), P119 (6.4 mm, tai I1), P120 (7.6 mm, tai I1), P123 (4.4 mm, tai I4), P161 (3.7 mm, tai I4), P162 (4.6 mm, tai I4), P163 (16.5 mm, tai I4). P074, P076, P118 là cặp phẳng.
8. Khép vòng I1 với I3 (4 cặp), dán ba cặp đầu theo thứ tự: P168 (24.0 mm, tai I1), P171 (22.8 mm, tai I3), P089 (4.7 mm, tai I1). Cặp thứ tư P091 để cuối cùng (xem mục sau).

### Các thân rời

9. Thân B (I7), tự khép 5 mép, tai ở I7: P188 (8.1 mm), P189 (6.1 mm), P190 (8.9 mm), P191 (16.0 mm), P192 (8.0 mm). Gập E574 (157.8 độ) kỹ trước khi dán.
10. Thân C (I8), tự khép 5 mép, tai ở I8: P179 (8.0 mm), P180 (8.1 mm), P181 (18.9 mm), P182 (12.0 mm), P183 (16.0 mm).
11. Thân D (I9), tự khép 4 mép, tai ở I9: P184 (21.1 mm), P185 (18.3 mm), P186 (19.3 mm), P187 (18.4 mm).
12. I5, I6, I10, I11, I12, I13 không có cặp mép dán: chỉ gập các đường ở bảng trên (I5: 7 gập lồi; I6: 3; I12 và I13: mỗi mảnh 1 lồi, 1 lõm; I10 và I11 phẳng) rồi đặt vào vị trí theo `work/preview_3d.png`. Dữ liệu cặp mép không cho biết vị trí gắn của các mảnh này vào thân nào; không đoán, đối chiếu preview.

## Mép dán cuối

Cặp **P091**: mép I3 với I1, gập lồi 102.4 độ, dài 26.3 mm, tai nằm ở I1.

Lý do chọn: P091 là cặp dài nhất trong 4 cặp duy nhất nối I1 với I3, nên là cặp khép vòng I1, I2, I3 cuối cùng; tai ở I1 (mảnh đã dựng vững). Lưới hở (34 cạnh biên) nên không có khoang kín, tay hoặc nhíp thường vào được. Dữ liệu cặp không cho biết cặp nào nằm ở đáy hay lưng, nên việc có tay vào được hay không cần thử khô; nếu P091 bị che, đổi sang P168 (24.0 mm, tai I1) làm cặp cuối.

## Mẹo

- Dán thử khô (không keo) từng cặp trước để chắc tai đi vào đúng mép; tai nằm trong, mép ngoài khít với đường cắt.
- Cặp ngắn dưới 5 mm (ví dụ P041 2.5 mm, P044 2.4 mm, P087 2.6 mm) dễ lệch: dùng nhíp và tăm bôi keo.
- Mỗi lần dán tối đa 3 đến 4 cặp liền kề rồi để keo se 1 phút trước khi sang cụm kế.
- Số cặp lớn: cắt hết các mảnh của cả hai trang trước, đối chiếu nhãn ID mảnh (`I1`...) và ID cặp (`P001`...) in trên giấy khi ghép.
- Gặp tai dán đè mặt khác hoặc mảnh không khít: dừng, báo ID cặp để chỉnh bằng `/edit-flap`, không cắt thêm.
