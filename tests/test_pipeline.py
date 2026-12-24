import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from atlas.decks import write_deck
from atlas.discovery import earlier, rank, resolve
from atlas.extract import classify, identifiers, references
from atlas.index import load, scan
from atlas.review import generate, validate


def test_incremental(tmp_path):
    root = tmp_path / "input"
    root.mkdir()
    out = tmp_path / "out"
    cfg = dict(root=str(root), style="Atlantic")

    def add(name):
        Image.new("RGB", (160, 100), "white").save(root / name, "PDF")

    add("One_2019_a.pdf")
    add("One_2019_supplement.pdf")
    assert "1 updated" in scan(out, cfg)
    a = load(out)[0]
    slide = out / "papers" / a["id"] / "slides.pptx"
    assert not slide.exists() and a["mode"] == "Unreviewed"
    record = slide.with_name("paper.json")
    before = record.stat().st_mtime_ns
    assert "0 updated" in scan(out, cfg)
    add("Two_2021_b.pdf")
    assert "1 updated" in scan(out, cfg)
    assert len(load(out)) == 2
    assert before == record.stat().st_mtime_ns
    (root / "One_2019_a.pdf").unlink()
    scan(out, cfg)
    assert len(load(out)) == 1 and record.exists()


def test_decks(tmp_path):
    blank = Presentation()
    blank.slide_width = Inches(13.333)
    blank.slide_height = Inches(7.5)
    template = tmp_path / "theme.pptx"
    blank.save(template)
    p = dict(
        id="A",
        author="Smith",
        title="Test",
        first="2020",
        topics=["Test"],
        mode="Draft",
        doi="",
        fields={k: ["Text", "p. 1"] for k in ["Contribution", "Approach", "Findings"]},
    )
    out = tmp_path / "combined.pptx"
    write_deck([p, dict(p, title="Second")], out, master=template)
    slides = Presentation(out).slides
    assert len(slides) == 6 and slides[3].shapes[2].text.startswith("Second")
    with pytest.raises(ValueError):
        write_deck([p], tmp_path / "bad.pptx", master=out)


def test_graph():
    p = dict(
        id="A",
        doi="",
        url="",
        extra="arXiv:1909.08925",
        year="2021",
        date="2021-02-15",
        title="Quantum computing for electronic structure",
        abstract="",
        collections=[],
    )
    identifiers(p, [])
    assert p["first"] == "2019-09"
    assert "Quantum computing for chemistry" in classify(p)
    assert references({"id": "B"}, ["text " * 100 + "arXiv:1909.08925"], [p]) == {
        "A": "arXiv match"
    }
    earlier(p, "2019-09-19", "arXiv")
    earlier(p, "2020-01-01", "journal")
    assert p["first"] == "2019-09-19"


def test_resolve(monkeypatch):
    class Response:
        def json(self):
            return dict(
                locations=[dict(landing_page_url="https://arxiv.org/abs/1909.08925")],
                publication_date="2021-09-01",
            )

        content = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1909.08925v2</id><published>2019-09-19T00:00:00Z</published></entry></feed>'

    monkeypatch.setattr("atlas.discovery.fetch", lambda url: Response())
    monkeypatch.setattr("atlas.discovery.time.sleep", lambda x: None)
    assert (
        resolve(dict(doi="10.0000/example", arxiv="", first="2021"))["first"]
        == "2019-09-19"
    )


def test_recommendations():
    rows = [
        dict(title=f"{k} number {i}", summary="")
        for k in ("core", "side", "new")
        for i in range(9)
    ]
    r = rank(rows, [rows[0]], dict(Core="core", Adjacent="side", Explore="new"))
    assert (
        len(r) == 12
        and r[-1]["tier"] == "Explore"
        and rows[0]["title"] not in [x["title"] for x in r]
    )


def test_model():
    quote = "A specific observation from the PDF."
    reply = json.dumps(
        dict(Approach=["Example", 1, quote], Findings=["Observation", 1, quote])
    )
    with pytest.raises(ValueError):
        validate(reply, ["Wrong text"])
    with pytest.raises(ValueError):
        generate({}, [], dict(endpoint="http://example.com/v1"), "")

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert self.headers["Authorization"] == "Bearer test"
            assert (
                quote in self.rfile.read(int(self.headers["Content-Length"])).decode()
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps({"choices": [{"message": {"content": reply}}]}).encode()
            )

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.handle_request, daemon=True)
        thread.start()
        data = generate(
            dict(title="Test"),
            [quote],
            dict(endpoint=f"http://127.0.0.1:{server.server_port}/v1", model="demo"),
            "test",
        )
        assert data["fields"]["Methods"][1] == "PDF p. 1"


def test_persistence(tmp_path):
    from atlas.library import read, store

    path = tmp_path / "selection.json"
    store(path, "ABC")
    assert read(path) == "ABC"
