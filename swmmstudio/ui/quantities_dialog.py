"""Dialog Volume pekerjaan + aturan tinggi bibir dinding untuk semua saluran."""
from __future__ import annotations
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QDoubleSpinBox, QTableWidget, QTableWidgetItem, QPushButton, QLabel, QComboBox, QGroupBox, QFileDialog, QHeaderView, QMessageBox)
from PySide6.QtCore import Qt
from ..core import quantities as Q

COLS = [("Channel", "name"), ("Shape", "shape"), ("Length (m)", "length"), ("Width (m)", "width"), ("Height (m)", "height"), ("Wall top up (m)", "wall_top_up"), ("Wall top dn (m)", "wall_top_dn"),
        ("Ground up (m)", "ground_up"), ("Ground dn (m)", "ground_dn"), ("Ground ref", "ground_ref"), ("Concrete (m³)", "concrete"), ("Lean conc. (m³)", "lean"), ("Excavation (m³)", "excavation"), ("Backfill (m³)", "backfill"), ("Formwork (m²)", "formwork")]


class QuantitiesDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Quantities (volumes) & top of ditch"); self.resize(1180, 620)
        v = QVBoxLayout(self); g = QGroupBox("Section assumptions"); f = QHBoxLayout(g); self.sp = {}
        for key, lab, val in (("wall", "Wall t (m)", 0.15), ("base", "Base t (m)", 0.15), ("top", "Roof t (closed) (m)", 0.15), ("lean", "Lean concrete (m)", 0.10), ("work", "Working space / side (m)", 0.30)):
            s = QDoubleSpinBox(); s.setRange(0, 5); s.setDecimals(3); s.setSingleStep(0.05); s.setValue(val); s.valueChanged.connect(self.recalc); self.sp[key] = s; f.addWidget(QLabel(lab)); f.addWidget(s)
        v.addWidget(g)
        self.tb = QTableWidget(0, len(COLS)); self.tb.setHorizontalHeaderLabels([c[0] for c in COLS]); self.tb.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); self.tb.setEditTriggers(QTableWidget.NoEditTriggers); v.addWidget(self.tb, 1)
        self.lab = QLabel(""); self.lab.setStyleSheet("font-weight:bold; padding:4px;"); v.addWidget(self.lab)
        self.lab2 = QLabel(""); self.lab2.setStyleSheet("padding:2px 4px; color:#37474f;"); v.addWidget(self.lab2)
        gt = QGroupBox("Set the wall top of ALL channels (like a Revit top constraint)"); h = QHBoxLayout(gt)
        self.mode = QComboBox(); [self.mode.addItem(t, k) for k, t in Q.MODES.items()]
        self.extra = QDoubleSpinBox(); self.extra.setRange(-50, 50); self.extra.setDecimals(3); self.extra.setSingleStep(0.05); self.extra.setValue(0.15)
        self.absv = QDoubleSpinBox(); self.absv.setRange(-1e5, 1e5); self.absv.setDecimals(3)
        ap = QPushButton("Apply to all channels"); ap.clicked.connect(self.apply_all)
        for w_ in (QLabel("Reference"), self.mode, QLabel("Top above reference (m)"), self.extra, QLabel("Absolute elev. (m)"), self.absv, ap): h.addWidget(w_)
        v.addWidget(gt); r = QHBoxLayout(); ex = QPushButton("Export CSV…"); ex.clicked.connect(self.export); cl = QPushButton("Close"); cl.clicked.connect(self.accept); r.addStretch(); r.addWidget(ex); r.addWidget(cl); v.addLayout(r)
        n = QLabel("Preliminary quantities: vertical trench walls, fixed working space, slices along the channel. Without a road placement the ground level is the rim (invert + max depth) of the end nodes.")
        n.setWordWrap(True); n.setStyleSheet("color:#666;"); v.addWidget(n); self.recalc()

    def params(self): return Q.QParams(**{k: s.value() for k, s in self.sp.items()})

    def recalc(self, *_):
        self.rows = Q.link_quantities(self.win.inp, self.win.road, self.params()); self.tb.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for j, (_, k) in enumerate(COLS):
                val = r[k]; it = QTableWidgetItem(f"{val:.3f}" if isinstance(val, float) else str(val))
                if isinstance(val, float): it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tb.setItem(i, j, it)
        t = Q.totals(self.rows)
        from ..core import components as CP
        ct = CP.totals(CP.component_quantities(self.win.inp, self.win.road)); self.ct = ct; ncomp = len(self.win.road.components)
        self.lab2.setText(f"Design components ({ncomp}): concrete {ct['concrete']:.2f} m³ | lean {ct['lean']:.2f} m³ | excavation {ct['excavation']:.2f} m³ | backfill {ct['backfill']:.2f} m³ | formwork {ct['formwork']:.1f} m²      "
                          f"GRAND TOTAL concrete {t['concrete'] + ct['concrete']:.2f} m³ | excavation {t['excavation'] + ct['excavation']:.2f} m³")
        self.lab.setText(f"TOTAL  length {t['length']:.1f} m   |   concrete {t['concrete']:.2f} m³   |   lean concrete {t['lean']:.2f} m³   |   excavation {t['excavation']:.2f} m³   |   backfill {t['backfill']:.2f} m³   |   formwork {t['formwork']:.1f} m²")

    def apply_all(self):
        w = self.win; mode, extra, val = self.mode.currentData(), self.extra.value(), self.absv.value(); names = list(w.conduits); fails = []
        def go():
            for n in names:
                try: Q.fit_top(w.inp, w.road, n, mode, extra, val)
                except Exception as e: fails.append(f"{n}: {e}")
        w._edit(go, f"Wall top of {len(names) - len(fails)} channels set")
        if fails: QMessageBox.warning(self, "Some channels not changed", "\n".join(fails[:20]))
        self.recalc()

    def export(self):
        p = QFileDialog.getSaveFileName(self, "Export quantities", "quantities.csv", "CSV (*.csv)")[0]
        if p: Q.to_csv(self.rows, p); self.win.statusBar().showMessage(f"Exported {p}")
