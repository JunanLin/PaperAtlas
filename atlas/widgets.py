"""Small Qt views and the citation neighborhood."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import (
    QDesktopServices,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .credentials import load_key, save_key
from .decks import STYLES

CSS = """
QWidget {font-family:"Avenir Next"; color:#343437; font-size:14px;background:#f5f7f8}
QLabel {background:transparent}
QToolTip {background:#f7fbfc;color:#193543;border:1px solid #b6cdd4;border-radius:9px;padding:10px;font-size:15px}
QPushButton#helpCircle {border:1px solid #83a6b1;border-radius:13px;background:#f9fcfd;color:#215e6d;font-weight:700;font-size:16px;padding:0}
QPushButton#helpCircle:hover {background:#dcedf2}
QWidget#rail {background:#303034}
QLabel#brand {color:white;font-size:23px;font-weight:700}
QLabel#muted {color:#ffb482;font-size:12px;font-weight:600}
QLabel#title {font-size:26px;font-weight:700}
QLabel#sub {font-size:13px;color:#54707c}
QPushButton {border:1px solid #cedbdd;background:white;border-radius:7px;padding:8px 12px;font-weight:500}
QPushButton:hover {background:#fff1e5}
QPushButton:disabled {color:#9caeb5}
QPushButton#primary {background:#cd510b;color:white;border:1px solid #cd510b;font-weight:600}
QPushButton#primary:hover {background:#a94108}
QPushButton#nav {background:transparent;text-align:left;color:#eeeae7;border:none;padding:11px}
QPushButton#reviews:checked,QPushButton#nav:checked,QPushButton#nav:hover {background:#99400a;color:white}
QLineEdit,QComboBox,QTextEdit,QTextBrowser,QListWidget,QGraphicsView {background:white;border:1px solid #d9e3e7;border-radius:9px;padding:7px}
QListWidget {padding:3px;outline:0}
QListWidget::item {border-radius:7px;border-bottom:1px solid #edf1f3;padding:8px;color:#243f49}
QListWidget::item:selected {background:#ffe6d2;color:#993a05}
QCheckBox {spacing:6px}
QSplitter::handle {background:transparent}
QWidget#limits {background:white;border:1px solid #d9e3e7;border-radius:12px}
QSpinBox {background:#f4f7f8;border:1px solid #d9e3e7;border-radius:9px;padding:0 30px;color:#243f49;font-weight:600}
QSpinBox:focus {border-color:#cd510b}
QSpinBox QLineEdit {background:transparent;border:0;padding:0}
QPushButton#step {padding:0;border:0;background:transparent;border-radius:6px;font-size:18px;color:#375965}
QPushButton#step:hover {background:#ffe6d2;color:#993a05}
QPushButton#step:pressed {background:#ffcfad}
QPushButton#step:disabled {color:#b6c5cb}
QScrollBar:vertical {background:transparent;width:12px;margin:2px 0}
QScrollBar:horizontal {background:transparent;height:12px;margin:0 2px}
QScrollBar::handle:vertical {background:#afc1c8;min-height:32px;border-radius:4px;margin:0 2px}
QScrollBar::handle:horizontal {background:#afc1c8;min-width:32px;border-radius:4px;margin:2px 0}
QScrollBar::handle:hover {background:#76929d}
QScrollBar::handle:pressed {background:#54707c}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0;background:transparent;border:0}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
"""


def label(s, name="sub"):
    w = QLabel(s)
    w.setObjectName(name)
    return w


def button(s, cb, name=""):
    w = QPushButton(s)
    w.setObjectName(name)
    w.clicked.connect(lambda: cb())
    return w


class Stepper(QSpinBox):
    """Keep native numeric editing and keyboard shortcuts with larger step targets."""

    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.setAlignment(Qt.AlignCenter)
        self.minus = button("−", self.stepDown, "step")
        self.plus = button("+", self.stepUp, "step")
        for control, action in [(self.minus, "Decrease"), (self.plus, "Increase")]:
            control.setParent(self)
            control.setAccessibleName(f"{action} {name}")
            control.setFocusPolicy(Qt.NoFocus)
            control.setAutoRepeat(True)
        self.valueChanged.connect(self.update_steps)
        self.update_steps()

    def update_steps(self):
        self.minus.setEnabled(self.value() > self.minimum())
        self.plus.setEnabled(self.value() < self.maximum())

    def sizeHint(self):
        return QSize(72 + self.fontMetrics().horizontalAdvance(str(self.maximum())), 36)

    def minimumSizeHint(self):
        return self.sizeHint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.minus.setGeometry(3, 3, 27, self.height() - 6)
        self.plus.setGeometry(self.width() - 30, 3, 27, self.height() - 6)


def row(*ws):
    box = QHBoxLayout()
    for w in ws:
        if w is None:
            box.addStretch()
        else:
            box.addWidget(w)
    return box


def panel(layout=None, margin=0):
    w = QWidget()
    column = QVBoxLayout(w)
    column.setContentsMargins(*([margin] * 4))
    column.setSpacing(12)
    if layout is not None:
        layout.addWidget(w)
    return w, column


def open_file(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def settings(parent):
    cfg = parent.cfg.copy()
    d = QDialog(parent)
    d.setWindowTitle("PaperAtlas preferences")
    d.setMinimumWidth(690)
    d.resize(756, min(810, d.screen().availableGeometry().height() - 70))
    outer = QVBoxLayout(d)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    content = QWidget()
    area.setWidget(content)
    outer.addWidget(area)
    f = QFormLayout(content)
    edits = {}

    def line(k, title, browse=None):
        edits[k] = e = QLineEdit(str(cfg.get(k, "")))
        if browse:

            def choose():
                val = (
                    QFileDialog.getExistingDirectory(
                        d, "Choose Zotero data or PDF folder"
                    )
                    if browse == "dir"
                    else QFileDialog.getOpenFileName(
                        d,
                        "Empty widescreen PowerPoint master",
                        "",
                        "PowerPoint (*.pptx)",
                    )[0]
                )
                if val:
                    e.setText(val)

            f.addRow(title, row(e, button("Browse", choose)))
        else:
            f.addRow(title, e)

    line("root", "Zotero data folder", "dir")
    style = QComboBox()
    style.addItems(list(STYLES))
    style.setCurrentText(cfg["style"])
    f.addRow("Slide design", style)
    line("master", "Custom master", "file")
    f.addRow(
        label(
            "Use an empty 16:9 .pptx with a blank layout. Designs apply to new exports."
        )
    )
    f.addRow(label("Model connection", "title"))
    from .review import endpoint, model_ids

    advanced = bool(cfg.get("route"))
    line("endpoint", "Base URL")
    edits["endpoint"].setPlaceholderText("https://host.example/v1")
    edits["endpoint"].setObjectName("endpoint")
    line("token", "API key")
    edits["token"].setEchoMode(QLineEdit.Password)
    edits["token"].setText(parent.token)
    model = QComboBox()
    model.setEditable(True)
    model.setMinimumContentsLength(24)
    model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    model.setCurrentText(cfg.get("model", ""))
    model.lineEdit().setPlaceholderText(
        "Enter a chat model ID or fetch available models"
    )
    remember = QCheckBox("Save key locally for this connection (unencrypted)")
    remember.setChecked(bool(load_key(parent.home, cfg)))
    info = label(
        "OpenAI-compatible Chat Completions · include the API version in the base URL."
    )
    info.setWordWrap(True)
    info.setTextFormat(Qt.PlainText)

    def switch_key():
        auto.setChecked(False)
        saved = load_key(parent.home, dict(endpoint=edits["endpoint"].text()))
        edits["token"].setText(saved)
        remember.setChecked(bool(saved))
        model.clear()
        info.setText("Enter a model ID or test the new endpoint.")

    def probe():
        from .app import Task

        config = dict(endpoint=edits["endpoint"].text().strip())
        key = edits["token"].text().strip()
        job = Task(lambda progress: model_ids(config, key))
        wait = QDialog(d)
        wait.setWindowTitle("Model discovery")
        layout = QVBoxLayout(wait)
        layout.addWidget(label("Requesting model IDs only…"))
        job.finished.connect(wait.accept)
        job.start()
        wait.exec()
        job.wait()
        if job.error:
            info.setText(job.error[:260])
        else:
            current = model.currentText()
            model.clear()
            model.addItems(job.result)
            if current:
                model.setCurrentText(current)
            info.setText(
                f"Connected · {len(job.result)} models. Select a chat model. No paper was sent."
            )
        job.deleteLater()

    fetch = button("Test and fetch models", probe)
    f.addRow("Model ID", row(model, fetch))
    f.addRow(info)
    f.addRow(remember)
    f.addRow(
        button(
            "Manage SSH / Tailscale" if advanced else "SSH / Tailscale setup",
            lambda: d.done(42),
        )
    )
    if advanced:
        for w in (edits["endpoint"], edits["token"], model, fetch, remember):
            w.setEnabled(False)
        info.setText(
            "Manage SSH / Tailscale to edit this connection or disconnect and use a base URL."
        )
    else:
        edits["endpoint"].textChanged.connect(switch_key)
    auto = QCheckBox("Auto-send new paper text this session, including bulk imports")
    auto.setChecked(cfg["auto"])

    from .installer import VERSION, managed

    ready = managed().is_file()
    state = "Ready" if ready else "Prepared automatically on first use"
    extractor = label(f"MinerU {VERSION} · {state}")
    extractor.setToolTip(
        "Converts papers into page-numbered Markdown locally for reviews. First use may download several GB of model weights."
    )
    f.addRow("PDF extraction", extractor)
    f.addRow(auto)
    f.addRow(label("Daily discovery", "title"))
    for k in ("Core", "Adjacent", "Explore"):
        line(k, k)
    daily = QCheckBox("Fetch public feeds daily while PaperAtlas is open")
    daily.setChecked(cfg["daily"])
    f.addRow(daily)
    check = QCheckBox(
        "Look up new papers online (Crossref, OpenAlex, PubMed, arXiv, bioRxiv)"
    )
    check.setChecked(cfg["lookup"])
    f.addRow(check)
    actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    actions.accepted.connect(d.accept)
    actions.rejected.connect(d.reject)
    outer.addWidget(actions)
    result = d.exec()
    if result == 42:
        return "advanced"
    if result:
        cfg["model"] = model.currentText().strip()
        token = edits["token"].text().strip()
        cfg.update({k: e.text().strip() for k, e in edits.items() if k != "token"})
        if not advanced and cfg["endpoint"]:
            try:
                endpoint(cfg)
            except ValueError as exc:
                QMessageBox.warning(parent, "Invalid base URL", str(exc))
                return
        if not cfg["root"] or not Path(cfg["root"]).is_dir():
            QMessageBox.warning(
                parent, "Source unavailable", "Select an existing folder."
            )
            return
        cfg.update(
            full_markdown=True,
            miner_tier="basic",
            extractor="MinerU",
            auto=auto.isChecked(),
            lookup=check.isChecked(),
            daily=daily.isChecked(),
            style=style.currentText(),
        )
        if cfg["master"]:
            from pptx import Presentation

            try:
                prs = Presentation(cfg["master"])
                if (
                    len(prs.slides)
                    or abs(prs.slide_width / prs.slide_height - 16 / 9) > 0.015
                ):
                    raise ValueError("Choose an empty 16:9 .pptx")
            except Exception as exc:
                QMessageBox.warning(parent, "Invalid template", str(exc))
                return
        try:
            if not advanced:
                save_key(parent.home, cfg, token if remember.isChecked() else "")
        except OSError as exc:
            QMessageBox.warning(parent, "Cannot update saved key", str(exc))
            return
        parent.token = token
        return cfg
