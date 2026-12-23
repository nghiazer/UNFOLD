---
description: "Tóm tắt trạng thái project: cảnh báo, số trang, số mảnh, bước tiếp theo"
argument-hint: "<ten>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>`. Chạy `scripts/project.py status <ten>`.
2. Báo ngắn (dưới 10 dòng): giai đoạn đã đạt, số trang, số mảnh (islands), số cặp (pairs), số override, cảnh báo còn lại (nêu mã và ID), file cũ (stale), và `next_step` đúng như script trả về.
3. Không mở PNG, không đọc thêm file trừ khi người dùng hỏi sâu.
