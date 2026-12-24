# Hướng dẫn lắp ráp: sheep

## Tổng quan

- Số mảnh: 9 (I1 đến I9), tổng 4 trang A4; số cặp mép dán: 249; chiều cao mô hình: 150.0 mm.
- Lưới hở và gồm 6 thân rời: thân chính ghép từ I1, I2, I3, I4 (có cặp mép chung); I5, I6, I7, I8, I9 là 5 thân riêng, không có cặp nào nối với thân chính. Dữ liệu không cho biết các thân riêng gắn vào đâu: đối chiếu `work/preview_3d.png` rồi dán keo trực tiếp.
- Trang: I4 và I5 đến I9 ở trang 1, I1 ở trang 2, I3 ở trang 3, I2 ở trang 4.
- Cảnh báo cần biết: 3 tai dán đè lên mặt kề (P153, P165, P168), 3 tai dán tự ẩn (P213, P237, P247), chiều pháp tuyến 5 mảnh hở được đoán (kiểm tra mặt in là mặt ngoài).

## Chuẩn bị

- In ở 100% (Actual size), tắt Fit to page. Đo thước 50 mm trên mỗi trang; lệch nghĩa là máy in đã co/giãn, in lại.
- Giấy: 200 gsm (khoảng 160 đến 250 gsm). Mô hình cao 150.0 mm nhưng có 526 mặt, nhiều tai dán hẹp (chiều cao tai thường 2.0 mm), nên dùng giấy đủ cứng mà vẫn gập sắc; I5 đến I9 là mảnh nhỏ, 160 gsm vẫn được.
- Rạch đường gập nhẹ bằng bút rạch hoặc đầu kim đan, thước kim loại, trước khi cắt rời. Chỉ rạch ở mặt in cho gập lõm; gập lồi rạch ở mặt sau, hoặc rạch nhẹ rồi gập thử. Với góc nhỏ (dưới 20°) chỉ cần rạch rất nhẹ.
- Cắt theo nét liền đen; tai dán cắt theo nét mảnh nhạt. Cắt mảnh nhỏ (I6 đến I9) bằng dao mũi nhọn.
- Keo: keo dán giấy dạng gel hoặc PVA đặc, bôi mỏng bằng tăm lên tai dán, giữ kẹp 10 đến 20 giây mỗi mép. Tai dán 2.0 mm rất hẹp: bôi ít để không trào ra mặt in.
- Bản in ghi ID cặp (P…) và ID mảnh (I…); ID cạnh (E…) chỉ có trong preview, nên mục Gập chỉ nêu số lượng và góc.

## Gập

Tổng 408 đường gập nhìn thấy: 325 gập lồi (nét chấm gạch), 83 gập lõm (nét đứt đều). Nhìn từ mặt in: gập lồi nhô lên về phía bạn, gập lõm lõm xuống. Gập xong từng mảnh trước khi dán; làm góc lớn trước, góc nhỏ sau.

| Mảnh | Đường gập | Lồi | Lõm | Góc lớn nhất (độ) | Số đường từ 60° |
|---|---|---|---|---|---|
| I1 | 118 | 98 | 20 | 61.1 | 1 |
| I2 | 46 | 44 | 2 | 39.0 | 0 |
| I3 | 100 | 71 | 29 | 102.8 | 1 |
| I4 | 36 | 29 | 7 | 113.2 | 1 |
| I5 | 76 | 55 | 21 | 87.9 | 4 |
| I6 | 10 | 9 | 1 | 100.2 | 5 |
| I7 | 11 | 9 | 2 | 100.2 | 4 |
| I8 | 6 | 5 | 1 | 96.3 | 4 |
| I9 | 5 | 5 | 0 | 100.6 | 4 |

Thứ tự trong mỗi mảnh: (1) các đường từ 60° trở lên, (2) các đường 20° đến dưới 60°, (3) các đường còn lại (nhẹ tay, ngưỡng phẳng là 3.0°). Đường gập dưới ngưỡng này không được vẽ.
Các cặp mép dán cũng có loại gập riêng (lồi/lõm/phẳng, kèm góc trong bảng bên dưới): gập tai dán trước khi dán, còn gập của cặp hình thành khi áp hai mép vào nhau.

## Thứ tự dán

Bắt đầu từ I1 (diện tích lớn nhất, 12090.5 mm², trang 2). Thêm lần lượt mảnh kề có nhiều cặp chung với phần đã dựng: I3 (73 cặp chung với I1), rồi I4 (24 cặp với I3, 2 với I1), rồi I2 (25 cặp với I4, 9 với I1). Các mép trong cùng một mảnh dán trước khi gắn mảnh vào cụm.

1. **Khép nội bộ I1** (32 cặp). Dán các mép cùng mảnh để I1 thành khối trước.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P172 | I1 với I1 | I1 | 22.9 | lồi 20.7° |  |
   | P179 | I1 với I1 | I1 | 22.6 | lồi 23.4° |  |
   | P157 | I1 với I1 | I1 | 21.5 | lồi 31.4° |  |
   | P153 | I1 với I1 | I1 | 20.6 | lồi 27.1° | tai đè mặt kề, tỉa |
   | P158 | I1 với I1 | I1 | 19.2 | lồi 17.1° |  |
   | P173 | I1 với I1 | I1 | 18.4 | lồi 20.5° |  |
   | P165 | I1 với I1 | I1 | 10.3 | lồi 8.3° | tai đè mặt kề, tỉa |

   Các cặp còn lại (dài 4.2 đến 17.6 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I1: P082, P083, P085, P087, P088, P090, P091, P092, P093, P094, P095, P096, P151, P152, P167, P169, P178, P183, P187, P188, P189, P191, P192, P193, P194

2. **Khép nội bộ I3** (14 cặp).

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P034 | I3 với I3 | I3 | 18.9 | lồi 38.0° |  |
   | P032 | I3 với I3 | I3 | 18.7 | lõm 15.7° |  |
   | P106 | I3 với I3 | I3 | 17.9 | phẳng 0.9° |  |
   | P168 | I3 với I3 | I3 | 17.5 | lồi 23.3° | tai đè mặt kề, tỉa |
   | P161 | I3 với I3 | I3 | 16.8 | lồi 25.4° |  |
   | P100 | I3 với I3 | I3 | 16.4 | lồi 9.4° |  |
   | P213 | I3 với I3 | - | 5.8 | lồi 29.8° | không tai, dán mép sát mép |

   Các cặp còn lại (dài 7.4 đến 16.2 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I3: P033, P105, P107, P114, P200, P202, P214

3. **Gắn I3 vào I1** (73 cặp). Cặp dài nhất và phẳng (P171) làm đường dẫn; dán từ cặp dài ra cặp ngắn.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P171 | I3 với I1 | I1 | 24.0 | phẳng 1.0° |  |
   | P181 | I1 với I3 | I3 | 19.6 | lồi 23.7° |  |
   | P185 | I1 với I3 | I3 | 18.6 | lồi 24.5° |  |
   | P180 | I1 với I3 | I3 | 18.2 | lồi 24.7° |  |
   | P212 | I3 với I1 | I3 | 17.4 | lõm 17.9° |  |
   | P070 | I3 với I1 | I3 | 17.3 | lồi 31.7° |  |

   Các cặp còn lại (dài 3.3 đến 17.3 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I1: P035, P036, P080, P081, P084, P101, P115, P116, P121, P130, P133, P135, P136, P137, P138, P141, P142, P143, P154, P160, P166, P176, P186, P201, P208, P209, P210, P215
   - tai dán ở I3: P078, P079, P089, P097, P117, P118, P119, P120, P122, P123, P124, P125, P126, P127, P128, P129, P131, P132, P134, P139, P140, P150, P155, P156, P159, P177, P182, P190, P195, P196, P199, P203, P205, P206, P207, P211, P216, P217, P218

4. **Gắn I4 vào I3** (24 cặp).

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P031 | I4 với I3 | I4 | 25.1 | phẳng 0.7° |  |
   | P071 | I3 với I4 | I4 | 24.2 | lõm 16.4° |  |
   | P068 | I4 với I3 | I4 | 20.5 | phẳng 1.6° |  |
   | P049 | I4 với I3 | I4 | 17.7 | lồi 24.0° |  |
   | P098 | I4 với I3 | I4 | 17.4 | lõm 83.1° |  |
   | P055 | I4 với I3 | I4 | 15.9 | lồi 21.5° |  |

   Các cặp còn lại (dài 6.8 đến 15.4 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I3: P029, P061, P073, P074, P075, P077, P108
   - tai dán ở I4: P030, P067, P072, P076, P086, P099, P109, P110, P113, P184, P204

5. **Gắn I4 vào I1** (2 cặp).

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P069 | I4 với I1 | I1 | 30.6 | phẳng 1.2° |  |
   | P147 | I1 với I4 | I1 | 17.7 | lồi 14.6° |  |

6. **Khép nội bộ I2** (15 cặp).

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P042 | I2 với I2 | I2 | 25.8 | lồi 38.4° |  |
   | P027 | I2 với I2 | I2 | 23.0 | phẳng 0.8° |  |
   | P063 | I2 với I2 | I2 | 22.6 | lồi 13.0° |  |
   | P044 | I2 với I2 | I2 | 22.5 | lồi 34.4° |  |
   | P056 | I2 với I2 | I2 | 20.2 | lồi 28.7° |  |
   | P059 | I2 với I2 | I2 | 18.9 | lồi 18.8° |  |

   Các cặp còn lại (dài 14.4 đến 18.7 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I2: P038, P041, P043, P045, P047, P051, P052, P053, P058

7. **Gắn I2 vào I1** (9 cặp).

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P149 | I2 với I1 | I1 | 25.8 | lồi 15.6° |  |
   | P164 | I1 với I2 | I1 | 25.8 | lồi 37.7° |  |
   | P175 | I1 với I2 | I2 | 20.2 | lồi 23.2° |  |
   | P162 | I1 với I2 | I1 | 18.7 | lồi 23.2° |  |
   | P174 | I2 với I1 | I1 | 17.7 | lồi 19.8° |  |
   | P170 | I1 với I2 | I2 | 17.7 | lồi 38.9° |  |

   Các cặp còn lại (dài 12.4 đến 14.4 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I2: P163
   - tai dán ở I1: P197, P198

8. **Gắn I2 vào I4 (trừ P148)** (24 cặp). Để lại P148, mép dán cuối.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P057 | I2 với I4 | I2 | 27.3 | lõm 5.1° |  |
   | P040 | I2 với I4 | I2 | 27.1 | lồi 18.5° |  |
   | P025 | I4 với I2 | I4 | 25.0 | phẳng 0.6° |  |
   | P048 | I2 với I4 | I2 | 24.9 | phẳng 2.3° |  |
   | P144 | I2 với I4 | I2 | 23.4 | phẳng 1.9° |  |
   | P028 | I2 với I4 | I2 | 22.1 | phẳng 2.0° |  |

   Các cặp còn lại (dài 7.2 đến 21.3 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I4: P026, P037, P046, P050, P102, P103, P104, P146
   - tai dán ở I2: P039, P054, P060, P062, P064, P065, P066, P111, P112, P145

9. **Khép I5 (thân rời, trang 1)** (31 cặp). Không có cặp nối sang mảnh khác.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P238 | I5 với I5 | I5 | 12.5 | lồi 42.0° |  |
   | P248 | I5 với I5 | I5 | 8.1 | lồi 51.2° |  |
   | P240 | I5 với I5 | I5 | 7.4 | lõm 8.4° |  |
   | P232 | I5 với I5 | I5 | 7.1 | lồi 57.1° |  |
   | P221 | I5 với I5 | I5 | 6.7 | lồi 4.3° |  |
   | P222 | I5 với I5 | I5 | 6.4 | lồi 19.5° |  |
   | P237 | I5 với I5 | - | 4.9 | lồi 36.7° | không tai, dán mép sát mép |
   | P247 | I5 với I5 | - | 2.3 | lồi 18.4° | không tai, dán mép sát mép |

   Các cặp còn lại (dài 0.5 đến 6.4 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I5: P219, P220, P223, P224, P225, P226, P227, P228, P229, P230, P231, P233, P234, P235, P236, P239, P241, P242, P243, P244, P245, P246, P249

10. **Khép I6 (thân rời, trang 1)** (8 cặp). Không có cặp nối sang mảnh khác.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P004 | I6 với I6 | I6 | 17.6 | lồi 99.5° |  |
   | P006 | I6 với I6 | I6 | 16.0 | lồi 71.8° |  |
   | P007 | I6 với I6 | I6 | 12.7 | lồi 88.3° |  |
   | P008 | I6 với I6 | I6 | 10.7 | lồi 86.5° |  |
   | P002 | I6 với I6 | I6 | 10.6 | lồi 94.9° |  |
   | P005 | I6 với I6 | I6 | 9.9 | lồi 16.8° |  |

   Các cặp còn lại (dài 5.8 đến 7.2 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I6: P001, P003

11. **Khép I7 (thân rời, trang 1)** (8 cặp). Không có cặp nối sang mảnh khác.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P016 | I7 với I7 | I7 | 16.7 | lồi 99.5° |  |
   | P014 | I7 với I7 | I7 | 16.0 | lồi 71.8° |  |
   | P020 | I7 với I7 | I7 | 15.8 | lồi 92.2° |  |
   | P018 | I7 với I7 | I7 | 12.7 | lồi 88.3° |  |
   | P013 | I7 với I7 | I7 | 10.7 | lồi 71.3° |  |
   | P015 | I7 với I7 | I7 | 10.6 | lồi 94.9° |  |

   Các cặp còn lại (dài 7.2 đến 7.2 mm, tra độ dài từng cặp bằng `project.py show sheep <P…>`):
   - tai dán ở I7: P017, P019

12. **Khép I8 (thân rời, trang 1)** (4 cặp). Không có cặp nối sang mảnh khác.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P023 | I8 với I8 | I8 | 20.9 | lồi 97.6° |  |
   | P022 | I8 với I8 | I8 | 7.2 | lồi 82.7° |  |
   | P024 | I8 với I8 | I8 | 7.2 | lồi 83.3° |  |
   | P021 | I8 với I8 | I8 | 5.8 | lồi 80.5° |  |

13. **Khép I9 (thân rời, trang 1)** (4 cặp). Không có cặp nối sang mảnh khác.

   | Cặp | Gắn | Tai dán ở | Dài (mm) | Gập | Ghi chú |
   |---|---|---|---|---|---|
   | P010 | I9 với I9 | I9 | 24.7 | lồi 68.5° |  |
   | P011 | I9 với I9 | I9 | 21.2 | lồi 93.3° |  |
   | P012 | I9 với I9 | I9 | 7.2 | lồi 83.6° |  |
   | P009 | I9 với I9 | I9 | 5.8 | lồi 80.5° |  |

14. **Mép dán cuối: P148** (xem mục tiếp theo).

## Mép dán cuối

- Cặp **P148**: I2 với I4, dài 34.5 mm (cặp dài nhất giữa I2 và I4), gập phẳng 2.3° nghĩa là gần như phẳng, nên là đường thẳng, dán một lần không phải uốn. Tai dán nằm ở I4, cao 5.0 mm, không bị đè.
- Lý do chọn: dài, thẳng, và ở bước cuối cùng chỉ còn hai mảnh I2 và I4 cần khép. Lưới hở nên có thể thò tay qua biên hở để ép mép từ trong. Dữ liệu không có toạ độ 3D để xác nhận vị trí đáy/lưng, nên trước khi dán hãy kiểm tra `work/preview_3d.png`: nếu P148 nằm trong khoang không thò tay vào được, đổi sang P069 (I1 với I4, 30.6 mm, phẳng 1.2°) hoặc P031 (I3 với I4, 25.1 mm, phẳng 0.7°) làm mép cuối.
- Cách dán: bôi keo lên tai dán, áp từ một đầu sang đầu kia, ấn bằng ngón tay hoặc cán bút từ phía ngoài; giữ 20 giây.

## Mẹo

- Tai dán đè lên mặt kề (FLAP_OVERLAP): tỉa bằng kéo trước khi dán, cắt phần tai nằm đè lên mặt kề, giữ phần tai không đè.
  - P153: tai ở I1, cạnh dài 20.6 mm, phần đè 19.7 mm² trên mặt 10.
  - P165: tai ở I1, cạnh dài 10.3 mm, phần đè 14.5 mm² trên mặt 23.
  - P168: tai ở I3, cạnh dài 17.5 mm, phần đè 14.0 mm² trên mặt 119.
- Tai dán tự ẩn (FLAP_AUTO_HIDDEN, cạnh quá ngắn): không có tai, dán mép sát mép hoặc dán băng keo trong ở mặt sau.
  - P213: I3, dài 5.8 mm.
  - P237: I5, dài 4.9 mm.
  - P247: I5, dài 2.3 mm.
- Muốn có tai ở các cặp ẩn thì chạy `/edit-flap sheep show <P…>` rồi `/pack`, `/export-pattern` lại; không cần nếu dán băng keo được.
- Mặt in là mặt ngoài. Kiểm tra mặt trong bị đoán hướng ở 5 mảnh hở (ORIENTATION_GUESSED) bằng `work/preview_3d.png` (mặt cam là mặt trong) trước khi cắt.
- Dán thử khô (không keo) từng cụm để kiểm tra khớp, nhất là I1 với I3 (73 cặp).
- Mảnh hở nên khó giữ dáng: đặt cụm lên khuôn tròn (ví dụ cốc) khi keo khô.
