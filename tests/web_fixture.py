"""Serve an isolated paper index for browser tests."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from atlas.discovery import save_digest
from atlas.library import store
from atlas.web import create_app


def recommendations(title):
    return dict(
        date="2026-06-15",
        items=[
            dict(
                title=title,
                authors=[f"Researcher {i}" for i in range(1, 13)],
                summary="Forest observations. " * 38 + "Final result.",
                source="cs.LG",
                url="https://arxiv.org/abs/2606.12345",
                tier="Core",
                hits=["forest"],
            )
        ],
        errors=[],
        total=20,
    )


def seed(home):
    save_digest(home, recommendations("Earlier forest study"))
    store(home / "active.json", ["a", "b"])
    pdf = home / "paper.pdf"
    Image.new("RGB", (200, 120), "white").save(pdf, "PDF")
    store(
        home / "settings.json",
        dict(
            model="Test model", endpoint="https://example.org/v1", MinerU=sys.executable
        ),
    )
    folder = home / "papers/a"
    store(
        folder / "paper.json",
        dict(
            id="a",
            fingerprint="abc",
            date_source="Test",
            title="Measuring forest cover",
            author="Zhou",
            first="2025-02-10",
            topics=["Ecology"],
            collections=["Forest"],
            abstract="Clouds affect these observations.",
            doi="10.1234/demo",
            path=str(pdf),
            fields={"Methods": ["satellite", "data"]},
            mode="Reviewed",
            links={"b": "title"},
        ),
    )
    store(
        home / "papers/b/paper.json",
        dict(
            id="b",
            title="Ocean temperature",
            author="Avery",
            review_signal="Survey",
            first="2020",
            topics=["Climate"],
            abstract="Sea surface monitoring.",
        ),
    )
    store(
        folder / "review.md",
        "# Forest review\n\n## Findings\n\n[Ocean](../b/review.md)",
    )
    picture = home / "chart.png"
    Image.new("RGB", (1700, 1100), "teal").save(picture)
    deck = Presentation()
    deck.slide_width = Inches(13 + 1 / 3)
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.shapes.add_textbox(0, 0, Inches(6), Inches(1)).text = "Forest coverage"
    slide.shapes.add_picture(str(picture), Inches(1), Inches(1), width=Inches(6))
    deck.save(folder / "slides.pptx")


QUOTE = "Clouds affect these observations."


def reply(cfg, token, message):
    if "## PDF page 1" in message:
        return json.dumps(
            dict(
                sections=[
                    dict(heading=h, text="Generated " + h, quote=QUOTE, page=1)
                    for h in ("Methods", "Results")
                ]
            )
        )
    return json.dumps(
        dict(
            slides=[
                dict(
                    headline="New forest findings",
                    points=[
                        dict(
                            section=1,
                            label="Observation",
                            text="The estimates depend on visibility.",
                        )
                    ],
                )
            ]
        )
    )


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        seed(Path(temp))
        with (
            patch(
                "atlas.discovery.digest",
                return_value=recommendations("Updated forest study"),
            ),
            patch("atlas.batch.evidence", return_value=["## PDF page 1\n" + QUOTE]),
            patch("atlas.review.complete", reply),
            patch(
                "atlas.review.model_ids", return_value=["Test model", "Preview model"]
            ),
        ):
            uvicorn.run(create_app(Path(temp)), host="127.0.0.1", port=5317)
