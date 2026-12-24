# Kiến trúc UNFOLD

Tài liệu này giải thích workspace được ghép từ những phần nào, dữ liệu đi qua đâu và vì sao lại thiết kế như vậy. Hợp đồng chính xác (cờ, trường JSON, mã lỗi) nằm ở [CONTRACT.md](CONTRACT.md); khi hai tài liệu lệch nhau, CONTRACT.md đúng.

## 1. Hai tầng

```mermaid
flowchart TB
    U["Người dùng<br/>(tiếng Việt, lệnh slash)"] --> CC

    subgraph CC["Tầng Claude Code (.claude/)"]
        direction LR
        CMD["commands/<br/>/new-model … /export-pattern"]
        AG["agents/<br/>mesh-inspector · unfolder-optimizer<br/>print-qa · assembly-guide"]
        SK["skills/<br/>mesh-prep · unfold-engine<br/>pack-export · uv-texture-roadmap"]
        RU["rules/ + CLAUDE.md<br/>quy tắc cứng"]
        HK["hooks/guard_input.py<br/>settings.json"]
    end

    CC -- "gọi .venv/bin/python scripts/…<br/>đọc JSON stdout" --> PY

    subgraph PY["Tầng Python (scripts/)"]
        direction LR
        MP[mesh_prep.py] --> UF[unfold.py] --> PK[pack_layout.py] --> RP[render_preview.py] --> EX[export_print.py]
        PR["project.py<br/>new · seam · flap · island<br/>status · qa · show"]
        CM[common.py]
    end

    PY --> FS[("projects/&lt;ten&gt;/<br/>input · state.json · work · output")]
```

**Tầng Python** làm toàn bộ hình học và là nơi duy nhất sinh ra con số. Script chạy headless, không cần Claude, kết quả tất định.

**Tầng Claude Code** hiểu yêu cầu của người dùng, chọn script và tham số, đọc kết quả JSON, giải thích bằng tiếng Việt, và giao việc dài cho agent chuyên trách.

Ranh giới giữa hai tầng là quy tắc cứng trong `CLAUDE.md`: **Claude không tự tính, ước lượng hay bịa bất cứ toạ độ, độ dài, góc gập hay vị trí tai dán nào.** Một mô hình ngôn ngữ tính nhẩm hình học sẽ sai một cách khó phát hiện; một script có test thì không. Con số Claude nói ra phải truy được về stdout của script hoặc `project.py show`.

## 2. Luồng dữ liệu

```mermaid
flowchart LR
    IN["input/model.*<br/>(chỉ đọc)"] --> MP[mesh_prep]
    MP --> NO["work/normalized.obj<br/>work/mesh_report.json<br/>work/preview_3d.png<br/>work/uv_source.json"]
    NO --> UF[unfold]
    ST["state.json<br/>settings + overrides"] --> UF
    UF --> UJ["work/unfold.json<br/>work/unfold_cache.json"]
    UJ --> PK[pack_layout]
    ST --> PK
    PK --> LJ[work/layout.json]
    UJ --> RP[render_preview]
    LJ --> RP
    RP --> PNG["work/unfold_preview.png<br/>work/page_NN.png<br/>work/labels.json"]
    UJ --> EX[export_print]
    LJ --> EX
    EX --> OUT["output/pattern.pdf<br/>output/pattern.svg<br/>output/pattern_pNN.svg"]
    UJ -. "project.py show" .-> AGD[assembly-guide agent]
    AGD --> GUIDE[output/assembly_guide.md]
```

Mỗi file trong `work/` mang hash của file nó dựa vào (`mesh_hash`, `unfold_hash`, `layout_hash`). Bước sau phát hiện bước trước đã cũ và từ chối chạy (`MESH_CHANGED`, `LAYOUT_STALE`, `NOT_UNFOLDED`) thay vì xuất ra một bản in lệch. `project.py status` liệt kê các file đã cũ và lệnh cần chạy tiếp.

## 3. Ý định và sản phẩm

| Loại | Nơi lưu | Ai ghi | Sinh lại được? |
|---|---|---|---|
| File gốc | `input/` | `project.py new`, rồi `chmod a-w` | không, và không ai được sửa |
| Ý định người dùng | `state.json` | chỉ `project.py`, `unfold.py`, `pack_layout.py` | không, đây là nguồn chân lý |
| Sản phẩm trung gian | `work/` | các script | có, xoá thoải mái |
| Bản in | `output/` | `export_print.py`, agent `assembly-guide` | có |

`state.json` chỉ chứa thiết lập (`settings`) và chỉnh sửa tay (`overrides`: cạnh buộc cắt/nối, tai dán lật/ẩn, mảnh khoá vị trí), cùng `pair_registry` giữ ID cặp ổn định. Mọi thứ khác được tính lại từ lưới và `state.json`.

Một số cam kết đi kèm:

- **Lệnh lỗi không đổi state.** `project.py seam/flap/island` dựng state mới trong bộ nhớ, chạy unfold/pack với nó, chỉ ghi khi thành công. Thất bại thì `state.json` giống hệt từng byte.
- **Ghi nguyên tử.** Mọi JSON ghi ra file tạm cùng thư mục rồi `os.replace`.
- **Override neo vào cạnh, không vào ID cặp.** Tai dán khoá theo ID cạnh, nên một mép biến mất rồi xuất hiện lại vẫn giữ lựa chọn cũ. Khoá mảnh neo vào tập mặt và góc của một cạnh mốc, nên sống sót qua thay đổi chiều cao hay khổ giấy.

## 4. Tầng Python

### Giao thức chung

- Mỗi script in **đúng một** object JSON ra stdout: `ok`, `summary`, `warnings` (tối đa 20, đủ trong file), `files`. Khi lỗi: `ok: false`, `error.code`, `error.message` (tiếng Việt), `error.details`, exit code 1. Log đi stderr.
- Mỗi script có `main(argv)` cho CLI và một hàm `run(...)` thuần, ném `common.UnfoldError(code, message, details)`. `project.py` gọi `run` của các script khác trực tiếp.
- Chạy được từ bất kỳ thư mục nào (gốc repo tính từ `__file__`). `UNFOLD_PROJECTS_DIR` đổi thư mục projects (test dùng).

### `mesh_prep.py`: chuẩn hoá lưới

1. Đọc OBJ bằng parser riêng (n-gon lõm cắt bằng ear clipping); STL, glTF/GLB, PLY, OFF qua trimesh. glTF được làm phẳng scene theo transform của node, transform gương được đảo chiều mặt, rồi xoay Y-up sang Z-up.
2. Hàn đỉnh theo epsilon tương đối với đường chéo hộp bao, bỏ mặt suy biến và trùng lặp, tách T-junction.
3. Thống nhất chiều mặt trên từng mảng; mỗi vỏ kín quay pháp tuyến ra ngoài (vỏ lồng bên trong vỏ khác giữ làm khoang rỗng); mảng hở được đoán hợp lý nhất.
4. Tuỳ chọn giảm mặt qua Blender chạy nền, rồi làm sạch lại.
5. Đánh giá độ phức tạp theo số nhóm mặt đồng phẳng (tam giác liền kề lệch nhau dưới 0,5°).

Lưới ra giữ đơn vị gốc; chỉ khi chọn `--height` ở bước unfold mới có mm.

### `unfold.py`: trải phẳng

1. Mỗi tam giác được trải phẳng từ chính hình dạng 3D của nó. Sau đó nó chỉ bị xoay và tịnh tiến, tối đa O(log n) lần (luôn di chuyển mảnh nhỏ hơn), nên độ dài và diện tích đúng tới sai số làm tròn.
2. Mảnh lớn dần theo kiểu Kruskal trên đồ thị đối ngẫu (mặt là đỉnh, cạnh chung là cạnh). Một lần ghép bị từ chối khi làm mặt chồng lên nhau, khi mảnh kèm tai dán không còn vừa trang, hoặc khi nó khép lại một cạnh `force_cut`.
3. Lời giải tự động chỉ phụ thuộc lưới và thiết lập: thử nhiều thứ tự cạnh tất định (cạnh đồng phẳng luôn trước), cải thiện thứ tự hứa hẹn nhất bằng simulated annealing có seed cố định, giữ lời giải có điểm thấp nhất: `số mảnh + 0,25 × số tai dán vẫn đè`, sau đó là tổng chiều dài cắt ngắn nhất. Một mẫu thêm vài mảnh mà tai dán cắt được tốt hơn một dải xoắn dài với tai dán chồng chéo. Kết quả được cache ở `work/unfold_cache.json`.
4. Override cạnh chỉ dựng lại các mảnh bị ảnh hưởng; mảnh khác giữ nguyên toạ độ. Gỡ override (`auto`) cho lại đúng kết quả cũ.
5. Tai dán được đặt như thể không có override tai dán, rồi mới áp lật/ẩn. Thứ tự thử khi tai đè: đổi phía, thu nhỏ tới 2 mm, vát lệch từng cạnh bên quanh vật cản (cao tới 1 mm, đỉnh luôn ≥ 30 % đáy). Không còn cách: mép ≤ 10 mm thì tự ẩn (`FLAP_AUTO_HIDDEN`), mép dài hơn thì giữ kích thước nhỏ nhất và báo `FLAP_OVERLAP`.
6. Dấu gập: với mặt có pháp tuyến ngoài n1, điểm p trên cạnh chung và trọng tâm mặt kề c2, `dot(c2 − p, n1) < 0` là gập lồi, `> 0` là gập lõm; góc dưới ngưỡng là phẳng, không vẽ.

### `pack_layout.py`: xếp trang

- Hình chiếm chỗ của một mảnh = các tam giác + tai dán đang hiện. Mảnh được lồng theo hình thật: `padding_mm` là khoảng cách nhỏ nhất giữa hai đa giác, hộp bao được phép chồng nhau.
- Mỗi trang là một lưới ô vuông (0,5 mm khi đủ ngân sách tính toán, thô hơn với mô hình lớn). Lưới ô được làm bảo thủ, nên một vị trí trống trên lưới cũng trống thật về hình học. Toàn bộ vị trí trống của một mảnh trên một trang tính bằng một phép tương quan FFT.
- Góc xoay thử: 0/90/180/270, bốn góc của hình chữ nhật bao nhỏ nhất, bốn góc thẳng hàng cạnh dài nhất của bao lồi với trục trang; tìm mịn hơn nếu không góc nào vừa.
- First-fit tham lam qua các trang, vài thứ tự và luật đặt trong một ngân sách tất định; chọn ít trang nhất, rồi gọn nhất. Vị trí cuối cùng được kiểm lại bằng hình học chính xác (shapely). Chạy lại cho đúng từng byte.

### `render_preview.py` và `export_print.py`: vẽ và xuất

- Hình vẽ một trang được tính **một lần** (`page_primitives`) và dùng chung cho PNG preview, PDF và SVG, nên preview không thể khác bản in.
- Kiểu nét theo `common.LINE_STYLES`: cắt liền 0,35 mm; gập lồi chấm gạch 0,25 mm; gập lõm đứt đều 0,25 mm; tai dán mảnh 0,15 mm. Nét đứt là dash pattern thật (`stroke-dasharray`, toán tử `d` của PDF), không phải nhiều đoạn ngắn.
- Nhãn cặp `P…` được đặt theo thứ tự ưu tiên: trong mặt cạnh mép; trên tai dán; đường dẫn tới chỗ trống của cùng mảnh; chữ vắt qua đường gập; cuối cùng là cỡ 0,92 mm. Nhãn không bao giờ nằm trên phần giấy bỏ đi. Mép ngắn và trang đông được xử lý trước; mọi nhãn đặt ở cỡ nhỏ nhất trước rồi mới phóng to nơi còn chỗ. Kết quả ghi ra `work/labels.json` để `qa` kiểm.
- PDF qua reportlab, nhúng font DejaVu Sans (đủ dấu tiếng Việt); thước 50 mm chính xác; SVG đúng khổ (`width="210mm"`, `viewBox="0 0 210 297"`).

### `project.py`: điểm vào cho chỉnh sửa và tra cứu

| Lệnh con | Vai trò |
|---|---|
| `new` | Tạo project, chép và khoá file gốc |
| `seam`, `flap`, `island` | Đổi ý định: dựng state mới, chạy lại unfold/pack/preview, ghi state khi thành công |
| `status` | Giai đoạn, số liệu tổng, file cũ, `next_step` |
| `qa` | Kiểm tra độc lập trên JSON: diện tích và chiều tam giác, độ dài cạnh so với lưới × tỷ lệ, chồng lấn, tai dán, tràn trang, góc hẹp, cạnh ngắn, nhãn thiếu. Trả `pass` và `issues[]` kèm `suggestion` là lệnh slash |
| `show` | Tra một hay nhiều ID, không toạ độ, để Claude khỏi phải đọc file JSON lớn |

`qa` cố ý không tin số liệu mà các script khác tự báo: nó tính lại từ `normalized.obj` và các file JSON.

## 5. Tầng Claude Code

### `CLAUDE.md` và `rules/`

`CLAUDE.md` được Claude Code nạp mỗi phiên: vai trò, quy tắc cứng, quy ước toạ độ, cách gọi Python, quy trình. Ba file trong `.claude/rules/`:

- `geometry-invariants.md`: tám bất biến mọi kết quả phải thoả (diện tích, độ dài, không lật gương, không chồng lấn, dấu gập, đúng một tai mỗi cặp, tai không đè, cạnh biên không có tai);
- `print-standards.md`: khổ giấy, lề, kiểu nét, thước, giấy gợi ý;
- `token-efficiency.md`: đọc tóm tắt trước, không in danh sách đỉnh/mặt, tra bằng `project.py show`.

### Lệnh slash (`commands/`)

Mỗi file là một lệnh: mô tả, gợi ý tham số, danh sách công cụ được phép (chỉ đúng các script cần) và các bước. Lệnh nào cũng mở đầu bằng cùng một khung: không tự tính số, không sửa `state.json`/`work/`, thiếu tham số thì hỏi, `ok: false` thì báo mã lỗi và dừng.

### Agent (`agents/`)

| Agent | Model | Dùng bởi | Quyền | Việc |
|---|---|---|---|---|
| `mesh-inspector` | sonnet | `/prep` | Bash, Read | Chạy `mesh_prep`, đánh giá lưới, kết luận phù hợp / khó / cần giảm mặt |
| `unfolder-optimizer` | opus | theo yêu cầu | Bash, Read | Giảm số mảnh: thử nối từng cạnh, giữ hay hoàn tác, tối đa 15 thay đổi |
| `print-qa` | sonnet | `/qa` | Bash, Read | Chạy `qa`, xem từng trang PNG, trả danh sách sửa theo ID kèm lệnh; không đổi state |
| `assembly-guide` | sonnet | `/export-pattern` | Bash, Read, Write | Dựng đồ thị mảnh từ `show islands`, viết `assembly_guide.md`; chỉ được ghi file đó |

Giao việc cho agent giữ phiên chính gọn (agent đọc PNG, chạy nhiều lệnh tra cứu) và cho phép chọn model hợp với độ khó.

### Skill (`skills/`)

Kiến thức nền nạp khi cần: `mesh-prep`, `unfold-engine`, `pack-export` mô tả script, trường JSON và mã lỗi của từng giai đoạn. `uv-texture-roadmap` là thiết kế giai đoạn 2 (in texture), **chưa có code**.

### Bảo vệ file gốc: ba lớp

1. Hệ thống file: `project.py new` đặt `chmod a-w` cho file trong `input/`.
2. Quyền Claude Code: `settings.json` có `deny: Edit(/projects/*/input/**)`.
3. Hook `PreToolUse` (`hooks/guard_input.py`): chặn Bash/Edit/Write nhắm vào `input/` (xoá, chuyển, ghi đè, `chmod`…). Đây là lớp chống tai nạn, không phải sandbox: nó tách lệnh shell đơn giản và có thể bị qua mặt bởi lệnh cố tình. Hook chỉ dùng thư viện chuẩn, chạy được bằng `python3` hệ thống trước khi có `.venv`.

`settings.json` cũng cho phép sẵn các lệnh `.venv/bin/python scripts/<script>.py …` và `pytest` (cả dạng Windows), nên quy trình chạy không bị hỏi quyền liên tục.

## 6. Nguyên tắc thiết kế

- **Số liệu chỉ từ script.** Claude điều phối và giải thích, không tính.
- **Tất định.** Cùng lưới, cùng thiết lập, cùng override: cùng kết quả từng byte. Annealing dùng seed cố định; cache sai hay mất thì tính lại, không bao giờ đổi kết quả.
- **Chỉnh sửa cục bộ và đảo ngược được.** Một thay đổi chỉ chạm vào mảnh liên quan; gỡ nó khôi phục đúng bản cũ.
- **Không ép.** Thay đổi không hợp lệ hình học bị từ chối có mã lỗi (`JOIN_OVERLAP`…), không bao giờ cho ra mẫu sai.
- **Preview là bản in.** Cùng một mã vẽ cho PNG, PDF và SVG.
- **Kiểm tra độc lập.** `qa` không tin số mà script khác tự báo.
- **Hợp đồng trước.** Mọi thay đổi giao diện giữa các script sửa `CONTRACT.md` trước, rồi code và test theo.

## 7. Quy ước toạ độ

- 3D: hệ tay phải, trục lên **+Z**. Mặt trước CCW nhìn từ ngoài.
- 2D: mm, mặt trước vẫn CCW (diện tích có dấu dương), không bao giờ lật gương. Mặt in là mặt ngoài của mô hình.
- Trang: gốc ở góc dưới trái, x sang phải, y lên. SVG chỉ lật y lúc vẽ.
- Chỉ số mặt và đỉnh bắt đầu từ 0. ID: `E001` (cạnh, theo cặp đỉnh sắp xếp), `P001` (cặp, cấp một lần, không dùng lại), `I1` (mảnh, theo diện tích giảm dần).

## 8. Hướng mở rộng

- **In texture (giai đoạn 2)**: dữ liệu đã có (`work/uv_source.json`, toạ độ tam giác 2D trong `unfold.json`, phép đặt trong `layout.json`). Thuật toán dự kiến: biến đổi affine từng tam giác từ ảnh texture sang trang, bleed 0,5-1 mm, chèn làm lớp nền dưới đường nét. Xem [`.claude/skills/uv-texture-roadmap/SKILL.md`](../.claude/skills/uv-texture-roadmap/SKILL.md).
- Thêm khổ giấy: `common.PAPER_SIZES`, rồi hợp đồng và test.
