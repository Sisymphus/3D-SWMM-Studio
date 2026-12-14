"""Backdrop (DXF terskala / gambar / PDF): penggambaran di peta, dialog, kalibrasi 2 titik, simpan di <model>.backdrops.json."""
from __future__ import annotations
import os
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPen, QColor, QPolygonF, QTransform, QFont
from PySide6.QtWidgets import (QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QDoubleSpinBox, QSpinBox, QRadioButton, QPushButton,
                               QTableWidget, QTableWidgetItem, QSlider, QCheckBox, QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
                               QApplication, QDialogButtonBox, QGroupBox, QHeaderView)
from ..core import backdrop as B
from .swmm_dialogs import _spin, _ok

FILTER = "Backdrops (*.dxf *.dwg *.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp);;AutoCAD (*.dxf *.dwg);;PDF (*.pdf);;Images (*.png *.jpg *.jpeg *.tif *.tiff *.bmp);;All files (*)"


# ------------------------------------------------------------------ penggambaran
def qimages(bd):
    """QImage penuh + versi kecil (untuk zoom-out), di-cache pada objek backdrop."""
    if bd._qimg is None and bd.img is not None:
        w, h = bd.img.size; data = bd.img.tobytes("raw", "RGB")
        q = QImage(data, w, h, 3 * w, QImage.Format_RGB888).copy(); bd._qimg = q
        bd._qsmall = q.scaled(2048, 2048, Qt.KeepAspectRatio, Qt.SmoothTransformation) if max(w, h) > 2400 else q
    return bd._qimg, bd._qsmall


def _legible(rgb, light_bg):
    r, g, b = rgb; lum = 0.299 * r + 0.587 * g + 0.114 * b
    if light_bg and lum > 215: return (90, 90, 90)
    if not light_bg and lum < 60: return (200, 200, 200)
    return rgb


def paint_backdrops(view, p: QPainter):
    if not view.show.get("backdrop", True): return
    light = view.bg.lightness() > 128
    for bd in view.backdrops:
        if not bd.visible: continue
        p.save()
        try:
            (_paint_dxf if bd.kind == "dxf" else _paint_raster)(view, p, bd, light)
        except Exception:
            pass
        p.restore()


def _paint_raster(view, p, bd, light):
    if bd.img is None: return
    full, small = qimages(bd); W, H = bd.img_size
    dst = QPolygonF([view.W(c.real, c.imag) for c in bd.raster_corners()]); br = dst.boundingRect()
    if not br.intersects(QRectF(view.rect())): return
    t = QTransform()
    if not QTransform.quadToQuad(QPolygonF([QPointF(0, 0), QPointF(W, 0), QPointF(W, H), QPointF(0, H)]), dst, t): return
    img = small if small is not None and br.width() < small.width() * 1.2 else full
    p.setRenderHint(QPainter.SmoothPixmapTransform, True); p.setOpacity(bd.opacity)
    p.setTransform(t); p.drawImage(QRectF(0, 0, W, H), img)
    p.resetTransform(); p.setOpacity(1.0)
    if not bd.georef:
        p.setPen(QPen(QColor(220, 60, 20), 2, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawPolygon(dst)
        p.setFont(QFont("Sans", 9, QFont.Bold)); p.setPen(QColor(200, 50, 10))
        p.drawText(dst[0] + QPointF(6, 16), f"{bd.name}: NOT CALIBRATED (position/scale is a guess) → Backdrop ▸ Calibrate")


def _paint_dxf(view, p, bd, light):
    if bd.xy is None or len(bd.xy) == 0: return
    Wd, bb = bd.world_xy(), bd.world_bbox()
    x0, y0 = view.screen_to_world(0, view.height()); x1, y1 = view.screen_to_world(view.width(), 0)
    key = frozenset(bd.layers_off)
    if bd._cache_key != key:
        bd._cache_key = key; bd._lay_ok = np.array([l not in bd.layers_off for l in bd.pl_layer], dtype=bool)
    vis = bd._lay_ok & (bb[:, 2] >= x0) & (bb[:, 0] <= x1) & (bb[:, 3] >= y0) & (bb[:, 1] <= y1)
    diag = np.hypot(bb[:, 2] - bb[:, 0], bb[:, 3] - bb[:, 1]) * view.s
    vis &= diag > 1.2
    idx = np.nonzero(vis)[0]
    if len(idx) > 25000: idx = idx[diag[idx] > 5][:25000]
    groups = {}
    for i in idx.tolist(): groups.setdefault(bd.pl_rgb[i], []).append(i)
    p.setOpacity(bd.opacity); s, ox, oy = view.s, view.ox, view.oy
    for rgb, ids in groups.items():
        p.setPen(QPen(QColor(*_legible(rgb, light)), 1)); p.setBrush(Qt.NoBrush)
        for i in ids:
            seg = Wd[bd.offs[i]:bd.offs[i + 1]]
            xs = (seg[:, 0] * s + ox).tolist(); ys = (-seg[:, 1] * s + oy).tolist()
            p.drawPolyline(QPolygonF([QPointF(a, b) for a, b in zip(xs, ys)]))
    # teks (hanya bila cukup besar di layar)
    n = 0; ar = abs(bd.a)
    for (x, y, h, txt, rgb, layer) in bd.texts:
        if layer in bd.layers_off or h <= 0: continue
        px_h = h * ar * s
        if px_h < 5 or px_h > 140: continue
        w = bd.to_world(complex(x, y))
        if not (x0 <= w.real <= x1 and y0 <= w.imag <= y1): continue
        f = QFont("Sans"); f.setPixelSize(max(5, int(px_h))); p.setFont(f); p.setPen(QColor(*_legible(rgb, light)))
        c = view.W(w.real, w.imag); p.drawText(c, txt); n += 1
        if n > 500: break
    p.setOpacity(1.0)


# ------------------------------------------------------------------ dialog muat
class LoadDialog(QDialog):
    def __init__(self, parent, path):
        super().__init__(parent); self.setWindowTitle("Add Backdrop"); self.path = path; self.kind = B.kind_of(path)
        f = QFormLayout(self); f.addRow("File", QLabel(os.path.basename(path)))
        self.page = QSpinBox(); self.dpi = QSpinBox(); self.scale = QDoubleSpinBox(); self.unit = QComboBox()
        if self.kind == "pdf":
            try: n = B.pdf_page_count(path)
            except Exception: n = 1
            self.page.setRange(1, max(1, n)); f.addRow(f"Page (1–{n})", self.page)
            self.dpi.setRange(50, 600); self.dpi.setValue(150); f.addRow("Render resolution (dpi)", self.dpi)
            self.scale.setRange(0, 1e6); self.scale.setDecimals(0); self.scale.setSingleStep(100)
            f.addRow("Plot scale 1 : (0 = unknown)", self.scale)
            f.addRow(QLabel("If the PDF was plotted at a known scale (e.g. 1:1000), enter it, then verify with Calibrate.\nOtherwise leave 0 and calibrate with two known points."))
        elif self.kind == "dxf":
            self.unit.addItems(list(B.UNIT_NAMES)); f.addRow("Drawing units", self.unit)
            f.addRow(QLabel("'auto' reads $INSUNITS from the file. Coordinates are kept as in the drawing\n(same coordinate system as the SWMM model when both came from the same AutoCAD file)."))
        else:
            f.addRow(QLabel("A world file (.pgw/.jgw/.tfw/.wld) next to the image georeferences it automatically.\nOtherwise it is placed at the model and you calibrate it with two known points."))
        _ok(self, f)

    def values(self):
        return dict(page=self.page.value() - 1, dpi=float(self.dpi.value()), plot_scale=self.scale.value(), unit_mode=self.unit.currentText() or "auto")


# ------------------------------------------------------------------ dialog kalibrasi
class CalibDialog(QDialog):
    def __init__(self, parent, bd, c1, c2, nodes):
        """c1, c2 = posisi klik (koordinat dunia SAAT INI) ; nodes = {nama: (x, y, ...)}"""
        super().__init__(parent); self.setWindowTitle(f"Calibrate backdrop — {bd.name}"); self.bd, self.nodes = bd, nodes
        v = QVBoxLayout(self)
        cur = abs(c2 - c1)
        v.addWidget(QLabel(f"Point A and B were picked on the backdrop. Current distance between them: {cur:.3f} m (as displayed now)."))
        self.r2 = QRadioButton("Two points with known real coordinates (position + scale + rotation)"); self.r1 = QRadioButton("Known distance only (scale; point A stays in place)")
        self.r2.setChecked(True); v.addWidget(self.r2); v.addWidget(self.r1)
        g = QGroupBox("Real-world coordinates"); f = QFormLayout(g)
        self.ax, self.ay, self.bx, self.by = (_spin(0, -1e9, 1e9, 3, 1) for _ in range(4))
        names = ["—"] + sorted(nodes)
        self.na, self.nb = QComboBox(), QComboBox(); self.na.addItems(names); self.nb.addItems(names)
        self.na.currentTextChanged.connect(lambda t: self._pick(t, self.ax, self.ay)); self.nb.currentTextChanged.connect(lambda t: self._pick(t, self.bx, self.by))
        self.ax.setValue(c1.real); self.ay.setValue(c1.imag); self.bx.setValue(c2.real); self.by.setValue(c2.imag)
        f.addRow("A: take from node", self.na); f.addRow("A  X", self.ax); f.addRow("A  Y", self.ay)
        f.addRow("B: take from node", self.nb); f.addRow("B  X", self.bx); f.addRow("B  Y", self.by); v.addWidget(g)
        self.dist = _spin(cur, 0.0001, 1e9, 3, 1, " m"); h = QHBoxLayout(); h.addWidget(QLabel("Real distance A–B:")); h.addWidget(self.dist); v.addLayout(h)
        self.r2.toggled.connect(lambda on: (g.setEnabled(on), self.dist.setEnabled(not on))); g.setEnabled(True); self.dist.setEnabled(False)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)

    def _pick(self, name, sx, sy):
        if name in self.nodes: sx.setValue(self.nodes[name][0]); sy.setValue(self.nodes[name][1])

    def result_points(self):
        return (complex(self.ax.value(), self.ay.value()), complex(self.bx.value(), self.by.value())), self.dist.value(), self.r2.isChecked()


# ------------------------------------------------------------------ dialog penempatan
class PlaceDialog(QDialog):
    def __init__(self, parent, bd, ext):
        super().__init__(parent); self.setWindowTitle(f"Place / scale — {bd.name}"); self.bd, self.ext = bd, ext
        f = QFormLayout(self)
        if bd.kind == "dxf":
            self.sc = _spin(abs(bd.a), 1e-9, 1e9, 6, 0.001); self.rot = _spin(bd.rotation_deg(), -360, 360, 4, 1); self.ox = _spin(bd.b.real, -1e12, 1e12, 3, 1); self.oy = _spin(bd.b.imag, -1e12, 1e12, 3, 1)
            f.addRow("Scale (metre per drawing unit)", self.sc); f.addRow("Rotation (°)", self.rot); f.addRow("Offset X (m)", self.ox); f.addRow("Offset Y (m)", self.oy)
        else:
            c = bd.raster_corners(); ll = c[3]
            self.mode = QComboBox(); self.mode.addItems(["Metre per pixel", "Plot scale 1 : N (uses dpi)"]); f.addRow("Scale by", self.mode)
            self.mpp = _spin(abs(bd.a), 1e-9, 1e9, 6, 0.01); self.plot = _spin(bd.plot_scale or 1000, 1, 1e7, 0, 100); self.dpi = _spin(bd.dpi, 10, 2000, 1, 10)
            self.x0 = _spin(ll.real, -1e12, 1e12, 3, 1); self.y0 = _spin(ll.imag, -1e12, 1e12, 3, 1); self.rot = _spin(bd.rotation_deg(), -360, 360, 4, 1)
            f.addRow("Metre per pixel", self.mpp); f.addRow("Plot scale 1 :", self.plot); f.addRow("Image dpi (PDF render)", self.dpi)
            f.addRow("Lower-left corner X (m)", self.x0); f.addRow("Lower-left corner Y (m)", self.y0); f.addRow("Rotation (°)", self.rot)
            self.size_lbl = QLabel(); f.addRow("Image size", self.size_lbl)
            self.mpp.valueChanged.connect(self._upd); self._upd()
            fb = QPushButton("Fit to model extent"); fb.clicked.connect(self._fit); f.addRow(fb)
            self.mode.currentIndexChanged.connect(lambda i: (self.mpp.setEnabled(i == 0), self.plot.setEnabled(i == 1), self.dpi.setEnabled(i == 1)))
            self.plot.setEnabled(False); self.dpi.setEnabled(False)
        _ok(self, f)

    def _upd(self):
        w, h = self.bd.img_size; m = self.mpp.value(); self.size_lbl.setText(f"{w} × {h} px  =  {w * m:,.1f} × {h * m:,.1f} m")

    def _fit(self):
        if not self.ext: return
        x0, y0, x1, y1 = self.ext; w, h = self.bd.img_size; m = max((x1 - x0) * 1.1 / w, (y1 - y0) * 1.1 / h)
        self.mpp.setValue(m); self.mode.setCurrentIndex(0); self.x0.setValue((x0 + x1) / 2 - w * m / 2); self.y0.setValue((y0 + y1) / 2 - h * m / 2)

    def apply(self):
        bd = self.bd; import math
        if bd.kind == "dxf":
            a = self.sc.value() * complex(math.cos(math.radians(self.rot.value())), math.sin(math.radians(self.rot.value())))
            bd.set_transform(a, complex(self.ox.value(), self.oy.value()), True)
        else:
            if self.mode.currentIndex() == 1:
                bd.dpi = self.dpi.value(); B.place_by_scale(bd, self.plot.value(), self.x0.value(), self.y0.value(), self.rot.value())
            else:
                bd.set_transform(*B.place_raster(bd.img_size[0], bd.img_size[1], self.x0.value(), self.y0.value(), self.mpp.value(), self.rot.value()), True)


class LayersDialog(QDialog):
    def __init__(self, parent, bd):
        super().__init__(parent); self.setWindowTitle(f"DXF layers — {bd.name}"); self.bd = bd; v = QVBoxLayout(self)
        self.lw = QListWidget()
        for n in bd.layers:
            it = QListWidgetItem(n); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Unchecked if n in bd.layers_off else Qt.Checked)
            c = bd.layers[n]; it.setForeground(QColor(*B and _clamp(c))); self.lw.addItem(it)
        v.addWidget(self.lw)
        h = QHBoxLayout()
        for t, st in (("All on", Qt.Checked), ("All off", Qt.Unchecked)):
            b = QPushButton(t); b.clicked.connect(lambda _=0, st=st: [self.lw.item(i).setCheckState(st) for i in range(self.lw.count())]); h.addWidget(b)
        v.addLayout(h); _ok(self, v); self.resize(320, 460)

    def apply(self):
        self.bd.layers_off = {self.lw.item(i).text() for i in range(self.lw.count()) if self.lw.item(i).checkState() != Qt.Checked}


def _clamp(c): return tuple(min(170, max(0, int(x))) for x in c)


# ------------------------------------------------------------------ manager
class ManagerDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Backdrops"); v = QVBoxLayout(self)
        self.t = QTableWidget(0, 5); self.t.setHorizontalHeaderLabels(["Show", "Name", "Type", "Opacity", "Status"])
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch); self.t.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.t.setSelectionBehavior(QTableWidget.SelectRows); self.t.setSelectionMode(QTableWidget.SingleSelection); self.t.verticalHeader().setVisible(False)
        v.addWidget(self.t)
        row = QHBoxLayout()
        for text, fn in (("Add…", self.add), ("Remove", self.remove), ("▲", lambda: self.move(-1)), ("▼", lambda: self.move(1)), ("Zoom to", self.zoom),
                         ("Calibrate…", self.calib), ("Place / scale…", self.place), ("Layers…", self.layers), ("Lock/unlock", self.lock)):
            b = QPushButton(text); b.clicked.connect(lambda _=0, fn=fn: fn()); row.addWidget(b)
        v.addLayout(row); self.fill(); self.resize(820, 330)

    def sel(self):
        r = self.t.currentRow(); L = self.win.backdrops
        return L[r] if 0 <= r < len(L) else None

    def fill(self):
        keep = self.t.currentRow(); self.t.blockSignals(True); self.t.setRowCount(0)
        for i, bd in enumerate(self.win.backdrops):
            self.t.insertRow(i)
            c = QTableWidgetItem(); c.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled); c.setCheckState(Qt.Checked if bd.visible else Qt.Unchecked); self.t.setItem(i, 0, c)
            n = QTableWidgetItem(("🔒 " if bd.locked else "") + bd.name); n.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.t.setItem(i, 1, n)
            k = QTableWidgetItem({"dxf": "AutoCAD", "image": "Image", "pdf": "PDF"}[bd.kind]); k.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.t.setItem(i, 2, k)
            s = QSlider(Qt.Horizontal); s.setRange(5, 100); s.setValue(int(bd.opacity * 100)); s.valueChanged.connect(lambda val, bd=bd: self._op(bd, val)); self.t.setCellWidget(i, 3, s)
            st = ("calibrated" if bd.georef else "NOT calibrated") + (f" · {bd.scale_m_per_unit():.5g} m/{'unit' if bd.kind == 'dxf' else 'px'}" if bd.kind != "pdf" or bd.georef else "")
            it = QTableWidgetItem(st + (f" · {bd.note}" if bd.note else "")); it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            if not bd.georef: it.setForeground(QColor(200, 60, 20))
            self.t.setItem(i, 4, it)
        self.t.blockSignals(False)
        if self.win.backdrops: self.t.selectRow(max(0, min(keep, len(self.win.backdrops) - 1)))
        self.t.itemChanged.connect(self._chk) if not getattr(self, "_conn", False) else None; self._conn = True

    def _chk(self, it):
        if it.column() == 0 and 0 <= it.row() < len(self.win.backdrops):
            self.win.backdrops[it.row()].visible = it.checkState() == Qt.Checked; self.win.bd_changed()

    def _op(self, bd, val): bd.opacity = val / 100.0; self.win.net_view.update(); self.win.bd_save()

    def add(self): self.win.backdrop_load(); self.fill()
    def remove(self):
        bd = self.sel()
        if bd: self.win.backdrops.remove(bd); self.win.bd_changed(); self.fill()
    def move(self, d):
        r = self.t.currentRow(); L = self.win.backdrops; j = r + d
        if 0 <= r < len(L) and 0 <= j < len(L): L[r], L[j] = L[j], L[r]; self.win.bd_changed(); self.fill(); self.t.selectRow(j)
    def zoom(self):
        bd = self.sel()
        if bd: self.win.bd_zoom(bd)
    def calib(self):
        bd = self.sel()
        if bd: self.hide(); self.win.backdrop_calibrate(bd)
    def place(self):
        bd = self.sel()
        if bd: self.win.backdrop_place(bd); self.fill()
    def layers(self):
        bd = self.sel()
        if bd and bd.kind == "dxf": self.win.backdrop_layers(bd)
    def lock(self):
        bd = self.sel()
        if bd: bd.locked = not bd.locked; self.win.bd_save(); self.fill()


# ------------------------------------------------------------------ mixin untuk MainWindow
class BackdropActions:
    def _bd_init(self):
        if not hasattr(self, "backdrops"): self.backdrops = []; self.net_view.backdrops = self.backdrops
        self._cal = None

    # ---- simpan / pulihkan
    def bd_path(self): return os.path.splitext(self.inp_path)[0] + ".backdrops.json" if self.inp_path else ""

    def bd_save(self):
        p = self.bd_path()
        if p and self.backdrops:
            try: B.save_list(p, self.backdrops)
            except Exception as e: self.statusBar().showMessage(f"Could not save backdrops: {e}")
        elif p and os.path.exists(p) and not self.backdrops:
            try: os.remove(p)
            except OSError: pass

    def bd_restore(self):
        self._bd_init(); self.backdrops.clear(); p = self.bd_path()
        if p and os.path.exists(p):
            items, errs = B.load_list(p); self.backdrops.extend(items)
            if errs: self.statusBar().showMessage("Backdrop not loaded: " + "; ".join(errs))
        self.net_view.backdrops = self.backdrops; self.bd_changed(save=False)

    def bd_changed(self, save=True):
        v = self.net_view
        v.backdrop = [pl for bd in self.backdrops if bd.visible and bd.kind == "dxf" for pl in bd.polylines_world()]
        v._rebuild_snap(); v.update()
        if save: self.bd_save()
        if hasattr(self, "view3d"): self.view3d.mark_dirty()

    def bd_zoom(self, bd):
        e = bd.extent()
        if e: self.tabs.setCurrentWidget(self.net_panel); self.net_view.fit_rect(*e)

    def _model_extent(self):
        pts = self.net_view._all_pts()
        if not pts: return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]; return min(xs), min(ys), max(xs), max(ys)

    # ---- tambah
    def backdrop_load(self, path=None):
        self._bd_init()
        path = path or QFileDialog.getOpenFileName(self, "Add backdrop", self.inp_path and os.path.dirname(self.inp_path) or "", FILTER)[0]
        if not path: return
        try: kind = B.kind_of(path)
        except B.BackdropError as e: QMessageBox.warning(self, "Backdrop", str(e)); return
        opts = dict(page=0, dpi=150.0, plot_scale=0.0, unit_mode="auto")
        if kind != "image" or True:
            d = LoadDialog(self, path)
            if d.exec() != QDialog.Accepted: return
            opts = d.values()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            bd = B.load_file(path, **opts)
        except Exception as e:
            QApplication.restoreOverrideCursor(); QMessageBox.critical(self, "Backdrop", f"{type(e).__name__}: {e}"); return
        QApplication.restoreOverrideCursor()
        ext = self._model_extent()
        if bd.kind != "dxf" and not bd.georef:
            if bd.plot_scale > 0 and ext:       # PDF dengan skala plot diketahui: taruh di tengah model (belum terkalibrasi)
                cx, cy = (ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2; w, h = bd.img_size; m = abs(bd.a)
                bd.set_transform(*B.place_raster(w, h, cx - w * m / 2, cy - h * m / 2, m), False)
            elif ext: B.fit_to_extent(bd, ext)
        self.backdrops.append(bd); self.bd_changed()
        if bd.kind == "dxf" or not ext: self.tabs.setCurrentWidget(self.net_panel); self.net_view.fit_rect(*(bd.extent() or (0, 0, 100, 100)))
        else: self.tabs.setCurrentWidget(self.net_panel); self.net_view.update()
        msg = f"Backdrop '{bd.name}' added — {bd.note}"
        self.statusBar().showMessage(msg)
        if bd.kind != "dxf" and not bd.georef:
            if QMessageBox.question(self, "Calibrate backdrop", f"'{bd.name}' is not georeferenced yet, so its position and scale are only a guess.\n\n"
                                    "Calibrate now? You click two points on the picture whose real coordinates you know (e.g. two nodes or grid crossings).",
                                    QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                self.backdrop_calibrate(bd)

    def backdrop_unload(self):
        self._bd_init(); self.backdrops.clear(); self.bd_changed()

    def backdrop_manager(self):
        self._bd_init(); d = ManagerDialog(self); d.exec(); self.bd_changed()

    def _pick_backdrop(self, only_raster=False):
        self._bd_init(); L = [b for b in self.backdrops if not (only_raster and b.kind == "dxf")]
        if not L: QMessageBox.information(self, "Backdrop", "No backdrop loaded. Use Backdrop ▸ Add backdrop…"); return None
        if len(L) == 1: return L[0]
        from PySide6.QtWidgets import QInputDialog
        n, ok = QInputDialog.getItem(self, "Backdrop", "Which backdrop?", [b.name for b in L], 0, False)
        return next((b for b in L if b.name == n), None) if ok else None

    # ---- kalibrasi
    def backdrop_calibrate(self, bd=None):
        bd = bd or self._pick_backdrop()
        if bd is None: return
        if bd.locked: QMessageBox.information(self, "Backdrop", "This backdrop is locked."); return
        self._cal = dict(bd=bd, pts=[]); self.tabs.setCurrentWidget(self.net_panel)
        self.net_view.tool = "calib"; self.net_view.calib_pts = []; self.net_view.pending = None; self.net_view.setCursor(Qt.CrossCursor)
        self.statusBar().showMessage("Calibrate: click point A on the backdrop (snap works on DXF/nodes), then point B. Esc = cancel")
        self.net_view.update()

    def _calib_click(self, x, y):
        c = self._cal
        if not c: return
        c["pts"].append(complex(x, y)); self.net_view.calib_pts = [(p.real, p.imag) for p in c["pts"]]; self.net_view.update()
        if len(c["pts"]) == 1: self.statusBar().showMessage("Calibrate: now click point B (far from A gives better accuracy)"); return
        bd = c["bd"]; c1, c2 = c["pts"]; self._calib_end()
        d = CalibDialog(self, bd, c1, c2, {n: (v.x, v.y) for n, v in self.nodes.items()})
        if d.exec() != QDialog.Accepted: self.net_view.update(); return
        (w1, w2), dist, two = d.result_points(); p1, p2 = bd.to_pixel(c1), bd.to_pixel(c2)
        try:
            a, b = B.solve_two_point(p1, p2, w1, w2) if two else B.solve_scale_only(p1, p2, c1, bd.a, dist)
        except B.BackdropError as e: QMessageBox.warning(self, "Calibrate", str(e)); return
        old = abs(bd.a); bd.set_transform(a, b, True); self.bd_changed()
        self.statusBar().showMessage(f"Calibrated '{bd.name}': scale {old:.5g} → {abs(a):.5g} m/{'unit' if bd.kind == 'dxf' else 'px'}, rotation {bd.rotation_deg():.3f}°")
        e = bd.extent()
        if e: self.net_view.fit_rect(*e) if not self.nodes else None

    def _calib_end(self):
        self._cal = None; self.net_view.calib_pts = []; self.net_view.unsetCursor(); self.net_view.tool = "select"
        if hasattr(self, "net_panel"): self.net_panel.tool_btn["select"].setChecked(True)

    def _calib_cancel(self):
        if self._cal: self._calib_end(); self.statusBar().showMessage("Calibration cancelled"); self.net_view.update()

    def backdrop_place(self, bd=None):
        bd = bd or self._pick_backdrop()
        if bd is None: return
        if bd.locked: QMessageBox.information(self, "Backdrop", "This backdrop is locked."); return
        d = PlaceDialog(self, bd, self._model_extent())
        if d.exec() == QDialog.Accepted: d.apply(); self.bd_changed(); self.net_view.update()

    def backdrop_layers(self, bd=None):
        bd = bd or self._pick_backdrop()
        if bd is None or bd.kind != "dxf": return
        d = LayersDialog(self, bd)
        if d.exec() == QDialog.Accepted: d.apply(); self.bd_changed()
