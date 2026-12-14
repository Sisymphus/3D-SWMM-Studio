"""Dialog properti untuk edit manual: node, saluran, catchment, hujan, default."""
from __future__ import annotations
from PySide6.QtWidgets import (QDialog, QFormLayout, QDoubleSpinBox, QComboBox, QDialogButtonBox, QLabel, QLineEdit)
from ..core.edit import SHAPES, storage_info


def _spin(v, lo, hi, dec, step=None, suf=""):
    s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(v); s.setSuffix(suf)
    if step: s.setSingleStep(step)
    return s


def _buttons(dlg, form):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); form.addRow(bb)


class NodeDialog(QDialog):
    def __init__(self, parent, node):
        super().__init__(parent); self.setWindowTitle(f"{node.kind.title()} {node.name}")
        f = QFormLayout(self); self.store = None
        if node.kind == "STORAGE" and getattr(parent, "inp", None) is not None:
            si = storage_info(parent.inp, node.name)
            if si:
                self.store = si
                self.bed = _spin(si["bed"], -1000, 10000, 3, 0.1, " m"); self.twl = _spin(si["twl"], -1000, 10000, 3, 0.1, " m")
                self.area = _spin(si["area"] or 0.0, 0, 1e8, 1, 50, " m²"); self.area.setEnabled(si["area"] is not None)
                self.info = QLabel(); self.x = _spin(node.x, -1e9, 1e9, 3, 1.0, " m"); self.y = _spin(node.y, -1e9, 1e9, 3, 1.0, " m")
                for lab, w in (("Bed (bottom) elevation", self.bed), ("Design top water level (TWL)", self.twl), ("Surface area", self.area)): f.addRow(lab, w)
                f.addRow("Depth / volume at TWL", self.info); f.addRow("X", self.x); f.addRow("Y", self.y)
                for w in (self.bed, self.twl, self.area): w.valueChanged.connect(self._upd)
                self._upd(); _buttons(self, f); return
        self.inv = _spin(node.invert, -1000, 10000, 3, 0.1, " m")
        self.dep = _spin(node.max_depth, 0, 100, 3, 0.1, " m"); self.dep.setEnabled(node.kind != "OUTFALL")
        self.x = _spin(node.x, -1e9, 1e9, 3, 1.0, " m"); self.y = _spin(node.y, -1e9, 1e9, 3, 1.0, " m")
        for lab, w in (("Invert elevation", self.inv), ("Max depth", self.dep), ("X", self.x), ("Y", self.y)): f.addRow(lab, w)
        _buttons(self, f)

    def _upd(self):
        d = self.twl.value() - self.bed.value(); v = d * self.area.value() if self.area.isEnabled() else None
        self.info.setText(f"depth {d:.3f} m" + (f"   |   volume {v:,.0f} m³" if v is not None else "   |   (tabulated storage curve)") + ("   ⚠ TWL must be above bed" if d <= 0 else ""))

    def values(self):
        if self.store is not None:
            return dict(bed=self.bed.value(), twl=self.twl.value(), area=self.area.value() if self.area.isEnabled() else None, x=self.x.value(), y=self.y.value())
        return dict(invert=self.inv.value(), max_depth=self.dep.value(), x=self.x.value(), y=self.y.value())


class LinkDialog(QDialog):
    def __init__(self, parent, c):
        super().__init__(parent); self.setWindowTitle(f"Channel {c.name}  ({c.from_node} → {c.to_node})")
        f = QFormLayout(self)
        self.shape = QComboBox(); self.shape.addItems(SHAPES); self.shape.setCurrentText(c.shape if c.shape in SHAPES else "RECT_OPEN")
        self.depth = _spin(c.depth, 0.05, 50, 3, 0.1, " m"); self.width = _spin(c.width, 0.05, 100, 3, 0.1, " m")
        self.talud = _spin((c.side_slopes[0] or 1.0), 0, 20, 2, 0.5)
        self.length = _spin(c.length, 0.1, 1e6, 3, 1.0, " m"); self.n = _spin(c.roughness, 0.005, 0.2, 4, 0.001)
        self.inoff = _spin(c.in_offset, 0, 100, 3, 0.1, " m"); self.outoff = _spin(c.out_offset, 0, 100, 3, 0.1, " m")
        for lab, w in (("Shape", self.shape), ("Height / diameter", self.depth), ("Bottom width", self.width),
                       ("Side slope H:V (trapezoid)", self.talud), ("Length", self.length), ("Manning n", self.n),
                       ("Upstream offset (drop)", self.inoff), ("Downstream offset (drop)", self.outoff)):
            f.addRow(lab, w)
        _buttons(self, f)

    def values(self):
        return dict(shape=self.shape.currentText(), depth=self.depth.value(), width=self.width.value(), talud=self.talud.value(),
                    length=self.length.value(), n=self.n.value(), in_offset=self.inoff.value(), out_offset=self.outoff.value())


class CatchmentDialog(QDialog):
    def __init__(self, parent, nodes, default_outlet, area_ha, imperv=70.0, slope=1.0):
        super().__init__(parent); self.setWindowTitle("New catchment")
        f = QFormLayout(self)
        f.addRow(QLabel(f"Area: {area_ha:.3f} ha"))
        self.out = QComboBox(); self.out.addItems(nodes)
        if default_outlet in nodes: self.out.setCurrentText(default_outlet)
        self.imp = _spin(imperv, 0, 100, 0, 5, " %"); self.sl = _spin(slope, 0.01, 50, 2, 0.5, " %")
        for lab, w in (("Outlet node", self.out), ("Impervious", self.imp), ("Slope", self.sl)): f.addRow(lab, w)
        _buttons(self, f)

    def values(self):
        return dict(outlet=self.out.currentText(), imperv=self.imp.value(), slope=self.sl.value())


class RainDialog(QDialog):
    def __init__(self, parent, intensity=200.0, duration=60.0):
        super().__init__(parent); self.setWindowTitle("Design rainfall (constant intensity)")
        f = QFormLayout(self)
        self.i = _spin(intensity, 0, 2000, 1, 10, " mm/h"); self.d = _spin(duration, 5, 2880, 0, 10, " min")
        f.addRow("Intensity", self.i); f.addRow("Duration", self.d)
        _buttons(self, f)

    def values(self): return self.i.value(), self.d.value()


class DefaultsDialog(QDialog):
    """Nilai awal untuk objek baru yang digambar."""
    def __init__(self, parent, d: dict):
        super().__init__(parent); self.setWindowTitle("Defaults for new objects")
        f = QFormLayout(self)
        self.shape = QComboBox(); self.shape.addItems(SHAPES); self.shape.setCurrentText(d["shape"])
        self.depth = _spin(d["depth"], 0.05, 50, 2, 0.1, " m"); self.width = _spin(d["width"], 0.05, 100, 2, 0.1, " m")
        self.n = _spin(d["n"], 0.005, 0.2, 4, 0.001); self.jd = _spin(d["jdepth"], 0.1, 50, 2, 0.1, " m")
        self.slope = _spin(d["slope"] * 100, 0, 20, 3, 0.05, " %"); self.sd = _spin(d["sdepth"], 0.2, 50, 2, 0.5, " m")
        self.sa = _spin(d["sarea"], 1, 1e7, 0, 100, " m²")
        for lab, w in (("Channel shape", self.shape), ("Channel height / diameter", self.depth), ("Channel bottom width", self.width),
                       ("Manning n", self.n), ("Junction max depth", self.jd), ("Bed slope for auto invert on new nodes", self.slope),
                       ("Reservoir max depth", self.sd), ("Reservoir area", self.sa)):
            f.addRow(lab, w)
        _buttons(self, f)

    def values(self):
        return dict(shape=self.shape.currentText(), depth=self.depth.value(), width=self.width.value(), n=self.n.value(),
                    jdepth=self.jd.value(), slope=self.slope.value() / 100, sdepth=self.sd.value(), sarea=self.sa.value())
