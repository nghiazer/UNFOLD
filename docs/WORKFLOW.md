# Quy trình làm việc

Tài liệu tra cứu cho từng lệnh của UNFOLD: làm gì, sinh ra gì, đọc kết quả thế nào, lỗi thường gặp xử lý ra sao. Định dạng file và trường JSON chính xác nằm ở [CONTRACT.md](CONTRACT.md).

## Mục lục

1. [Khái niệm cơ bản](#1-khái-niệm-cơ-bản)
2. [Các lệnh](#2-các-lệnh)
3. [Tinh chỉnh: chiến lược thường dùng](#3-tinh-chỉnh-chiến-lược-thường-dùng)
4. [Điều gì được giữ, điều gì bị xoá](#4-điều-gì-được-giữ-điều-gì-bị-xoá)
5. [Mã lỗi và cảnh báo thường gặp](#5-mã-lỗi-và-cảnh-báo-thường-gặp)
6. [Tra cứu nhanh bằng `project.py show`](#6-tra-cứu-nhanh-bằng-projectpy-show)
7. [Nói chuyện với Claude](#7-nói-chuyện-với-claude)

## 1. Khái niệm cơ bản

| Thuật ngữ | ID | Nghĩa |
|---|---|---|
| Cạnh (edge) | `E001` | Cạnh của lưới tam giác đã chuẩn hoá. Chỉ có trong preview, không in ra |
| Mảnh (island) | `I1` | Một phần liền của mẫu, cắt ra thành một miếng giấy. `I1` là mảnh lớn nhất |
| Cặp mép dán (pair) | `P001` | Một cạnh bị cắt, xuất hiện ở hai nơi trên mẫu; dán hai mép cùng ID với nhau |
| Tai dán (flap) | theo cặp | Dải giấy hình thang bôi keo. Mỗi cặp có đúng một tai, ở một trong hai phía |
| Gập lồi (mountain) | | Nếp nhô về phía người nhìn mặt in. Nét chấm gạch, đỏ trong preview |
| Gập lõm (valley) | | Nếp lõm xuống. Nét đứt đều, xanh dương trong preview |
| Phẳng (flat) | | Góc gập nhỏ hơn `--fold-threshold`: không vẽ |

Phân loại cạnh trong `unfold.json`:

- `fold`: hai mặt nằm liền nhau trên giấy, là đường gập;
- `seam`: bị cắt, có cặp `P…` và tai dán;
- `boundary`: cạnh biên của lưới hở, chỉ có một mặt, không có cặp, không có tai.

Lý do một cạnh bị cắt (`cut_reason`): `tree` (cắt tự nhiên khi trải), `overlap` (nối sẽ chồng mặt hoặc tai dán không còn chỗ), `page_size` (nối sẽ vượt khổ giấy), `force_cut` (bạn yêu cầu), `non_manifold` (cạnh có 3 mặt trở lên).

ID cặp được cấp một lần cho mỗi cạnh và không bao giờ dùng lại, nên `P007` vẫn là `P007` sau nhiều lần chỉnh sửa.

## 2. Các lệnh

Mọi lệnh có dạng `/lệnh <ten> …`. Thiếu tham số bắt buộc, Claude sẽ hỏi lại chứ không đoán.

### `/new-model <ten> <duong_dan_3d>`

Tạo `projects/<ten>/`, chép file 3D (và `.mtl`, texture đi kèm nếu là OBJ) vào `input/`, đặt chỉ đọc, tạo `state.json` với thiết lập mặc định.

- `PROJECT_EXISTS`: tên đã có. Chọn tên khác hoặc làm tiếp project cũ; không có gì bị xoá.
- `UNSUPPORTED_FORMAT`: chỉ nhận `.obj`, `.stl`, `.glb`, `.gltf`, `.ply`, `.off`.

### `/prep <ten> [--up z|y] [--weld-epsilon E] [--decimate N] [--blender PATH]`

Agent `mesh-inspector` chạy `mesh_prep.py`: đọc file, hàn đỉnh trùng, bỏ mặt suy biến và trùng lặp, tách T-junction, thống nhất pháp tuyến hướng ra ngoài, xoay về Z-up. Sinh `work/normalized.obj`, `work/mesh_report.json`, `work/preview_3d.png` (4 góc nhìn) và `work/uv_source.json` nếu file gốc có UV.

Đọc báo cáo:

| Trường | Ý nghĩa |
|---|---|
| `watertight` | Lưới kín. Không kín vẫn trải được; cạnh biên không có tai |
| `non_manifold_edges` | Cạnh dùng chung bởi 3+ mặt; vẫn trải được nhưng nên sửa lưới |
| `bodies` | Số khối rời |
| `complexity.level` | `easy` ≤ 40 nhóm mặt phẳng, `medium` ≤ 200, `hard` ≤ 600, `too_many` |
| `needs_decimation` | Nên giảm mặt trước khi trải |

Cờ:

- `--up y`: file OBJ/STL dùng trục Y lên. `--up z` với glTF: bỏ qua phép xoay Y→Z mặc định. Cảnh báo `UP_AXIS_SUSPECT` cho biết mô hình có vẻ đang nằm và in sẵn lệnh cần gõ; script không bao giờ tự xoay.
- `--decimate N`: giảm còn khoảng N mặt qua Blender. Không có Blender: `BLENDER_NOT_FOUND`.
- `--weld-epsilon`: ngưỡng hàn đỉnh, tương đối theo đường chéo hộp bao (mặc định `1e-5`).

`/prep` chỉ chạy khi bạn gọi. Nếu chạy lại với cờ khác sau khi đã chỉnh sửa, lưới đổi và `/unfold` sẽ báo `MESH_CHANGED` (xem mục 4).

### `/unfold <ten> [--height MM] [--flap-width MM] [--fold-threshold DEG] [--reset]`

Trải phẳng lưới thành các mảnh 2D tính bằng mm, chọn đường cắt, đặt tai dán, xác định gập lồi/lõm. Sinh `work/unfold.json` và `work/unfold_preview.png`.

| Cờ | Mặc định | Ý nghĩa |
|---|---|---|
| `--height` | 150 | Chiều cao mô hình theo trục Z, mm. Quyết định tỷ lệ |
| `--flap-width` | 5 | Chiều rộng tai dán, mm |
| `--fold-threshold` | 3 | Góc gập (độ) dưới ngưỡng này coi là phẳng, không vẽ |
| `--reset` | | Xoá mọi chỉnh sửa tay, giữ thiết lập |

Cờ được lưu vào `state.json`. Chạy lại `/unfold` không có `--reset` thì **giữ** các chỉnh sửa.

Đọc kết quả: `islands` (số mảnh), `seam_pairs` (số cặp dán), `folds` (số gập lồi/lõm/phẳng), `max_edge_error_mm` (phải xấp xỉ 0), `overlap_cuts` (số cạnh phải cắt vì chồng lấn), cảnh báo.

### `/edit-seam <ten> <cut|join|auto> <edge_id>`

- `cut`: buộc cắt cạnh này (tách hai mặt, sinh cặp dán mới).
- `join`: buộc nối (hai mặt liền trên giấy, bớt một cặp dán).
- `auto`: gỡ yêu cầu, trả về lựa chọn tự động.

Nhận cả ID cạnh `E012` lẫn ID cặp `P003`. Chỉ các mảnh liên quan được tính lại; mảnh khác giữ nguyên toạ độ. `auto` khôi phục đúng kết quả trước đó.

Bị từ chối (project giữ nguyên):

| Mã | Nghĩa |
|---|---|
| `JOIN_OVERLAP` | Nối sẽ làm các mặt chồng lên nhau trên giấy |
| `JOIN_CYCLE` | Nối khép một vòng không thể nằm phẳng |
| `JOIN_TOO_LARGE` | Mảnh nối xong không vừa khổ giấy |
| `JOIN_INVALID` | Cạnh biên hoặc non-manifold, không nối được |

### `/edit-flap <ten> <flip|hide|show> <pair_id>`

- `flip`: chuyển tai dán sang phía bên kia của cặp.
- `hide`: bỏ tai dán (dán mép kề mép, hoặc tự xử lý).
- `show`: hiện lại tai đã ẩn.

Tai dán được tự động đặt sao cho không đè lên mặt hay tai khác: thử phía kia, thu nhỏ (tới 2 mm), vát lệch hai cạnh bên (tới 1 mm). Trên mép ngắn (≤ 10 mm) không còn chỗ ở cả hai phía, tai bị **tự ẩn** với cảnh báo `FLAP_AUTO_HIDDEN`; `show` sẽ hiện lại nhưng thường đè lên (`FLAP_OVERLAP`).

### `/pack <ten> [--paper A4|Letter] [--margin MM]`

Xếp mảnh lên trang theo hình dạng thật (mảnh nhỏ có thể nằm trong chỗ lõm của mảnh lớn), ít trang nhất rồi gọn nhất. Sinh `work/layout.json` và `work/page_NN.png`.

- Lề mặc định 10 mm. Dải 12 mm ở chân trang dành cho thước 50 mm, nhãn trang và (trang 1) chú giải; mảnh tự động không bao giờ nằm ở đó.
- Khoảng cách tối thiểu giữa hai mảnh: `padding_mm` (mặc định 4 mm).
- Đổi khổ giấy hoặc lề có thể làm `/unfold` chạy lại; chỉnh sửa vẫn giữ.
- `fill_ratio` của từng trang cho biết trang đầy tới đâu.

### `/edit-layout <ten> <island_id> [--page N] [--rotate DEG] [--move X Y] [--unlock]`

Khoá một mảnh: đặt lên trang N, xoay tuyệt đối DEG độ, dời góc dưới trái tới (X, Y) mm trên tờ giấy (gốc ở góc dưới trái trang). `--unlock` trả mảnh về xếp tự động. Các mảnh khác được xếp lại xung quanh.

Mảnh đã khoá luôn được tôn trọng, kể cả khi gây cảnh báo `OUT_OF_MARGIN`, `ISLAND_OVERLAP` hay `ON_FURNITURE`; Claude sẽ báo rõ. Khoá gắn với tập mặt của mảnh: nếu chỉnh đường cắt làm mảnh đổi hình, khoá thành `LOCK_STALE` (vẫn lưu nhưng bỏ qua).

### `/qa <ten>`

Agent `print-qa` làm hai việc:

1. `project.py qa`: kiểm tra máy trên các file JSON, độc lập với số liệu mà script tự báo: diện tích và chiều tam giác, độ dài cạnh so với lưới × tỷ lệ, chồng lấn trong mảnh, tai dán đè, tràn trang, mảnh chồng nhau, góc hẹp (< 10°), cạnh ngắn (< 3 mm), tai dán quá nhỏ, cặp thiếu nhãn.
2. Xem từng `work/page_NN.png` để bắt lỗi bằng mắt, rồi xác nhận lại bằng số liệu.

Kết quả: danh sách `mức độ | trang | ID | vấn đề | lệnh sửa`, dòng cuối `PASS` hoặc `CHƯA ĐẠT`. Claude chỉ áp dụng lệnh sửa khi bạn đồng ý.

### `/export-pattern <ten>`

Xuất `output/pattern.pdf`, `output/pattern.svg`, `output/pattern_pNN.svg`, rồi agent `assembly-guide` viết `output/assembly_guide.md`. Preview và bản in dùng chung một mã vẽ nên không thể lệch nhau. Layout cũ hơn dữ liệu trải phẳng: `LAYOUT_STALE`, chạy `/pack` lại.

### `/model-status <ten>`

Giai đoạn đã đạt (`new`, `prepared`, `unfolded`, `packed`, `exported`), số trang/mảnh/cặp, số chỉnh sửa, cảnh báo còn lại, file đã cũ, và `next_step`: lệnh nên chạy tiếp. Dùng bất cứ lúc nào khi quay lại project.

## 3. Tinh chỉnh: chiến lược thường dùng

| Tình huống | Cách làm |
|---|---|
| Quá nhiều mảnh nhỏ | Nhờ Claude dùng agent `unfolder-optimizer` ("giảm số mảnh cho project X"): thử nối từng cạnh, giữ thay đổi tốt, hoàn tác thay đổi xấu, tối đa 15 bước |
| Đường cắt chạy ngang mặt dễ thấy (mặt, ngực…) | `/edit-seam <ten> join <E…>` ở chỗ đó, rồi `cut` một cạnh khuất hơn (lưng, đáy) |
| Tai dán đè lên mặt | `/edit-flap <ten> flip <P…>`; vẫn đè thì đổi đường cắt bằng `/edit-seam` |
| Tai dán quá nhỏ, khó dán | Tăng `--height` hoặc `--flap-width` ở `/unfold`; hoặc nối mép đó nếu được |
| Cặp thiếu nhãn `PAIR_UNLABELED` | Tăng `--height`, hoặc `/edit-seam … join` cho mép quá ngắn |
| Mảnh không vừa trang (`FACE_TOO_LARGE`) | Giảm `--height` theo `max_height_mm` trong thông báo; nếu thông báo nhắc trục, chạy `/prep <ten> --up y` hoặc `--up z` |
| Muốn nhiều mảnh trên ít trang hơn | Thử `--margin` nhỏ hơn, hoặc khổ Letter; khoá mảnh bằng `/edit-layout` |
| Muốn làm lại từ đầu | `/unfold <ten> --reset` (xem mục 4) |

Mẹo: mỗi lần một thay đổi, xem kết quả, rồi mới làm thay đổi tiếp. Mọi thay đổi đều đảo ngược được (`auto`, `flip` lần nữa, `show`, `--unlock`).

## 4. Điều gì được giữ, điều gì bị xoá

`state.json` lưu **ý định** của bạn; `work/` và `output/` là sản phẩm sinh lại được.

| Nằm trong `state.json` | Ý nghĩa |
|---|---|
| `settings` | Chiều cao, rộng tai dán, ngưỡng gập, khổ giấy, lề, khoảng cách mảnh |
| `overrides.edges` | Cạnh buộc cắt (`force_cut`) hoặc buộc nối (`force_join`) |
| `overrides.flaps` | Tai dán đã lật/ẩn/hiện, theo ID cạnh |
| `overrides.islands` | Mảnh đã khoá trang, góc xoay, vị trí |
| `pair_registry` | Bảng cạnh → ID cặp, để ID `P…` ổn định |

- Lệnh lỗi **không** đổi `state.json` (giữ nguyên từng byte).
- `--reset` xoá `overrides` và `pair_registry` (ID `P…` được cấp lại), giữ `settings`. Claude phải nói rõ những gì sẽ mất và chờ bạn đồng ý trước khi tự thêm `--reset`.
- `MESH_CHANGED`: lưới đã đổi (chạy lại `/prep` với cờ khác) trong khi đang có chỉnh sửa. Chỉnh sửa gắn với cạnh của lưới cũ nên không áp được; cần `/unfold <ten> --reset`.
- Không bao giờ sửa tay `state.json` hay file trong `work/`. Xoá `work/` an toàn: chạy lại các bước để sinh lại.

## 5. Mã lỗi và cảnh báo thường gặp

Lỗi (`"ok": false`) dừng lệnh và không đổi gì. Cảnh báo cho phép tiếp tục nhưng nên xem.

| Mã | Ở đâu | Xử lý |
|---|---|---|
| `PROJECT_NOT_FOUND` | mọi lệnh | Kiểm tra tên, hoặc `/new-model` |
| `NOT_PREPARED` | unfold, qa | `/prep <ten>` |
| `NOT_UNFOLDED` | pack, qa | `/unfold <ten>` |
| `LAYOUT_STALE` | export | `/pack <ten>` |
| `MESH_CHANGED` | unfold, export | `/unfold <ten> --reset` (mất chỉnh sửa) |
| `FACE_TOO_LARGE` | unfold | Giảm `--height`, hoặc sửa trục ở `/prep` |
| `FLAT_MODEL` | unfold | Mô hình không có chiều cao theo Z; thử `/prep <ten> --up y` |
| `BLENDER_NOT_FOUND` | prep `--decimate` | Cài Blender hoặc `--blender PATH`, hoặc giảm mặt bên ngoài |
| `JOIN_*` | edit-seam | Xem bảng ở `/edit-seam`; chọn cạnh khác |
| `ID_NOT_FOUND`, `UNKNOWN_ID` | show, edit-* | ID không tồn tại; xem lại preview |
| `UP_AXIS_SUSPECT` (cảnh báo) | prep | Gõ đúng lệnh trong thông báo nếu mô hình đang nằm |
| `OPEN_MESH`, `NON_MANIFOLD` (cảnh báo) | prep | Vẫn làm tiếp được; sửa lưới nếu muốn kín |
| `FLAP_OVERLAP` (cảnh báo) | unfold | `/edit-flap … flip`, hoặc đổi đường cắt |
| `FLAP_AUTO_HIDDEN` (cảnh báo) | unfold | Dán mép kề mép, hoặc `/edit-flap … show` |
| `SLIT` (cảnh báo) | unfold | Cạnh cắt nằm trong một mảnh; tai bị ẩn |
| `LOCK_STALE` (cảnh báo) | pack | Mảnh đã đổi hình; khoá lại bằng `/edit-layout` |
| `OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `ON_FURNITURE` (cảnh báo) | pack | Do mảnh khoá; dời hoặc `--unlock` |
| `LABEL_OMITTED` (cảnh báo) | preview, export | Nhãn quá nhỏ để in; tăng `--height` |
| `PAIR_UNLABELED`, `ISLAND_UNLABELED` (lỗi QA) | qa | Tăng `--height` hoặc nối mép ngắn |

Danh sách đầy đủ: [CONTRACT.md](CONTRACT.md), mục 5 đến 9.

## 6. Tra cứu nhanh bằng `project.py show`

Lệnh chỉ đọc, trả về bản ghi gọn, không toạ độ. Claude dùng nó thay vì tự đọc file JSON; bạn cũng có thể gọi trực tiếp:

```bash
.venv/bin/python scripts/project.py show <ten> E012        # một cạnh: loại, gập, góc, độ dài, cặp, lý do cắt
.venv/bin/python scripts/project.py show <ten> P003 I2     # nhiều ID một lần
.venv/bin/python scripts/project.py show <ten> pairs       # mọi cặp mép
.venv/bin/python scripts/project.py show <ten> islands     # mọi mảnh: diện tích, kích thước, láng giềng, vị trí trên trang
.venv/bin/python scripts/project.py show <ten> folds       # chỉ các đường gập nhìn thấy
```

Danh sách cắt ở 200 mục; thêm `--all`, hoặc `--offset N --limit N`. Tổng quan: `project.py status <ten>`.

## 7. Nói chuyện với Claude

Không bắt buộc gõ lệnh slash. Có thể nói:

- "Tạo project mới tên robot từ file ~/Downloads/robot.glb rồi chuẩn hoá luôn."
- "Trải phẳng lại với chiều cao 200 mm."
- "Mảnh I4 nhỏ quá, nối nó vào mảnh bên cạnh được không?"
- "Tai dán P012 đè lên mặt, sửa giúp."
- "Đặt I2 sang trang 3."
- "Kiểm tra lần cuối rồi xuất PDF."

Claude chuyển thành lệnh tương ứng, nêu ID cụ thể và lệnh đã chạy. Claude không tự tính toạ độ hay độ dài: nếu bạn nói "dời I3 sang phải một chút", Claude sẽ hỏi lại con số (mm) hoặc tra vị trí hiện tại rồi đề xuất.
