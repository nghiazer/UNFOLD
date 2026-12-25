"""The model's own texture, laid out on the sheets (contract section 8a).

``page_artwork`` rasterises one image per sheet. All geometry comes from ``unfold.json`` and
``layout.json``; UVs, materials, vertex colours and image paths come from ``work/uv_source.json`` and
``work/paint.json``. This is a library: ``render_preview.py`` and ``export_print.py`` put the image under the line
work, and ``bake.py`` takes its colours from ``Look``, so there is one implementation of the colour rules.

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

MAX_IMAGE_PIXELS = 100_000_000      # a larger image is reduced to this while it is loaded
MAX_DECODED_PIXELS = 400_000_000    # a small file can hold a huge image; larger ones are not decoded
ALPHA_MODES = ("OPAQUE", "MASK", "BLEND")
WRAP_MODES = ("repeat", "clamp", "mirror")
DEFAULT_ALPHA_CUTOFF = 0.5
CHUNK = 1 << 20          # pixels handled at once: keeps the memory bounded at 600 dpi
MAX_SUBSAMPLES = 4       # per axis; coarser minification is taken from a reduced copy of the image
TILE_EPS = 1e-3          # UVs this close to a whole number count as lying on the border of the image
FAR_TILE = 1 << 31      # more copies of the image than any UV reaches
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


def _no_uv(paths, reason: str, file: str = "uv_source.json") -> UnfoldError:
    why = {
        "missing": "work/uv_source.json and work/paint.json are missing (the source file has no UV and no colours, "
                   "or they were dropped by /prep)",
        "stale": f"work/{file} does not match the current normalized.obj",
        "invalid": f"work/{file} is corrupted or malformed",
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


def check_source(paths) -> tuple[dict | None, dict | None]:
    """The parsed ``uv_source.json`` and ``paint.json``, None for the one that does not exist.

    Raises NO_UV when both are missing or when one that exists is stale or invalid.
    """
    if not paths.uv_source.is_file() and not paths.paint.is_file():
        raise _no_uv(paths, "missing")
    return tuple(_check_file(paths, f, f == paths.paint) if f.is_file() else None for f in (paths.uv_source, paths.paint))


def _check_file(paths, file: Path, paint: bool) -> dict:
    """One of the two source files, parsed; ``paint``: its faces may lack UVs and have colours."""
    try:
        data = json.loads(file.read_bytes())
    except (OSError, ValueError, RecursionError):
        raise _no_uv(paths, "invalid", file.name) from None
    if not isinstance(data, dict) or not isinstance(data.get("faces"), list) or not isinstance(data.get("materials"), list):
        raise _no_uv(paths, "invalid", file.name)
    if not paths.normalized.is_file() or data.get("mesh_hash") != common.file_hash(paths.normalized):
        raise _no_uv(paths, "stale", file.name)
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
            _wrap_of(m)
        for rec in data["faces"]:
            if (rec.get("uv") is not None or not paint) and not _finite(rec["uv"], (3, 2)):
                raise ValueError(rec["face"])
            if paint and rec.get("colors") is not None and not _finite(rec["colors"], (3, 4)):
                raise ValueError(rec["face"])
            if int(rec["face"]) < 0 or not 0 <= int(rec["material"]) < len(data["materials"]):
                raise ValueError(rec["face"])
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise _no_uv(paths, "invalid", file.name) from None
    return data


def _finite(values, shape: tuple) -> bool:
    a = np.asarray(values, dtype=float)
    return a.shape == shape and bool(np.isfinite(a).all())


def _wrap_of(material: dict) -> tuple[str, str]:
    """How the image goes on outside 0-1 in u and v."""
    wrap = material.get("wrap")
    if wrap is None:
        return WRAP_MODES[0], WRAP_MODES[0]
    if not isinstance(wrap, list) or len(wrap) != 2 or any(w not in WRAP_MODES for w in wrap):
        raise ValueError(wrap)
    return tuple(wrap)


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
    """Hash of ``uv_source.json``, ``paint.json`` and every image their faces use. Raises NO_UV like ``check_source``."""
    return _source_hash(paths, *check_source(paths))


def _source_hash(paths, uv: dict | None, paint: dict | None) -> str:
    h = hashlib.sha256()
    for file, data in ((paths.uv_source, uv), (paths.paint, paint)):
        if data is None:
            continue
        if data is paint:                       # nothing is added without a paint.json: older exports stay current
            h.update(b"paint.json")
        h.update(file.read_bytes())
        used = {int(rec["material"]) for rec in data["faces"]}
        for rel in sorted({data["materials"][m].get("image") or "" for m in used} - {""}):
            f = _image_file(paths, rel)
            h.update(json.dumps([rel, common.file_hash(f) if f else None]).encode())
    return h.hexdigest()


class Source:
    """What one project prints: the ``Look`` of its faces and a hash of everything it is made from."""

    def __init__(self, paths):
        uv, paint = check_source(paths)
        self.hash = _source_hash(paths, uv, paint)
        materials: list[dict] = []
        faces: dict[int, tuple] = {}
        for data in (uv, paint):                # a face in both is printed from paint.json
            if data is not None:
                for r in data["faces"]:
                    faces[int(r["face"])] = (int(r["material"]) + len(materials), r.get("uv"), r.get("colors"))
                materials += data["materials"]
        fmt = Path(str((uv or paint).get("source_file") or "")).suffix.lower()
        self.look = Look(materials, fmt, faces, lambda rel: _image_file(paths, rel))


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

    ``tinted``: for faces with vertex colours, see ``tint``. Alpha then cannot be settled per texel, so where it
    counts the image keeps it as a fourth channel (BLEND: next to colours already multiplied by it).
    """

    wrap = (WRAP_MODES[0], WRAP_MODES[0])

    def __init__(self, open_image, material: dict, fmt: str = "", tinted: bool = False):
        self.warning = None
        self.wrap = _wrap_of(material)
        self.gltf = fmt in (".glb", ".gltf")
        self.mode, self.cutoff = _alpha_of(material) if self.gltf else ("BLEND", 0.0)
        base = material.get("base_color")
        self.base = np.clip(np.array([1.0] * 4 if base is None else (list(base) + [1.0])[:4], dtype=float), 0.0, 1.0)
        image = None
        if material.get("image"):
            tables = self._tables(np.ones(4) if fmt == ".obj" else self.base, tinted and self.gltf)
            try:
                image = self._read(open_image, material["image"], *tables)
            except _Unusable as err:
                self.warning = warn(
                    "TEXTURE_MISSING", f"Image {material['image']} of material {material.get('name')} {err}; "
                    "the material is printed in its flat colour.", material=material.get("name"), image=material["image"])
        elif material.get("missing_image"):                 # /prep did not find the file
            self.warning = warn(
                "TEXTURE_MISSING", f"Image {material['missing_image']} of material {material.get('name')} was not found by /prep; "
                "the material is printed in its flat colour.", material=material.get("name"), image=material["missing_image"])
        self.flat = image is None
        self.tints = tinted and (self.gltf or self.flat)    # elsewhere an image is what the author sees
        if self.flat:
            image = self._composite(np.full((1, 1, 4), 255, np.uint8), *self._tables(self.base, False))
        self.levels = {0: image}

    def _tables(self, base: np.ndarray, keep_alpha: bool):
        """(colour tables indexed [channel][alpha][value], alpha table or None): exact, without a float copy of the image."""
        value = np.arange(256) / 255.0
        alpha = value * base[3]
        if self.mode == "OPAQUE":
            alpha, keep_alpha = np.ones(256), False
        elif self.mode == "MASK" and not keep_alpha:
            alpha = (alpha >= self.cutoff).astype(float)
        tables = np.empty((3, 256, 256), np.uint8)
        for ch in range(3):
            colour = value * base[ch]
            if self.gltf and base[ch] != 1.0:               # factor 1 must not go there and back through floats
                colour = _to_srgb(_to_linear(value) * base[ch])
            if not keep_alpha:
                shown = colour[None, :] * alpha[:, None] + 1.0 - alpha[:, None]
            elif self.mode == "BLEND":
                shown = colour[None, :] * alpha[:, None]
            else:
                shown = colour[None, :]
            tables[ch] = np.floor(shown * 255.0 + 0.5)
        return tables, np.floor(alpha * 255.0 + 0.5).astype(np.uint8) if keep_alpha else None

    @staticmethod
    def _composite(rgba: np.ndarray, tables, alpha) -> np.ndarray:
        out = np.empty(rgba.shape[:2] + (3 if alpha is None else 4,), np.uint8)
        for ch in range(3):
            out[..., ch] = tables[ch][rgba[..., 3], rgba[..., ch]]
        if alpha is not None:
            out[..., 3] = alpha[rgba[..., 3]]
        return out

    @classmethod
    def _read(cls, open_image, rel: str, tables, alpha) -> np.ndarray:
        """The image after ``_composite``; raises _Unusable. The size is checked before any pixel is decoded.

        An image over MAX_IMAGE_PIXELS is area-averaged by a whole factor. It goes through in bands of rows, so
        that besides the decoded file only the result is held in memory, and every band is composited before it
        is averaged: the averages of colours and of alpha separately would not give the same picture.
        """
        from PIL import Image
        f = open_image(rel)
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
                if w * h > MAX_DECODED_PIXELS:
                    raise _Unusable(f"is too large ({w} x {h} pixels, the limit is "
                                    f"{MAX_DECODED_PIXELS / 1e6:g} megapixels)")
                n = 1
                while -(-w // n) * -(-h // n) > MAX_IMAGE_PIXELS:
                    n += 1
                W, H = -(-w // n), -(-h // n)
                # what a JPEG decoder can reduce by itself never becomes pixels here; ``box`` is the exact size of
                # the picture in the pixels that are decoded, whose last row and column it may fill only in part
                drafted = im.draft(im.mode, (max(1, w // n), max(1, h // n))) if n > 1 else None
                box = (float(w), float(h)) if drafted is None else drafted[1][2:]
                grey = np.asarray(im) if im.mode.startswith("I;16") else None
                w, h = im.size
                out = np.empty((H, W, 3 if alpha is None else 4), np.uint8)
                step = max(1, 4 * CHUNK // (w * n))
                for r in range(0, H, step):
                    s = min(H, r + step)
                    top, end = r * box[1] / H, min(s * box[1] / H, float(h))
                    first, last = math.floor(top), min(h, math.ceil(end))
                    if grey is not None:                    # 16-bit grey: Pillow would clip instead of scaling
                        band = Image.fromarray((grey[first:last].astype(np.uint32) // 257).astype(np.uint8))
                    else:
                        band = im.crop((0, first, w, last))
                    part = cls._composite(np.asarray(band.convert("RGBA")), tables, alpha)
                    # The new pixels share the picture out evenly. Averaging whole blocks instead would leave a
                    # partial block at the end of a size that is no multiple of the factor, and shift the picture.
                    out[r:s] = part if n == 1 else cls._average(part, (W, s - r), (0, top - first, box[0], end - first))
                return out
        except _Unusable:
            raise
        except Exception:  # noqa: BLE001 - whatever is wrong with it, the image cannot be used
            raise _Unusable("is unreadable") from None

    @staticmethod
    def _average(a: np.ndarray, size: tuple[int, int], box=None) -> np.ndarray:
        """Area average; the channels do not affect each other (Pillow would weight the colours of RGBA by alpha)."""
        from PIL import Image
        im = Image.fromarray(a) if a.shape[2] == 3 else Image.frombuffer("CMYK", a.shape[1::-1], a.tobytes(), "raw", "CMYK", 0, 1)
        return np.asarray(im.resize(size, Image.Resampling.BOX, box))

    def level(self, k: int):
        """The image area-averaged to 1/2^k of its size."""
        if k not in self.levels:
            h, w = self.levels[0].shape[:2]
            self.levels[k] = self._average(self.levels[0], (max(1, round(w / 2 ** k)), max(1, round(h / 2 ** k))))
        return self.levels[k]

    def level_for(self, big: float, small: float) -> tuple[int, int]:
        """(level, samples per axis) for samples ``big`` and ``small`` texels apart, in the direction where the image
        is squeezed most and least."""
        k = 0
        if big > 1.0:
            k = max(0, math.floor(math.log2(max(small, 1e-9))), math.ceil(math.log2(big / MAX_SUBSAMPLES)))
            k = min(k, max(0, math.ceil(math.log2(max(self.levels[0].shape[:2])))))
        return k, min(MAX_SUBSAMPLES, max(1, math.ceil(big / 2 ** k - 1e-6)))

    def tint(self, shown: np.ndarray | None, colours: np.ndarray) -> np.ndarray:
        """RGB (n, 3) uint8 under the vertex colours (n, 4) of a face.

        ``shown``: the averaged image values 0-255 (n, 3 or 4), not used by a flat material. glTF multiplies in
        linear light, alpha included, and applies alpha_mode afterwards. In other formats the vertex colours take
        the place of base_color.
        """
        rgb, a = colours[:, :3], colours[:, 3]
        if self.flat:
            if self.gltf:
                rgb, a = _to_srgb(rgb * self.base[:3]), a * self.base[3]
        else:
            image = shown.astype(float) / 255.0
            if image.shape[1] == 4:
                a = a * image[:, 3]
                if self.mode == "BLEND":
                    image[:, :3] /= np.maximum(image[:, 3:], 1e-9)
            rgb = _to_srgb(_to_linear(np.minimum(image[:, :3], 1.0)) * rgb)
        if self.mode == "OPAQUE":
            a = np.ones(len(a))
        elif self.mode == "MASK":
            a = (a >= self.cutoff - 1e-6).astype(float)
        a = a[:, None]
        return np.floor((rgb * a + 1.0 - a) * 255.0 + 0.5).astype(np.uint8)


def _tile_of(lo: float, hi: float) -> tuple[int, int] | None:
    """(n, n) if a face with UVs from ``lo`` to ``hi`` along one axis lies within copy n of the image, else None.

    Such a face must not pick up the opposite border of the image: blending across the border is only right where
    the face itself crosses it.
    """
    a, b = math.floor(lo + TILE_EPS), math.ceil(hi - TILE_EPS)
    return (a, a) if b - a == 1 else None


def _axis(t, size: int, wrap: str, tile):
    """Two texel indices and the weight of the second one, for texel coordinates ``t``; ``tile``: first and last copy
    of the image to take them from (numbers, or arrays with one per coordinate), or None for any."""
    i = np.floor(t - 0.5)
    f = (t - 0.5 - i).astype(np.float32)
    i = i.astype(np.int64)
    j = i + 1
    if wrap == "clamp":
        return np.clip(i, 0, size - 1), np.clip(j, 0, size - 1), f
    if tile is not None:
        i, j = (np.clip(v, tile[0] * size, tile[1] * size + size - 1) for v in (i, j))
    if wrap == "mirror":
        i, j = i % (2 * size), j % (2 * size)
        return np.minimum(i, 2 * size - 1 - i), np.minimum(j, 2 * size - 1 - j), f
    return i % size, j % size, f


def _blend(image: np.ndarray, u, v, wrap: tuple, tile: tuple) -> np.ndarray:
    """Bilinear values (n, channels) of ``image`` at ``u``, ``v``."""
    h, w = image.shape[:2]
    flat = image.reshape(-1, image.shape[2])
    c0, c1, fx = _axis(u * w, w, wrap[0], tile[0])
    # row = (1 - v) * height; the rows of tile [n, n+1] in v are those of tile -n
    r0, r1, fy = _axis((1.0 - v) * h, h, wrap[1], None if tile[1] is None else (-tile[1][1], -tile[1][0]))
    fx, fy = fx[:, None], fy[:, None]
    top = flat[r0 * w + c0] * (1 - fx) + flat[r0 * w + c1] * fx
    bottom = flat[r1 * w + c0] * (1 - fx) + flat[r1 * w + c1] * fx
    return top * (1 - fy) + bottom * fy


class Look:
    """The printed colours of a mesh: what ``page_artwork`` lays out on the sheets and ``bake.bake`` repaints.

    ``materials``: entries as in ``uv_source.json``; ``fmt``: suffix of the source file, such as ".glb";
    ``faces``: face -> (material, uv (3, 2) or None, colors (3, 4) or None); ``open_image(rel)``: path of an image
    file, or None. Images are read when a face needs them. Faces that are left out, and faces without UVs, colors
    and base_color, are blank paper.
    """

    def __init__(self, materials: list[dict], fmt: str, faces: dict, open_image):
        self.materials, self.fmt, self.open_image = materials, fmt.lower(), open_image
        self.faces: dict[int, tuple] = {}
        for f, (material, uv, colors) in faces.items():
            if uv is None and colors is None and materials[material].get("base_color") is None:
                continue
            if colors is not None:
                colors = np.clip(np.asarray(colors, dtype=float), 0.0, 1.0)
                if colors.shape[1] == 3:
                    colors = np.hstack([colors, np.ones((3, 1))])
                if (colors == 1.0).all() and self.fmt in (".glb", ".gltf"):
                    colors = None                 # a factor of 1
            self.faces[int(f)] = (int(material), None if uv is None else np.asarray(uv, dtype=float), colors)
        self._textures: dict[str, _Texture] = {}
        self._arrays = None

    def texture(self, material: int, uv: bool = True, tinted: bool = False) -> _Texture:
        """The material as faces with or without UVs show it; entries with the same content share one."""
        m = self.materials[material]
        if not uv:                                # no place in the image, so it does not matter if there is one
            m = {k: v for k, v in m.items() if k not in ("image", "missing_image")}
        key = json.dumps([m, tinted], sort_keys=True)
        if key not in self._textures:
            self._textures[key] = _Texture(self.open_image, m, self.fmt, tinted)
        return self._textures[key]

    def surface(self, face: int) -> tuple | None:
        """(texture, uv, colors or None) of a face, None for blank paper."""
        if face not in self.faces:
            return None
        material, uv, colors = self.faces[face]
        return (self.texture(material, uv is not None, colors is not None),
                np.zeros((3, 2)) if uv is None else uv, colors)

    def colours(self, face, bary, texels=1.0) -> np.ndarray:
        """Printed colours, uint8 RGB (n, 3), at barycentric positions ``bary`` (n, 3) of ``face`` (one or n of them),
        averaged over ``texels`` x ``texels`` source texels (one value or n)."""
        bary = np.asarray(bary, dtype=float).reshape(-1, 3)
        n = len(bary)
        face, texels = np.broadcast_to(face, n), np.broadcast_to(np.asarray(texels, dtype=float), n)
        out = np.full((n, 3), 255, np.uint8)
        if self._arrays is None:
            self._arrays = self._gather()
        row, textures, which, corners, tints, tiles = self._arrays
        at = np.full(n, -1)
        known = (face >= 0) & (face < len(row))
        at[known] = row[face[known]]
        for g in np.unique(which[at[at >= 0]]).tolist():
            tex, mine = textures[g], np.nonzero((at >= 0) & (which[at] == g))[0]
            if tex.flat and not tex.tints:
                out[mine] = tex.levels[0][0, 0]
                continue
            # the same choice as ``level_for`` with an equal squeeze in every direction
            t = np.maximum(texels[mine], 1.0)
            k = np.minimum(np.floor(np.log2(t)), math.ceil(math.log2(max(tex.levels[0].shape[:2])))).astype(np.int64)
            m = np.clip(np.ceil(t / 2.0 ** k - 1e-6), 1, MAX_SUBSAMPLES).astype(np.int64)
            plan = k * (MAX_SUBSAMPLES + 1) + m
            for step in np.unique(plan).tolist():
                idx = mine[plan == step]
                for s in range(0, len(idx), CHUNK):
                    i = idx[s:s + CHUNK]
                    r = at[i]
                    out[i] = _shade(tex, *divmod(step, MAX_SUBSAMPLES + 1), corners[r], tiles[r],
                                    tints[r] if tex.tints else None, bary[i], texels[i])
        return out

    def _gather(self):
        """The faces as arrays: row of each face (-1: blank), textures, and per row texture, UVs, colours and tiles."""
        ids = sorted(self.faces)
        row = np.full(ids[-1] + 1 if ids else 0, -1)
        row[ids] = np.arange(len(ids))
        textures: list[_Texture] = []
        number: dict[int, int] = {}
        which = np.zeros(len(ids), np.int64)
        corners, tints = np.zeros((len(ids), 3, 2)), np.ones((len(ids), 3, 4))
        tiles = np.empty((len(ids), 2, 2), np.int64)
        tiles[:] = (-FAR_TILE, FAR_TILE)
        for r, f in enumerate(ids):
            tex, corners[r], colors = self.surface(f)
            if id(tex) not in number:
                number[id(tex)] = len(textures)
                textures.append(tex)
            which[r] = number[id(tex)]
            if colors is not None:
                tints[r] = colors
            for ax in range(2):
                tile = _tile_of(corners[r, :, ax].min(), corners[r, :, ax].max())
                if tile is not None:
                    tiles[r, ax] = tile
        return row, textures, which, corners, tints, tiles


def _shade(tex: _Texture, k: int, m: int, corners, tiles, tints, bary, texels) -> np.ndarray:
    """RGB (n, 3) uint8 at ``bary`` from level ``k`` with ``m`` x ``m`` samples; one row of every array per position."""
    if tints is not None:
        tints = np.einsum("ni,nic->nc", bary, tints)
        if tex.flat:
            return tex.tint(None, tints)
    uv = np.einsum("ni,nic->nc", bary, corners)
    image = tex.level(k)
    h, w = tex.levels[0].shape[:2]
    tile = tuple((tiles[:, ax, 0], tiles[:, ax, 1]) for ax in range(2))
    total = np.zeros((len(uv), image.shape[2]), np.float32)
    steps = (np.arange(m) + 0.5) / m - 0.5
    for dy in steps:
        for dx in steps:
            total += _blend(image, uv[:, 0] + dx * texels / w, uv[:, 1] + dy * texels / h, tex.wrap, tile)
    return _finish(tex, total / (m * m), tints)


def _finish(tex: _Texture, shown: np.ndarray, tints) -> np.ndarray:
    if tints is not None:
        return tex.tint(shown, tints)
    return np.floor(shown + 0.5).clip(0, 255).astype(np.uint8)


class _FaceMap:
    """Colours of one face as a function of the sheet position in pixels (x right, y down)."""

    def __init__(self, texture: _Texture, Q: np.ndarray, uv: np.ndarray, colors: np.ndarray | None = None):
        """``Q``: the face's corners on the sheet; ``uv`` and ``colors``: the same corners in the image, and their colours."""
        self.texture, self.q0, self.uv0 = texture, Q[0], uv[0]
        to_bary = np.linalg.inv(np.stack([Q[1] - Q[0], Q[2] - Q[0]], 1))
        self.to_bary, self.colors = to_bary, colors if colors is not None and texture.tints else None
        self.J = J = np.stack([uv[1] - uv[0], uv[2] - uv[0]], 1) @ to_bary
        h, w = texture.levels[0].shape[:2]
        # texels per printed pixel, in the direction where the image is squeezed least and most
        big, small = np.linalg.svd(J * np.array([[w], [h]]), compute_uv=False)
        k, self.sub = texture.level_for(big, small)
        self.image = texture.level(k)
        self.tile = tuple(_tile_of(lo, hi) for lo, hi in zip(uv.min(0), uv.max(0)))

    def _tints(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Vertex colours (n, 4); beside the face, where the bleed samples, those of its border."""
        X, Y = x - self.q0[0], y - self.q0[1]
        b1, b2 = (np.maximum(row[0] * X + row[1] * Y, 0.0) for row in self.to_bary)
        b0 = np.maximum(1.0 - b1 - b2, 0.0)
        return (np.stack([b0, b1, b2], 1) / (b0 + b1 + b2)[:, None]) @ self.colors

    def __call__(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """RGB (n, 3) uint8 at sheet positions ``x``, ``y`` (pixel centres are at +0.5)."""
        tints = None if self.colors is None else self._tints(x, y)
        if self.texture.flat:
            return np.broadcast_to(self.image[0, 0], (len(x), 3)) if tints is None else self.texture.tint(None, tints)
        total = np.zeros((len(x), self.image.shape[2]), np.float32)
        steps = (np.arange(self.sub) + 0.5) / self.sub - 0.5
        for dy in steps:
            for dx in steps:
                X, Y = x + dx - self.q0[0], y + dy - self.q0[1]
                total += _blend(self.image, self.uv0[0] + self.J[0, 0] * X + self.J[0, 1] * Y,
                                self.uv0[1] + self.J[1, 0] * X + self.J[1, 1] * Y, self.texture.wrap, self.tile)
        return _finish(self.texture, total / (self.sub * self.sub), tints)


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

    used: list[tuple[int, _Texture]] = []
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
            surface = source.look.surface(tri["face"])
            if surface is not None:
                texture, uv, colors = surface
                material = source.look.faces[tri["face"]][0]
                if texture.warning and (material, texture) not in used:
                    used.append((material, texture))
                colour_of = _FaceMap(texture, Q, uv, colors)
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
    for _, texture in sorted(used, key=lambda u: u[0]):
        if texture.warning not in warnings:      # glTF primitives that share a material have an entry each
            warnings.append(texture.warning)
    return sheet.image(), warnings


def page_artwork(paths, unfold: dict, layout: dict, page_number: int, dpi: float, bleed_mm: float):
    """The artwork of one sheet as an RGBA image, transparent where there is none; None for a sheet without any.

    The image starts at the lower left corner of the sheet and one pixel is 25.4 / dpi mm (``sheet_pixels``).
    Raises NO_UV when the project has no usable UVs or colours.
    """
    return page_artwork_report(Source(paths), unfold, layout, page_number, dpi, bleed_mm)[0]
