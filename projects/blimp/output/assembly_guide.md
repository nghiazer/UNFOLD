# Hướng dẫn lắp ráp: blimp

## Tổng quan

- 9 mảnh (island) trên 2 trang A4, 158 cặp mép dán (`P001`-`P158`), chiều cao mô hình 150.0 mm.
- Lưới hở gồm **8 thân rời**: thân khí cầu (ghép từ `I1` trang 1 và `I2` trang 2) và 7 thân phụ `I3`, `I4`, `I5`, `I6`, `I7`, `I8`, `I9`. `I1` và `I2` là một thân bị cắt đôi vì khổ giấy, nên phải dán lại với nhau (26 cặp chung).
- `I3`, `I4`, `I5` giống hệt nhau (906.7 mm² mỗi mảnh); `I8` và `I9` giống hệt nhau (315.0 mm² mỗi mảnh). Nhận dạng bằng nhãn `I…` in trên bản.
- Trang 1: `I1`, `I3`, `I4`, `I6`, `I7`, `I8`, `I9`. Trang 2: `I2`, `I5`.
- Cảnh báo từ dữ liệu: `OPEN_MESH` (46 cạnh biên, 6 vòng hở), nên mô hình không kín hoàn toàn; `MULTIPLE_BODIES` (8 thân). Dữ liệu **không có cặp mép nào nối thân phụ với thân khí cầu**, nên không có ID `P…` cho bước ghép thân (xem mục "Ghép các thân").
- Tai dán: 158 tai, không tai nào bị ẩn, không tai nào chồng (`overlaps` rỗng). Cặp có nét gập `flat` (góc nhỏ hơn 3.0°) có 36 cặp, nằm ở `I3`, `I4`, `I5`.

## Chuẩn bị

- In ở **100%** (Actual size), tắt "Fit to page". Đo thước 50 mm trên mỗi trang; lệch nghĩa là máy in đã co giãn, in lại.
- Giấy 200 gsm cho cả bộ (nằm giữa khoảng 160-200 gsm của mô hình nhỏ và 200-250 gsm của mô hình nhiều mặt; mô hình cao 150.0 mm, thân khí cầu là tờ lớn nhất, 184.5 x 252.6 mm). Muốn thân khí cầu cứng hơn thì dùng 220-250 gsm cho trang 1-2 của thân này; các thân phụ nhỏ giữ 160-200 gsm để dễ gập.
- Cắt theo nét liền đen. Cắt cả ba cạnh tự do của tai dán (nét mảnh nhạt); cạnh gốc tai dán là đường gập.
- Rạch nhẹ các đường gập bằng bút hết mực hoặc đầu nhọn tù, dùng thước kim loại, rạch ở mặt in, không cắt thủng giấy.
- Keo: keo sữa (PVA) đặc, bôi mỏng bằng tăm. Dùng nhíp cho các cặp ngắn: `P069` (1.2 mm), `P075`, `P085`, `P097`, `P099` (1.4 mm), cùng các cặp 3.4 mm của `I8`/`I9`.
- Kẹp tạm bằng kẹp giấy nhỏ hoặc giữ 10-15 giây mỗi mép.

## Gập

Làm trước khi dán, trên từng mảnh, đường **góc lớn trước**. Nhìn từ mặt in: **gập lồi** (nét chấm gạch) nhô lên về phía bạn, **gập lõm** (nét đứt đều) lõm xuống. Gập cả chân tai dán. Số liệu từ `show folds` (170 đường nhìn thấy: 156 lồi, 14 lõm):

| Mảnh | Trang | Gập lồi | Gập lõm | Góc lớn nhất (lồi / lõm) |
|---|---|---|---|---|
| `I1` | 1 | 43 | 0 | 44.8° (`E031`) / không có |
| `I2` | 2 | 19 | 0 | 44.8° (`E016`) / không có |
| `I3` | 1 | 14 | 0 | 92.2° (`E533`) / không có |
| `I4` | 1 | 14 | 0 | 92.2° (`E384`) / không có |
| `I5` | 2 | 14 | 0 | 91.3° (`E418`) / không có |
| `I6` | 1 | 16 | 5 | 77.9° (`E179`) / 10.5° (`E267`) |
| `I7` | 1 | 6 | 1 | 94.5° (`E215`) / 23.6° (`E272`) |
| `I8` | 1 | 15 | 4 | 129.3° (`E308`) / 107.4° (`E322`) |
| `I9` | 1 | 15 | 4 | 129.3° (`E210`) / 107.4° (`E237`) |

- Thân khí cầu (`I1`, `I2`) chỉ có gập lồi, góc nhỏ (cong từ từ): gập nhẹ, đừng bẻ sắc.
- `I8`, `I9` có góc 107.4° và 129.3°: gập thật sát rồi mới dán.
- Muốn xem từng đường: `project.py show blimp folds`.

## Thứ tự dán

Lắp từng thân riêng, thân lớn trước: thân khí cầu, rồi `I3`, `I4`, `I5`, `I6`, `I7`, `I8`, `I9`. Trong mỗi thân, góc gập lớn dán trước, cặp dài và thẳng nhất để cuối. Độ dài làm tròn 0.1 mm. "Tai: I1" nghĩa là tai dán nằm ở mảnh `I1`, bôi keo vào tai rồi ép vào mép cặp.

### A. Thân khí cầu

**A1. Dán kín riêng `I1`** (24 cặp, tất cả tai ở `I1`, đều gập lồi):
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

**A2. Dán kín riêng `I2`** (8 cặp, tai ở `I2`, gập lồi):
11. `P005`, `P035`: 27.8 mm, 44.8°.
12. `P021`, `P036`, `P045`: 24.9 mm, 42.7°.
13. `P015`: 20.7 mm, 18.1°.
14. `P037`: 27.1 mm, 12.6°.
15. `P006`: 29.3 mm, 11.1°.

**A3. Ghép `I1` với `I2`** (26 cặp, `I1` nối `I2`, đều gập lồi). Dán theo thứ tự này; tai ở mảnh ghi trong ngoặc:
16. `P001`, `P002`, `P007` (tai `I2`), `P010` (tai `I1`): 27.8 mm, 44.8°.
17. `P014` (tai `I2`); `P008`, `P025`, `P031`, `P038`, `P049` (tai `I1`): 24.9 mm, 42.7°.
18. `P013`, `P019`, `P028`, `P032`: tai `I2`, 20.0 mm, 36.0°.
19. `P044` (tai `I2`), `P050` (tai `I1`): 23.3 mm, 32.5°.
20. `P016`, `P020`, `P058`: tai `I2`, 11.2 mm, 31.7°.
21. `P042` (tai `I2`); `P043`, `P048`, `P054` (tai `I1`): 8.1 mm, 25.0°.
22. `P039`: tai `I2`, 20.7 mm, 24.8°.
23. `P026`: tai `I1`, 27.1 mm, 12.6°.
24. `P009`: tai `I1`, 29.3 mm, 11.1°. Đây là **mép dán cuối của thân khí cầu** (xem "Mép dán cuối").

### B. Các thân phụ

**B1. `I3`** (18 cặp, tai ở `I3`; trang 1):
25. Gập lồi gần 90°: `P155` (5.6 mm, 92.2°); `P157`, `P158` (7.9 mm, 91.2°); `P154` (9.4 mm, 90.2°); `P145`, `P149` (5.6 mm, 87.3°).
26. Cặp `flat` (góc nhỏ hơn 3.0°), từ ngắn đến dài: `P153` (4.8 mm), `P152` (6.9 mm), `P140`, `P142` (7.3 mm), `P141`, `P143` (7.5 mm), `P156` (7.9 mm), `P146`, `P148` (8.7 mm), `P147`, `P151` (8.8 mm).
27. Cuối cùng `P150` (10.5 mm, flat).

**B2. `I4`** (18 cặp, tai ở `I4`; trang 1):
28. Gập lồi: `P112` (5.6 mm, 92.2°); `P109`, `P110` (7.9 mm, 91.2°); `P121` (9.4 mm, 90.2°); `P125`, `P126` (5.6 mm, 87.3°).
29. Cặp `flat`: `P117`, `P118` (4.8 mm), `P122` (6.9 mm), `P105` (7.3 mm), `P106`, `P115` (7.5 mm), `P116` (7.9 mm), `P113` (8.5 mm), `P107`, `P114` (8.7 mm), `P111` (8.8 mm).
30. Cuối cùng `P108` (8.8 mm, flat; dài ngang `P111`, dài nhất trong nhóm flat của `I4`).

**B3. `I5`** (18 cặp, tai ở `I5`; trang 2):
31. Gập lồi: `P132`, `P139` (5.6 mm, 92.2°); `P131`, `P138` (7.9 mm, 91.2°); `P144` (9.4 mm, 90.2°); `P135` (5.6 mm, 87.3°).
32. Cặp `flat`: `P133`, `P137` (4.8 mm), `P134` (6.9 mm), `P119` (7.3 mm), `P120`, `P124` (7.5 mm), `P123` (8.5 mm), `P127`, `P128` (8.7 mm), `P129`, `P130` (8.8 mm).
33. Cuối cùng `P136` (10.5 mm, flat).

**B4. `I6`** (9 cặp, tai ở `I6`; trang 1):
34. `P079` (5.7 mm, lồi 65.5°); `P061` (8.7 mm, lồi 50.8°); `P086` (9.1 mm, lồi 49.5°); `P060`, `P081` (3.9 mm, lồi 46.5°); `P059` (7.0 mm, lồi 43.5°); `P065` (6.2 mm, **lõm** 6.8°).
35. Cuối cùng `P068`, `P082` (13.4 mm, lồi 46.5°).

**B5. `I7`** (5 cặp, tai ở `I7`; trang 1):
36. `P080`, `P087` (15.1 mm, lồi 92.5°); `P069` (1.2 mm, lồi 42.7°, dùng nhíp); `P070` (10.8 mm, **lõm** 24.8°).
37. Cuối cùng `P088` (15.1 mm, lồi 87.5°).

**B6. `I8`** (16 cặp, tai ở `I8`; trang 1):
38. `P094`, `P095`, `P096`: 4.8 mm, lồi 129.3°.
39. `P101`, `P102`, `P103`, `P104`: 3.4 mm, **lõm** 107.4°.
40. `P091`, `P092`, `P093`: 9.5 mm, lồi 71.6°; `P100`: 8.6 mm, lồi 68.8°.
41. `P089`: 3.6 mm, lồi 46.2°; `P090`: 3.4 mm, lồi 42.3°; `P097`, `P099`: 1.4 mm, **lõm** 37.8°.
42. Cuối cùng `P098` (9.5 mm, lồi 71.6°).

**B7. `I9`** (16 cặp, tai ở `I9`; trang 1):
43. `P067`, `P072`, `P073`: 4.8 mm, lồi 129.3°.
44. `P076`, `P077`, `P083`, `P084`: 3.4 mm, **lõm** 107.4°.
45. `P063`, `P064`, `P066`, `P071`: 9.5 mm, lồi 71.6°; `P078`: 8.6 mm, lồi 68.8°.
46. `P062`: 3.6 mm, lồi 46.2°; `P075`, `P085`: 1.4 mm, **lõm** 37.8°.
47. Cuối cùng `P074` (9.5 mm, lồi 71.6°).

### Ghép các thân

48. Dữ liệu không có cặp mép giữa các thân (`neighbours` của `I3`-`I9` rỗng), nên vị trí gắn không có ID `P…` và không có tai chung. Sau khi thân khí cầu đã kín (bước 24), xem `work/preview_3d.png` để biết thân phụ nào gắn vào đâu, rồi gắn từng thân bằng keo ở mép tiếp xúc. Chỉ làm theo ảnh preview; không đoán vị trí.

## Mép dán cuối

- Mép cuối của cả mô hình là **`P009`** (cặp `I1`-`I2`, 29.3 mm, gập lồi 11.1°, tai ở `I1`). Lý do: đây là cặp dài nhất (29.3 mm, bằng `P006` và `P041`), góc gập chỉ 11.1° nên hai mép gần như phẳng, tai dán lộ rõ và dễ ép bằng ngón tay; nó là mép nối hai tờ nên nằm ở ngoài, không cần luồn tay vào khoang trong.
- Lưới hở và có 8 thân, không có thông tin nào về "đáy" hay "lưng" trong dữ liệu. Trước khi dán, nhìn nhãn `P009` trên bản in và `work/preview_3d.png` để chắc nó nằm ở phía bụng hoặc lưng, không nằm trong khoang bị thân phụ che. Nếu bị che, chuyển sang `P041` (`I1`, 29.3 mm, 11.1°) hoặc `P006` (`I2`, 29.3 mm, 11.1°) và dán `P009` sớm hơn.
- Thân phụ gắn lên thân khí cầu **sau** khi `P009` đã dán; nếu một thân phụ che mất `P009` thì dán `P009` trước.

## Mẹo

- Dán thử khô (chưa keo) một cặp ở mỗi nhóm góc để biết tai dán gập về phía nào.
- Với `I3`, `I4`, `I5`: cặp `flat` nối hai mặt gần như cùng phẳng, nên tai dán nằm phẳng như một dải; ép bằng cạnh thước, đừng bôi keo dày.
- Với `I8`, `I9`: cặp 1.4 mm và 3.4 mm gần như không còn chỗ cho keo; chấm bằng đầu tăm, đừng dùng que.
- `I1` và `I2` in trên hai trang khác nhau: cắt cả hai trước khi dán bước A3, đối chiếu nhãn `P…` ở hai phía của mép.
- Cạnh biên (không có cặp) không có tai dán; không cần dán.
- Cần tra lại một cặp: `project.py show blimp P009`.
