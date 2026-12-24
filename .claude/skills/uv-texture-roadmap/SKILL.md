---
name: uv-texture-roadmap
description: Phase 2 design document (NO CODE YET) for printing artwork/texture onto the pattern using a per-triangle affine transform from UV. Cutting along existing UV seams is already available (/unfold --seams uv). Read when the user asks about texture, colour, UV.
---

# uv-texture-roadmap (design only, not implemented)

**Status: texture printing is not implemented.** No script paints texture today; the printed pattern has line work only. Do not promise this feature to the user and do not make up texture figures. This is an open interface for later.

**Already available:** cutting the pattern along UV seams and material boundaries: `/unfold <name> --seams uv` (or `material`); see skill `unfold-engine` and contract section 6a. The paper pieces then match the artist's UV charts, so when texture printing exists each piece will be one continuous texture region.

## Existing inputs

- `work/uv_source.json` (only if the source file has UVs; `mesh_report.json` has `has_uv`, `has_material`; face indices match `normalized.obj`): `{"version", "mesh_hash", "source_file", "materials": [{"name", "image" (project-relative path or null), "base_color" ([r,g,b,a] or null)}], "faces": [{"face", "material", "uv": [[u,v],[u,v],[u,v]]}]}`. `uv` follows the normalised face's vertex order; faces without UV are skipped. After `--decimate` the UVs are dropped with warning `UV_DROPPED`.
- `work/unfold.json`: `islands[].triangles[]` with `face`, `vertices`, `points` (mm, CCW) for each 2D triangle.
- `work/layout.json`: `placements[]` (`rotation`, `tx`, `ty`) to bring a piece's points onto the page: `page_point = R(rotation)·island_point + (tx, ty)`.

## Planned algorithm

1. For each triangle (`face` matches the UV): the source triangle in the image (pixels from UV × image size, flip v if needed) and the target triangle on the page (mm × dpi/25.4).
2. Compute the 2×3 affine matrix from 3 point pairs (`cv2.getAffineTransform`), warp the triangle's bounding region (`cv2.warpAffine`), mask with the triangle (`cv2.fillConvexPoly`), composite onto the page canvas. OpenCV can be replaced by Pillow (`Image.transform` with `AFFINE`) to reduce dependencies.
3. Extend (bleed) about 0.5-1 mm beyond each triangle to avoid white gaps when cutting.
4. Output a background image layer per page (PNG at 300 dpi) and insert it under the line layer in `pattern.pdf`/`pattern.svg`; line work stays unchanged.

## Constraints

- The printed side is the outside; no mirroring (see `.claude/rules/geometry-invariants.md`).
- All geometry figures keep coming from `unfold.json`/`layout.json`, never recomputed.
- Models without UVs: keep current behaviour (line work only), or fill with a flat material colour.
- Add libraries (Pillow, OpenCV) only when phase 2 is approved; update `requirements.txt` and the contract first.
