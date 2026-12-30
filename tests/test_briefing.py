import json
from io import BytesIO
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from atlas import pmc, review, visuals
from atlas.decks import write_deck


def test_local_artwork_and_notes(tmp_path, monkeypatch):
    path = tmp_path / "test.pdf"
    stream = b"""50 550 450 150 re S
BT /F 11 Tf 50 525 Td (Fig. 1 | Change over time) Tj
0 -100 Td (Table II. Performance by group) Tj ET
50 280 450 120 re S"""
    path.write_bytes(
        b"""%%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F 4 0 R >> >> /Contents 5 0 R >> endobj
4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
5 0 obj << /Length %d >>
stream
"""
        % len(stream)
        + stream
        + b"\nendstream\nendobj\ntrailer << /Root 1 0 R >>\n%%EOF"
    )
    inventory = visuals.catalog(path)
    assert set(inventory) == {"Figure 1", "Table II"}
    sections = [
        dict(
            heading="Change",
            text="See Fig. 1.",
            quote="Measured change over time",
            page=1,
            exhibit=[22, "Fig. 1"],
        )
    ]
    p = dict(
        path=str(path),
        title="Study",
        author="Author",
        first="2026",
        doi="10.1234/sample",
        sections=sections,
    )
    point = dict(section=1, label="Outcome", text="A change over time.")
    calls = []

    def complete(cfg, key, message):
        calls.append(message)
        return json.dumps(
            dict(
                slides=[
                    dict(
                        headline="Change",
                        points=[point],
                        figure=fig,
                        notes="Discuss the outcome.",
                    )
                    for fig in ["Fig. 1", "Table II", "Figure 99", None]
                ]
            )
        )

    monkeypatch.setattr(review, "complete", complete)
    monkeypatch.setattr(
        pmc, "published", lambda *args: (_ for _ in ()).throw(AssertionError())
    )
    p.update(
        review.generate(
            p,
            [],
            dict(
                reuse_review=True,
                model="demo",
                endpoint="https://example.org/v1",
                draft_home=tmp_path,
            ),
            "",
        )
    )
    assert (
        len(calls) == 1
        and "Performance by group" in calls[0]
        and str(path) not in calls[0]
    )
    assert p["figure_labels"] == {"0": "Figure 1", "1": "Table II"}
    assert p["visuals"]["0"][4] < p["visuals"]["1"][2]
    out = tmp_path / "deck.pptx"
    write_deck([p], out)
    deck = Presentation(out)
    assert (
        sum(
            s.shape_type == MSO_SHAPE_TYPE.PICTURE
            for slide in deck.slides
            for s in slide.shapes
        )
        == 2
    )
    assert "Discuss the outcome." in deck.slides[0].notes_slide.notes_text_frame.text
    path.write_bytes(b"bad pdf")
    assert visuals.catalog(path) == {}
    assert visuals.visual(p, 0) is None


def test_published_artwork_checks(tmp_path, monkeypatch):
    png = BytesIO()
    Image.new("RGB", (900, 600), "blue").save(png, "PNG")
    xml = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><article-id pub-id-type="doi">10.1234/test</article-id></article-meta></front>
    <body><fig><label>Fig. 2.</label><caption>Results for the first group</caption><graphic xlink:href="plot"/></fig></body></article>"""
    urls = {
        pmc.IDS: b'{"records":[{"pmcid":"PMC123"}]}',
        pmc.BUCKET: b"<List><Key>PMC123.2/PMC123.2.xml</Key><Key>PMC123.2/plot.png</Key></List>",
        pmc.BUCKET + "PMC123.2/PMC123.2.xml": xml,
        pmc.BUCKET + "PMC123.2/plot.png": png.getvalue(),
    }
    monkeypatch.setattr(pmc, "_fetch", lambda url, *args: urls[url])

    def get(doi="10.1234/test", caption="Results for the first group"):
        return pmc.published(
            doi, {"1": "Figure 2"}, {"Figure 2": dict(caption=caption)}, tmp_path
        )

    media = get()
    assert Path(media["1"]["path"]).read_bytes() == png.getvalue()
    assert visuals.visual(dict(media=media), 1)[1:] == (1.5, None)
    assert not get("10.1234/different")
    assert not get(caption="Unrelated caption here")
    urls[pmc.BUCKET + "PMC123.2/plot.png"] = b"invalid"
    assert not get()

    def offline(*args):
        raise TimeoutError()

    monkeypatch.setattr(pmc, "_fetch", offline)
    assert not get()
