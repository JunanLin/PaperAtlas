"""Review planning and safe replacement of each paper's three generated files."""

import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .index import save
from .library import store
from .review import generate
from .source import evidence
from .widgets import button, row


def previous(p):
    return p.get("model") or (
        "No review"
        if p["mode"] in ("Source excerpts", "Unreviewed")
        else p["mode"] + " · unknown model"
    )


def status(p, cfg):
    if p.get("model") == cfg["model"] and p.get("provider", cfg["endpoint"]).rstrip(
        "/"
    ) == cfg["endpoint"].rstrip("/"):
        return "Same model"
    if p["mode"] in ("Source excerpts", "Unreviewed") and not p.get("model"):
        return "New"
    return "Replace"


def plan(parent, records):
    d = QDialog(parent)
    d.setWindowTitle("Review selected papers")
    d.resize(970, 620)
    layout = QVBoxLayout(d)
    cfg = parent.cfg
    info = QLabel(
        f"Send MinerU {cfg.get('miner_tier', 'basic')} Markdown to {cfg['model']} at {cfg['endpoint']}. Only checked papers will be sent. Check a same-model review to run it again. Previous reviews are archived. API charges may apply."
    )
    info.setWordWrap(True)
    layout.addWidget(info)
    search = QLineEdit()
    search.setPlaceholderText(
        "Filter by title, previous model, New, Replace or Same model"
    )
    layout.addWidget(search)
    table = QTableWidget(len(records), 3)
    table.setHorizontalHeaderLabels(["Review status", "Previous model", "Paper"])
    table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    table.setColumnWidth(0, 160)
    table.setColumnWidth(1, 235)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setWordWrap(False)
    layout.addWidget(table)
    states = [status(p, cfg) for p in records]
    for i, p in enumerate(records):
        for j, value in enumerate([states[i], previous(p), p["title"]]):
            item = QTableWidgetItem(value)
            item.setToolTip(value)
            if not j:
                item.setCheckState(
                    Qt.Unchecked if states[i] == "Same model" else Qt.Checked
                )
            table.setItem(i, j, item)

    def filter_rows(q):
        for i in range(len(records)):
            table.setRowHidden(
                i,
                q.casefold()
                not in " ".join(table.item(i, j).text() for j in range(3)).casefold(),
            )

    search.textChanged.connect(filter_rows)

    def selected():
        return [
            i
            for i in range(len(records))
            if table.item(i, 0).checkState() == Qt.Checked
        ]

    summary = QLabel()

    def update():
        ids = selected()
        summary.setText(
            f"Checked · {len(ids)} of {len(records)}     Replacing · {sum(states[i] != 'New' for i in ids)}"
            + (
                f"     Checked outside filter · {hidden}"
                if (hidden := sum(table.isRowHidden(i) for i in ids))
                else ""
            )
        )
        run.setEnabled(bool(ids))
        run.setText(f"Run reviews ({len(ids)})")

    def mark(flag):
        table.blockSignals(True)
        for i in range(len(records)):
            if not table.isRowHidden(i):
                table.item(i, 0).setCheckState(Qt.Checked if flag else Qt.Unchecked)
        table.blockSignals(False)
        update()

    run = button("Run reviews", d.accept, "primary")
    table.itemChanged.connect(update)
    search.textChanged.connect(update)
    layout.addWidget(summary)
    layout.addLayout(
        row(
            button("Check visible", lambda: mark(True)),
            button("Uncheck visible", lambda: mark(False)),
            None,
            button("Cancel", d.reject),
            run,
        )
    )
    update()
    return [records[i] for i in selected()] if d.exec() else []


def run_batch(records, db, home, cfg, token, progress, stopped):
    report = []
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for n, p in enumerate(records, 1):
        if stopped():
            break
        progress(f"{n}/{len(records)} · {p['title'][:65]}")
        try:
            result = generate(p, evidence(p, home, cfg, progress), cfg, token)
            new = {
                k: v
                for k, v in p.items()
                if k
                not in ("visuals", "evidence", "headlines", "interpretation", "quotes")
            }
            new.update(result)
            dst = home / "papers" / p["id"]
            backup = home / "archive" / p["id"] / stamp
            with tempfile.TemporaryDirectory(dir=home) as tmp:
                save(Path(tmp), new, db, cfg)
                shutil.copytree(dst, backup)
                try:
                    for name in ["slides.pptx", "review.md", "paper.json"]:
                        (Path(tmp) / "papers" / p["id"] / name).replace(dst / name)
                except OSError:
                    shutil.copytree(backup, dst, dirs_exist_ok=True)
                    raise
            report.append((p["title"], "Saved"))
        except Exception as exc:
            report.append((p["title"], str(exc)[:250]))
            if getattr(getattr(exc, "response", None), "status_code", 0) in (
                401,
                403,
                402,
                429,
            ):
                break
    store(home / "runs" / (stamp + ".json"), dict(model=cfg["model"], results=report))
    return report
