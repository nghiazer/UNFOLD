---
description: "Trải phẳng mô hình thành mảnh 2D (mm) và vẽ preview"
argument-hint: "<ten> [--height 150] [--flap-width 5] [--fold-threshold 3] [--seams auto|uv|material] [--reset]"
allowed-tools: Bash(.venv/bin/python scripts/unfold.py:*), Bash(.venv/Scripts/python.exe scripts/unfold.py:*), Bash(.venv/bin/python scripts/render_preview.py:*), Bash(.venv/Scripts/python.exe scripts/render_preview.py:*), Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần `<ten>`. Chỉ truyền những cờ người dùng gõ; cờ được lưu vào `settings` (kể cả `--seams`: các lần chạy sau giữ nguồn đường cắt đó). `--seams uv` cắt theo đường nối UV + ranh giới vật liệu (mảnh gọn như papercraft làm tay, thường nhiều mảnh hơn); `--seams material` chỉ theo vật liệu; `--seams auto` quay về tự động.
2. Mặc định **giữ** overrides (cắt/nối, tai dán, khoá vị trí). Chỉ xoá khi có `--reset`.
3. Nếu `$ARGUMENTS` có `--reset` mà người dùng tự gõ thì chạy luôn. Nếu bạn định thêm `--reset` (ví dụ do `MESH_CHANGED`) thì **trước khi chạy** phải nói rõ sẽ mất: mọi override cạnh (`force_cut`/`force_join`), tai dán đã lật/ẩn, vị trí mảnh đã khoá, và `pair_registry` (ID `P…` được cấp lại); `settings` được giữ. Chờ người dùng đồng ý. Có thể xem số lượng bằng `scripts/project.py status <ten>`.
4. Chạy `scripts/unfold.py <ten> [cờ]`, rồi `scripts/render_preview.py <ten>`.
5. Báo từ JSON: `stats.islands`, `seam_pairs`, `folds`, `max_edge_error_mm`, `overlap_cuts`, cảnh báo (nêu ID). Với `--seams uv|material` báo thêm `seam_source`, `charts.source` → `charts.merged` (mảnh UV trước/sau khi nhập mảnh nhỏ) và `source_cuts`. Chỉ mở `work/unfold_preview.png` khi cần kiểm tra bằng mắt hoặc người dùng muốn xem.
6. Lỗi: `NO_UV` thì nói mô hình không có dữ liệu UV/vật liệu (hoặc đã bị bỏ khi giảm mặt), gợi ý `/unfold <ten> --seams auto`; `NOT_PREPARED` thì `/prep <ten>`; `FACE_TOO_LARGE` thì nói `details.max_height_mm` và gợi ý giảm `--height`; `MESH_CHANGED` thì giải thích cần `--reset` (áp dụng bước 3).
7. Bước tiếp theo: tinh chỉnh bằng `/edit-seam`, `/edit-flap` hoặc `/pack <ten>`.
