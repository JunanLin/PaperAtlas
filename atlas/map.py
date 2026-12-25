from collections import Counter
from datetime import date, timedelta
from math import hypot, log1p

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .decks import short


def day(value):
    """Position incomplete dates at interval midpoints, retaining source precision."""
    try:
        if len(value) == 4:
            return date(int(value), 7, 1)
        if len(value) == 7:
            return date.fromisoformat(value + "-15")
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


class Timeline(QWidget):
    def __init__(self, select):
        super().__init__()
        self.external = {}
        self.select = select
        self.nodes = {}
        self.z = self.target = 1
        self.offset = QPointF()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.setMouseTracking(True)
        self.drag = None
        self.setMinimumHeight(300)

    def draw(self, p, db):
        self.active = p["id"] if p else ""
        self.db = db
        signature = sorted(
            (k, v["first"], v["topics"][0], tuple(v["links"])) for k, v in db.items()
        )
        if signature != getattr(self, "signature", None):
            self.signature = signature
            self.nodes = {}
            dates = {k: day(v["first"]) for k, v in db.items()}
            known = [d for d in dates.values() if d]
            self.origin = min(known, default=date.today())
            span = (max(known, default=self.origin) - self.origin).days
            self.span = span
            self.unit = max(1.25, min(48, 980 / max(span, 1)))
            self.unknown = span * self.unit + 270 if known else 0
            self.width_units = (
                self.unknown if None in dates.values() else span * self.unit
            ) + 270
            self.ticks = []
            if known:
                end = max(known)
                cursor = self.origin
                if span > 120:
                    cursor = cursor.replace(day=1)
                while cursor <= end:
                    self.ticks.append(
                        ((cursor - self.origin).days * self.unit + 16, cursor)
                    )
                    if span <= 120:
                        cursor += timedelta(days=1)
                    else:
                        cursor = (cursor + timedelta(days=32)).replace(day=1)
            if None in dates.values():
                self.ticks.append((16 + self.unknown, None))
            self.lanes = {}
            self.edges = [(k, j) for k, v in db.items() for j in v["links"] if j in db]
            counts = Counter(j for k, j in self.edges)
            y = 0
            for topic in sorted({v["topics"][0] for v in db.values()}):
                ends = []
                self.lanes[topic] = y
                for k, v in sorted(
                    db.items(), key=lambda a: (dates[a[0]] or date.max, a[0])
                ):
                    if v["topics"][0] != topic:
                        continue
                    x = 16 + (
                        self.unknown
                        if not dates[k]
                        else (dates[k] - self.origin).days * self.unit
                    )
                    lane = next(
                        (n for n, end in enumerate(ends) if end <= x), len(ends)
                    )
                    if lane == len(ends):
                        ends.append(0)
                    ends[lane] = x + 245
                    self.nodes[k] = (QPointF(x, y + 218 + lane * 56), counts[k])
                y += len(ends) * 56 + 232
            self.extent = y
            self.fit()
        self.update()

    def fit(self):
        if self.nodes:
            self.z = self.target = max(
                0.005,
                min(
                    (self.width() - 40) / self.width_units,
                    (self.height() - 55) / self.extent,
                ),
            )
            self.offset = QPointF(20, 40)
            self.update()

    def zoom(self, factor, point=None):
        self.anchor = point or QPointF(self.rect().center())
        self.target = min(12, max(0.005, self.target * factor))
        self.timer.start(16)

    def step(self):
        z = self.z + 0.23 * (self.target - self.z)
        if abs(z - self.target) < 0.0003:
            z = self.target
            self.timer.stop()
        self.offset = self.anchor + (self.offset - self.anchor) * (z / self.z)
        self.z = z
        self.update()

    def wheelEvent(self, e):
        self.zoom(1.002 ** max(-300, min(300, e.angleDelta().y())), e.position())

    def mouseDoubleClickEvent(self, e):
        k = self.hit(e.position())
        if k:
            self.drag = None
            self.select(k)
            self.preview()

    def mousePressEvent(self, e):
        self.drag = self.start = e.position()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.offset += e.position() - self.drag
            self.drag = e.position()
            self.update()
        else:
            k = self.hit(e.position())
            self.setToolTip(
                (self.db[k]["first"] or "Undated")
                + " · "
                + self.db[k].get("date_source", "")
                + " · "
                + self.db[k]["title"]
                + " · "
                + (
                    "OpenAlex " + str(self.external[self.db[k]["doi"].lower()])
                    if self.db[k]["doi"].lower() in self.external
                    else "Local " + str(self.nodes[k][1])
                )
                if k
                else ""
            )

    def mouseReleaseEvent(self, e):
        if self.drag is None:
            return
        self.drag = None
        k = self.hit(e.position())
        if (self.start - e.position()).manhattanLength() < 5:
            self.select(None if k == self.active else k)

    def hit(self, pt):
        for k, (pos, _) in self.nodes.items():
            d = pt - (self.offset + pos * self.z)
            if hypot(d.x(), d.y()) < 7 or (
                self.z > 0.36 and 0 < d.x() < 220 * self.z and abs(d.y()) < 22 * self.z
            ):
                return k

    def paintEvent(self, event):
        if not self.nodes:
            return
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.fillRect(self.rect(), QColor("#ffffff"))
        z = self.z
        points = {k: self.offset + pos * z for k, (pos, _) in self.nodes.items()}
        g.setFont(QFont("Avenir Next", 10))
        labels = []
        last = -100
        ticks = self.ticks
        scale = self.unit * z
        if scale >= 3:
            start = max(0, int(-self.offset.x() / scale) - 18)
            ticks = [
                (i * self.unit + 16, self.origin + timedelta(days=i))
                for i in range(
                    start, min(self.span + 1, start + int(self.width() / scale) + 40)
                )
            ]
            if self.ticks and self.ticks[-1][1] is None:
                ticks.append(self.ticks[-1])
        for pos, d in ticks:
            x = int(self.offset.x() + pos * z)
            if x < 0 or x > self.width() or x - last < 90:
                continue
            if d and scale < 0.65 and d.month != 1 and self.span > 365:
                continue
            last = x
            labels.append(
                (
                    x,
                    d.strftime("%d %b %Y" if scale >= 3 else "%b %Y")
                    if d
                    else "Undated",
                )
            )
            g.setPen(QColor("#eeeae7"))
            g.drawLine(x, 26, x, self.height())
        for focus in [False, True]:
            for a, b in self.edges:
                if (self.active in (a, b)) == focus:
                    g.setPen(
                        QPen(
                            QColor("#db5916" if focus else "#15515860"),
                            1.7 if focus else 0.7,
                        )
                    )
                    g.drawLine(points[a], points[b])
        for k, pt in points.items():
            v = self.db[k]
            selected = k == self.active
            r = (
                3 + log1p(self.external.get(v["doi"].lower(), self.nodes[k][1])) * 1.7
            ) * min(1, max(0.47, z))
            g.setPen(Qt.NoPen)
            g.setBrush(QColor("#fc6417" if selected else "#96565a60"))
            g.drawEllipse(pt, r + 4 if selected else r, r + 4 if selected else r)
            if z > 0.36:
                g.setPen(QColor("#bb4000" if selected else "#353638"))
                g.setFont(
                    QFont(
                        "Avenir Next",
                        min(16, max(8, int(z * 12))),
                        600 if selected else 400,
                    )
                )
                g.drawText(
                    QRectF(pt.x() + 11, pt.y() - 25 * z, 220 * z, 50 * z),
                    Qt.AlignVCenter | Qt.TextWordWrap,
                    short(v["title"], 50) if z > 0.91 else short(v["author"], 15),
                )
        g.setFont(QFont("Avenir Next", 10, 600))
        for topic, y in self.lanes.items():
            h = int(self.offset.y() + y * z)
            if 218 * z < 19:
                continue
            g.fillRect(0, h, self.width(), 17, QColor("#eaf5f3f1"))
            g.setPen(QColor("#99400a"))
            g.drawText(9, h + 13, topic)
        g.fillRect(0, 0, self.width(), 26, QColor("#323235"))
        g.setPen(QColor("white"))
        for x, text in labels:
            g.drawText(max(3, x - 10), 18, text)
        g.end()
