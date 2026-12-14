"""Tabel elevasi top saluran: jalan rata (satu elevasi) vs jalan miring (mengikuti profil jalan)."""
from __future__ import annotations
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QDoubleSpinBox, QTableWidget, QTableWidgetItem, QPushButton, QLabel, QCheckBox, QFileDialog, QHeaderView, QMessageBox)
from PySide6.QtCore import Qt
from ..core import quantities as Q

HEAD = ["Channel", "Ref", "Invert up", "Invert dn", "Road up", "Road dn", "Height now", "Top now up", "Top now dn",
        "FLAT top", "Flat h up", "Flat h dn", "Flat section h", "SLOPED top up", "Sloped top dn", "Sloped h up", "Sloped h dn", "Sloped section h"]


class TopTableDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Top of channel: flat road vs sloped road"); self.resize(1280, 620)
        v = QVBoxLayout(self); h = QHBoxLayout()
        self.extra = QDoubleSpinBox(); self.extra.setRange(-50, 50); self.extra.setDecimals(3); self.extra.setSingleStep(0.05); self.extra.setValue(0.15)
        self.use_flat = QCheckBox("Fixed flat road elevation (m):"); self.flat = QDoubleSpinBox(); self.flat.setRange(-1e5, 1e5); self.flat.setDecimals(3)
        for w_ in (QLabel("Top above road (m)"), self.extra, self.use_flat, self.flat): h.addWidget(w_)
        h.addStretch(); v.addLayout(h)
        self.extra.valueChanged.connect(self.recalc); self.flat.valueChanged.connect(self.recalc); self.use_flat.toggled.connect(self.recalc)
        self.tb = QTableWidget(0, len(HEAD)); self.tb.setHorizontalHeaderLabels(HEAD); self.tb.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); self.tb.setEditTriggers(QTableWidget.NoEditTriggers); v.addWidget(self.tb, 1)
        n = QLabel("FLAT = flat road: one top elevation for the whole channel (the highest road end, or the fixed elevation above), so the wall is taller at the downstream end.\n"
                   "SLOPED = sloped road: the wall top follows the road at the upstream and downstream ends. The SWMM section has ONE constant height, so the section height is the larger of the two ends "
                   "(the rest is trimmed on site). Without a road placement the rim of the end nodes is the road reference.")
        n.setWordWrap(True); n.setStyleSheet("color:#666;"); v.addWidget(n)
        r = QHBoxLayout(); a1 = QPushButton("Apply FLAT to all channels"); a1.clicked.connect(lambda: self.apply_all("flat")); a2 = QPushButton("Apply SLOPED to all channels"); a2.clicked.connect(lambda: self.apply_all("sloped"))
        ex = QPushButton("Export CSV…"); ex.clicked.connect(self.export); cl = QPushButton("Close"); cl.clicked.connect(self.accept)
        for b in (a1, a2): r.addWidget(b)
        r.addStretch(); r.addWidget(ex); r.addWidget(cl); v.addLayout(r); self.recalc()

    def _flat(self): return self.flat.value() if self.use_flat.isChecked() else None

    def recalc(self, *_):
        self.rows = Q.top_table(self.win.inp, self.win.road, self.extra.value(), self._flat()); self.tb.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for j, k in enumerate(Q.TOP_COLS):
                val = r[k]; it = QTableWidgetItem(f"{val:.3f}" if isinstance(val, float) else str(val))
                if isinstance(val, float): it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tb.setItem(i, j, it)

    def apply_all(self, kind):
        w = self.win; fails = []; rows = {r["name"]: r for r in self.rows}; extra = self.extra.value()
        def go():
            for n, r in rows.items():
                try:
                    if kind == "flat": Q.fit_top(w.inp, w.road, n, "abs", extra, r["flat_ref"])
                    else: Q.fit_top(w.inp, w.road, n, "road", extra, 0.0)
                except Exception as e: fails.append(f"{n}: {e}")
        w._edit(go, f"Top of {len(rows) - len(fails)} channels set ({kind} road)")
        if fails: QMessageBox.warning(self, "Some channels not changed", "\n".join(fails[:20]))
        self.recalc()

    def export(self):
        p = QFileDialog.getSaveFileName(self, "Export top elevations", "top_elevations.csv", "CSV (*.csv)")[0]
        if p: Q.top_to_csv(self.rows, p); self.win.statusBar().showMessage(f"Exported {p}")
