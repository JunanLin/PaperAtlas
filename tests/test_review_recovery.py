import json

import pytest

from atlas import batch, review
from atlas.library import read, store

QUOTE = "The measurement used a calibrated reference."
WRONG = "This sentence is absent from the source document."
BODY = ["Some introductory text.", "Other material.", QUOTE]
SLIDES = json.dumps(
    {
        "slides": [
            {
                "headline": "Design",
                "points": [
                    {
                        "section": 1,
                        "label": "Control",
                        "text": "A calibrated reference.",
                    }
                ],
            }
        ]
    }
)


def section(quote, page=1):
    return dict(
        heading="Methods", text="Review text for " + str(quote), quote=quote, page=page
    )


def test_recover_only_unique_nearby_passages():
    def check(pages, page):
        return review.check_evidence(section(QUOTE, page), pages)

    assert check([QUOTE, QUOTE], 1)["verification"] == "exact"
    assert check(BODY, 1)["page"] == 3
    assert check(BODY[::-1], 3)["page"] == 1
    assert check([QUOTE, "A different page", QUOTE], 2)["verification"] == "unverified"
    assert check([""] + BODY, 1)["verification"] == "unverified"
    for invalid in [None, True, 0, -1, 4]:
        assert check(BODY, invalid)["verification"] == "unverified"
    for invalid in [None, [], "tiny", "x" * 321]:
        assert (
            review.check_evidence(section(invalid), BODY)["verification"]
            == "unverified"
        )


@pytest.fixture
def run(tmp_path, monkeypatch):
    p = dict(
        id="demo",
        title="Synthetic",
        mode="Unreviewed",
        first="2024",
        author="A",
        abstract="",
        doi="",
        topics=[],
        date_source="Manual",
        fields={},
        links={},
        fingerprint="one",
    )
    store(tmp_path / "papers/demo/paper.json", p)
    cfg = dict(model="test", endpoint="https://example.org/v1", style="Atlantic")
    monkeypatch.setattr(batch, "evidence", lambda *args: BODY)

    def execute(*responses, reuse=False):
        messages = []

        def complete(cfg, key, message):
            messages.append(message)
            return responses[len(messages) - 1]

        monkeypatch.setattr(review, "complete", complete)
        paper = review.with_draft(tmp_path, p) if reuse else p
        report = batch.run_batch(
            [paper],
            {},
            tmp_path,
            dict(cfg, reuse_review=reuse),
            "test-key",
            lambda s: None,
            lambda: False,
        )
        assert len(messages) == len(responses)
        return report[0][1], messages

    return execute


def test_filtered_slides_and_raw_output(run, tmp_path):
    raw = json.dumps(dict(sections=[section(WRONG), section(QUOTE)]))
    status, messages = run(raw, SLIDES)
    assert status == "Saved · 1 unverified"
    assert WRONG not in messages[1] and QUOTE in messages[1]
    folder = tmp_path / "papers/demo"
    saved = read(folder / "paper.json")
    assert saved["fields"]["0.0"][1] == "PDF p. 3"
    assert len(saved["sections"]) == 2
    assert not review.draft_path(tmp_path, saved).exists()
    text = (folder / "review.md").read_text()
    assert WRONG in text and "Unverified" in text and "corrected from p. 1" in text
    assert next((tmp_path / "runs").rglob("demo.review.txt")).read_text() == raw
    assert next((tmp_path / "runs").rglob("demo.slides.txt")).read_text() == SLIDES


def test_all_unverified_preserves_prior_deck(run, tmp_path):
    folder = tmp_path / "papers/demo"
    store(folder / "slides.pptx", "prior deck")
    status, _ = run(json.dumps(dict(sections=[section(WRONG), section(None)])))
    assert "No quotations verified" in status
    assert (folder / "slides.pptx").read_text() == "prior deck"
    draft = read(tmp_path / "drafts/demo/one.json")
    assert len(draft["sections"]) == 2
    assert not review.slide_sections(draft["sections"])


def test_bad_json_survives_and_slide_retry_skips_paper(run, tmp_path):
    run("incomplete {")
    assert (
        next((tmp_path / "runs").rglob("demo.review.txt")).read_text() == "incomplete {"
    )
    raw = json.dumps(dict(sections=[section(WRONG), section(QUOTE)]))
    status, _ = run(raw, "bad slides")
    assert "Slide generation failed" in status
    assert (
        next((tmp_path / "runs").rglob("demo.slides.txt")).read_text() == "bad slides"
    )
    assert not review.with_draft(tmp_path, dict(id="demo", fingerprint="other")).get(
        "sections"
    )
    status, messages = run(SLIDES, reuse=True)
    assert status.startswith("Saved")
    assert WRONG not in messages[0] and QUOTE in messages[0]


def test_automatic_import_uses_the_same_filter(tmp_path, monkeypatch):
    from atlas import index

    paper = dict(
        id="new",
        title="Synthetic",
        author="A",
        fingerprint="durable",
        doi="",
        year="2024",
        date="2024",
        url="",
        extra="",
        collections=[],
        abstract="",
    )
    monkeypatch.setattr(index, "inventory", lambda root: [paper])
    monkeypatch.setattr(index, "pages", lambda *args: BODY)
    monkeypatch.setattr(index, "evidence", lambda *args: BODY)
    replies = iter(
        [json.dumps(dict(sections=[section(QUOTE), section(WRONG)])), SLIDES]
    )
    monkeypatch.setattr(review, "complete", lambda *args: next(replies))
    cfg = dict(
        root=str(tmp_path),
        auto=True,
        MinerU=__file__,
        endpoint="https://example.org/v1",
        model="demo",
        style="Atlantic",
    )
    index.scan(tmp_path, cfg)
    saved = index.load(tmp_path)[0]
    assert saved["fields"]["0.0"][1] == "PDF p. 3"
    assert saved["sections"][1]["verification"] == "unverified"
    assert not review.draft_path(tmp_path, saved).exists()
    assert len(list((tmp_path / "runs").rglob("new.*.txt"))) == 2
