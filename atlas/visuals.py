"""Render vector and raster content together. Coordinates use fractions from top left."""

import re
from io import BytesIO

import pypdfium2 as pdf


def visual(p, index):
    spec = p.get("visuals", {}).get(str(index))
    if not spec and (index != 2 or not p.get("path")):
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
        img = doc[num - 1].render(scale=2.3).to_pil()
        crop = img.crop(tuple(round(a * b) for a, b in zip(rect, img.size * 2)))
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


def locate(path, labels):
    """Find captioned exhibits in a single-column layout using print whitespace."""
    import pdfplumber

    result = {}
    with pdfplumber.open(path) as source, pdf.PdfDocument(path) as doc:
        for slot in ("0", "1", "2"):
            pair = labels.get(slot)
            if not isinstance(pair, list) or len(pair) != 2:
                continue
            n, name = pair
            if (
                type(n) is not int
                or not 1 <= n <= len(doc)
                or not isinstance(name, str)
                or not re.fullmatch(r"(Figure|Table) [A-Z]?\d+", name)
            ):
                continue
            page = source.pages[n - 1]
            words = page.extract_words(x_tolerance_ratio=0.12)
            tag, number = name.split()
            caption = next(
                (
                    w
                    for w, v in zip(words, words[1:])
                    if w["text"] == tag
                    and v["text"] in (number + ":", number + ".")
                    and (
                        w["x0"] < page.width * 0.24
                        or (
                            tag == "Figure"
                            and 0.49 * page.width <= w["x0"] <= 0.59 * page.width
                        )
                    )
                ),
                None,
            )
            if not caption:
                continue
            img = (
                doc[n - 1]
                .render(scale=1)
                .to_pil()
                .convert("L")
                .point(lambda v: 255 if v < 210 else 0)
            )
            width, height = img.size
            y = round(caption["top"])
            start, end = round(0.065 * height), round(0.94 * height)
            if caption["x0"] >= page.width * 0.49:
                # Isolate a right-column figure before looking for whitespace.
                img.paste(0, (0, 0, int(caption["x0"]) - 2, height))
            if tag == "Figure":
                end = y - 3
                if end - start < 55 or y > height * 0.92:
                    continue
                for r in range(end - 60, start + 12, -1):
                    if not img.crop((0, r - 12, width, r)).getbbox():
                        start = r
                        break
                else:
                    if y > height * 0.6:
                        continue
            else:
                start = y - 4
                for r in range(y + 65, end - 16):
                    if not img.crop((0, r, width, r + 16)).getbbox():
                        end = r
                        break
                else:
                    continue
                # Exclude prose above a ruled table when its top and bottom borders are clear.
                rules = [
                    line["top"]
                    for line in page.lines
                    if line["width"] > width * 0.36 and y < line["top"] < end
                ]
                if rules and max(rules) - min(rules) > 60 and min(rules) - y < 75:
                    start = int(min(rules)) - 4
            if end <= start:
                continue
            bounds = img.crop((0, start, width, end)).getbbox()
            if not bounds:
                continue
            left, top, right, bottom = bounds
            if bottom - top < 42 or right - left < width * 0.28:
                continue
            result[slot] = [
                n,
                max(0, left - 3) / width,
                max(start, start + top - 3) / height,
                min(width, right + 3) / width,
                min(end, start + bottom + 3) / height,
            ]
    return result
