"""Jendela laporan ala EPA SWMM: grafik (time series, scatter, profile) dan tabel — QPainter, tanpa dependensi lain."""
from __future__ import annotations
import csv
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QPolygonF
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QTableWidget, QTableWidgetItem,
                               QHeaderView, QFileDialog, QApplication, QPlainTextEdit, QLabel)

COLORS = [(30, 90, 170), (210, 60, 40), (40, 150, 70), (150, 70, 170), (230, 140, 20), (20, 150, 160), (120, 120, 120), (200, 50, 130)]


def _nice(lo, hi, n=6):
    import math
    if hi - lo < 1e-12: hi = lo + 1.0
    raw = (hi - lo) / n; p = 10 ** math.floor(math.log10(raw)); f = raw / p
    step = (1 if f < 1.5 else 2 if f < 3.5 else 5 if f < 7.5 else 10) * p
    a = math.floor(lo / step) * step; b = math.ceil(hi / step) * step
    ticks, v = [], a
    while v <= b + step * 1e-6: ticks.append(v); v += step
    return a, b, ticks


class PlotWidget(QWidget):
    """series = [(label, xs, ys)]; kind = 'line' | 'scatter' | 'profile'."""
    def __init__(self, series, title="", xlabel="", ylabel="", kind="line", marks=None):
        super().__init__()
        self.series, self.title, self.xlabel, self.ylabel, self.kind, self.marks = series, title, xlabel, ylabel, kind, marks or []
        self.setMinimumSize(280, 200); self.setMouseTracking(True); self.cur = None

    def _bounds(self):
        xs = [x for _, a, _ in self.series for x in a]; ys = [y for _, _, b in self.series for y in b]
        if not xs: return 0, 1, [0, 1], 0, 1, [0, 1]
        x0, x1, xt = _nice(min(xs), max(xs)); y0, y1, yt = _nice(min(ys), max(ys))
        return x0, x1, xt, y0, y1, yt

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), Qt.white)
        L, R, T, B = 70, 16, 34, 50; W, H = self.width() - L - R, self.height() - T - B
        x0, x1, xt, y0, y1, yt = self._bounds()
        tx = lambda x: L + (x - x0) / ((x1 - x0) or 1) * W
        ty = lambda y: T + (1 - (y - y0) / ((y1 - y0) or 1)) * H
        p.setFont(QFont("Sans", 10, QFont.Bold)); p.setPen(QColor(30, 30, 30)); p.drawText(QRectF(0, 4, self.width(), 22), Qt.AlignCenter, self.title)
        p.setFont(QFont("Sans", 8))
        for v in yt:
            p.setPen(QPen(QColor(228, 228, 228), 1)); p.drawLine(QPointF(L, ty(v)), QPointF(L + W, ty(v)))
            p.setPen(QColor(80, 80, 80)); p.drawText(QRectF(0, ty(v) - 8, L - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v:g}")
        for v in xt:
            p.setPen(QPen(QColor(228, 228, 228), 1)); p.drawLine(QPointF(tx(v), T), QPointF(tx(v), T + H))
            p.setPen(QColor(80, 80, 80)); p.drawText(QRectF(tx(v) - 30, T + H + 4, 60, 16), Qt.AlignCenter, f"{v:g}")
        p.setPen(QPen(QColor(60, 60, 60), 1)); p.drawRect(QRectF(L, T, W, H))
        p.setPen(QColor(40, 40, 40)); p.drawText(QRectF(L, self.height() - 22, W, 18), Qt.AlignCenter, self.xlabel)
        p.save(); p.translate(14, T + H / 2); p.rotate(-90); p.drawText(QRectF(-H / 2, -8, H, 16), Qt.AlignCenter, self.ylabel); p.restore()
        p.setClipRect(QRectF(L, T, W, H))
        for i, (lab, xs, ys) in enumerate(self.series):
            c = QColor(*COLORS[i % len(COLORS)])
            if self.kind == "scatter":
                p.setPen(Qt.NoPen); p.setBrush(c)
                for x, y in zip(xs, ys): p.drawEllipse(QPointF(tx(x), ty(y)), 3, 3)
            else:
                p.setPen(QPen(c, 2)); p.setBrush(Qt.NoBrush); p.drawPolyline(QPolygonF([QPointF(tx(x), ty(y)) for x, y in zip(xs, ys)]))
        if self.kind == "profile":
            p.setPen(QPen(QColor(90, 90, 90), 1, Qt.DashLine)); p.setFont(QFont("Sans", 8))
            for x, name in self.marks:
                p.drawLine(QPointF(tx(x), T), QPointF(tx(x), T + H)); p.save(); p.translate(tx(x) + 3, T + 6); p.rotate(90); p.drawText(QPointF(0, 0), name); p.restore()
        p.setClipping(False)
        if len(self.series) > 1 or self.kind == "profile":
            p.setFont(QFont("Sans", 8)); y = T + 8
            w = max(p.fontMetrics().horizontalAdvance(s[0]) for s in self.series) + 34
            p.setBrush(QColor(255, 255, 255, 225)); p.setPen(QPen(QColor(150, 150, 150), 1)); p.drawRect(QRectF(L + W - w - 8, T + 4, w, 16 * len(self.series) + 8))
            for i, (lab, _, _) in enumerate(self.series):
                c = QColor(*COLORS[i % len(COLORS)]); p.setPen(QPen(c, 3)); p.drawLine(QPointF(L + W - w, y + 6), QPointF(L + W - w + 18, y + 6))
                p.setPen(QColor(30, 30, 30)); p.drawText(QPointF(L + W - w + 24, y + 10), lab); y += 16
        if self.cur:
            p.setPen(QColor(60, 60, 60)); p.drawText(QPointF(L + 6, T + H - 6), f"x = {x0 + (self.cur[0] - L) / (W or 1) * (x1 - x0):.3f}   y = {y1 - (self.cur[1] - T) / (H or 1) * (y1 - y0):.3f}")

    def mouseMoveEvent(self, e):
        self.cur = (e.position().x(), e.position().y()); self.update()

    def to_csv(self, path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            for lab, xs, ys in self.series:
                w.writerow([lab]); w.writerow([self.xlabel, self.ylabel]); [w.writerow([x, y]) for x, y in zip(xs, ys)]; w.writerow([])


class ReportWindow(QDialog):
    """Jendela anak non-modal (seperti window grafik/tabel di EPA SWMM)."""
    def __init__(self, parent, title, content: QWidget, csv_fn=None):
        super().__init__(parent); self.setWindowTitle(title); self.setAttribute(Qt.WA_DeleteOnClose); self.resize(760, 500)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True); self.content, self.csv_fn = content, csv_fn
        lay = QVBoxLayout(self); lay.addWidget(content, 1); bar = QHBoxLayout()
        for text, fn in (("Copy", self._copy), ("Save image…", self._save_img), ("Save data (.csv)…", self._save_csv)):
            b = QPushButton(text); b.clicked.connect(fn); bar.addWidget(b)
        bar.addStretch(); lay.addLayout(bar)

    def _copy(self):
        if isinstance(self.content, QTableWidget):
            t = self.content; rows = ["\t".join(t.horizontalHeaderItem(j).text() for j in range(t.columnCount()))]
            rows += ["\t".join((t.item(i, j).text() if t.item(i, j) else "") for j in range(t.columnCount())) for i in range(t.rowCount())]
            QApplication.clipboard().setText("\n".join(rows))
        else: QApplication.clipboard().setPixmap(self.content.grab())

    def _save_img(self):
        p = QFileDialog.getSaveFileName(self, "Save image", "", "PNG (*.png)")[0]
        if p: self.content.grab().save(p)

    def _save_csv(self):
        p = QFileDialog.getSaveFileName(self, "Save data", "", "CSV (*.csv)")[0]
        if not p: return
        if self.csv_fn: self.csv_fn(p)
        elif isinstance(self.content, QTableWidget):
            t = self.content
            with open(p, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f); w.writerow([t.horizontalHeaderItem(j).text() for j in range(t.columnCount())])
                for i in range(t.rowCount()): w.writerow([(t.item(i, j).text() if t.item(i, j) else "") for j in range(t.columnCount())])
        elif hasattr(self.content, "to_csv"): self.content.to_csv(p)


def make_table(headers, rows) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QTableWidget.NoEditTriggers); t.setAlternatingRowColors(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); t.horizontalHeader().setStretchLastSection(True)
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            it = QTableWidgetItem(f"{v:.3f}" if isinstance(v, float) else str(v))
            if j and not isinstance(v, str): it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(i, j, it)
    return t


def make_text(txt: str) -> QPlainTextEdit:
    w = QPlainTextEdit(); w.setReadOnly(True); w.setPlainText(txt); w.setStyleSheet("font-family: monospace;"); return w
