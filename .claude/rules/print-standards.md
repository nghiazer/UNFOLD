# Chuẩn in

- Khổ giấy: A4 210×297 mm, Letter 215.9×279.4 mm. Mặc định A4.
- Lề an toàn: 10 mm mỗi phía (`--margin`). Dải dưới cùng 12 mm bên trong lề dành cho thước và nhãn trang; mảnh không được xếp vào đó.
- Kiểu đường (giữ nguyên khi in đen trắng):
  - Cắt: nét liền 0.35 mm, đen.
  - Gập lồi (mountain): nét chấm gạch (dash-dot) 0.25 mm, đỏ trong preview.
  - Gập lõm (valley): nét đứt đều 0.25 mm, xanh dương trong preview.
  - Tai dán (flap): nét mảnh nhạt 0.15 mm; cạnh gốc tai dán là đường gập, ba cạnh tự do vẽ nét mảnh nhạt và cắt theo nét đó.
- Mỗi trang có thước 50 mm (`ruler-50mm`) và nhãn trang. Trang 1 có thêm chú giải.
- In ở **100%** (Actual size), tắt "Fit to page"/"Scale to fit". Dặn người dùng đo thước 50 mm sau khi in; sai lệch nghĩa là máy in đã co/giãn.
- Giấy gợi ý: 160-200 gsm cho mô hình nhỏ, 200-250 gsm cho mô hình lớn hoặc nhiều mặt phẳng rộng; mép gập nên rạch nhẹ trước.
- Bản in chứa ID cặp (`P001`) và ID mảnh (`I1`), không chứa ID cạnh (`E012`); ID cạnh chỉ có trong preview.
- Số liệu kích thước, kiểm tra tràn lề, chồng mảnh: lấy từ `project.py show` và `project.py qa`, không ước lượng.
