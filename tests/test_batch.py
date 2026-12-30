from atlas import batch
from atlas.library import read, store


def test_model_comparison():
    cfg = dict(model="abc", endpoint="local")
    p = dict(mode="Source excerpts")
    assert batch.status(p, cfg) == "New"
    p.update(mode="AI draft", model="abc")
    assert batch.status(p, cfg) == "Same model"
    assert batch.status(dict(p, provider="different"), cfg) == "Replace"
    assert batch.status(dict(p, model="other"), cfg) == "Replace"


def test_replacement(tmp_path, monkeypatch):
    p = dict(id="a", title="Test", mode="AI draft", model="old", headlines={"1": "old"})
    folder = tmp_path / "papers" / "a"
    store(folder / "paper.json", p)
    monkeypatch.setattr(batch, "evidence", lambda *args: ["a"])
    monkeypatch.setattr(batch, "generate", lambda *args: {"model": "new"})

    def save(home, p, *args):
        output = home / "papers" / "a"
        store(output / "paper.json", p)
        for name in ["slides.pptx", "review.md"]:
            (output / name).write_text("ok")

    monkeypatch.setattr(batch, "save", save)
    cfg = {"model": "new"}

    def run():
        return batch.run_batch(
            [p], {}, tmp_path, cfg, "", lambda s: None, lambda: False
        )

    assert run() == [("Test", "Saved")]
    new = read(folder / "paper.json")
    assert new["model"] == "new" and "headlines" not in new
    assert read(next((tmp_path / "archive").rglob("paper.json"))) == p

    def fail(*args):
        raise ValueError("invalid quote")

    monkeypatch.setattr(batch, "generate", fail)
    assert (
        "Full review failed" in (message := run()[0][1]) and "invalid quote" in message
    )
    assert read(folder / "paper.json") == new


def test_formula_and_table():
    from atlas.engines import miner_pages

    assert miner_pages(
        [
            dict(type="equation", text="x", page_idx=0),
            dict(type="table", table_body="<table/>", page_idx=1),
        ],
        2,
    ) == ["$$\nx\n$$", "<table/>"]


def test_model_timeout_identifies_stage(tmp_path, monkeypatch):
    import requests

    def expire(*args):
        raise requests.ReadTimeout()

    monkeypatch.setattr(batch, "generate", expire)
    monkeypatch.setattr(batch, "evidence", lambda *args: ["test"])
    report = batch.run_batch(
        [dict(title="Example", id="a")],
        {},
        tmp_path,
        dict(model="test"),
        "",
        lambda msg: None,
        lambda: False,
    )
    assert report[0][1].startswith("Full review timed out")
    timing = read(next((tmp_path / "runs").glob("*.json")))["stage_seconds"][0]
    assert set(timing) == {"PDF extraction", "Full review"}
