import datetime as dt
import os
import stat

import pytest
import requests
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QLineEdit,
    QWidget,
)

from atlas import discovery, widgets
from atlas.app import DEFAULTS
from atlas.credentials import key_path, load_key, save_key


def test_private_file(tmp_path):
    cfg = dict(endpoint="https://example.org/v1")
    save_key(tmp_path, cfg, "")
    assert not (tmp_path / "api-keys").exists()
    save_key(tmp_path, cfg, "mock1")
    path = key_path(tmp_path, cfg)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert load_key(tmp_path, dict(endpoint=cfg["endpoint"] + "/")) == "mock1"
    assert load_key(tmp_path, dict(endpoint="https://example.org/v2")) == ""
    assert load_key(tmp_path, dict(cfg, route="ssh")) == ""
    path.chmod(0o644)
    assert load_key(tmp_path, cfg) == ""
    save_key(tmp_path, cfg, "mock2")
    assert load_key(tmp_path, cfg) == "mock2"
    save_key(tmp_path, cfg, "")
    assert not path.exists()


def test_preferences_save_switch_forget(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.cfg = dict(DEFAULTS, root=str(tmp_path), endpoint="https://api.deepseek.com")
    parent.token = ""
    parent.home = tmp_path

    def edit(dialog):
        key = next(
            w
            for w in dialog.findChildren(QLineEdit)
            if w.echoMode() == QLineEdit.Password
        )
        box = next(
            w for w in dialog.findChildren(QCheckBox) if w.text().startswith("Save key")
        )
        assert key.text() == parent.token
        if not parent.token:
            assert not box.isChecked()
            key.setText("fake-credential")
            box.setChecked(True)
        else:
            assert box.isChecked()
            url = dialog.findChild(QLineEdit, "endpoint")
            url.setText("https://api.openai.com/v1")
            assert not key.text() and not box.isChecked()
            url.setText("https://api.deepseek.com")
            assert key.text() == "fake-credential"
            box.setChecked(False)
        return 1

    monkeypatch.setattr(QDialog, "exec", edit)
    cfg = widgets.settings(parent)
    assert "fake-credential" not in str(cfg)
    parent.token = load_key(tmp_path, cfg)
    assert parent.token == "fake-credential"
    widgets.settings(parent)
    assert load_key(tmp_path, cfg) == ""
    assert app


def test_retry_schedule():
    scheduler = discovery.DigestSchedule()
    now = dt.datetime(2026, 12, 10, 7)
    saved = {"date": str(now.date()), "retry": True}
    assert scheduler.due(now, saved)
    for minutes in (2, 5, 15, 60, 60):
        scheduler.record(now, True)
        assert not scheduler.due(now, saved)
        now += dt.timedelta(minutes=minutes)
        assert scheduler.due(now, saved)
    scheduler.record(now, False)
    saved["retry"] = False
    assert not scheduler.due(now, saved)
    assert scheduler.due(now + dt.timedelta(days=1), saved)


def test_offline_feed(monkeypatch):
    def down(url):
        raise requests.ConnectionError("Failed to resolve rss.arxiv.org" + ("x" * 2000))

    monkeypatch.setattr(discovery, "fetch", down)
    monkeypatch.setattr(discovery.time, "sleep", lambda _: None)
    with pytest.raises(discovery.FeedUnavailable, match="DNS") as failure:
        discovery.digest([], {}, lambda _: None)
    assert len(str(failure.value)) < 90


def test_model_discovery(monkeypatch):
    from atlas.review import model_ids

    class Response:
        status_code = 200

        def json(self):
            return {"data": [{"id": "model-b"}, {"id": "model-a"}]}

    def get(url, **kw):
        assert url == "https://example.org/v1/models"
        assert kw["headers"] == {"Authorization": "Bearer synthetic"}
        assert not kw["allow_redirects"]
        return Response()

    monkeypatch.setattr("requests.get", get)
    assert model_ids(dict(endpoint="https://example.org/v1/"), "synthetic") == [
        "model-a",
        "model-b",
    ]
    with pytest.raises(ValueError):
        model_ids(dict(endpoint="http://example.org/v1"), "")


def test_author_lists():
    assert discovery.feed_authors(
        {"authors": [{"name": "A. Lin, B. Wu, Jr., C. Kim"}]}
    ) == ["A. Lin", "B. Wu, Jr.", "C. Kim"]
    assert discovery.feed_authors({"authors": "Lin, A.; Wu, B."}, bio=True) == [
        "Lin, A.",
        "Wu, B.",
    ]
