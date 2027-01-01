from fastapi.testclient import TestClient

from atlas.library import store
from atlas.review import draft_path
from atlas.web import create_app


def client(home):
    return TestClient(create_app(home), base_url="http://127.0.0.1")


def test_empty_and_local_only(tmp_path):
    api = client(tmp_path)
    assert api.get("/api/library").json()["papers"] == []
    assert not list(tmp_path.iterdir())
    assert api.get("/api/library", headers={"Host": "example.org"}).status_code == 400
    assert (
        api.get("/api/library", headers={"Sec-Fetch-Site": "cross-site"}).status_code
        == 403
    )
    assert api.post("/api/library").status_code == 405


def test_only_serve_active_papers(tmp_path):
    api = client(tmp_path)
    pdf = tmp_path / "private.pdf"
    pdf.write_bytes(b"%PDF-sample")
    record = tmp_path / "papers/a/paper.json"
    store(
        record,
        dict(
            id="a",
            title="Title",
            path=str(pdf),
            url="javascript:alert(1)",
            extra="private field",
        ),
    )
    assert api.get("/api/papers/a/pdf").status_code == 404
    store(tmp_path / "active.json", ["a"])
    response = api.get("/api/library")
    assert "private" not in response.text
    assert response.headers["cache-control"] == "no-store"
    paper = response.json()["papers"][0]
    assert paper["pdf"] and not paper["original"]
    assert not paper["slides"] and not paper["review"]
    part = api.get("/api/papers/a/pdf", headers={"Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == b"%PDF"
    assert api.get("/api/papers/a/review").status_code == 404
    assert api.get("/api/papers/a/slides").status_code == 404
    store(record, dict(id="a", path=str(record)))
    assert api.get("/api/papers/a/pdf").status_code == 404
    pdf.unlink()
    pdf.symlink_to(record)
    store(record, dict(id="a", path=str(pdf)))
    assert api.get("/api/papers/a/pdf").status_code == 404


def test_draft_takes_precedence_and_refreshes(tmp_path):
    api = client(tmp_path)
    store(tmp_path / "active.json", ["a"])
    folder = tmp_path / "papers/a"
    p = dict(
        id="a",
        author="River",
        title="Review",
        first="2024",
        date_source="Manual",
        fields={"Methods": ["x", "y"]},
        mode="AI",
        topics=[],
        doi="",
        links={},
        abstract="",
    )
    store(folder / "paper.json", p)
    store(folder / "review.md", "Saved review")
    draft = draft_path(tmp_path, p)
    store(
        draft,
        dict(
            review_model="demo",
            sections=[
                dict(heading="Method", text="Draft text", quote="Sample", page=1)
            ],
        ),
    )
    assert api.get("/api/library").json()["papers"][0]["draft"]
    assert "Draft text" in api.get("/api/papers/a/review").json()["text"]
    draft.unlink()
    assert api.get("/api/papers/a/review").json()["text"] == "Saved review"


def test_map_evidence_and_session_lookups(tmp_path, monkeypatch):
    from atlas import web

    api = client(tmp_path)
    store(tmp_path / "active.json", ["a", "b"])
    store(
        tmp_path / "papers/a/paper.json",
        dict(
            id="a",
            first="2021",
            fingerprint="sample",
            links={"b": "DOI match", "inactive": "Title match"},
            mentions={"b": 4},
            review_signal="Survey",
        ),
    )
    store(
        tmp_path / "text/sample.json",
        ["Intro " * 400 + "\nReferences\n[1] 10.1234/example"],
    )
    b = tmp_path / "papers/b/paper.json"
    store(
        b, dict(id="b", first="2022", doi="10.1234/example", journal_date="2023-01-01")
    )
    data = api.get("/api/map").json()
    assert len(data["edges"]) == 1
    assert data["edges"][0]["mentions"] == 4
    assert "earlier" in data["edges"][0]["warnings"][0]
    assert data["dates"][1]["b"][0] == "2023-01-01"
    assert "PDF p. 1" in api.get("/api/map/a/b").json()["evidence"]
    assert api.get("/api/map/b/a").status_code == 404
    headers = {"X-PaperAtlas-Lookup": "confirmed"}
    assert api.post("/api/map/lookup/counts", json=["b"]).status_code == 403
    monkeypatch.setattr(
        web, "citation_counts", lambda records, progress: {"10.1234/example": 123}
    )
    monkeypatch.setattr(
        web,
        "resolve",
        lambda p, allow_title: dict(p, first="2019-01-01", date_source="Mock"),
    )
    for kind in ["counts", "first"]:
        assert (
            api.post("/api/map/lookup/" + kind, json=["b"], headers=headers).json()[
                "found"
            ]
            == 1
        )
    after = api.get("/api/map").json()
    assert after["counts"]["b"] == 123
    assert after["dates"][0]["b"][0] == "2019-01-01"
    assert client(tmp_path).get("/api/map").json() == data


def test_generation_guards_recovery_and_reuse(tmp_path, monkeypatch):
    import json
    import sys
    import time
    from threading import Event

    from PIL import Image
    from pptx import Presentation
    from PySide6.QtCore import QLockFile

    from atlas import batch, review
    from atlas.credentials import save_key
    from atlas.library import read

    home = tmp_path
    api = client(home)
    url = "/api/generation"
    cfg = dict(
        model="synthetic", endpoint="https://example.org/v1", MinerU=sys.executable
    )
    store(home / "settings.json", cfg)
    save_key(home, cfg, "private-key")
    pdf = home / "test.pdf"
    Image.new("RGB", (32, 32), "white").save(pdf, "PDF")
    store(home / "active.json", ["a", "b"])
    for key in ("a", "b"):
        store(
            home / f"papers/{key}/paper.json",
            dict(
                id=key,
                title=key,
                mode="Unreviewed",
                first="2024",
                author="Example",
                abstract="",
                doi="",
                date_source="Test",
                topics=[],
                fields={},
                links={},
                fingerprint="sample",
                path=str(pdf),
            ),
        )
    options = api.get(url + "/options")
    assert "private-key" not in options.text and options.json()["stored"]
    body = dict(
        ids=["a", "b"],
        model="synthetic",
        destination=cfg["endpoint"],
        focus="controls",
        remember=True,
    )
    headers = {"X-PaperAtlas-Generation": "confirmed"}

    def start(**args):
        return api.post(url, json=body | args, headers=headers)

    def wait():
        for _ in range(200):
            state = api.get(url).json()
            if not state["running"]:
                return state
            time.sleep(0.02)
        raise AssertionError("Generation timed out")

    assert api.post(url, json=body).status_code == 403
    probe = dict(model="synthetic", destination=cfg["endpoint"])
    monkeypatch.setattr(
        review,
        "model_ids",
        lambda cfg, token: ["synthetic", "alternate"] if token == "private-key" else [],
    )
    assert api.post(url + "/models", json=probe).status_code == 403
    assert (
        api.post(
            url + "/models",
            json=probe | dict(destination="https://other.example"),
            headers=headers,
        ).status_code
        == 409
    )
    assert start(run_model="alternate").status_code == 409
    assert api.post(url + "/models", json=probe, headers=headers).json()["models"] == [
        "synthetic",
        "alternate",
    ]
    assert api.get(url + "/options").json()["models"] == ["synthetic", "alternate"]
    assert start(run_model="alternate", token="another-key").status_code == 409
    assert start(run_model="unknown").status_code == 409
    assert start(destination="https://other.example").status_code == 409
    assert start(ids=["missing"]).status_code == 404
    assert start(reuse=["a"]).status_code == 409
    lock = QLockFile(str(home / "session.lock"))
    assert lock.tryLock(0)
    assert start().status_code == 409
    lock.unlock()
    quote = "Clouds affect these observations."
    sections = json.dumps(
        dict(
            sections=[
                dict(heading=h, text="Generated " + h, quote=quote, page=1)
                for h in ("Methods", "Results")
            ]
        )
    )
    slides = json.dumps(
        dict(
            slides=[
                dict(
                    headline="New findings",
                    points=[
                        dict(
                            section=1,
                            label="Observation",
                            text="Humidity affects the result.",
                        )
                    ],
                )
            ]
        )
    )
    replies = iter([sections, "invalid", slides, slides])
    gate = Event()
    calls = []
    used_models = []

    def complete(cfg, key, message):
        used_models.append(cfg["model"])
        assert key == "private-key"
        calls.append(message)
        gate.wait(3)
        return next(replies)

    monkeypatch.setattr(batch, "evidence", lambda *args: [quote])
    monkeypatch.setattr(review, "complete", complete)
    job = start(run_model="alternate")
    assert job.status_code == 202
    assert start().status_code == 409
    assert api.post(url + "/" + job.json()["id"] + "/stop", headers=headers).json()[
        "stopping"
    ]
    gate.set()
    failed = wait()
    assert len(failed["results"]) == 1 and "failed" in failed["results"][0]["status"]
    assert api.get("/api/library").json()["papers"][0]["draft"]
    assert read(home / "settings.json")["paper_focus"]["a"] == "controls"
    assert start(ids=["a"], reuse=["a"]).status_code == 202
    assert wait()["results"][0]["status"] == "Saved"
    folder = home / "papers/a"
    assert (
        Presentation(folder / "slides.pptx").slides[0].shapes[0].text == "New findings"
    )
    assert "Generated Methods" in (folder / "review.md").read_text()
    (folder / "review.md").write_text("Edited review")
    assert start(ids=["a"], reuse=["a"]).status_code == 202
    assert wait()["results"][0]["status"] == "Saved"
    assert (folder / "review.md").read_text() == "Edited review"
    assert len(calls) == 4
    assert used_models == ["alternate", "alternate", "synthetic", "synthetic"]
    assert read(home / "settings.json")["model"] == "synthetic"
    assert not (home / "session.lock").exists()
