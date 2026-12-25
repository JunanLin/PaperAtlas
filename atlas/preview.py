"""Paint native PaperAtlas text boxes and embedded images in slide coordinates."""

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as Shape
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .review import prompt
from .widgets import button, label, row


class Canvas(QWidget):
    def paintEvent(self, event):
        if not hasattr(self, "slide"):
            return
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
                painter.drawImage(rect, QImage.fromData(obj.image.blob))
            elif obj.shape_type == Shape.LINE:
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
                    Qt.AlignVCenter | Qt.TextWordWrap,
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
            "Additional instructions for all reviews · leave empty to restore the default"
        )
    )
    extra = QTextEdit()
    extra.setPlainText(parent.cfg.get("guidance", ""))
    extra.setMaximumHeight(95)
    layout.addWidget(extra)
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
            content = prompt(p, body, {**parent.cfg, "guidance": extra.toPlainText()})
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
    extra.textChanged.connect(update)
    update()
    layout.addWidget(message)
    actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    actions.accepted.connect(d.accept)
    actions.rejected.connect(d.reject)
    layout.addWidget(actions)
    result = d.exec()
    timer.stop()
    d.deleteLater()
    if result:
        return extra.toPlainText().strip()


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

            def expand(on):
                self.pending.stop()
                self.scroll.stop()
                links.setVisible(on)
                if on:
                    # Wait for Qt to recompute the wrapped text and scroll range.
                    self.pending.start(30)
                toggle.setText(
                    ("▾" if on else "▸") + f" Library citation matches ({len(refs)})"
                )

            toggle.toggled.connect(expand)
            toggle.setEnabled(bool(refs))
            expand(False)
        layout.addStretch()
        self.setWidget(page)
        self.verticalScrollBar().setValue(0)
