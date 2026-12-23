---
description: "Tạo project mới từ file 3D"
argument-hint: "<ten> <duong_dan_3d>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần đủ hai tham số: tên (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`) và đường dẫn file 3D. Thiếu thì hỏi.
2. Chạy: `scripts/project.py new <ten> <duong_dan_3d>`.
3. Lỗi `PROJECT_EXISTS`: hỏi người dùng muốn dùng tên khác hay làm việc tiếp trên project cũ; không xoá gì.
4. Khi `ok`: báo file đã sao chép vào `input/` (chỉ đọc) và bước tiếp theo `/prep <ten>`.
