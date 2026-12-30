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
    assert position(p, 1, stamp)[0] == ""
    p.update(is_journal=True)
    assert position(p, 1, stamp)[0] == "2024-03"
    p.update(journal_date="2024-02-12")
    assert position(p, 1, stamp)[0] == "2024-02-12"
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


def test_directed_and_mutual(app, tmp_path, monkeypatch):
    from PySide6.QtGui import QPainter

    widths, arrows = [], []

    class RecordingPainter(QPainter):
        def drawLine(self, *args):
            if len(args) == 2:
                widths.append(self.pen().widthF())
            super().drawLine(*args)

        def drawPolygon(self, polygon):
            arrows.append(polygon)
            super().drawPolygon(polygon)

    monkeypatch.setattr("atlas.map.QPainter", RecordingPainter)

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
    tip, left, right = arrows[-1]
    assert ((tip + (left + right) / 2) / 2 - (x + y) / 2).manhattanLength() < 0.01
    assert QPointF.dotProduct(tip - left, y - x) > 0
    original_width = widths[-1]
    a["mentions"] = {"b": 8}
    a["journal_date"] = "2026-01-23"
    b["journal_date"] = "2024-01-09"
    widget.draw(a, dict(a=a, b=b), 1)
    widget.grab()
    assert widths[-1] > original_width
    assert not widget.warnings["a", "b"]
    arrows.clear()
    b["links"]["a"] = "DOI match"
    widget.draw(a, dict(a=a, b=b))
    widget.grab()
    assert len(widget.segments) == 1
    assert len(arrows) == 2
    assert ((arrows[0][0] + arrows[1][0]) / 2 - (x + y) / 2).manhattanLength() < 0.01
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
        timeline = type("Timeline", (), {"currentIndex": lambda: 0})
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
    original_y = view.matches_button.y()
    view.matches_button.click()
    # The first frame must already have the full expanded height.
    assert view.matches_button.y() == original_y
    assert bar.value() == start and bar.maximum() > start
    QTest.qWait(120)
    assert view.scroll.state() == QAbstractAnimation.Running
    view.scroll.setCurrentTime(view.scroll.duration())
    assert bar.value() > start
    expanded = bar.value()
    view.matches_button.click()
    QTest.qWait(120)
    assert start < bar.value() < expanded
    QTest.qWait(300)
    assert bar.maximum() == start
    view.matches_button.click()
    view.display("Another paper")
    assert bar.value() == 0
    view.close()


def test_review_signals():
    from atlas.extract import review_signal

    assert review_signal(dict(title="Models"), ["REVIEW ARTICLE Models"])
    assert review_signal(dict(title="Models: A Survey"))
    assert review_signal(dict(title="Systematic review of methods"))
    assert review_signal(
        dict(title="Models", abstract="In this review, we compare models.")
    )
    assert not review_signal(
        dict(title="Peer review", abstract="We extend a prior review.")
    )
    assert not review_signal(
        dict(title="New algorithm", mode="AI draft", fields={"Methods": "x"})
    )


def test_numbered_mentions():
    from atlas.markers import citation_mentions

    target = dict(doi="10.1234/example", title="Example")

    def count(raw):
        return citation_mentions([raw], {"t": "DOI match"}, {"t": target})[0]

    refs = " References [26] Other [27] Author. 10.1234/example. [28] Another."
    assert count("27 samples (27) [27] [26, 27, 27] [26–28] [26;28] x[27]" + refs) == {
        "t": 3
    }
    assert count("27 samples." + refs) == {}
    assert count("[27]" + refs.replace("[28]", "[27]")) == {}
    assert count("[27]" + refs.replace("References", "")) == {}
    assert count("[27]" + refs.replace("Other", "10.1234/example.")) == {}


def test_map_index_and_toggle(app, tmp_path, monkeypatch):
    from atlas.index import load

    def paper(k, title):
        return dict(
            id=k,
            title=title,
            fingerprint=k,
            collections=[],
            author=k,
            date="2024",
            year="2024",
            doi="",
            url="",
            extra="",
            abstract="",
        )

    title = "A systematic review of methods for molecular modeling"
    papers = [paper("a", "New method")]
    monkeypatch.setattr("atlas.index.inventory", lambda root: papers)
    store(
        tmp_path / "text/a.json",
        ["Based on [1] and [1, 2]. References [1] " + title + " [2] Other"],
    )
    store(tmp_path / "text/b.json", ["Abstract"])
    cfg = dict(root=str(tmp_path))
    scan(tmp_path, cfg)
    assert load(tmp_path)[0]["mentions"] == {}
    papers.append(paper("b", title))
    scan(tmp_path, cfg)
    a, b = load(tmp_path)
    assert a["mentions"] == {"b": 2} and b["review_signal"]
    assert "0 updated" in scan(tmp_path, cfg)

    dst = tmp_path / "papers/a"
    a.pop("mentions")
    a.update(mode="AI draft", fields={"Methods": "text"})
    store(dst / "paper.json", a)
    for name in ["slides.pptx", "review.md"]:
        store(dst / name, "user edits")
    assert "1 updated" in scan(tmp_path, cfg)
    assert load(tmp_path)[0]["mentions"] == {"b": 2}
    assert (dst / "slides.pptx").read_text() == "user edits"
    assert (dst / "review.md").read_text() == "user edits"

    monkeypatch.setattr("atlas.app.load_key", lambda *args: "")
    syncs = []
    monkeypatch.setattr(Window, "sync", lambda self: syncs.append(True))
    window = Window(tmp_path)
    assert window.timer.interval() == 3600000
    assert window.digest_timer.interval() == 60000
    window.sync_button.click()
    assert syncs == [True]
    fetches = []
    window.cfg["daily"] = True
    monkeypatch.setattr(window, "fetch", lambda automatic: fetches.append(automatic))
    window.digest_timer.timeout.emit()
    assert fetches == [True] and syncs == [True]
    window.navigate(1)
    assert "In-text mentions · 2" in window.map.edge_text("a", "b")
    window.pick_map("b")
    window.exclude_reviews.click()
    assert window.visible_ids == ["a"] and not window.map.edges
    assert not window.map.active
    window.navigate(0)
    assert set(window.visible_ids) == {"a", "b"}
    window.navigate(1)
    assert window.visible_ids == ["a"]
    window.exclude_reviews.click()
    assert window.map.edges == [("a", "b")]
    window.timer.stop()
    window.digest_timer.stop()
    window.deleteLater()


def test_manual_family_and_reset(app, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QInputDialog

    from atlas.index import load

    root = tmp_path / "input"
    root.mkdir()
    path = root / "Protein_2026_example.pdf"
    cfg = dict(root=str(root))
    Image.new("RGB", (160, 100), "white").save(path, "PDF")
    scan(tmp_path, cfg)
    monkeypatch.setattr("atlas.app.load_key", lambda *args: "")
    monkeypatch.setattr(Window, "sync", lambda self: None)
    window = Window(tmp_path)
    window.navigate(1)
    window.pick_map(window.visible_ids[0])

    def run(task, after):
        task(print)
        after()

    monkeypatch.setattr(window, "run", run)
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda *args: ("Machine learning", True)
    )
    window.jump("paperatlas:family")
    assert list(window.map.lanes) == ["Machine learning"]
    assert window.topic.findText("Machine learning") > 0
    Image.new("RGB", (250, 140), "white").save(path, "PDF")
    scan(tmp_path, cfg)
    paper = load(tmp_path)[0]
    assert paper["topics"] == ["Machine learning"]
    window.refresh()
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: (args[3][0], True))
    window.family()
    assert list(window.map.lanes) == ["Protein modeling"]
    assert "manual_family" not in load(tmp_path)[0]
    window.deleteLater()


def test_digest_steppers(app, tmp_path, monkeypatch):
    from atlas.widgets import Stepper

    monkeypatch.setattr("atlas.app.load_key", lambda *args: "")
    monkeypatch.setattr(Window, "sync", lambda self: None)
    window = Window(tmp_path)
    window.navigate(2)
    controls = {w.accessibleName(): w for w in window.findChildren(Stepper)}
    assert set(controls) == {"Maximum", "Core", "Adjacent", "Explore"}
    spin = controls["Maximum"]
    spin.plus.click()
    assert read(tmp_path / "settings.json")["capMaximum"] == 13
    assert controls["Core"].value() == 6
    spin.setValue(0)
    assert not spin.minus.isEnabled()
    spin.setValue(100)
    assert not spin.plus.isEnabled()
    spin.minus.click()
    assert spin.value() == 99
    window.deleteLater()


def test_custom_family_and_counts_scope(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog, QLineEdit, QPushButton

    monkeypatch.setattr("atlas.app.load_key", lambda *args: "")
    monkeypatch.setattr(Window, "sync", lambda self: None)
    window = Window(tmp_path)

    def edit(dialog):
        dialog.findChild(QLineEdit).setText("Structural biology")
        next(
            w for w in dialog.findChildren(QPushButton) if w.text() == "Add family"
        ).click()
        return 1

    monkeypatch.setattr(QDialog, "exec", edit)
    window.manage_families()
    assert window.custom_families() == ["Structural biology"]
    assert read(tmp_path / "settings.json")["families"] == ["Structural biology"]
    window.db = {"a": {"id": "a"}, "b": {"id": "b"}}
    window.visible_ids = ["a"]

    def counts(records, progress):
        assert {p["id"] for p in records} == {"a", "b"}
        return {"paper/b": 13}

    monkeypatch.setattr("atlas.discovery.citation_counts", counts)

    def run(task, done):
        task(print)
        done()

    monkeypatch.setattr(window, "run", run)
    window.counts()
    assert window.map.external == {"paper/b": 13}
    window.deleteLater()


def test_dot_zoom_and_timeline_modes():
    from atlas.citations import MODES
    from atlas.map import dot_radius

    assert MODES == ("First appearance", "Journal publication")
    base = dot_radius(10000, 1)
    assert dot_radius(10000, 0.1) == pytest.approx(0.1 * base)
    assert dot_radius(10000, 0.25) > dot_radius(100, 0.25)
    assert 0 < dot_radius(10000, 0.005) < 1
    assert base < dot_radius(10000, 12) < base * 2
    assert dot_radius(0, 0.1, True) > dot_radius(0, 0.1)


def test_direct_connection_hides_ssh_rows(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QLabel, QWidget

    from atlas.connect import configure

    parent = QWidget()
    parent.cfg = {}
    parent.home = tmp_path
    parent.token = ""

    def inspect(d):
        form = d.layout()
        labels = [
            label
            for label in d.findChildren(QLabel)
            if label.text() in ("SSH username", "SSH port")
            or "remote localhost" in label.text()
        ]
        assert len(labels) == 3
        controls = [
            *labels,
            next(
                w for w in d.findChildren(QCheckBox) if w.text().startswith("Forward")
            ),
        ]
        mode = d.findChildren(QComboBox)[0]
        d.show()
        for i in [0, 1, 0]:
            mode.setCurrentIndex(i)
            assert all(form.isRowVisible(w) == (i == 0) for w in controls)
        return 0

    monkeypatch.setattr(QDialog, "exec", inspect)
    configure(parent, None)


def test_unverified_draft_reader(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog, QTextBrowser

    from atlas.review import draft_path

    monkeypatch.setattr("atlas.app.load_key", lambda *args: "")
    monkeypatch.setattr(Window, "sync", lambda self: None)
    paper = dict(
        id="a",
        fingerprint="one",
        title="Example",
        author="A",
        first="2023",
        date_source="Manual",
        topics=["Other"],
        doi="",
        links={},
        collections=[],
        fields={},
        mode="Unreviewed",
        abstract="",
    )
    store(tmp_path / "active.json", ["a"])
    store(tmp_path / "papers/a/paper.json", paper)
    section = dict(
        heading="Design",
        text="Proposed comparison",
        verification="unverified",
        issue="Missing quotation",
        page=None,
        quote="",
    )
    store(draft_path(tmp_path, paper), dict(sections=[section], review_model="test"))
    window = Window(tmp_path)
    assert window.read_button.isEnabled() and window.read_button.text() == "Read draft"

    def inspect(dialog):
        text = dialog.findChild(QTextBrowser).toPlainText()
        assert (
            "Unverified" in text
            and "Missing quotation" in text
            and "Proposed comparison" in text
        )
        return 0

    monkeypatch.setattr(QDialog, "exec", inspect)
    window.read_review()
    window.deleteLater()
