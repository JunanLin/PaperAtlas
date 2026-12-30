from atlas.discovery import save_date
from atlas.library import read
from atlas.review import prompt


def test_markdown_coverage():
    p = {"title": "Test"}
    body = [
        "## PDF page 1\n" + "abc " * 12000 + "Final observation",
        "## PDF page 2\nNext page",
    ]
    assert "Final observation" in prompt(p, body)
    full = prompt(p, body, {"full_markdown": True})
    assert "Final observation" in full and full.endswith("Next page")


def test_manual_metadata(tmp_path):
    p = {"id": "ABC", "first": "2020-11", "date_source": "Manual"}
    save_date(tmp_path, p)
    assert read(tmp_path / "papers" / "ABC" / "paper.json") == p


def test_bio_links():
    from atlas.discovery import bio_url

    for doi in ["10.64898/2026.12.21.775832", "10.1101/2024.01.01.123456"]:
        expected = f"https://www.biorxiv.org/content/{doi}v1"
        assert (
            bio_url(doi)
            == bio_url("https://doi.org/" + doi)
            == bio_url(expected)
            == expected
        )


def test_edited_external_source(tmp_path, monkeypatch):
    import pytest

    from atlas import engines
    from atlas.source import evidence, source_file

    raw = tmp_path / "original.md"
    raw.write_text("original")
    linked = tmp_path / "original.linked.md"
    monkeypatch.setattr(engines, "external", lambda *args: (raw, ["original"]))
    p = {"page_count": 1, "title": "Test"}
    cfg = {"extractor": "MinerU"}
    linked.write_text(
        "## PDF page 1\n\n[Original page image](private.png)\n\nBefore edit"
    )
    assert "Before edit" in prompt(p, evidence(p, tmp_path, cfg), cfg)
    assert source_file(p, tmp_path, cfg) == linked
    linked.write_text(linked.read_text().replace("Before edit", "After edit"))
    text = prompt(p, evidence(p, tmp_path, cfg), cfg)
    assert (
        "After edit" in text and "private.png" not in text and "Before edit" not in text
    )
    linked.write_text("## PDF page 2\nMissing page")
    with pytest.raises(ValueError):
        evidence(p, tmp_path, cfg)


def test_missing_mineru(tmp_path):
    import pytest

    from atlas.source import evidence

    with pytest.raises(ValueError, match="mineru-kit"):
        evidence({}, tmp_path, {})


def test_review_focus():
    text = prompt({"title": "Sample"}, ["Body"])
    assert (
        "sections" in text
        and "exact contiguous" in text
        and "character budget" not in text
    )
    custom = prompt(
        {"title": "Sample"}, ["Body"], {"review_prompt": "Focus on cell pathways."}
    )
    assert "Focus on cell pathways." in custom and "journal-club" not in custom
    assert "sections" in custom and "Body" in custom


def test_comparisons_and_bullets(tmp_path):
    import json

    from pptx import Presentation

    from atlas.decks import write_deck
    from atlas.review import markdown, validate

    quote = "The trial compared both methods."
    data = {
        k: ["First point.\nSecond point.", 1, quote] for k in ("Methods", "Findings")
    }
    data["Comparisons"] = ["Earlier work used more samples.", 1, quote]
    p = dict(
        title="Test",
        author="A",
        first="2026",
        date_source="Manual",
        doi="",
        topics=[],
        links={},
        abstract="",
        **validate(json.dumps(data), [quote]),
    )
    assert markdown(p, {}).count("- First point.\n- Second point.") == 2
    path = tmp_path / "test.pptx"
    write_deck([p], path)
    slides = Presentation(path).slides
    assert len(slides) == 3
    assert any(
        s.text.startswith("Comparisons") for s in slides[0].shapes if s.has_text_frame
    )
    for index in (1, 2):
        assert any(
            s.text == "• First point.\v• Second point."
            for s in slides[index].shapes
            if s.has_text_frame
        )


def test_table_spacing_only():
    import json

    import pytest

    from atlas.review import validate

    table = "<tr><td>0.46</td></tr><tr><td>0.50</td></tr>"
    field = ["Results", 1, table.replace("</tr><tr>", "</tr>\n<tr>")]
    reply = json.dumps(dict(Findings=field, Comparisons=field))
    assert validate(reply, [table])["quotes"]["Findings"] == table
    with pytest.raises(ValueError, match="verbatim"):
        validate(reply, [table.replace("0.50", "0.51")])


def test_dynamic_slides_reuse_and_references(tmp_path, monkeypatch):
    import json

    import pytest
    from pptx import Presentation

    from atlas import review
    from atlas.decks import write_deck

    quote = "The treated cells were compared with controls."
    sections = [
        dict(heading=h, text="Full paragraph.", page=1, quote=quote)
        for h in ["Intervention", "Outcome"]
    ]
    points = [dict(section=1, label="Controls", text="Matched controls")]
    slides = dict(slides=[dict(headline="Study design", points=points)])
    messages = []

    def complete(cfg, key, message):
        messages.append(message)
        return json.dumps(slides)

    monkeypatch.setattr(review, "complete", complete)
    p = dict(
        id="p",
        title="Study",
        doi="",
        first="2022",
        author="Author",
        sections=sections,
        model="original",
        extraction="MinerU",
    )
    p.update(
        review.generate(
            p,
            [],
            dict(
                reuse_review=True,
                endpoint="https://example.org/v1",
                model="new",
                slide_keywords="controls",
            ),
            "",
        )
    )
    assert len(messages) == 1 and "Interests: controls" in messages[0]
    assert p["review_model"] == "original"
    path = tmp_path / "new.pptx"
    write_deck([p], path)
    deck = Presentation(path)
    assert (
        len(deck.slides) == 1
        and quote in deck.slides[0].notes_slide.notes_text_frame.text
    )
    assert any(
        shape.has_text_frame and "Controls" in shape.text
        for shape in deck.slides[0].shapes
    )
    points[0]["section"] = 3
    with pytest.raises(ValueError, match="missing review section"):
        review.make_slides(json.dumps(slides), sections)
    unmatched = review.review_sections(
        json.dumps(dict(sections=sections)), ["Different source."]
    )
    assert all(s["verification"] == "unverified" for s in unmatched)
    assert not review.slide_sections(unmatched)


def test_review_does_not_render_full_pages(tmp_path, monkeypatch):
    from atlas import engines
    from atlas.source import evidence, source_file

    original = tmp_path / "input.md"
    body = ["## PDF page 1\n\nText", "## PDF page 2\n\nMore text"]
    monkeypatch.setattr(engines, "external", lambda *args: (original, body))
    editable = source_file({"page_count": 2}, tmp_path, {})
    assert "Original page image" not in editable.read_text()
    assert not list(tmp_path.rglob("*.png"))
    editable.write_text(
        editable.read_text().replace("More text", "Personal correction")
    )
    assert evidence({"page_count": 2}, tmp_path, {})[1].endswith("Personal correction")
