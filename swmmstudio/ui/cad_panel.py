"""Panel "Drawing": kanvas + command line + tombol status (SNAP GRID ORTHO POLAR OSNAP DYN LWT) + toolbar properti + palette Properties + dialog."""
from __future__ import annotations
import math
from PySide6.QtCore import Qt, QEvent, QSize
from PySide6.QtGui import QColor, QFont, QPixmap, QIcon, QPainter, QShortcut, QKeySequence
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit, QLineEdit, QLabel, QToolButton, QComboBox, QSplitter, QDialog, QDialogButtonBox, QFormLayout,
                               QDoubleSpinBox, QSpinBox, QCheckBox, QTableWidget, QTableWidgetItem, QPushButton, QFileDialog, QMessageBox, QGridLayout, QTextEdit, QHeaderView,
                               QGroupBox, QScrollArea, QFrame, QSizePolicy)
from ezdxf import colors as ezcolors
from ezdxf.tools import pattern as ezpattern

from ..core.caddoc import CadDoc, LWEIGHTS
from .cad_canvas import CadCanvas, OS_ALL, OS_NAMES
from .cad_engine import REGISTRY, ALIASES
from . import cad_cmds, cad_modify  # noqa: F401  (mendaftarkan perintah)

ACI_STD = [(256, "ByLayer"), (0, "ByBlock"), (1, "Red"), (2, "Yellow"), (3, "Green"), (4, "Cyan"), (5, "Blue"), (6, "Magenta"), (7, "White")]


def aci_icon(aci, size=14):
    pm = QPixmap(size, size)
    if aci in (256, 0): pm.fill(QColor(180, 180, 180))
    else:
        r, g, b = ezcolors.aci2rgb(aci); pm.fill(QColor(r, g, b))
    return QIcon(pm)


def rgb_icon(rgb, size=14):
    pm = QPixmap(size, size); pm.fill(QColor(*rgb)); return QIcon(pm)


def lw_text(v): return "ByLayer" if v == -1 else "ByBlock" if v == -2 else "Default" if v == -3 else f"{v / 100:.2f} mm"


# ------------------------------------------------------------------ dialog
def dlg_color(cv, current=256):
    d = QDialog(cv); d.setWindowTitle("Select Color"); v = QVBoxLayout(d); g = QGridLayout(); sel = {"v": current}
    items = [(256, "ByLayer"), (0, "ByBlock")] + [(i, str(i)) for i in range(1, 10)] + [(i, str(i)) for i in range(10, 256, 10)]
    for k, (a, name) in enumerate(items):
        b = QPushButton(name); b.setIcon(aci_icon(a)); b.clicked.connect(lambda _=0, a=a: (sel.__setitem__("v", a), d.accept())); g.addWidget(b, k // 6, k % 6)
    v.addLayout(g); row = QHBoxLayout(); sp = QSpinBox(); sp.setRange(0, 256); sp.setValue(current); row.addWidget(QLabel("Index (0-256):")); row.addWidget(sp)
    ok = QPushButton("OK"); ok.clicked.connect(lambda: (sel.__setitem__("v", sp.value()), d.accept())); row.addWidget(ok); v.addLayout(row)
    return sel["v"] if d.exec() == QDialog.Accepted else None


def dlg_linetype(cv, current="BYLAYER"):
    d = QDialog(cv); d.setWindowTitle("Select Linetype"); v = QVBoxLayout(d); cb = QComboBox(); names = ["ByLayer", "ByBlock"] + cv.cd.linetypes(); cb.addItems(names)
    if current.upper() in [n.upper() for n in names]: cb.setCurrentIndex([n.upper() for n in names].index(current.upper()))
    v.addWidget(cb); bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); v.addWidget(bb)
    return cb.currentText().upper() if d.exec() == QDialog.Accepted and cb.currentText().lower() in ("bylayer", "byblock") else (cb.currentText() if d.result() == QDialog.Accepted else None)


def dlg_layers(cv):
    cd = cv.cd; d = QDialog(cv); d.setWindowTitle("Layer Properties Manager"); d.resize(760, 460); v = QVBoxLayout(d)
    tb = QTableWidget(); cols = ["Name", "On", "Freeze", "Lock", "Color", "Linetype", "Lineweight"]; tb.setColumnCount(len(cols)); tb.setHorizontalHeaderLabels(cols); tb.verticalHeader().setVisible(False)
    tb.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); tb.setSelectionBehavior(QTableWidget.SelectRows); v.addWidget(tb)
    changed = {"v": False}

    def fill():
        tb.blockSignals(True); Ls = cd.layers(); tb.setRowCount(len(Ls))
        for r, L in enumerate(Ls):
            it = QTableWidgetItem(("✔ " if L["name"] == cd.cur["layer"] else "") + L["name"]); it.setData(Qt.UserRole, L["name"])
            if L["name"] in ("0", "Defpoints"): it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            tb.setItem(r, 0, it)
            for c, key in ((1, "on"), (2, "freeze"), (3, "lock")):
                cbx = QCheckBox(); cbx.setChecked(L[key]); cbx.toggled.connect(lambda val, n=L["name"], k=key: (cd.set_layer(n, **{k: val}), changed.__setitem__("v", True), cv.invalidate()))
                w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setAlignment(Qt.AlignCenter); h.addWidget(cbx); tb.setCellWidget(r, c, w)
            bc = QPushButton(str(L["color"])); bc.setIcon(rgb_icon(L["rgb"])); bc.clicked.connect(lambda _=0, n=L["name"]: pick_color(n)); tb.setCellWidget(r, 4, bc)
            lt = QComboBox(); lt.addItems(cd.linetypes()); lt.setCurrentText(L["linetype"]) if L["linetype"] in cd.linetypes() else None
            lt.currentTextChanged.connect(lambda t, n=L["name"]: (cd.set_layer(n, linetype=t), changed.__setitem__("v", True), cv.invalidate())); tb.setCellWidget(r, 5, lt)
            lw = QComboBox(); lw.addItems([lw_text(x) for x in LWEIGHTS if x >= 0]); vals = [x for x in LWEIGHTS if x >= 0]
            cur = L["lineweight"] if L["lineweight"] in vals else 25; lw.setCurrentIndex(vals.index(cur))
            lw.currentIndexChanged.connect(lambda i, n=L["name"], vals=vals: (cd.set_layer(n, lineweight=vals[i]), changed.__setitem__("v", True), cv.invalidate())); tb.setCellWidget(r, 6, lw)
        tb.blockSignals(False)

    def pick_color(n):
        cur = abs(cd.doc.layers.get(n).color); a = dlg_color(cv, cur)
        if a is not None and a not in (0, 256): cd.set_layer(n, color=a); changed["v"] = True; fill(); cv.invalidate()

    def on_item(it):
        if it.column() != 0: return
        old = it.data(Qt.UserRole); new = it.text().replace("✔ ", "").strip()
        if new and new != old and new not in cd.doc.layers:
            try: cd.set_layer(old, newname=new); changed["v"] = True
            except Exception: pass
        fill()
    tb.itemChanged.connect(on_item)
    row = QHBoxLayout()
    def new_layer():
        i = 1
        while f"Layer{i}" in cd.doc.layers: i += 1
        cd.add_layer(f"Layer{i}"); changed["v"] = True; fill()
    def del_layer():
        r = tb.currentRow()
        if r < 0: return
        n = tb.item(r, 0).data(Qt.UserRole)
        try: cd.delete_layer(n); changed["v"] = True
        except Exception as ex: QMessageBox.warning(d, "Delete layer", str(ex))
        fill()
    def set_cur():
        r = tb.currentRow()
        if r >= 0: cd.cur["layer"] = tb.item(r, 0).data(Qt.UserRole); fill(); cv.modes_changed.emit()
    for t, f in (("New Layer", new_layer), ("Delete Layer", del_layer), ("Set Current", set_cur)):
        b = QPushButton(t); b.clicked.connect(f); row.addWidget(b)
    row.addStretch(); cl = QPushButton("Close"); cl.clicked.connect(d.accept); row.addWidget(cl); v.addLayout(row)
    fill(); d.exec()
    if changed["v"]: cd.commit(); cv.invalidate(); cv.doc_changed.emit()
    cv.modes_changed.emit(); return True


def dlg_dsettings(cv):
    d = QDialog(cv); d.setWindowTitle("Drafting Settings"); v = QVBoxLayout(d); sv = cv.sv
    g = QGroupBox("Object Snap modes"); gl = QGridLayout(g); cbs = {}
    for i, k in enumerate(OS_ALL): c = QCheckBox(f"{OS_NAMES[k]}"); c.setChecked(k in sv["osnap_modes"]); cbs[k] = c; gl.addWidget(c, i // 2, i % 2)
    v.addWidget(g); f = QFormLayout()
    def sp(val, lo, hi, dec=3): s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(val); return s
    grid = sp(sv["grid_sp"], 1e-6, 1e9); snap = sp(sv["snap_sp"], 1e-6, 1e9); polar = sp(sv["polar_inc"], 0.1, 180, 1); lts = sp(sv["ltscale"], 0.01, 1e6)
    pb = QSpinBox(); pb.setRange(2, 30); pb.setValue(sv["pickbox"]); ap = QSpinBox(); ap.setRange(4, 50); ap.setValue(sv["apert"])
    f.addRow("Grid spacing", grid); f.addRow("Snap spacing", snap); f.addRow("Polar angle increment (°)", polar); f.addRow("Linetype scale (display)", lts); f.addRow("Pickbox size (px)", pb); f.addRow("Osnap aperture (px)", ap); v.addLayout(f)
    g2 = QGroupBox("Modes"); l2 = QHBoxLayout(g2); mc = {}
    for k, t in (("osnap", "Object Snap (F3)"), ("grid", "Grid (F7)"), ("snap", "Snap (F9)"), ("dyn", "Dynamic input (F12)"), ("lwt", "Lineweight")): c = QCheckBox(t); c.setChecked(sv[k]); mc[k] = c; l2.addWidget(c)
    v.addWidget(g2); bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); v.addWidget(bb)
    if d.exec() != QDialog.Accepted: return None
    sv["osnap_modes"] = {k for k, c in cbs.items() if c.isChecked()}; sv.update(grid_sp=grid.value(), snap_sp=snap.value(), polar_inc=polar.value(), ltscale=lts.value(), pickbox=pb.value(), apert=ap.value())
    for k, c in mc.items(): sv[k] = c.isChecked()
    cv.modes_changed.emit(); cv.update(); return True


def dlg_hatch(cv, params):
    d = QDialog(cv); d.setWindowTitle("Hatch Creation"); v = QVBoxLayout(d); f = QFormLayout()
    names = sorted(ezpattern.load().keys()); pat = QComboBox(); pat.addItems(names); pat.setEditable(True); pat.setCurrentText(params.get("pattern", "ANSI31"))
    sc = QDoubleSpinBox(); sc.setRange(0.0001, 1e6); sc.setDecimals(4); sc.setValue(params.get("scale", 1.0)); an = QDoubleSpinBox(); an.setRange(-360, 360); an.setValue(params.get("angle", 0.0))
    so = QCheckBox("Solid fill"); so.setChecked(params.get("solid", False)); col = QSpinBox(); col.setRange(0, 256); col.setValue(params.get("color", 256))
    f.addRow("Pattern", pat); f.addRow("Scale", sc); f.addRow("Angle (°)", an); f.addRow("Color index (256 = ByLayer)", col); f.addRow("", so); v.addLayout(f)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); v.addWidget(bb)
    if d.exec() != QDialog.Accepted: return None
    return dict(pattern=pat.currentText().upper(), scale=sc.value(), angle=an.value(), solid=so.isChecked(), color=col.value())


def dlg_mtext(cv, text="", height=2.5):
    d = QDialog(cv); d.setWindowTitle("Text Editor"); d.resize(420, 260); v = QVBoxLayout(d); te = QTextEdit(); te.setPlainText(text); v.addWidget(te)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); v.addWidget(bb)
    return te.toPlainText().replace("\n", "\\P") if d.exec() == QDialog.Accepted and te.toPlainText().strip() else None


def dlg_dimstyle(cv):
    cd = cv.cd; ds = cd.doc.dimstyles.get("Standard"); d = QDialog(cv); d.setWindowTitle("Dimension Style Manager - Standard"); v = QVBoxLayout(d); f = QFormLayout(); w = {}
    for key, lab, dec, default in (("dimtxt", "Text height", 3, 2.5), ("dimasz", "Arrow size", 3, 2.5), ("dimexo", "Extension line offset from origin", 3, 0.625), ("dimexe", "Extension beyond dim line", 3, 1.25),
                                   ("dimgap", "Text gap", 3, 0.625), ("dimscale", "Overall scale", 3, 1.0), ("dimlfac", "Linear measurement factor", 4, 1.0)):
        s = QDoubleSpinBox(); s.setRange(0.0, 1e6); s.setDecimals(dec); s.setValue(float(ds.dxf.get(key, default))); w[key] = s; f.addRow(lab, s)
    dec = QSpinBox(); dec.setRange(0, 8); dec.setValue(int(ds.dxf.get("dimdec", 2))); f.addRow("Precision (decimals)", dec); v.addLayout(f)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); v.addWidget(bb)
    if d.exec() != QDialog.Accepted: return None
    for k, s in w.items(): ds.dxf.set(k, s.value())
    ds.dxf.set("dimdec", dec.value()); cd.commit(); return True


def dlg_file_open(cv, **kw): return QFileDialog.getOpenFileName(cv, "Open drawing", "", "CAD drawings (*.dxf *.dwg);;DXF (*.dxf);;DWG (*.dwg)")[0]
def dlg_file_save(cv, filter="DXF (*.dxf)", default="drawing.dxf", **kw): return QFileDialog.getSaveFileName(cv, "Save", default, filter)[0]
def dlg_confirm(cv, text="", **kw): return QMessageBox.question(cv, "SWMM Studio", text) == QMessageBox.Yes


# ------------------------------------------------------------------ command line
class CmdLine(QWidget):
    def __init__(self, cv: CadCanvas):
        super().__init__(); self.cv = cv; self.hist = []; self.hi = 0
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumBlockCount(500); self.log.setFixedHeight(64)
        self.log.setStyleSheet("background:#20262e; color:#d6dbe3; font-family:monospace; font-size:12px; border:0;")
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); self.lab = QLabel("Command:"); self.lab.setStyleSheet("background:#2b323c; color:#ffffff; font-family:monospace; padding:2px 6px;")
        self.ed = QLineEdit(); self.ed.setStyleSheet("background:#2b323c; color:#ffffff; font-family:monospace; border:0; padding:2px;"); self.ed.installEventFilter(self)
        row.addWidget(self.lab); row.addWidget(self.ed, 1); v.addWidget(self.log); v.addLayout(row)
        self.ed.returnPressed.connect(self.submit); cv.log.connect(self.say); cv.prompt_changed.connect(self.on_prompt); cv.typed.connect(self.on_typed)
        self.say("Type a command (L, PL, C, M, CO, TR ... ) and press Enter/Space.  F1 = command list.")

    def say(self, t): self.log.appendPlainText(str(t)); self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
    def on_prompt(self, txt):
        self.lab.setText((txt + " ") if txt else "Command:"); self.ed.setPlaceholderText("")
    def on_typed(self, t): self.ed.setFocus(); self.ed.insert(t)

    def submit(self):
        text = self.ed.text(); self.ed.clear(); eng = self.cv.eng
        if eng.active(): eng.on_text(text)
        elif text.strip():
            self.hist.append(text.strip()); self.hi = len(self.hist); self.say("Command: " + text.strip()); self.cv.eng.start(text)
        elif eng.last: self.cv.eng.start(eng.last)
        self.cv.update()
        if not self.ed.hasFocus() or True: self.ed.setFocus()

    def eventFilter(self, o, ev):
        if o is self.ed and ev.type() == QEvent.KeyPress:
            k = ev.key(); eng = self.cv.eng
            if k == Qt.Key_Escape: self.ed.clear(); (eng.cancel() if eng.active() else None); self.cv.sel.clear() if not eng.active() else None; self.cv.update(); return True
            if k == Qt.Key_Space and not (eng.prompt is not None and eng.prompt.text_ok):
                self.submit(); return True
            if k == Qt.Key_Up and self.hist: self.hi = max(0, self.hi - 1); self.ed.setText(self.hist[self.hi]); return True
            if k == Qt.Key_Down and self.hist: self.hi = min(len(self.hist), self.hi + 1); self.ed.setText(self.hist[self.hi] if self.hi < len(self.hist) else ""); return True
            fk = {Qt.Key_F3: "osnap", Qt.Key_F7: "grid", Qt.Key_F8: "ortho", Qt.Key_F9: "snap", Qt.Key_F10: "polar", Qt.Key_F12: "dyn"}.get(k)
            if fk: self.cv.toggle(fk); return True
            if k == Qt.Key_F1: self.cv.run_command("HELP"); return True
        return super().eventFilter(o, ev)


# ------------------------------------------------------------------ properties palette
class PropsPalette(QWidget):
    def __init__(self, panel):
        super().__init__(); self.pn = panel; self.cv = panel.cv; v = QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6)
        self.head = QLabel("No selection"); self.head.setStyleSheet("font-weight:bold;"); v.addWidget(self.head)
        f = QFormLayout(); self.lay = QComboBox(); self.col = QComboBox(); self.lt = QComboBox(); self.lw = QComboBox()
        for c in (self.lay, self.col, self.lt, self.lw): c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); c.setMinimumContentsLength(10)
        f.addRow("Layer", self.lay); f.addRow("Color", self.col); f.addRow("Linetype", self.lt); f.addRow("Lineweight", self.lw); v.addLayout(f)
        self.geo = QLabel(""); self.geo.setWordWrap(True); self.geo.setTextInteractionFlags(Qt.TextSelectableByMouse); self.geo.setStyleSheet("font-family:monospace; font-size:11px;"); v.addWidget(self.geo); v.addStretch()
        self.setMinimumWidth(220); self._lock = False
        for c in (self.lay, self.col, self.lt, self.lw): c.activated.connect(self._changed)

    def refresh(self):
        self._lock = True; cd = self.cv.cd; sel = [cd.get(h) for h in self.cv.sel if cd.get(h)]
        self.lay.clear(); self.lay.addItems([L["name"] for L in cd.layers()])
        self.col.clear()
        for a, n in ACI_STD: self.col.addItem(aci_icon(a), n, a)
        self.lt.clear(); self.lt.addItems(["ByLayer", "ByBlock"] + cd.linetypes()); self.lw.clear()
        for x in [-1, -2] + [v for v in LWEIGHTS if v >= 0]: self.lw.addItem(lw_text(x), x)
        if not sel:
            self.head.setText("No selection (current settings)"); self._set(cd.cur["layer"], cd.cur["color"], cd.cur["linetype"], cd.cur["lineweight"]); self.geo.setText("")
        else:
            t = {e.dxftype() for e in sel}; self.head.setText((next(iter(t)) if len(t) == 1 else "All") + f" ({len(sel)})" if len(sel) > 1 else sel[0].dxftype())
            e = sel[0]; self._set(e.dxf.layer, e.dxf.get("color", 256), e.dxf.get("linetype", "BYLAYER"), e.dxf.get("lineweight", -1))
            self.geo.setText(self._geo(e) if len(sel) == 1 else "")
        self._lock = False

    def _set(self, layer, color, lt, lw):
        self.lay.setCurrentText(layer); i = self.col.findData(color)
        if i < 0: self.col.addItem(aci_icon(color), str(color), color); i = self.col.findData(color)
        self.col.setCurrentIndex(i); self.lt.setCurrentText("ByLayer" if lt.upper() == "BYLAYER" else "ByBlock" if lt.upper() == "BYBLOCK" else lt); j = self.lw.findData(lw); self.lw.setCurrentIndex(max(j, 0))

    def _geo(self, e):
        t = e.dxftype(); L = []
        try:
            if t == "LINE": L += [f"Start  {e.dxf.start.x:.3f}, {e.dxf.start.y:.3f}", f"End    {e.dxf.end.x:.3f}, {e.dxf.end.y:.3f}", f"Length {(e.dxf.end - e.dxf.start).magnitude:.4f}"]
            elif t == "CIRCLE": L += [f"Center {e.dxf.center.x:.3f}, {e.dxf.center.y:.3f}", f"Radius {e.dxf.radius:.4f}", f"Area   {math.pi * e.dxf.radius ** 2:.4f}"]
            elif t == "ARC": L += [f"Center {e.dxf.center.x:.3f}, {e.dxf.center.y:.3f}", f"Radius {e.dxf.radius:.4f}", f"Start  {e.dxf.start_angle:.2f}°  End {e.dxf.end_angle:.2f}°"]
            elif t == "LWPOLYLINE":
                from ..core import cadgeom as G
                P = self.cv.cd.poly_of(e); L += [f"Vertices {len(e)}", f"Closed   {bool(e.closed)}", f"Length   {P.length():.4f}"] + ([f"Area     {abs(G.poly_area(P)):.4f}"] if e.closed else [])
            elif t in ("TEXT", "MTEXT"): L += [f"Insert {e.dxf.insert.x:.3f}, {e.dxf.insert.y:.3f}", f"Text   {e.dxf.text if t == 'TEXT' else e.plain_text()[:40]}"]
        except Exception: pass
        L.append(f"Handle {e.dxf.handle}"); return "\n".join(L)

    def _changed(self, *_):
        if self._lock: return
        cd = self.cv.cd; layer = self.lay.currentText(); col = self.col.currentData(); lt = self.lt.currentText(); lw = self.lw.currentData(); sel = [cd.get(h) for h in self.cv.sel if cd.get(h)]
        if sel and not self.cv.eng.active():
            for e in sel:
                if cd.layer_locked(e.dxf.layer): continue
                e.dxf.layer = layer; e.dxf.color = col; e.dxf.linetype = lt if lt not in ("ByLayer",) else "BYLAYER"; e.dxf.lineweight = lw
            cd.commit(); self.cv.invalidate(); self.cv.doc_changed.emit()
        else:
            cd.cur.update(layer=layer, color=col, linetype=lt if lt != "ByLayer" else "BYLAYER", lineweight=lw); self.cv.modes_changed.emit()


# ------------------------------------------------------------------ panel utama
class CadPanel(QWidget):
    def __init__(self):
        super().__init__(); self.cv = CadCanvas(); cv = self.cv
        cv.dialogs.update(layers=dlg_layers, dsettings=dlg_dsettings, hatch=lambda cv, params: dlg_hatch(cv, params), mtext=lambda cv, text="", height=2.5: dlg_mtext(cv, text, height), dimstyle=dlg_dimstyle,
                          color=dlg_color, linetype=dlg_linetype, file_open=dlg_file_open, file_save=dlg_file_save, confirm=dlg_confirm, props=lambda cv, **k: self.toggle_props(True))
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        # toolbar properti (Layer / Color / Linetype / Lineweight)
        tb = QWidget(); tl = QHBoxLayout(tb); tl.setContentsMargins(6, 3, 6, 3)
        self.b_layers = QToolButton(); self.b_layers.setText("Layers…"); self.b_layers.setToolTip("Layer Properties Manager (LA)"); self.b_layers.clicked.connect(lambda: cv.run_command("LAYER"))
        self.c_layer = QComboBox(); self.c_layer.setMinimumWidth(130); self.c_color = QComboBox(); self.c_color.setMinimumWidth(100); self.c_lt = QComboBox(); self.c_lt.setMinimumWidth(100); self.c_lw = QComboBox(); self.c_lw.setMinimumWidth(90)
        for w_, t in ((self.b_layers, None), (self.c_layer, "Layer"), (self.c_color, "Color"), (self.c_lt, "Linetype"), (self.c_lw, "Lineweight")):
            if t: w_.setToolTip(t)
            tl.addWidget(w_)
        self.b_props = QToolButton(); self.b_props.setText("Properties"); self.b_props.setCheckable(True); self.b_props.setChecked(False); self.b_props.toggled.connect(self.toggle_props); tl.addWidget(self.b_props); tl.addStretch()
        self.lab_file = QLabel(""); tl.addWidget(self.lab_file); v.addWidget(tb)
        self._tb_lock = False
        for c in (self.c_layer, self.c_color, self.c_lt, self.c_lw): c.activated.connect(self._tb_changed)
        # kanvas + palette
        self.split = QSplitter(Qt.Horizontal); self.split.addWidget(cv); self.props = PropsPalette(self); self.split.addWidget(self.props); self.split.setStretchFactor(0, 1); self.split.setSizes([900, 230]); self.props.setVisible(False); v.addWidget(self.split, 1)
        self.cmd = CmdLine(cv); v.addWidget(self.cmd)
        # status bar
        st = QWidget(); sl = QHBoxLayout(st); sl.setContentsMargins(6, 2, 6, 2); self.lab_xy = QLabel("0.0000, 0.0000, 0.0000"); self.lab_xy.setMinimumWidth(220); self.lab_xy.setStyleSheet("font-family:monospace;"); sl.addWidget(self.lab_xy)
        self.tog = {}
        for key, lab, tip in (("snap", "SNAP", "Snap Mode (F9)"), ("grid", "GRID", "Grid Display (F7)"), ("ortho", "ORTHO", "Ortho Mode (F8)"), ("polar", "POLAR", "Polar Tracking (F10)"),
                              ("osnap", "OSNAP", "Object Snap (F3)  -  right-click: Drafting Settings"), ("dyn", "DYN", "Dynamic Input (F12)"), ("lwt", "LWT", "Show/Hide Lineweight")):
            b = QToolButton(); b.setText(lab); b.setCheckable(True); b.setToolTip(tip); b.setStyleSheet("QToolButton{padding:2px 8px;} QToolButton:checked{background:#cfe2f6; border:1px solid #1565c0;}"); b.setMinimumWidth(b.fontMetrics().horizontalAdvance(lab) + 22); b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            b.clicked.connect(lambda _=False, k=key: cv.toggle(k)); b.setContextMenuPolicy(Qt.CustomContextMenu); b.customContextMenuRequested.connect(lambda _p: cv.run_command("DSETTINGS")); self.tog[key] = b; sl.addWidget(b)
        sl.addStretch(); self.lab_cmd = QLabel(""); sl.addWidget(self.lab_cmd); v.addWidget(st)
        cv.status.connect(lambda s: self.lab_xy.setText(s)); cv.modes_changed.connect(self.sync); cv.sel_changed.connect(self.on_sel); cv.doc_changed.connect(self.on_doc)
        for key, seq in (("osnap", "F3"), ("grid", "F7"), ("ortho", "F8"), ("snap", "F9"), ("polar", "F10"), ("dyn", "F12")):
            sc = QShortcut(QKeySequence(seq), self); sc.setContext(Qt.WidgetWithChildrenShortcut); sc.activated.connect(lambda k=key: cv.toggle(k))
        sc = QShortcut(QKeySequence("F1"), self); sc.setContext(Qt.WidgetWithChildrenShortcut); sc.activated.connect(lambda: cv.run_command("HELP"))
        cv.prompt_changed.connect(lambda t: self.lab_cmd.setText(t)); self.sync(); self.on_doc(); cv.setFocus()

    def toggle_props(self, on=True): self.props.setVisible(bool(on)); self.b_props.blockSignals(True); self.b_props.setChecked(bool(on)); self.b_props.blockSignals(False)

    def sync(self):
        for k, b in self.tog.items(): b.blockSignals(True); b.setChecked(bool(self.cv.sv[k])); b.blockSignals(False)
        cd = self.cv.cd; self._tb_lock = True
        self.c_layer.clear(); self.c_layer.addItems([L["name"] for L in cd.layers()]); self.c_layer.setCurrentText(cd.cur["layer"])
        self.c_color.clear()
        for a, n in ACI_STD: self.c_color.addItem(aci_icon(a), n, a)
        i = self.c_color.findData(cd.cur["color"]); self.c_color.setCurrentIndex(max(i, 0))
        self.c_lt.clear(); self.c_lt.addItems(["ByLayer", "ByBlock"] + cd.linetypes()); lt = cd.cur["linetype"]; self.c_lt.setCurrentText("ByLayer" if lt.upper() == "BYLAYER" else lt)
        self.c_lw.clear()
        for x in [-1, -2] + [v for v in LWEIGHTS if v >= 0]: self.c_lw.addItem(lw_text(x), x)
        self.c_lw.setCurrentIndex(max(self.c_lw.findData(cd.cur["lineweight"]), 0)); self._tb_lock = False
        self.props.refresh()

    def _tb_changed(self, *_):
        if self._tb_lock: return
        cd = self.cv.cd; layer = self.c_layer.currentText(); col = self.c_color.currentData(); lt = self.c_lt.currentText(); lw = self.c_lw.currentData(); sel = [cd.get(h) for h in self.cv.sel if cd.get(h)]
        if sel and not self.cv.eng.active():
            for e in sel:
                if cd.layer_locked(e.dxf.layer): continue
                e.dxf.layer = layer; e.dxf.color = col; e.dxf.linetype = "BYLAYER" if lt == "ByLayer" else lt; e.dxf.lineweight = lw
            cd.commit(); self.cv.invalidate(); self.cv.doc_changed.emit()
        else: cd.cur.update(layer=layer, color=col, linetype="BYLAYER" if lt == "ByLayer" else lt, lineweight=lw)
        self.cv.setFocus()

    def on_sel(self):
        self.props.refresh()
        sel = [self.cv.cd.get(h) for h in self.cv.sel if self.cv.cd.get(h)]
        if sel:
            self._tb_lock = True; self.c_layer.setCurrentText(sel[0].dxf.layer); self._tb_lock = False
        self.cv.update()

    def on_doc(self):
        cd = self.cv.cd; self.lab_file.setText(((cd.path.split("/")[-1].split("\\")[-1]) if cd.path else "(unsaved drawing)") + (" *" if cd.dirty else "")); self.sync()
