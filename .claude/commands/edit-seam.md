---
description: "Cắt, nối hoặc trả về tự động cho một cạnh"
argument-hint: "<ten> <cut|join|auto> <edge_id>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần đủ ba tham số: tên, hành động `cut|join|auto`, ID cạnh (`E012`; pair ID `P003` cũng được). Thiếu hoặc sai hành động thì hỏi lại.
2. Chạy `scripts/project.py seam <ten> <cut|join|auto> <edge_id>`. `auto` gỡ override của cạnh đó.
3. Khi `ok`: báo `stats.islands` trước/sau (lấy trước bằng `project.py status` nếu cần so), cảnh báo mới (đặc biệt `FLAP_OVERLAP`). Nếu đã có layout thì pack và preview đã tự chạy lại; đề xuất xem `work/unfold_preview.png` hoặc `/qa <ten>`.
4. Khi `ok: false`, **báo ngay**, state không đổi:
   - `JOIN_OVERLAP`: nối sẽ làm các mặt chồng nhau trên 2D; nêu cạnh và các cặp mặt trong `details`, nói rằng không nối được.
   - `JOIN_CYCLE`: nối tạo vòng không phẳng được.
   - `JOIN_TOO_LARGE`: mảnh sẽ vượt khổ giấy.
   - `JOIN_INVALID`: cạnh biên hoặc non-manifold.
   Đề xuất cạnh khác hoặc giữ nguyên; không thử lại cùng lệnh.
