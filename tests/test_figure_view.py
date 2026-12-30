from io import BytesIO

from PIL import Image
from pptx import Presentation
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from atlas.preview import Canvas, FigureView


def test_open_and_zoom_figure(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    deck = Presentation()
    canvas = Canvas()
    canvas.width_emu = deck.slide_width
    canvas.slide = deck.slides.add_slide(deck.slide_layouts[6])
    data = BytesIO()
    Image.new("RGB", (1600, 800), "red").save(data, "PNG")
    canvas.slide.shapes.add_picture(data, 0, 0, width=deck.slide_width)
    canvas.resize(640, 360)
    canvas.show()
    app.processEvents()
    monkeypatch.setattr(QDialog, "exec", QDialog.show)
    QTest.mouseClick(canvas, Qt.LeftButton, pos=canvas.rect().center())
    app.processEvents()
    dialog = canvas.findChild(QDialog)
    view = dialog.findChild(FigureView)
    buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
    viewport = view.viewport()
    assert (
        viewport.grab().toImage().pixelColor(viewport.rect().center()).name()
        == "#ff0000"
    )
    dialog.resize(600, 400)
    app.processEvents()
    fitted = view.transform().m11()
    assert 0.3 < fitted < 0.375
    buttons["Actual Size"].click()
    buttons["Actual Size"].click()
    assert view.transform().m11() == 1
    buttons["Fit to Window"].click()
    assert view.transform().m11() == fitted

    def wheel(pixels, angle):
        point = viewport.rect().center()
        event = QWheelEvent(
            point,
            viewport.mapToGlobal(point),
            QPoint(0, pixels),
            QPoint(0, angle),
            Qt.NoButton,
            Qt.NoModifier,
            Qt.NoScrollPhase,
            False,
        )
        app.sendEvent(viewport, event)
        return view.transform().m11()

    enlarged = wheel(0, 120)
    assert enlarged > fitted
    assert fitted < wheel(-2, -120) < enlarged
    dialog.close()
    canvas.close()


def test_slide_instructions_are_inline(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QLabel

    from atlas.preview import InlineSlide, PaperView, Preview

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    deck = Presentation()
    deck.slides.add_slide(deck.slide_layouts[6])
    path = tmp_path / "slides.pptx"
    deck.save(path)
    paper = PaperView(lambda url: None)
    paper.display("Abstract", path, [])
    preview = Preview(lambda: None)
    preview.load(path)
    for parent, slide in (
        (paper.widget(), paper.findChild(InlineSlide)),
        (preview, preview.canvas),
    ):
        parent.show()
        app.processEvents()
        layout = parent.layout()
        heading = layout.itemAt(layout.indexOf(slide) - 1).widget()
        assert isinstance(heading, QLabel)
        assert heading.text() == "<h3>Slides</h3>Click a figure or table to enlarge it"
        assert not slide.toolTip()
    paper.display("Abstract", None, [])
    assert not any(
        "Click a figure" in w.text() for w in paper.widget().findChildren(QLabel)
    )
    preview.close()
    paper.close()
