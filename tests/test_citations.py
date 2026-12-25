import os

import pytest
from PySide6.QtCore import QAbstractAnimation, QPointF
from PySide6.QtWidgets import QApplication, QMessageBox

from atlas.app import Window
from atlas.citations import evidence, position, reason, version_stamp
from atlas.index import scan
from atlas.library import read, store
from atlas.map import Timeline


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_versions_and_precision():
    stamp = version_stamp("arXiv:2301.12345v3 [cs.AI] 23 Jan 2026")
    assert stamp == ("2026-01-23", "arXiv v3")
    assert version_stamp("this version posted October 15, 2024.")[0] == "2024-10-15"
    assert version_stamp("Published on 13 December 2023")[0] == "2023-12-13"
    p = dict(first="2023", date="2024-03-00")
    assert position(p, 0, stamp)[0] == "2023"
    assert position(p, 1, stamp) == stamp
    assert position(p, 2, stamp)[0] == ""
    p.update(is_journal=True)
    assert position(p, 2, stamp)[0] == "2024-03"
    p.update(journal_date="2024-02-12")
    assert position(p, 2, stamp)[0] == "2024-02-12"
    assert "overlapping" in reason(
        "a", "b", dict(a=("2023", ""), b=("2023-04", "")), False
    )


def test_match_evidence():
    title = "A sufficiently long title for a scientific publication"
    pages = [
        "Body. References",
        "[15] Authors. " + title + ". https://arxiv.org/abs/2301.12345. " + "x" * 550,
    ]
    assert (
        evidence(pages, dict(title=title), "Title match")
        == "Reference [15] · PDF p. 2 · arXiv 2301.12345"
    )


def test_directed_and_mutual(app, tmp_path):
    def paper(k, year):
        return dict(
            id=k,
            first=year,
            title=k,
            author=k,
            doi="",
            topics=["Topic"],
            links={},
            fingerprint=k,
        )

    a, b = paper("a", "2023"), paper("b", "2024")
    a["links"]["b"] = "Title match"
    store(
        tmp_path / "text/a.json",
        ["arXiv:2301.12345v3 [cs.AI] 23 Jan 2026 References " + "x" * 501],
    )
    store(
        tmp_path / "text/b.json",
        ["arXiv:2401.12345v1 [cs.AI] 9 Jan 2024 References " + "x" * 501],
    )
    widget = Timeline(lambda _: None, tmp_path)
    widget.resize(900, 550)
    for selected in (a, b):
        widget.draw(selected, dict(a=a, b=b))
        widget.grab()
        assert widget.edges == [("a", "b")]
        assert "appears earlier" in widget.edge_text("a", "b")
        _, _, x, y = widget.segments[0]
        assert widget.edge_at(QPointF((x + y) / 2)) == ("a", "b")
    widget.draw(a, dict(a=a, b=b), 1)
    assert not widget.warnings["a", "b"]
    b["links"]["a"] = "DOI match"
    widget.draw(a, dict(a=a, b=b))
    widget.grab()
    assert len(widget.segments) == 1
    assert "a → b" in widget.edge_text("a", "b") and "b → a" in widget.edge_text(
        "a", "b"
    )
    assert widget.nodes["a"][1] == widget.nodes["b"][1] == 1
    widget.draw(None, dict(a=a))
    assert not widget.edges


def test_title_search_requires_checkbox(app, monkeypatch):
    class Parent(QMessageBox):
        job = None
        visible_ids = ["one"]
        db = {"one": dict(first="2022", title="Test", author="A")}

    def inspect(d):
        check = d.checkBox()
        assert check and not check.isChecked()
        run = next(b for b in d.buttons() if b.text().startswith("Find dates"))
        assert not run.isEnabled()
        check.setChecked(True)
        assert run.isEnabled() and run.text() == "Find dates (1)"
        d.reject()

    monkeypatch.setattr(QMessageBox, "exec", inspect)
    Window.find_dates(Parent())


def test_journal_type_refresh_preserves_reviews(tmp_path, monkeypatch):
    old = dict(
        id="a",
        collections=[],
        fingerprint="same",
        mode="AI draft",
        fields={"Contribution": ["text", "p"]},
    )
    path = tmp_path / "papers/a/paper.json"
    store(path, old)
    for name in ["slides.pptx", "review.md"]:
        store(path.with_name(name), "user edits")
    store(tmp_path / "active.json", ["a"])
    monkeypatch.setattr(
        "atlas.index.inventory", lambda root: [dict(old, is_journal=True)]
    )
    assert "1 updated" in scan(tmp_path, dict(root=str(tmp_path)))
    assert read(path) == dict(old, is_journal=True)
    assert path.with_name("slides.pptx").read_text() == "user edits"
    assert "0 updated" in scan(tmp_path, dict(root=str(tmp_path)))


def test_center_animation(app):
    from PySide6.QtTest import QTest

    widget = Timeline(lambda _: None)
    widget.resize(800, 500)
    widget.show()
    p = dict(
        id="a",
        first="2020",
        topics=["Test"],
        links={},
        doi="",
        title="Example",
        author="A",
    )
    widget.draw(p, {"a": p})
    widget.focus_paper()
    QTest.qWait(80)
    assert widget.pan.state() == QAbstractAnimation.Running
    widget.pan.setCurrentTime(widget.pan.duration())
    center = widget.offset + widget.nodes["a"][0] * widget.z
    assert (center - QPointF(400, 263)).manhattanLength() < 1
    widget.focus_paper()
    widget.zoom(1.5)
    assert not widget.center_timer.isActive()
    widget.close()


def test_expand_scroll_and_navigate(app):
    from PySide6.QtTest import QTest

    from atlas.preview import PaperView

    view = PaperView(lambda _: None)
    view.resize(360, 300)
    view.display("<p>Abstract</p>" * 22, refs=["<p>Reference</p>"] * 25)
    view.show()
    QTest.qWait(60)
    bar = view.verticalScrollBar()
    start = bar.maximum()
    bar.setValue(start)
    view.matches_button.click()
    QTest.qWait(120)
    assert view.scroll.state() == QAbstractAnimation.Running
    view.scroll.setCurrentTime(view.scroll.duration())
    assert bar.value() > start
    view.display("Another paper")
    assert bar.value() == 0
    view.close()
