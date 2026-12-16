"""View 3D jaringan drainase (tahap awal) — renderer perangkat lunak berbasis QPainter + numpy (tanpa OpenGL, jalan di semua PC).

Isi: saluran (penampang U / trapesium / kotak tertutup / bulat) mengikuti invert 3D, chamber junction, outfall, reservoir (dasar → TWL),
catchment, backdrop (gambar/PDF/DXF) sebagai alas, muka air animasi (sinkron dengan player), orbit/pan/zoom, skala vertikal (exaggeration),
perspektif/ortho, pilih elemen dengan klik (menyambung ke Properties).
"""
from __future__ import annotations
import math
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter, QPen, QColor, QBrush, QPolygonF, QFont, QTransform
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QCheckBox, QDoubleSpinBox, QLabel, QSizePolicy, QFrame, QComboBox

LIGHT = np.array([0.45, -0.55, 0.70]); LIGHT /= np.linalg.norm(LIGHT)


# ------------------------------------------------------------------ penampang saluran
def section_rings(c, t=0.15, n=16):
    """-> (inner, outer, closed, width_fn, h_full) ; titik (s lateral, z dari dasar dalam)."""
    h, b = max(c.depth, 0.05), max(c.width, 0.05); sh = c.shape
    if sh == "CIRCULAR":
        r = max(c.depth, 0.05) / 2
        ang = [2 * math.pi * i / n for i in range(n)]
        inner = [(r * math.cos(a), r + r * math.sin(a)) for a in ang]; outer = [((r + t) * math.cos(a), r + (r + t) * math.sin(a)) for a in ang]
        return inner, outer, True, (lambda d: math.sqrt(max(0.0, r * r - (r - min(d, 2 * r)) ** 2))), 2 * r
    if sh == "RECT_CLOSED":
        inner = [(-b / 2, 0), (-b / 2, h), (b / 2, h), (b / 2, 0)]; outer = [(-b / 2 - t, -t), (-b / 2 - t, h + t), (b / 2 + t, h + t), (b / 2 + t, -t)]
        return inner, outer, True, (lambda d: b / 2), h
    if sh == "TRAPEZOIDAL":
        try: m = float(c.side_slopes[0] or 1.0)
        except Exception: m = 1.0
        tw = t * math.sqrt(1 + m * m); top = b / 2 + m * h
        inner = [(-top, h), (-b / 2, 0), (b / 2, 0), (top, h)]; outer = [(-top - tw, h), (-b / 2 - tw, -t), (b / 2 + tw, -t), (top + tw, h)]
        return inner, outer, False, (lambda d: b / 2 + m * min(d, h)), h
    inner = [(-b / 2, h), (-b / 2, 0), (b / 2, 0), (b / 2, h)]; outer = [(-b / 2 - t, h), (-b / 2 - t, -t), (b / 2 + t, -t), (b / 2 + t, h)]
    return inner, outer, False, (lambda d: b / 2), h


def _quad(a, b, c, d): return np.array([a, b, c, d], dtype=float)


class Scene:
    """Kumpulan permukaan statis (quad) + garis + label, dibangun sekali per perubahan model."""
    def __init__(self):
        self.quads, self.cols, self.tags, self.base = [], [], [], []
        self.lines = []          # (pts(n,3), (r,g,b,a), width)
        self.labels = []         # (xyz, text)
        self.node_pts, self.link_mid = {}, {}
        self.chan = []           # info saluran untuk muka air dinamis
        self.nodes_w = []        # info node untuk muka air dinamis
        self.catch = []          # (poly3 (n,3), name)

    def add(self, q, rgba, tag=""): self.quads.append(q); self.cols.append(tuple(rgba)); self.base.append(getattr(rgba, "base", None) or tuple(rgba)); self.tags.append(tag)
    def add_poly(self, pts, rgba, tag=""):
        """poligon cembung/bintang → kipas segitiga dari centroid (quad degenerat)."""
        pts = np.asarray(pts, float); c = pts.mean(axis=0)
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]; self.add(_quad(c, a, b, b), rgba, tag)


class _C(tuple):
    """warna RGBA yang sudah di-shade (renderer software) + warna dasar asli (renderer OpenGL menghitung pencahayaan sendiri)."""
    base = None


def _shade(q, rgba, alpha=None):
    n = np.cross(q[1] - q[0], q[3] - q[0]); l = np.linalg.norm(n)
    k = 0.65 if l < 1e-12 else 0.55 + 0.45 * abs(float(n @ LIGHT) / l)
    a = rgba[3] if alpha is None else alpha
    c = _C((int(rgba[0] * k), int(rgba[1] * k), int(rgba[2] * k), a)); c.base = (rgba[0], rgba[1], rgba[2], a); return c


# ------------------------------------------------------------------ canvas
class Canvas(QWidget):
    pick = Signal(str, str)

    def __init__(self, owner):
        super().__init__(); self.o = owner; self.setMinimumSize(240, 180); self.setFocusPolicy(Qt.StrongFocus)
        self.yaw, self.pitch, self.dist = math.radians(-55), math.radians(32), 300.0; self.target = np.zeros(3)
        self._press = None; self._last = None; self._btn = None; self._moved = False

    # kamera
    def basis(self):
        ce = np.array([math.cos(self.pitch) * math.cos(self.yaw), math.cos(self.pitch) * math.sin(self.yaw), math.sin(self.pitch)])
        pos = self.target + self.dist * ce; f = -ce; r = np.cross(f, [0, 0, 1.0]); r /= max(np.linalg.norm(r), 1e-9); u = np.cross(r, f)
        return pos, r, u, f

    def project(self, V):
        pos, r, u, f = self.basis(); d = V - pos; xc, yc, zc = d @ r, d @ u, d @ f
        fl = (self.height() / 2) / math.tan(math.radians(20)); cx, cy = self.width() / 2, self.height() / 2
        if self.o.ortho: s = fl / self.dist; return cx + xc * s, cy - yc * s, zc
        k = fl / np.maximum(zc, 1e-3); return cx + xc * k, cy - yc * k, zc

    def V(self, A):       # model-relative -> ruang kamera (skala vertikal)
        A = np.asarray(A, float).copy(); A[..., 2] *= self.o.vexag; return A

    # mouse
    def mousePressEvent(self, e):
        self._press = self._last = e.position(); self._btn = e.button(); self._moved = False; self.setFocus()

    def mouseMoveEvent(self, e):
        if self._last is None: return
        d = e.position() - self._last; self._last = e.position()
        if (e.position() - self._press).manhattanLength() > 4: self._moved = True
        if self._btn == Qt.LeftButton and not (e.modifiers() & Qt.ShiftModifier):
            self.yaw -= d.x() * 0.008; self.pitch = float(np.clip(self.pitch + d.y() * 0.008, -1.5, 1.5))
        else:
            _, r, u, _f = self.basis(); k = self.dist / max(self.height(), 1) * 1.1
            self.target = self.target - r * d.x() * k + u * d.y() * k
        self.update()

    def mouseReleaseEvent(self, e):
        if self._btn == Qt.LeftButton and not self._moved: self._click(e.position())
        self._last = None

    def mouseDoubleClickEvent(self, e): self.o.fit()

    def wheelEvent(self, e):
        self.dist *= 0.85 if e.angleDelta().y() > 0 else 1 / 0.85; self.dist = float(np.clip(self.dist, 0.5, 1e6)); self.update()

    def _click(self, pos):
        sc = self.o.scene
        if sc is None: return
        best, bd = None, 16.0
        for kind, pts in (("node", sc.node_pts), ("link", sc.link_mid)):
            for n, a in pts.items():
                sx, sy, zc = self.project(self.V(a)[None, :])
                if zc[0] <= 0.05: continue
                d = math.hypot(sx[0] - pos.x(), sy[0] - pos.y())
                if d < bd: best, bd = (kind, n), d
        if best: self.pick.emit(*best)

    # ---------------------------------------------------------------- gambar
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, True); p.fillRect(self.rect(), self.o.bg)
        sc = self.o.scene
        if sc is None or not (sc.quads or sc.lines):
            p.setPen(QColor(110, 110, 110)); p.drawText(self.rect(), Qt.AlignCenter, "3D view: open a model (File → Open) — it is built from the 2D network"); return
        self._ground(p, sc)
        quads = list(sc.quads); cols = list(sc.cols)
        W = self.o.water_faces()
        Vs = np.array(quads) if quads else np.zeros((0, 4, 3))
        allV = Vs; allC = cols; nS = len(quads)
        if W[0] is not None and len(W[0]): allV = np.concatenate([Vs, W[0]]) if nS else W[0]; allC = cols + W[1]
        if len(allV):
            P = self.V(allV); sx, sy, zc = self.project(P)
            ok = (zc > 0.05).all(axis=1) & np.isfinite(sx).all(axis=1)
            order = np.argsort(-zc.mean(axis=1))
            wire = self.o.wire; edge = QPen(QColor(60, 60, 70, 140), 0.6)
            for i in order:
                if not ok[i]: continue
                c = allC[i]; poly = QPolygonF([QPointF(sx[i, k], sy[i, k]) for k in range(4)])
                if wire: p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(c[0], c[1], c[2]), 0.8))
                else:
                    p.setBrush(QColor(c[0], c[1], c[2], c[3])); p.setPen(QPen(QColor(c[0], c[1], c[2], c[3]), 0.8) if (i < nS and sc.tags[i] == "T") else (edge if c[3] > 200 or i < nS else Qt.NoPen))
                p.drawPolygon(poly)
        for pts, rgba, w in sc.lines:
            sx, sy, zc = self.project(self.V(pts))
            if (zc <= 0.05).any(): continue
            p.setPen(QPen(QColor(*rgba), w)); p.setBrush(Qt.NoBrush); p.drawPolyline(QPolygonF([QPointF(a, b) for a, b in zip(sx, sy)]))
        if self.o.labels:
            p.setFont(QFont("Sans", 8, QFont.Bold)); p.setPen(QColor(20, 40, 90))
            for xyz, txt in sc.labels:
                sx, sy, zc = self.project(self.V(np.asarray(xyz)[None, :]))
                if zc[0] > 0.05: p.drawText(QPointF(sx[0] + 5, sy[0] - 5), txt)
        self._overlay(p)

    def _ground(self, p, sc):
        o = self.o; zg = o.ground_z
        if o.show_backdrop:
            for bd in o.win.backdrops:
                if not bd.visible: continue
                try: (self._bd_raster if bd.kind != "dxf" else self._bd_dxf)(p, bd, zg)
                except Exception: pass
        # grid
        x0, y0, x1, y1 = o.extent; step = o.grid_step
        p.setPen(QPen(QColor(150, 150, 150, 90), 0.8))
        gx = np.arange(math.floor(x0 / step) * step, x1 + step, step); gy = np.arange(math.floor(y0 / step) * step, y1 + step, step)
        for x in gx:
            a = np.array([[x, gy[0], zg], [x, gy[-1], zg]]); sx, sy, zc = self.project(self.V(a))
            if (zc > 0.05).all(): p.drawLine(QPointF(sx[0], sy[0]), QPointF(sx[1], sy[1]))
        for y in gy:
            a = np.array([[gx[0], y, zg], [gx[-1], y, zg]]); sx, sy, zc = self.project(self.V(a))
            if (zc > 0.05).all(): p.drawLine(QPointF(sx[0], sy[0]), QPointF(sx[1], sy[1]))

    def _bd_raster(self, p, bd, zg):
        from .backdrops import qimages
        if bd.img is None: return
        cx, cy, _z0 = self.o.c0; full, small = qimages(bd); W, H = bd.img_size
        cs = bd.raster_corners(); P = np.array([[c.real - cx, c.imag - cy, zg - self.o.c0[2]] for c in cs])
        sx, sy, zc = self.project(self.V(P))
        if (zc <= 0.05).any(): return
        dst = QPolygonF([QPointF(a, b) for a, b in zip(sx, sy)]); t = QTransform()
        if not QTransform.quadToQuad(QPolygonF([QPointF(0, 0), QPointF(W, 0), QPointF(W, H), QPointF(0, H)]), dst, t): return
        p.save(); p.setRenderHint(QPainter.SmoothPixmapTransform, True); p.setOpacity(bd.opacity); p.setTransform(t)
        p.drawImage(QRectF(0, 0, W, H), small if small is not None and dst.boundingRect().width() < small.width() * 1.2 else full); p.restore()

    def _bd_dxf(self, p, bd, zg):
        if bd.xy is None or len(bd.xy) == 0: return
        cx, cy, z0 = self.o.c0; Wd = bd.world_xy(); bb = bd.world_bbox(); diag = np.hypot(bb[:, 2] - bb[:, 0], bb[:, 3] - bb[:, 1])
        idx = np.argsort(-diag)[:5000]; p.save(); p.setOpacity(bd.opacity)
        for i in idx.tolist():
            if bd.pl_layer[i] in bd.layers_off: continue
            seg = Wd[bd.offs[i]:bd.offs[i + 1]]
            A = np.column_stack([seg[:, 0] - cx, seg[:, 1] - cy, np.full(len(seg), zg - z0)]); sx, sy, zc = self.project(self.V(A))
            if (zc <= 0.05).any(): continue
            r, g, b = bd.pl_rgb[i]; lum = 0.3 * r + 0.59 * g + 0.11 * b
            p.setPen(QPen(QColor(90, 90, 90) if lum > 215 else QColor(r, g, b), 0.8)); p.drawPolyline(QPolygonF([QPointF(a, b_) for a, b_ in zip(sx.tolist(), sy.tolist())]))
        p.restore()

    def _overlay(self, p):
        from . import fx3d; fx3d.paint(self, p)
        o = self.o; p.setFont(QFont("Sans", 8)); p.setPen(QColor(100, 100, 100))
        p.drawText(QPointF(8, 14), f"3D · vertical ×{o.vexag:g} · {'orthographic' if o.ortho else 'perspective'}   |   drag = orbit, Shift/right-drag = pan, wheel = zoom, click = select, double-click = fit")
        lab = o.win.net_view.anim_label if o.show_time else ""
        if lab and o.has_frame:
            p.setFont(QFont("Sans", 13, QFont.Bold)); tw = p.fontMetrics().horizontalAdvance(lab) + 20
            p.setBrush(QColor(255, 255, 255, 215)); p.setPen(QPen(QColor(30, 100, 190), 1.5)); p.drawRoundedRect(QRectF(8, 22, tw, 28), 5, 5)
            p.setPen(QColor(20, 70, 150)); p.drawText(QRectF(8, 22, tw, 28), Qt.AlignCenter, lab)
        # gizmo sumbu
        _, r, u, f = self.basis(); ox, oy = 46, self.height() - 46; p.setBrush(Qt.NoBrush)
        for v, col, nm in (([1, 0, 0], QColor(210, 50, 50), "X"), ([0, 1, 0], QColor(50, 150, 50), "Y"), ([0, 0, 1], QColor(50, 90, 210), "Z")):
            v = np.array(v, float); dx, dy = float(v @ r) * 28, -float(v @ u) * 28; p.setPen(QPen(col, 2)); p.drawLine(QPointF(ox, oy), QPointF(ox + dx, oy + dy)); p.drawText(QPointF(ox + dx * 1.25 - 3, oy + dy * 1.25 + 4), nm)


# ------------------------------------------------------------------ panel (toolbar + canvas)
class View3D(QWidget):
    show_chambers = False
    def __init__(self, win):
        super().__init__(); self.win = win; self.scene = None; self.dirty = True; self.has_frame = False
        self.vexag, self.ortho, self.wire, self.labels, self.show_water, self.show_catch, self.show_backdrop, self.show_time = 5.0, False, False, True, True, True, True, True
        self.color_cap = True; self.show_terrain = True; self.rain_on = True; self.particles_on = True
        self.bg = QColor(244, 246, 249); self.c0 = (0.0, 0.0, 0.0); self.extent = (0, 0, 100, 100); self.grid_step = 10.0; self.ground_z = 0.0; self.ground_auto = True
        self._frame = None; self._water = (None, []); self._water_dirty = True
        self.chks = {}
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        bar = QWidget(); h = QHBoxLayout(bar); h.setContentsMargins(6, 3, 6, 3); h.setSpacing(6)
        def btn(text, tip, fn):
            b = QToolButton(); b.setText(text); b.setToolTip(tip); b.clicked.connect(lambda *_: fn()); h.addWidget(b); return b
        btn("Iso", "Isometric view", lambda: self.view("iso")); btn("Top", "Plan view", lambda: self.view("top")); btn("Front", "Looking north", lambda: self.view("front"))
        btn("Side", "Looking west", lambda: self.view("side")); btn("Fit", "Zoom to extents", self.fit)
        def chk(text, attr, tip=""):
            c = QCheckBox(text); c.setChecked(getattr(self, attr)); c.setToolTip(tip); c.toggled.connect(lambda on, a=attr: self._set(a, on)); self.chks[attr] = c; h.addWidget(c); return c
        chk("Ortho", "ortho"); chk("Water", "show_water"); chk("Labels", "labels"); chk("Catchments", "show_catch"); chk("Backdrop", "show_backdrop"); chk("Wireframe", "wire"); chk("Capacity colors", "color_cap", "After a run: green < 0.8, orange 0.8-1.0 (near capacity), red >= 1.0 or flooding (Q/Qfull of the whole channel, all parallel units)")
        chk("Chambers", "show_chambers", "Junction chamber boxes (flooded nodes are always marked red)")
        chk("Terrain", "show_terrain", "Ground surface from the DEM (Ground from DEM) or from the node ground elevations, coloured by elevation with hillshade")
        chk("Rain", "rain_on", "Rain animation that follows the rain gage time series while the simulation plays"); chk("Flow particles", "particles_on", "Moving particles in the channels (speed and direction from the simulation)")
        h.addWidget(QLabel("Vertical ×")); self.sp = QDoubleSpinBox(); self.sp.setRange(1, 100); self.sp.setValue(self.vexag); self.sp.setSingleStep(1); self.sp.setToolTip("Vertical exaggeration — elevations are small compared to plan dimensions")
        self.sp.valueChanged.connect(lambda x: self._set("vexag", x)); h.addWidget(self.sp)
        h.addWidget(QLabel("Ground z")); self.gz = QDoubleSpinBox(); self.gz.setRange(-1e4, 1e5); self.gz.setDecimals(2); self.gz.setToolTip("Elevation of the ground plane / backdrop (auto = highest rim)")
        self.gz.valueChanged.connect(self._ground_changed); h.addWidget(self.gz); h.addStretch()
        from .views import _hscroll
        v.addWidget(_hscroll(bar))
        self.gl_shadow, self.gl_edges = True, True; self.vl = v; self.use_gl = False
        try:
            from .view3d_gl import gl_available
            self.use_gl = bool(gl_available()) and not __import__("os").environ.get("SWMMSTUDIO_SOFT3D")
        except Exception: self.use_gl = False
        self.canvas = self._make_canvas(self.use_gl); v.addWidget(self.canvas, 1)
        self.cb_render = QComboBox(); self.cb_render.addItems(["Realistic (OpenGL)", "Fast (software)"]); self.cb_render.setCurrentIndex(0 if self.use_gl else 1); self.cb_render.setEnabled(self.use_gl or True)
        self.cb_render.currentIndexChanged.connect(lambda i: self.set_renderer(i == 0)); h.insertWidget(0, self.cb_render)
        chk("Shadows", "gl_shadow", "Sun shadows (OpenGL renderer)"); chk("Edges", "gl_edges", "Feature edges (OpenGL renderer)")

    # ---- renderer
    def _make_canvas(self, gl):
        if gl:
            from .view3d_gl import GLCanvas
            c = GLCanvas(self); c.failed.connect(self._gl_failed)
        else: c = Canvas(self)
        c.pick.connect(self._picked); return c

    def set_renderer(self, gl):
        if gl and not self.use_gl:
            try:
                from .view3d_gl import gl_available
                if not gl_available(): self.win.statusBar().showMessage("OpenGL is not available on this computer: using the software renderer"); self.cb_render.blockSignals(True); self.cb_render.setCurrentIndex(1); self.cb_render.blockSignals(False); return
            except Exception: return
        if gl == self.use_gl: return
        old = self.canvas; cam = (old.yaw, old.pitch, old.dist, old.target.copy()); self.use_gl = gl; self.canvas = self._make_canvas(gl)
        self.canvas.yaw, self.canvas.pitch, self.canvas.dist, self.canvas.target = cam
        self.vl.replaceWidget(old, self.canvas); old.setParent(None); old.deleteLater(); self.canvas.show(); self.canvas.update()

    def _gl_failed(self, msg):
        self.win.statusBar().showMessage(f"OpenGL renderer failed ({msg}); switched to the software renderer")
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: (self.cb_render.blockSignals(True), self.cb_render.setCurrentIndex(1), self.cb_render.blockSignals(False), self.set_renderer(False)))

    # ---- API
    def _set(self, attr, val):
        setattr(self, attr, val)
        if attr == "vexag": self._water_dirty = True
        if attr in ("show_water",): self._water_dirty = True
        if attr in ("show_catch", "show_terrain", "show_chambers"): self.dirty = True; self.ensure()
        self.canvas.update()

    def _ground_changed(self, val):
        if getattr(self, "_gz_setting", False): return
        self.ground_auto = False; self.ground_z = float(val) - self.c0[2]; self.dirty = True; self.ensure()

    def chk_toggle(self, attr, on):
        c = self.chks.get(attr)
        if c is not None and c.isChecked() != on: c.setChecked(on)      # memicu _set
        else: self._set(attr, on)

    def mark_dirty(self):
        self.dirty = True
        if self.isVisible(): self.ensure()

    def showEvent(self, e):
        super().showEvent(e)
        if self.dirty: self.ensure(first=True)

    def _picked(self, kind, name):
        (self.win.select_node if kind == "node" else self.win.select_link)(name); self.win.tabs.setCurrentWidget(self); self.canvas.update()

    def view(self, kind):
        c = self.canvas
        c.yaw, c.pitch = {"iso": (math.radians(-55), math.radians(32)), "top": (math.radians(-90), math.radians(89.5)), "front": (math.radians(-90), math.radians(8)), "side": (math.radians(180), math.radians(8))}[kind]
        c.update()

    def fit(self):
        x0, y0, x1, y1 = self.extent; c = self.canvas; zs = self._zrange
        c.target = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (zs[0] + zs[1]) / 2 * self.vexag]); c.dist = max(math.hypot(x1 - x0, y1 - y0), 10.0) * 1.15; c.update()

    def set_frame(self, pos):
        self.has_frame = pos is not None; self._frame = pos; self._water_dirty = True
        if self.isVisible(): self.canvas.update()

    # ---- bangun scene dari model
    def ensure(self, first=False):
        if not self.dirty: return
        self.dirty = False; self.scene = None
        try: self.scene = self._build()
        except Exception as ex:
            import traceback; traceback.print_exc(); self.scene = None; self.win.statusBar().showMessage(f"3D build failed: {ex}")
        self._water_dirty = True
        if first or getattr(self, "_fit_pending", True): self.fit(); self._fit_pending = False
        self.canvas.update()

    def _build(self) -> Scene | None:
        w = self.win; inp = w.inp
        if inp is None or not w.nodes: return None
        nodes, conds = w.nodes, w.conduits; sc = Scene()
        xs = [n.x for n in nodes.values()]; ys = [n.y for n in nodes.values()]
        for poly in w.net_view.polys.values(): xs += [p[0] for p in poly]; ys += [p[1] for p in poly]
        for poly in w.net_view.rpolys.values(): xs += [p[0] for p in poly]; ys += [p[1] for p in poly]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2; z0 = min(n.invert for n in nodes.values()) - 0.5
        self.c0 = (cx, cy, z0); self.extent = (min(xs) - cx, min(ys) - cy, max(xs) - cx, max(ys) - cy)
        diag = math.hypot(self.extent[2] - self.extent[0], self.extent[3] - self.extent[1]) or 100.0
        self.grid_step = 10 ** math.floor(math.log10(max(diag / 8, 1.0))); nsz = max(1.5, 0.012 * diag)
        zmax = max(n.invert + n.max_depth for n in nodes.values()) - z0
        if self.ground_auto: self.ground_z = zmax
        self._gz_setting = True; self.gz.setValue(self.ground_z + z0); self._gz_setting = False
        zg = self.ground_z
        offs_elev = str(inp.option("LINK_OFFSETS", "DEPTH")).upper() == "ELEVATION"
        CONC = (176, 180, 186, 255); CONC_IN = (150, 156, 164, 255); TOP = (205, 208, 212, 255); CH = (190, 195, 200, 140)
        detail = 8 if len(conds) > 400 else 16
        cap_cls, flooded = {}, set()
        if self.color_cap and w.result is not None:       # warna menurut hasil run: Q/Qfull (OK / near / over / banjir)
            try:
                from ..core import problems as PR
                npb, lpb = PR.analyze(inp, w.result, nodes, conds); flooded = {p.name for p in npb}; cap_cls = {p.name: p.cls for p in lpb}
            except Exception as ex: print("capacity colors skipped:", ex)
        CAP = {0: ((95, 170, 105, 255), (70, 140, 82, 255)), 1: ((240, 170, 50, 255), (205, 135, 30, 255)), 2: ((215, 60, 55, 255), (180, 40, 40, 255)), 3: ((215, 60, 55, 255), (180, 40, 40, 255))}
        for name, c in conds.items():
            up, dn = nodes.get(c.from_node), nodes.get(c.to_node)
            if up is None or dn is None: continue
            pts = w.net_view.links.get(name) or [(up.x, up.y), (dn.x, dn.y)]
            zs_ = (c.in_offset if offs_elev else up.invert + c.in_offset), (c.out_offset if offs_elev else dn.invert + c.out_offset)
            P = np.array([[x - cx, y - cy] for x, y in pts]); seg = np.hypot(*np.diff(P, axis=0).T); L = max(seg.sum(), 1e-9); cum = np.concatenate([[0], np.cumsum(seg)]) / L
            Z = zs_[0] + (zs_[1] - zs_[0]) * cum - z0; P3 = np.column_stack([P, Z])
            inner, outer, closed, wfn, hfull = section_rings(c, n=detail)
            sc.chan.append(dict(name=name, P3=P3, cum=cum, up=c.from_node, dn=c.to_node, wfn=wfn, hfull=hfull, shape=c.shape, inner=inner, outer=outer, closed=closed))
            sc.link_mid[name] = P3[len(P3) // 2] + np.array([0, 0, c.depth / 2])
            for i in range(len(P3) - 1):
                a, b = P3[i], P3[i + 1]; d = b[:2] - a[:2]; dl = np.hypot(*d)
                if dl < 1e-9: continue
                lat = np.array([-d[1] / dl, d[0] / dl, 0.0]); up_v = np.array([0, 0, 1.0])
                ring = lambda R, e, A=a, B=b: (A + R[e][0] * lat + R[e][1] * up_v, B + R[e][0] * lat + R[e][1] * up_v)
                CC = CAP.get(cap_cls.get(name), None)
                for R, col in ((inner, CC[1] if CC else CONC_IN), (outer, CC[0] if CC else CONC)):
                    ne = len(R) if closed else len(R) - 1
                    for e in range(ne):
                        e2 = (e + 1) % len(R); a0, b0 = ring(R, e); a1, b1 = ring(R, e2)
                        q = _quad(a0, a1, b1, b0); sc.add(q, _shade(q, col), name)
                if not closed:       # tutup bibir atas dinding
                    for side in (0, -1):
                        ia, ib = (inner[side], outer[side]); q = _quad(a + ia[0] * lat + ia[1] * up_v, a + ib[0] * lat + ib[1] * up_v, b + ib[0] * lat + ib[1] * up_v, b + ia[0] * lat + ia[1] * up_v); sc.add(q, _shade(q, TOP), name)
            if self.show_labels_default(len(conds)): sc.labels.append((P3[len(P3) // 2] + np.array([0, 0, c.depth + 0.3]), name))
        # ---- node
        w_of = {n: 0.0 for n in nodes}
        for c in conds.values():
            for nn in (c.from_node, c.to_node):
                if nn in w_of: w_of[nn] = max(w_of[nn], c.width if c.shape != "CIRCULAR" else c.depth)
        SH = 0.5
        for name, n in nodes.items():
            z = n.invert - z0; sc.node_pts[name] = np.array([n.x - cx, n.y - cy, z + max(n.max_depth, 0.5) / 2])
            if n.kind == "JUNCTION":
                hw = max(nsz, w_of[name] + 0.5) / 2; x, y = n.x - cx, n.y - cy; ztop = z + max(n.max_depth, 0.3)
                corners = [(x - hw, y - hw), (x + hw, y - hw), (x + hw, y + hw), (x - hw, y + hw)]
                if self.show_chambers or name in flooded:        # kotak chamber default mati (mengganggu); node banjir tetap ditandai merah
                    for i in range(4):
                        (xa, ya), (xb, yb) = corners[i], corners[(i + 1) % 4]; q = _quad((xa, ya, z - 0.15), (xb, yb, z - 0.15), (xb, yb, ztop), (xa, ya, ztop))
                        sc.add(q, _shade(q, (225, 60, 55, 255) if name in flooded else (165, 170, 178, 255), 120), name)
                    sc.lines.append((np.array([[*cn, ztop] for cn in corners + [corners[0]]]), (70, 75, 85, 255), 1.4))
                sc.nodes_w.append(dict(name=name, kind="J", x=x, y=y, z=z, hw=hw, ztop=ztop)); sc.flooded = flooded
                if self.labels_for(len(nodes)): sc.labels.append((np.array([x, y, ztop + 0.3]), name))
            elif n.kind == "OUTFALL":
                hw = nsz * 0.7; x, y = n.x - cx, n.y - cy; ztop = z + 0.8
                corners = [(x - hw, y - hw), (x + hw, y - hw), (x + hw, y + hw), (x - hw, y + hw)]
                for i in range(4):
                    (xa, ya), (xb, yb) = corners[i], corners[(i + 1) % 4]; q = _quad((xa, ya, z - 0.3), (xb, yb, z - 0.3), (xb, yb, ztop), (xa, ya, ztop)); sc.add(q, _shade(q, (205, 70, 60, 255)), name)
                q = _quad(*[(*cn, ztop) for cn in corners]); sc.add(q, _shade(q, (220, 90, 80, 255)), name); sc.labels.append((np.array([x, y, ztop + 0.3]), name))
                sc.nodes_w.append(dict(name=name, kind="O", x=x, y=y, z=z))
            else:
                poly = w.net_view.rpolys.get(name)
                if poly: P2 = [(px - cx, py - cy) for px, py in poly]
                else:
                    si = __import__("swmmstudio.core.edit", fromlist=["x"]).storage_info(inp, name); a_ = (si or {}).get("area") or 400.0; hh = math.sqrt(a_) / 2
                    P2 = [(n.x - cx - hh, n.y - cy - hh), (n.x - cx + hh, n.y - cy - hh), (n.x - cx + hh, n.y - cy + hh), (n.x - cx - hh, n.y - cy + hh)]
                ztop = z + n.max_depth; floor = [(*p_, z) for p_ in P2]
                sc.add_poly(floor, (140, 150, 160, 255), name)
                for i in range(len(P2)):
                    (xa, ya), (xb, yb) = P2[i], P2[(i + 1) % len(P2)]; q = _quad((xa, ya, z), (xb, yb, z), (xb, yb, ztop), (xa, ya, ztop)); sc.add(q, _shade(q, (150, 160, 172, 255), 150), name)
                sc.lines.append((np.array([[*p_, ztop] for p_ in P2 + [P2[0]]]), (200, 40, 40, 255), 2.0))     # TWL rencana
                sc.labels.append((np.array([n.x - cx, n.y - cy, ztop + 0.4]), f"{name}  bed {n.invert:.2f} / TWL {n.invert + n.max_depth:.2f}"))
                sc.nodes_w.append(dict(name=name, kind="S", poly=P2, z=z, ztop=ztop))
        try: self._components_3d(sc, cx, cy, z0)
        except Exception as ex: print('components 3D skipped:', ex)
        # ---- catchment (datar di elevasi tanah)
        if self.show_catch:
            for name, poly in w.net_view.polys.items():
                P3 = np.array([[x - cx, y - cy, zg] for x, y in poly])
                if len(P3) >= 3: sc.add_poly(P3, (110, 185, 110, 90), "C:" + name); sc.lines.append((np.vstack([P3, P3[:1]]), (60, 140, 60, 200), 1.0))
        if self.show_terrain:
            try: self._terrain_quads(sc, cx, cy, z0)
            except Exception as ex: print("terrain skipped:", ex)
        self._zrange = (0.0, zmax)
        return sc

    def _terrain_quads(self, sc, cx, cy, z0, n=64):
        """Permukaan tanah: dari DEM yang dimuat (win.terrain) atau dari elevasi tanah node. Warna menurut elevasi + hillshade, semi-transparan agar saluran terlihat."""
        from ..core import dem
        w = self.win; T = getattr(w, "terrain", None) or dem.from_nodes(w.road, w.nodes)
        if T is None: return
        xa, ya, xb, yb = self.extent; X, Y, Z = T.mesh((xa + cx, ya + cy, xb + cx, yb + cy), n)
        ok = ~np.isnan(Z); lo, hi = float(np.nanmin(Z)), float(np.nanmax(Z)); span = max(hi - lo, 1e-6)
        gy, gx = np.gradient(Z, (yb - ya) / (n - 1), (xb - xa) / (n - 1)); k = 3.0                      # hillshade, cahaya dari barat laut
        nx, ny, nz = -gx * k, -gy * k, np.ones_like(Z); nl = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2); L = np.array([-0.5, 0.5, 0.7]); L /= np.linalg.norm(L)
        sh = np.clip((nx * L[0] + ny * L[1] + nz * L[2]) / nl, 0.25, 1.0)
        ramp = [(0.0, (70, 130, 95)), (0.3, (150, 190, 105)), (0.6, (220, 200, 125)), (0.85, (190, 150, 100)), (1.0, (150, 115, 95))]
        def col(t, s_):
            for (a, ca), (b, cb) in zip(ramp, ramp[1:]):
                if t <= b: f = (t - a) / (b - a); return tuple(int((ca[i] + (cb[i] - ca[i]) * f) * (0.55 + 0.45 * s_)) for i in range(3))
            return ramp[-1][1]
        for i in range(n - 1):
            for j in range(n - 1):
                if not (ok[i, j] and ok[i + 1, j] and ok[i + 1, j + 1] and ok[i, j + 1]): continue
                zz = [Z[i, j], Z[i, j + 1], Z[i + 1, j + 1], Z[i + 1, j]]; t = (sum(zz) / 4 - lo) / span; s_ = (sh[i, j] + sh[i + 1, j + 1]) / 2
                q = np.array([[X[i, j] - cx, Y[i, j] - cy, zz[0] - z0], [X[i, j + 1] - cx, Y[i, j + 1] - cy, zz[1] - z0], [X[i + 1, j + 1] - cx, Y[i + 1, j + 1] - cy, zz[2] - z0], [X[i + 1, j] - cx, Y[i + 1, j] - cy, zz[3] - z0]])
                sc.add(q, col(t, s_) + (150,), "T")

    # ---- komponen desain manual (bak, terjunan, tangga, gorong-gorong, inlet)
    @staticmethod
    def _box3d(sc, x, y, zb, zt, hx, hy, ang, col, tag, lid=None):
        ca, sa = math.cos(ang), math.sin(ang)
        R = lambda dx, dy: (x + dx * ca - dy * sa, y + dx * sa + dy * ca)
        c4 = [R(-hx, -hy), R(hx, -hy), R(hx, hy), R(-hx, hy)]
        for i in range(4):
            (xa, ya), (xb, yb) = c4[i], c4[(i + 1) % 4]; q = _quad((xa, ya, zb), (xb, yb, zb), (xb, yb, zt), (xa, ya, zt)); sc.add(q, _shade(q, col), tag)
        q = _quad(*[(*cn, zt) for cn in c4]); sc.add(q, _shade(q, lid or col), tag)
        sc.lines.append((np.array([[*cn, zt] for cn in c4 + [c4[0]]]), (50, 55, 65, 255), 1.2))

    @staticmethod
    def _at(ch, t):
        P3, cum = ch["P3"], ch["cum"]; t = float(np.clip(t, 0, 1)); i = int(np.clip(np.searchsorted(cum, t, side="right") - 1, 0, len(P3) - 2))
        f = (t - cum[i]) / max(cum[i + 1] - cum[i], 1e-9); pt = P3[i] + (P3[i + 1] - P3[i]) * f; d = P3[i + 1][:2] - P3[i][:2]
        return pt, math.atan2(d[1], d[0])

    def _components_3d(self, sc, cx, cy, z0):
        w = self.win; comps = getattr(w.road, "components", {})
        if not comps: return
        chans = {c["name"]: c for c in sc.chan}; nodes, conds = w.nodes, w.conduits
        BAK, DROP, STEP, CULV, INL = (205, 205, 210, 255), (225, 150, 70, 255), (230, 170, 60, 255), (190, 175, 150, 255), (110, 120, 135, 255)
        for c in comps.values():
            tag = c.id
            try:
                if c.kind in ("bak", "inlet"):
                    if c.host == "node":
                        n = nodes.get(c.name)
                        if n is None: continue
                        x, y, ang = n.x - cx, n.y - cy, 0.0; zb = n.invert - z0 - float(c.p("base")); zt = n.invert - z0 + max(float(c.p("depth") or 0) if c.kind == "bak" else 0.0, n.max_depth, 0.3)
                    else:
                        ch, k = chans.get(c.name), conds.get(c.name)
                        if ch is None or k is None: continue
                        pt, ang = self._at(ch, c.station / max(k.length, 1e-9)); x, y = pt[0], pt[1]; zb = pt[2] - float(c.p("base")) - float(c.p("sump")); zt = pt[2] + k.depth + 0.3
                    if c.kind == "bak":
                        hx, hy = float(c.p("L")) / 2 + float(c.p("wall")), float(c.p("W")) / 2 + float(c.p("wall"))
                        self._box3d(sc, x, y, zb, zt, hx, hy, ang, BAK, tag, lid=(150, 155, 165, 255))
                        r = min(hx, hy) * 0.5; ring = [(x + r * math.cos(a), y + r * math.sin(a), zt + 0.01) for a in np.linspace(0, 2 * math.pi, 17)[:-1]]
                        sc.add_poly(ring, (70, 75, 85, 255), tag); sc.labels.append((np.array([x, y, zt + 0.4]), c.id))
                    else:
                        hx, hy = float(c.p("L")) / 2 + float(c.p("wall")), float(c.p("W")) / 2 + float(c.p("wall")); zt2 = zt
                        self._box3d(sc, x, y, zt2 - float(c.p("depth")), zt2 + 0.05, hx, hy, ang, INL, tag, lid=(60, 65, 75, 255))
                        ca, sa = math.cos(ang), math.sin(ang)
                        for j in range(-2, 3):
                            dy = j * hy / 3; a0 = (x - hx * 0.8 * ca - dy * sa, y - hx * 0.8 * sa + dy * ca, zt2 + 0.06); b0 = (x + hx * 0.8 * ca - dy * sa, y + hx * 0.8 * sa + dy * ca, zt2 + 0.06)
                            sc.lines.append((np.array([a0, b0]), (200, 205, 215, 255), 1.0))
                        sc.labels.append((np.array([x, y, zt2 + 0.4]), c.id))
                elif c.kind in ("drop", "steps", "culvert"):
                    ch, k = chans.get(c.name), conds.get(c.name)
                    if ch is None or k is None: continue
                    B = (k.width if k.shape != "CIRCULAR" else k.depth)
                    if c.kind == "drop":
                        pt, ang = self._at(ch, 1.0); L = float(c.p("length")); ca, sa = math.cos(ang), math.sin(ang); x, y = pt[0] + ca * L / 2, pt[1] + sa * L / 2
                        self._box3d(sc, x, y, pt[2] - float(c.p("height")) - float(c.p("base")), pt[2] + k.depth + 0.1, L / 2 + float(c.p("wall")), B / 2 + float(c.p("wall")), ang, DROP, tag, lid=(160, 110, 60, 255))
                        sc.labels.append((np.array([x, y, pt[2] + k.depth + 0.5]), f"{c.id}  drop {c.p('height'):.2f} m"))
                    elif c.kind == "steps":
                        n_ = int(c.p("n")); r_ = float(c.p("riser"))
                        for i in range(1, n_):
                            pt, ang = self._at(ch, i / n_); self._box3d(sc, pt[0], pt[1], pt[2], pt[2] + r_ * 0.9, 0.05, B / 2, ang, STEP, tag)
                        pt, ang = self._at(ch, 0.5); sc.labels.append((np.array([pt[0], pt[1], pt[2] + k.depth + 0.5]), f"{c.id}  {n_} x {r_:.2f} m"))
                    else:
                        Bh = (float(c.p("dia")) if c.p("shape") == "CIRCULAR" else float(c.p("width"))) + 0.7; ht, hh = float(c.p("headwall_t")), float(c.p("headwall_h"))
                        if c.p("headwall"):
                            for t_, sgn in ((0.0, -1), (1.0, 1)):
                                pt, ang = self._at(ch, t_); ca, sa = math.cos(ang), math.sin(ang); x, y = pt[0] + sgn * ca * ht / 2, pt[1] + sgn * sa * ht / 2
                                self._box3d(sc, x, y, pt[2] - 0.2, pt[2] + hh, ht / 2, Bh / 2, ang, CULV, tag)
                        pt, ang = self._at(ch, 0.5); sc.labels.append((np.array([pt[0], pt[1], pt[2] + hh + 0.3]), f"{c.id}  culvert"))
            except Exception as ex:
                print("component 3D skipped", c.id, ex)

    def show_labels_default(self, nconds): return nconds <= 60
    def labels_for(self, nnodes): return nnodes <= 80

    # ---- muka air (dinamis)
    def water_faces(self):
        if not (self._water_dirty): return self._water
        self._water_dirty = False; sc = self.scene; w = self.win
        if sc is None or not self.show_water or self._frame is None or w.result is None: self._water = (None, []); return self._water
        s = w.anim_sample(self._frame)
        if s is None: self._water = (None, []); return self._water
        depth, head, _f, _v = s; r = w.result; idx = {n: i for i, n in enumerate(r.node_names)}; z0 = self.c0[2]
        WC = (40, 120, 225, 170); WT = (70, 150, 240, 150); quads, cols = [], []
        for ch in sc.chan:
            iu, idn = idx.get(ch["up"]), idx.get(ch["dn"])
            if iu is None or idn is None: continue
            hu, hd = head[iu] - z0, head[idn] - z0; P3, cum = ch["P3"], ch["cum"]
            for i in range(len(P3) - 1):
                a, b = P3[i], P3[i + 1]; d = b[:2] - a[:2]; dl = np.hypot(*d)
                if dl < 1e-9: continue
                d0 = float(np.clip(hu + (hd - hu) * cum[i] - a[2], 0, ch["hfull"])); d1 = float(np.clip(hu + (hd - hu) * cum[i + 1] - b[2], 0, ch["hfull"]))
                if d0 < 0.003 and d1 < 0.003: continue
                lat = np.array([-d[1] / dl, d[0] / dl, 0.0]); wfn = ch["wfn"]
                def sect(dd, O):
                    wd = [(-wfn(0.0), 0.0), (-wfn(dd / 2), dd / 2), (-wfn(dd), dd), (wfn(dd), dd), (wfn(dd / 2), dd / 2), (wfn(0.0), 0.0)]
                    return [O + s_ * lat + np.array([0, 0, zz]) for s_, zz in wd]
                A, Bq = sect(d0, a), sect(d1, b)
                for e in range(5):
                    q = _quad(A[e], A[e + 1], Bq[e + 1], Bq[e]); quads.append(q); cols.append(WT if e == 2 else WC)
        for nw in sc.nodes_w:
            i = idx.get(nw["name"])
            if i is None: continue
            dpt = float(depth[i])
            if dpt < 0.003: continue
            if nw["kind"] == "J":
                if not self.show_chambers and nw["name"] not in getattr(sc, "flooded", ()): continue        # air di dalam chamber hanya bila chamber digambar
                x, y, hw, z = nw["x"], nw["y"], nw["hw"] * 0.94, nw["z"]; zt = z + min(dpt, nw["ztop"] - z)
                c4 = [(x - hw, y - hw), (x + hw, y - hw), (x + hw, y + hw), (x - hw, y + hw)]
                for k in range(4): (xa, ya), (xb, yb) = c4[k], c4[(k + 1) % 4]; quads.append(_quad((xa, ya, z), (xb, yb, z), (xb, yb, zt), (xa, ya, zt))); cols.append(WC)
                quads.append(_quad(*[(*cn, zt) for cn in c4])); cols.append(WT)
            elif nw["kind"] == "S":
                P2, z = nw["poly"], nw["z"]; zt = z + min(dpt, nw["ztop"] - z); P = np.array([[*p_, zt] for p_ in P2]); c = P.mean(axis=0)
                for k in range(len(P2)):
                    (xa, ya), (xb, yb) = P2[k], P2[(k + 1) % len(P2)]; quads.append(_quad((xa, ya, z), (xb, yb, z), (xb, yb, zt), (xa, ya, zt))); cols.append(WC)
                    quads.append(_quad(c, P[k], P[(k + 1) % len(P2)], P[(k + 1) % len(P2)])); cols.append(WT)
        self._water = (np.array(quads) if quads else None, cols); return self._water

    @property
    def _zrange(self): return getattr(self, "_zr", (0.0, 1.0))
    @_zrange.setter
    def _zrange(self, v): self._zr = v
