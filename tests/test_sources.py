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
    for key in [
        "Contribution",
        "Comparisons",
        "Methods",
        "Data or systems",
        "Findings",
        "Limitations",
    ]:
        assert key + " (" in text
    assert "164 characters" not in text
    assert "Never substitute computer hardware" in text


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
