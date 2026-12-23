# Bất biến hình học

Áp dụng cho mọi kết quả trải phẳng. Script phải đảm bảo, Claude phải kiểm lại bằng `project.py qa` và `project.py show`, không bằng mắt hay tính nhẩm.

1. **Diện tích giữ nguyên**: diện tích mỗi tam giác 2D bằng tam giác 3D × `scale²`; so `stats.area_2d_mm2` với `stats.area_3d_mm2`.
2. **Độ dài cạnh giữ nguyên**: `stats.max_edge_error_mm` phải xấp xỉ 0. Hai phía của một cặp mép (`pairs[].sides`) phải cùng độ dài.
3. **Không lật gương**: diện tích có dấu của mọi tam giác 2D dương (CCW). Mặt in là mặt ngoài.
4. **Không chồng lấn trong một mảnh**: các mặt của cùng một island không được giao nhau diện tích dương. Nối (`join`) gây chồng lấn bị từ chối với `JOIN_OVERLAP`; không ép.
5. **Dấu gập lồi/gập lõm đúng công thức hợp đồng**: với mặt có pháp tuyến ngoài n1, điểm p trên cạnh chung, trọng tâm mặt kề c2: `dot(c2 - p, n1) < 0` là gập lồi (mountain), `> 0` là gập lõm (valley); `angle_deg < fold_threshold_deg` là flat (không vẽ). Không tự suy ra dấu từ hình ảnh.
6. **Mỗi cặp mép đúng một tai dán**: mỗi `pairs[]` có đúng một đối tượng `flap` (có thể `hidden`), nằm ở một phía; không có hai tai dán cho cùng một cặp.
7. **Tai dán không đè lên mặt hay tai dán khác**: nếu vẫn đè, `flap.overlaps` khác rỗng và có cảnh báo `FLAP_OVERLAP`; xử lý bằng `/edit-flap`.
8. **Cạnh biên** (`kind: boundary`) không có cặp, không có tai dán.
