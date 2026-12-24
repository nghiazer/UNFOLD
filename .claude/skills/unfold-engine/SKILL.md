---
name: unfold-engine
description: Trải phẳng lưới đã chuẩn hoá thành mảnh 2D bằng mm với scripts/unfold.py; giải thích unfold.json, cạnh fold/seam/boundary, cặp mép, tai dán, overrides và mã lỗi JOIN_*. Dùng khi /unfold, /edit-seam, /edit-flap.
---

# unfold-engine

Lệnh: `.venv/bin/python scripts/unfold.py <ten> [--height MM] [--flap-width MM] [--fold-threshold DEG] [--paper A4|Letter] [--margin MM] [--seams auto|uv|material] [--reset]`
Cờ được lưu vào `settings` trong `state.json`. Mặc định: height 150, flap 5, fold-threshold 3, seams auto.

Nguồn đường cắt (`--seams`, lưu thành `settings.seam_source`; hợp đồng mục 6a):
- `auto`: tự chọn đường cắt (ít mảnh nhất, có thể dài ngoằn ngoèo).
- `uv`: cắt theo đường nối UV và ranh giới vật liệu của mô hình gốc, như người làm papercraft tay: mảnh gọn, dễ nhận ra, nhưng thường nhiều mảnh hơn. Mảnh UV quá nhỏ (< 3 mặt hoặc < 150 mm²) được nhập vào mảnh kề (ưu tiên qua đường nối UV, mép dài và phẳng; giữ ranh giới vật liệu khi có thể). Mảnh UV vẫn có thể bị cắt thêm nếu tự chồng lấn hoặc quá khổ giấy.
- `material`: chỉ cắt theo ranh giới vật liệu. Chỉ có một vật liệu thì cảnh báo `NO_SOURCE_SEAMS` và cho kết quả như `auto`.
- Cần `work/uv_source.json` (file gốc có UV, không `--decimate`); thiếu thì lỗi `NO_UV`, state không đổi: dùng `--seams auto`.
- Stdout có `seam_source`, `charts` (`source` = số mảnh UV, `merged` = sau khi nhập mảnh nhỏ, `released_seams`), `source_cuts`.

Đầu ra `work/unfold.json` (cấu trúc đầy đủ: `docs/CONTRACT.md` mục 6; tra cứu qua `project.py show <ten> <ID…|pairs|islands|folds>`, không đọc thẳng file):
- `islands[]`: `id` (`I1` lớn nhất), `faces`, `area_mm2`, `bbox`, `outline`, `triangles` (không đọc).
- `edges[]`: `kind` = `fold` (nối trong 2D) | `seam` (cắt, có cặp) | `boundary` (cắt, không cặp); `fold` = mountain|valley|flat; `visible`; `angle_deg`; `cut_reason` = tree|overlap|page_size|force_cut|non_manifold|uv_seam|material.
- `pairs[]`: `id` (`P001`, không tái dùng), `edge`, `fold`, `sides[]` (hai phía), `flap` (đúng một: `island`, `hidden`, `flipped`, `overlaps`).
- `stats`: `islands`, `seam_pairs`, `folds`, `max_edge_error_mm`, `cut_length_mm`, `overlap_cuts`, `strategy`.

Overrides trong `state.json` (chỉ đổi qua `project.py`): `edges` (`force_cut`/`force_join`), `flaps` (`flip_side`, `hidden`, khoá theo edge ID), `islands` (khoá vị trí theo tập mặt).

Thay đổi người dùng:
- `project.py seam <ten> cut|join|auto <edge_id>` (nhận cả pair ID). `join` bị từ chối với `JOIN_OVERLAP` (details: cạnh, các cặp mặt chồng), `JOIN_CYCLE`, `JOIN_TOO_LARGE`, `JOIN_INVALID`; khi lỗi thì state nguyên vẹn.
- `project.py flap <ten> flip|hide|show <pair_id>`.
- Lỗi khác: `NO_UV` (không có dữ liệu UV/vật liệu cho `--seams uv|material`: dùng `--seams auto`), `NOT_PREPARED` (chạy `/prep`), `FACE_TOO_LARGE` (details `max_height_mm`: giảm `--height`), `MESH_CHANGED` (cần `--reset`).
- Cảnh báo hay gặp: `FLAP_OVERLAP`, `FLAP_AUTO_HIDDEN` (mép ngắn ≤ 10 mm không còn chỗ cho tai dán ở cả hai phía: unfold tự ẩn, `flap.auto_hidden: true`; dán mép kề mép, hoặc `/edit-flap <ten> show <pair>` nếu vẫn muốn tai dán), `LOCK_STALE`.

Sau `seam`/`flap`, nếu đã có `layout.json` thì pack và preview tự chạy lại. Xem kết quả ở `work/unfold_preview.png` (150 dpi, có ID cạnh/cặp/mảnh).
