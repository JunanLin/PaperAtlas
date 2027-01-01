import datetime as dt
from unittest.mock import Mock

from fastapi.testclient import TestClient
from PIL import Image
from PySide6.QtCore import QLockFile

from atlas import discovery, review
from atlas.credentials import load_key, save_key
from atlas.library import read, store
from atlas.web import create_app

URL = "/api/preferences"
HEADERS = {"X-PaperAtlas-Preferences": "confirmed"}


def api(home):
    return TestClient(create_app(home), base_url="http://127.0.0.1", headers=HEADERS)


def test_private_model_settings(tmp_path, monkeypatch):
    old = dict(
        endpoint="https://example.org/v1",
        model="before",
        root=str(tmp_path),
        paper_focus={"abc": "Tests"},
    )
    store(tmp_path / "settings.json", old)
    save_key(tmp_path, old, "sample-key")
    c = api(tmp_path)
    options = c.get(URL)
    assert "sample-key" not in options.text
    form = options.json()["form"]
    assert options.json()["stored"]
    assert (
        c.post(URL, headers={"X-PaperAtlas-Preferences": "no"}, json=form).status_code
        == 403
    )
    seen = []

    def fetch(cfg, key):
        seen.append((cfg["endpoint"], key))
        return ["model-a"]

    monkeypatch.setattr(review, "model_ids", fetch)
    assert c.post(URL + "/models", json=form).json()["models"] == ["model-a"]
    assert seen[-1][1] == "sample-key"
    form["connection"]["endpoint"] = "http://example.org/v1"
    assert c.post(URL + "/models", json=form).status_code == 400
    form["connection"]["endpoint"] = "https://another.example/v1"
    assert c.post(URL + "/models", json=form).is_success and not seen[-1][1]
    form.update(model="model-a", key_action="session", token="temp-value")
    assert c.post(URL, json=form).is_success
    saved = read(tmp_path / "settings.json")
    assert saved["paper_focus"] == old["paper_focus"]
    assert "temp-value" not in str(saved)
    assert not load_key(tmp_path, saved)
    assert c.get("/api/generation/options").json()["stored"]
    assert not api(tmp_path).get("/api/generation/options").json()["stored"]
    assert load_key(tmp_path, old) == "sample-key"
    form.update(key_action="save", token="")
    assert c.post(URL, json=form).is_success
    assert load_key(tmp_path, saved) == "temp-value"
    form["key_action"] = "remove"
    assert c.post(URL, json=form).is_success
    assert not load_key(tmp_path, saved)
    assert not c.get("/api/generation/options").json()["stored"]


def test_remote_verification_and_lock(tmp_path, monkeypatch):
    c = api(tmp_path)
    form = c.get(URL).json()["form"]
    form["connection"].update(route="ssh", station="station.test", ssh_user="reader")
    form.update(model="remote", token="one", key_action="save")
    monkeypatch.setattr(review, "model_ids", lambda cfg, key: ["remote"])
    assert c.post(URL, json=form).status_code == 400
    assert c.post(URL + "/models", json=form).is_success
    assert c.post(URL, json=form | dict(token="two")).status_code == 400
    lock = QLockFile(str(tmp_path / "session.lock"))
    assert lock.tryLock(0)
    assert c.post(URL, json=form).status_code == 409
    lock.unlock()
    assert c.post(URL, json=form).is_success
    assert read(tmp_path / "settings.json")["endpoint"].startswith("ssh://reader@")
    form["connection"].update(route="tailscale", station="127.0.0.1")
    assert c.post(URL + "/models", json=form).status_code == 400
    form["connection"]["station"] = "100.100.10.2"
    assert c.post(URL + "/models", json=form).is_success
    assert c.post(URL, json=form).is_success
    assert read(tmp_path / "settings.json")["endpoint"] == "http://100.100.10.2:8080/v1"


def test_sync_and_discovery(tmp_path, monkeypatch):
    c = api(tmp_path)
    form = c.get(URL).json()["form"]
    root = tmp_path / "source"
    form.update(root=str(root), style="Folio", daily=True, Core="Test")
    assert c.post(URL, json=form).status_code == 400
    root.mkdir()
    Image.new("RGB", (50, 50), "white").save(root / "Paper_2022_synthetic.pdf", "PDF")
    assert (
        c.post(URL, json=form | dict(master=str(root / "invalid.pptx"))).status_code
        == 400
    )
    assert c.post(URL + "?sync=true", json=form).is_success
    assert len(c.get("/api/library").json()["papers"]) == 1
    assert read(tmp_path / "settings.json")["style"] == "Folio"
    calls = []

    def digest(papers, cfg, progress):
        calls.append(cfg["Core"])
        return dict(date=dt.date.today().isoformat(), items=[])

    monkeypatch.setattr(discovery, "digest", digest)
    for _ in range(2):
        assert c.post(URL + "/daily").is_success
    assert calls == ["Test"]


def test_digest_history_and_manual_fetch(tmp_path, monkeypatch):
    c = api(tmp_path)
    store(tmp_path / "settings.json", {"model": "unchanged"})
    assert c.get(URL + "/digest").json()["data"] is None
    assert (
        c.get(URL + "/digest", params={"edition": "../settings.json"}).status_code
        == 404
    )
    limits = dict(Maximum=9, Core=4, Adjacent=3, Explore=2)
    assert c.post(URL + "/limits", json=limits | {"Core": 101}).status_code == 422
    assert c.post(URL + "/limits", json=limits).is_success
    assert read(tmp_path / "settings.json")["model"] == "unchanged"
    day = "2026-05-03"
    first = dict(date=day, items=[dict(source="bioRxiv", url="10.1101/2026.05.01")])
    discovery.save_digest(tmp_path, first)

    def fresh(papers, cfg, progress):
        assert cfg["capCore"] == 4
        return dict(
            date=day,
            items=[dict(source="cs.AI", url="javascript:bad")],
            errors=["partial"],
            retry=True,
        )

    monkeypatch.setattr(discovery, "digest", fresh)
    assert not c.post(URL + "/daily?manual=true").json()["error"]
    latest = c.get(URL + "/digest").json()
    assert latest["limits"] == limits
    assert latest["data"]["items"][0]["url"] == ""
    assert list(latest["history"].values()) == [
        "Latest · " + day,
        day + " · Earlier list 1",
    ]
    previous = c.get(
        URL + "/digest", params={"edition": list(latest["history"])[1]}
    ).json()
    assert (
        previous["data"]["items"][0]["url"]
        == "https://www.biorxiv.org/content/10.1101/2026.05.01v1"
    )

    def unavailable(*args):
        raise discovery.FeedUnavailable("Offline")

    monkeypatch.setattr(discovery, "digest", unavailable)
    assert c.post(URL + "/daily?manual=true").json()["error"] == "Offline"
    assert c.get(URL + "/digest").json() == latest


def test_sync_database_scans_saved_folder_without_generation(tmp_path, monkeypatch):
    c = api(tmp_path)
    root = tmp_path / "source"
    settings = dict(root=str(root), auto=True, model="unchanged")
    store(tmp_path / "settings.json", settings)
    url = URL + "/sync"
    assert c.post(url).status_code == 400
    root.mkdir()
    install = Mock(side_effect=AssertionError("unexpected generation"))
    monkeypatch.setattr("atlas.installer.install", install)
    for n in (1, 2):
        Image.new("RGB", (50, 50), "white").save(root / f"Paper_2022_{n}.pdf", "PDF")
        result = c.post(url)
        assert result.is_success and result.json()["message"].startswith("1 new")
        assert len(c.get("/api/library").json()["papers"]) == n
    assert c.post(url).json()["message"].startswith("0 new")
    install.assert_not_called()
    assert read(tmp_path / "settings.json") == settings
    root.rename(tmp_path / "offline")
    assert c.post(url).status_code == 400
    assert len(c.get("/api/library").json()["papers"]) == 2
