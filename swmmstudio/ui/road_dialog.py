"""Desain jalan: potongan melintang (ROW) yang bisa diedit + posisi saluran terhadap jalan. Bangun sendiri, atau impor dari CAD (DXF) / PDF."""
from __future__ import annotations
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QPolygonF
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QWidget, QComboBox, QTableWidget, QTableWidgetItem, QPushButton, QLabel, QLineEdit, QCheckBox,
                               QDoubleSpinBox, QFileDialog, QInputDialog, QMessageBox, QPlainTextEdit, QDialogButtonBox)
from ..core import xs as XSM, section as SC
from ..core.row_sections import TEMPLATES


class XSCanvas(QWidget):
    def __init__(self, dlg):
        super().__init__(); self.d = dlg; self.setMinimumSize(520, 300)

    def paintEvent(self, _):
        d = self.d; x = d.current(); p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor("#1e1f22"))
        wl, wr = x.half_width("L"), x.half_width("R"); zr = x.zone("SALURAN", "R")
        lo, hi = (-wl, wr) if (d.zoom.currentIndex() == 0 or zr is None) else (max(zr[0] - 3.0, 0.0), wr + 0.5)
        k = (self.width() - 40) / ((hi - lo) or 1.0); ox = 20 - lo * k; gy = self.height() * 0.45
        X = lambda m: ox + m * k
        cs, B, H, t = d.channel_dims()
        def draw(side):
            sgn = 1 if side == "R" else -1; a = 0.0; zc = 0.0; pts = []
            for kind, w, sl in x.half(side):
                w = float(w); sl = float(sl); b = a + w; col = QColor(XSM.COLORS.get(kind, "#999"))
                dz = -sl / 100.0 * w if kind in ("ASPAL", "PAVING BLOCK", "TROTOAR", "BAHU") else 0.0
                z0, z1 = zc, zc + dz
                if kind == "SALURAN":
                    p.setBrush(QBrush(QColor(col.red(), col.green(), col.blue(), 70))); p.setPen(Qt.NoPen); p.drawRect(QRectF(min(X(sgn * a), X(sgn * b)), gy - 6, w * k, 6))
                    if B > 0:
                        c = a + (B + 2 * t) / 2; hh = H * k; bw = B * k; tt = t * k; cx = X(sgn * c); top = gy - z0 * k
                        ok = (B + 2 * t) <= w + 1e-6
                        p.setBrush(QBrush(QColor("#7ba7d6" if ok else "#e57373"))); p.setPen(QPen(QColor("#ddd"), 1))
                        p.drawPolygon(QPolygonF([QPointF(cx - bw / 2 - tt, top), QPointF(cx - bw / 2 - tt, top + hh + tt), QPointF(cx + bw / 2 + tt, top + hh + tt), QPointF(cx + bw / 2 + tt, top),
                                                 QPointF(cx + bw / 2, top), QPointF(cx + bw / 2, top + hh), QPointF(cx - bw / 2, top + hh), QPointF(cx - bw / 2, top)]))
                        p.setPen(QColor("#ffd54a" if ok else "#ff8a80")); p.drawText(int(cx - 60), int(top + hh + tt + 14), f"{B:.2f} x {H:.2f}" + ("" if ok else "  > strip"))
                else:
                    top0, top1 = gy - z0 * k, gy - z1 * k; thick = max(5, 0.25 * k)
                    p.setBrush(QBrush(col)); p.setPen(QPen(QColor("#eee"), 0.6))
                    p.drawPolygon(QPolygonF([QPointF(X(sgn * a), top0), QPointF(X(sgn * b), top1), QPointF(X(sgn * b), top1 + thick), QPointF(X(sgn * a), top0 + thick)]))
                p.setPen(QColor("#7fe08a")); mid = (X(sgn * a) + X(sgn * b)) / 2
                if w * k > 26: p.drawText(int(mid - 16), int(self.height() * 0.82 + (12 if side == "L" else 0) + (11 if len(pts) % 2 else 0)), f"{w:g}")
                pts.append(w); a = b; zc = z1
            p.setPen(QPen(QColor("#ef5350"), 1, Qt.DashLine)); p.drawLine(QPointF(X(sgn * a), gy - 40), QPointF(X(sgn * a), self.height() * 0.78))
        draw("R"); draw("L")
        p.setPen(QPen(QColor("#ffd54a"), 1, Qt.DashDotLine)); p.drawLine(QPointF(X(0), gy - 60), QPointF(X(0), self.height() * 0.78)); p.drawText(int(X(0)) + 4, int(gy - 62), "CL")
        p.setPen(QColor("#fff")); p.drawText(20, 18, f"{x.name}   ROW = {x.row():g} m   (left {wl:g} + right {wr:g})")
        z = x.zone("SALURAN", "R")
        if z: p.setPen(QColor("#7fb7ff")); p.drawText(20, 34, f"Channel inner edge {z[0]:g} m from CL   |   strip {z[1] - z[0]:g} m" + (f"   |   clearance {z[1] - z[0] - (B + 2 * t):+.2f} m" if B else ""))


class RoadFormDialog(QDialog):
    """Isian cepat lebar jalan: tiap jenis (median, jalan, kanstin, trotoar, taman, saluran, utility) kiri & kanan; 0 = tidak ada."""
    def __init__(self, win, title, name="", xs=None, create=True):
        super().__init__(win); self.win = win; self.setWindowTitle(title); self.create = create
        from PySide6.QtWidgets import QGridLayout
        self.name = QLineEdit(name); self.name.setEnabled(create)
        self.z0 = QDoubleSpinBox(); self.z1 = QDoubleSpinBox()
        for z in (self.z0, self.z1): z.setRange(-1000, 10000); z.setDecimals(3); z.setValue(5.0)
        self.base = QComboBox(); self.base.addItem("(blank)")
        names = list(dict.fromkeys(list(win.road.xs) + list(TEMPLATES))); self.base.addItems(names)
        self.same = QCheckBox("Left = right"); self.same.setChecked(True)
        self.sp = {}; g = QGridLayout(); g.addWidget(QLabel("Left"), 0, 1); g.addWidget(QLabel("Right"), 0, 2)
        for i, (k, lab) in enumerate(XSM.FORM_KINDS, 1):
            g.addWidget(QLabel(lab + " (m)"), i, 0)
            for j, sd in ((1, "L"), (2, "R")):
                sp = QDoubleSpinBox(); sp.setRange(0, 500); sp.setDecimals(2); sp.setSingleStep(0.1); self.sp[(k, sd)] = sp; g.addWidget(sp, i, j)
            self.sp[(k, "R")].valueChanged.connect(lambda v, k=k: self.same.isChecked() and self.sp[(k, "L")].setValue(v))
        self.same.toggled.connect(lambda on: [self.sp[(k, "L")].setValue(self.sp[(k, "R")].value()) for k, _ in XSM.FORM_KINDS] if on else None)
        L = QVBoxLayout(self)
        f = QGridLayout(); f.addWidget(QLabel("Name"), 0, 0); f.addWidget(self.name, 0, 1)
        if create: f.addWidget(QLabel("Crown EL start / end (m)"), 1, 0); f.addWidget(self.z0, 1, 1); f.addWidget(self.z1, 1, 2)
        f.addWidget(QLabel("Start from section"), 2, 0); f.addWidget(self.base, 2, 1)
        L.addLayout(f); L.addWidget(self.same); L.addLayout(g)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self._ok); bb.rejected.connect(self.reject); L.addWidget(bb)
        self.base.currentTextChanged.connect(self._prefill)
        if xs is not None: self._set(xs)
        else: self.base.setCurrentText("ROW 32" if "ROW 32" in names else "(blank)")

    def _prefill(self, n):
        x = self.win.road.xs.get(n); x = XSM.XS.from_dict(x) if x else (XSM.from_template(n) if n in TEMPLATES else None)
        if x: self._set(x)

    def _set(self, x):
        self.same.setChecked(False)
        for sd in ("R", "L"):
            w = {}
            for k, ww, *_ in x.half(sd): w[k] = w.get(k, 0.0) + float(ww)
            for k, _ in XSM.FORM_KINDS: self.sp[(k, sd)].setValue(w.get(k, 0.0))
        self.same.setChecked(x.left is None)

    def _ok(self):
        if not self.name.text().strip(): QMessageBox.warning(self, "Road", "Give the road a name."); return
        if self.sp[("ASPAL", "R")].value() <= 0 and self.sp[("ASPAL", "L")].value() <= 0: QMessageBox.warning(self, "Road", "The road (asphalt) width must be more than 0."); return
        self.accept()

    def xs(self, xs_name):
        g = lambda sd: {k: self.sp[(k, sd)].value() for k, _ in XSM.FORM_KINDS}
        return XSM.xs_from_widths(xs_name, g("R"), g("L"))


def _redraw(win):
    win.dirty = True; win.net_view.set_model(win.inp, win.road, win.site, keep_view=True)
    try: win._refresh_road()
    except Exception: pass


def create_road(win, pts, parent=None):
    """Road baru dari titik centerline (hasil gambar di peta 2D): form lebar -> Road + section sendiri + row_runs supaya langsung tergambar sebesar ROW-nya."""
    d = RoadFormDialog(parent or win, "New road", f"Road {len(win.road.roads) + 1}")
    if d.exec() != QDialog.Accepted: return None
    name = d.name.text().strip()
    if name in win.road.roads: QMessageBox.warning(win, "Road", f"A road named '{name}' already exists."); return None
    x = d.xs(f"{name} ROW"); win.road.xs[x.name] = x.to_dict(); XSM.register(x)
    r = XSM.road_from_polyline(name, pts, d.z0.value(), d.z1.value(), x); r.row_runs = [[0.0, r.profile[-1][0], x.name]]
    win.road.roads[name] = r; _redraw(win)
    win.statusBar().showMessage(f"Road '{name}' created: {len(pts)} points, {r.profile[-1][0]:.1f} m long, ROW {x.row():g} m"); return r


def edit_road(win, name, parent=None):
    r = win.road.roads[name]; cls = r.row_runs[0][2] if r.row_runs else None
    x0 = win.road.xs.get(cls); x0 = XSM.XS.from_dict(x0) if x0 else (XSM.from_template(cls) if cls in TEMPLATES else None)
    d = RoadFormDialog(parent or win, f"Road widths - {name}", name, x0, create=False)
    if d.exec() != QDialog.Accepted: return False
    x = d.xs(f"{name} ROW"); win.road.xs[x.name] = x.to_dict(); XSM.register(x); XSM.apply_to_road(x, r)
    L = r.profile[-1][0]; r.row_runs = [[0.0, L, x.name]]; _redraw(win)
    win.statusBar().showMessage(f"Road '{name}': ROW {x.row():g} m"); return True


def delete_road(win, name):
    """Hapus road beserta placement saluran yang menunjuk ke sana (saluran di model tidak ikut terhapus)."""
    win.road.roads.pop(name, None); gone = [l for l, p in win.road.placements.items() if p.road == name]
    for l in gone: win.road.placements.pop(l)
    _redraw(win); win.statusBar().showMessage(f"Road '{name}' deleted ({len(gone)} channel placements released)")


class RoadDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Road design - cross section and channel position"); self.resize(1100, 700); self._loading = False
        road = win.road; self.xs_all = {k: XSM.XS.from_dict(v) for k, v in road.xs.items()}
        for k in TEMPLATES: self.xs_all.setdefault(k, XSM.from_template(k))
        self.cb = QComboBox(); self.cb.addItems(list(self.xs_all)); self.cb.setEditable(False)
        self.name = QLineEdit(); self.mirror = QCheckBox("Left side mirrors right"); self.mirror.setChecked(True)
        self.tr = self._table(); self.tl = self._table(); self.tl.setVisible(False)
        self.ch = QComboBox(); self.ch.addItem("(no channel drawn)", ""); [self.ch.addItem(n, n) for n in win.inp.conduits()] if win.inp else None
        self.zoom = QComboBox(); self.zoom.addItems(["Whole ROW", "Zoom: channel zone (right side)"]); self.zoom.currentIndexChanged.connect(lambda *_: self.cv.update())
        self.cv = XSCanvas(self)
        L = QVBoxLayout(); top = QHBoxLayout(); top.addWidget(QLabel("Section")); top.addWidget(self.cb, 1); top.addWidget(QLabel("Name")); top.addWidget(self.name, 1); L.addLayout(top)
        L.addWidget(QLabel("Right side, from the centreline outward (kind / width m / cross slope %)")); L.addWidget(self.tr, 1); row = QHBoxLayout()
        for t, f in (("+ strip", lambda: self._add(self.tr)), ("- strip", lambda: self._del(self.tr)), ("Up", lambda: self._mv(self.tr, -1)), ("Down", lambda: self._mv(self.tr, 1))):
            b = QPushButton(t); b.clicked.connect(f); row.addWidget(b)
        L.addLayout(row); L.addWidget(self.mirror); L.addWidget(self.tl, 1)
        L.addWidget(QLabel("Channel shown in the SALURAN strip")); L.addWidget(self.ch); L.addWidget(self.zoom)
        imp = QHBoxLayout()
        for t, f in (("From CAD (DXF)…", self.imp_dxf), ("From PDF…", self.imp_pdf)):
            b = QPushButton(t); b.clicked.connect(f); imp.addWidget(b)
        L.addLayout(imp); bar = QHBoxLayout()
        for t, f in (("Save section", self.save_new), ("Apply to road…", self.apply_road), ("New road…", self.new_road), ("Edit road widths…", self.edit_widths), ("Delete road…", self.del_road)):
            b = QPushButton(t); b.clicked.connect(f); bar.addWidget(b)
        L.addLayout(bar); lw = QWidget(); lw.setLayout(L); lw.setMaximumWidth(460)
        h = QHBoxLayout(self); h.addWidget(lw); h.addWidget(self.cv, 1)
        self.cb.currentTextChanged.connect(self._load); self.mirror.toggled.connect(lambda on: (self.tl.setVisible(not on), self.cv.update())); self.ch.currentIndexChanged.connect(lambda *_: self.cv.update())
        self._load(self.cb.currentText())

    @staticmethod
    def _table():
        t = QTableWidget(0, 3); t.setHorizontalHeaderLabels(["Kind", "Width (m)", "Slope (%)"]); t.horizontalHeader().setStretchLastSection(True); t.setMinimumHeight(150); return t

    def _row(self, t, kind="ASPAL", w=3.0, sl=0.0):
        r = t.rowCount(); t.insertRow(r); cb = QComboBox(); cb.addItems(XSM.KINDS); cb.setCurrentText(kind if kind in XSM.KINDS else "LAIN"); cb.currentIndexChanged.connect(lambda *_: self.cv.update()); t.setCellWidget(r, 0, cb)
        for c, v in ((1, w), (2, sl)):
            sp = QDoubleSpinBox(); sp.setRange(-100, 1000); sp.setDecimals(3 if c == 1 else 2); sp.setValue(float(v)); sp.valueChanged.connect(lambda *_: self.cv.update()); t.setCellWidget(r, c, sp)

    def _add(self, t): self._row(t); self.cv.update()
    def _del(self, t):
        if t.currentRow() >= 0: t.removeRow(t.currentRow()); self.cv.update()
    def _mv(self, t, d):
        r = t.currentRow(); s = self._read(t)
        if r < 0 or not 0 <= r + d < len(s): return
        s[r], s[r + d] = s[r + d], s[r]; self._fill(t, s); t.selectRow(r + d); self.cv.update()

    def _fill(self, t, strips):
        t.setRowCount(0)
        for k, w, sl in strips: self._row(t, k, w, sl)

    @staticmethod
    def _read(t): return [[t.cellWidget(r, 0).currentText(), t.cellWidget(r, 1).value(), t.cellWidget(r, 2).value()] for r in range(t.rowCount())]

    def _load(self, name):
        x = self.xs_all.get(name)
        if x is None: return
        self.name.setText(x.name); self._fill(self.tr, x.right); self.mirror.setChecked(x.left is None); self._fill(self.tl, x.left or x.right); self.tl.setVisible(x.left is not None); self.cv.update()

    def current(self) -> XSM.XS:
        return XSM.XS(self.name.text().strip() or "Section", self._read(self.tr), None if self.mirror.isChecked() else self._read(self.tl))

    def channel_dims(self):
        n = self.ch.currentData()
        if not n or not self.win.inp: return 0, 0.0, 0.0, 0.0
        c = self.win.inp.conduits().get(n)
        if c is None: return 0, 0.0, 0.0, 0.0
        s = SC.get(self.win.road, n, c.width); nb = 1
        try: from ..core.design import link_barrels; nb = link_barrels(self.win.inp).get(n, 1)
        except Exception: pass
        return nb, c.width * nb + (nb - 1) * 2 * s.t_wall, max(c.depth, 0.1), (s.t_wall + (s.t_top or s.t_wall)) / 2

    # ---------- impor
    def _apply_strips(self, widths):
        """widths: lebar strip kiri ke kanan (m) dari satu potongan penuh; dibuat simetris bila memang simetris, jika tidak kiri / kanan dipisah."""
        w = [round(v, 3) for v in widths]; n = len(w); sym = n >= 3 and all(abs(w[i] - w[n - 1 - i]) <= 0.01 * max(w[i], 1) for i in range(n // 2))
        tpl_kinds = [k for k, *_ in self.xs_all.get(self.cb.currentText(), XSM.from_template("ROW 50")).right]
        def pack(ws, kinds): return [[kinds[i] if i < len(kinds) else "LAIN", v, 0.0] for i, v in enumerate(ws)]
        if sym:
            right = w[n // 2:] if n % 2 == 0 else [w[n // 2] / 2] + w[n // 2 + 1:]
            self._fill(self.tr, pack(right, tpl_kinds)); self.mirror.setChecked(True)
        else:
            c = n // 2; self._fill(self.tr, pack(w[c:], tpl_kinds)); self._fill(self.tl, pack(w[:c][::-1], tpl_kinds)); self.mirror.setChecked(False); self.tl.setVisible(True)
        self.cv.update()
        QMessageBox.information(self, "Imported", f"{n} strips read ({'symmetric' if sym else 'asymmetric'}), total {sum(w):g} m.\nThe kinds are only a guess from the current template. Check them in the table.")

    def _from_numbers(self, nums):
        st, tot = XSM.strips_from_numbers(nums)
        if not st: QMessageBox.warning(self, "No dimensions found", "No row of at least 3 horizontal dimensions was found.\nFor a PDF the dimension text must be real text; if the plot converted text to lines, export a DXF instead."); return
        ws = [v for _, v in st]; unit = 1000.0 if max(ws) > 200 else 1.0; self._apply_strips([v / unit for v in ws])

    def imp_dxf(self):
        p, _ = QFileDialog.getOpenFileName(self, "Cross-section DXF", "", "DXF (*.dxf)")
        if p:
            try: self._from_numbers(XSM.numbers_from_dxf(p))
            except Exception as e: QMessageBox.warning(self, "DXF", str(e))

    def imp_pdf(self):
        p, _ = QFileDialog.getOpenFileName(self, "Cross-section PDF", "", "PDF (*.pdf)")
        if p:
            try: self._from_numbers(XSM.numbers_from_pdf(p))
            except Exception as e: QMessageBox.warning(self, "PDF", str(e))

    # ---------- simpan / terapkan
    def save_new(self):
        x = self.current(); self.win.road.xs[x.name] = x.to_dict(); self.xs_all[x.name] = x
        if self.cb.findText(x.name) < 0: self.cb.addItem(x.name)
        self.win.dirty = True; self.win.statusBar().showMessage(f"Section '{x.name}' saved in the road project (.road.json)")

    def apply_road(self):
        w = self.win; x = self.current(); self.save_new()
        if not w.road.roads: QMessageBox.information(self, "No road", "There is no road yet. Use 'New road from XY / CAD layer…' first."); return
        r, ok = QInputDialog.getItem(self, "Apply to road", "Road:", list(w.road.roads), 0, False)
        if not ok: return
        XSM.apply_to_road(x, w.road.roads[r]); links = [l for l, p in w.road.placements.items() if p.road == r]
        n = 0
        if x.zone("SALURAN", "R") is not None and links: n = XSM.place_channels(w.road, x, links, r, "R")
        w.dirty = True; w._refresh_road(); w.statusBar().showMessage(f"{r}: pavement {x.asphalt_edge('R'):g} m, channel inner edge {x.zone('SALURAN', 'R')[0] if x.zone('SALURAN', 'R') else 0:g} m; {n} channel placements updated")

    def _pick_road(self, title):
        if not self.win.road.roads: QMessageBox.information(self, "No road", "There is no road yet."); return None
        r, ok = QInputDialog.getItem(self, title, "Road:", list(self.win.road.roads), 0, False); return r if ok else None

    def edit_widths(self):
        r = self._pick_road("Edit road widths")
        if r: edit_road(self.win, r, self)

    def del_road(self):
        r = self._pick_road("Delete road")
        if r and QMessageBox.question(self, "Delete road", f"Delete '{r}' and its ROW strips?") == QMessageBox.Yes: delete_road(self.win, r)

    def new_road(self):
        w = self.win; name, ok = QInputDialog.getText(self, "New road", "Road name:", text=f"Road {len(w.road.roads) + 1}")
        if not ok or not name: return
        src, ok = QInputDialog.getItem(self, "New road", "Alignment from:", ["Draw on the 2D map", "Typed XY list", "CAD layer (DXF)"], 0, False)
        if not ok: return
        pts = []
        if src.startswith("Draw"):
            self.accept(); w.net_panel.tool_btn["road"].setChecked(True); w.statusBar().showMessage("Click the road centreline points on the 2D map, Enter / right-click to finish"); return
        if src.startswith("Typed"):
            d = QDialog(self); d.setWindowTitle("XY points"); l = QVBoxLayout(d); te = QPlainTextEdit(); te.setPlaceholderText("x, y   (one point per line, metres)"); l.addWidget(te)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); l.addWidget(bb)
            if not d.exec(): return
            for ln in te.toPlainText().splitlines():
                v = [t for t in ln.replace(";", ",").replace("\t", ",").replace(" ", ",").split(",") if t]
                if len(v) >= 2: pts.append((float(v[0]), float(v[1])))
        else:
            p, _ = QFileDialog.getOpenFileName(self, "CAD with the road centreline", "", "DXF (*.dxf)")
            if not p: return
            from ..core import cad, fastdxf
            lay = cad.scan_layers(p); cand = [l for l, c in lay.items() if c.get("LWPOLYLINE") or c.get("LINE") or c.get("POLYLINE")]
            if not cand: QMessageBox.warning(self, "CAD", "No polyline layers found."); return
            l, ok = QInputDialog.getItem(self, "CAD layer", "Layer with the centreline:", cand, 0, False)
            if not ok: return
            doc = fastdxf.open_slim(p, [l]) or cad.open_cad(p); pl = []
            for e in doc.modelspace():
                if e.dxf.layer != l: continue
                if e.dxftype() == "LWPOLYLINE": pl.append(cad.lw_xy(e))
                elif e.dxftype() == "LINE": pl.append([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)])
            if not pl: QMessageBox.warning(self, "CAD", "No usable polylines on that layer."); return
            pts = max(pl, key=len)
        if len(pts) < 2: QMessageBox.warning(self, "New road", "Need at least two points."); return
        z0, ok = QInputDialog.getDouble(self, "Crown elevation", "Crown EL at the start (m):", 5.0, -1000, 10000, 3)
        if not ok: return
        z1, ok = QInputDialog.getDouble(self, "Crown elevation", "Crown EL at the end (m):", z0, -1000, 10000, 3)
        if not ok: return
        r = XSM.road_from_polyline(name, pts, z0, z1, self.current()); w.road.roads[name] = r; w.dirty = True
        w.statusBar().showMessage(f"Road '{name}' created: {len(pts)} points, {r.profile[-1][0]:.1f} m long, section {self.current().name}")
