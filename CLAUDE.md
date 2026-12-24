# UNFOLD: mô hình 3D thành mẫu giấy papercraft (thay Pepakura Designer)

Không có giao diện web. Mọi thứ chạy qua Claude Code và các script Python headless trong `scripts/`.
Hợp đồng chi tiết (script, cờ, file, trường JSON, mã lỗi): `docs/CONTRACT.md`. Đọc file đó khi cần, không import bằng `@`.

## QUY TẮC CỨNG: không tự tính số

Claude **không bao giờ** tự tính nhẩm hay tự bịa toạ độ 2D, độ dài cạnh, góc gập, vị trí tai dán (flap).
Mọi con số phải đến từ script trong `scripts/`, rồi đối chiếu với JSON báo cáo (stdout, `work/*.json`) và ảnh PNG preview.
Tra một ID (cạnh, cặp, mảnh): `project.py show <ten> <ID…|pairs|islands|folds>`; không tự đọc hay phân tích `work/*.json` (xem `.claude/rules/token-efficiency.md`).
Nếu cần một con số chưa có, chạy script hoặc truy vấn JSON (xem `.claude/rules/token-efficiency.md`); không ước lượng.
Cũng cấm: sửa tay `state.json` hoặc bất cứ file nào trong `work/`; sửa `projects/*/input/` (chỉ đọc, đã `chmod a-w`).
Mọi thay đổi ý định của người dùng đi qua lệnh `/edit-*` (tức `scripts/project.py`).

## Kiến trúc

| Thư mục | Vai trò |
|---|---|
| `scripts/` | Python: `common.py`, `mesh_prep.py`, `unfold.py`, `pack_layout.py`, `render_preview.py`, `export_print.py`, `project.py`, `sample_meshes.py` |
| `projects/<ten>/input/` | file 3D gốc, chỉ đọc |
| `projects/<ten>/state.json` | ý định người dùng: `settings` và `overrides`; chỉ script được ghi |
| `projects/<ten>/work/` | sản phẩm trung gian (`normalized.obj`, `mesh_report.json`, `unfold.json`, `layout.json`, PNG); sinh lại được |
| `projects/<ten>/output/` | `pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`, `assembly_guide.md` |
| `.claude/commands/` | lệnh slash |
| `.claude/agents/` | `mesh-inspector`, `unfolder-optimizer`, `print-qa`, `assembly-guide` |
| `.claude/skills/` | `mesh-prep`, `unfold-engine`, `pack-export`, `uv-texture-roadmap` (chỉ thiết kế, chưa cài đặt) |
| `.claude/rules/` | quy tắc hình học, chuẩn in, tiết kiệm token |
| `tests/` | pytest; `tests/fixtures/` mesh mẫu |

## Quy ước toạ độ

- 3D: hệ tay phải, trục lên là **+Z**. glTF/GLB (Y-up) được xoay sang Z-up trong `mesh_prep`; OBJ/STL coi là Z-up trừ khi `--up y`.
- Mọi toạ độ và độ dài 2D từ `unfold.py` trở đi tính bằng **mm**.
- Mặt trước CCW (nhìn từ ngoài) cả ở 3D lẫn 2D; không bao giờ lật gương. Mặt in là mặt **ngoài** của mô hình.
- Toạ độ trang: gốc ở góc dưới trái, x sang phải, y lên. SVG chỉ lật y lúc vẽ.
- ID: `E001` cạnh lưới, `P001` cặp mép dán, `I1` mảnh (island). Chỉ số mặt/đỉnh bắt đầu từ 0.

## Cách gọi Python

Luôn chạy từ thư mục gốc repo:
- macOS/Linux: `.venv/bin/python scripts/<script>.py <ten> ...`
- Windows: `.venv/Scripts/python.exe scripts/<script>.py <ten> ...`

Mỗi script in đúng một object JSON ra stdout (`ok`, `summary`, `warnings`, `files`). Khi `"ok": false` thì có `error.code` và `error.message` (tiếng Việt); dừng, báo lại người dùng, không tự vá. Lệnh lỗi để `state.json` nguyên vẹn.

## Chạy test

`.venv/bin/python -m pytest tests -q` (Windows: `.venv/Scripts/python.exe -m pytest tests -q`). Biến `UNFOLD_PROJECTS_DIR` đổi thư mục projects khi test.

## Quy trình từ input/ đến output/

1. `/new-model <ten> <duong_dan_3d>`: tạo project, sao chép file vào `input/`.
2. `/prep <ten>`: chuẩn hoá lưới, báo độ phức tạp (agent `mesh-inspector`).
3. `/unfold <ten> [--height 150] [--flap-width 5] [--fold-threshold 3] [--seams auto|uv|material] [--reset]`: trải phẳng, xem `work/unfold_preview.png`. `--seams uv` cắt theo đường nối UV và ranh giới vật liệu (cần file gốc có UV; mảnh gọn hơn khi UV được chia gọn), mặc định `auto`.
4. Tinh chỉnh (lặp lại tuỳ ý, mỗi lần một thay đổi):
   - `/edit-seam <ten> <cut|join|auto> <edge_id>`
   - `/edit-flap <ten> <flip|hide|show> <pair_id>`
   - `/edit-layout <ten> <island_id> [--page N] [--rotate DEG] [--move X Y]`
5. `/pack <ten> [--paper A4|Letter] [--margin 10]`: xếp mảnh lên trang, xem `work/page_NN.png`.
6. `/qa <ten>`: kiểm tra trước khi in (agent `print-qa`); sửa theo từng lệnh đề xuất rồi QA lại.
7. `/export-pattern <ten>`: xuất PDF/SVG, rồi agent `assembly-guide` viết `output/assembly_guide.md`.
8. `/model-status <ten>` bất cứ lúc nào: tóm tắt, cảnh báo, bước tiếp theo.

`/export-pattern` và `/model-status` cố ý đặt tên khác vì `/export` và `/status` là lệnh có sẵn của Claude Code.

## Ghi nhớ khi làm việc

- Đọc JSON tóm tắt ở stdout trước; chỉ mở PNG khi QA hoặc người dùng yêu cầu.
- Thiếu tham số lệnh thì hỏi lại, không đoán.
- Thuật ngữ: tai dán (flap), gập lồi (mountain), gập lõm (valley).
- Người dùng là thợ làm papercraft nói tiếng Việt: trả lời tiếng Việt, ngắn, nêu ID cụ thể (`E012`, `P003`, `I2`) và lệnh cần gõ.
- Quy tắc chi tiết: `.claude/rules/geometry-invariants.md`, `print-standards.md`, `token-efficiency.md`.
