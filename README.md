# UNFOLD

**Biến mô hình 3D thành mẫu giấy papercraft, điều khiển bằng lời nói qua Claude Code.**

UNFOLD là một workspace cho [Claude Code](https://claude.com/claude-code) thay thế cho Pepakura Designer. Không có giao diện đồ hoạ: bạn gõ lệnh slash (`/unfold`, `/edit-seam`, `/qa`…) hoặc nói bằng tiếng Việt, Claude gọi các script Python headless để trải phẳng, xếp trang, kiểm tra và xuất bản in PDF/SVG kèm hướng dẫn lắp ráp.

> *English summary: UNFOLD is a Claude Code workspace that turns a 3D mesh (OBJ, STL, glTF/GLB, PLY, OFF) into a printable papercraft pattern. Deterministic headless Python scripts do all the geometry; Claude orchestrates them through slash commands and subagents, and is forbidden from inventing any number itself. User-facing text is in Vietnamese.*

| Trải phẳng (`work/unfold_preview.png`) | Trang in A4 (`work/page_01.png`) |
|---|---|
| ![Unfold preview của khối chữ L](projects/demo_l_shape/work/unfold_preview.png) | ![Trang 1 của bản in khối chữ L](projects/demo_l_shape/work/page_01.png) |

*Ví dụ có sẵn trong repo: [`projects/demo_l_shape/`](projects/demo_l_shape/), khối chữ L 20 mặt, cao 150 mm, 3 mảnh, 13 cặp dán, 3 trang A4. Bản in: [`pattern.pdf`](projects/demo_l_shape/output/pattern.pdf), hướng dẫn: [`assembly_guide.md`](projects/demo_l_shape/output/assembly_guide.md).*

## Tính năng

- **Đọc nhiều định dạng**: OBJ (kể cả n-gon lõm), STL, glTF/GLB (tự xoay Y-up sang Z-up), PLY, OFF. Hàn đỉnh, bỏ mặt suy biến, sửa pháp tuyến lật, tách T-junction, đánh giá độ phức tạp.
- **Trải phẳng tự động**: chia mảnh (island) sao cho không mặt nào chồng lên nhau, mảnh vừa khổ giấy, ít mảnh và tai dán cắt được. Độ dài cạnh và diện tích giữ đúng tới sai số làm tròn.
- **Đường gập lồi/lõm đúng chuẩn**: gập lồi (mountain) nét chấm gạch, gập lõm (valley) nét đứt đều, vẫn phân biệt được khi in đen trắng.
- **Tai dán thông minh**: mỗi cặp mép đúng một tai, tự đổi phía, thu nhỏ, vát lệch để tránh đè lên mặt khác; mép quá ngắn thì tự ẩn và báo.
- **Chỉnh tay cục bộ**: cắt/nối từng cạnh, lật/ẩn tai dán, khoá trang/xoay/dời mảnh. Mỗi thay đổi chỉ ảnh hưởng mảnh liên quan, gỡ ra thì kết quả trở về y hệt.
- **Xếp trang theo hình thật**: mảnh nhỏ lồng vào chỗ lõm của mảnh lớn, ít trang nhất, kết quả tất định (chạy lại ra đúng từng byte).
- **Bản in sẵn sàng**: PDF và SVG đúng kích thước thật, thước 50 mm để kiểm tra tỷ lệ in, chú giải, ID cặp `P001` ở cả hai phía mép dán, ID mảnh `I1`.
- **Kiểm tra trước khi in**: `/qa` kiểm lại hình học độc lập với số liệu script tự báo, kèm agent xem từng trang PNG và đề xuất lệnh sửa cụ thể.
- **Hướng dẫn lắp ráp**: agent viết `assembly_guide.md` với thứ tự gập, thứ tự dán và mép dán cuối dễ với tay.

## Bắt đầu nhanh

Yêu cầu: Python 3.10 trở lên, [Claude Code](https://claude.com/claude-code). Blender chỉ cần nếu muốn giảm mặt tự động (`--decimate`).

```bash
git clone https://github.com/nghiazer/UNFOLD.git
cd UNFOLD
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip install -r requirements.txt
.venv/bin/python -m pytest tests -q            # tuỳ chọn: kiểm tra cài đặt
claude                                         # mở Claude Code trong thư mục repo
```

Trong Claude Code:

```
/new-model con_meo ~/Downloads/cat.obj
/prep con_meo
/unfold con_meo --height 150
/pack con_meo
/qa con_meo
/export-pattern con_meo
```

Kết quả nằm ở `projects/con_meo/output/`. In ở **100%** (Actual size), tắt "Fit to page", rồi đo thước 50 mm trên giấy.

Hướng dẫn cài đặt đầy đủ và một ví dụ từng bước: [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md).

## Quy trình

```mermaid
flowchart LR
    A["/new-model"] --> B["/prep"]
    B --> C["/unfold"]
    C --> D{"Tinh chỉnh?"}
    D -- "/edit-seam<br/>/edit-flap" --> C
    D -- không --> E["/pack"]
    E --> F["/qa"]
    F -- "chưa đạt:<br/>/edit-*" --> E
    F -- đạt --> G["/export-pattern"]
```

| Lệnh | Việc làm | Sản phẩm chính |
|---|---|---|
| `/new-model <ten> <file>` | Tạo project, chép file 3D vào `input/` (khoá chỉ đọc) | `state.json` |
| `/prep <ten>` | Chuẩn hoá lưới, đánh giá độ phức tạp | `work/normalized.obj`, `mesh_report.json`, `preview_3d.png` |
| `/unfold <ten> [--height MM]` | Trải phẳng thành mảnh 2D (mm), tai dán, đường gập | `work/unfold.json`, `unfold_preview.png` |
| `/edit-seam`, `/edit-flap` | Cắt/nối cạnh, lật/ẩn/hiện tai dán | cập nhật `state.json` |
| `/pack <ten> [--paper A4\|Letter]` | Xếp mảnh lên trang | `work/layout.json`, `page_NN.png` |
| `/edit-layout <ten> <I…>` | Khoá trang, xoay, dời một mảnh | cập nhật `state.json` |
| `/qa <ten>` | Kiểm tra bản in, đề xuất lệnh sửa | danh sách lỗi theo ID |
| `/export-pattern <ten>` | Xuất bản in và hướng dẫn lắp ráp | `output/pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`, `assembly_guide.md` |
| `/model-status <ten>` | Tóm tắt tình trạng và bước tiếp theo | |

Chi tiết từng lệnh, cách đọc kết quả và xử lý lỗi thường gặp: [docs/WORKFLOW.md](docs/WORKFLOW.md).

## Cách hoạt động, tóm tắt

UNFOLD tách làm hai tầng:

- **Tầng Python (`scripts/`)** làm toàn bộ hình học. Mỗi script đọc file, ghi file, in đúng một object JSON ra stdout. Kết quả tất định: cùng lưới và cùng thiết lập luôn ra cùng mẫu.
- **Tầng Claude Code (`.claude/`)** điều phối: lệnh slash, agent chuyên trách (`mesh-inspector`, `unfolder-optimizer`, `print-qa`, `assembly-guide`), skill, quy tắc và hook bảo vệ.

Quy tắc cứng: **Claude không bao giờ tự tính hay tự bịa con số** (toạ độ, độ dài, góc gập, vị trí tai dán). Mọi số đến từ script và được kiểm lại bằng `project.py qa`. Ý định của người dùng chỉ thay đổi qua lệnh, lưu trong `state.json`; mọi thứ trong `work/` và `output/` sinh lại được.

Kiến trúc chi tiết, luồng dữ liệu và thuật toán: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Cấu trúc thư mục

```
UNFOLD/
├── CLAUDE.md               chỉ dẫn cho Claude Code (đọc tự động mỗi phiên)
├── docs/
│   ├── GETTING_STARTED.md  cài đặt và ví dụ đầu tiên
│   ├── WORKFLOW.md         từng lệnh, đọc kết quả, xử lý lỗi
│   ├── ARCHITECTURE.md     kiến trúc, luồng dữ liệu, thuật toán
│   └── CONTRACT.md         hợp đồng giao tiếp giữa các script (nguồn chân lý)
├── scripts/                Python headless: mesh_prep, unfold, pack_layout, render_preview, export_print, project
├── .claude/
│   ├── commands/           lệnh slash /new-model … /model-status
│   ├── agents/             mesh-inspector, unfolder-optimizer, print-qa, assembly-guide
│   ├── skills/             mesh-prep, unfold-engine, pack-export, uv-texture-roadmap
│   ├── rules/              bất biến hình học, chuẩn in, tiết kiệm token
│   ├── hooks/              guard_input.py: chặn ghi nhầm vào input/
│   └── settings.json       quyền chạy script, hook
├── projects/<ten>/         input/ (chỉ đọc), state.json, work/, output/
├── tests/                  pytest và lưới mẫu
└── requirements.txt
```

## Dùng không cần Claude Code

Các script chạy độc lập được, hữu ích cho tự động hoá hoặc CI:

```bash
.venv/bin/python scripts/project.py new demo tests/fixtures/house.obj
.venv/bin/python scripts/mesh_prep.py demo
.venv/bin/python scripts/unfold.py demo --height 120
.venv/bin/python scripts/pack_layout.py demo --paper A4
.venv/bin/python scripts/render_preview.py demo
.venv/bin/python scripts/project.py qa demo
.venv/bin/python scripts/export_print.py demo
```

Đổi thư mục chứa project bằng biến môi trường `UNFOLD_PROJECTS_DIR`.

## Giới hạn hiện tại

- Bản in chỉ có đường nét, chưa in hoạ tiết/texture. Thiết kế cho giai đoạn 2 nằm ở [`.claude/skills/uv-texture-roadmap/`](.claude/skills/uv-texture-roadmap/SKILL.md), chưa có code.
- Lưới quá nhiều mặt (mức `too_many`) nên giảm mặt trước: `--decimate N` cần Blender, hoặc tự giảm trong phần mềm 3D.
- Lời nhắn của script và câu trả lời của Claude bằng tiếng Việt.

## Đóng góp

Xem [CONTRIBUTING.md](CONTRIBUTING.md).
