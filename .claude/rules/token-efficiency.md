# Token efficiency

- Read the script's stdout JSON summary first. Read more JSON files only when the summary is not enough.
- Open PNGs (`work/unfold_preview.png`, `work/page_NN.png`, `work/preview_3d.png`) only for QA or when the user asks.
- Never print whole lists of vertices, faces or triangles (`normalized.obj`, `islands[].triangles`, `outline`). Query only the IDs you need.
- Look things up with `project.py show` (read-only, compact records, no coordinates); do not open or analyse `work/*.json` yourself:

```
.venv/bin/python scripts/project.py show <name> E012          # one edge
.venv/bin/python scripts/project.py show <name> P003 I2       # several IDs at once
.venv/bin/python scripts/project.py show <name> pairs         # all seam pairs
.venv/bin/python scripts/project.py show <name> islands       # pieces, neighbours with pair IDs, page positions
.venv/bin/python scripts/project.py show <name> folds         # visible fold lines only
```

  Windows: `.venv/Scripts/python.exe scripts/project.py show ...`. Unknown ID gives `ID_NOT_FOUND`. Lists are cut at 200 items (with `total`); add `--all` to get everything, or `--offset N --limit N` to page through.
- Warnings: stdout carries at most 20; the full list is in the `warnings` field of the matching JSON file.
- For the overall state use `project.py status <name>`, not many file reads.
