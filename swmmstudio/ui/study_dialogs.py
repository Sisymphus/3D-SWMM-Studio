"""Dialog: Ground from DEM, Scenario manager, Calibration."""
from __future__ import annotations
import os, csv
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QLineEdit, QCheckBox, QListWidget, QTableWidget, QTableWidgetItem, QFileDialog, QInputDialog,
                               QMessageBox, QComboBox, QDoubleSpinBox, QSlider, QGridLayout, QApplication, QHeaderView, QAbstractItemView)
from ..core import dem as DEM, scenario as SCN, calib as CB
from ..core.runner import Swmm, SwmmError


def _busy(fn):
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try: return fn()
    finally: QApplication.restoreOverrideCursor()


class DemDialog(QDialog):
    def __init__(self, w):
        super().__init__(w); self.w = w; self.setWindowTitle("Ground from DEM / terrain"); self.resize(560, 300); self.t = getattr(w, "terrain", None)
        L = QVBoxLayout(self)
        L.addWidget(QLabel("Terrain file: GeoTIFF (.tif), ASCII grid (.asc), XYZ points (.csv/.txt/.xyz) or DXF (3D POINT, polylines with elevation, numeric TEXT)."))
        h = QHBoxLayout(); self.path = QLineEdit(w.road.dem); b = QPushButton("Browse…"); b.clicked.connect(self.browse); h.addWidget(self.path); h.addWidget(b); L.addLayout(h)
        h = QHBoxLayout(); h.addWidget(QLabel("DXF layers (comma separated, empty = all):")); self.layers = QLineEdit(); h.addWidget(self.layers); L.addLayout(h)
        self.only = QCheckBox("Only nodes without a ground elevation yet"); L.addWidget(self.only)
        self.info = QLabel("No terrain loaded." if self.t is None else self._describe(self.t)); self.info.setWordWrap(True); L.addWidget(self.info)
        h = QHBoxLayout(); lb = QPushButton("Load terrain (3D view)"); lb.clicked.connect(self.load); ap = QPushButton("Load + set node ground elevations"); ap.clicked.connect(self.apply)
        cl = QPushButton("Remove terrain"); cl.clicked.connect(self.clear); h.addWidget(lb); h.addWidget(ap); h.addWidget(cl); L.addLayout(h)
        L.addWidget(QLabel("Node ground elevations feed 'top of channel above ground' and the precast add/cut logic. Watershed delineation from DEM is not included."))

    @staticmethod
    def _describe(t):
        import numpy as np
        z = t.pts[:, 2] if t.pts is not None else t.grid[4]; z = z[~np.isnan(z)]; x0, y0, x1, y1 = t.bbox
        kind = f"{len(z)} points" if t.pts is not None else f"grid {t.grid[4].shape[1]} x {t.grid[4].shape[0]}"
        return f"Loaded: {os.path.basename(str(t.source))} — {kind}, elevation {z.min():.2f} … {z.max():.2f} m, extent {x1 - x0:.0f} x {y1 - y0:.0f}" if len(z) else "Loaded, but no valid elevations"

    def browse(self):
        p = QFileDialog.getOpenFileName(self, "Terrain file", "", "Terrain (*.tif *.tiff *.asc *.csv *.txt *.xyz *.dxf)")[0]
        if p: self.path.setText(p)

    def _load(self):
        p = self.path.text().strip()
        if not os.path.isfile(p): QMessageBox.warning(self, "DEM", "Choose an existing file."); return None
        lay = [s.strip() for s in self.layers.text().split(",") if s.strip()] or None
        try: t = _busy(lambda: DEM.load(p, lay))
        except Exception as e: QMessageBox.critical(self, "DEM", str(e)); return None
        self.t = self.w.terrain = t; self.w.road.dem = p; self.w.dirty = True; self.info.setText(self._describe(t))
        if hasattr(self.w.view3d, "mark_dirty"): self.w.view3d.mark_dirty()
        return t

    def load(self): self._load()

    def apply(self):
        t = self._load()
        if t is None: return
        n = self.w._edit(lambda: len(DEM.apply_to_nodes(self.w.inp, self.w.road, t, only_missing=self.only.isChecked())), "Ground from DEM")
        if n is not None: self.info.setText(self.info.text() + f"\nGround elevation set on {n} nodes.")

    def clear(self):
        self.w.terrain = None; self.t = None; self.w.road.dem = ""; self.info.setText("Terrain removed (3D falls back to node elevations).")
        if hasattr(self.w.view3d, "mark_dirty"): self.w.view3d.mark_dirty()


class ScenarioDialog(QDialog):
    def __init__(self, w):
        super().__init__(w); self.w = w; self.setWindowTitle("Scenario manager"); self.resize(980, 560)
        L = QHBoxLayout(self); left = QVBoxLayout(); self.lst = QListWidget(); self.lst.setSelectionMode(QAbstractItemView.ExtendedSelection); self.lst.setMaximumWidth(230); left.addWidget(self.lst)
        for txt, fn in (("Add current model…", self.add), ("Run selected / all", self.run_sel), ("Restore selected into model", self.restore), ("Remove selected", self.remove), ("Export comparison CSV…", self.export)):
            b = QPushButton(txt); b.clicked.connect(fn); left.addWidget(b)
        L.addLayout(left); right = QVBoxLayout(); self.tb = QTableWidget(); self.tb.setEditTriggers(QTableWidget.NoEditTriggers); right.addWidget(self.tb)
        self.note = QLabel("Cells show the value and the change vs the first scenario (green = better, red = worse where that is defined)."); self.note.setWordWrap(True); right.addWidget(self.note); L.addLayout(right, 1)
        self.refresh()

    def _path(self):
        if not self.w._ensure_saved(): return None
        return self.w.inp_path

    def names(self): return SCN.names(self.w.inp_path) if self.w.inp_path else []

    def refresh(self):
        self.lst.clear(); ns = self.names(); self.lst.addItems(ns)
        self.cols = [(n, SCN.cached(self.w.inp_path, n)) for n in ns]; self.tb.setColumnCount(len(ns)); self.tb.setRowCount(len(SCN.METRICS)); self.tb.setHorizontalHeaderLabels(ns)
        self.tb.setVerticalHeaderLabels([m[1] for m in SCN.METRICS]); base = self.cols[0][1] if self.cols else None
        for c, (n, m) in enumerate(self.cols):
            for r, (k, _, low) in enumerate(SCN.METRICS):
                if m is None: it = QTableWidgetItem("not run")
                else:
                    v = m.get(k, 0.0); txt = f"{v:g}"
                    if base is not None and c > 0 and k in base:
                        d = v - base[k]
                        if abs(d) > 1e-9: txt += f"  ({d:+.4g})"
                    it = QTableWidgetItem(txt)
                    if base is not None and c > 0 and low is not None and abs(v - base.get(k, v)) > 1e-9:
                        it.setForeground(QColor("#2e7d32" if (v < base[k]) == low else "#c62828"))
                self.tb.setItem(r, c, it)
        self.tb.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

    def add(self):
        p = self._path()
        if p is None: return
        n, ok = QInputDialog.getText(self, "Scenario", "Name:", text=f"S{len(self.names()) + 1}")
        if not ok or not n.strip(): return
        try: SCN.save(p, n.strip())
        except SCN.ScenarioError as e: QMessageBox.warning(self, "Scenario", str(e)); return
        self.refresh()

    def run_sel(self):
        p = self._path()
        if p is None: return
        sel = [i.text() for i in self.lst.selectedItems()] or self.names(); self.w.swmm = self.w.swmm or Swmm()
        for n in sel:
            try: _busy(lambda n=n: SCN.run(p, n, self.w.swmm))
            except (SCN.ScenarioError, SwmmError, OSError) as e: QMessageBox.warning(self, "Scenario " + n, str(e))
        self.refresh()

    def restore(self):
        s = self.lst.selectedItems()
        if len(s) != 1: QMessageBox.information(self, "Scenario", "Select exactly one scenario."); return
        if QMessageBox.question(self, "Restore", f"Overwrite the current model and road data with '{s[0].text()}'?") != QMessageBox.Yes: return
        SCN.restore(self.w.inp_path, s[0].text()); self.w.open_inp(self.w.inp_path); self.refresh()

    def remove(self):
        s = self.lst.selectedItems()
        if s and QMessageBox.question(self, "Remove", f"Remove {len(s)} scenario(s)?") == QMessageBox.Yes:
            for i in s: SCN.remove(self.w.inp_path, i.text())
            self.refresh()

    def export(self):
        p = QFileDialog.getSaveFileName(self, "Export", "scenarios.csv", "CSV (*.csv)")[0]
        if not p: return
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f); wr.writerow(["metric"] + [n for n, _ in self.cols])
            for k, t, _ in SCN.METRICS: wr.writerow([t] + [("" if m is None else m.get(k, "")) for _, m in self.cols])


class CalibDialog(QDialog):
    def __init__(self, w):
        super().__init__(w); self.w = w; self.setWindowTitle("Calibration"); self.resize(1000, 640); self.obs = None; self.last = None
        L = QHBoxLayout(self); left = QVBoxLayout(); L.addLayout(left)
        g = QGridLayout(); self.kind = QComboBox(); self.kind.addItems(["Channel flow (m³/s)", "Node depth (m)"]); self.kind.currentIndexChanged.connect(self.fill); self.el = QComboBox()
        g.addWidget(QLabel("Observed series"), 0, 0); g.addWidget(self.kind, 0, 1); g.addWidget(QLabel("Element"), 1, 0); g.addWidget(self.el, 1, 1)
        ob = QPushButton("Load observed CSV…"); ob.clicked.connect(self.load_obs); self.obs_l = QLabel("none"); g.addWidget(ob, 2, 0); g.addWidget(self.obs_l, 2, 1); left.addLayout(g)
        left.addWidget(QLabel("Multiplier on parameters (1.00 = as in the model):")); self.sp = {}
        for k, title, *_ in CB.PARAMS:
            r = QHBoxLayout(); r.addWidget(QLabel(title)); s = QSlider(Qt.Horizontal); s.setRange(10, 300); s.setValue(100); d = QDoubleSpinBox(); d.setRange(0.1, 3.0); d.setSingleStep(0.05); d.setDecimals(2); d.setValue(1.0)
            s.valueChanged.connect(lambda v, d=d: d.setValue(v / 100)); d.valueChanged.connect(lambda v, s=s: s.setValue(int(round(v * 100)))); r.addWidget(s, 1); r.addWidget(d); left.addLayout(r); self.sp[k] = d
        h = QHBoxLayout(); rb = QPushButton("Run"); rb.clicked.connect(self.run); rs = QPushButton("Reset"); rs.clicked.connect(lambda: [d.setValue(1.0) for d in self.sp.values()])
        ap = QPushButton("Apply to model"); ap.clicked.connect(self.apply); h.addWidget(rb); h.addWidget(rs); h.addWidget(ap); left.addLayout(h)
        self.stat = QLabel("Load an observed series, choose the element, adjust the multipliers and press Run."); self.stat.setWordWrap(True); self.stat.setTextFormat(Qt.RichText); left.addWidget(self.stat); left.addStretch(1)
        self.right = QVBoxLayout(); L.addLayout(self.right, 1); self.plot = None; self.fill()

    def fill(self):
        self.el.clear(); self.el.addItems(sorted(self.w.conduits) if self.kind.currentIndex() == 0 else sorted(self.w.nodes))

    def load_obs(self):
        p = QFileDialog.getOpenFileName(self, "Observed CSV (time, value)", "", "CSV (*.csv *.txt)")[0]
        if not p: return
        try: self.obs = CB.read_observed(p)
        except (CB.CalibError, OSError) as e: QMessageBox.warning(self, "Observed", str(e)); return
        self.obs_l.setText(f"{os.path.basename(p)} — {len(self.obs[0])} rows, {self.obs[0][0]:.2f}…{self.obs[0][-1]:.2f} h")

    def factors(self): return {k: d.value() for k, d in self.sp.items()}

    def run(self):
        if not self.w._ensure_saved(): return
        self.w.swmm = self.w.swmm or Swmm()
        try: res = _busy(lambda: CB.run_scaled(self.w.inp_path, self.factors(), self.w.swmm))
        except (SwmmError, CB.CalibError, OSError) as e: QMessageBox.critical(self, "Run", str(e)); return
        k = ["link_flow", "node_depth"][self.kind.currentIndex()]; name = self.el.currentText()
        try: ts, ys = CB.simulated(res, k, name)
        except (ValueError, CB.CalibError): QMessageBox.warning(self, "Calibration", "Element not found in the results."); return
        from .plots import PlotWidget
        ser = [("Simulated", list(ts), list(ys))]; txt = ""
        if self.obs is not None:
            ser.insert(0, ("Observed", list(self.obs[0]), list(self.obs[1])))
            try:
                s = CB.stats(self.obs[0], self.obs[1], ts, ys)
                txt = (f"<b>NSE {s['NSE']:.3f}</b> ({s['rating']}) &nbsp; RMSE {s['RMSE']:.3g} &nbsp; PBIAS {s['PBIAS']:+.1f}% &nbsp; R² {s['R2']:.3f} &nbsp; KGE {s['KGE']:.3f}<br>"
                       f"Peak error {s['peak_err_pct']:+.1f}% &nbsp; peak shift {s['peak_shift_h']:+.2f} h &nbsp; n = {s['n']}")
            except CB.CalibError as e: txt = str(e)
        else: txt = "No observed series loaded: simulated curve only."
        self.stat.setText(txt)
        if self.plot is not None: self.right.removeWidget(self.plot); self.plot.deleteLater()
        self.plot = PlotWidget(ser, f"{name}: observed vs simulated", "Time since start (h)", self.kind.currentText()); self.right.addWidget(self.plot)

    def apply(self):
        f = {k: v for k, v in self.factors().items() if abs(v - 1) > 1e-9}
        if not f: self.stat.setText("All multipliers are 1.00: nothing to apply."); return
        if QMessageBox.question(self, "Apply", "Change the model parameters by these multipliers? (Undo restores them.)") != QMessageBox.Yes: return
        import tempfile
        from ..core.inp import InpModel
        def go():
            if not self.w._ensure_saved(): return None
            tmp = os.path.join(tempfile.mkdtemp(prefix="calapp_"), "a.inp"); self.w.inp.save(tmp); CB.scaled_copy(tmp, f, tmp)
            self.w.inp.sections = InpModel.load(tmp).sections
        self.w._edit(go, "Calibration multipliers applied")
        for d in self.sp.values(): d.setValue(1.0)
