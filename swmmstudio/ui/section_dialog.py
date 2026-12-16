"""Editor profil saluran: gambar potongan hidup (tarik pegangan untuk lebar / tinggi) + tebal, tulangan, sambungan, precast / cor konvensional."""
from __future__ import annotations
from dataclasses import asdict
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter, QPen, QBrush, QColor
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QFormLayout, QWidget, QDoubleSpinBox, QSpinBox, QComboBox, QLabel, QPushButton, QDialogButtonBox, QGroupBox)
from ..core import edit, section as SC


class Canvas(QWidget):
    changed = Signal(float, float)        # lebar dalam, tinggi dinding (ditarik)

    def __init__(self, dlg):
        super().__init__(); self.d = dlg; self.setMinimumSize(360, 360); self._drag = None; self.setMouseTracking(True)

    def _geo(self):
        d = self.d; B, H = d.w.value(), d.h.value(); s = d.sec(); tb = s.t_base; tw = s.t_wall
        W, Ht = B + 2 * tw + 0.6, H + tb + s.bedding + 0.5; k = min((self.width() - 40) / W, (self.height() - 50) / Ht)
        ox = self.width() / 2; oy = self.height() - 25
        return B, H, s, k, ox, oy

    def paintEvent(self, _):
        B, H, s, k, ox, oy = self._geo(); p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor("#1e1f22"))
        X = lambda x: ox + x * k; Y = lambda y: oy - y * k          # y: 0 = dasar bawah pasir urug
        tt = s.t_top if s.t_top > 0 else s.t_wall; y0 = s.bedding; yb = y0 + s.t_base; yt = yb + H; hw = B / 2
        if s.bedding > 0: p.fillRect(QRectF(X(-hw - s.t_wall - .1), Y(y0), (B + 2 * s.t_wall + .2) * k, s.bedding * k), QColor("#8a7a55"))
        def poly(pts, col, line="#ddd"): 
            p.setBrush(QBrush(QColor(col))); p.setPen(QPen(QColor(line), 1)); p.drawPolygon([QPointF(X(a), Y(b)) for a, b in pts])
        ext = max(0.0, s.top_up - 0) if False else 0.0
        U = [(-hw - s.t_wall, y0), (hw + s.t_wall, y0), (hw + tt, yt), (hw, yt), (hw, yb + s.haunch), (hw - s.haunch, yb), (-hw + s.haunch, yb), (-hw, yb + s.haunch), (-hw, yt), (-hw - tt, yt)]
        poly(U, "#6c8fb8" if s.kind == "precast" else "#9aa0a6")
        pen = QPen(QColor("#ff5555"), 1.5); p.setPen(pen); c = s.cover                                   # tulangan (skema)
        p.drawPolyline([QPointF(X(-hw - s.t_wall + c), Y(yt - c)), QPointF(X(-hw - s.t_wall + c), Y(y0 + c)), QPointF(X(hw + s.t_wall - c), Y(y0 + c)), QPointF(X(hw + s.t_wall - c), Y(yt - c))])
        p.setPen(QPen(QColor("#ffd54a"), 1, Qt.DashLine)); p.drawLine(QPointF(X(-hw - 0.4), Y(yt)), QPointF(X(hw + 0.4), Y(yt)))
        p.setPen(QColor("#7fe08a")); p.drawText(int(X(-hw)), int(Y(yt)) - 6, f"B = {B:.2f} m   H = {H:.2f} m   t = {s.t_top or s.t_wall:.2f}…{s.t_wall:.2f}   base {s.t_base:.2f}")
        p.setBrush(QBrush(QColor("#ffd54a"))); p.setPen(Qt.NoPen)
        for hx, hy in ((hw, yt), (-hw, yt), (hw, yb + H / 2), (-hw, yb + H / 2)): p.drawEllipse(QPointF(X(hx), Y(hy)), 5, 5)

    def mousePressEvent(self, e):
        B, H, s, k, ox, oy = self._geo(); yb = s.bedding + s.t_base
        for tag, hx, hy in (("h", B / 2, yb + H), ("h", -B / 2, yb + H), ("w", B / 2, yb + H / 2), ("w", -B / 2, yb + H / 2)):
            if abs(e.position().x() - (ox + hx * k)) < 9 and abs(e.position().y() - (oy - hy * k)) < 9: self._drag = tag; return

    def mouseMoveEvent(self, e):
        if not self._drag: return
        B, H, s, k, ox, oy = self._geo(); yb = s.bedding + s.t_base
        if self._drag == "h": self.changed.emit(B, max(0.1, round((oy - e.position().y()) / k - yb, 2)))
        else: self.changed.emit(max(0.2, round(2 * abs(e.position().x() - ox) / k, 2)), H)

    def mouseReleaseEvent(self, _): self._drag = None


class SectionDialog(QDialog):
    def __init__(self, win, link):
        super().__init__(win); self.win, self.link = win, link; self.setWindowTitle(f"Channel profile - {link}"); self.resize(960, 640)
        c = win.inp.conduits()[link]; s = SC.get(win.road, link, c.width)
        sp = lambda v, lo, hi, st=0.01, dec=3: self._sp(v, lo, hi, st, dec)
        self.kind = QComboBox(); self.kind.addItem("Precast (U / box unit + cast-in-place extension)", "precast"); self.kind.addItem("Conventional cast-in-place", "cast")
        self.kind.setCurrentIndex(0 if s.kind == "precast" else 1)
        self.L = sp(c.length, 0.1, 1e5, 0.5, 2); self.w = sp(c.width, 0.2, 20, 0.05, 3); self.h = sp(max(c.depth, 0.1), 0.1, 10, 0.05, 3)
        self.tw = sp(s.t_wall, 0.05, 1.0); self.tt = sp(s.t_top, 0.0, 1.0); self.tb = sp(s.t_base, 0.05, 1.0); self.hn = sp(s.haunch, 0.0, 0.5); self.te = sp(s.t_ext, 0.05, 0.5); self.bd = sp(s.bedding, 0.0, 0.5)
        self.ul = sp(s.unit_len, 0.3, 12, 0.1, 2); self.jt = QComboBox(); [self.jt.addItem(j) for j in SC.JOINTS]; self.jt.setCurrentText(s.joint); self.jg = sp(s.joint_gap, 0.0, 0.1, 0.005)
        self.bm = sp(s.bar_main, 6, 32, 1, 0); self.sm = sp(s.sp_main, 0.05, 0.5, 0.01); self.bdd = sp(s.bar_dist, 6, 32, 1, 0); self.sdd = sp(s.sp_dist, 0.05, 0.5, 0.01)
        self.ly = QSpinBox(); self.ly.setRange(1, 2); self.ly.setValue(s.layers); self.cv = sp(s.cover, 0.02, 0.1); self.ln = sp(s.lean, 0.0, 0.3)
        self._items = [self.kind, self.L, self.w, self.h, self.tw, self.tt, self.tb, self.hn, self.te, self.bd, self.ul, self.jt, self.jg, self.bm, self.sm, self.bdd, self.sdd, self.ly, self.cv, self.ln]
        g1 = QGroupBox("Size"); f1 = QFormLayout(g1); [f1.addRow(a, b) for a, b in (("Type", self.kind), ("Length (m)", self.L), ("Inner width (m)", self.w), ("Wall height (m)", self.h))]
        g2 = QGroupBox("Thickness"); f2 = QFormLayout(g2)
        [f2.addRow(a, b) for a, b in (("Wall at base (m)", self.tw), ("Wall at top (m) 0 = straight", self.tt), ("Base slab (m)", self.tb), ("Haunch (m)", self.hn), ("Cast extension wall (m)", self.te), ("Sand bedding (m)", self.bd), ("Lean concrete (m, cast)", self.ln))]
        g3 = QGroupBox("Units and joints"); f3 = QFormLayout(g3); [f3.addRow(a, b) for a, b in (("Unit length (m)", self.ul), ("Joint type", self.jt), ("Joint gap (m)", self.jg))]
        g4 = QGroupBox("Reinforcement (assumed take-off layout)"); f4 = QFormLayout(g4)
        [f4.addRow(a, b) for a, b in (("Main bar dia (mm)", self.bm), ("Main spacing (m)", self.sm), ("Distribution dia (mm)", self.bdd), ("Distribution spacing (m)", self.sdd), ("Layers", self.ly), ("Cover (m)", self.cv))]
        left = QVBoxLayout(); [left.addWidget(g) for g in (g1, g2, g3, g4)]
        self.cv_ = Canvas(self); self.cv_.changed.connect(self._drag); self.info = QLabel(); self.info.setWordWrap(True); self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        right = QVBoxLayout(); right.addWidget(self.cv_, 1); right.addWidget(self.info)
        top = QHBoxLayout(); lw = QWidget(); lw.setLayout(left); lw.setMaximumWidth(330); top.addWidget(lw); rw = QWidget(); rw.setLayout(right); top.addWidget(rw, 1)
        ib = QHBoxLayout(); [ib.addWidget(b) for b in (self._btn('Read dimensions from PDF…', self.from_pdf), self._btn('Read dimensions from DXF…', self.from_dxf))]
        bb = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Close); bb.button(QDialogButtonBox.Apply).clicked.connect(self.apply); bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self); lay.addLayout(top); lay.addLayout(ib); lay.addWidget(QLabel("Rebar, thickness, unit length and joint are take-off assumptions, replace them with the manufacturer / structural design data.")); lay.addWidget(bb)
        for wd in self._items: (wd.currentIndexChanged if isinstance(wd, QComboBox) else wd.valueChanged).connect(self._refresh)
        self._refresh()

    @staticmethod
    def _btn(t, f):
        b = QPushButton(t); b.clicked.connect(f); return b

    def _fill(self, nums):
        from ..core import xs as XSM
        from PySide6.QtWidgets import QMessageBox
        r = XSM.profile_from_numbers(nums)
        if not r: QMessageBox.warning(self, "Dimensions", "No dimension numbers found (PDF text must be real text, not outlines)."); return
        m = {"B": self.w, "H": self.h, "t_wall": self.tw, "t_top": self.tt, "t_base": self.tb, "bedding": self.bd}
        for k, wd in m.items():
            if k in r: wd.setValue(r[k])
        if "H" not in r and "H_total" in r: self.h.setValue(r["H_total"] - r.get("t_base", self.tb.value()))
        QMessageBox.information(self, "Dimensions read", "Guessed from the drawing (check against it):\n" + "\n".join(f"{k} = {v:.3f}" if not isinstance(v, str) else v for k, v in r.items()))

    def from_pdf(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from ..core import xs as XSM
        p, _ = QFileDialog.getOpenFileName(self, "Precast detail PDF", "", "PDF (*.pdf)")
        if p:
            try: self._fill(XSM.numbers_from_pdf(p))
            except Exception as e: QMessageBox.warning(self, "PDF", str(e))

    def from_dxf(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from ..core import xs as XSM
        p, _ = QFileDialog.getOpenFileName(self, "Precast detail DXF", "", "DXF (*.dxf)")
        if p:
            try: self._fill(XSM.numbers_from_dxf(p))
            except Exception as e: QMessageBox.warning(self, "DXF", str(e))

    @staticmethod
    def _sp(v, lo, hi, st, dec):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(st); s.setValue(v); return s

    def sec(self):
        return SC.Section(kind=self.kind.currentData(), t_wall=self.tw.value(), t_top=self.tt.value(), t_base=self.tb.value(), haunch=self.hn.value(), t_ext=self.te.value(), bedding=self.bd.value(),
                          unit_len=self.ul.value(), joint=self.jt.currentText(), joint_gap=self.jg.value(), bar_main=self.bm.value(), sp_main=self.sm.value(), bar_dist=self.bdd.value(), sp_dist=self.sdd.value(),
                          layers=self.ly.value(), cover=self.cv.value(), lean=self.ln.value())

    def _drag(self, B, H):
        for wd, v in ((self.w, B), (self.h, H)): wd.blockSignals(True); wd.setValue(v); wd.blockSignals(False)
        self._refresh()

    def _preview(self):
        return SC.channel_quantities(self.win.inp, self.win.road, self.link, ov=dict(length=self.L.value(), width=self.w.value(), depth=self.h.value()), sec=self.sec())

    def _refresh(self, *_):
        self.cv_.update()
        try: r = self._preview()
        except Exception as e: self.info.setText(f"(preview unavailable: {e})"); return
        t = (f"<b>{r['kind']}</b>  x{r['barrels']} barrel  |  wall height {r['wall_height']:.2f} m (unit {r['precast_height']:.2f} + cast extension {r['extension_height']:.2f})<br>"
             f"Concrete {r['concrete_m3']:.2f} m³ (precast {r['concrete_precast_m3']:.2f}, cast in place {r['concrete_cast_m3']:.2f}) | sand bedding {r['bedding_m3']:.2f} m³ | lean {r['lean_m3']:.2f} m³<br>"
             f"Units {r['units']} | joints {r['joints']} ({r['joint_length_m']:.1f} m sealant, grout {r['grout_m3']:.3f} m³) | formwork {r['formwork_m2']:.1f} m²<br>"
             f"Rebar: factory {r['rebar_precast_kg']:.0f} kg, site {r['rebar_site_kg']:.0f} kg")
        self.info.setText(t)

    def apply(self):
        w = self.win
        def go():
            edit.set_link(w.inp, self.link, length=self.L.value(), depth=self.h.value(), width=self.w.value())
            SC.put(w.road, self.link, self.sec()); from ..core.design import sync_node_depths; sync_node_depths(w.inp)
        w._edit(go, f"{self.link}: profile updated")
