"""The model's own texture, laid out on the sheets (contract section 8a).

``page_artwork`` rasterises one image per sheet. All geometry comes from ``unfold.json`` and
``layout.json``; UVs, materials and image paths come from ``work/uv_source.json``. This is a library:
``render_preview.py`` and ``export_print.py`` put the image under the line work.

How a sheet is painted:
1. Every pixel whose centre lies in a face gets that face's colour, through the affine map from the sheet
   to the face's UVs. Each pixel belongs to exactly one face, so joined faces meet without a gap or an overlap.
2. Every pixel outside all faces but within the bleed of a cut side repeats the colour at the nearest point
   of that side. Pixels of glue flaps take part only next to the base of the flap.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import threading
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from common import UnfoldError, warn  # noqa: E402

MODES = ("none", "texture")
DEFAULT_DPI = 300
DEFAULT_BLEED_MM = 1.0
DPI_RANGE = (72, 600)
BLEED_RANGE = (0.0, 2.0)

MAX_IMAGE_PIXELS = 100_000_000   # a small file can hold a huge image; larger ones are not decoded
ALPHA_MODES = ("OPAQUE", "MASK", "BLEND")
DEFAULT_ALPHA_CUTOFF = 0.5
CHUNK = 1 << 20          # pixels handled at once: keeps the memory bounded at 600 dpi
MAX_SUBSAMPLES = 4       # per axis; coarser minification is taken from a reduced copy of the image
TILE_EPS = 1e-3          # UVs this close to a whole number count as lying on the border of the image
EDGE_TOL = 1e-6          # pixels: a centre on a shared edge must not fall between two faces


# --------------------------------------------------------------------------
# Settings and source
# --------------------------------------------------------------------------

def settings_of(state: dict) -> tuple[str, int, float]:
    """(mode, dpi, bleed_mm) of a state, with the defaults of contract section 4."""
    s = state.get("settings") or {}
    return (s.get("artwork", MODES[0]), s.get("artwork_dpi", DEFAULT_DPI),
            s.get("artwork_bleed_mm", DEFAULT_BLEED_MM))


def active_settings(state: dict) -> tuple[int, float] | None:
    """(dpi, bleed_mm) when artwork is on, else None. Raises BAD_SETTING on values out of range."""
    mode, dpi, bleed = settings_of(state)

    def bad(name, value, allowed):
        return UnfoldError("BAD_SETTING", f"Invalid {name} value: {value!r} ({allowed}).", {"setting": name})

    if mode not in MODES:
        raise bad("artwork", mode, " or ".join(MODES))
    if mode == "none":
        return None
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not DPI_RANGE[0] <= dpi <= DPI_RANGE[1]:
        raise bad("artwork_dpi", dpi, f"{DPI_RANGE[0]} to {DPI_RANGE[1]}")
    if isinstance(bleed, bool) or not isinstance(bleed, (int, float)) or not BLEED_RANGE[0] <= bleed <= BLEED_RANGE[1]:
        raise bad("artwork_bleed_mm", bleed, f"{BLEED_RANGE[0]:g} to {BLEED_RANGE[1]:g} mm")
    return dpi, float(bleed)


def _no_uv(paths, reason: str) -> UnfoldError:
    why = {
        "missing": "work/uv_source.json is missing (the source file has no UV, or the UV was dropped by /prep)",
        "stale": "work/uv_source.json does not match the current normalized.obj",
        "invalid": "work/uv_source.json is corrupted or malformed",
    }[reason]
    try:
        settings = common.load_state(paths)["settings"]
    except UnfoldError:
        settings = {}
    prep = "" if reason == "missing" else f"run /prep {paths.name}"
    if settings.get("artwork", MODES[0]) != MODES[0]:           # already on: it blocks every export until fixed
        off = f"/edit-artwork {paths.name} off"
        fix = f"{prep}, or {off} to print line work only" if prep else f"run {off} to print line work only"
    else:
        fix = prep
    return UnfoldError("NO_UV", f"Cannot print the texture: {why}." + (f" To fix it, {fix}." if fix else ""),
                       {"seam_source": settings.get("seam_source", "auto") if settings else None, "reason": reason})


def check_source(paths) -> dict:
    """The parsed ``uv_source.json``; raises NO_UV when it is missing, stale or invalid."""
    if not paths.uv_source.is_file():
        raise _no_uv(paths, "missing")
    try:
        data = json.loads(paths.uv_source.read_bytes())
    except (OSError, ValueError, RecursionError):
        raise _no_uv(paths, "invalid") from None
    if not isinstance(data, dict) or not isinstance(data.get("faces"), list) or not isinstance(data.get("materials"), list):
        raise _no_uv(paths, "invalid")
    if not paths.normalized.is_file() or data.get("mesh_hash") != common.file_hash(paths.normalized):
        raise _no_uv(paths, "stale")
    try:
        for m in data["materials"]:
            c = m.get("base_color")
            if c is not None and (len(c) not in (3, 4) or not all(math.isfinite(float(x)) for x in c)):
                raise ValueError(c)
            if m.get("image") is not None and not isinstance(m["image"], str):
                raise ValueError(m["image"])
            if m.get("missing_image") is not None and not isinstance(m["missing_image"], str):
                raise ValueError(m["missing_image"])
            _alpha_of(m)
        for rec in data["faces"]:
            uv = np.asarray(rec["uv"], dtype=float)
            if (uv.shape != (3, 2) or not np.isfinite(uv).all() or int(rec["face"]) < 0
                    or not 0 <= int(rec["material"]) < len(data["materials"])):
                raise ValueError(rec["face"])
    except (AttributeError, KeyError, TypeError, ValueError):
        raise _no_uv(paths, "invalid") from None
    return data


def _alpha_of(material: dict) -> tuple[str, float]:
    """(alpha_mode, alpha_cutoff) of a material; files written before these fields existed get glTF's defaults."""
    mode, cutoff = material.get("alpha_mode"), material.get("alpha_cutoff")
    mode = ALPHA_MODES[0] if mode is None else mode
    cutoff = DEFAULT_ALPHA_CUTOFF if cutoff is None else float(cutoff)
    if mode not in ALPHA_MODES or not math.isfinite(cutoff):
        raise ValueError((mode, cutoff))
    return mode, cutoff


def _image_file(paths, rel: str) -> Path | None:
    """The image as an existing file inside the project folder, else None."""
    try:
        p = (paths.root / rel).resolve()
        return p if p.is_relative_to(paths.root.resolve()) and p.is_file() else None
    except (OSError, ValueError):
        return None


def source_hash(paths) -> str:
    """Hash of ``uv_source.json`` and of every image its faces use. Raises NO_UV like ``check_source``."""
    return _source_hash(paths, check_source(paths))


def _source_hash(paths, data: dict) -> str:
    h = hashlib.sha256(paths.uv_source.read_bytes())
    used = {int(rec["material"]) for rec in data["faces"]}
    for rel in sorted({data["materials"][m].get("image") or "" for m in used} - {""}):
        f = _image_file(paths, rel)
        h.update(json.dumps([rel, common.file_hash(f) if f else None]).encode())
    return h.hexdigest()


class Source:
    """UVs, materials and decoded images of one project; images are read when a face needs them."""

    def __init__(self, paths):
        data = check_source(paths)
        self.paths = paths
        self.hash = _source_hash(paths, data)
        self.materials = data["materials"]
        self.format = Path(str(data.get("source_file") or "")).suffix.lower()
        self.faces = {int(r["face"]): (int(r["material"]), np.asarray(r["uv"], dtype=float)) for r in data["faces"]}
        self._textures: dict[int, _Texture] = {}

    def texture(self, material: int) -> _Texture:
        if material not in self._textures:
            self._textures[material] = _Texture(self.paths, self.materials[material], self.format)
        return self._textures[material]


# --------------------------------------------------------------------------
# Textures
# --------------------------------------------------------------------------

def _to_linear(c):
    """sRGB value 0-1 to linear light."""
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_srgb(c):
    """Linear light 0-1 to sRGB."""
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


class _Unusable(Exception):
    """Why an image cannot be used."""


_open_lock = threading.Lock()


class _Texture:
    """One material as RGB on white paper. ``fmt`` is the suffix of the source file, which decides how
    the image and base_color combine:

    - glTF: base_color is linear and multiplies the image in linear light; alpha follows alpha_mode.
    - OBJ: a usable image is taken as it is, because exporters write an average or arbitrary Kd next to map_Kd.
    - anything else: image x base_color, value by value.

    Without a usable image the material is its flat base_color. Alpha is composited over white in sRGB.
    """

    def __init__(self, paths, material: dict, fmt: str = ""):
        self.warning = None
        gltf = fmt in (".glb", ".gltf")
        base = material.get("base_color")
        base = np.clip(np.array([1.0] * 4 if base is None else (list(base) + [1.0])[:4], dtype=float), 0.0, 1.0)
        pixels = None
        if material.get("image"):
            try:
                pixels = self._read(paths, material["image"])
            except _Unusable as err:
                self.warning = warn(
                    "TEXTURE_MISSING", f"Image {material['image']} of material {material.get('name')} {err}; "
                    "the material is printed in its flat colour.", material=material.get("name"), image=material["image"])
        elif material.get("missing_image"):                 # /prep did not find the file
            self.warning = warn(
                "TEXTURE_MISSING", f"Image {material['missing_image']} of material {material.get('name')} was not found by /prep; "
                "the material is printed in its flat colour.", material=material.get("name"), image=material["missing_image"])
        if pixels is None:
            pixels = np.full((1, 1, 4), 255, np.uint8)
        elif fmt == ".obj":
            base = np.ones(4)
        # a table per channel is exact and needs no float copy of the image
        value = np.arange(256) / 255.0
        alpha = value * base[3]
        if gltf:
            mode, cutoff = _alpha_of(material)
            if mode == "OPAQUE":
                alpha = np.ones(256)
            elif mode == "MASK":
                alpha = (alpha >= cutoff).astype(float)
        a = pixels[..., 3]
        rgb = np.empty(pixels.shape[:2] + (3,), np.uint8)
        table = np.empty((256, 256), np.uint8)
        for ch in range(3):
            colour = value * base[ch]
            if gltf and base[ch] != 1.0:                    # factor 1 must not go there and back through floats
                colour = _to_srgb(_to_linear(value) * base[ch])
            table[:] = np.floor((colour[None, :] * alpha[:, None] + 1.0 - alpha[:, None]) * 255.0 + 0.5)
            rgb[..., ch] = table[a, pixels[..., ch]]
        self.levels = {0: rgb}

    @staticmethod
    def _read(paths, rel: str):
        """The image as RGBA; raises _Unusable. The size is checked before any pixel is decoded."""
        from PIL import Image
        f = _image_file(paths, rel)
        if f is None:
            raise _Unusable("is missing")
        try:
            # Pillow's own limit is an error without the size, or a warning on stderr; ours takes its place
            with _open_lock:
                limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None
                try:
                    im = Image.open(f)
                finally:
                    Image.MAX_IMAGE_PIXELS = limit
            with im:
                w, h = im.size
                if w * h > MAX_IMAGE_PIXELS:
                    raise _Unusable(f"is too large ({w} x {h} pixels, the limit is "
                                    f"{MAX_IMAGE_PIXELS // 1_000_000} megapixels)")
                if im.mode.startswith("I;16"):              # 16-bit grey: Pillow would clip instead of scaling
                    im = Image.fromarray((np.asarray(im).astype(np.uint32) // 257).astype(np.uint8))
                return np.asarray(im.convert("RGBA"))
        except _Unusable:
            raise
        except Exception:  # noqa: BLE001 - whatever is wrong with it, the image cannot be used
            raise _Unusable("is unreadable") from None

    def level(self, k: int):
        """The image area-averaged to 1/2^k of its size."""
        if k not in self.levels:
            from PIL import Image
            h, w = self.levels[0].shape[:2]
            size = max(1, round(w / 2 ** k)), max(1, round(h / 2 ** k))
            self.levels[k] = np.asarray(Image.fromarray(self.levels[0]).resize(size, Image.Resampling.BOX))
        return self.levels[k]


class _FaceMap:
    """Colours of one face as a function of the sheet position in pixels (x right, y down)."""

    def __init__(self, texture: _Texture, Q: np.ndarray, uv: np.ndarray):
        """``Q``: the face's corners on the sheet; ``uv``: the same corners in the image."""
        self.q0, self.uv0 = Q[0], uv[0]
        J = np.stack([uv[1] - uv[0], uv[2] - uv[0]], 1) @ np.linalg.inv(np.stack([Q[1] - Q[0], Q[2] - Q[0]], 1))
        h, w = texture.levels[0].shape[:2]
        # texels per printed pixel, in the direction where the image is squeezed least and most
        big, small = np.linalg.svd(J * np.array([[w], [h]]), compute_uv=False)
        k = 0
        if big > 1.0:
            k = max(0, math.floor(math.log2(max(small, 1e-9))), math.ceil(math.log2(big / MAX_SUBSAMPLES)))
            k = min(k, max(0, math.ceil(math.log2(max(w, h)))))
        self.image = texture.level(k)
        self.sub = min(MAX_SUBSAMPLES, max(1, math.ceil(big / 2 ** k - 1e-6)))
        self.J = J
        # A face inside one copy of the image must not pick up the opposite border of it: blending across
        # the border is only right where the face itself crosses it.
        self.tile = []
        for lo, hi in zip(uv.min(0), uv.max(0)):
            a, b = math.floor(lo + TILE_EPS), math.ceil(hi - TILE_EPS)
            self.tile.append(a if b - a == 1 else None)

    def _axis(self, t, size: int, tile):
        """Two texel indices and the weight of the second one, for texel coordinates ``t``."""
        i = np.floor(t - 0.5)
        f = (t - 0.5 - i).astype(np.float32)
        i = i.astype(np.int64)
        j = i + 1
        if tile is not None:
            i, j = (np.clip(v, tile * size, tile * size + size - 1) for v in (i, j))
        return i % size, j % size, f

    def __call__(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """RGB (n, 3) uint8 at sheet positions ``x``, ``y`` (pixel centres are at +0.5)."""
        h, w = self.image.shape[:2]
        flat = self.image.reshape(-1, 3)
        total = np.zeros((len(x), 3), np.float32)
        steps = (np.arange(self.sub) + 0.5) / self.sub - 0.5
        for dy in steps:
            for dx in steps:
                X, Y = x + dx - self.q0[0], y + dy - self.q0[1]
                u = self.uv0[0] + self.J[0, 0] * X + self.J[0, 1] * Y
                v = self.uv0[1] + self.J[1, 0] * X + self.J[1, 1] * Y
                c0, c1, fx = self._axis(u * w, w, self.tile[0])
                # row = (1 - v) * height; the rows of tile [n, n+1] in v are those of tile -n
                r0, r1, fy = self._axis((1.0 - v) * h, h, None if self.tile[1] is None else -self.tile[1])
                fx, fy = fx[:, None], fy[:, None]
                top = flat[r0 * w + c0] * (1 - fx) + flat[r0 * w + c1] * fx
                bottom = flat[r1 * w + c0] * (1 - fx) + flat[r1 * w + c1] * fx
                total += top * (1 - fy) + bottom * fy
        return np.floor(total / (self.sub * self.sub) + 0.5).clip(0, 255).astype(np.uint8)


# --------------------------------------------------------------------------
# Sheet
# --------------------------------------------------------------------------

def sheet_pixels(layout: dict, dpi: float) -> tuple[int, int]:
    """Size of the sheet image. One pixel is exactly 25.4 / dpi mm and the lower left corners coincide, so
    the image ends within half a pixel of the paper's right and top edge."""
    paper = layout["paper"]
    return (max(1, round(float(paper["width_mm"]) * dpi / 25.4)), max(1, round(float(paper["height_mm"]) * dpi / 25.4)))


class _Sheet:
    BLANK = 1             # alpha while painting: a face without a UV, kept free of bleed

    def __init__(self, layout: dict, dpi: float):
        self.nx, self.ny = sheet_pixels(layout, dpi)
        self.scale = dpi / 25.4
        self.rgba = np.empty((self.ny, self.nx, 4), np.uint8)
        self.rgba[:] = (255, 255, 255, 0)                 # white: a viewer that smooths the image shows no dark rim
        self.flat = self.rgba.reshape(-1, 4)

    def to_pixels(self, pts_mm) -> np.ndarray:
        p = np.asarray(pts_mm, float) * self.scale
        return np.stack([p[..., 0], self.ny - p[..., 1]], -1)

    def window(self, lo, hi):
        """Rows and columns whose pixel centres lie in the box lo..hi (pixels)."""
        c0, c1 = max(0, math.ceil(lo[0] - 0.5 - EDGE_TOL)), min(self.nx - 1, math.floor(hi[0] - 0.5 + EDGE_TOL))
        r0, r1 = max(0, math.ceil(lo[1] - 0.5 - EDGE_TOL)), min(self.ny - 1, math.floor(hi[1] - 0.5 + EDGE_TOL))
        return r0, r1 + 1, c0, c1 + 1

    def paint(self, idx, colours) -> None:
        self.flat[idx, :3] = colours
        self.flat[idx, 3] = 255

    def paint_face(self, Q: np.ndarray, colour_of: _FaceMap | None) -> None:
        """Every free pixel with its centre in triangle ``Q``."""
        r0, r1, c0, c1 = self.window(Q.min(0), Q.max(0))
        if r1 <= r0 or c1 <= c0:
            return
        d = np.roll(Q, -1, axis=0) - Q
        turn = math.copysign(1.0, d[0, 0] * d[1, 1] - d[0, 1] * d[1, 0])
        length = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-12)
        nx_, ny_ = -d[:, 1] * turn / length, d[:, 0] * turn / length     # inward normals
        x = np.arange(c0, c1) + 0.5
        step = max(1, CHUNK // (c1 - c0))
        for s in range(r0, r1, step):
            y = np.arange(s, min(r1, s + step)) + 0.5
            inside = self.rgba[s:s + len(y), c0:c1, 3] == 0
            for k in range(3):
                inside &= (nx_[k] * (x - Q[k, 0]))[None, :] + (ny_[k] * (y - Q[k, 1]))[:, None] >= -EDGE_TOL
            r, c = np.nonzero(inside)
            if not len(r):
                continue
            idx = (r + s) * self.nx + c + c0
            if colour_of is None:
                self.flat[idx, 3] = self.BLANK
            else:
                self.paint(idx, colour_of(x[c], y[r]))

    def beside(self, a, b, reach: float):
        """Free pixels within ``reach`` pixels of segment a-b: (flat index, squared distance, position 0..1)."""
        d = b - a
        L = float(np.hypot(*d))
        n = max(1, math.ceil(L / 64.0))                   # short pieces, or a slanted edge would scan its whole box
        out = []
        for k in range(n):
            p, q = a + d * (k / n), a + d * ((k + 1) / n)
            r0, r1, c0, c1 = self.window(np.minimum(p, q) - reach, np.maximum(p, q) + reach)
            if r1 <= r0 or c1 <= c0:
                continue
            r, c = np.nonzero(self.rgba[r0:r1, c0:c1, 3] == 0)
            x, y = c + c0 + 0.5 - a[0], r + r0 + 0.5 - a[1]
            t = (x * d[0] + y * d[1]) / (L * L)
            # each pixel once: with the piece its foot lies on, the ends of the edge with the outer pieces
            own = ((t >= k / n) | (k == 0)) & ((t < (k + 1) / n) | (k == n - 1))
            t = np.clip(t, 0.0, 1.0)
            d2 = (x - t * d[0]) ** 2 + (y - t * d[1]) ** 2
            own &= d2 <= reach * reach
            out.append(((r[own] + r0) * self.nx + c[own] + c0, d2[own], t[own]))
        if not out:
            return np.empty(0, np.int64), np.empty(0), np.empty(0)
        return tuple(np.concatenate(v) for v in zip(*out))

    def image(self):
        """The finished PIL image, or None if nothing was painted."""
        from PIL import Image
        alpha = self.rgba[..., 3]
        alpha[alpha == self.BLANK] = 0
        return Image.fromarray(self.rgba) if alpha.any() else None


def _in_convex(poly: np.ndarray, x, y):
    """Points inside a convex polygon of either orientation."""
    d = np.roll(poly, -1, axis=0) - poly
    s = np.stack([d[k, 0] * (y - poly[k, 1]) - d[k, 1] * (x - poly[k, 0]) for k in range(len(poly))])
    return (s > 0).all(0) | (s < 0).all(0)


def _bleed(sheet: _Sheet, maps: dict, sides: list, flaps: dict, others, reach_mm: float, clear_mm: float) -> None:
    """Paint the bleed of one island.

    ``maps``: face -> _FaceMap (None: blank face); ``sides``: [(key, face, a, b)] cut sides, mm on the sheet;
    ``flaps``: key -> trapezoid of the visible flap on that side, mm; ``others``: tree of the faces and flaps of
    every other island on the sheet, or None: the bleed keeps ``clear_mm`` away from them.
    """
    import shapely
    reach = reach_mm * sheet.scale
    sides = [s for s in sides if maps.get(s[1]) is not None and math.dist(s[2], s[3]) > 1e-9]
    if not sides:
        return
    keys = list(flaps)
    polys = sheet.to_pixels([flaps[k] for k in keys]) if keys else np.empty((0, 4, 2))
    lo, hi = polys.min(1), polys.max(1)
    near = np.zeros(len(sides), bool)
    if others is not None:
        lines = shapely.linestrings([(a, b) for _, _, a, b in sides])
        near[others.query(lines, predicate="dwithin", distance=reach_mm + clear_mm)[0]] = True
    found = []
    ends = []
    for k, (key, _, a_mm, b_mm) in enumerate(sides):
        a, b = sheet.to_pixels(a_mm), sheet.to_pixels(b_mm)
        ends.append((a, b))
        idx, d2, t = sheet.beside(a, b, reach)
        x, y = idx % sheet.nx + 0.5, idx // sheet.nx + 0.5
        keep = np.ones(len(idx), bool)
        # the only flap this side may colour is the one folded along it
        w0, w1 = np.minimum(a, b) - reach, np.maximum(a, b) + reach
        for j in np.nonzero((lo <= w1).all(1) & (hi >= w0).all(1))[0]:
            if keys[j] != key:
                keep &= ~_in_convex(polys[j], x, y)
        if near[k] and keep.any():
            i = np.nonzero(keep)[0]
            pts = shapely.points(x[i] / sheet.scale, (sheet.ny - y[i]) / sheet.scale)
            keep[i[others.query(pts, predicate="dwithin", distance=clear_mm)[0]]] = False
        found.append((idx[keep], d2[keep], np.full(int(keep.sum()), k), t[keep]))
    idx, d2, who, t = (np.concatenate(v) for v in zip(*found))
    if not len(idx):
        return
    order = np.lexsort((who, d2, idx))                    # nearest side first, the earlier one on a tie
    idx, who, t = idx[order], who[order], t[order]
    first = np.append(True, idx[1:] != idx[:-1])
    idx, who, t = idx[first], who[first], t[first]
    order = np.argsort(who, kind="stable")
    idx, who, t = idx[order], who[order], t[order]
    cuts = np.append(np.nonzero(np.append(True, who[1:] != who[:-1]))[0], len(who))
    for s, e in zip(cuts[:-1].tolist(), cuts[1:].tolist()):
        k = int(who[s])
        a, b = ends[k]
        d = b - a
        inward = np.array([d[1], -d[0]]) / np.hypot(*d) * 0.5      # left of a->b (y down): the last row of pixels
        for m in range(s, e, CHUNK):
            tt = t[m:min(e, m + CHUNK)]
            sheet.paint(idx[m:m + len(tt)], maps[sides[k][1]](a[0] + d[0] * tt + inward[0], a[1] + d[1] * tt + inward[1]))


def page_artwork_report(source: Source, unfold: dict, layout: dict, page_number: int, dpi: float,
                        bleed_mm: float) -> tuple:
    """(image or None, warnings) of one sheet; see ``page_artwork``."""
    import shapely
    placed = {pl["island"]: pl for pl in layout["placements"] if pl["page"] == page_number}
    islands = [i for i in unfold["islands"] if i["id"] in placed]
    sheet = _Sheet(layout, dpi)
    move = {}
    for name, pl in placed.items():
        t = math.radians(pl["rotation"])
        R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
        move[name] = lambda p, R=R, d=np.array([pl["tx"], pl["ty"]], float): np.asarray(p, float) @ R.T + d

    used: list[int] = []
    maps: dict[str, dict] = {}
    outline: dict[str, list] = {}
    for isl in islands:
        maps[isl["id"]] = {}
        outline[isl["id"]] = []
        for tri in isl["triangles"]:
            P = move[isl["id"]](tri["points"])
            outline[isl["id"]].append(P)
            Q = sheet.to_pixels(P)
            e = np.stack([Q[1] - Q[0], Q[2] - Q[0]])
            colour_of = None
            if abs(e[0, 0] * e[1, 1] - e[0, 1] * e[1, 0]) < 1e-9:
                continue                                  # no area on paper, no pixels either
            if tri["face"] in source.faces:
                material, uv = source.faces[tri["face"]]
                if material not in used:
                    used.append(material)
                colour_of = _FaceMap(source.texture(material), Q, uv)
            maps[isl["id"]][tri["face"]] = colour_of
            sheet.paint_face(Q, colour_of)

    if bleed_mm > 0:
        flaps: dict[str, dict] = {i: {} for i in maps}
        for p in unfold["pairs"]:
            f = p["flap"]
            if f["island"] in maps and not f.get("hidden"):
                flaps[f["island"]][(p["edge"], f["face"])] = move[f["island"]](f["polygon"])
        sides: dict[str, list] = {i: [] for i in maps}
        for e in unfold["edges"]:
            if e["kind"] != "fold":
                for sd in e["sides"]:
                    if sd["island"] in maps:
                        mv = move[sd["island"]]
                        sides[sd["island"]].append(((e["id"], sd["face"]), sd["face"], mv(sd["a"]), mv(sd["b"])))
        for i in maps:
            rest = [shapely.Polygon(q) for j in maps if j != i for q in [*outline[j], *flaps[j].values()]]
            _bleed(sheet, maps[i], sides[i], flaps[i], shapely.STRtree(rest) if rest else None, bleed_mm,
                   float(layout.get("padding_mm", 0.0)) / 2)
    warnings: list[dict] = []
    for m in sorted(used):
        w = source.texture(m).warning
        if w and w not in warnings:              # glTF primitives that share a material have an entry each
            warnings.append(w)
    return sheet.image(), warnings


def page_artwork(paths, unfold: dict, layout: dict, page_number: int, dpi: float, bleed_mm: float):
    """The artwork of one sheet as an RGBA image, transparent where there is none; None for a sheet without any.

    The image starts at the lower left corner of the sheet and one pixel is 25.4 / dpi mm (``sheet_pixels``).
    Raises NO_UV when the project has no usable UVs.
    """
    return page_artwork_report(Source(paths), unfold, layout, page_number, dpi, bleed_mm)[0]
