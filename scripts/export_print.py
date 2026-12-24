"""Export the print files: output/pattern.pdf, output/pattern.svg, output/pattern_pNN.svg.

Geometry comes from ``render_preview.page_primitives`` (one source for the
preview, the SVG and the PDF).  Edge IDs are preview-only and never printed.
With ``settings.artwork: texture`` the model's texture (``artwork.py``) lies under the line work.

Usage: .venv/bin/python scripts/export_print.py <name>
"""
from __future__ import annotations

import argparse
import base64
import io
import os
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artwork  # noqa: E402
import common  # noqa: E402
import render_preview as rp  # noqa: E402
from common import UnfoldError  # noqa: E402

PT = 72.0 / 25.4
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
FONT_NAME = "DejaVuSans"
FONT_FAMILY = "DejaVu Sans, sans-serif"
ROLE_ORDER = ["flap", "valley", "mountain", "cut", "label_island", "label_pair"]


class _SheetImage:
    """The artwork of one sheet, encoded once for the SVG files and once for the PDF."""

    def __init__(self, image, dpi: float):
        from PIL import Image
        self.px = image.size
        self.size_mm = tuple(n * 25.4 / dpi for n in image.size)
        colours = Image.fromarray(np.asarray(image)[..., :3])
        mask = image.getchannel("A")
        jobs = [rp._in_thread(self._png, im) for im in (image, colours, mask)]    # zlib runs without the GIL
        svg, rgb, alpha = (job() for job in jobs)
        self.data_uri = "data:image/png;base64," + base64.b64encode(svg).decode("ascii")
        self.rgb, self.alpha = _idat(rgb), _idat(alpha)

    @staticmethod
    def _png(im) -> bytes:
        buf = io.BytesIO()
        im.save(buf, format="PNG", compress_level=6)
        return buf.getvalue()


def _idat(png: bytes) -> bytes:
    """The compressed pixel data of a PNG file."""
    out, at = [], 8
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IDAT":
            out.append(png[at + 8:at + 8 + n])
        at += 12 + n
    return b"".join(out)


def _num(v: float) -> str:
    s = f"{v:.5f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _umask_mode() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, _umask_mode())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# --------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------

def _svg_page_group(prims: list[dict], page: int, H: float, y_offset: float,
                    art: _SheetImage | None = None) -> ET.Element:
    g = ET.Element("g", {"id": f"page-{page}", "data-page": str(page)})
    if y_offset:
        g.set("transform", f"translate(0 {_num(y_offset)})")

    def sy(y):
        return _num(H - y)

    def line_el(parent, p):
        el = ET.SubElement(parent, "line", {
            "x1": _num(p["a"][0]), "y1": sy(p["a"][1]), "x2": _num(p["b"][0]), "y2": sy(p["b"][1]),
            "stroke": p["print_color"], "stroke-width": _num(p["width_mm"]), "stroke-linecap": "butt", "fill": "none"})
        if p["dash"]:
            el.set("stroke-dasharray", " ".join(_num(d) for d in p["dash"]))
        return el

    def text_el(parent, p):
        el = ET.SubElement(parent, "text", {
            "x": _num(p["x"]), "y": sy(p["y"]), "font-size": _num(p["size_mm"]),
            "font-family": FONT_FAMILY, "fill": "#000000"})
        if abs(p["rotation_deg"]) > 1e-9:
            el.set("transform", f"rotate({_num(-p['rotation_deg'])} {_num(p['x'])} {sy(p['y'])})")
        el.text = p["text"]
        return el

    fills = [p for p in prims if p["type"] == "polygon"]
    if fills:
        gf = ET.SubElement(g, "g", {"class": "flap-fill"})
        for p in fills:
            ET.SubElement(gf, "polygon", {
                "points": " ".join(f"{_num(x)},{sy(y)}" for x, y in p["points"]),
                "fill": rp.PRINT_FLAP_FILL, "stroke": "none"})
    if art is not None:
        w, h = art.size_mm
        ga = ET.SubElement(g, "g", {"class": "artwork"})
        ET.SubElement(ga, "image", {
            "x": "0", "y": _num(H - h), "width": _num(w), "height": _num(h), "preserveAspectRatio": "none",
            f"{{{XLINK_NS}}}href": art.data_uri})        # older programs do not read a plain href
        rims, texts = rp.halo_primitives(prims)
        gh = ET.SubElement(g, "g", {"class": "halo", "aria-hidden": "true"})
        for p in rims:
            line_el(gh, dict(p, print_color="#ffffff"))
        for p in texts:                           # as text: whatever font the viewer uses, the rim fits the label
            text_el(gh, p).attrib.update({"fill": "#ffffff", "stroke": "#ffffff", "stroke-linejoin": "round",
                                          "stroke-width": _num(2 * rp.TEXT_HALO_MM)})
    for role in ("flap", "valley", "mountain", "cut", "leader"):
        items = [p for p in prims if p["type"] == "line" and p["role"] == role]
        if items:
            gr = ET.SubElement(g, "g", {"class": role})
            for p in items:
                line_el(gr, p)
    for role in ("label_island", "label_pair"):
        items = [p for p in prims if p["type"] == "text" and p["role"] == role]
        if items:
            gr = ET.SubElement(g, "g", {"class": role})
            for p in items:
                el = text_el(gr, p)
                el.set("data-" + ("island" if role == "label_island" else "pair"), p.get("island") if role == "label_island" else p.get("pair"))
    ruler = [p for p in prims if p["role"] == "ruler"]
    if ruler:
        gr = ET.SubElement(g, "g", {"class": "ruler", "id": f"ruler-50mm-p{page}", "data-page": str(page)})
        for p in ruler:
            (line_el if p["type"] == "line" else text_el)(gr, p)
    legend = [p for p in prims if p["role"] == "legend"]
    flap_legend = [p for p in prims if p["type"] == "polygon" and p.get("legend")]
    if legend or flap_legend:
        gr = ET.SubElement(g, "g", {"class": "legend"})
        # legend swatches stay out of the fill group above (they are in `fills`), draw their fill here too
        for p in legend:
            (line_el if p["type"] == "line" else text_el)(gr, p)
    items = [p for p in prims if p["role"] == "page_label"]
    if items:
        gr = ET.SubElement(g, "g", {"class": "page_label"})
        for p in items:
            text_el(gr, p)
    return g


def _outline(p: dict):
    """The glyph outlines of a text primitive as (operator, points in page mm); quadratics become cubics."""
    path = rp.text_path(p["text"], p["size_mm"], p["x"], p["y"], p["rotation_deg"])
    at = None
    for pts, code in path.iter_segments(curves=True, simplify=False) if path is not None else ():
        pts = np.asarray(pts, float).reshape(-1, 2)
        if code == path.MOVETO:
            yield "M", pts
        elif code == path.LINETO:
            yield "L", pts
        elif code == path.CURVE3:
            yield "C", np.array([at + (pts[0] - at) * 2 / 3, pts[1] + (pts[0] - pts[1]) * 2 / 3, pts[1]])
        elif code == path.CURVE4:
            yield "C", pts
        elif code == path.CLOSEPOLY:
            yield "Z", pts[:0]
            continue
        at = pts[-1]


def _svg_doc(groups: list[ET.Element], W: float, H_total: float) -> bytes:
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)       # declared only in files that use it
    root = ET.Element(f"{{{SVG_NS}}}svg", {
        "width": f"{_num(W)}mm", "height": f"{_num(H_total)}mm", "viewBox": f"0 0 {_num(W)} {_num(H_total)}",
        "version": "1.1"})
    for g in groups:
        root.append(g)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------

def _hex(c: str):
    from reportlab.lib.colors import HexColor
    return HexColor(c)


def _pdf_image(c, name: str, art: _SheetImage) -> None:
    """Draw the sheet image from the lower left corner of the page.

    The compressed pixels of the PNGs go into the PDF as they are (Flate with PNG predictors): lossless and
    about half the size of ``Canvas.drawImage``, which has no predictor.
    """
    from reportlab.pdfbase import pdfdoc

    class Stream(pdfdoc.PDFObject):
        def __init__(self, data, colors, space, smask=None):
            self.data, self.colors, self.space, self.smask = data, colors, space, smask

        def format(self, document):
            s = pdfdoc.PDFStream(content=self.data)
            d = s.dictionary
            d["Type"], d["Subtype"] = pdfdoc.PDFName("XObject"), pdfdoc.PDFName("Image")
            d["Width"], d["Height"] = art.px
            d["ColorSpace"], d["BitsPerComponent"] = pdfdoc.PDFName(self.space), 8
            d["Filter"] = pdfdoc.PDFName("FlateDecode")
            d["DecodeParms"] = pdfdoc.PDFDictionary({
                "Predictor": 15, "Colors": self.colors, "BitsPerComponent": 8, "Columns": art.px[0]})
            if self.smask is not None:
                d["SMask"] = self.smask
            return s.format(document)

    doc = c._doc
    mask = doc.Reference(Stream(art.alpha, 1, "DeviceGray"), doc.getXObjectName(name + "-mask"))
    image = Stream(art.rgb, 3, "DeviceRGB", mask)
    doc.Reference(image, doc.getXObjectName(name))
    doc.addForm(name, image)
    c.saveState()
    c.scale(art.size_mm[0] * PT, art.size_mm[1] * PT)
    c.doForm(name)
    c.restoreState()


def _pdf(path: Path, pages: list[tuple[int, list[dict]]], W: float, H: float, title: str,
         arts: dict[int, _SheetImage] | None = None) -> None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(rp.font_path())))
    c = Canvas(str(path), pagesize=(W * PT, H * PT), pageCompression=1)
    c.setTitle(title)
    c.setAuthor("UNFOLD")
    for number, prims in pages:
        def stroke(p):
            c.setStrokeColor(_hex(p["print_color"]))
            c.setLineWidth(p["width_mm"] * PT)
            c.setLineCap(0)
            c.setDash([d * PT for d in p["dash"]], 0) if p["dash"] else c.setDash([])
            c.line(p["a"][0] * PT, p["a"][1] * PT, p["b"][0] * PT, p["b"][1] * PT)

        c.setFillColor(_hex(rp.PRINT_FLAP_FILL))
        for p in prims:
            if p["type"] == "polygon":
                path_ = c.beginPath()
                (x0, y0), rest = p["points"][0], p["points"][1:]
                path_.moveTo(x0 * PT, y0 * PT)
                for x, y in rest:
                    path_.lineTo(x * PT, y * PT)
                path_.close()
                c.drawPath(path_, stroke=0, fill=1)
        art = (arts or {}).get(number)
        if art is not None:
            _pdf_image(c, f"artwork-{number}", art)
            rims, texts = rp.halo_primitives(prims)
            for p in rims:
                stroke(dict(p, print_color="#ffffff"))
            # outlines, not text: extracting the text of the page must not find every label twice
            c.setDash([])
            c.setFillColor(_hex("#ffffff"))
            c.setStrokeColor(_hex("#ffffff"))
            c.setLineWidth(2 * rp.TEXT_HALO_MM * PT)
            c.setLineJoin(1)
            for p in texts:
                shape = c.beginPath()
                for op, pts in _outline(p):
                    draw = {"M": shape.moveTo, "L": shape.lineTo, "C": shape.curveTo, "Z": shape.close}[op]
                    draw(*(pts * PT).ravel().tolist())
                c.drawPath(shape, stroke=1, fill=1)
            c.setLineJoin(0)
        for role in ("flap", "valley", "mountain", "cut", "leader", "ruler", "legend"):
            for p in prims:
                if p["type"] == "line" and p["role"] == role:
                    stroke(p)
        c.setDash([])
        c.setFillColor(_hex("#000000"))
        for p in prims:
            if p["type"] == "text":
                c.saveState()
                c.translate(p["x"] * PT, p["y"] * PT)
                c.rotate(p["rotation_deg"])
                c.setFont(FONT_NAME, p["size_mm"] * PT)
                c.drawString(0, 0, p["text"])
                c.restoreState()
        c.showPage()
    c.save()


# --------------------------------------------------------------------------
# run
# --------------------------------------------------------------------------

def run(name: str) -> dict:
    paths = common.get_paths(name)
    if not paths.unfold.is_file():
        raise UnfoldError("NOT_UNFOLDED", "work/unfold.json is missing: run /unfold first.", {})
    if not paths.layout.is_file():
        raise UnfoldError("NOT_PACKED", "work/layout.json is missing: run /pack first.", {})
    unfold = common.read_json(paths.unfold)
    layout = common.read_json(paths.layout)
    if paths.normalized.is_file() and unfold.get("mesh_hash") != common.file_hash(paths.normalized):
        raise UnfoldError("MESH_CHANGED", "unfold.json does not match the current normalized.obj (was /prep re-run?): "
                          "re-run /unfold and /pack before exporting.", {})
    if layout.get("unfold_hash") != common.file_hash(paths.unfold) or layout.get("mesh_hash") != unfold.get("mesh_hash"):
        raise UnfoldError("LAYOUT_STALE", "layout.json is older than unfold.json: re-run /pack before exporting.", {})

    W, H = float(layout["paper"]["width_mm"]), float(layout["paper"]["height_mm"])
    numbers = [pg["number"] for pg in layout["pages"]]
    if not numbers:
        raise UnfoldError("NOTHING_TO_EXPORT", "layout.json has no pages.", {})
    active = artwork.active_settings(common.load_state(paths))
    art = rp._Artwork(paths, *active) if active else None        # raises NO_UV before anything is written
    arts: dict[int, _SheetImage] = {}
    missing: list[dict] = []
    warnings: list[dict] = []
    pages: list[tuple[int, list[dict]]] = []
    report: dict = {}
    for n in numbers:
        prims, w = rp.build_page(unfold, layout, n, name, edge_labels=False)
        prims = [p for p in prims if p["role"] != "label_edge"]
        pages.append((n, prims))
        report[n] = rp.label_report(unfold, layout, n, prims)
        warnings += w
        if art is not None:
            image, extra = art.page(unfold, layout, n, art.dpi)
            missing += [x for x in extra if x not in missing]
            if image is not None:
                arts[n] = _SheetImage(image, art.dpi)
    warnings += missing

    out = paths.output
    out.mkdir(parents=True, exist_ok=True)
    files: list[str] = []

    # one sheet per file
    wanted = set()
    for n, prims in pages:
        f = paths.page_svg(n)
        wanted.add(f.name)
        _atomic_write(f, _svg_doc([_svg_page_group(prims, n, H, 0.0, arts.get(n))], W, H))
        files.append(paths.rel(f))
    for old in out.glob("pattern_p*.svg"):
        if old.name not in wanted:
            old.unlink()

    # all pages stacked, page 1 on top
    groups = [_svg_page_group(prims, n, H, k * H, arts.get(n)) for k, (n, prims) in enumerate(pages)]
    _atomic_write(paths.svg, _svg_doc(groups, W, H * len(pages)))
    files.append(paths.rel(paths.svg))

    fd, tmp = tempfile.mkstemp(dir=out, prefix=".pattern.pdf.", suffix=".tmp")
    os.close(fd)
    try:
        _pdf(Path(tmp), pages, W, H, f"{name} - UNFOLD", arts)
        os.chmod(tmp, _umask_mode())
        os.replace(tmp, paths.pdf)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    files.append(paths.rel(paths.pdf))

    files.append(rp.write_labels(paths, layout, report))
    record = paths.work / "export.json"
    if art is None:
        record.unlink(missing_ok=True)
    else:
        common.write_json(record, {
            "version": 1, "layout_hash": common.file_hash(paths.layout),
            "artwork": {"mode": "texture", "dpi": art.dpi, "bleed_mm": art.bleed_mm, "source_hash": art.source.hash}})
        files.append(paths.rel(record))
    unlabeled = [(pid, i) for r in report.values() for pid, q in r["pairs"].items()
                 for i, (ok, on) in enumerate(zip(q["sides"], q["on_page"])) if on and not ok]
    summary = {"pair_sides_unlabeled": len(unlabeled), "pages": len(pages), "paper": layout["paper"]["name"], "size_mm": [W, H],
               "labels_omitted": sum(1 for w in warnings if w["code"] == "LABEL_OMITTED")}
    if art is not None:
        summary["artwork"] = {"mode": "texture", "dpi": art.dpi, "bleed_mm": art.bleed_mm, "pages": len(arts)}
    return {"project": name, "summary": summary, "warnings": warnings, "files": sorted(files)}


def _main(argv: list[str]) -> dict:
    ap = argparse.ArgumentParser(prog="export_print.py", description="Export a printable PDF/SVG.")
    ap.add_argument("name")
    args = ap.parse_args(argv)
    return run(args.name)


main = common.cli("export_print", _main)

if __name__ == "__main__":
    sys.exit(main())
