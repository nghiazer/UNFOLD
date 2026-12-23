# Tiết kiệm token

- Đọc JSON tóm tắt ở stdout của script trước. Chỉ đọc thêm file JSON khi tóm tắt chưa đủ.
- Mở PNG (`work/unfold_preview.png`, `work/page_NN.png`, `work/preview_3d.png`) chỉ khi QA hoặc người dùng yêu cầu.
- Không bao giờ in nguyên danh sách đỉnh, mặt, tam giác (`normalized.obj`, `islands[].triangles`, `outline`). Chỉ truy vấn đúng ID cần.
- Tra cứu bằng `project.py show` (chỉ đọc, bản ghi gọn, không toạ độ), không tự mở hay phân tích `work/*.json`:

```
.venv/bin/python scripts/project.py show <ten> E012          # một cạnh
.venv/bin/python scripts/project.py show <ten> P003 I2       # nhiều ID một lần
.venv/bin/python scripts/project.py show <ten> pairs         # mọi cặp mép
.venv/bin/python scripts/project.py show <ten> islands       # mảnh, láng giềng kèm ID cặp, vị trí trên trang
.venv/bin/python scripts/project.py show <ten> folds         # chỉ các đường gập nhìn thấy
```

  Windows: `.venv/Scripts/python.exe scripts/project.py show ...`. ID không có thì `ID_NOT_FOUND`. Danh sách cắt ở 200 mục (có `total`); thêm `--all` để lấy hết, hoặc `--offset N --limit N` để xem từng phần.
- Cảnh báo: stdout chỉ có tối đa 20; danh sách đầy đủ nằm trong trường `warnings` của file JSON tương ứng.
- Muốn tình trạng tổng quát: `project.py status <ten>`, không tự đọc nhiều file.
