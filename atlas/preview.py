"""Paint native PaperAtlas text boxes and embedded images in slide coordinates."""

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Shape
from pptx.enum.text import MSO_ANCHOR
from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGraphicsScene,
    QGraphicsView,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .prompt_editor import PromptEditor
from .review import prompt, slide_instructions
from .widgets import button, label, row

SLIDES_HEADER = "<h3>Slides</h3>Click a figure or table to enlarge it"


class FigureView(QGraphicsView):
    def __init__(self, data):
        super().__init__()
        scene = QGraphicsScene(self)
        self.setScene(scene)
        picture = scene.addPixmap(QPixmap.fromImage(QImage.fromData(data)))
        picture.setTransformationMode(Qt.SmoothTransformation)
        self.setSceneRect(picture.boundingRect())
        self.fitting = True
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        # Drag to pan. Keep the viewport stable while fitting on resize.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def fit(self):
        self.fitting = True
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
        self.centerOn(self.sceneRect().center())

    def actual_size(self):
        self.fitting = False
        self.resetTransform()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fitting:
            self.fit()

    def zoom(self, factor):
        self.fitting = False
        current = self.transform().m11()
        target = max(0.01, min(64, current * factor))
        self.scale(target / current, target / current)

    def wheelEvent(self, event):
        pixels = event.pixelDelta().y()
        steps = pixels / 60 if pixels else event.angleDelta().y() / 120
        if steps:
            self.zoom(1.15 ** max(-8, min(8, steps)))
        event.accept()

    def viewportEvent(self, event):
        if (
            event.type() == QEvent.NativeGesture
            and event.gestureType() == Qt.ZoomNativeGesture
        ):
            self.zoom(1 + event.value())
            return True
        return super().viewportEvent(event)


class Canvas(QWidget):
    def mousePressEvent(self, event):
        for rect, data in getattr(self, "pictures", []):
            if event.button() != Qt.LeftButton or not rect.contains(event.position()):
                continue
            dialog = QDialog(self)
            dialog.setWindowTitle("Original exhibit")
            layout = QVBoxLayout(dialog)
            view = FigureView(data)
            layout.addWidget(view, 1)
            layout.addLayout(
                row(
                    button("Fit to Window", view.fit),
                    button("Actual Size", view.actual_size),
                    None,
                    button("Close", dialog.accept),
                )
            )
            dialog.resize(self.screen().availableGeometry().size() * 0.84)
            dialog.exec()
            dialog.deleteLater()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        if not hasattr(self, "slide"):
            return
        self.pictures = []
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        w = min(self.width() - 4, (self.height() - 4) * 16 / 9)
        factor = w / self.width_emu
        painter.translate((self.width() - w) / 2, (self.height() - w * 9 / 16) / 2)
        painter.fillRect(QRectF(0, 0, w, w * 9 / 16), QColor("white"))
        for obj in self.slide.shapes:
            rect = QRectF(
                *[factor * v for v in (obj.left, obj.top, obj.width, obj.height)]
            )
            if obj.shape_type == Shape.PICTURE:
                data = obj.image.blob
                self.pictures.append((painter.transform().mapRect(rect), data))
                painter.drawImage(rect, QImage.fromData(data))
            elif obj.shape_type == Shape.LINE:
                try:
                    painter.setPen(QColor("#" + str(obj.line.color.rgb)))
                except (TypeError, AttributeError):
                    painter.setPen(QColor("#bd520e"))
                painter.drawLine(rect.topLeft(), rect.bottomRight())
            elif obj.has_text_frame and obj.text:
                f = obj.text_frame.paragraphs[0].font
                font = QFont(f.name or "Arial")
                font.setPixelSize(max(3, round((f.size or 203200) * factor)))
                font.setBold(bool(f.bold))
                painter.setFont(font)
                try:
                    color = QColor("#" + str(f.color.rgb))
                except (TypeError, AttributeError):
                    color = QColor("#333333")
                painter.setPen(color)
                painter.drawText(
                    rect,
                    (
                        Qt.AlignTop
                        if obj.text_frame.vertical_anchor == MSO_ANCHOR.TOP
                        else Qt.AlignVCenter
                    )
                    | Qt.TextWordWrap,
                    obj.text.replace("\v", "\n"),
                )
        painter.end()


class Preview(QWidget):
    def __init__(self, back):
        super().__init__()
        layout = QVBoxLayout(self)
        self.counter = label("")
        self.prev = button("Previous", lambda: self.show_slide(self.index - 1))
        self.next = button("Next", lambda: self.show_slide(self.index + 1))
        layout.addLayout(
            row(button("← Map", back), None, self.prev, self.counter, self.next)
        )
        layout.addWidget(QLabel(SLIDES_HEADER))
        self.canvas = Canvas()
        layout.addWidget(self.canvas, 1)

    def load(self, path):
        self.deck = Presentation(path)
        self.canvas.width_emu = self.deck.slide_width
        self.show_slide(0)

    def show_slide(self, index):
        self.index = index
        self.canvas.slide = self.deck.slides[index]
        self.canvas.update()
        n = len(self.deck.slides)
        self.counter.setText(f"{index + 1} / {n}")
        self.prev.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < n)


def edit_prompt(parent, p, path):
    from .source import read_pages

    d = QDialog(parent)
    d.setWindowTitle("Review prompt · " + p["author"])
    d.resize(820, 680)
    layout = QVBoxLayout(d)
    layout.addWidget(
        label(
            "Changes apply to this paper only. Use Prompts in the sidebar to edit global defaults."
        )
    )
    prompts = PromptEditor(parent.cfg, p)
    layout.addWidget(prompts, 1)
    layout.addWidget(
        label(
            f"{p.get('page_count', 'All')} PDF pages · "
            + ("MinerU · " + parent.cfg.get("miner_tier", "basic"))
            + " · full Markdown"
            + " · no images"
        )
    )
    message = QTextEdit()
    message.setReadOnly(True)

    last = None

    def update(force=True):
        nonlocal last
        try:
            info = path.stat()
            stamp = (info.st_ino, info.st_size, info.st_mtime_ns)
            if not force and stamp == last:
                return
            body = read_pages(path, p)
            content = (
                prompt(p, body, prompts.values())
                + "\n\nSTEP 2 · SLIDES\n"
                + slide_instructions(prompts.values()["slide_prompt"])
                + "\nFollowed by the chosen keywords, short PDF captions and matched review sections."
            )
            last = stamp
        except (OSError, ValueError) as exc:
            last = None
            content = str(exc)
        scroll = message.verticalScrollBar()
        pos = scroll.value()
        message.setPlainText(content)
        scroll.setValue(pos)

    timer = QTimer(d)
    timer.timeout.connect(lambda: update(False))
    timer.start(750)
    debounce = QTimer(d)
    debounce.setSingleShot(True)
    debounce.timeout.connect(update)
    for editor in prompts.editors.values():
        editor.textChanged.connect(lambda: debounce.start(200))
    update()
    layout.addWidget(message, 1)
    actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    save = actions.button(QDialogButtonBox.Save)
    save.setText("Save for this paper")
    save.setToolTip(
        "Save changes only for this paper. Choose Follow family settings to remove an override."
    )
    actions.accepted.connect(d.accept)
    actions.rejected.connect(d.reject)
    layout.addWidget(actions)
    result = d.exec()
    timer.stop()
    d.deleteLater()
    if result:
        return prompts.overrides()


class InlineSlide(Canvas):
    def __init__(self, slide, width):
        super().__init__()
        self.slide = slide
        self.width_emu = width
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def heightForWidth(self, w):
        return round(w * 9 / 16) + 4


class PaperView(QScrollArea):
    def __init__(self, jump):
        super().__init__()
        self.jump = jump
        bar = self.verticalScrollBar()
        self.scroll = QPropertyAnimation(bar, b"value", self)
        self.scroll.setDuration(650)
        self.scroll.setEasingCurve(QEasingCurve.InOutCubic)
        bar.sliderPressed.connect(self.scroll.stop)
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.timeout.connect(self.scroll_to_matches)
        self.matches_button = None
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea {border:0;background:white}")

    def wheelEvent(self, event):
        self.scroll.stop()
        self.pending.stop()
        super().wheelEvent(event)

    def scroll_to_matches(self):
        bar = self.verticalScrollBar()
        self.widget().layout().activate()
        end = min(bar.maximum(), max(0, self.matches_button.y() - 12))
        if end > bar.value():
            self.scroll.setStartValue(bar.value())
            self.scroll.setEndValue(end)
            self.scroll.start()

    def display(self, header, deck=None, refs=None):
        self.pending.stop()
        self.scroll.stop()
        self.matches_button = None
        page = QWidget()
        page.setStyleSheet("background:white")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        def text(html):
            widget = QLabel(html)
            widget.setWordWrap(True)
            widget.setTextFormat(Qt.RichText)
            widget.setTextInteractionFlags(
                Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse
            )
            widget.linkActivated.connect(self.jump)
            layout.addWidget(widget)
            return widget

        text(header)
        if refs is not None:
            if deck:
                try:
                    prs = Presentation(deck)
                    if len(prs.slides):
                        text(SLIDES_HEADER)
                    for slide in prs.slides:
                        layout.addWidget(InlineSlide(slide, prs.slide_width))
                except Exception:
                    text(
                        "Unable to preview this file. Use More → Open Slide File to inspect the PowerPoint."
                    )
            else:
                text(
                    '<p style="color:#ba4908"><b>Choose Review paper to generate slides.</b></p>'
                )
            toggle = button("", lambda: None)
            self.matches_button = toggle
            toggle.setCheckable(True)
            layout.addWidget(toggle)
            links = text("".join(refs))

            collapse = QPropertyAnimation(links, b"maximumHeight", page)
            collapse.setEasingCurve(QEasingCurve.InOutCubic)
            collapse.setDuration(340)
            links.setAlignment(Qt.AlignTop | Qt.AlignLeft)

            def finish_collapse():
                links.hide()
                links.setMaximumHeight(16777215)

            collapse.finished.connect(finish_collapse)

            def expand(on):
                self.pending.stop()
                self.scroll.stop()
                collapse.stop()
                if not on and not links.isHidden() and self.widget() is page:
                    toggle.setText(f"▸ Library citation matches ({len(refs)})")
                    bar = self.verticalScrollBar()
                    collapse.setStartValue(links.height())
                    collapse.setEndValue(0)
                    self.scroll.setDuration(collapse.duration())
                    self.scroll.setStartValue(bar.value())
                    self.scroll.setEndValue(
                        min(
                            bar.value(),
                            max(
                                0,
                                toggle.geometry().bottom()
                                + 16
                                - self.viewport().height(),
                            ),
                        )
                    )
                    self.scroll.start()
                    collapse.start()
                    return
                self.scroll.setDuration(650)
                # Showing links first compresses the layout into the old page
                # height. Finish the height-for-width pass before Qt can paint.
                page.setUpdatesEnabled(False)
                try:
                    toggle.setText(
                        ("▾" if on else "▸")
                        + f" Library citation matches ({len(refs)})"
                    )
                    links.setMaximumHeight(16777215)
                    links.setVisible(on)
                    layout.activate()
                    if self.widget() is page:
                        height = layout.totalHeightForWidth(page.width())
                        page.resize(page.width(), max(self.viewport().height(), height))
                        layout.activate()
                finally:
                    page.setUpdatesEnabled(True)
                if on:
                    self.pending.start(0)

            toggle.toggled.connect(expand)
            toggle.setEnabled(bool(refs))
            expand(False)
        layout.addStretch()
        self.setWidget(page)
        self.verticalScrollBar().setValue(0)
