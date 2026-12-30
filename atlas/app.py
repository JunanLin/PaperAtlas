"""Native desktop shell. Disk operations run on one worker at a time."""

import datetime as dt
import sys
import traceback
from html import escape as esc
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QToolTip,
    QWidget,
)

from . import __version__
from .batch import plan, previous, run_batch
from .citations import BOTH, IN, MODES, OUT
from .connect import configure as setup_strata
from .credentials import load_key
from .decks import short, write_deck
from .discovery import (
    DigestSchedule,
    FeedUnavailable,
    bio_url,
    date_summary,
    digest,
    doi_id,
    journal_lookup,
    paper_url,
    read_crossref_dates,
    resolve,
    save_date,
    save_digest,
    web_url,
)
from .extract import TOPICS, classify, reviewed, set_family
from .help import MISSING, TIMELINE, HoverHelp, help_button
from .index import load, scan
from .installer import VERSION, install, managed
from .library import read, store
from .map import Timeline
from .preview import PaperView, Preview, edit_prompt
from .prompt_editor import manage
from .prompts import save_choices
from .review import draft_path, markdown, slide_sections
from .source import source_file
from .transport import tunnel
from .widgets import CSS, Stepper, button, label, open_file, panel, row, settings

DEFAULTS = dict(
    root=str(Path.home() / "Zotero"),
    style="Atlantic",
    master="",
    endpoint="http://127.0.0.1:11434/v1",
    model="",
    auto=False,
    daily=False,
    lookup=False,
    Core="quantum chemistry, electronic structure, protein model, protein language, protein structure, quantum simulation, variational quantum",
    Adjacent="transformer, diffusion model, geometric learning, molecular dynamics, representation learning, quantum algorithm",
    Explore="optimization, generalization, reasoning, sampling, attention, scientific computing",
)


class Task(QThread):
    status = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.error = ""

    def run(self):
        try:
            self.result = self.fn(self.status.emit)
        except Exception as e:
            self.error = str(e) or type(e).__name__
            traceback.print_exc()


class Window(QMainWindow):
    def __init__(self, home):
        super().__init__()
        self.home = home
        self.cfg = DEFAULTS | read(home / "settings.json", {})
        self.cfg.update(extractor="MinerU", miner_tier="basic", MinerU=str(managed()))
        self.cfg.pop("Marker", None)
        self.token = load_key(home, self.cfg)
        # Unattended transfers require session-level opt-in.
        self.cfg["auto"] = False
        self.reuse_review = False
        self.db = {}
        self.checked = set()
        self.job = None
        self.active = read(home / "selection.json", "")
        self.digest_schedule = DigestSchedule()
        self.setWindowTitle(
            f"{QApplication.applicationName()}  ·  {__version__} preview"
        )
        self.resize(1330, 850)
        self.setMinimumSize(1080, 675)
        base = QWidget()
        self.setCentralWidget(base)
        layout = QHBoxLayout(base)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        rail, left = panel(layout, 16)
        rail.setFixedWidth(180)
        rail.setObjectName("rail")
        left.addSpacing(10)
        left.addWidget(label("PaperAtlas", "brand"))
        left.addSpacing(18)
        left.addWidget(label("WORKSPACE", "muted"))
        self.nav = []
        for i, s in enumerate(["Library", "Citation map", "Daily digest"]):
            b = button(s, lambda i=i: self.navigate(i), "nav")
            b.setCheckable(True)
            left.addWidget(b)
            self.nav.append(b)
        left.addStretch()
        self.connection = label("", "muted")
        left.addWidget(self.connection)
        self.dialog_open = False
        self.monitor = QTimer(self)
        self.monitor.timeout.connect(self.check_tunnel)
        self.monitor.start(4000)
        self.count = label("", "muted")
        left.addWidget(self.count)
        self.sync_button = button("Sync local papers", self.sync, "nav")
        self.sync_button.setToolTip(
            "Check the source folder now. Automatic sync runs hourly."
        )
        left.addWidget(self.sync_button)
        left.addWidget(button("Manage families", self.manage_families, "nav"))
        for name, cb in [
            ("Prompts", self.manage_prompts),
            ("Preferences", self.configure),
        ]:
            left.addWidget(button(name, cb, "nav"))
        _, right = panel(layout, 20)
        self.title = label("Library", "title")
        self.title.setMinimumWidth(225)
        self.export = button("Export PowerPoint", self.combine, "primary")
        self.clear = button("Uncheck all", self.uncheck)
        self.review_action = button("Review selected", self.batch, "primary")
        self.cancel_batch = button("Stop after this paper", self.stop_batch)
        self.cancel_batch.hide()
        self.export.setObjectName("")
        right.addLayout(
            row(
                self.title,
                None,
                self.cancel_batch,
                self.clear,
                self.review_action,
                self.export,
            )
        )
        self.main = QStackedWidget()
        right.addWidget(self.main, 1)
        self.status = label("Starting…")
        right.addWidget(self.status)
        browser, col = panel()
        self.main.addWidget(browser)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search titles, authors, methods, years…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.topic = QComboBox()
        self.collection = QComboBox()
        self.sort = QComboBox()
        self.sort.addItems(["Newest first", "Oldest first", "Author"])
        for c in [self.topic, self.collection, self.sort]:
            c.currentIndexChanged.connect(self.filter)
        self.topic.setMaximumWidth(285)
        self.collection.setMaximumWidth(180)
        self.select_all = button("Select All", self.toggle_visible)
        self.select_all.setToolTip(
            "Check or uncheck only the papers shown here. Uncheck all also clears hidden papers."
        )
        col.addLayout(
            row(self.select_all, self.search, self.topic, self.collection, self.sort)
        )
        splitter = QSplitter()
        col.addWidget(splitter, 1)
        self.list = QListWidget()
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self.select)
        self.list.itemChanged.connect(self.check)
        splitter.addWidget(self.list)
        self.view = QStackedWidget()
        splitter.addWidget(self.view)
        splitter.setSizes([360, 666])
        detail, stack = panel()
        self.detail = detail
        self.splitter = splitter
        self.view.addWidget(detail)
        self.close_panel = button("Close", lambda: self.pick_map(None))
        stack.addWidget(self.close_panel)
        self.map_selection = False
        self.doc = PaperView(self.jump)
        stack.addWidget(self.doc)
        more = button("More", lambda: None)
        menu = QMenu(more)
        for name, func in [
            ("Open Slide File", lambda: self.file("slides.pptx")),
            ("Review Markdown", lambda: self.file("review.md")),
            ("Edit source Markdown", self.source_options),
            ("Export original pages", self.layout_packet),
            ("Review prompt", self.inspect_prompt),
            ("Change family", self.family),
            ("Timeline date", self.dates),
            (
                "Open review folder",
                lambda: open_file(self.home / "papers" / self.active),
            ),
        ]:
            action = menu.addAction(name, func)
            if name == "Open Slide File":
                self.open_slides = action
            if name == "Review Markdown":
                self.summary_action = action
        more.setMenu(menu)
        self.preview_button = button("View slides", self.preview_slides)
        self.slides_button = button("View slides", lambda: self.file("slides.pptx"))
        self.read_button = button("Read review", self.read_review)
        pdf_button = button("PDF", lambda: open_file(self.paper()["path"]))
        review_button = button("Review paper", lambda: self.batch(True), "primary")
        self.actions = [
            pdf_button,
            self.slides_button,
            self.preview_button,
            self.read_button,
            review_button,
            more,
        ]
        stack.addLayout(row(self.read_button, self.preview_button, self.slides_button))
        stack.addLayout(row(pdf_button, review_button, more))
        map_page, ml = panel()
        self.view.addWidget(map_page)
        self.map_controls, controls_layout = panel(ml)
        self.map = Timeline(self.pick_map, self.home)
        self.timeline = QComboBox()
        self.timeline.addItems(MODES)
        timeline_help = help_button(self, TIMELINE)
        dates_help = help_button(self, MISSING)
        update_counts = button("Update citation counts", self.counts)
        update_counts.setToolTip(
            "Refresh the whole library via OpenAlex. Sends DOIs, then normalized titles for unmatched papers. No PDFs are sent."
        )
        self.timeline.currentIndexChanged.connect(lambda _: self.render())
        self.find_button = button("Find missing dates", self.find_dates)
        self.find_button.setToolTip(
            "Check missing dates for the current timeline and filter."
        )
        self.papers_toggle = button("Show list", self.toggle_list)
        self.exclude_reviews = button("Exclude reviews", self.filter, "reviews")
        self.exclude_reviews.setCheckable(True)
        self.exclude_reviews.setToolTip(
            "Hide likely review articles and surveys based on titles and abstracts. Click again to restore them."
        )
        controls_layout.addLayout(
            row(
                label("Timeline"),
                self.timeline,
                timeline_help,
                None,
                self.find_button,
                dates_help,
            )
        )
        controls_layout.addLayout(
            row(
                self.papers_toggle,
                self.exclude_reviews,
                update_counts,
                None,
                button("−", lambda: self.map.zoom(0.7)),
                button("+", lambda: self.map.zoom(1.45)),
                button("Fit", self.map.fit),
            )
        )
        self.map.external = read(self.home / "counts.json", {})
        self.map.preview = self.preview_slides
        legend = label(
            f'<b style="color:{OUT}">Cites →</b> &nbsp; <b style="color:{IN}">← Cited by</b> &nbsp; <b style="color:{BOTH}">↔ Both</b> &nbsp; Thicker · more mentions &nbsp; Dashed · check evidence'
        )
        legend.setWordWrap(True)
        legend.setToolTip(
            "Arrows point to the cited paper. Width reflects repeated in-text citations. Frequency alone cannot establish dependence. Hover over a line to see the evidence. Dashed lines flag uncertain chronology or a match outside a clear reference section."
        )
        controls_layout.addWidget(legend)
        self.map_hint = label("")
        self.map_hint.setWordWrap(True)
        controls_layout.addWidget(self.map_hint)
        self.map_stack = QStackedWidget()
        self.map_stack.addWidget(self.map)
        self.preview = Preview(self.render)
        self.map_stack.addWidget(self.preview)
        self.map_stack.currentChanged.connect(
            lambda i: self.map_controls.setVisible(i == 0)
        )
        ml.addWidget(self.map_stack)
        daily, dl = panel()
        self.main.addWidget(daily)
        dl.addLayout(
            row(
                label("Public feeds ranked locally against your keywords."),
                None,
                button("Fetch new papers", self.fetch, "primary"),
            )
        )
        self.history = QComboBox()
        self.history.currentIndexChanged.connect(lambda _: self.show_digest())
        dl.addLayout(
            row(
                label("Digest history"),
                self.history,
                None,
                button("Edit interests", self.configure),
            )
        )
        limits, limits_layout = panel(dl, 14)
        limits.setObjectName("limits")
        controls = row(label("Next fetch limits"), None)
        for name, n in zip(["Maximum", "Core", "Adjacent", "Explore"], [12, 6, 4, 2]):
            spin = Stepper(name)
            spin.setRange(0, 100)
            spin.setValue(self.cfg.get("cap" + name, n))
            spin.valueChanged.connect(
                lambda v, key="cap" + name: self.set_limit(key, v)
            )
            group = row(label(name), spin)
            group.setSpacing(7)
            controls.addLayout(group)
            if name != "Explore":
                controls.addStretch()
        limits_layout.addLayout(controls)
        self.feed_notice = label("")
        self.feed_notice.setWordWrap(True)
        self.feed_notice.hide()
        dl.addWidget(self.feed_notice)
        self.feed = QTextBrowser()
        self.feed.document().setDocumentMargin(20)
        self.feed.setOpenLinks(False)
        self.expanded = set()
        self.feed.anchorClicked.connect(self.feed_link)
        dl.addWidget(self.feed)
        self.navigate(0)
        self.refresh()
        self.sync_pending = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync)
        self.timer.start(60 * 60 * 1000)
        self.digest_timer = QTimer(self)
        self.digest_timer.timeout.connect(self.minute_tick)
        self.digest_timer.start(60_000)
        self.startup_sync = QTimer(self)
        self.startup_sync.setSingleShot(True)
        self.startup_sync.timeout.connect(self.sync)
        self.startup_sync.start(250)

    def layout_packet(self):
        from .visuals import packet

        p = self.paper()
        folder = self.home / "layout" / p["fingerprint"]
        self.run(
            lambda progress: packet(p, folder, progress), lambda: open_file(folder)
        )

    def toggle_list(self):
        self.list.setHidden(not self.list.isHidden())
        self.papers_toggle.setText("Show list" if self.list.isHidden() else "Hide list")

    def find_dates(self):
        if self.job:
            return self.busy()
        mode = self.timeline.currentIndex()
        journal = mode == 1

        def has_id(p):
            if journal:
                doi = doi_id(p) or p.get("matched_doi", "")
                return bool(
                    doi and not doi.lower().startswith(("10.48550/arxiv.", "10.1101/"))
                )
            return bool(doi_id(p) or p.get("arxiv"))

        records = [
            self.db[k].copy()
            for k in self.visible_ids
            if (
                len(self.map.dates[k][0]) < 10
                if journal
                else len(self.db[k]["first"]) < 10 and not self.db[k].get("manual_date")
            )
            and (
                has_id(self.db[k])
                or (self.db[k].get("title") and self.db[k].get("author"))
            )
        ]
        if not records:
            return QMessageBox.information(
                self,
                "Timeline dates",
                "No missing dates to look up in this filter.",
            )
        missing = sum(not has_id(p) for p in records)
        ask = QMessageBox(self)
        ask.setWindowTitle("Find missing dates")
        count = len(records)
        years = 0 if journal else sum(len(p["first"]) == 4 for p in records)
        ask.setText(
            f"Look up {MODES[mode].lower()} dates for {count} {'paper' if count == 1 else 'papers'}?"
            + (f"\nYear only · {years}" if years else "")
        )
        ask.setInformativeText(
            "Check journal DOIs with Crossref. This preserves first appearance dates."
            if journal
            else "PaperAtlas checks public IDs with Crossref, OpenAlex, PubMed, arXiv and bioRxiv. Dates may come from preprints. Zotero stays unchanged."
        )
        ask.setStandardButtons(QMessageBox.Cancel)
        run = ask.addButton("Find dates", QMessageBox.AcceptRole)
        check = QCheckBox(f"Include titles for papers without usable IDs ({missing})")
        if missing:
            ask.setCheckBox(check)
            ask.setInformativeText(
                ask.informativeText()
                + " Check the box to search OpenAlex by title when an ID is missing."
            )

        def update():
            n = len(records) - (0 if check.isChecked() else missing)
            run.setEnabled(n > 0)
            run.setText(f"Find dates ({n})")

        check.toggled.connect(update)
        update()
        ask.exec()
        if ask.clickedButton() != run:
            return
        include = check.isChecked()
        if not include:
            records = [p for p in records if has_id(p)]

        def task(progress):
            found = issues = 0
            for i, p in enumerate(records, 1):
                progress(f"Checking date {i} of {len(records)}")
                updated = (journal_lookup if journal else resolve)(
                    p, allow_title=include
                )
                save_date(self.home, updated)
                found += (
                    len(updated.get("journal_date" if journal else "first", "")) == 10
                )
                issues += bool(
                    updated.get("journal_errors" if journal else "date_errors")
                )
            return f"Exact dates found · {found} of {len(records)}" + (
                f" · Incomplete lookups · {issues}" if issues else ""
            )

        self.run(task, self.refresh)

    def counts(self):
        from .discovery import citation_counts

        records = list(self.db.values())

        def task(progress):
            counts = citation_counts(records, progress)
            store(self.home / "counts.json", counts)
            return f"Updated {len(counts)} OpenAlex records. Unmatched papers use local counts."

        def show():
            self.map.external = read(self.home / "counts.json", {})
            self.map.update()

        self.run(task, show)

    def set_limit(self, key, value):
        self.cfg[key] = value
        store(self.home / "settings.json", self.cfg)

    def pick_map(self, k):
        if k is None:
            self.list.setCurrentRow(-1)
            self.active = ""
            self.map_selection = False
            self.render()
        else:
            row_index = self.visible_ids.index(k)
            if self.list.currentRow() == row_index:
                self.select(self.list.currentItem())
            else:
                self.list.setCurrentRow(row_index)

    def navigate(self, i):
        if self.view.indexOf(self.detail) < 0:
            self.view.insertWidget(0, self.detail)
        self.close_panel.setVisible(i == 1)
        self.map_selection = False
        was_map = getattr(self, "on_map", False)
        self.on_map = i == 1
        self.slides_button.setVisible(not self.on_map)
        self.preview_button.setVisible(self.on_map)
        self.open_slides.setVisible(self.on_map)
        self.list.setHidden(i == 1)
        self.papers_toggle.setText("Show list")
        self.select_all.setVisible(i == 0)
        if i == 1:
            QTimer.singleShot(30, self.map.fit)
        for j, b in enumerate(self.nav):
            b.setChecked(j == i)
        self.title.setText(self.nav[i].text())
        self.main.setCurrentIndex(int(i == 2))
        self.view.setCurrentIndex(int(i == 1))
        if i == 1:
            self.splitter.addWidget(self.detail)
            self.detail.hide()
        elif i == 0:
            self.detail.show()
            if not self.active and self.list.count():
                self.list.setCurrentRow(0)
        if was_map != self.on_map and self.exclude_reviews.isChecked():
            self.filter()
        self.export.setVisible(i != 2)
        self.show_count()
        self.render()

    def paper(self):
        return self.db.get(self.active)

    def file(self, s):
        open_file(self.home / "papers" / self.active / s)

    def strata(self):
        if self.job:
            return self.busy()
        self.dialog_open = True
        try:
            updated = setup_strata(self, Task)
            if updated:
                self.cfg.update(updated)
                store(self.home / "settings.json", self.cfg)
        finally:
            self.dialog_open = False
        self.check_tunnel()

    def check_tunnel(self):
        import time

        if self.dialog_open or self.job:
            return
        route = self.cfg.get("route")
        self.connection.setText(
            "Tailscale · direct"
            if route == "tailscale"
            else "SSH · connected"
            if tunnel.live()
            else "SSH · offline"
            if route == "ssh"
            else ""
        )
        if route == "ssh" and not tunnel.live() and time.monotonic() >= tunnel.retry:
            self.connection.setText("SSH · connecting")

            def connect(progress):
                tunnel.start(self.cfg)
                return (
                    "SSH connected · enter an API key in Preferences if required"
                    if not self.token
                    else "SSH connected"
                )

            self.run(connect, self.tunnel_done)

    def tunnel_done(self):
        self.connection.setText("SSH · connected")

    def setup_miner(self):
        from PySide6.QtCore import Qt

        dialog = QProgressDialog("Starting MinerU setup…", None, 0, 0, self)
        dialog.setWindowTitle("Installing MinerU " + VERSION)
        dialog.setWindowModality(Qt.ApplicationModal)
        dialog.setWindowFlag(Qt.WindowCloseButtonHint, False)
        dialog.setMinimumWidth(470)
        job = Task(install)
        self.job = job
        job.status.connect(dialog.setLabelText)
        job.finished.connect(dialog.accept)
        job.start()
        while job.isRunning():
            dialog.exec()
        job.wait()
        self.job = None
        dialog.deleteLater()
        if job.error:
            QMessageBox.warning(self, "MinerU setup", job.error)
            return None
        return job.result

    def require_miner(self):
        if Path(self.cfg.get("MinerU", "")).is_file():
            return True
        path = self.setup_miner()
        if not path:
            return False
        self.cfg.update(MinerU=str(path), miner_tier="basic")
        store(self.home / "settings.json", self.cfg)
        return True

    def manage_prompts(self):
        if self.job:
            return self.busy()
        self.dialog_open = True
        try:
            updated = manage(self, [*TOPICS, *self.custom_families(), "Other"])
            if updated is not None:
                store(self.home / "settings.json", updated)
                self.cfg = updated
        finally:
            self.dialog_open = False

    def configure(self):
        if self.job:
            return self.busy()
        self.dialog_open = True
        updated = settings(self)
        self.dialog_open = False
        if updated == "advanced":
            return self.strata()
        if updated:
            if not updated.get("route"):
                tunnel.stop()
            self.cfg = updated
            store(self.home / "settings.json", updated)
            self.sync()

    def busy(self):
        QMessageBox.information(
            self, "Working", "Please wait for the current job to finish."
        )

    def run(self, fn, after=None):
        if self.job:
            return self.busy()
        self.sync_button.setEnabled(False)
        self.job = Task(fn)
        self.status.setText("Working…")
        self.job.status.connect(self.status.setText)
        self.job.finished.connect(lambda: self.finished(after))
        self.job.start()

    def finished(self, after):
        self.cancel_batch.hide()
        job = self.job
        self.job = None
        self.sync_button.setEnabled(True)
        if job.error:
            self.status.setText(short(job.error, 115))
            self.status.setToolTip(job.error)
            if after == self.tunnel_done:
                self.connection.setText("SSH · retry pending")
            elif after != self.after_sync:
                QMessageBox.warning(self, "Task failed", job.error[:700])
        else:
            self.status.setText(short(str(job.result), 110))
            self.status.setToolTip(str(job.result))
            if after:
                after()
        job.deleteLater()

    def minute_tick(self):
        if self.sync_pending:
            self.sync()
        else:
            self.check_digest()

    def sync(self):
        self.sync_pending = bool(self.job or self.dialog_open)
        if self.sync_pending:
            return
        if not Path(self.cfg["root"]).is_dir():
            self.status.setText("Choose your Zotero data folder in Preferences.")
            return
        self.run(
            lambda progress: scan(self.home, self.cfg, progress, self.token),
            self.after_sync,
        )

    def after_sync(self):
        if " 0 updated" not in self.status.text() or set(
            read(self.home / "active.json", [])
        ) != set(self.db):
            self.refresh()
        self.check_digest()

    def check_digest(self):
        if self.job or self.dialog_open:
            return
        if self.cfg["daily"] and self.digest_schedule.due(
            dt.datetime.now(), read(self.home / "digest.json", {})
        ):
            self.fetch(automatic=True)

    def refresh(self):
        self.db = {p["id"]: p for p in load(self.home)}
        self.checked.intersection_update(self.db)
        for c, field, first in [
            (self.topic, "topics", "All themes"),
            (self.collection, "collections", "All collections"),
        ]:
            old = c.currentText()
            c.blockSignals(True)
            c.clear()
            c.addItems(
                [first] + sorted({v for p in self.db.values() for v in p[field]})
            )
            c.setCurrentText(old)
            c.blockSignals(False)
        self.filter()
        self.load_history()

    def filter(self, *args):
        current = self.active
        self.list.blockSignals(True)
        self.list.clear()
        words = self.search.text().lower().split()

        def visible(p):
            if (
                self.on_map
                and self.exclude_reviews.isChecked()
                and p.get("review_signal")
            ):
                return False
            if (
                self.topic.currentIndex() > 0
                and self.topic.currentText() not in p["topics"]
            ):
                return False
            if (
                self.collection.currentIndex() > 0
                and self.collection.currentText() not in p["collections"]
            ):
                return False
            s = " ".join(
                [
                    p["title"],
                    p["author"],
                    p["first"],
                    p["doi"],
                    p["abstract"],
                    str(p["fields"]),
                ]
            ).lower()
            return all(w in s for w in words)

        ordering = "author" if self.sort.currentIndex() == 2 else "first"
        records = sorted(
            filter(visible, self.db.values()),
            key=lambda p: p[ordering],
            reverse=self.sort.currentIndex() == 0,
        )
        self.visible_ids = [p["id"] for p in records]
        if self.on_map and current not in self.visible_ids:
            self.map_selection = False
        selected = 0
        for i, p in enumerate(records):
            item = QListWidgetItem(
                f"{p['author']}   ·   {p['first'] or 'Undated'}\n{short(p['title'], 85)}"
            )
            item.setData(Qt.UserRole, p["id"])
            item.setCheckState(Qt.Checked if p["id"] in self.checked else Qt.Unchecked)
            self.list.addItem(item)
            if current == p["id"]:
                selected = i
        self.list.blockSignals(False)
        self.list.setCurrentRow(
            -1 if self.on_map and not self.map_selection else selected
        )
        if not records or (self.on_map and not self.map_selection):
            self.select(None)
        self.show_count()

    def select(self, item, *args):
        self.active = item.data(Qt.UserRole) if item else ""
        if self.on_map:
            self.map_selection = bool(item)
            if item:
                self.map.focus_paper()
        self.render()

    def render(self):
        p = self.paper()
        for b in self.actions:
            b.setEnabled(bool(p))
        deck = self.deck_path(p)
        self.slides_button.setEnabled(bool(deck))
        self.open_slides.setEnabled(bool(deck))
        self.preview_button.setEnabled(bool(deck))
        self.preview_button.setToolTip(
            "Open slides in the map"
            if deck
            else "Select a paper with a saved review to preview slides."
        )
        self.summary_action.setEnabled(bool(p and reviewed(p)))
        has_draft = bool(p and draft_path(self.home, p).is_file())
        self.read_button.setText("Read draft" if has_draft else "Read review")
        self.read_button.setEnabled(
            has_draft
            or bool(
                p
                and reviewed(p)
                and (self.home / "papers" / p["id"] / "review.md").is_file()
            )
        )
        self.export.setEnabled(bool(self.checked or deck))
        if self.on_map:
            if self.map_selection and p:
                if self.detail.isHidden():
                    self.detail.show()
                    self.splitter.setSizes([225, 740, 435])
            else:
                self.detail.hide()
            self.map_stack.setCurrentIndex(0)
            self.map.draw(
                p if self.map_selection else None,
                {k: self.db[k] for k in self.visible_ids},
                self.timeline.currentIndex(),
            )
            unknown = sum(not value for value, _ in self.map.dates.values())
            if p:
                value, src = self.map.dates[p["id"]]
                hint = f"{value or 'Unknown'} · {src} · {short(p['title'], 46)}"
            elif self.visible_ids:
                hint = "Select a dot to highlight its citations. Hover over a line for evidence."
            else:
                hint = "No papers match these filters."
            if unknown:
                hint += f"  ·  {unknown} undated"
            self.map_hint.setText(hint)
            self.map_hint.setToolTip(
                "Year-only dates use July 1. Month-only dates use the 15th. Unknown dates appear on the right."
            )
        if not p:
            return self.doc.display(
                "No matching papers. Try changing the filters or choosing a source folder in Preferences."
            )
        refs = [
            k
            for k in self.db
            if (k in p["links"] or p["id"] in self.db[k]["links"])
            and not (
                self.on_map
                and self.exclude_reviews.isChecked()
                and self.db[k].get("review_signal")
            )
        ]
        h = f"""<span style="color:#ba4908"><b>{esc("  /  ".join(p["topics"]))}</b></span> &nbsp; <a href="paperatlas:family">Change family</a>
        <h2 style="font-size:22px">{esc(p["title"])}</h2>
        <p>{esc(p["author"])} · First appearance · {esc(p["first"] or "Unknown")} ({esc(p["date_source"])})<br>
        {esc(previous(p))} · {len(refs)} {"citation match" if len(refs) == 1 else "citation matches"}</p>"""
        if has_draft:
            h += "<p><b>Review draft available.</b> No new slides were saved. Open Read draft to inspect the quotations.</p>"
        elif sections := p.get("sections"):
            flagged = len(sections) - len(slide_sections(sections))
            if flagged:
                h += f"<p><b>Check quotations</b> · {flagged} of {len(sections)} sections excluded from slides.</p>"
        links = []
        if url := paper_url(p):
            links.append(f'<a href="{esc(url)}">Open original paper ↗</a>')
        if not p.get("manual_date") and (source := web_url(p.get("date_url"))):
            if source.startswith("https://api.crossref.org/works/"):
                links.append('<a href="paperatlas:dates">Verify date</a>')
            else:
                links.append(f'<a href="{esc(source)}">Verify date ↗</a>')
        if (
            p.get("journal_date")
            and p["journal_date"] != p["first"]
            and web_url(p.get("journal_url"))
        ):
            links.append(
                f'<a href="paperatlas:dates">Journal publication · {esc(p["journal_date"])}</a>'
            )
        if links:
            h += "<p>" + " · ".join(links) + "</p>"
        h += "<h3>Abstract</h3>" + esc(p["abstract"] or "No abstract available.")

        def citation(k):
            outgoing = k in p["links"]
            incoming = p["id"] in self.db[k]["links"]
            direction, color = (
                ("Both", BOTH)
                if outgoing and incoming
                else ("Cites", OUT)
                if outgoing
                else ("Cited by", IN)
            )
            return f'<p><b style="color:{color}">{direction}</b> · <a href="{esc(k)}">{esc(self.db[k]["title"])}</a></p>'

        self.doc.display(
            h,
            deck,
            [citation(k) for k in refs],
        )

    def deck_path(self, p):
        if p and reviewed(p):
            path = self.home / "papers" / p["id"] / "slides.pptx"
            if path.is_file():
                return path

    def toggle_visible(self):
        ids = set(self.visible_ids)
        if ids <= self.checked:
            self.checked.difference_update(ids)
        else:
            self.checked.update(ids)
        self.filter()

    def show_dates(self):
        p = self.paper().copy()
        dates = p.get("crossref_dates", {}).copy()

        def show():
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Publication dates")
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText(date_summary(p, dates))
            dialog.setTextInteractionFlags(Qt.TextSelectableByMouse)
            dialog.setStandardButtons(QMessageBox.Close)
            publisher = dialog.addButton("Open paper", QMessageBox.ActionRole)
            raw = dialog.addButton("Crossref JSON", QMessageBox.ActionRole)
            dialog.exec()
            if dialog.clickedButton() == publisher:
                self.jump(paper_url(p))
            elif dialog.clickedButton() == raw:
                self.jump(p.get("journal_url") or p["date_url"])

        if dates or self.job:
            return show()

        def load_dates(progress):
            progress("Reading publication dates from Crossref…")
            import requests

            try:
                dates.update(read_crossref_dates(p))
            except (requests.RequestException, ValueError):
                return "Crossref unavailable · showing saved date"
            return "Publication dates · Crossref"

        self.run(load_dates, show)

    def jump(self, k):
        if k == "paperatlas:family":
            return self.family()
        if k == "paperatlas:dates":
            return self.show_dates()
        if web_url(k):
            QDesktopServices.openUrl(QUrl(k))
            return
        if k in self.db:
            self.active = k
            self.search.clear()
            self.topic.setCurrentIndex(0)
            self.collection.setCurrentIndex(0)
            self.active = k
            self.filter()

    def check(self, item):
        k = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            self.checked.add(k)
        else:
            self.checked.discard(k)
        self.show_count()

    def stop_batch(self):
        self.stop_requested = True
        self.cancel_batch.setText("Stopping…")

    def batch(self, single=False):
        if self.job:
            return self.busy()
        if not self.cfg.get("model") or not self.cfg.get("endpoint"):
            if (
                QMessageBox.question(
                    self,
                    "Set up a review model",
                    "Reviews need a model connection. Enter a base URL, API key if required, and chat model ID, or connect over SSH / Tailscale. Open Preferences now?",
                )
                == QMessageBox.Yes
            ):
                self.configure()
            return
        ids = {self.active} if single else set(self.checked)
        papers = sorted(
            (self.db[k] for k in ids if k in self.db),
            key=lambda p: p["title"].casefold(),
        )
        if not papers:
            return
        self.dialog_open = True
        try:
            chosen = plan(self, papers)
        finally:
            self.dialog_open = False
        if not chosen:
            return
        if not self.reuse_review or any(
            not slide_sections(p.get("sections") or []) for p in chosen
        ):
            if not self.require_miner():
                return
        self.stop_requested = False
        self.cancel_batch.setText("Stop after this paper")
        self.cancel_batch.show()

        def process(progress):
            report = run_batch(
                chosen,
                self.db,
                self.home,
                dict(
                    self.cfg,
                    **self.session_prompts,
                    reuse_review=self.reuse_review,
                    published_figures=self.published_figures,
                ),
                self.token,
                progress,
                lambda: self.stop_requested,
            )
            failures = [
                f"{error} · {title}"
                for title, error in report
                if not error.startswith("Saved")
            ]
            warnings = sum(status.startswith("Saved ·") for _, status in report)
            summary = f"Saved {len(report) - len(failures)} of {len(chosen)} · {len(failures)} failed · {len(chosen) - len(report)} not started"
            if warnings:
                summary += f" · Check quotations in {warnings} reviews"
            return failures[0] + " · " + summary if failures else summary

        self.run(process, self.refresh)

    def show_count(self):
        ids = set(getattr(self, "visible_ids", []))
        self.select_all.setEnabled(bool(ids))
        self.select_all.setText(
            "Deselect All" if ids and ids <= self.checked else "Select All"
        )
        self.export.setEnabled(bool(self.checked or self.deck_path(self.paper())))
        self.review_action.setVisible(
            bool(self.checked) and self.main.currentIndex() == 0
        )
        self.review_action.setText(f"Review checked ({len(self.checked)})")
        hidden = len(self.checked - ids)
        self.count.setText(
            f"{len(ids)} of {len(self.db)} papers"
            + (f"\n{hidden} checked outside filter" if hidden else "")
        )
        self.export.setText(
            f"Export checked ({len(self.checked)})"
            if self.checked
            else "Export PowerPoint"
        )
        self.clear.setVisible(bool(self.checked) and self.main.currentIndex() == 0)

    def uncheck(self):
        self.checked.clear()
        self.filter()

    def combine(self):
        if self.job:
            return self.busy()
        chosen = self.checked or {self.active}
        papers = sorted(
            (p for k, p in self.db.items() if k in chosen),
            key=lambda p: p["first"] or "9999",
        )
        missing = sum(not reviewed(p) for p in papers)
        if missing:
            QMessageBox.information(
                self,
                "Reviews needed",
                f"Missing reviews · {missing}. Review these papers or uncheck them before exporting.",
            )
            return
        if not papers:
            return
        dest = QFileDialog.getSaveFileName(
            self,
            "Combine in chronological order",
            "Literature review.pptx",
            "PowerPoint (*.pptx)",
        )[0]
        if dest:

            def export(progress):
                write_deck(papers, dest, self.cfg["style"], self.cfg["master"])
                return f"Exported {len(papers)} papers in chronological order."

            self.run(export, lambda: open_file(dest))

    def read_review(self):
        from PySide6.QtWidgets import QDialog, QVBoxLayout

        p = self.paper()
        dialog = QDialog(self)
        dialog.setWindowTitle("Review · " + short(p["title"], 70))
        dialog.resize(800, 720)
        layout = QVBoxLayout(dialog)
        view = QTextBrowser()
        view.setOpenLinks(False)
        view.document().setDocumentMargin(24)
        from PySide6.QtGui import QTextDocument

        draft = read(draft_path(self.home, p))
        if draft:
            dialog.setWindowTitle("Review draft · " + short(p["title"], 70))
            content = markdown(
                dict(
                    p,
                    **draft,
                    mode="Draft · no new slides",
                    model=draft["review_model"],
                ),
                self.db,
            )
        else:
            content = (self.home / "papers" / p["id"] / "review.md").read_text(
                encoding="utf8"
            )
        view.document().setMarkdown(
            content,
            QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML,
        )
        layout.addWidget(view)
        layout.addWidget(button("Close", dialog.accept))
        dialog.exec()
        dialog.deleteLater()

    def preview_slides(self):
        if not self.deck_path(self.paper()) or not self.map_selection:
            return
        self.map.cancel_pan()
        self.detail.hide()
        try:
            self.preview.load(self.home / "papers" / self.active / "slides.pptx")
            self.map_stack.setCurrentIndex(1)
        except Exception as e:
            self.render()
            QMessageBox.warning(self, "Cannot load presentation", str(e))

    def custom_families(self):
        names = set(self.cfg.get("families", []))
        names.update(
            p["manual_family"] for p in self.db.values() if p.get("manual_family")
        )
        return sorted(names - set(TOPICS) - {"Other"}, key=str.casefold)

    def manage_families(self):
        from PySide6.QtWidgets import QDialog, QVBoxLayout

        if self.job:
            return self.busy()
        d = QDialog(self)
        d.setWindowTitle("Manage families")
        d.setMinimumWidth(440)
        layout = QVBoxLayout(d)
        layout.addWidget(
            label("Custom families · assign from Change family in paper details")
        )
        choices = QComboBox()
        choices.addItems(self.custom_families())
        layout.addWidget(choices)
        name = QLineEdit()
        name.setPlaceholderText("New family name")
        name.setMaxLength(60)
        notice = label("Built-in families stay available for automatic classification.")

        def update(remove=False):
            families = self.custom_families()
            if remove:
                current = choices.currentText()
                if not current:
                    return
                if any(p.get("manual_family") == current for p in self.db.values()):
                    notice.setText("Reassign papers in this family before removing it.")
                    return
                families.remove(current)
                for assignments in self.cfg.get("prompt_families", {}).values():
                    assignments.pop(current, None)
            else:
                value = " ".join(name.text().split())
                if not value or value.casefold() in {
                    k.casefold()
                    for k in [*TOPICS, "Other", "Automatic", "All themes", *families]
                }:
                    notice.setText("Choose a unique, nonempty name.")
                    return
                families.append(value)
                name.clear()
            self.cfg["families"] = families
            store(self.home / "settings.json", self.cfg)
            choices.clear()
            choices.addItems(self.custom_families())
            if not remove:
                choices.setCurrentText(value)
            notice.setText("Family removed." if remove else "Family added.")

        layout.addLayout(row(name, button("Add family", update, "primary")))
        layout.addWidget(notice)
        layout.addLayout(
            row(
                button("Remove selected", lambda: update(True)),
                None,
                button("Done", d.accept),
            )
        )
        self.dialog_open = True
        try:
            d.exec()
        finally:
            self.dialog_open = False
            d.deleteLater()

    def family(self):
        if self.job:
            return self.busy()
        p = self.paper().copy()
        automatic = "Automatic · " + " / ".join(classify(p))
        choices = [automatic, *TOPICS, *self.custom_families(), "Other"]
        current = p.get("manual_family", automatic)
        self.dialog_open = True
        try:
            choice, ok = QInputDialog.getItem(
                self,
                "Change family",
                short(p["title"], 80),
                choices,
                choices.index(current),
                False,
            )
        finally:
            self.dialog_open = False
        if not ok or choice == current:
            return
        set_family(p, "" if choice == automatic else choice)

        def save(progress):
            store(self.home / "papers" / p["id"] / "paper.json", p)
            return "Family · " + " / ".join(p["topics"])

        self.run(save, self.refresh)

    def dates(self):
        if self.job:
            return self.busy()
        p = self.paper()
        choices = ["Enter date manually"]
        if p.get("manual_date"):
            choices.append("Remove manual override")
        elif doi_id(p) or p.get("arxiv"):
            choices.append("Look up identifiers online")
        elif p.get("title") and p.get("author"):
            choices.append("Look up by sending title to OpenAlex")
        choice, ok = QInputDialog.getItem(
            self,
            "First appearance date",
            f"Current date: {p['first'] or 'Unknown'} · {p['date_source']}",
            choices,
            0,
            False,
        )
        if not ok:
            return
        if choice.startswith("Look"):
            return self.change("date")
        value = ""
        if choice.startswith("Enter"):
            value, ok = QInputDialog.getText(
                self, "Manual date", "YYYY, YYYY-MM or YYYY-MM-DD", text=p["first"]
            )
            if not ok:
                return
            import re

            from .map import day

            if not re.fullmatch(r"\d{4}(-\d{2}){0,2}", value) or not day(value):
                QMessageBox.warning(
                    self, "Invalid date", "Enter a valid calendar date."
                )
                return
        elif not p.get("manual_date"):
            return
        self.change("manual", value)

    def source_options(self):
        if self.job:
            return self.busy()
        if not self.require_miner():
            return
        p = self.paper()
        result = []

        def extract(progress):
            result.append(source_file(p, self.home, self.cfg, progress))
            return "Save edits in this file. PaperAtlas reads them on the next prompt or review."

        self.run(extract, lambda: open_file(result[0]))

    def inspect_prompt(self):
        if self.job:
            return self.busy()
        if not self.require_miner():
            return
        p = self.paper()
        data = []

        def prepare(progress):
            data.append(source_file(p, self.home, self.cfg, progress))
            return "Prompt ready"

        def show():
            self.dialog_open = True
            try:
                prompts = edit_prompt(self, p, data[0])
                if prompts is not None:
                    save_choices(self.cfg, [p], prompts)
                    store(self.home / "settings.json", self.cfg)
            finally:
                self.dialog_open = False

        self.run(prepare, show)

    def change(self, kind, manual=""):
        if self.job:
            return self.busy()
        p = self.paper().copy()

        def process(progress):
            if kind == "manual":
                if manual:
                    p.setdefault("prior_date", [p["first"], p["date_source"]])
                    p.update(manual_date=manual, first=manual, date_source="Manual")
                else:
                    p["first"], p["date_source"] = p.pop("prior_date")
                    p.pop("manual_date")
            elif kind == "date":
                p.update(resolve(p, allow_title=True))

            save_date(self.home, p)
            return (
                "Timeline date · "
                + (p["first"] or "No match")
                + " · "
                + p["date_source"]
                + (
                    " · unavailable: " + ", ".join(p["date_errors"])
                    if kind == "date" and p.get("date_errors")
                    else ""
                )
            )

        self.run(process, self.refresh)

    def fetch(self, automatic=False):
        if self.job:
            return self.busy()
        outcome = {}

        def process(progress):
            try:
                data = digest(self.db.values(), self.cfg, progress)
            except FeedUnavailable as exc:
                outcome["retry"] = True
                return str(exc)
            save_digest(self.home, data)
            outcome.update(saved=True, retry=data.get("retry", False))
            return f"Ranked {data['total']} entries locally"

        def done():
            self.digest_schedule.record(dt.datetime.now(), outcome["retry"])
            if outcome.get("saved"):
                if not automatic or self.history.currentData() in (None, "digest.json"):
                    self.expanded.clear()
                self.load_history(latest=not automatic)
            message = ""
            if outcome["retry"]:
                message = (
                    "Some feeds were unavailable."
                    if outcome.get("saved")
                    else self.status.text()
                )
                if self.cfg["daily"]:
                    message += self.digest_schedule.retry_at.strftime(
                        " Retrying around %H:%M."
                    )
                else:
                    message += " Try Fetch new papers again later."
                self.status.setText(message)
                self.status.setToolTip(message)
            self.feed_notice.setText(message)
            self.feed_notice.setVisible(bool(message))

        self.run(process, done)

    def feed_link(self, url):
        if url.scheme() == "https":
            QDesktopServices.openUrl(url)
        if url.scheme() == "abstract":
            y = self.feed.verticalScrollBar().value()
            self.expanded.symmetric_difference_update([int(url.path())])
            self.show_digest()
            self.feed.verticalScrollBar().setValue(y)

    def load_history(self, latest=False):
        if latest:
            self.expanded.clear()
        previous = self.history.currentData()
        paths = sorted((self.home / "digests").glob("????-??-??*.json"), reverse=True)
        current = read(self.home / "digest.json", {}).get("date")
        self.history.blockSignals(True)
        self.history.clear()
        if current:
            self.history.addItem("Latest · " + current, "digest.json")
        for path in paths:
            if path.stem == current:
                continue
            day, _, suffix = path.stem.partition("_earlier ")
            label_text = day + (
                f" · Earlier list {int(suffix)}" if suffix.isdigit() else ""
            )
            self.history.addItem(label_text, str(path.relative_to(self.home)))
        if previous and not latest:
            self.history.setCurrentIndex(max(0, self.history.findData(previous)))
        self.history.setEnabled(self.history.count() > 1)
        self.history.blockSignals(False)
        self.show_digest()

    def show_digest(self):
        path = self.history.currentData() or "digest.json"
        data = read(self.home / path, {})
        if getattr(self, "digest_key", None) != (path, data.get("date")):
            self.expanded.clear()
            self.digest_key = (path, data.get("date"))
        if not data:
            return self.feed.setPlainText(
                "Fetch arXiv and bioRxiv papers here, or turn on daily downloads in Preferences. Your PDFs stay local."
            )
        h = f"<h2>{data['date']} · {len(data['items'])} recommendations</h2>"
        h += esc(" ".join(data["errors"]))
        for i, item in enumerate(data["items"]):
            url = bio_url(item["url"]) if item["source"] == "bioRxiv" else item["url"]
            abstract = item["summary"]
            text = esc(
                abstract if i in self.expanded else short(abstract, 580)
            ).replace("\n", "<br>")
            if len(abstract) > 580:
                text += f' <a href="abstract:{i}">{"Show less" if i in self.expanded else "Full abstract"}</a>'
            h += f"""<p style="color:#ba4908">{item["tier"]} · {esc(item["source"])} · {esc(", ".join(item["hits"]))}</p>
            <h3><a href="{esc(url)}">{esc(item["title"])}</a></h3><p>{text}</p><br>"""
        self.feed.setHtml(h)

    def closeEvent(self, event):
        if self.job:
            event.ignore()
            self.busy()
        else:
            QToolTip.hideText()
            for timer in (
                self.startup_sync,
                self.timer,
                self.digest_timer,
                self.monitor,
                self.map.timer,
                self.map.center_timer,
            ):
                timer.stop()
            self.map.cancel_pan()
            tunnel.stop()
            store(self.home / "selection.json", self.active)
            super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(
        "PaperAtlas Dev"
        if "PaperAtlas Dev" in sys.executable or "--dev" in sys.argv
        else "PaperAtlas"
    )
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    pal = app.palette()
    pal.setColor(QPalette.Base, QColor("white"))
    pal.setColor(QPalette.Text, QColor("#1c3441"))
    pal.setColor(QPalette.WindowText, QColor("#1c3441"))
    app.setPalette(pal)
    app.setStyleSheet(CSS)
    app.hover_help = HoverHelp(app)
    app.installEventFilter(app.hover_help)
    home = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    if "--self-test" in sys.argv:
        import ssl

        ssl.create_default_context()
        from tempfile import TemporaryDirectory

        from PIL import Image

        with TemporaryDirectory() as td:
            isolated = Path(td)
            root = isolated / "input"
            root.mkdir()
            Image.new("RGB", (128, 128), "white").save(
                root / "Sample_2026_paper.pdf", "PDF"
            )
            store(isolated / "settings.json", dict(root=str(root)))
            scan(isolated, DEFAULTS | dict(root=str(root)))
            window = Window(isolated)
            window.show()
            window.navigate(1)
            assert window.list.count() == 1
            assert not (isolated / "papers" / window.active / "slides.pptx").exists()
            assert not window.grab().isNull()
            print(
                "PaperAtlas self-test passed. Standard data folder:", home, flush=True
            )
            window.close()
        return
    home.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(home / "session.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "PaperAtlas", "PaperAtlas is already running.")
        return
    if not (home / "settings.json").exists() and not (home / "active.json").exists():
        QMessageBox.information(
            None,
            "Welcome to PaperAtlas",
            "Choose a folder of test PDFs or a Zotero data folder. PaperAtlas will index all PDFs inside it and save a local index. Model requests are off by default. Cancel to quit.",
        )
        root = QFileDialog.getExistingDirectory(
            None, "Choose test PDFs or Zotero data folder", str(Path.home())
        )
        if not root:
            return
        store(home / "settings.json", {"root": root})
    win = Window(home)
    win.show()
    app.exec()
