# Bắt đầu với UNFOLD

Tài liệu này đưa bạn từ lúc tải repo về đến khi có bản in PDF đầu tiên.

## 1. Cần chuẩn bị

| Thành phần | Bắt buộc | Ghi chú |
|---|---|---|
| Python 3.10 trở lên | có | Hook bảo vệ chỉ cần `python3` hệ thống (3.9 cũng chạy) |
| [Claude Code](https://claude.com/claude-code) | có, nếu muốn điều khiển bằng lệnh slash | CLI, app desktop hoặc extension VS Code/JetBrains đều dùng được |
| Blender | không | Chỉ dùng cho `/prep <ten> --decimate N` (giảm mặt tự động) |
| Máy in và giấy 160-250 gsm | để làm mô hình | Xem phần "In và lắp ráp" bên dưới |

Thư viện Python (`requirements.txt`): trimesh, numpy, scipy, shapely, networkx, reportlab, matplotlib, pillow, pytest, pypdf.

## 2. Cài đặt

### macOS / Linux

```bash
git clone https://github.com/nghiazer/UNFOLD.git
cd UNFOLD
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
git clone https://github.com/nghiazer/UNFOLD.git
cd UNFOLD
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Thư mục môi trường ảo phải tên đúng là `.venv` ở gốc repo: các lệnh slash, quyền trong `.claude/settings.json` và `CLAUDE.md` đều gọi `.venv/bin/python` (Windows: `.venv/Scripts/python.exe`).

### Kiểm tra cài đặt

```bash
.venv/bin/python -m pytest tests -q
```

Bộ test kiểm tra các bất biến hình học (độ dài cạnh, diện tích, không lật gương, không chồng lấn), nhãn trên bản in, tai dán và hook bảo vệ. Mất vài phút.

## 3. Mở workspace trong Claude Code

```bash
cd UNFOLD
claude
```

Khi mở trong thư mục repo, Claude Code tự đọc:

- `CLAUDE.md`: vai trò, quy tắc cứng, quy trình;
- `.claude/settings.json`: cho phép chạy các script trong `scripts/` mà không hỏi lại, cấm sửa `projects/*/input/`, bật hook `guard_input.py`;
- `.claude/commands/`, `.claude/agents/`, `.claude/skills/`: lệnh slash, agent và skill của UNFOLD.

Gõ `/` để thấy các lệnh `/new-model`, `/prep`, `/unfold`, `/pack`, `/qa`, `/export-pattern`, `/model-status`, `/edit-seam`, `/edit-flap`, `/edit-layout`.

## 4. Xem ví dụ có sẵn

Repo kèm một project hoàn chỉnh, `demo_l_shape` (khối chữ L, 20 mặt). Hỏi Claude:

```
/model-status demo_l_shape
```

Claude sẽ báo project đã xuất xong, sẵn sàng in. Các file đáng xem:

- `projects/demo_l_shape/work/unfold_preview.png`: mọi mảnh chưa xếp trang, có ID cạnh (`E…`), cặp (`P…`), mảnh (`I…`);
- `projects/demo_l_shape/work/page_01.png` … `page_03.png`: preview từng trang;
- `projects/demo_l_shape/output/pattern.pdf`: bản in;
- `projects/demo_l_shape/output/assembly_guide.md`: hướng dẫn lắp ráp.

## 5. Project đầu tiên của bạn, từng bước

Ví dụ dưới đây dùng lưới mẫu `tests/fixtures/house.obj` (ngôi nhà mái dốc, 16 mặt). Thay bằng file của bạn khi đã quen.

### Bước 1: tạo project

```
/new-model nha tests/fixtures/house.obj
```

File được chép vào `projects/nha/input/` và khoá chỉ đọc. Tên project chỉ gồm chữ, số, `_`, `-` (tối đa 64 ký tự). Với OBJ, file `.mtl` và texture đi kèm cũng được chép theo.

### Bước 2: chuẩn hoá lưới

```
/prep nha
```

Agent `mesh-inspector` chạy `mesh_prep.py` và báo: số đỉnh/mặt, lưới có kín không (`watertight`), mức độ phức tạp (`easy` ≤ 40 nhóm mặt phẳng, `medium` ≤ 200, `hard` ≤ 600, `too_many`), lỗi đã sửa. Ngôi nhà mẫu ra mức `easy`.

Nếu mô hình nằm ngang sau khi chuẩn hoá, script cảnh báo `UP_AXIS_SUSPECT` kèm đúng lệnh cần gõ, ví dụ `/prep nha --up y`.

### Bước 3: trải phẳng

```
/unfold nha --height 120
```

`--height` là chiều cao mô hình thật theo trục Z, đơn vị mm. Các tham số khác: `--flap-width` (rộng tai dán, mặc định 5 mm), `--fold-threshold` (góc dưới ngưỡng này coi là phẳng, không vẽ, mặc định 3°). Tham số được lưu vào `state.json`, lần sau không cần gõ lại.

Claude báo số mảnh, số cặp mép dán, số đường gập lồi/lõm và sai số độ dài cạnh lớn nhất (phải xấp xỉ 0). Với ngôi nhà cao 120 mm: 3 mảnh, 11 cặp dán.

### Bước 4: tinh chỉnh (tuỳ chọn)

Mở `work/unfold_preview.png` để xem. Muốn đổi chỗ cắt hay tai dán thì dùng ID trong ảnh:

```
/edit-seam nha join P001      # nối hai mảnh dọc mép của cặp P001
/edit-seam nha auto P001      # trả cạnh đó về lựa chọn tự động
/edit-flap nha flip P003      # chuyển tai dán của P003 sang mảnh bên kia
```

Hoặc nói thường: "nối mép P001 lại", "tai dán P003 đè lên mặt, lật sang bên kia đi". Claude sẽ chuyển thành lệnh tương ứng. Lệnh nào không làm được (ví dụ nối gây chồng mặt) sẽ bị từ chối với mã lỗi và project giữ nguyên.

### Bước 5: xếp trang

```
/pack nha
```

Mặc định A4, lề 10 mm. Dùng `--paper Letter` hoặc `--margin 8` nếu cần. Xem `work/page_01.png`… Muốn dời một mảnh: `/edit-layout nha I3 --page 2`.

### Bước 6: kiểm tra

```
/qa nha
```

Agent `print-qa` chạy kiểm tra máy (`project.py qa`) rồi xem từng trang PNG. Kết quả là danh sách lỗi theo ID kèm lệnh sửa, ví dụ `error | trang 2 | P007 | tai dán đè lên mặt | /edit-flap nha flip P007`. Claude không tự sửa nếu bạn chưa đồng ý. Sửa xong thì `/qa` lại đến khi đạt.

### Bước 7: xuất bản in

```
/export-pattern nha
```

Kết quả ở `projects/nha/output/`:

| File | Nội dung |
|---|---|
| `pattern.pdf` | Tất cả các trang, đúng kích thước thật |
| `pattern_p01.svg` … | Mỗi trang một file SVG, đúng khổ giấy |
| `pattern.svg` | Mọi trang xếp dọc trong một file |
| `assembly_guide.md` | Thứ tự gập, thứ tự dán, mép dán cuối, gợi ý giấy và keo |

## 6. In và lắp ráp

- In ở **100%** (Actual size). Tắt "Fit to page" / "Scale to fit".
- Đo **thước 50 mm** ở chân mỗi trang. Lệch nghĩa là máy in đã co giãn: chỉnh lại rồi in lại.
- Giấy 160-200 gsm cho mô hình nhỏ, 200-250 gsm cho mô hình lớn hoặc có mặt phẳng rộng.
- Ký hiệu trên bản in:

| Nét | Ý nghĩa |
|---|---|
| Liền, đậm | Đường cắt |
| Chấm gạch | Gập lồi (mountain): nếp nhô về phía bạn khi nhìn mặt in |
| Đứt đều | Gập lõm (valley): nếp lõm xuống |
| Mảnh, nhạt, có nền | Tai dán: cắt theo ba cạnh tự do, gập theo cạnh gốc |
| `P001` | ID cặp mép dán: dán hai mép cùng ID với nhau |
| `I1` | ID mảnh |

- Rạch nhẹ đường gập (bút cạn mực, mặt sau dao) trước khi gập.
- Làm theo `assembly_guide.md`: gập thử từng mảnh, rồi dán theo thứ tự đã đánh số, mép cuối cùng được chọn để dễ với tay.

## 7. Dùng mô hình của bạn

- Định dạng: `.obj`, `.stl`, `.glb`, `.gltf`, `.ply`, `.off`.
- Mô hình low-poly cho kết quả đẹp nhất. Mô hình nhiều mặt cong sẽ ra rất nhiều mảnh nhỏ; khi `/prep` báo `needs_decimation`, giảm mặt bằng `/prep <ten> --decimate N` (cần Blender, thêm `--blender ĐƯỜNG_DẪN` nếu Blender không nằm trong PATH) hoặc giảm trong phần mềm 3D rồi tạo project mới.
- Lưới hở vẫn trải được: cạnh biên không có tai dán.
- Trục lên: glTF/GLB coi là Y-up và được xoay; OBJ/STL coi là Z-up. Sai thì dùng `--up y` hoặc `--up z` ở `/prep`.

Bước tiếp theo: đọc [WORKFLOW.md](WORKFLOW.md) để biết từng lệnh chi tiết và cách xử lý lỗi.
