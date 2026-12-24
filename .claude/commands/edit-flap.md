---
description: "Lật phía, ẩn hoặc hiện tai dán của một cặp mép"
argument-hint: "<ten> <flip|hide|show> <pair_id>"
allowed-tools: Bash(.venv/bin/python scripts/project.py:*), Bash(.venv/Scripts/python.exe scripts/project.py:*), Read
---

Quy ước: gọi Python bằng `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`) từ thư mục gốc repo. Không tự tính số; không sửa `state.json` hay `work/`. Tham số người dùng: $ARGUMENTS. Thiếu tham số bắt buộc thì hỏi lại, không đoán. Nếu stdout có `"ok": false`: báo `error.code` và `error.message`, nêu cách xử lý theo `docs/CONTRACT.md`, dừng.

1. Cần đủ ba tham số: tên, `flip|hide|show`, pair ID (`P003`). Thiếu thì hỏi lại.
2. Chạy `scripts/project.py flap <ten> <flip|hide|show> <pair_id>`.
3. Khi `ok`: chạy `scripts/project.py show <ten> <pair_id>` và báo `flap.island`, `flap.flipped`, `flap.hidden`, `flap.overlaps`, cảnh báo `FLAP_OVERLAP` còn lại. Nhắc: mỗi cặp phải còn đúng một tai dán; nếu `hide` thì phía còn lại không tự có tai dán, người dùng phải tự biết mép đó dán bằng cách khác.
4. Nếu `flip` vẫn còn `overlaps`, đề xuất `hide` hoặc đổi đường cắt bằng `/edit-seam`.
   Cặp có `flap.auto_hidden: true` (cảnh báo `FLAP_AUTO_HIDDEN`) là do unfold tự ẩn vì không còn chỗ ở cả hai phía; `show` hoặc `flip` làm tai dán hiện lại nhưng thường sẽ chồng (`FLAP_OVERLAP`), `flip` lần nữa thì trở về tự ẩn.
5. `ok: false`: báo mã lỗi và dừng (state không đổi).
