from atlas.map import day
from atlas.review import prompt


def test_precision():
    assert (day("2024-03-01") - day("2024-02-28")).days == 2
    assert day("2025-03").day == 15
    assert day("2025").month == 7
    assert day("") is None and day("2025-02-30") is None


def test_prompt_inspection():
    paper = dict(title="Example title")
    text = prompt(
        paper,
        ["page one", "page two"],
        {"guidance": "Compare units", "token": "not-for-model"},
    )
    assert "Compare units" in text and "not-for-model" not in text
    assert "PDF 2: page two" in text
