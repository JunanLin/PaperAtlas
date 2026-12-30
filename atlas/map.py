from collections import Counter
from datetime import date, timedelta
from math import hypot, log1p

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .citations import BOTH, IN, MODES, OUT, evidence, pdf_info, position, reason
from .decks import short
from .discovery import count_key
from .library import read


def dot_radius(count, zoom, selected=False):
    # Scale with the map at overview zoom. Keep tiny dots visible and prevent
    # highly cited papers from covering nearby labels at high magnification.
    radius = 3 + 1.7 * log1p(count)
    scale = zoom if zoom <= 1 else 1 + 0.22 * log1p(zoom - 1)
    return max(0.9, radius * scale) + (max(1.5, 4 * min(1, zoom)) if selected else 0)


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
    def __init__(self, select, home=None):
        super().__init__()
        self.home = home
        self.mode = 0
        self.segments = []
        self.details = {}
        self.external = {}
        self.select = select
        self.nodes = {}
        self.fitted = True
        self.z = self.target = 1
        self.offset = QPointF()
        self.pan = QVariantAnimation(self)
        self.pan.setDuration(460)
        self.pan.setEasingCurve(QEasingCurve.InOutCubic)
        self.pan.valueChanged.connect(self.move_map)
        self.center_timer = QTimer(self)
        self.center_timer.setSingleShot(True)
        self.center_timer.timeout.connect(self.center_selected)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.setMouseTracking(True)
        self.drag = None
        self.pressed_id = None
        self.setMinimumHeight(300)

    def cache(self, p):
        return (
            self.home / "text" / (p["fingerprint"] + ".json")
            if self.home and p.get("fingerprint")
            else None
        )

    def draw(self, p, db, mode=0):
        self.setToolTip("")
        self.mode = mode
        self.info = {
            k: pdf_info(path) if (path := self.cache(v)) else (("", "Unknown"), False)
            for k, v in db.items()
        }
        self.dates = {k: position(v, mode, self.info[k][0]) for k, v in db.items()}
        self.segments = []
        self.active = p["id"] if p else ""
        if not self.active:
            self.cancel_pan()
        self.db = db
        signature = sorted(
            (
                k,
                mode,
                self.dates[k],
                v.get("fingerprint"),
                v["topics"][0],
                tuple(v["links"].items()),
            )
            for k, v in db.items()
        )
        if signature != getattr(self, "signature", None):
            self.signature = signature
            self.nodes = {}
            self.details.clear()
            dates = {k: day(self.dates[k][0]) for k in db}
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
            self.warnings = {
                (a, b): reason(a, b, self.dates, self.info[a][1]) for a, b in self.edges
            }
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

    def move_map(self, offset):
        self.offset = offset
        self.update()

    def cancel_pan(self):
        self.pan.stop()
        self.center_timer.stop()

    def focus_paper(self):
        self.cancel_pan()
        self.timer.stop()
        self.target = self.z
        self.fitted = False
        # The details panel changes the map width on first selection.
        self.center_timer.start(20)

    def center_selected(self):
        if self.active not in self.nodes or not self.isVisible():
            return
        center = QPointF(self.width() / 2, (self.height() + 26) / 2)
        self.pan.setStartValue(self.offset)
        self.pan.setEndValue(center - self.nodes[self.active][0] * self.z)
        self.pan.start()

    def resizeEvent(self, event):
        moving = (
            self.center_timer.isActive()
            or self.pan.state() == QVariantAnimation.Running
        )
        if self.fitted:
            self.fit()
        elif self.active in self.nodes:
            # Keep the dot visible as the details panel takes space.
            point = self.offset + self.nodes[self.active][0] * self.z
            self.offset += QPointF(
                max(16, min(self.width() - 16, point.x())) - point.x(),
                max(42, min(self.height() - 16, point.y())) - point.y(),
            )
            if moving:
                self.focus_paper()
        super().resizeEvent(event)

    def fit(self):
        self.cancel_pan()
        self.timer.stop()
        self.fitted = True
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
        self.cancel_pan()
        self.fitted = False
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
        # The first click can move the dot before Qt delivers the second.
        k = self.pressed_id if self.pressed_id in self.nodes else self.hit(e.position())
        if k:
            self.drag = None
            self.select(k)
            self.preview()

    def mousePressEvent(self, e):
        self.cancel_pan()
        self.pressed_id = self.hit(e.position())
        self.drag = self.start = e.position()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.fitted = False
            self.offset += e.position() - self.drag
            self.drag = e.position()
            self.update()
        else:
            k = self.hit(e.position())
            if k:
                v = self.db[k]
                doi = count_key(v)
                count = (
                    f"{self.external[doi]} OpenAlex citations"
                    if doi in self.external
                    else f"{self.nodes[k][1]} incoming matches in view"
                )
                lines = [v["title"], count]
                if v.get("review_signal"):
                    lines.append("Likely review · " + v["review_signal"])
                for i, mode in enumerate(MODES):
                    value, src = position(v, i, self.info[k][0])
                    lines.append(f"{mode} · {value or 'Unknown'} ({src})")
                self.setToolTip("\n".join(lines))
            else:
                pair = self.edge_at(e.position())
                self.setToolTip(self.edge_text(*pair) if pair else "")

    def edge_at(self, pt):
        best = 5
        pair = None
        for a, b, x, y in self.segments:
            delta = y - x
            length = QPointF.dotProduct(delta, delta)
            if not length:
                continue
            t = QPointF.dotProduct(pt - x, delta) / length
            if 0 < t < 1:
                diff = pt - x - delta * t
                distance = hypot(diff.x(), diff.y())
                if distance <= best:
                    best = distance
                    pair = (a, b)
        return pair

    def edge_text(self, a, b):
        def describe(i, j):
            source, target = self.db[i], self.db[j]
            method = source["links"][j]
            if (i, j) not in self.details:
                path = self.cache(source)
                self.details[i, j] = (
                    evidence(read(path, []), target, method) if path else ""
                )
            mentions = source.get("mentions", {}).get(j)
            confidence = source.get("mention_method") if mentions else ""
            stamp, label = self.info[i][0]
            lines = [
                short(source["title"], 75) + " → " + short(target["title"], 75),
                " · ".join(filter(None, [method, self.details[i, j]])),
                f"In-text mentions · {mentions or 'unavailable'}",
                confidence,
                MODES[self.mode]
                + " · "
                + (self.dates[i][0] or "Unknown")
                + " → "
                + (self.dates[j][0] or "Unknown"),
                f"Citing PDF · {label} {stamp}",
                self.warnings[i, j],
            ]
            return "\n".join(filter(None, lines))

        return describe(a, b) + (
            "\n\n" + describe(b, a) if (b, a) in self.warnings else ""
        )

    def mouseReleaseEvent(self, e):
        if self.drag is None:
            return
        self.drag = None
        k = self.hit(e.position())
        if (self.start - e.position()).manhattanLength() < 5:
            self.select(None if k == self.active else k)

    def hit(self, pt):
        nearest = None
        best = 8
        for k, (pos, _) in self.nodes.items():
            d = pt - (self.offset + pos * self.z)
            distance = hypot(d.x(), d.y())
            if distance < best:
                best, nearest = distance, k
            elif nearest is None and (
                self.z > 0.36 and 0 < d.x() < 220 * self.z and abs(d.y()) < 22 * self.z
            ):
                nearest = k
        return nearest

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
        g.setFont(QFont("Avenir Next", 10, 600))
        for topic, y in self.lanes.items():
            h = int(self.offset.y() + y * z)
            if 218 * z < 19:
                continue
            g.fillRect(0, h, self.width(), 17, QColor("#eaf5f3f1"))
            g.setPen(QColor("#99400a"))
            g.drawText(9, h + 13, topic)
        radii = {
            k: dot_radius(
                self.external.get(count_key(v), self.nodes[k][1]), z, k == self.active
            )
            for k, v in self.db.items()
        }
        self.segments = []
        neighbors = {}
        for a, b in sorted(self.edges, key=lambda pair: self.active in pair):
            mutual = (b, a) in self.warnings
            if mutual and a > b:
                continue
            focus = self.active in (a, b)
            color = QColor(
                (BOTH if mutual else OUT if a == self.active else IN)
                if focus
                else "#26515860"
            )
            if focus:
                neighbors[b if a == self.active else a] = color
            mentions = self.db[a].get("mentions", {}).get(b, 1)
            if mutual:
                mentions = max(mentions, self.db[b].get("mentions", {}).get(a, 1))
            weight = min(3.5, log1p(mentions - 1))
            pen = QPen(
                color, ((1.8 if focus else 0.85) + weight) * min(1, max(0.35, z**0.5))
            )
            if self.warnings[a, b] or (mutual and self.warnings[b, a]):
                pen.setStyle(Qt.DashLine)
            g.setPen(pen)
            x, y = points[a], points[b]
            self.segments.append((a, b, x, y))
            g.drawLine(x, y)
            length = hypot((y - x).x(), (y - x).y())
            if length < radii[a] + radii[b] + (19 if mutual else 10):
                continue
            if not focus and z < 0.36:
                continue
            g.setPen(Qt.NoPen)
            g.setBrush(color)
            for i, j in [(a, b), (b, a)] if mutual else [(a, b)]:
                u = (points[j] - points[i]) / length
                side = QPointF(-u.y(), u.x())
                size = min(11, max(6, length * 0.09)) if focus else 6
                size = max(size, pen.widthF() * 2.3)
                midpoint = (x + y) / 2
                tip = midpoint + u * (size + 1 if mutual else size / 2)
                base = tip - u * size
                g.drawPolygon(
                    QPolygonF(
                        [tip, base + side * size * 0.48, base - side * size * 0.48]
                    )
                )
        for k in sorted(points, key=lambda key: (key == self.active, key in neighbors)):
            pt = points[k]
            v = self.db[k]
            selected = k == self.active
            r = radii[k]
            g.setPen(Qt.NoPen)
            g.setBrush(neighbors.get(k, QColor("#fc6417" if selected else "#96565a60")))
            g.drawEllipse(pt, r, r)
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
                    QRectF(pt.x() + r + 5, pt.y() - 25 * z, 220 * z, 50 * z),
                    Qt.AlignVCenter | Qt.TextWordWrap,
                    short(v["title"], 50) if z > 0.91 else short(v["author"], 15),
                )
        g.fillRect(0, 0, self.width(), 26, QColor("#323235"))
        g.setPen(QColor("white"))
        g.setFont(QFont("Avenir Next", 10, 600))
        for x, text in labels:
            g.drawText(max(3, x - 10), 18, text)
        g.end()
