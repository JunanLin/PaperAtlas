"""Consistent, wrapped help for widget and item-view tooltips."""

import re
from html import escape

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QLabel,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .widgets import button, row

TIMELINE = """Timeline dates
First appearance · Earliest known preprint or publication date, including manual overrides.
Journal publication · Uses Crossref, publication stamps or Zotero journal dates. A preprint may have no journal record.
Partial dates · A year appears on July 1 and a month on the 15th. Unknown dates appear on the right."""

MISSING = """Find missing dates
Scope · Checks incomplete dates for the current timeline and filtered papers. Zotero stays unchanged.
First appearance · Looks up public identifiers and includes preprint dates. Manual dates are preserved.
Journal publication · Checks journal DOIs with Crossref and leaves first appearance dates unchanged.
Optional title search · You can opt into sending titles to OpenAlex when an identifier is missing."""


def formatted(text):
    def safe(s):
        # Allow very long identifiers to wrap as well as ordinary sentences.
        return escape(re.sub(r"(\S{38})(?=\S)", r"\1" + "\u200b", s))

    parts = []
    lines = text.strip().splitlines()
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        label, sep, value = line.partition(" · ")
        if not i and len(lines) > 1:
            body = f'<b style="color:#145d69;font-size:17px">{safe(line)}</b>'
        elif sep and len(label) < 32:
            body = f"<b>{safe(label)}</b><br>{safe(value)}"
        else:
            body = safe(line)
        parts.append(body)
    return (
        '<div style="color:#193543;font-size:15px">' + "<br><br>".join(parts) + "</div>"
    )


class HoverHelp(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.ToolTip and isinstance(obj, QWidget):
            text = obj.toolTip()
            view = obj.parentWidget()
            if isinstance(view, QAbstractItemView) and view.viewport() is obj:
                text = (
                    view.indexAt(event.pos()).data(Qt.ToolTipRole)
                    or text
                    or view.toolTip()
                )
            if text:
                body = formatted(str(text))
                QToolTip.showText(
                    event.globalPos(),
                    f'<table width="390"><tr><td>{body}</td></tr></table>',
                    obj,
                )
                return True
        return False


def help_button(parent, message):
    title = message.splitlines()[0]

    def show():
        dialog = QDialog(parent)
        dialog.setWindowTitle(title)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 22, 24, 18)
        content = QLabel(formatted(message))
        content.setWordWrap(True)
        content.setFixedWidth(440)
        content.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(content)
        layout.addSpacing(12)
        layout.addLayout(row(None, button("Close", dialog.accept)))
        dialog.exec()
        dialog.deleteLater()

    control = button("?", show, "helpCircle")
    control.setFixedSize(26, 26)
    control.setAccessibleName(title)
    control.setToolTip(message)
    return control
