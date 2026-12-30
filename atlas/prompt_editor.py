"""Prompt selection for individual runs and a separate profile-wide editor."""

from copy import deepcopy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .prompts import KEYS, global_text, resolve
from .widgets import button, row

TITLES = ("Full review prompt", "Slide prompt")


def text_editor(title):
    editor = QTextEdit()
    editor.setAccessibleName(title)
    editor.setAcceptRichText(False)
    editor.setTabChangesFocus(True)
    editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
    return editor


class PromptEditor(QTabWidget):
    def __init__(self, cfg, paper):
        super().__init__()
        self.cfg = cfg
        self.paper = paper
        self.setDocumentMode(True)
        self.setMinimumHeight(190)
        self.editors = {}
        self.selectors = {}
        self.choices = {}
        self.drafts = {}
        self.custom = {}
        self.loading = False
        for key, title in zip(KEYS, TITLES):
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 3, 0, 0)
            selector = QComboBox()
            selector.setAccessibleName(title + " preset")
            selector.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            selector.setMaximumWidth(600)
            selector.setToolTip(
                "Automatic · Uses a saved paper choice, then the first mapped family, then the global default.\nFollow family settings · Ignores a saved paper choice. Save this option to remove that override."
            )
            selector.addItem("Automatic", {})
            selector.addItem("Follow family settings", {"family": True})
            selector.addItem("Global default", {"global": True})
            for name in cfg.get("prompt_presets", {}).get(key, {}):
                selector.addItem("Preset · " + name, {"preset": name})
            self.selectors[key] = selector
            editor = text_editor(title)
            editor.setPlaceholderText("Leave blank to use the global default.")
            self.editors[key] = editor
            layout.addLayout(row(QLabel("Preset"), selector, None))
            layout.addWidget(editor)
            self.addTab(page, title)
            self.load(key)
            selector.currentIndexChanged.connect(lambda _, k=key: self.load(k))
            editor.textChanged.connect(lambda k=key: self.edited(k))
        self.setCornerWidget(button("Use global default", self.restore))

    def restore(self):
        key = KEYS[self.currentIndex()]
        self.selectors[key].setCurrentIndex(2)
        self.load(key)

    def show_paper(self, paper):
        self.paper = paper
        for key in KEYS:
            self.selectors[key].setItemText(
                0, "Automatic · " + resolve(self.cfg, paper, key)[1]
            )
            if key not in self.drafts:
                self.load(key)

    def load(self, key):
        combo = self.selectors[key]
        choice = combo.currentData()
        if choice is None:
            self.loading = True
            self.editors[key].setPlainText(self.custom[key])
            self.loading = False
            self.drafts[key] = self.custom[key].strip()
            return
        self.drafts.pop(key, None)
        self.choices[key] = choice
        text, source = resolve(self.cfg, self.paper, key, choice)
        if not choice:
            combo.setItemText(0, "Automatic · " + source)
        if "family" in choice:
            combo.setItemText(1, "Follow family settings · " + source)
        self.loading = True
        self.editors[key].setPlainText(text)
        self.loading = False

    def edited(self, key):
        if self.loading:
            return
        combo = self.selectors[key]
        self.custom[key] = self.editors[key].toPlainText()
        self.drafts[key] = self.custom[key].strip()
        combo.blockSignals(True)
        if combo.itemText(combo.count() - 1) != "Custom edit":
            combo.addItem("Custom edit", None)
        combo.setCurrentIndex(combo.count() - 1)
        combo.blockSignals(False)

    def overrides(self):
        result = {k: v for k, v in self.choices.items() if v}
        for key, text in self.drafts.items():
            result[key] = {"text": text} if text else {"global": True}
        return result

    def values(self):
        return {
            key: editor.toPlainText().strip() or global_text(self.cfg, key)
            for key, editor in self.editors.items()
        }


class PresetPage(QWidget):
    def __init__(self, cfg, key, title, families):
        super().__init__()
        self.key = key
        self.texts = {
            None: global_text(cfg, key),
            **cfg.get("prompt_presets", {}).get(key, {}),
        }
        self.mapping = dict(cfg.get("prompt_families", {}).get(key, {}))
        self.current = None
        layout = QVBoxLayout(self)
        self.select = QComboBox()
        self.select.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.select.setMaximumWidth(310)
        self.select.addItem("Global default", None)
        for name in list(self.texts)[1:]:
            self.select.addItem("Preset · " + name, name)
        self.remove = button("Delete preset", self.delete)
        layout.addLayout(
            row(
                self.select,
                button("Save as new preset", self.create),
                self.remove,
                None,
                button(
                    "Restore built-in",
                    lambda: self.editor.setPlainText(global_text({}, key)),
                ),
            )
        )
        self.editor = text_editor(title)
        layout.addWidget(self.editor, 2)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.families = QListWidget()
        for family in families:
            self.families.addItem(QListWidgetItem(family))
        layout.addWidget(self.families, 1)
        self.select.currentIndexChanged.connect(self.switch)
        self.editor.setPlainText(self.texts[None])
        self.switch()

    def flush(self):
        self.texts[self.current] = self.editor.toPlainText().strip() or global_text(
            {}, self.key
        )
        if self.current:
            for i in range(self.families.count()):
                item = self.families.item(i)
                family = item.data(Qt.UserRole)
                if item.checkState() == Qt.Checked:
                    self.mapping[family] = self.current
                elif self.mapping.get(family) == self.current:
                    self.mapping.pop(family)

    def switch(self):
        self.flush()
        self.current = self.select.currentData()
        self.editor.setPlainText(self.texts[self.current])
        self.remove.setEnabled(bool(self.current))
        self.families.setVisible(bool(self.current))
        self.hint.setText(
            "Select families to use this preset automatically. Checking a family replaces its previous assignment."
            if self.current
            else "Used when no paper override or family preset applies. Create a preset to assign it to families."
        )
        for i in range(self.families.count()):
            item = self.families.item(i)
            family = item.data(Qt.UserRole) or item.text()
            item.setData(Qt.UserRole, family)
            assigned = self.mapping.get(family)
            item.setText(
                family
                + (
                    "   ·   " + assigned
                    if assigned and assigned != self.current
                    else ""
                )
            )
            item.setCheckState(
                Qt.Checked if assigned and assigned == self.current else Qt.Unchecked
            )

    def create(self):
        name, ok = QInputDialog.getText(self, "New preset", "Preset name")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.texts:
            QMessageBox.information(self, "New preset", "That name is already in use.")
            return
        self.texts[name] = self.editor.toPlainText().strip() or global_text(
            {}, self.key
        )
        self.editor.setPlainText(self.texts[self.current])
        self.select.addItem("Preset · " + name, name)
        self.select.setCurrentIndex(self.select.count() - 1)

    def delete(self):
        name = self.current
        if (
            not name
            or QMessageBox.question(
                self,
                "Delete preset",
                f"Delete {name}? Papers using it will follow family or global defaults.",
            )
            != QMessageBox.Yes
        ):
            return
        index = self.select.currentIndex()
        self.select.setCurrentIndex(0)
        self.select.removeItem(index)
        self.texts.pop(name)
        self.mapping = {k: v for k, v in self.mapping.items() if v != name}

    def apply(self, cfg):
        self.flush()
        cfg[self.key] = self.texts.pop(None)
        cfg.setdefault("prompt_presets", {})[self.key] = self.texts
        cfg.setdefault("prompt_families", {})[self.key] = self.mapping
        for saved in cfg.get("paper_prompts", {}).values():
            name = saved.get(self.key, {}).get("preset")
            if name and name not in self.texts:
                saved.pop(self.key)


def manage(parent, families):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Global prompts and presets")
    dialog.resize(850, 650)
    layout = QVBoxLayout(dialog)
    layout.addWidget(
        QLabel(
            "Changes apply across the library. Paper-specific instructions take priority."
        )
    )
    tabs = QTabWidget()
    for key, title in zip(KEYS, TITLES):
        tabs.addTab(PresetPage(parent.cfg, key, title, families), title)
    layout.addWidget(tabs)
    save = button("Save global defaults and presets", dialog.accept, "primary")
    save.setToolTip(
        "Updates both stages for this profile. Existing reviews and slides stay unchanged."
    )
    layout.addLayout(row(None, button("Cancel", dialog.reject), save))
    if dialog.exec():
        cfg = deepcopy(parent.cfg)
        for i in range(tabs.count()):
            tabs.widget(i).apply(cfg)
        cfg.pop("guidance", None)
        return cfg
