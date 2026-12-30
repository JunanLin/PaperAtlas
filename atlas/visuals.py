"""Render vector and raster content together. Coordinates use fractions from top left."""

import re
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdf
import pypdfium2.raw as raw

PDF_ERRORS = (pdf.PdfiumError, OSError, ValueError, IndexError, OverflowError)


def visual(p, index):
    try:
        return _visual(p, index)
    except PDF_ERRORS:
        if not p.get("briefing"):
            raise


def _visual(p, index):
    source = p.get("media", {}).get(str(index))
    if source:
        from PIL import Image

        try:
            data = Path(source["path"]).read_bytes()
            with Image.open(BytesIO(data)) as img:
                img.verify()
                return BytesIO(data), img.width / img.height, None
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    spec = p.get("visuals", {}).get(str(index))
    if not spec and (p.get("groups") or index != 2 or not p.get("path")):
        return
    with pdf.PdfDocument(p["path"]) as doc:
        if not spec:
            for n in range(min(len(doc), 18)):
                page = doc[n]
                text = page.get_textpage()
                raw = text.get_text_range()
                for match in re.finditer(r"(?m)^\s*(?:FIG\.|Figure)\s+\d+[.: ]", raw):
                    x, _, _, y = text.get_charbox(match.end() - 3, loose=True)
                    y = 1 - y / page.get_height()
                    if not 0.22 < y < 0.62:
                        continue
                    left = 0.51 if x > page.get_width() / 2 else 0.065
                    right = 0.94 if left > 0.5 else 0.49
                    above = text.get_text_bounded(
                        left * page.get_width(),
                        0.93 * page.get_height(),
                        right * page.get_width(),
                        (1 - y + 0.01) * page.get_height(),
                    )
                    if len(above) > 380 or len(above) < 3:
                        continue
                    spec = [n + 1, left, 0.06, right, y - 0.006]
                    break
                if spec:
                    break
        if not spec:
            return
        num, *rect = spec
        page = doc[num - 1]
        w, h = page.get_size()
        left, top, right, bottom = rect
        scale = min(4, 2400 / max(w * (right - left), h * (bottom - top)))
        crop = page.render(
            scale=scale, crop=(w * left, h * (1 - bottom), w * (1 - right), h * top)
        ).to_pil()
        buf = BytesIO()
        crop.save(buf, "PNG")
        return buf, crop.width / crop.height, num


def packet(p, folder, progress):
    import pdfplumber

    from .library import store

    folder.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(p["path"]) as source, pdf.PdfDocument(p["path"]) as doc:
        for n, page in enumerate(source.pages):
            progress(f"Preserving layout · page {n + 1} of {len(doc)}")
            name = f"page-{n + 1:03}"
            doc[n].render(scale=1.85).to_pil().save(folder / (name + ".png"))
            store(
                folder / (name + ".json"),
                dict(
                    layout=page.extract_text(layout=True), tables=page.extract_tables()
                ),
            )
            page.close()
    return "Layout pages and candidate tables saved locally."


LABEL = re.compile(r"(fig(?:ure)?\.?|table)\s*([A-Z]?\d{1,3}|[IVX]+)\b", re.I)
CAPTION = re.compile(
    r"^[ \t]*" + LABEL.pattern + r"[ \t]*(?:[.:|–—]|\r?$)", re.I | re.M
)


def canonical(label):
    m = LABEL.fullmatch(str(label).strip().rstrip(".:|").strip())
    if m:
        return ("Table " if m[1].lower() == "table" else "Figure ") + m[2].upper()


def catalog(path):
    try:
        return _catalog(path)
    except PDF_ERRORS:
        return {}


def _catalog(path):
    """Read caption identities and locations once, independent of model page guesses."""
    found = {}
    duplicates = set()
    if not path or not Path(path).is_file():
        return found
    with pdf.PdfDocument(path) as doc:
        for n, page in enumerate(doc, 1):
            text = page.get_textpage()
            try:
                content = text.get_text_range()
                for m in CAPTION.finditer(content):
                    index = raw.FPDFText_GetCharIndexFromTextIndex(text, m.start(1))
                    if index < 0:
                        continue
                    x, _, _, y = text.get_charbox(index)
                    w, h = page.get_size()
                    if x > w * 0.72 or not 0 < y < h:
                        continue
                    name = canonical(m[1] + m[2])
                    if name in found:
                        duplicates.add(name)
                        continue
                    caption = " ".join(content[m.end() : m.end() + 240].split())
                    found[name] = dict(
                        page=n, x=x / w, y=1 - y / h, caption=caption[:145]
                    )
            finally:
                text.close()
                page.close()
    return {k: v for k, v in found.items() if k not in duplicates}


def _bounds(page, name, item, peers):
    """Use caption anchors, prose and gutters, preserving whitespace between panels."""
    w, h = page.get_size()
    img = (
        page.render(scale=min(1, 1200 / max(w, h)))
        .to_pil()
        .convert("L")
        .point(lambda c: 255 if c < 215 else 0)
    )
    width, height = img.size
    x, y = round(item["x"] * width), round(item["y"] * height)
    table = name.startswith("Table")
    left, right = 0, width
    top, bottom = int(height * 0.055), int(height * 0.945)
    if table:
        top = y + 9
    else:
        bottom = y - 3
    if bottom - top < 36:
        return
    # Determine whether the opposite column contains prose. Do not cut a
    # full-width multi-panel plot solely because a gutter runs through it.
    text = page.get_textpage()
    prose = []
    try:
        content = text.get_text_range()
        for m in re.finditer(r"(?m)^[^\r\n]{45,}", content):
            if len(re.findall(r"[a-zA-Z]{3,}", m[0])) < 7:
                continue
            idx = raw.FPDFText_GetCharIndexFromTextIndex(text, m.start())
            if idx >= 0:
                a, _, _, b = text.get_charbox(idx)
                if raw.FPDFText_GetFontSize(text, idx) >= 8.5:
                    prose.append((a / w, round((1 - b / h) * height)))
    finally:
        text.close()
    opposite = [b for a, b in prose if top < b < bottom and a > 0.47]
    if x >= width * 0.48:
        left = width // 2
    elif x < width * 0.23 and (
        len(opposite) >= 4
        or any(v["x"] >= 0.48 and abs(v["y"] - item["y"]) < 0.12 for v in peers)
    ):
        right = width // 2
    for other in peers:
        if not left <= other["x"] * width < right:
            continue
        boundary = round(other["y"] * height)
        if table and boundary > top:
            bottom = min(bottom, boundary - 3)
        if not table and boundary < bottom:
            top = max(top, boundary + 10)
    lines = sorted(
        b for a, b in prose if left <= a * width < right and top <= b < bottom
    )
    runs = [b for a, b in zip(lines, lines[1:]) if 6 <= b - a <= 17]
    if runs:
        if table:
            bottom = min(bottom, runs[0] - 16)
        else:
            top = max(top, runs[-1] + 12)
    if bottom - top < 32:
        return
    band = img.crop((left, top, right, bottom))
    rows = band.getprojection()[1]
    # Keep closely spaced subpanels together. Stop at a clear page break.
    gaps = [m for m in re.finditer(b"\x00{24,}", bytes(rows))]
    if table:
        for m in gaps:
            if m.start() > 38:
                bottom = top + m.start()
                break
    else:
        for m in reversed(gaps):
            if len(rows) - m.end() > 55:
                top += m.end()
                break
    box = img.crop((left, top, right, bottom)).getbbox()
    if not box:
        return
    a, b, c, d = box
    if d - b < 30 or c - a < width * 0.2:
        return
    return [
        item["page"],
        max(left, left + a - 3) / width,
        max(0, top + b - 3) / height,
        min(right, left + c + 3) / width,
        min(bottom, top + d + 3) / height,
    ]


def locate(path, labels, inventory=None):
    try:
        return _locate(path, labels, inventory)
    except PDF_ERRORS:
        return {}


def _locate(path, labels, inventory=None):
    if not labels:
        return {}
    if inventory is None:
        inventory = catalog(path)
    result = {}
    with pdf.PdfDocument(path) as doc:
        for slot, pair in labels.items():
            if not isinstance(pair, list) or len(pair) != 2:
                continue
            name = canonical(pair[1])
            item = inventory.get(name)
            if not item or item["page"] != pair[0]:
                continue
            peers = [
                v
                for v in inventory.values()
                if v is not item and v["page"] == item["page"]
            ]
            page = doc[item["page"] - 1]
            try:
                try:
                    rect = _bounds(page, name, item, peers)
                except PDF_ERRORS:
                    continue
                if rect:
                    result[slot] = rect
            finally:
                page.close()
    return result
