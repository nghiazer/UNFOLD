---
name: pack-export
description: Lays pieces out on A4/Letter pages with pack_layout.py, draws previews with render_preview.py, exports PDF/SVG with export_print.py and checks with project.py qa. Use on /pack, /qa, /export-pattern, /edit-layout.
---

# pack-export

Commands (from the repo root, Windows uses `.venv/Scripts/python.exe`):
- `scripts/pack_layout.py <name> [--paper A4|Letter] [--margin MM] [--padding MM] [--height MM]` → `work/layout.json`. If height/paper/margin differ from `unfold.json`, unfold is re-run automatically. Missing or stale: `NOT_UNFOLDED`.
- `scripts/render_preview.py <name>` → `work/unfold_preview.png`, `work/page_NN.png`.
- `scripts/export_print.py <name>` → `output/pattern.pdf`, `pattern.svg`, `pattern_pNN.svg`. Stale layout: `LAYOUT_STALE` (run `/pack` again).
- `scripts/project.py island <name> <island_id> [--page N] [--rotate DEG] [--move X Y] [--unlock]`: lock the position/rotation of a piece, then re-pack. `--move` is the absolute lower-left corner on the sheet (mm).
- `scripts/project.py artwork <name> on|off [--dpi N] [--bleed MM]`: texture under the line work on pages and export (skill `artwork-print`). Run the export again after switching.
- `scripts/project.py qa <name>` → `{"pass", "issues":[…,"suggestion"]}`.

Tidy pages: after `/unfold --seams parts`, packing sets pieces straight and keeps matching pieces together, automatically (no extra flag); `/edit-layout` locks still win.

`layout.json`: `pages[]` (`islands`, `fill_ratio`), `placements[]` (`island`, `page`, `rotation`, `x`, `y`, `w`, `h`, `locked`). Warnings: `OUT_OF_MARGIN`, `ISLAND_OVERLAP`, `LOCK_STALE`; preview/print: `LABEL_OMITTED`, `TEXTURE_MISSING`. QA error `ISLAND_TOO_THIN`: a piece too narrow to fold or label. QA suggestions that were not tried in memory are worded as conditional. A locked piece is kept even with warnings.

Print standards: `.claude/rules/print-standards.md`. Preview and print share one drawing source, so they cannot disagree.

Export sequence: `/pack` → `/qa` (fix until `pass`) → `/export-pattern`. Remind the user to print at 100% and measure the 50 mm ruler.
