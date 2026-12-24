# Hướng dẫn lắp ráp: bunny

## Tổng quan

- 6 mảnh (island), 2 trang A4, 277 cặp mép dán (`P001`-`P277`), 542 mặt, chiều cao mô hình 150.0 mm.
- Lưới gồm **3 thân rời nhau**, giữa chúng không có cặp mép dán nào:
  - Thân A: I1, I3, I4, I6 (nối nhau bằng 96 cặp chung; thân chính, I1 có diện tích lớn nhất, 6233.1 mm²).
  - Thân B: I2 một mảnh (30 cặp, 5905.4 mm²).
  - Thân C: I5 một mảnh (7 cặp, thanh dài mảnh, 23.0 x 226.7 mm khi trải).
- Vị trí trên trang: trang 1 có I2, I3, I4, I6; trang 2 có I1, I5.
- Dữ liệu không cho biết thân nào là nhân vật, thân nào là vũ khí; đối chiếu bằng `work/preview_3d.png` trước khi ghép.
- 69 tai dán cao dưới 3.0 mm (cảnh báo `TINY_FLAP`), đánh dấu `*` trong danh sách bên dưới. QA: đạt, 0 lỗi.

## Chuẩn bị

- Giấy: 180-200 gsm. Mô hình cao 150.0 mm (nhỏ) nhưng có 542 mặt nhỏ và 412 đường gập; giấy trên 200 gsm khó gập tai dán nhỏ. Thân B và C có mặt phẳng rộng, ưu tiên 200 gsm.
- In `output/pattern.pdf` ở **100%** (Actual size), tắt Fit to page. Đo thước 50 mm trên mỗi trang; lệch nghĩa là máy in đã co giãn, in lại.
- Rạch đường gập nhẹ bằng bút hết mực hoặc sống dao, theo thước, không rạch xuyên. Cắt theo nét liền đen, cả ba cạnh tự do của tai dán.
- Keo: PVA đặc (keo sữa), chấm bằng tăm, lớp mỏng; kẹp nhíp giữ 5-10 giây. Tai < 2 mm nên dùng keo gel khô nhanh.
- Dụng cụ: dao rọc nhỏ, nhíp, tăm, thước kim loại, thảm cắt.
- I2 có một góc nhọn 7.0° (`NARROW_CORNER`); cắt bằng mũi dao, đừng dùng kéo.

## Gập

Gập **trước khi dán**, trong từng mảnh, đường **góc lớn trước**. Nhìn từ mặt in: gập lõm (valley, nét đứt đều) lõm xuống; gập lồi (mountain, nét chấm gạch) nhô lên về phía người nhìn. Số đường gập nhìn thấy (`show folds`): 279 lồi + 133 lõm = 412.

| Mảnh | Gập lồi | Gập lõm | 3 đường góc lớn nhất (ID cạnh, loại, góc, dài mm) |
|---|---|---|---|
| I1 | 103 | 52 | E337 lõm 121.1° 11.2; E435 lõm 109.5° 6.3; E069 lồi 106.3° 18.5 |
| I2 | 13 | 7 | E557 lồi 170.0° 21.3; E541 lồi 163.3° 30.4; E528 lồi 94.5° 6.1 |
| I3 | 82 | 41 | E226 lõm 143.7° 6.3; E059 lõm 117.6° 7.6; E298 lồi 102.5° 5.0 |
| I4 | 64 | 25 | E720 lồi 145.7° 8.6; E722 lồi 128.1° 16.9; E735 lồi 116.6° 15.9 |
| I5 | 5 | 0 | E611 lồi 90.0° 107.4; E605 lồi 90.0° 4.6; E622 lồi 90.0° 4.6 |
| I6 | 12 | 8 | E744 lõm 68.0° 3.7; E765 lồi 45.5° 10.5; E669 lồi 45.3° 10.5 |

- Bản in không in ID cạnh (`E…`); các ID trên chỉ để đối chiếu với `work/unfold_preview.png`. Trên giấy, phân biệt theo kiểu nét.
- Gốc mỗi tai dán cũng là đường gập: gập tai cùng chiều với đường gập của cặp (cặp có 232 lồi, 41 lõm, 4 phẳng). 4 cặp phẳng (P192, P193, P195, P196, đều ở I2) không có nét gập, chỉ gập tai.

## Thứ tự dán

Quy ước: `P… dài` tính bằng mm; `*` = tai dưới 3.0 mm. Trong mỗi bước dán cặp dài trước, cặp ngắn sau; dán từng cặp theo nhãn `P…` in trên cả hai mép. Mỗi cặp có đúng một tai, ghi rõ tai nằm ở mảnh nào.

**Thân A (I1, I3, I4, I6).** Bắt đầu từ I1 vì có diện tích lớn nhất, rồi thêm mảnh kề có nhiều cặp chung nhất với phần đã dựng (I3: 51 cặp, rồi I4: 19 cặp, cuối là I6: 26 cặp).

1. **I1: dán các mép trong cùng mảnh I1** (70 cặp) Tạo khối nền.
   - Tai ở I1 (70 cặp, ID rồi độ dài mm): P118 21.4; P044 19.4; P147 17.0; P148 16.9; P123 16.2; P152 16.1; P151 16.0; P134 15.0; P127 14.9; P133 14.6; P104 12.7; P024 12.4; P079 12.1*; P013 11.6; P131 11.6; P119 11.2; P130 11.0; P026 10.9; P045 10.8; P106 10.7; P071 10.6; P068 10.0; P033 9.8; P011 9.7*; P096 9.7; P093 9.7; P094 9.6; P095 9.5; P046 9.5; P034 9.3; P115 8.8; P091 8.8; P009 8.0; P087 7.9; P150 7.8; P149 7.7; P080 7.6; P027 7.5; P082 7.5; P035 7.2; P117 7.1; P037 7.0; P085 6.4; P084 6.2; P036 6.1; P070 6.0; P088 5.8; P124 5.5; P047 5.5; P129 5.4; P105 5.3; P012 5.1; P032 4.9*; P016 4.8*; P017 4.8*; P025 4.7*; P092 4.7*; P107 4.5*; P069 4.5*; P052 4.4*; P089 4.3*; P146 4.2*; P145 4.1*; P097 3.9*; P090 3.4*; P099 3.2*; P098 3.0*; P010 2.4*; P086 1.7*; P083 1.5*
2. **I3: dán các mép trong cùng mảnh I3** (43 cặp)
   - Tai ở I3 (43 cặp, ID rồi độ dài mm): P077 17.0; P078 17.0; P271 16.9; P102 16.2; P103 16.1; P059 14.9; P067 13.8; P153 13.5; P272 13.1; P063 12.5; P066 12.3; P064 12.1; P051 11.5; P139 10.6; P169 9.9; P170 9.7*; P172 9.6; P171 9.5; P112 8.7; P270 8.6; P155 8.3; P157 8.2; P113 8.1; P162 7.9; P101 7.8; P100 7.7; P049 7.4; P216 6.9; P156 6.8; P154 6.7; P159 6.2; P164 6.0; P122 6.0; P163 5.9; P222 5.8; P061 5.3; P275 5.0; P075 4.3*; P076 4.2*; P168 3.7*; P174 3.5*; P173 3.0*; P158 1.5*
3. **Gắn I3 vào I1** (51 cặp) Bắt đầu từ cặp dài nhất `P020` (valley 102.3°); các cặp nhỏ sau.
   - Tai ở I1 (21 cặp, ID rồi độ dài mm): P019 17.7; P022 15.7; P023 14.0; P031 13.3; P138 13.1; P062 12.7; P021 10.5; P053 10.1; P060 8.9; P073 8.7; P166 8.0; P128 8.0; P029 7.6*; P120 6.8; P160 6.5; P039 5.8; P114 5.6; P109 4.7*; P072 4.6*; P165 3.3*; P161 1.4*
   - Tai ở I3 (30 cặp, ID rồi độ dài mm): P020 22.3; P126 17.1; P050 15.0; P058 14.8; P121 12.9; P132 12.3; P055 12.2; P125 12.1; P057 10.9; P074 10.4; P065 10.2; P110 9.8; P108 8.6; P043 8.3; P054 7.7; P111 7.6; P028 7.3; P081 6.8; P137 6.6; P038 6.2; P030 6.1; P056 5.9; P015 5.7; P014 5.6; P167 5.2; P136 5.0; P135 4.9*; P042 4.6*; P048 4.1*; P018 2.8*
4. **I4: dán các mép trong cùng mảnh I4** (31 cặp)
   - Tai ở I4 (31 cặp, ID rồi độ dài mm): P220 20.4; P245 13.3; P246 13.1; P223 10.3; P249 9.8; P241 9.7*; P239 9.4*; P140 9.2; P219 8.8; P247 8.7; P252 8.7*; P242 8.0; P006 7.8; P218 7.4; P217 7.2; P232 6.3*; P008 5.7; P005 5.7; P235 5.5; P236 5.4; P248 5.0; P212 5.0; P237 4.9*; P238 4.6*; P240 4.1*; P231 4.1*; P003 4.1*; P251 4.0*; P233 3.3*; P250 2.1*; P234 1.6*
5. **Gắn I4 vào I3 và I1** (19 cặp) Dán 16 cặp I3-I4 trước (P276 dài nhất, mountain 116.9°), rồi 3 cặp I1-I4 (P040, P041, P116).
   - Tai ở I1 (2 cặp, ID rồi độ dài mm): P041 5.6; P116 5.3
   - Tai ở I3 (4 cặp, ID rồi độ dài mm): P277 9.9*; P256 9.3; P007 8.8; P257 7.2
   - Tai ở I4 (13 cặp, ID rồi độ dài mm): P276 16.3; P274 10.0; P001 7.7; P221 7.2; P002 7.2; P143 7.1; P243 6.7; P040 5.6; P141 5.2; P213 4.9*; P144 4.6*; P142 4.6*; P004 4.1*
6. **Gắn I6 vào I3** (3 cặp) Chỉ 3 cặp, định vị I6.
   - Tai ở I3 (2 cặp, ID rồi độ dài mm): P253 6.9; P215 4.9*
   - Tai ở I6 (1 cặp, ID rồi độ dài mm): P273 13.5
7. **Gắn I6 vào I4, trừ cặp cuối** (22 cặp) Dán lần lượt từ cặp dài đến ngắn; để lại `P255`.
   - Tai ở I4 (10 cặp, ID rồi độ dài mm): P268 9.3; P262 6.1; P260 5.3; P229 5.3; P265 4.9*; P259 4.6*; P244 3.9*; P230 3.9*; P263 3.3*; P225 2.8*
   - Tai ở I6 (12 cặp, ID rồi độ dài mm): P227 11.9; P269 10.0; P267 9.7; P254 9.5; P214 8.1; P228 6.0; P258 5.6; P226 5.6; P264 5.4; P266 4.1*; P261 4.1*; P224 2.8*
8. **Mép dán cuối của thân A: `P255`** (I4-I6, 19.4 mm, tai ở I6, gập lồi 72.7°); xem mục "Mép dán cuối".

**Thân B (I2).** Một mảnh; không có mảnh kề. Dán 29 cặp trước, `P195` cuối.

9. **I2: dán các mép trong cùng mảnh** (29 cặp) Các cặp 90° (P176, P178, P179, P181, P197, P198...) trước để lên khối; ba cặp gập gần 170° (P184, P189, P194) là cạnh nhọn, gập kỹ rồi mới dán.
   - Tai ở I2 (29 cặp, ID rồi độ dài mm): P193 28.4; P196 28.3; P192 25.5; P189 21.0; P194 21.0; P184 20.1; P200 19.5; P201 19.5; P203 18.9; P182 16.1; P183 16.1; P185 15.3; P186 15.3; P202 15.2; P191 13.1; P190 13.1; P176 12.5; P178 12.5; P197 12.5; P198 12.5; P179 12.5; P181 12.5; P187 11.9; P188 11.9; P204 11.1; P175 7.7; P177 7.7; P199 6.9; P180 6.1
10. **Mép dán cuối của thân B: `P195`** (I2, 28.5 mm, tai ở I2, phẳng 1.0°).

**Thân C (I5).** Thanh dài, một mảnh.

11. **I5: cặp ngắn rồi cặp dài** (6 cặp) Cặp ngắn (P206-P210, 4.6 mm, tai 2.8 mm) trước; `P211` (107.4 mm) sau; để `P205`.
   - Tai ở I5 (6 cặp, ID rồi độ dài mm): P211 107.4; P206 4.6*; P207 4.6*; P208 4.6*; P209 4.6*; P210 4.6*
12. **Mép dán cuối của thân C: `P205`** (I5, 107.4 mm, tai ở I5, gập lồi 90.0°).

13. **Ghép ba thân:** không có cặp `P…` nào nối A, B, C nên không có số liệu mép ghép. Định vị bằng `work/preview_3d.png`, rồi dán điểm tiếp xúc bằng keo gel, giữ 30 giây. Không tự đoán vị trí ghép.

## Mép dán cuối

- **Thân A: `P255`** (I4-I6, 19.4 mm, gập lồi 72.7°, tai ở I6). Lý do: I6 là mảnh nhỏ nhất (517.3 mm²) nên khe còn hở lúc cuối là nhỏ nhất, và P255 là cặp dài nhất trong 23 cặp I4-I6 (gập 72.7°, không quá nhọn). Mô hình kín nên tai cuối nằm trong khoang: bôi keo lên tai trước, luồn tai vào khe rồi ép từ ngoài bằng tăm hoặc nhíp.
- Dữ liệu không có toạ độ 3D nên không biết P255 nằm ở đáy hay lưng. Xem `work/preview_3d.png`; nếu P255 nằm ở mặt trước nhìn thấy, đổi mép cuối sang một cặp dài ở đáy hoặc lưng, ứng viên: `P020` (I1-I3, 22.3 mm, lõm 102.3°, tai ở I3) hoặc `P118` (I1, 21.4 mm, lõm 84.0°). Khi đó dán `P255` ở đúng bước 7 và để cặp được chọn làm cặp cuối của thân A.
- **Thân B: `P195`** (28.5 mm, phẳng). Dài nhất I2, không có nét gập nên thẳng, dễ ép.
- **Thân C: `P205`** (107.4 mm, góc 90.0°). Dài nhất, thẳng; tai 5.0 mm rộng hơn cạnh ngắn 4.6 mm của thanh, cắt tai ngắn bớt nếu vướng.

## Mẹo

- Tai dán nhỏ (`*`, 69 cặp): dán bằng nhíp, keo chấm tăm. Dưới 2.0 mm (16 cặp: P010 1.5, P018 1.7, P083 0.9, P086 1.0, P098 1.8, P099 1.9, P158 0.9, P161 0.9, P173 1.8, P224 1.7, P225 1.7, P233 2.0, P234 1.0, P239 1.4, P250 1.3, P263 2.0 mm): dán dải giấy mỏng phía trong thay tai, hoặc dán mép chạm mép.
- 22 cạnh ngắn dưới 3 mm (`SHORT_EDGE`) và 28 cặp thiếu nhãn ở một phía (`PAIR_HALF_LABELED`). Nhãn thiếu ở: P137, P141, P229, P261, P262, P263, P264, P265, P266, P069, P085, P097, P099, P115, P171 (15/28 cặp QA liệt kê); các cặp còn lại tìm bằng nhãn phía kia.
- Gập hết các đường trong từng mảnh trước khi dán bất cứ cặp nào; sau khi dán khó gập lại.
- Dán thử khô (không keo) mỗi nhóm cặp để kiểm chiều tai, rồi mới bôi keo.
- Mô hình có 3 thân rời; dựng thân A trước để có chuẩn kích thước khi ghép.
- Cho keo khô 1-2 phút giữa các bước, đặc biệt sau 51 cặp I1-I3.
