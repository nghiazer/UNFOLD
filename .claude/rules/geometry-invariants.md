# Geometry invariants

Apply to every unfolding result. Scripts must guarantee them; Claude must re-check with `project.py qa` and `project.py show`, not by eye or mental arithmetic.

1. **Area preserved**: the area of every 2D triangle equals the 3D triangle × `scale²`; compare `stats.area_2d_mm2` with `stats.area_3d_mm2`.
2. **Edge length preserved**: `stats.max_edge_error_mm` must be about 0. The two sides of a seam pair (`pairs[].sides`) must have the same length.
3. **No mirroring**: the signed area of every 2D triangle is positive (CCW). The printed side is the outside.
4. **No overlap inside a piece**: faces of the same island must not intersect with positive area. A `join` that causes overlap is rejected with `JOIN_OVERLAP`; do not force it.
5. **Mountain/valley sign follows the contract formula**: for a face with outward normal n1, point p on the shared edge, and adjacent face centroid c2: `dot(c2 - p, n1) < 0` is a mountain fold, `> 0` is a valley fold; `angle_deg < fold_threshold_deg` is flat (not drawn). Never infer the sign from an image.
6. **Exactly one glue flap per seam pair**: each `pairs[]` entry has exactly one `flap` object (it may be `hidden`), on one side; never two flaps for the same pair.
7. **Glue flaps do not cover faces or other flaps**: if one still does, `flap.overlaps` is non-empty and there is a `FLAP_OVERLAP` warning; handle it with `/edit-flap`.
8. **Boundary edges** (`kind: boundary`) have no pair and no glue flap.
