# Hướng dẫn lắp ráp: beercan (lon bia)

## Tổng quan

| Mục | Giá trị |
|---|---|
| Chiều cao mô hình | 150.0 mm (`settings.height_mm`) |
| Số mảnh (island) | 8 (I1 đến I8) |
| Số trang | 3 (A4, lề 10 mm) |
| Số cặp mép dán | 244 (P001 đến P244) |
| Số mặt | 499 (đã giảm bằng Blender) |
| Đường gập nhìn thấy | 308: 204 gập lồi, 104 gập lõm |

Mảnh theo trang:

| Trang | Mảnh |
|---|---|
| 1 | I2, I5, I7, I8 |
| 2 | I3, I4, I6 |
| 3 | I1 |

Dữ liệu cho thấy ba cụm rời nhau (không có cặp nào nối giữa các cụm):

- **Cụm A**: I1, I2, I3, I5, I6. I1 là thân lớn (43 mặt, 28533.7 mm²).
- **Cụm B**: I4, I7 (thân thứ hai), nối nhau bằng 12 cặp P102 đến P113.
- **I8**: khoen, 72 mặt, 691.2 mm², không có cặp nối với mảnh nào.

Cảnh báo cần biết:

- `UV_DROPPED`: bản in không có màu/texture, chỉ có đường cắt và gập.
- `NON_MANIFOLD` / `NON_MANIFOLD_LEFTOVER`: 25 cặp giữa I2 và I5 (P053 đến P079, trừ P066 và P070 thuộc I7) nằm ở vùng cạnh non-manifold ở nắp. Cặp nhỏ (8.7 đến 9.1 mm), dán từng cặp một.
- I8 gồm nhiều tam giác rất nhỏ (xem phần Mẹo). Có thể bỏ khoen.
- `project.py status` báo vài PNG preview cũ hơn `unfold.json`. Không ảnh hưởng PDF/SVG trong `output/`, nhưng nên `/pack beercan` rồi `/qa beercan` lại nếu cần ảnh preview mới.

## Chuẩn bị

1. In `output/pattern.pdf` ở **100%** (Actual size), tắt "Fit to page". Đo thước 50 mm trên mỗi trang; sai lệch nghĩa là máy in đã co/giãn, in lại.
2. Giấy: chiều cao 150 mm và thân I1 là mảnh phẳng rộng (139.4 x 242.1 mm) nên dùng **200-220 gsm** cho mọi mảnh trừ I8. Giấy mỏng hơn 160 gsm sẽ võng ở thân.
3. I8 (khoen): in thêm một bản trên giấy **160 gsm** nếu làm; giấy dày khó gập các nếp 140° trở lên.
4. Rạch nhẹ (không cắt thủng) mọi đường gập bằng bút bi hết mực hoặc đầu nhọn dao, dùng thước.
5. Cắt theo nét liền đen; tai dán cắt theo nét mảnh nhạt, giữ cạnh gốc tai là đường gập.
6. Keo: keo dán giấy khô nhanh (PVA đặc hoặc keo hồ nước), bôi mỏng bằng tăm. Với các cặp ngắn (dưới 3 mm) dùng keo gel, chấm một chút. Có sẵn nhíp và xương gập (bone folder).

## Gập

Trước khi dán, gập mọi đường trong từng mảnh. Góc lớn gập trước, góc nhỏ sau. Nhìn từ mặt in: **gập lồi** (nét chấm gạch) nhô lên về phía bạn, **gập lõm** (nét đứt đều) lõm xuống.

| Mảnh | Số đường gập | Gập lồi | Gập lõm | Góc lớn nhất (gập trước) |
|---|---|---|---|---|
| I1 | 21 | 21 | 0 | E035 lồi 47.2°, rồi E074 lồi 15.0°, E012 lồi 14.9° |
| I2 | 26 | 26 | 0 | E062 lồi 34.4°, rồi E050, E057 lồi 14.9° |
| I3 | 67 | 57 | 10 | E526 lồi 55.5°, E558 lồi 45.1°, E451 lõm 28.6° |
| I4 | 43 | 15 | 28 | E396 lõm 134.9°, E407 lõm 134.5°, E382 lõm 103.9° |
| I5 | 0 | 0 | 0 | không có đường gập nhìn thấy (mảnh phẳng) |
| I6 | 25 | 1 | 24 | E628 lõm 45.1°, E624 lõm 44.1°, E570 lồi 43.7° |
| I7 | 60 | 47 | 13 | E333, E307, E325 lồi 75.2°, E289 lõm 64.2° |
| I8 | 66 | 37 | 29 | E648 lõm 142.9°, E644 lồi 127.6°, E728 lõm 117.0° |
| Tổng | 308 | 204 | 104 | |

ID cạnh `E…` chỉ có trong preview, không in trên bản giấy. Trên bản giấy, tìm theo loại nét và vị trí. Danh sách đầy đủ: `project.py show beercan folds --all`.

## Thứ tự dán

Bắt đầu từ I1 vì có diện tích lớn nhất (28533.7 mm²). Sau đó thêm mảnh kề có nhiều cặp chung nhất với phần đã dựng: I2 (23 cặp chung với I1), I3 (22 cặp với I1 và 3 cặp với I2), I5 (25 cặp với I2), I6 (27 cặp với I3). Độ dài làm tròn 1 chữ số thập phân.

**Cụm A (thân chính)**

1. **I2 tự dán** (tai trên I2): 3 cặp, góc 12.2 đến 34.4°. P021 (13.4 mm); P017, P019 (11.0 mm).
2. **Gắn I2 vào I1** (tai trên I1; **chừa P022 hở**): 22 cặp, góc 14.9 đến 34.5°. P014 (122.7 mm, lồi 14.9°, dán sớm nhất làm mép định vị); P024 (11.1 mm); P003, P004, P005, P009, P011, P013, P026, P028, P030, P032, P034, P036, P038, P040, P042, P044, P046, P048, P050, P052 (11.0 mm mỗi cặp).
3. **I3 tự dán** (tai trên I3): 39 cặp, góc 2.9 đến 72.8°. Dán cặp dài trước: P008 (19.1 mm, phẳng 2.9°); P136, P139, P141, P144, P146, P148, P150 (13.5 mm); P137, P138, P140, P142, P145, P147, P149 (12.9 mm); P143 (5.1 mm); rồi 23 cặp 8.4 mm: P151, P152, P155, P156, P157, P158, P159, P160, P161, P162, P163, P164, P165, P166, P167, P168, P169, P170, P171, P172, P173, P174, P175. Riêng **P167** có tai bị ẩn (cao 2.0 mm): dán mép chạm mép, lót một dải giấy mỏng phía trong.
4. **Gắn I3 vào I1** (tai trên I1): 22 cặp, góc 1.8 đến 49.2°. P012 (15.4 mm, phẳng 1.8°); P016 (11.8 mm); 20 cặp 11.0 mm: P001, P002, P006, P007, P010, P023, P025, P027, P029, P031, P033, P035, P037, P039, P041, P043, P045, P047, P049, P051.
5. **Gắn I3 vào I2** (tai trên I2): 3 cặp 11.0 mm, góc 45.2 đến 49.2°: P015, P018, P020.
6. **Gắn I5 vào I2** (tai trên I2): 25 cặp, góc 55.5 đến 55.6°. 23 cặp 9.1 mm: P053 đến P064, P068, P069, P071 đến P079; P067 (8.7 mm); P065 chỉ 0.4 mm (tai 0.2 mm): bỏ tai, chấm một chút keo. Dán đối xứng (cặp đối diện luân phiên) để I5 không vênh.
7. **I6 tự dán** (tai trên I6): 7 cặp, góc 12.9 đến 46.9°. P204, P205, P206 (15.9 mm); P203 (13.1 mm); P201, P202 (10.6 mm); P182 (10.4 mm). Tai P202 chỉ cao 1.4 mm.
8. **Gắn I6 vào I3, tai trên I3**: 21 cặp, góc 44.2 đến 51.3°. P207 (15.9 mm); 20 cặp 6.9 mm: P178 đến P181, P183 đến P198.
9. **Gắn I6 vào I3, tai trên I6**: 6 cặp. P153 (16.1 mm, phẳng 1.7°); P177 (11.1 mm, lõm 11.7°); P200 (10.3 mm, lõm 12.5°); P154 (9.5 mm, phẳng 1.5°); P176, P199 (6.9 mm, lồi 50.5° và 50.9°).
10. **Mép dán cuối của cụm A: P022** (xem phần sau).

**Cụm B (thân thứ hai)**

11. **I7 tự dán** (tai trên I7): 24 cặp, góc 29.9 đến 75.8°. P093 đến P101 (17.7 mm); P080, P082, P083, P085, P086, P088, P090, P091, P092 (17.6 mm); P089 (17.4 mm); P081, P087 (10.8 mm); P084 (8.2 mm); P066 (5.7 mm); P070 (5.5 mm).
12. **I4 tự dán** (tai trên I4): 22 cặp, góc 15.0 đến 130.3°. P133 (23.2 mm); P128, P132, P135 (19.7 mm); P129, P134 (19.1 mm); P115, P116, P118, P119, P120, P122, P124, P125, P126 (16.6 mm); P130, P131 (15.5 mm); P114 (9.2 mm); P117 (8.2 mm); P127 (5.2 mm); P121, P123 (2.5 mm, tai cao 1.5 mm, chấm keo).
13. **Gắn I7 vào I4** (tai trên I7): 12 cặp 16.6 mm, góc 100.5° (gần 90°, dễ ghép): P102 đến P113. Dán lần lượt theo vòng; P113 dán sau cùng.

**Khoen (không bắt buộc)**

14. **I8 tự dán** (tai trên I8): 37 cặp, góc 16.9 đến 176.0°. Dán cặp dài trước: P224, P226 (21.9 mm); P214 (19.0 mm); P237 (18.7 mm); P209 (10.1 mm); P227 (9.0 mm); P216 (8.1 mm); P225, P244 (7.3 mm); P223 (6.1 mm); các cặp còn lại 5.5 mm trở xuống. Tám cặp có tai cao dưới 2 mm: P222, P228, P230, P231, P232, P241, P242, P243: chấm keo gel, không dùng tai.
15. I8 không có cặp nối với mảnh nào. Gắn vào lon bằng mắt (chấm keo), không có ID cặp hướng dẫn.

## Mép dán cuối

**P022**: 122.8 mm, lồi 14.8°, nối I2 với I1, **tai nằm ở I1**.

Lý do chọn:

- Cùng với P014 (122.7 mm) đây là hai cặp duy nhất dài hơn 25 mm trong cả 244 cặp; mọi cặp khác của cụm A đều từ 19.1 mm trở xuống.
- Là đường thẳng, góc gập nhỏ (14.8°) nên dễ ép bằng xương gập.
- Mô hình kín nên không thể đưa tay vào trong sau khi đóng hết. Vì vậy chừa P022 hở đến cuối: khe hở này cho nhíp và ngón tay vào trong để dán I5 (bước 6) và I6 (bước 8 và 9). Khi các bước 1 đến 9 xong, bôi keo lên tai I1 của P022, ép từ ngoài dọc theo 122.8 mm.

Nếu khe quá hẹp để với tới I5/I6 khi dán, hãy dán các cặp đó trước khi bôi keo bất kỳ cặp nào khác của I1 ở phía P022; đừng đổi mép cuối sang cặp ngắn.

## Mẹo

- Khô thử (dry fit) mỗi nhóm cặp trước khi bôi keo. Với I3 (128 mặt) và I7 (85 mặt) hãy dán theo cụm nhỏ, chờ keo se rồi mới dán cụm kế.
- Tai ngắn dưới 3 mm (P121, P123 ở I4 và các cặp nhỏ ở I8) không đủ diện tích dán; keo gel chấm một chút.
- **Khoen I8**: 72 mặt chỉ có diện tích 691.2 mm² (75.1 x 45.6 mm), tai dán nhiều chỗ cao dưới 2 mm. Nếu không đủ kiên nhẫn có thể bỏ khoen; lon vẫn hoàn chỉnh vì I8 không nối với mảnh nào. Nếu làm, dùng giấy 160 gsm, nhíp và keo gel, dán cặp dài trước.
- Cạnh non-manifold ở nắp (25 cặp I2–I5: P053 đến P079, trừ P066, P070) chồng nhiều nếp cùng góc 55.6°; gập đều tay, tránh ép mạnh làm nhàu I5.
- Sau khi in, đo thước 50 mm trên mỗi trang; nếu sai lệch, mảnh sẽ không khớp ở các cặp ghép dài như P014 và P022.
- Dán lên mặt bàn phẳng, lót giấy nến; lau keo thừa ngay, vì bản in không có texture nên vết keo dễ thấy.
