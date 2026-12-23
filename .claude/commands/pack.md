---
description: "Xếp các mảnh lên trang giấy và vẽ preview từng trang"
argument-hint: "<ten> [--paper A4|Letter] [--margin 10]"
allowed-tools: Bash(.venv/bin/python scripts/pack_layout.py:*), Bash(.venv/Scripts/python.exe scripts/pack_layout.py:*), Bash(.venv/bin/python scripts/render_preview.py:*), Bash(.venv/Scripts/python.exe scripts/render_preview.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>`. Chỉ truyền cờ người dùng gõ.
2. Chạy `scripts/pack_layout.py <ten> [--paper ...] [--margin ...]`, rồi `scripts/render_preview.py <ten>`.
3. Báo từ JSON: số trang, `fill_ratio` từng trang, cảnh báo (`OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `LOCK_STALE`) kèm ID. Chỉ mở `work/page_NN.png` khi có cảnh báo hoặc người dùng yêu cầu.
4. `NOT_UNFOLDED`: bảo chạy `/unfold <ten>`. Đổi khổ/lề có thể làm unfold chạy lại; overrides vẫn được giữ.
5. Bước tiếp theo: `/qa <ten>`.
