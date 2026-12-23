---
description: "Xuất PDF/SVG và viết hướng dẫn lắp ráp"
argument-hint: "<ten>"
allowed-tools: Bash(.venv/bin/python scripts/export_print.py:*), Bash(.venv/Scripts/python.exe scripts/export_print.py:*), Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read, Agent
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>`. Nên chắc chắn đã `/qa` đạt; nếu chưa chạy, nói rõ và hỏi có tiếp tục không.
2. Chạy `scripts/export_print.py <ten>`. `LAYOUT_STALE`: bảo chạy `/pack <ten>` rồi thử lại.
3. Khi `ok`: giao cho agent `assembly-guide` viết `output/assembly_guide.md`.
4. Báo các file trong `files` (`output/pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`, `assembly_guide.md`), số trang, cảnh báo (`LABEL_OMITTED` nếu có).
5. Nhắc: in ở 100%, tắt scale-to-fit, đo thước 50 mm trên mỗi trang.
