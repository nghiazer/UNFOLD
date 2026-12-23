---
name: mesh-prep
description: Chuẩn hoá lưới 3D (hàn đỉnh, bỏ mặt suy biến, thống nhất pháp tuyến, trục Z-up) bằng scripts/mesh_prep.py và đọc mesh_report.json. Dùng khi tạo project mới, khi /prep, hoặc khi lưới có lỗi.
---

# mesh-prep

Lệnh: `.venv/bin/python scripts/mesh_prep.py <ten> [--weld-epsilon 1e-5] [--up z|y] [--decimate N] [--blender PATH]`

- Đầu vào: `projects/<ten>/input/<file>` (OBJ, STL, glTF/GLB). Đầu ra: `work/normalized.obj` (chỉ `v`/`f`, đã hàn, pháp tuyến hướng ra ngoài, đơn vị gốc, Z-up), `work/mesh_report.json`, `work/preview_3d.png` (4 góc nhìn), và `work/uv_source.json` nếu file gốc có UV/vật liệu.
- `--weld-epsilon` tương đối theo đường chéo bbox. `--up y` cho OBJ/STL Y-up; glTF tự xoay.
- `--decimate N` cần Blender; thiếu thì lỗi `BLENDER_NOT_FOUND`. Không cần trong các trường hợp khác.
- Đơn vị gốc chưa biết cho tới khi chọn `--height` ở `/unfold`, nên báo cáo này không có mm.

Đọc kết quả: `summary` ở stdout trước. Trường chính trong `mesh_report.json`: `watertight`, `winding_consistent`, `boundary_edges`, `non_manifold_edges`, `bodies`, `fixes`, `complexity.level` (`easy` ≤40 nhóm mặt phẳng, `medium` ≤200, `hard` ≤600, `too_many`), `complexity.needs_decimation`.

Xử lý:
- Lỗ hở hoặc non-manifold: vẫn trải được (cạnh biên không có tai dán), nhưng báo người dùng ID cạnh; sửa lưới ở phần mềm 3D rồi `/new-model` lại với tên khác.
- `needs_decimation: true`: đề xuất `--decimate N` hoặc giảm mặt bên ngoài.
- Nếu lưới thay đổi sau khi đã có overrides, `unfold.py` báo `MESH_CHANGED`; cần `--reset` (mất overrides, giữ settings).

Không sửa `normalized.obj` bằng tay. Không đọc nguyên danh sách đỉnh/mặt.
