---
description: "Chuẩn hoá lưới và đánh giá độ phức tạp"
argument-hint: "<ten> [--up z|y] [--weld-epsilon E] [--decimate N]"
allowed-tools: Bash(.venv/bin/python scripts/mesh_prep.py:*), Bash(.venv/Scripts/python.exe scripts/mesh_prep.py:*), Read, Agent
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>`. Giao việc cho agent `mesh-inspector` (Agent tool), truyền tên project và các cờ người dùng gõ (`--up`, `--weld-epsilon`, `--decimate`, `--blender`).
2. Agent chạy `scripts/mesh_prep.py <ten> ...` và đọc `work/mesh_report.json`.
3. Báo lại: số đỉnh/mặt, `watertight`, `complexity.level`, `needs_decimation`, lỗ hở/non-manifold kèm ID, kết luận.
4. `ok: false` (ví dụ `BLENDER_NOT_FOUND`, `NOT_PREPARED`): báo mã lỗi và dừng.
5. Bước tiếp theo: `/unfold <ten>` (hoặc giảm mặt nếu agent kết luận cần).
