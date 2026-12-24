# Đóng góp cho UNFOLD

Cảm ơn bạn quan tâm. Tài liệu này dành cho người muốn sửa code, thêm tính năng hoặc báo lỗi.

## Báo lỗi

Mở issue kèm:

- lệnh đã chạy và nguyên object JSON ở stdout (hoặc `error.code`, `error.message`);
- kết quả `project.py status <ten>`;
- file 3D gây lỗi nếu bạn có quyền chia sẻ nó, hoặc mô tả (định dạng, số mặt, nguồn);
- ảnh `work/page_NN.png` hoặc `work/unfold_preview.png` nếu lỗi nằm ở bản in.

## Môi trường phát triển

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests -q
```

Toàn bộ test phải qua trước khi gửi thay đổi (mất vài phút). Test dùng `UNFOLD_PROJECTS_DIR` trỏ tới thư mục tạm nên không đụng `projects/`.

## Hợp đồng trước, code sau

[`docs/CONTRACT.md`](docs/CONTRACT.md) là nguồn chân lý cho giao tiếp giữa các script: cờ CLI, tên file, trường JSON, mã lỗi, quy ước toạ độ. Khi thay đổi bất cứ thứ gì trong số đó:

1. Sửa `CONTRACT.md` trước.
2. Sửa code theo.
3. Thêm hoặc sửa test.
4. Cập nhật tài liệu cho Claude nếu hành vi người dùng thấy bị đổi: `CLAUDE.md`, `.claude/commands/`, `.claude/agents/`, `.claude/skills/`, `.claude/rules/`.
5. Cập nhật `README.md` và `docs/` nếu cần.

Đừng để code và hợp đồng lệch nhau trong im lặng.

## Quy ước code

- Python 3.10+, `pathlib`, UTF-8 mọi nơi.
- Code, tên biến, khoá JSON bằng tiếng Anh; chuỗi `message` cho người dùng bằng tiếng Việt.
- Mỗi script: `main(argv: list[str] | None = None) -> int` cho CLI và một `run(...)` thuần ném `common.UnfoldError(code, message, details)`. Dùng `common.cli` để gói giao thức stdout.
- Stdout: đúng **một** object JSON, ngắn, không đổ danh sách đỉnh/mặt. Log ra stderr.
- Ghi JSON qua `common.write_json` (nguyên tử, indent 2, `ensure_ascii=False`).
- Lệnh lỗi để `state.json` nguyên từng byte: chỉ ghi state sau khi mọi bước thành công.
- Tất định: không dùng ngẫu nhiên không seed, không phụ thuộc thứ tự của `set`/`dict` khi sinh kết quả. Chạy lại phải ra đúng từng byte.
- Không phá các bất biến trong [`.claude/rules/geometry-invariants.md`](.claude/rules/geometry-invariants.md). Có test cho từng bất biến trong `tests/test_invariants.py`.
- `project.py` import các script khác bên trong hàm (lazy), để `status`/`show` chạy nhanh.

## Test

| File | Kiểm tra |
|---|---|
| `tests/test_invariants.py` | Bất biến hình học, giao thức stdout, state, override, xếp trang, xuất bản in |
| `tests/test_labels.py` | Mọi cặp và mảnh đều có nhãn trên bản in |
| `tests/test_flap_room.py` | Tai dán tự thu nhỏ, vát, tự ẩn |
| `tests/test_up_axis.py` | Cảnh báo trục lên `UP_AXIS_SUSPECT` |
| `tests/test_guard.py` | Hook chặn ghi vào `input/` |

Lưới mẫu ở `tests/fixtures/` (cube, tetrahedron, house, l_shape) được sinh bởi `scripts/sample_meshes.py`. Lỗi tìm thấy trên mô hình thật nên được tái hiện bằng một lưới tổng hợp nhỏ trong test, không commit mô hình gốc.

## Thêm lệnh slash hoặc agent

- Lệnh: thêm `.claude/commands/<ten>.md` với frontmatter `description`, `argument-hint`, `allowed-tools` (chỉ đúng script cần). Giữ khung mở đầu chung của các lệnh khác: không tự tính số, không sửa `state.json`/`work/`, thiếu tham số thì hỏi, `ok: false` thì báo và dừng. Tránh trùng tên lệnh có sẵn của Claude Code (vì thế mới có `/export-pattern` và `/model-status`).
- Agent: thêm `.claude/agents/<ten>.md` với `name`, `description`, `tools` tối thiểu, `model`. Agent chỉ đọc thì đừng cho `Write`.
- Script mới cần chạy không hỏi quyền: thêm vào `permissions.allow` trong `.claude/settings.json`, cả dạng macOS/Linux lẫn Windows.

## Mô hình 3D trong repo

- `projects/*/work/` và `projects/*/output/` bị `.gitignore` bỏ qua (sinh lại được), trừ `projects/demo_l_shape/` được giữ đầy đủ làm ví dụ.
- Chỉ commit file 3D bạn có quyền phân phối (tự làm, CC0 hoặc giấy phép cho phép), và ghi rõ nguồn và giấy phép. Không commit mô hình trích từ game hay sản phẩm thương mại.

## Commit và pull request

- Một thay đổi logic một commit, thông điệp nói rõ vấn đề và cách sửa.
- Mô tả PR: vấn đề, cách giải, test đã thêm, tác động tới hợp đồng (nếu có).
