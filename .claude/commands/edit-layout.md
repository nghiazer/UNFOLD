---
description: "Khoá trang, xoay hoặc dời một mảnh trên tờ giấy"
argument-hint: "<ten> <island_id> [--page N] [--rotate DEG] [--move X Y]"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Bash(.venv/bin/python scripts/render_preview.py:*), Bash(.venv/Scripts/python.exe scripts/render_preview.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>` và `<island_id>` (`I2`) và ít nhất một trong `--page`, `--rotate`, `--move`. Thiếu thì hỏi. `--move X Y` là góc dưới-trái tuyệt đối trên tờ giấy (mm); không tự chọn X, Y: nếu người dùng chỉ nói "dời sang phải" thì hỏi số hoặc đọc `placements` của mảnh từ `layout.json` rồi hỏi lại. `--unlock` bỏ khoá nếu người dùng muốn.
2. Chạy `scripts/project.py island <ten> <island_id> [cờ]` (lưu khoá và pack lại), rồi `scripts/render_preview.py <ten>`.
3. Báo vị trí mới của mảnh (`page`, `x`, `y`, `rotation` từ `layout.json`) và cảnh báo `OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `LOCK_STALE`. Mảnh khoá vẫn được giữ dù có cảnh báo, nên phải báo rõ.
4. Chưa có layout (`NOT_UNFOLDED`/thiếu `layout.json`): bảo chạy `/pack <ten>` trước.
5. Xem `work/page_NN.png` của trang liên quan chỉ khi có cảnh báo hoặc người dùng muốn.
