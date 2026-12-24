# Hướng dẫn lắp ráp: tiki

## Tổng quan

- Số mảnh: 6 (I1 đến I6), 3 trang A4 (I1, I5, I6 ở trang 1; I2 ở trang 2; I3 và I4 ở trang 3).
- Số cặp mép dán: 121 (P001 đến P121). Chiều cao mô hình: 150.0 mm.
- Mô hình là **lưới hở**: đáy hở, gồm **3 thân rời nhau**.
  - Thân chính: I1 + I2 + I3 + I4 (40 cặp nối giữa các mảnh, 81 cặp trong từng mảnh).
  - Thân rời: I5 (9 cặp) và I6 (9 cặp), mỗi thân là một mảnh độc lập, không dán vào thân chính.
- Đáy hở là chủ ý của lưới (cảnh báo OPEN_MESH): không cần bịt đáy, và tay vào được bên trong qua đáy.
- Bản preview trong `work/` đang cũ hơn `layout.json`; đối chiếu bằng `pattern.pdf` và nhãn P/I in trên giấy.

## Chuẩn bị

- In `output/pattern.pdf` ở **100%** (Actual size), tắt "Fit to page". Đo thước 50 mm trên mỗi trang; lệch nghĩa là máy in đã co/giãn, in lại.
- Giấy: **200 gsm** (mô hình cao 150.0 mm, nhiều mặt nhỏ; nằm giữa khoảng 160-200 và 200-250 gsm). Không dùng giấy mỏng hơn 160 gsm vì nhiều tai dán nhỏ.
- Rạch nhẹ tất cả đường gập bằng bút rạch hoặc đầu kim đan, theo thước, trước khi cắt rời mảnh. Cắt theo nét liền; tai dán cắt theo ba cạnh tự do.
- Keo: PVA đặc hoặc keo dán giấy mau khô, bôi mỏng lên **tai dán**, không bôi lên mặt in. Cần nhíp và một cây tăm hoặc que nhỏ để ép tai dán bé.
- Kiểu đường: gập lồi (mountain) là nét chấm gạch; gập lõm (valley) là nét đứt đều.

## Gập

Gập **trước khi dán**, trong từng mảnh, nhìn từ mặt in. Gập lồi: đường gập nhô lên về phía người nhìn. Gập lõm: đường gập lõm xuống.
Gập theo thứ tự góc `angle_deg` lớn trước (liệt kê bằng `project.py show tiki folds`). Đường gập có góc dưới 3.0° không vẽ.

| Mảnh | Gập lồi | Gập lõm | Ba góc lớn nhất (cạnh, loại, độ) |
|---|---|---|---|
| I1 | 21 | 8 | E179 lồi 125.6; E184 lồi 125.6; E192 lồi 115.2 |
| I2 | 39 | 25 | E196 lõm 120.2; E085 lồi 109.4; E091 lồi 96.0 |
| I3 | 35 | 22 | E365 lồi 117.0; E376 lồi 111.6; E342 lồi 109.2 |
| I4 | 12 | 13 | E331 lõm 79.3; E220 lồi 76.4; E360 lõm 75.8 |
| I5 | 16 | 0 | E245 lồi 54.8; E275 lồi 44.4; E238 lồi 44.0 |
| I6 | 15 | 1 | E303 lồi 48.0; E295 lồi 43.8; E290 lồi 43.7 |
| Tổng | 138 | 69 | 207 đường gập nhìn thấy |

Ngoài ra gốc mỗi tai dán là một đường gập; các cặp gập lồi/lõm sẽ khép lại khi dán (tổng 68 cặp lồi, 47 cặp lõm, 6 cặp phẳng: P003, P009, P010, P069, P097, P106).
Cặp gập sâu nhất là P104 (lõm 165.4°, 26.7 mm, trong I3): gập sát hẳn, ép bằng móng tay trước khi dán.

## Thứ tự dán

Quy ước mỗi mục: `ID cặp (tai dán nằm trên mảnh nào, độ dài, loại gập, góc)`. Cặp nối hai mảnh thì mảnh có tai dán là mảnh bôi keo. Dán từng mảnh thành cụm trước, rồi ghép cụm; cụm lớn I1 + I2 làm nền (diện tích I1 20954.2 mm2, I2 17520.8 mm2, chung 15 cặp cộng P003).

1. **Thân chính, mảnh I1 (trang 1).** Dán các cặp trong I1, tai dán đều nằm trên I1: P034 (flap I1, 27.0 mm, lõm 15.3°); P035 (flap I1, 34.1 mm, lồi 45.6°); P036 (flap I1, 27.0 mm, lõm 15.3°); P037 (flap I1, 43.0 mm, lồi 4.7°); P043 (flap I1, 14.6 mm, lõm 16.7°); P045 (flap I1, 40.3 mm, lõm 25.4°); P046 (flap I1, 12.1 mm, lồi 41.1°); P052 (flap I1, 18.9 mm, lõm 25.8°); P053 (flap I1, 13.0 mm, lồi 25.1°); P054 (flap I1, 47.4 mm, lồi 124.1°); P055 (flap I1, 22.8 mm, lồi 125.4°); P056 (flap I1, 28.0 mm, lồi 125.9°); P057 (flap I1, 33.9 mm, lồi 118.4°); P059 (flap I1, 22.8 mm, lồi 125.4°).
2. **Thân chính, mảnh I2 (trang 2).** Dán các cặp trong I2, tai dán đều nằm trên I2: P017 (flap I2, 13.5 mm, lõm 47.9°); P018 (flap I2, 6.9 mm, lồi 28.9°); P019 (flap I2, 22.9 mm, lõm 24.7°); P020 (flap I2, 26.2 mm, lõm 27.5°); P021 (flap I2, 21.3 mm, lõm 113.2°); P022 (flap I2, 22.5 mm, lồi 108.6°); P023 (flap I2, 16.9 mm, lõm 18.2°); P024 (flap I2, 18.6 mm, lồi 58.5°); P025 (flap I2, 18.6 mm, lồi 57.2°); P026 (flap I2, 29.0 mm, lồi 67.7°); P027 (flap I2, 29.0 mm, lồi 68.4°); P030 (flap I2, 33.6 mm, lồi 15.0°); P039 (flap I2, 23.5 mm, lồi 76.6°); P040 (flap I2, 9.8 mm, lõm 94.4°); P041 (flap I2, 17.7 mm, lõm 81.5°); P042 (flap I2, 7.7 mm, lõm 10.7°); P060 (flap I2, 31.0 mm, lõm 81.1°); P061 (flap I2, 19.8 mm, lồi 38.4°).
3. **Gắn I1 vào I2.** Dán 15 cặp I1–I2 (trừ P003, để dán cuối): P001 (flap I1, 37.6 mm, lõm 15.2°); P002 (flap I1, 31.2 mm, lõm 23.8°); P007 (flap I1, 43.6 mm, lõm 15.8°); P028 (flap I1, 16.7 mm, lồi 4.3°); P029 (flap I2, 25.1 mm, lõm 25.9°); P031 (flap I1, 13.8 mm, lõm 40.1°); P038 (flap I2, 34.4 mm, lồi 33.1°); P044 (flap I2, 22.2 mm, lồi 79.0°); P047 (flap I2, 18.9 mm, lõm 25.8°); P048 (flap I2, 25.9 mm, lõm 25.2°); P049 (flap I2, 32.7 mm, lõm 25.9°); P050 (flap I1, 11.0 mm, lồi 29.3°); P051 (flap I2, 19.6 mm, lồi 43.8°); P058 (flap I2, 36.1 mm, lồi 125.8°); P062 (flap I1, 12.1 mm, lồi 36.5°). Bắt đầu từ cặp có góc gập lớn nhất P058.
4. **Dựng I4 (trang 3).** Dán các cặp trong I4, tai dán trên I4: P016 (flap I4, 14.1 mm, lồi 30.6°); P069 (flap I4, 17.6 mm, phẳng 1.4°); P070 (flap I4, 4.1 mm, lõm 86.9°); P099 (flap I4, 7.5 mm, lõm 32.5°); P101 (flap I4, 6.9 mm, lõm 47.0°); P102 (flap I4, 55.9 mm, lõm 21.7°).
5. **Gắn I4 vào I2.** Dán 11 cặp I2–I4: P008 (flap I4, 21.0 mm, lõm 14.2°); P009 (flap I2, 8.4 mm, phẳng 1.0°); P015 (flap I4, 28.4 mm, lõm 25.9°); P032 (flap I4, 11.2 mm, lõm 86.1°); P033 (flap I4, 9.9 mm, lồi 54.5°); P065 (flap I2, 10.7 mm, lồi 105.8°); P067 (flap I4, 10.9 mm, lõm 86.3°); P068 (flap I4, 8.8 mm, lồi 50.0°); P071 (flap I2, 42.8 mm, lồi 96.9°); P072 (flap I2, 10.5 mm, lồi 109.1°); P073 (flap I4, 7.3 mm, lồi 103.5°).
6. **Dựng I3 (trang 3).** Dán các cặp trong I3, tai dán trên I3: P010 (flap I3, 29.8 mm, phẳng 2.1°); P011 (flap I3, 22.7 mm, lồi 23.7°); P012 (flap I3, 6.1 mm, lồi 13.8°); P093 (flap I3, 55.7 mm, lõm 10.7°); P095 (flap I3, 13.5 mm, lõm 71.5°); P096 (flap I3, 31.4 mm, lõm 54.3°); P098 (flap I3, 16.7 mm, lõm 14.9°); P103 (flap I3, 4.1 mm, lõm 84.8°); P104 (flap I3, 26.7 mm, lõm 165.4°); P105 (flap I3, 2.3 mm, lõm 80.2°); P106 (flap I3, 17.5 mm, phẳng 1.3°); P107 (flap I3, 13.6 mm, lồi 108.8°); P109 (flap I3, 9.3 mm, lồi 61.6°); P110 (flap I3, 6.7 mm, lồi 78.4°); P111 (flap I3, 10.5 mm, lồi 73.4°); P112 (flap I3, 3.4 mm, lồi 46.8°); P113 (flap I3, 10.1 mm, lồi 57.2°); P114 (flap I3, 10.4 mm, lồi 84.1°); P115 (flap I3, 14.6 mm, lồi 49.2°); P116 (flap I3, 11.8 mm, lõm 27.9°); P117 (flap I3, 11.4 mm, lồi 89.5°); P118 (flap I3, 23.8 mm, lõm 3.2°); P119 (flap I3, 26.7 mm, lồi 80.0°); P120 (flap I3, 8.5 mm, lõm 56.1°); P121 (flap I3, 21.7 mm, lồi 50.3°).
7. **Gắn I3 vào I2 và I4.** Dán 5 cặp I2–I3: P004 (flap I3, 37.0 mm, lồi 37.1°); P005 (flap I3, 40.1 mm, lõm 18.1°); P006 (flap I2, 7.9 mm, lõm 8.4°); P063 (flap I2, 6.0 mm, lồi 100.4°); P064 (flap I2, 42.5 mm, lồi 103.1°). Rồi 8 cặp I3–I4: P013 (flap I4, 11.4 mm, lồi 34.0°); P014 (flap I3, 12.4 mm, lồi 38.3°); P066 (flap I4, 2.1 mm, lõm 59.4°); P092 (flap I3, 8.0 mm, lõm 52.9°); P094 (flap I3, 16.0 mm, lõm 80.0°); P097 (flap I3, 23.2 mm, phẳng 1.1°); P100 (flap I3, 31.3 mm, lõm 52.5°); P108 (flap I4, 2.3 mm, lõm 75.6°).
8. **Thân rời I5 (trang 1).** Dán 9 cặp, tai dán trên I5: P074 (flap I5, 9.2 mm, lồi 54.9°); P075 (flap I5, 9.2 mm, lồi 48.8°); P076 (flap I5, 14.4 mm, lồi 42.3°); P077 (flap I5, 9.2 mm, lồi 41.5°); P078 (flap I5, 13.0 mm, lồi 17.4°); P079 (flap I5, 14.4 mm, lồi 42.3°); P080 (flap I5, 9.2 mm, lồi 48.9°); P081 (flap I5, 9.2 mm, lồi 54.3°); P082 (flap I5, 9.2 mm, lồi 54.8°).
9. **Thân rời I6 (trang 1).** Dán 9 cặp, tai dán trên I6: P083 (flap I6, 8.4 mm, lồi 44.0°); P084 (flap I6, 8.4 mm, lồi 48.6°); P085 (flap I6, 8.4 mm, lồi 40.9°); P086 (flap I6, 8.4 mm, lồi 52.0°); P087 (flap I6, 8.4 mm, lồi 52.0°); P088 (flap I6, 12.0 mm, lồi 18.9°); P089 (flap I6, 16.6 mm, lồi 46.4°); P090 (flap I6, 8.4 mm, lồi 44.0°); P091 (flap I6, 8.4 mm, lồi 40.9°).
10. **Mép dán cuối cùng của thân chính: P003** (xem phần dưới). I5 và I6 không phụ thuộc thứ tự này, làm lúc nào cũng được.

## Mép dán cuối

**P003**, nối I2 với I1, tai dán nằm trên I1, dài **79.5 mm**, góc gập 2.4° (phẳng).

Lý do chọn: là cặp dài nhất trong toàn bộ 121 cặp, gần như phẳng nên đường dán thẳng, tai dán không phải uốn nên ép bằng ngón tay được suốt chiều dài. 15 cặp I1–I2 còn lại giữ hai mảnh đã đúng vị trí, nên P003 chỉ là mép khép lại. Mô hình hở đáy nên có thể đưa ngón tay hoặc thanh ép vào từ đáy để đè tai dán từ phía trong. Đối chiếu trên bản in trang 1 và 2 để chắc cặp P003 nằm ở mép ngoài/phía đáy trước khi bắt đầu dán; nếu thấy nó nằm trong khoang tay không với tới, đổi sang P071 (I4–I2, tai trên I2, 42.8 mm, lồi 96.9°) hoặc P064 (I3–I2, tai trên I2, 42.5 mm, lồi 103.1°).

Cách dán: bôi keo mỏng lên tai dán của I1 dọc P003, chờ 10-20 giây cho keo se, áp vào mép I2, ép từ một đầu sang đầu kia, giữ 30 giây.

## Mẹo

- **Cặp cần chú ý (cảnh báo TINY_FLAP, flap cao dưới 3 mm, khó dán)**: dùng nhíp, keo bôi bằng tăm, giữ bằng nhíp cho khô.
  - Rất nhỏ (dưới 1.5 mm): P066 (flap I4, 1.3 mm; cạnh E208 chỉ 2.1 mm), P105 (flap I3, 1.4 mm; cạnh E349 chỉ 2.3 mm), P108 (flap I4, 1.4 mm; cạnh E354 chỉ 2.3 mm). Có thể bỏ tai dán, bôi keo vào mép rồi giữ hai mảnh chạm nhau, hoặc dán thêm một dải giấy bên trong.
  - Nhỏ: P074 (flap I5, 2.0 mm), P082 (flap I5, 2.0 mm), P112 (flap I3, 2.0 mm), P070 (flap I4, 2.5 mm), P103 (flap I3, 2.5 mm), P078 (flap I5, 2.6 mm), P088 (flap I6, 2.6 mm), P101 (flap I4, 2.9 mm).
- **SHORT_EDGE (cạnh dưới 3 mm)**: E206 (2.3 mm, I3, gập lõm 46.9°), E234 (2.0 mm, I4, gập lõm 41.1°), E236 (2.2 mm, I4, gập lõm 68.8°) là đường gập ngắn, rạch nhẹ, đừng rạch quá tay kẻo đứt. E208, E349, E354 trùng với P066, P105, P108 ở trên.
- P105 nằm trong I3: dán ở mục 6. P066 và P108 nối I3 với I4: dán ở mục 7, khi đáy còn hở và còn đưa nhíp vào được; làm hai cặp này trước các cặp I3–I4 khác.
- Lưới hở thì chiều pháp tuyến được đoán (ORIENTATION_GUESSED, 3 mảnh): nếu sau khi gập thấy mặt in quay vào trong, báo lại, đừng tự dán tiếp.
- Dán thử khô (chưa keo) từng cụm để kiểm tra khớp trước khi bôi keo.
- Mỗi lần chỉ dán một cặp, giữ cho khô trước khi sang cặp kế; làm các cặp có góc gập lớn trước (ví dụ P058 125.8°, P104 165.4°) vì chúng định hình mô hình.
- I5 và I6 là hai vật nhỏ rời; làm riêng, cặp cuối của mỗi thân nên là cặp dài nhất để dễ với tay: P076 hoặc P079 (14.4 mm) cho I5, P089 (16.6 mm) cho I6.
