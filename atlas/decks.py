"""Render every selection from structured data. Never concatenate OOXML zip parts."""

import os
import re
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.util import Inches, Pt

from .extract import review_fields
from .visuals import visual

STYLES = {
    "Atlantic": ("FFFFFF", "102D39", "007667", "Arial"),
    "Midnight": ("FFFFFF", "262629", "BA4800", "Arial"),
    "Folio": ("FFFFFF", "302923", "984527", "Georgia"),
}


def short(text, limit):
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def write_deck(records, path, style="Atlantic", master=None):
    bg, ink, accent, font = STYLES[style]
    prs = Presentation(str(master)) if master else Presentation()
    if master:
        if len(prs.slides) or abs(prs.slide_width / prs.slide_height - 16 / 9) > 0.015:
            raise ValueError(
                "Choose a widescreen (16:9) .pptx with all content slides removed. Keep your master and layouts."
            )
    else:
        prs.slide_width = Inches(13 + 1 / 3)
        prs.slide_height = Inches(7.5)
    scale = prs.slide_height / Inches(7.5)
    layout = min(
        prs.slide_layouts,
        key=lambda x: (x.name.lower() != "blank", len(x.placeholders)),
    )

    def box(s, x, y, w, h, size, color, bold=False, top=False):
        tx = slide.shapes.add_textbox(
            *[Inches(v * scale) for v in (x, y, w, h)]
        ).text_frame
        tx.word_wrap = True
        tx.auto_size = MSO_AUTO_SIZE.NONE
        tx.margin_top = tx.margin_bottom = tx.margin_left = tx.margin_right = 0
        tx.vertical_anchor = MSO_ANCHOR.TOP if top else MSO_ANCHOR.MIDDLE
        par = tx.paragraphs[0]
        par.text = re.sub(r"[\x00-\x09\x0b-\x1f]", " ", s).replace("\n", "\v")
        par.font.name = font
        par.font.size = Pt(size * scale)
        par.font.bold = bold
        par.font.color.rgb = RGBColor.from_string(color)

    for p in records:
        groups = p.get("groups") or [
            ("Contribution", "Comparisons"),
            ("Methods", "Data or systems"),
            ("Findings", "Limitations"),
        ]
        fields = review_fields(p)
        for index, group in enumerate(groups):
            section = [key for key in group if key in fields]
            if not section:
                continue
            slide = prs.slides.add_slide(layout)
            if not master:
                fill = slide.background.fill
                fill.solid()
                fill.fore_color.rgb = RGBColor.from_string(bg)
            headline = (
                p.get("headlines", {}).get(str(index))
                or fields.get(section[0], [p["title"]])[0]
            )
            box(
                short(headline, 125),
                0.64,
                0.16,
                12.05,
                1.18,
                25
                if len(headline) > 80
                else 27
                if p.get("briefing") and len(headline) > 53
                else 30,
                ink,
                True,
            )
            rule = slide.shapes.add_connector(
                1,
                Inches(0.65 * scale),
                Inches(1.45 * scale),
                Inches(12.65 * scale),
                Inches(1.45 * scale),
            )
            rule.line.color.rgb = RGBColor.from_string(accent)
            if p.get("briefing"):
                slot = str(index)
                notes = [p.get("speaker_notes", {}).get(slot, ""), p["title"], p["doi"]]
                credit = ""
                pic = visual(p, index)
                if pic:
                    stream, ratio, num = pic
                    w = min(6.9, 5.12 * ratio)
                    h = w / ratio
                    slide.shapes.add_picture(
                        stream,
                        *[
                            Inches(v * scale)
                            for v in (3.85 - w / 2, 4.10 - h / 2, w, h)
                        ],
                    )
                    media = p.get("media", {}).get(slot, {})
                    origin = f"PDF p. {num}" if num else media["credit"]
                    credit = f"{p['figure_labels'][slot]} · {origin}"
                    notes.append(credit + " · Check reuse rights")
                    if not num:
                        notes.append(media["url"])
                for n, k in enumerate(section):
                    t, source = fields[k]
                    label = p["labels"][k]
                    if pic:
                        x, width = 7.65, 5.10
                        y = 1.78 + 2.46 * n if len(section) > 1 else 2.77
                        height = 1.88
                        size = 17 if len(t) <= 155 else 15 if len(t) <= 200 else 13
                    else:
                        x, width = (
                            (0.68 + 6.2 * n, 5.63) if len(section) > 1 else (1.36, 10.5)
                        )
                        y, height, size = 2.66, 2.95, 22 if len(t) <= 155 else 18
                    box(
                        label + "   /   " + source,
                        x,
                        y,
                        width,
                        0.38,
                        13 if len(label) > 25 else 14,
                        accent,
                        True,
                    )
                    box(t, x, y + 0.52, width, height, size, ink, top=True)
                    notes.append(f"{label} · {source}\n{t}\n{p['quotes'][k]}")
                footer = "   ·   ".join(
                    v
                    for v in (p["author"], p["first"], credit, short(p["title"], 83))
                    if v
                )
                box(footer, 0.65, 6.87, 12.04, 0.4, 10, ink)
                slide.notes_slide.notes_text_frame.text = "\n\n".join(
                    filter(None, notes)
                )
                continue
            box(
                p["title"]
                + "    ·    "
                + p["doi"]
                + ("    ·    " + p["model"] if p.get("model") else ""),
                0.66,
                6.78,
                11.98,
                0.52,
                9,
                ink,
            )
            notes = []
            pic = visual(p, index)
            if pic:
                stream, ratio, num = pic
                w = min(5.65, 4.25 * ratio)
                h = w / ratio
                slide.shapes.add_picture(
                    stream,
                    *[Inches(x * scale) for x in (3.48 - w / 2, 3.98 - h / 2, w, h)],
                )
                box(
                    f"{p['author']}  ·  PDF p. {num}  ·  Check reuse rights",
                    0.7,
                    6.15,
                    5.8,
                    0.35,
                    11,
                    accent,
                )
            for n, k in enumerate(section):
                t, source = fields.get(k, ("No source selected.", ""))
                x = 6.8 if pic or n else 0.66
                y = (
                    2.15
                    if pic and len(section) == 1
                    else 1.88 + (2.45 * n if pic else 0)
                )
                label = p.get("labels", {}).get(k, k)
                box(label + "   /   " + source, x, y, 5.9, 0.46, 15, accent, True)
                box(
                    t,
                    x,
                    y + 0.5,
                    5.82,
                    1.81 if pic and len(section) > 1 else 3.56,
                    14
                    if len(t) > 190 and pic and len(section) > 1
                    else 16
                    if pic or len(t) > 210
                    else 19,
                    ink,
                )
                notes.append(
                    label
                    + " — "
                    + source
                    + "\n"
                    + t
                    + "\n"
                    + p.get("quotes", {}).get(k, "")
                )
            box(
                p["author"] + "   /   " + p["first"] + "   /   " + p["mode"],
                6.8,
                6.32,
                5.9,
                0.35,
                11,
                accent,
            )
            slide.notes_slide.notes_text_frame.text = (
                p["title"] + "\n\n" + "\n\n".join(notes)
            )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fd:
        tmp = Path(fd.name)
    try:
        prs.save(str(tmp))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
