"""Small Qt views and the citation neighborhood."""

from pathlib import Path

from PySide6.QtCore import QUrl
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
    QVBoxLayout,
    QWidget,
)

from .credentials import load_key, save_key
from .decks import STYLES

CSS = """
QWidget {font-family:"Avenir Next"; color:#343437; font-size:14px;background:#f5f7f8}
QLabel {background:transparent}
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
QPushButton#nav:checked,QPushButton#nav:hover {background:#99400a;color:white}
QLineEdit,QComboBox,QTextEdit,QTextBrowser,QListWidget,QGraphicsView {background:white;border:1px solid #d9e3e7;border-radius:9px;padding:7px}
QListWidget {padding:3px;outline:0}
QListWidget::item {border-radius:7px;border-bottom:1px solid #edf1f3;padding:8px;color:#243f49}
QListWidget::item:selected {background:#ffe6d2;color:#993a05}
QCheckBox {spacing:6px}
QSplitter::handle {background:transparent}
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
    f = QFormLayout(d)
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
    providers = QComboBox()
    presets = {
        "DeepSeek": ("https://api.deepseek.com", "deepseek-v4-flash"),
        "OpenAI": ("https://api.openai.com/v1", "gpt-4.1-mini"),
        "Custom / local": ("http://127.0.0.1:11434/v1", ""),
        "Advanced · SSH / Tailscale": ("", ""),
    }
    providers.addItems(list(presets))
    advanced = 3
    initial = (
        advanced
        if cfg.get("route")
        else next(
            (
                i
                for i, (url, _) in enumerate(presets.values())
                if url == cfg["endpoint"]
            ),
            2,
        )
    )
    providers.setCurrentIndex(initial)
    f.addRow("Provider", providers)
    line("endpoint", "Base URL")
    line("model", "Model name")
    line("token", "API key")
    remember = QCheckBox("Save key locally for this connection (unencrypted)")
    remember.setToolTip(
        "Stored in a user-only file in this app profile. Uncheck and save to delete the saved copy."
    )
    f.addRow(remember)
    remember.setChecked(bool(load_key(parent.home, cfg)))
    edits["endpoint"].setReadOnly(initial != 2)

    def choose_provider(i):
        edits["endpoint"].setReadOnly(i != 2)
        url, name = presets[providers.currentText()]
        edits["endpoint"].setText(url)
        edits["model"].setText(name)
        switch_key()
        if i == advanced:
            d.done(42)

    providers.currentIndexChanged.connect(choose_provider)
    if initial == advanced:
        f.addRow(button("Manage advanced connection", lambda: d.done(42)))
    edits["token"].setEchoMode(QLineEdit.Password)
    edits["token"].setText(parent.token)

    def switch_key():
        auto.setChecked(False)
        saved = (
            load_key(parent.home, dict(endpoint=edits["endpoint"].text()))
            if providers.currentIndex() != advanced
            else ""
        )
        edits["token"].setText(saved)
        remember.setChecked(bool(saved))

    edits["endpoint"].textChanged.connect(switch_key)
    auto = QCheckBox("Auto-send new paper text this session, including bulk imports")
    auto.setChecked(cfg["auto"])

    def locate():
        path, _ = QFileDialog.getOpenFileName(
            d, "Choose trusted mineru-kit executable", cfg.get("MinerU", "")
        )
        if path:
            cfg["MinerU"] = path
            choose.setText("Change executable…")
            choose.setToolTip(path)

    choose = button(
        "Change executable…"
        if Path(cfg.get("MinerU", "")).is_file()
        else "Choose executable…",
        locate,
    )
    choose.setToolTip(cfg.get("MinerU", ""))
    tier = QComboBox()
    tier.addItems(["flash", "basic", "standard", "advanced"])
    tier.setCurrentText(cfg.get("miner_tier", "basic"))
    from .installer import VERSION, managed

    def setup():
        path = parent.setup_miner()
        if path:
            cfg["MinerU"] = str(path)
            choose.setText("Change executable…")
            choose.setToolTip(str(path))
            install.setEnabled(False)
            install.setText("Installed " + VERSION)
            tier.setCurrentText("basic")

    install = button(
        ("Use " if managed().is_file() else "Install ") + "MinerU " + VERSION, setup
    )
    install.setToolTip(
        "Downloads Python and MinerU into a separate environment. First use downloads model weights. Allow several GB."
    )
    current = Path(cfg.get("MinerU", ""))
    if current == managed() and current.is_file():
        install.setText("Installed " + VERSION)
        install.setEnabled(False)
    f.addRow("MinerU tier", row(tier, choose, install))
    if current.is_file() and current != managed():
        versions = list(
            current.parent.parent.glob("lib/python*/site-packages/mineru-*.dist-info")
        )
        if len(versions) == 1 and versions[0].name != f"mineru-{VERSION}.dist-info":
            f.addRow(
                QLabel(
                    f"This build supports MinerU {VERSION}. Switching keeps the previous installation and sources."
                )
            )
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
    f.addRow(actions)
    result = d.exec()
    if result == 42:
        return "advanced"
    if result:
        if providers.currentIndex() != advanced:
            cfg["route"] = ""
        token = edits["token"].text().strip()
        cfg.update({k: e.text().strip() for k, e in edits.items() if k != "token"})
        if not cfg["root"] or not Path(cfg["root"]).is_dir():
            QMessageBox.warning(
                parent, "Source unavailable", "Select an existing folder."
            )
            return
        cfg.update(
            full_markdown=True,
            miner_tier=tier.currentText(),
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
            save_key(parent.home, cfg, token if remember.isChecked() else "")
        except OSError as exc:
            QMessageBox.warning(parent, "Cannot update saved key", str(exc))
            return
        parent.token = token
        return cfg
