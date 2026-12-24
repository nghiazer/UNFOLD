---
name: uv-texture-roadmap
description: Tài liệu thiết kế giai đoạn 2 (CHƯA CÓ CODE) cho việc in hoạ tiết/texture lên mẫu giấy bằng biến đổi affine từng tam giác từ UV. Cắt theo đường nối UV đã có (/unfold --seams uv). Đọc khi người dùng hỏi về texture, màu sắc, UV.
---

# uv-texture-roadmap (chỉ thiết kế, chưa cài đặt)

**Trạng thái: in texture chưa được cài đặt.** Hiện tại không có script nào tô texture; mẫu in chỉ có đường nét. Không hứa hẹn tính năng này với người dùng và không tự viết số liệu texture. Đây là giao diện mở để làm sau.

**Đã có:** cắt mẫu theo đường nối UV và ranh giới vật liệu: `/unfold <ten> --seams uv` (hoặc `material`), xem skill `unfold-engine` và hợp đồng mục 6a. Mảnh giấy khi đó trùng với các mảnh UV (chart) của hoạ sĩ, nên khi in texture sau này mỗi mảnh sẽ là một vùng texture liền.

## Đầu vào đã có

- `work/uv_source.json` (chỉ có nếu file gốc có UV; `mesh_report.json` có `has_uv`, `has_material`; chỉ số mặt trùng `normalized.obj`): `{"version", "mesh_hash", "source_file", "materials": [{"name", "image" (đường dẫn tương đối project hoặc null), "base_color" ([r,g,b,a] hoặc null)}], "faces": [{"face", "material", "uv": [[u,v],[u,v],[u,v]]}]}`. `uv` theo thứ tự đỉnh của mặt đã chuẩn hoá; mặt không có UV bị bỏ qua. Sau `--decimate` UV bị bỏ với cảnh báo `UV_DROPPED`.
- `work/unfold.json`: `islands[].triangles[]` với `face`, `vertices`, `points` (mm, CCW) cho mỗi tam giác 2D.
- `work/layout.json`: `placements[]` (`rotation`, `tx`, `ty`) để đưa điểm của mảnh lên trang: `page_point = R(rotation)·island_point + (tx, ty)`.

## Thuật toán dự kiến

1. Với mỗi tam giác (`face` khớp UV): tam giác nguồn trong ảnh (pixel từ UV × kích thước ảnh, lật v nếu cần) và tam giác đích trong trang (mm × dpi/25.4).
2. Tính ma trận affine 2×3 từ 3 cặp điểm (`cv2.getAffineTransform`), warp vùng bao tam giác (`cv2.warpAffine`), che bằng mặt nạ tam giác (`cv2.fillConvexPoly`), ghép vào canvas trang. Có thể thay OpenCV bằng Pillow (`Image.transform` với `AFFINE`) để bớt phụ thuộc.
3. Mở rộng (bleed) khoảng 0.5-1 mm ra ngoài mỗi tam giác để tránh khe trắng khi cắt.
4. Xuất lớp ảnh nền cho từng trang (PNG ở 300 dpi) và chèn dưới lớp đường nét trong `pattern.pdf`/`pattern.svg`; đường nét giữ nguyên.

## Ràng buộc

- Mặt in là mặt ngoài; không lật gương (xem `.claude/rules/geometry-invariants.md`).
- Mọi số liệu hình học tiếp tục lấy từ `unfold.json`/`layout.json`, không tính lại.
- Mô hình không có UV: giữ nguyên hành vi hiện tại (chỉ đường nét), hoặc tô màu vật liệu đơn sắc.
- Thêm thư viện (Pillow, OpenCV) chỉ khi giai đoạn 2 được duyệt; cập nhật `requirements.txt` và hợp đồng trước.
