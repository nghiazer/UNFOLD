---
name: pack-export
description: Xếp các mảnh lên trang A4/Letter bằng pack_layout.py, vẽ preview bằng render_preview.py, xuất PDF/SVG bằng export_print.py và kiểm tra bằng project.py qa. Dùng khi /pack, /qa, /export-pattern, /edit-layout.
---

# pack-export

Lệnh (từ thư mục gốc repo, Windows dùng `.venv/Scripts/python.exe`):
- `scripts/pack_layout.py <ten> [--paper A4|Letter] [--margin MM] [--padding MM] [--height MM]` → `work/layout.json`. Nếu height/paper/margin khác `unfold.json` thì tự chạy lại unfold. Thiếu hoặc cũ: `NOT_UNFOLDED`.
- `scripts/render_preview.py <ten>` → `work/unfold_preview.png`, `work/page_NN.png`.
- `scripts/export_print.py <ten>` → `output/pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`. Layout cũ: `LAYOUT_STALE` (chạy lại `/pack`).
- `scripts/project.py island <ten> <island_id> [--page N] [--rotate DEG] [--move X Y] [--unlock]`: khoá vị trí/góc xoay một mảnh rồi pack lại. `--move` là góc dưới-trái tuyệt đối trên tờ giấy (mm).
- `scripts/project.py qa <ten>` → `{"pass", "issues":[…,"suggestion"]}`.

`layout.json`: `pages[]` (`islands`, `fill_ratio`), `placements[]` (`island`, `page`, `rotation`, `x`, `y`, `w`, `h`, `locked`). Cảnh báo: `OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `LOCK_STALE`; preview/in: `LABEL_OMITTED`. Mảnh đã khoá vẫn được giữ dù có cảnh báo.

Chuẩn in: `.claude/rules/print-standards.md`. Preview và bản in dùng chung một nguồn vẽ nên không lệch nhau.

Trình tự xuất: `/pack` → `/qa` (sửa đến khi `pass`) → `/export-pattern`. Nhắc người dùng in 100% và đo thước 50 mm.
