---
description: "Kiểm tra bản in trước khi xuất"
argument-hint: "<ten>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read, Agent
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>`. Giao việc cho agent `print-qa` (Agent tool).
2. Agent chạy `scripts/project.py qa <ten>`, xem từng `work/page_NN.png`, trả về danh sách sửa lỗi theo ID kèm lệnh slash.
3. Chuyển danh sách đó cho người dùng, giữ nguyên ID và lệnh; không tự chạy các lệnh sửa trừ khi người dùng đồng ý.
4. `pass: true`: đề xuất `/export-pattern <ten>`. Ngược lại: sửa rồi chạy lại `/qa <ten>`.
5. `ok: false` (`NOT_UNFOLDED`, `LAYOUT_STALE`): nêu lệnh cần chạy trước (`/unfold` hoặc `/pack`).
