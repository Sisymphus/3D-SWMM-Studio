"""Precast fit: untuk tiap saluran, unit precast yang dipakai, tinggi kebutuhan (top - dasar), TAMBAH tinggi dan DIPOTONG."""
from __future__ import annotations
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QDoubleSpinBox, QTableWidget, QTableWidgetItem, QPushButton, QLabel, QFileDialog, QHeaderView, QCheckBox)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from ..core import precast as PC

HEAD = ["Channel", "Precast", "Units", "Unit width", "Unit height", "Required height", "Built height", "ADD height", "CUT (trim)", "Proud of ground",
        "Top EL", "Ground up", "Ground dn", "Invert up", "Invert dn", "Length", "Slope %", "Ground source", "Model height", "Note"]


class PrecastDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Precast fit: height to ADD and amount CUT per channel"); self.resize(1380, 640)
        v = QVBoxLayout(self); h = QHBoxLayout()
        self.extra = QDoubleSpinBox(); self.extra.setRange(-50, 50); self.extra.setDecimals(3); self.extra.setSingleStep(0.05); self.extra.setValue(0.15)
        self.only = QCheckBox("Only channels with ADD / CUT / proud"); self.only.toggled.connect(self.recalc)
        for w_ in (QLabel("Top above ground / road (m)"), self.extra, self.only): h.addWidget(w_)
        h.addStretch(); v.addLayout(h); self.extra.valueChanged.connect(self.recalc)
        h2 = QHBoxLayout()
        self.wmax = QDoubleSpinBox(); self.wmax.setRange(0, 50); self.wmax.setDecimals(2); self.wmax.setValue(0); self.wmax.setSpecialValueText("no limit")
        self.nmax = QDoubleSpinBox(); self.nmax.setRange(1, 8); self.nmax.setDecimals(0); self.nmax.setValue(2)
        self.hmax = QDoubleSpinBox(); self.hmax.setRange(1, 10); self.hmax.setDecimals(2); self.hmax.setValue(3.5)
        for w_ in (QLabel("Max channel width (m)"), self.wmax, QLabel("Max channels per road (both sides)"), self.nmax, QLabel("Max wall height (m)"), self.hmax): h2.addWidget(w_)
        h2.addStretch(); v.addLayout(h2)
        self.sum = QLabel(""); self.sum.setStyleSheet("font-weight:bold;"); v.addWidget(self.sum)
        self.tb = QTableWidget(0, len(HEAD)); self.tb.setHorizontalHeaderLabels(HEAD); self.tb.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tb.setEditTriggers(QTableWidget.NoEditTriggers); self.tb.setSortingEnabled(False); v.addWidget(self.tb, 1)
        n = QLabel("Required height = top elevation (highest ground / road at the two ends + the margin above) minus the channel bed (junction invert).  "
                   "ADD = required height above the precast unit height (cast-in-place wall on top).  CUT = precast unit taller than required, trimmed down (never below "
                   f"{PC.MIN_H:g} m).  Proud = the wall stands above the ground-plus-margin level because the bed is already at / above the ground.  "
                   "Ground elevation per node comes from the project (set per node in Properties) or, if none, from the node rim.")
        n.setWordWrap(True); n.setStyleSheet("color:#666;"); v.addWidget(n)
        r = QHBoxLayout(); a = QPushButton("Auto-size units from last run"); a.setToolTip("Pick the fewest precast units per channel from the peak discharge of the last simulation (Q/Qfull <= 0.99)")
        a.clicked.connect(self.autosize); ex = QPushButton("Export CSV…"); ex.clicked.connect(self.export); cl = QPushButton("Close"); cl.clicked.connect(self.accept)
        r.addWidget(a); r.addStretch(); r.addWidget(ex); r.addWidget(cl); v.addLayout(r); self.recalc()

    def recalc(self, *_):
        rows = PC.fit_table(self.win.inp, self.win.road, self.extra.value()); self.all = rows
        s = PC.summary(rows)
        self.sum.setText(f"{s['n']} channels  |  ADD: {s['n_add']} channels, {s['len_add']:,.0f} m of unit length, max {s['max_add']:.2f} m  |  "
                         f"CUT: {s['n_cut']} channels, {s['len_cut']:,.0f} m, max {s['max_cut']:.2f} m  |  proud of ground: {s['n_proud']} channels (max {s['max_proud']:.2f} m)")
        self.rows = [r for r in rows if r["add"] > 1e-6 or r["cut"] > 1e-6 or r["proud"] > 0.01] if self.only.isChecked() else rows
        self.tb.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for j, k in enumerate(PC.FIT_COLS):
                val = r[k]; it = QTableWidgetItem(f"{val:.3f}" if isinstance(val, float) else str(val))
                if isinstance(val, float): it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if k == "add" and val > 1e-6: it.setBackground(QColor(255, 224, 178))
                if k == "cut" and val > 1e-6: it.setBackground(QColor(187, 222, 251))
                if k == "proud" and val > 0.01: it.setBackground(QColor(255, 205, 210))
                self.tb.setItem(i, j, it)

    def autosize(self):
        self.win.precast_autosize(self.extra.value(), self.wmax.value() or None, int(self.nmax.value()), self.hmax.value()); self.recalc()

    def export(self):
        p = QFileDialog.getSaveFileName(self, "Export precast fit", "precast_fit.csv", "CSV (*.csv)")[0]
        if p: PC.fit_to_csv(self.rows, p); self.win.statusBar().showMessage(f"Exported {p}")
