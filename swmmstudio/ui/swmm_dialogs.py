"""Dialog-dialog ala EPA SWMM: opsi simulasi, cari/query objek, edit grup, opsi peta/program, pemilih data laporan."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QDoubleSpinBox, QSpinBox, QComboBox, QDialogButtonBox,
                               QLabel, QLineEdit, QListWidget, QAbstractItemView, QCheckBox, QRadioButton, QGroupBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QHeaderView, QFileDialog, QColorDialog, QGridLayout, QPlainTextEdit)
from ..core.edit import SHAPES


def _spin(v, lo, hi, dec, step=None, suf=""):
    s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(v); s.setSuffix(suf)
    if step: s.setSingleStep(step)
    return s


def _ok(dlg, lay):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
    (lay.addRow(bb) if isinstance(lay, QFormLayout) else lay.addWidget(bb))


# ------------------------------------------------------------------ opsi simulasi
class SimOptionsDialog(QDialog):
    FLOW = ["CFS", "GPM", "MGD", "CMS", "LPS", "MLD"]

    def __init__(self, parent, inp):
        super().__init__(parent); self.setWindowTitle("Simulation Options"); o = lambda k, d: inp.option(k, d)
        f = QFormLayout(self)
        self.flow = QComboBox(); self.flow.addItems(self.FLOW); self.flow.setCurrentText(str(o("FLOW_UNITS", "CMS")).upper())
        self.infil = QComboBox(); self.infil.addItems(["HORTON", "MODIFIED_HORTON", "GREEN_AMPT", "MODIFIED_GREEN_AMPT", "CURVE_NUMBER"]); self.infil.setCurrentText(str(o("INFILTRATION", "HORTON")).upper())
        self.route = QComboBox(); self.route.addItems(["STEADY", "KINWAVE", "DYNWAVE"]); self.route.setCurrentText(str(o("FLOW_ROUTING", "DYNWAVE")).upper())
        self.offs = QComboBox(); self.offs.addItems(["DEPTH", "ELEVATION"]); self.offs.setCurrentText(str(o("LINK_OFFSETS", "DEPTH")).upper())
        self.ponding = QCheckBox("Allow ponding"); self.ponding.setChecked(str(o("ALLOW_PONDING", "NO")).upper() == "YES")
        self.ed = {k: QLineEdit(str(o(k, d))) for k, d in (("START_DATE", "01/01/2026"), ("START_TIME", "00:00:00"), ("END_DATE", "01/01/2026"), ("END_TIME", "06:00:00"),
                                                            ("WET_STEP", "00:01:00"), ("DRY_STEP", "00:05:00"), ("ROUTING_STEP", "0:00:05"), ("REPORT_STEP", "00:05:00"))}
        for lab, w in (("Flow units", self.flow), ("Infiltration model", self.infil), ("Flow routing", self.route), ("Link offsets", self.offs)): f.addRow(lab, w)
        for k, lab in (("START_DATE", "Start analysis on (MM/DD/YYYY)"), ("START_TIME", "Start time (HH:MM:SS)"), ("END_DATE", "End analysis on"), ("END_TIME", "End time"),
                       ("WET_STEP", "Runoff wet weather step"), ("DRY_STEP", "Runoff dry weather step"), ("ROUTING_STEP", "Routing time step"), ("REPORT_STEP", "Reporting time step")):
            f.addRow(lab, self.ed[k])
        f.addRow(self.ponding); _ok(self, f)

    def values(self):
        v = {"FLOW_UNITS": self.flow.currentText(), "INFILTRATION": self.infil.currentText(), "FLOW_ROUTING": self.route.currentText(),
             "LINK_OFFSETS": self.offs.currentText(), "ALLOW_PONDING": "YES" if self.ponding.isChecked() else "NO"}
        v.update({k: e.text().strip() for k, e in self.ed.items()})
        v["REPORT_START_DATE"], v["REPORT_START_TIME"] = v["START_DATE"], v["START_TIME"]
        return v


# ------------------------------------------------------------------ cari & query
class FindDialog(QDialog):
    def __init__(self, parent, nodes, links, subs):
        super().__init__(parent); self.setWindowTitle("Find Object"); self.data = {"Node": nodes, "Link": links, "Subcatchment": subs}
        f = QFormLayout(self); self.kind = QComboBox(); self.kind.addItems(list(self.data)); self.name = QLineEdit(); self.name.setPlaceholderText("e.g. J12, C34")
        self.kind.currentTextChanged.connect(lambda _: None); f.addRow("Object type", self.kind); f.addRow("Name", self.name)
        self.msg = QLabel(""); f.addRow(self.msg); _ok(self, f)

    def accept(self):
        k, n = self.kind.currentText(), self.name.text().strip()
        hits = [x for x in self.data[k] if x.lower() == n.lower()]
        if not hits: self.msg.setText(f"No {k.lower()} named '{n}'."); return
        self.result_ = (k, hits[0]); super().accept()


class QueryDialog(QDialog):
    NODE_PROPS = ["Invert elevation", "Max depth", "Invert + max depth (rim)"]
    LINK_PROPS = ["Slope (%)", "Length", "Height", "Width", "Manning n", "Max Q/Qfull (needs run)", "Max velocity (needs run)"]

    def __init__(self, parent):
        super().__init__(parent); self.setWindowTitle("Map Query"); f = QFormLayout(self)
        self.kind = QComboBox(); self.kind.addItems(["Links", "Nodes"]); self.prop = QComboBox(); self.cmp = QComboBox(); self.cmp.addItems(["Above", "Below", "Equal to"])
        self.val = _spin(0, -1e9, 1e9, 4, 0.1); self.kind.currentTextChanged.connect(self._fill); self._fill()
        for lab, w in (("Find", self.kind), ("Whose", self.prop), ("Is", self.cmp), ("Value", self.val)): f.addRow(lab, w)
        _ok(self, f)

    def _fill(self, *_):
        self.prop.clear(); self.prop.addItems(self.LINK_PROPS if self.kind.currentText() == "Links" else self.NODE_PROPS)


# ------------------------------------------------------------------ edit grup
class GroupEditDialog(QDialog):
    def __init__(self, parent, n_sel_nodes, n_sel_links, n_all_nodes, n_all_links):
        super().__init__(parent); self.setWindowTitle("Group Edit"); lay = QVBoxLayout(self)
        g = QGroupBox("Apply to"); gl = QVBoxLayout(g)
        self.r_sel = QRadioButton(f"Selected objects ({n_sel_nodes} nodes, {n_sel_links} channels)"); self.r_all = QRadioButton(f"All objects ({n_all_nodes} nodes, {n_all_links} channels)")
        (self.r_sel if (n_sel_nodes or n_sel_links) else self.r_all).setChecked(True); gl.addWidget(self.r_sel); gl.addWidget(self.r_all); lay.addWidget(g)
        gl2 = QGroupBox("Channels (tick the properties to change)"); gr = QGridLayout(gl2); self.chk = {}; self.w = {}
        rows = (("shape", "Shape", QComboBox()), ("depth", "Height / diameter (m)", _spin(0.8, 0.05, 50, 3, 0.1)), ("width", "Bottom width (m)", _spin(0.8, 0.05, 100, 3, 0.1)),
                ("talud", "Side slope H:V", _spin(1.0, 0, 20, 2, 0.5)), ("n", "Manning n", _spin(0.015, 0.005, 0.2, 4, 0.001)),
                ("in_offset", "Upstream offset (m)", _spin(0, 0, 100, 3, 0.1)), ("out_offset", "Downstream offset (m)", _spin(0, 0, 100, 3, 0.1)))
        for i, (k, lab, w) in enumerate(rows):
            if k == "shape": w.addItems(SHAPES)
            c = QCheckBox(lab); self.chk[k] = c; self.w[k] = w; gr.addWidget(c, i, 0); gr.addWidget(w, i, 1)
        lay.addWidget(gl2)
        gl3 = QGroupBox("Nodes"); gr3 = QGridLayout(gl3)
        self.c_shift = QCheckBox("Shift invert by (m, ±)"); self.shift = _spin(0, -100, 100, 3, 0.1); self.c_depth = QCheckBox("Max depth (m)"); self.maxd = _spin(1.0, 0.1, 100, 3, 0.1)
        gr3.addWidget(self.c_shift, 0, 0); gr3.addWidget(self.shift, 0, 1); gr3.addWidget(self.c_depth, 1, 0); gr3.addWidget(self.maxd, 1, 1); lay.addWidget(gl3)
        _ok(self, lay)

    def values(self):
        link = {k: (self.w[k].currentText() if k == "shape" else self.w[k].value()) for k, c in self.chk.items() if c.isChecked()}
        node = {}
        if self.c_shift.isChecked(): node["shift_invert"] = self.shift.value()
        if self.c_depth.isChecked(): node["max_depth"] = self.maxd.value()
        return self.r_all.isChecked(), link, node


# ------------------------------------------------------------------ opsi peta & program
class MapOptionsDialog(QDialog):
    def __init__(self, parent, view):
        super().__init__(parent); self.setWindowTitle("Map Display Options"); self.view = view; self.bg = QColor(view.bg)
        f = QFormLayout(self); self.nr = _spin(view.node_r, 2, 20, 0, 1, " px"); self.lw = _spin(view.link_w, 1, 12, 1, 0.5, " px")
        self.cb = QComboBox(); self.cb.addItems(["Light", "White", "Dark"]); self.cb.setCurrentText("Dark" if view.bg.lightness() < 100 else "White" if view.bg.lightness() > 252 else "Light")
        self.chk = {k: QCheckBox(lab) for k, lab in (("subcatch", "Subcatchments"), ("nodes", "Nodes"), ("links", "Channels / links"), ("labels", "Labels"), ("backdrop", "Backdrop"), ("roads", "Road centerlines"))}
        for k, c in self.chk.items(): c.setChecked(view.show[k])
        f.addRow("Node size", self.nr); f.addRow("Link width", self.lw); f.addRow("Background", self.cb)
        for c in self.chk.values(): f.addRow(c)
        _ok(self, f)

    def apply(self):
        v = self.view; v.node_r, v.link_w = int(self.nr.value()), self.lw.value()
        v.bg = {"Light": QColor(250, 250, 248), "White": QColor(255, 255, 255), "Dark": QColor(30, 32, 36)}[self.cb.currentText()]
        for k, c in self.chk.items(): v.show[k] = c.isChecked()
        v.update()


class ProgramOptionsDialog(QDialog):
    def __init__(self, parent, cfg):
        super().__init__(parent); self.setWindowTitle("Program Preferences"); f = QFormLayout(self)
        self.ap = _spin(cfg.get("aperture", 12), 4, 40, 0, 1, " px"); self.al = QCheckBox("Compute conduit length automatically from node coordinates"); self.al.setChecked(cfg.get("auto_length", True))
        self.helpdir = QLineEdit(cfg.get("help_dir", "")); b = QPushButton("Browse…"); b.clicked.connect(self._br)
        row = QHBoxLayout(); row.addWidget(self.helpdir, 1); row.addWidget(b)
        f.addRow("Snap aperture", self.ap); f.addRow(self.al); f.addRow("Help files folder (UserGuide.chm …)", row); _ok(self, f)

    def _br(self):
        d = QFileDialog.getExistingDirectory(self, "Folder containing UserGuide.chm")
        if d: self.helpdir.setText(d)

    def values(self): return dict(aperture=int(self.ap.value()), auto_length=self.al.isChecked(), help_dir=self.helpdir.text())


class ConfigureToolsDialog(QDialog):
    def __init__(self, parent, tools):
        super().__init__(parent); self.setWindowTitle("Configure Tools"); lay = QVBoxLayout(self)
        lay.addWidget(QLabel("External tools appear in the Tools menu. Use {inp} for the current .inp path and {rpt} for the report path."))
        self.t = QTableWidget(0, 2); self.t.setHorizontalHeaderLabels(["Menu text", "Command"]); self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for name, cmd in tools: self._add(name, cmd)
        lay.addWidget(self.t); row = QHBoxLayout(); b1, b2 = QPushButton("Add"), QPushButton("Remove")
        b1.clicked.connect(lambda: self._add("", "")); b2.clicked.connect(lambda: self.t.removeRow(self.t.currentRow()) if self.t.currentRow() >= 0 else None)
        row.addWidget(b1); row.addWidget(b2); row.addStretch(); lay.addLayout(row); _ok(self, lay)

    def _add(self, a, b):
        r = self.t.rowCount(); self.t.insertRow(r); self.t.setItem(r, 0, QTableWidgetItem(a)); self.t.setItem(r, 1, QTableWidgetItem(b))

    def values(self):
        out = []
        for r in range(self.t.rowCount()):
            a, b = self.t.item(r, 0), self.t.item(r, 1)
            if a and b and a.text().strip() and b.text().strip(): out.append((a.text().strip(), b.text().strip()))
        return out


# ------------------------------------------------------------------ pemilih data laporan
class _Picker(QGroupBox):
    def __init__(self, res, title, multi=True, with_var=True):
        super().__init__(title); self.res = res; lay = QVBoxLayout(self)
        row = QHBoxLayout(); self.kind = QComboBox(); self.kind.addItems(["Nodes", "Links"]); row.addWidget(QLabel("Object type")); row.addWidget(self.kind); row.addStretch(); lay.addLayout(row)
        self.flt = QLineEdit(); self.flt.setPlaceholderText("filter…"); lay.addWidget(self.flt)
        self.lst = QListWidget(); self.lst.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection); lay.addWidget(self.lst, 1)
        self.var = QComboBox(); self.var.setVisible(with_var); lay.addWidget(self.var)
        self.kind.currentTextChanged.connect(self._fill); self.flt.textChanged.connect(self._fill_list); self._fill()

    def _fill(self, *_):
        isn = self.kind.currentText() == "Nodes"; self.var.clear()
        self.var.addItems(["Depth (m)", "Head / HGL (m)"] if isn else ["Flow", "Velocity (m/s)", "Flow / full flow"]); self._fill_list()

    def _fill_list(self, *_):
        names = self.res.node_names if self.kind.currentText() == "Nodes" else self.res.link_names
        t = self.flt.text().lower(); self.lst.clear(); self.lst.addItems([n for n in names if t in n.lower()])

    def pick(self): return self.kind.currentText(), [i.text() for i in self.lst.selectedItems()], self.var.currentText()


class SeriesDialog(QDialog):
    """mode 'graph' (banyak objek, 1 variabel) | 'scatter' (X & Y) | 'object' (1 objek, semua variabel) | 'variable' (semua objek, 1 variabel)."""
    def __init__(self, parent, res, mode="graph"):
        super().__init__(parent); self.mode = mode; self.setWindowTitle({"graph": "Time Series Plot", "scatter": "Scatter Plot", "object": "Table by Object", "variable": "Table by Variable", "stats": "Statistics"}[mode])
        self.resize(560, 460); lay = QVBoxLayout(self); h = QHBoxLayout()
        self.a = _Picker(res, "X axis" if mode == "scatter" else "Objects", multi=mode in ("graph", "stats"), with_var=mode != "object")
        if mode == "variable": self.a.lst.setVisible(False); self.a.flt.setVisible(False)
        h.addWidget(self.a)
        if mode == "scatter": self.b = _Picker(res, "Y axis", multi=False); h.addWidget(self.b)
        lay.addLayout(h); _ok(self, lay)

    def accept(self):
        if self.mode != "variable" and not self.a.pick()[1]: return
        if self.mode == "scatter" and not self.b.pick()[1]: return
        super().accept()


class ProfileDialog(QDialog):
    def __init__(self, parent, nodes):
        super().__init__(parent); self.setWindowTitle("Profile Plot"); f = QFormLayout(self)
        self.a = QComboBox(); self.b = QComboBox(); self.a.addItems(nodes); self.b.addItems(nodes); self.b.setCurrentIndex(len(nodes) - 1)
        f.addRow("Start node", self.a); f.addRow("End node", self.b); _ok(self, f)


UNITS_TEXT = """\
PARAMETER                    US CUSTOMARY        SI METRIC
-------------------------------------------------------------
Flow rate                    CFS, GPM, MGD       CMS, LPS, MLD
Rainfall intensity           in/hr               mm/hr
Rainfall volume              inches              mm
Evaporation rate             in/day              mm/day
Infiltration rate            in/hr               mm/hr
Area (subcatchment)          acres               hectares
Area (storage, ponded)       ft²                 m²
Length / width               ft                  m
Depth / elevation            ft                  m
Velocity                     ft/sec              m/sec
Manning's roughness n        s/m^(1/3) (same in both systems)
Slope (subcatchment)         percent             percent
Imperviousness               percent             percent

Note: SWMM only changes the Flow Units option when you switch systems.
Existing numbers are NOT converted — re-enter or convert them yourself.
"""
