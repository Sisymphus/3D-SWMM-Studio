from __future__ import annotations
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QComboBox, QFormLayout, QDoubleSpinBox, QDialogButtonBox,
                               QFileDialog, QLabel, QCheckBox, QMessageBox, QGroupBox, QHeaderView)
from ..core.cad import ROLES, CadOptions, CadError, scan_layers, guess_role

_SCALES = [("Automatic (from DXF units)", None), ("mm", 0.001), ("cm", 0.01), ("m", 1.0), ("inch", 0.0254), ("ft", 0.3048)]
_SHAPES = ["RECT_OPEN", "RECT_CLOSED", "TRAPEZOIDAL", "CIRCULAR"]


def _spin(v, lo, hi, dec, step=None, suf=""):
    s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(v); s.setSuffix(suf)
    if step: s.setSingleStep(step)
    return s


class ImportCadDialog(QDialog):
    def __init__(self, parent=None, have_model=False):
        super().__init__(parent)
        self.setWindowTitle("Import CAD (DXF) → SWMM components"); __import__("swmmstudio.ui.theme",fromlist=["x"]).fit_dialog(self, 760, 720)
        lay = QVBoxLayout(self)
        row = QHBoxLayout(); self.ed = QLineEdit(); self.ed.setReadOnly(True)
        b = QPushButton("Choose DXF/DWG file…"); b.clicked.connect(self.browse); row.addWidget(self.ed, 1); row.addWidget(b)
        lay.addLayout(row)
        lay.addWidget(QLabel("Role of each layer (guessed from the layer name — change as needed):"))
        self.tbl = QTableWidget(0, 3); self.tbl.setHorizontalHeaderLabels(["Layer", "Contents", "Role"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(self.tbl, 3)

        g = QGroupBox("Parameters"); f = QFormLayout(g)
        self.cb_scale = QComboBox(); [self.cb_scale.addItem(n, v) for n, v in _SCALES]
        self.tol = _spin(0.5, 0.001, 50, 3, 0.1, " m")
        self.cb_shape = QComboBox(); self.cb_shape.addItems(_SHAPES)
        self.depth = _spin(0.8, 0.05, 20, 2, 0.1, " m"); self.width = _spin(0.8, 0.05, 50, 2, 0.1, " m")
        self.talud = _spin(1.0, 0, 10, 2, 0.5)
        self.n = _spin(0.015, 0.005, 0.2, 3, 0.001)
        self.slope = _spin(0.3, 0.0, 20, 3, 0.05, " %"); self.of_inv = _spin(0.0, -1000, 10000, 2, 0.5, " m")
        self.imperv = _spin(70, 0, 100, 0, 5, " %"); self.csl = _spin(1.0, 0.01, 50, 2, 0.5, " %")
        self.rhw = _spin(3.5, 0.5, 30, 2, 0.5, " m"); self.rmax = _spin(30, 1, 500, 0, 5, " m")
        self.rdepth = _spin(2.0, 0.2, 50, 2, 0.5, " m"); self.rfree = _spin(0.3, 0.0, 10, 2, 0.1, " m")
        self.wlen = _spin(3.0, 0.1, 200, 2, 0.5, " m")
        self.cb_out = QComboBox(); self.cb_out.addItem("Direct pipe (conduit)", "CONDUIT"); self.cb_out.addItem("Orifice (control opening)", "ORIFICE")
        self.odia = _spin(0.3, 0.02, 5, 2, 0.05, " m")
        for lab, w in (("Drawing units", self.cb_scale), ("Snapping tolerance", self.tol),
                       ("Default cross-section", self.cb_shape), ("Height / diameter", self.depth),
                       ("Bottom width", self.width), ("Side slope (H:V, trapezoid)", self.talud), ("Manning n", self.n),
                       ("Bed slope if no elevation data", self.slope), ("Outfall invert (if no data)", self.of_inv),
                       ("Catchment: % impervious", self.imperv), ("Catchment: slope", self.csl),
                       ("Road: half pavement width", self.rhw), ("Road: max channel–centerline distance", self.rmax),
                       ("Reservoir: max depth", self.rdepth), ("Spillway: crest = depth − freeboard", self.rfree),
                       ("Spillway: crest width", self.wlen), ("Reservoir outlet type", self.cb_out),
                       ("Orifice: diameter", self.odia)):
            f.addRow(lab, w)
        lay.addWidget(g)
        self.chk = QCheckBox("Replace the open network (rainfall, options, etc. are kept)")
        self.chk.setEnabled(have_model); self.chk.setChecked(False)
        lay.addWidget(self.chk)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject); lay.addWidget(bb)

    def browse(self, path=None):
        path = path if isinstance(path, str) and path else QFileDialog.getOpenFileName(self, "Choose CAD file", "", "CAD (*.dxf *.dwg)")[0]
        if not path: return
        try:
            layers = scan_layers(path)
        except Exception as e:
            QMessageBox.critical(self, "Failed to read CAD", str(e)); return
        self.ed.setText(path); self.tbl.setRowCount(0)
        for lay, types in sorted(layers.items()):
            r = self.tbl.rowCount(); self.tbl.insertRow(r)
            self.tbl.setItem(r, 0, QTableWidgetItem(lay))
            self.tbl.setItem(r, 1, QTableWidgetItem(", ".join(f"{k}×{v}" for k, v in types.most_common())))
            cb = QComboBox()
            for k, v in ROLES.items(): cb.addItem(v, k)
            cb.setCurrentIndex(list(ROLES).index(guess_role(lay, types)))
            self.tbl.setCellWidget(r, 2, cb)

    def _ok(self):
        if not self.ed.text():
            QMessageBox.information(self, "Import CAD", "Choose a file first."); return
        if "pipe" not in self.roles().values():
            QMessageBox.information(self, "Import CAD", "At least one layer must have the role 'Channel / pipe'."); return
        self.accept()

    def path(self): return self.ed.text()
    def replace(self): return self.chk.isChecked()

    def roles(self):
        return {self.tbl.item(r, 0).text(): self.tbl.cellWidget(r, 2).currentData() for r in range(self.tbl.rowCount())}

    def options(self) -> CadOptions:
        return CadOptions(scale=self.cb_scale.currentData(), tol=self.tol.value(), shape=self.cb_shape.currentText(),
                          depth=self.depth.value(), width=self.width.value(), talud=self.talud.value(),
                          roughness=self.n.value(), slope=self.slope.value() / 100, outfall_invert=self.of_inv.value(),
                          imperv=self.imperv.value(), catch_slope=self.csl.value(),
                          road_half_width=self.rhw.value(), road_max_dist=self.rmax.value(),
                          res_depth=self.rdepth.value(), overflow_freeboard=self.rfree.value(),
                          weir_length=self.wlen.value(), outlet_mode=self.cb_out.currentData(),
                          orifice_dia=self.odia.value())


class ExportDxfDialog(QDialog):
    """Options for the scaled channel plan DXF export."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export scaled channel DXF")
        f = QFormLayout(self)
        self.cb_unit = QComboBox(); [self.cb_unit.addItem(t, k) for t, k in (("meter (1 unit = 1 m)", "m"), ("millimeter (1 unit = 1 mm)", "mm"), ("centimeter", "cm"))]
        self.scale = _spin(500, 20, 5000, 0, 50); self.scale.setPrefix("1 : ")
        self.wall = _spin(0.15, 0.0, 2.0, 3, 0.05, " m")
        self.chk_lab = QCheckBox("Labels (name, size, length, slope, elevation)"); self.chk_lab.setChecked(True)
        self.chk_sec = QCheckBox("Typical section sheet below the plan"); self.chk_sec.setChecked(True)
        for lab, w in (("Drawing units", self.cb_unit), ("Plot scale (2.5 mm text height)", self.scale),
                       ("Channel wall thickness", self.wall)):
            f.addRow(lab, w)
        f.addRow(self.chk_lab); f.addRow(self.chk_sec)
        f.addRow(QLabel("Channels are drawn at their true section width (1:1), not as centerlines."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def options(self):
        from ..core.dxf_export import ExportOptions
        return ExportOptions(unit=self.cb_unit.currentData(), plot_scale=int(self.scale.value()), wall=self.wall.value(),
                             labels=self.chk_lab.isChecked(), sections_sheet=self.chk_sec.isChecked())
