"""Review planning and safe replacement of each paper's three generated files."""

import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from time import monotonic

import requests
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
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
from .prompt_editor import PromptEditor
from .prompts import save_choices
from .review import draft_path, generate, slide_sections, with_draft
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
    d.resize(970, min(770, parent.screen().availableGeometry().height() - 65))
    layout = QVBoxLayout(d)
    cfg = parent.cfg
    info = QLabel(
        f"Send the selected papers to {cfg['model']} at {cfg['endpoint']}. A full review uses page-numbered MinerU text. Slides use matched sections and short PDF captions. Images stay local. Noetic appends the required JSON format. Previous versions are archived. API charges and first-use model downloads may apply."
    )
    info.setWordWrap(True)
    layout.addWidget(info)
    prompts = PromptEditor(cfg, records[0])
    layout.addWidget(prompts, 2)
    remember = QCheckBox("Remember prompt changes for checked papers only")
    remember.setToolTip(
        "Unchecked edits apply to this run. Checking saves changed prompts for the selected papers. Global defaults stay unchanged. Choose Follow family settings to remove a saved override."
    )
    if len(records) > 1:
        layout.addWidget(
            QLabel(
                "Automatic picks a prompt per paper. Select a row to preview it. Manual changes apply to all checked papers."
            )
        )
    layout.addWidget(remember)
    keywords = QComboBox()
    keywords.setEditable(True)
    keywords.addItems(
        [
            "",
            "Mechanism, controls, replication, biological significance",
            "Architecture, baselines, ablations, compute",
            "Assumptions, proof strategy, applications",
            "Study design, effect size, uncertainty, limitations",
        ]
    )
    keywords.lineEdit().setPlaceholderText(
        "Automatic · choose a preset or type your own keywords"
    )
    saved_focus = cfg.get("paper_focus", {})

    def focus(p):
        return saved_focus.get(p["id"], cfg.get("slide_keywords", ""))

    focuses = {focus(p) for p in records}
    if len(focuses) == 1:
        keywords.setCurrentText(focus(records[0]))
    else:
        keywords.lineEdit().setPlaceholderText("Saved focus varies by paper")
    focus_changed = False

    def changed():
        nonlocal focus_changed
        focus_changed = True

    keywords.currentTextChanged.connect(changed)
    layout.addLayout(row(QLabel("Slide focus"), keywords))
    reuse = QCheckBox(
        "Reuse saved reviews or drafts when available. Uncheck to apply the full review prompt to those papers."
    )
    available = [
        bool(slide_sections(with_draft(parent.home, p).get("sections") or []))
        for p in records
    ]
    reuse.setVisible(any(available))
    reuse.setChecked(all(available))
    if all(available):
        prompts.setCurrentIndex(1)
    layout.addWidget(reuse)
    published = QCheckBox(
        "Prefer published artwork from PubMed Central when available (sends DOI to NCBI). Otherwise use PDF crops."
    )
    layout.addWidget(published)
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
    layout.addWidget(table, 1)
    states = [status(p, cfg) for p in records]
    for i, p in enumerate(records):
        for j, value in enumerate([states[i], previous(p), p["title"]]):
            item = QTableWidgetItem(value)
            item.setToolTip(value)
            if not j:
                item.setCheckState(
                    Qt.Unchecked
                    if len(records) > 1 and states[i] == "Same model"
                    else Qt.Checked
                )
            table.setItem(i, j, item)

    table.currentCellChanged.connect(
        lambda i, *_: prompts.show_paper(records[i]) if i >= 0 else None
    )
    table.setCurrentCell(0, 2)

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
        slides_only = reuse.isChecked() and bool(ids) and all(available[i] for i in ids)
        action = "Regenerate slides" if slides_only else "Run reviews"
        run.setText(f"{action} ({len(ids)})")

    def mark(flag):
        table.blockSignals(True)
        for i in range(len(records)):
            if not table.isRowHidden(i):
                table.item(i, 0).setCheckState(Qt.Checked if flag else Qt.Unchecked)
        table.blockSignals(False)
        update()

    run = button("Run reviews", d.accept, "primary")
    reuse.toggled.connect(update)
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
    if not d.exec():
        return []
    parent.session_prompts = dict(
        prompt_choices=prompts.overrides(),
    )
    if focus_changed:
        parent.session_prompts["session_focus"] = keywords.currentText().strip()
    if remember.isChecked():
        if focus_changed:
            for i in selected():
                cfg.setdefault("paper_focus", {})[records[i]["id"]] = (
                    keywords.currentText().strip()
                )
        save_choices(cfg, [records[i] for i in selected()], prompts.overrides())
        store(parent.home / "settings.json", cfg)
    parent.reuse_review = reuse.isChecked()
    parent.published_figures = published.isChecked()
    return [
        with_draft(parent.home, records[i])
        if parent.reuse_review and available[i]
        else records[i]
        for i in selected()
    ]


def run_batch(records, db, home, cfg, token, progress, stopped):
    report = []
    timings = []
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for n, p in enumerate(records, 1):
        if stopped():
            break
        progress(f"{n}/{len(records)} · {p['title'][:65]}")
        elapsed = {}
        timings.append(elapsed)
        stage = "PDF extraction"
        started = monotonic()

        def advance(next_stage):
            nonlocal stage, started
            now = monotonic()
            elapsed[stage] = round(now - started, 2)
            progress(
                f"{n}/{len(records)} · {stage} took {elapsed[stage]:g}s · {next_stage}…"
            )
            stage, started = next_stage, now

        try:
            requested = (
                p["id"] in cfg["reuse_ids"]
                if "reuse_ids" in cfg
                else cfg.get("reuse_review")
            )
            reuse = requested and slide_sections(p.get("sections") or [])
            if reuse:
                body = []
                stage = "Slide generation"
                progress(f"{n}/{len(records)} · Creating slides from saved review…")
            else:
                body = evidence(p, home, cfg, progress)
                advance("Full review")

            def checkpoint(sections):
                store(
                    home / "runs" / stamp / (p["id"] + ".json"),
                    dict(
                        title=p["title"],
                        fingerprint=p.get("fingerprint"),
                        model=cfg["model"],
                        sections=sections,
                    ),
                )
                if slide_sections(sections):
                    advance("Slide generation")

            result = generate(
                p,
                body,
                dict(
                    cfg,
                    reuse_review=bool(reuse),
                    review_checkpoint=checkpoint,
                    run_dir=home / "runs" / stamp,
                    draft_home=home,
                ),
                token,
            )
            advance("Export")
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
                        if (
                            name == "review.md"
                            and reuse
                            and (dst / name).is_file()
                            and p["sections"] == db.get(p["id"], {}).get("sections")
                        ):
                            continue
                        (Path(tmp) / "papers" / p["id"] / name).replace(dst / name)
                except OSError:
                    shutil.copytree(backup, dst, dirs_exist_ok=True)
                    raise
            draft_path(home, p).unlink(missing_ok=True)
            sections = result.get("sections", [])
            flagged = len(sections) - len(slide_sections(sections))
            report.append(
                (p["title"], f"Saved · {flagged} unverified" if flagged else "Saved")
            )
        except Exception as exc:
            elapsed_seconds = round(monotonic() - started)
            if isinstance(exc, (TimeoutError, requests.Timeout)):
                error = f"{stage} timed out after {elapsed_seconds}s. Check model load, context size and timeout."
            else:
                error = f"{stage} failed after {elapsed_seconds}s · {str(exc) or type(exc).__name__}"
            report.append((p["title"], error[:250]))
            if getattr(getattr(exc, "response", None), "status_code", 0) in (
                401,
                403,
                402,
                429,
            ):
                break
        finally:
            elapsed[stage] = round(monotonic() - started, 2)
    store(
        home / "runs" / (stamp + ".json"),
        dict(model=cfg["model"], results=report, stage_seconds=timings),
    )
    return report
