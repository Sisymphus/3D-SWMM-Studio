"""Animasi hasil simulasi: player (play/pause/step/loop/speed/scrubber), warna node & saluran per waktu, panah aliran bergerak,
muka air reservoir, grafik time-series dengan kursor waktu, ekspor GIF/MP4/PNG.  Juga menggerakkan View 3D."""
from __future__ import annotations
import time
import numpy as np
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QPolygonF
from PySide6.QtWidgets import (QWidget, QDockWidget, QVBoxLayout, QHBoxLayout, QToolButton, QSlider, QLabel, QComboBox, QCheckBox, QPushButton,
                               QDialog, QFormLayout, QSpinBox, QRadioButton, QFileDialog, QProgressDialog, QMessageBox, QApplication, QButtonGroup)
from .swmm_dialogs import _ok

NODE_MODES = ["Peak (static)", "Depth ratio", "Depth (m)", "Head (m)"]
LINK_MODES = ["Peak (static)", "Q / Qfull", "Flow (m³/s)", "Velocity (m/s)"]
SPEEDS = [("0.25×", 1.0), ("0.5×", 2.0), ("1×", 4.0), ("2×", 8.0), ("4×", 16.0), ("8×", 32.0)]   # frame hasil per detik


def _ffmpeg_exe():
    """ffmpeg milik pengguna (PATH) atau paket opsional imageio-ffmpeg; None bila tidak ada (GIF tetap tersedia)."""
    import shutil
    exe = shutil.which("ffmpeg")
    if exe: return exe
    try:
        import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception: return None


def fmt_time(days: float) -> str:
    s = max(0, int(round(days * 86400))); return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


# ------------------------------------------------------------------ grafik mini dengan kursor waktu
class MiniPlot(QWidget):
    scrub = Signal(float)           # posisi frame (float)

    def __init__(self):
        super().__init__(); self.setMinimumHeight(70); self.setMouseTracking(False)
        self.x = np.zeros(0); self.y = np.zeros(0); self.title = ""; self.unit = ""; self.cursor = 0.0; self.n = 0

    def set_series(self, x, y, title, unit): self.x, self.y, self.title, self.unit = np.asarray(x, float), np.asarray(y, float), title, unit; self.n = len(self.x); self.update()
    def set_cursor(self, pos): self.cursor = pos; self.update()

    def _frame_at(self, px):
        L, R = 44, self.width() - 8
        if self.n < 2: return 0.0
        return float(np.clip((px - L) / max(R - L, 1), 0, 1) * (self.n - 1))

    def mousePressEvent(self, e): self.scrub.emit(self._frame_at(e.position().x()))
    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton: self.scrub.emit(self._frame_at(e.position().x()))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor(255, 255, 255))
        L, T, R, Bt = 44, 14, self.width() - 8, self.height() - 16
        p.setFont(QFont("Sans", 8)); p.setPen(QColor(90, 90, 90))
        if self.n < 2:
            p.drawText(self.rect(), Qt.AlignCenter, "Select a node or channel on the map to plot its time series here"); return
        ymin, ymax = float(min(0, self.y.min())), float(self.y.max()); ymax = ymax if ymax > ymin else ymin + 1
        X = lambda i: L + (R - L) * i / (self.n - 1); Y = lambda v: Bt - (Bt - T) * (v - ymin) / (ymax - ymin)
        p.setPen(QPen(QColor(220, 220, 220), 1)); p.drawRect(QRectF(L, T, R - L, Bt - T))
        p.setPen(QColor(90, 90, 90)); p.drawText(QPointF(4, T + 8), f"{ymax:.3g}"); p.drawText(QPointF(4, Bt), f"{ymin:.3g}"); p.drawText(QPointF(L + 4, 10), f"{self.title}  [{self.unit}]")
        p.drawText(QPointF(L, self.height() - 3), f"{self.x[0]:.1f} h"); p.drawText(QPointF(R - 40, self.height() - 3), f"{self.x[-1]:.1f} h")
        poly = QPolygonF([QPointF(X(i), Y(v)) for i, v in enumerate(self.y)])
        p.setPen(QPen(QColor(30, 100, 190), 1.8)); p.drawPolyline(poly)
        cx = X(min(max(self.cursor, 0), self.n - 1)); p.setPen(QPen(QColor(220, 60, 20), 1.5)); p.drawLine(QPointF(cx, T), QPointF(cx, Bt))
        i0 = int(min(max(self.cursor, 0), self.n - 1)); i1 = min(i0 + 1, self.n - 1); f = self.cursor - i0
        v = self.y[i0] * (1 - f) + self.y[i1] * f; p.setBrush(QColor(220, 60, 20)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(cx, Y(v)), 3.5, 3.5)
        p.setPen(QColor(180, 50, 10)); p.drawText(QPointF(min(cx + 6, R - 60), T + 22), f"{v:.3g}")


# ------------------------------------------------------------------ panel animasi
class AnimPanel(QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; v = QVBoxLayout(self); v.setContentsMargins(6, 4, 6, 4); v.setSpacing(3)
        row = QHBoxLayout(); row.setSpacing(2)
        def tb(text, tip, fn):
            b = QToolButton(); b.setText(text); b.setToolTip(tip); b.clicked.connect(lambda *_: fn()); b.setMinimumWidth(30); row.addWidget(b); return b
        tb("⏮", "To start", lambda: win.anim_goto(0)); tb("◀", "Step back", lambda: win.anim_step(-1))
        self.bplay = tb("▶", "Play / pause (F6)", win.anim_toggle); tb("▶|", "Step forward", lambda: win.anim_step(1)); tb("⏭", "To end", lambda: win.anim_goto(1e9))
        self.sl = QSlider(Qt.Horizontal); self.sl.setRange(0, 0); self.sl.valueChanged.connect(lambda i: win.anim_goto(float(i), from_slider=True)); row.addWidget(self.sl, 1)
        self.lbl = QLabel("no results"); self.lbl.setMinimumWidth(190); self.lbl.setStyleSheet("font-weight:bold;"); row.addWidget(self.lbl)
        self.speed = QComboBox(); [self.speed.addItem(t, f) for t, f in SPEEDS]; self.speed.setCurrentIndex(2); self.speed.setToolTip("Playback speed"); row.addWidget(self.speed)
        self.loop = QCheckBox("Loop"); row.addWidget(self.loop); self.smooth = QCheckBox("Smooth"); self.smooth.setChecked(True); self.smooth.setToolTip("Interpolate between stored frames"); row.addWidget(self.smooth)
        v.addLayout(row)
        row2 = QHBoxLayout(); row2.setSpacing(6)
        row2.addWidget(QLabel("Nodes:")); self.cn = QComboBox(); self.cn.addItems(NODE_MODES); self.cn.setCurrentIndex(1); row2.addWidget(self.cn)
        row2.addWidget(QLabel("Channels:")); self.cl = QComboBox(); self.cl.addItems(LINK_MODES); self.cl.setCurrentIndex(1); row2.addWidget(self.cl)
        self.arrows = QCheckBox("Flow motion"); self.arrows.setChecked(True); row2.addWidget(self.arrows)
        self.thick = QCheckBox("Width ∝ flow"); self.thick.setChecked(True); row2.addWidget(self.thick)
        row2.addStretch(); be = QPushButton("Export animation…"); be.clicked.connect(win.anim_export); row2.addWidget(be)
        bi = QPushButton("Save frame…"); bi.clicked.connect(win.anim_save_frame); row2.addWidget(bi); v.addLayout(row2)
        self.plot = MiniPlot(); self.plot.scrub.connect(lambda pos: win.anim_goto(pos)); v.addWidget(self.plot, 1)
        for w_ in (self.cn, self.cl): w_.currentIndexChanged.connect(lambda *_: win.anim_apply(force=True))
        for w_ in (self.arrows, self.thick): w_.toggled.connect(lambda *_: win.anim_apply(force=True))


class ExportAnimDialog(QDialog):
    def __init__(self, win, nframes):
        super().__init__(win); self.setWindowTitle("Export animation"); f = QFormLayout(self)
        self.src = QComboBox(); self.src.addItems(["2D map", "3D view"]); f.addRow("Source", self.src)
        self.a, self.b = QSpinBox(), QSpinBox(); self.a.setRange(1, nframes); self.b.setRange(1, nframes); self.a.setValue(1); self.b.setValue(nframes)
        f.addRow("From frame", self.a); f.addRow("To frame", self.b)
        self.sub = QSpinBox(); self.sub.setRange(1, 8); self.sub.setValue(2); f.addRow("Sub-steps per frame (smoothness)", self.sub)
        self.fps = QSpinBox(); self.fps.setRange(1, 60); self.fps.setValue(15); f.addRow("Frames per second", self.fps)
        self.w = QSpinBox(); self.w.setRange(320, 3840); self.w.setValue(1000); self.w.setSingleStep(100); f.addRow("Width (px)", self.w)
        ok = _ffmpeg_exe() is not None
        self.fmt = QComboBox(); self.fmt.addItem("GIF"); (self.fmt.addItem("MP4") if ok else None); f.addRow("Format", self.fmt)
        _ok(self, f)


# ------------------------------------------------------------------ mixin MainWindow
class AnimActions:
    def anim_setup(self):
        self.anim_pos, self.anim_playing, self._anim_t = 0.0, False, 0.0
        self._an = None; self.anim_panel = AnimPanel(self)
        self.dock_anim = QDockWidget("Animation", self); self.dock_anim.setObjectName("dockAnim"); self.dock_anim.setWidget(self.anim_panel)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_anim); self.dock_anim.setMinimumHeight(150); self.dock_anim.hide()
        self._anim_timer = QTimer(self); self._anim_timer.setInterval(33); self._anim_timer.timeout.connect(self._anim_tick)
        self.net_view.flow_on = False

    # ---- data
    def _anim_arrays(self):
        r = self.result
        if r is None or not r.times: return None
        if self._an is None or self._an["id"] != id(r):
            self._an = dict(id=id(r), depth=np.asarray(r.node_depth, float), head=np.asarray(r.node_head, float), flow=np.asarray(r.link_flow, float),
                            vel=np.asarray(r.link_velocity, float), t=(np.asarray(r.times) - r.times[0]) * 24.0, qmax=max(max(r.link_flow_max or [1e-9]), 1e-9),
                            vmax=max(max(r.link_vel_max or [1e-9]), 1e-9), full=np.asarray(r.link_fullflow, float))
        return self._an

    def anim_sample(self, pos=None):
        """Nilai terinterpolasi pada posisi frame: (depth[N], head[N], flow[L], vel[L]) atau None."""
        A = self._anim_arrays()
        if A is None: return None
        pos = self.anim_pos if pos is None else pos; n = len(A["t"]); pos = min(max(pos, 0.0), n - 1)
        if not self.anim_panel.smooth.isChecked(): pos = float(round(pos))
        i0 = int(pos); i1 = min(i0 + 1, n - 1); f = pos - i0
        g = lambda M: M[i0] * (1 - f) + M[i1] * f
        return g(A["depth"]), g(A["head"]), g(A["flow"]), g(A["vel"])

    # ---- siklus hidup
    def anim_reset(self):
        """Dipanggil setelah simulasi baru / model berubah."""
        self.anim_t_h = None
        if not hasattr(self, "anim_panel"): return
        self._an = None; r = self.result; self._anim_timer.stop(); self.anim_playing = False; self.anim_panel.bplay.setText("▶")
        n = len(r.times) if r is not None else 0
        self.anim_panel.sl.blockSignals(True); self.anim_panel.sl.setRange(0, max(0, n - 1)); self.anim_panel.sl.setValue(0); self.anim_panel.sl.blockSignals(False)
        self.anim_pos = 0.0; v = self.net_view
        if n == 0:
            v.flow_on = False; v.link_wscale, v.node_fill, v.link_flow_dir = {}, {}, {}; v.anim_label = ""; self.anim_panel.lbl.setText("no results"); self.anim_panel.plot.set_series([], [], "", "")
            if hasattr(self, "view3d"): self.view3d.set_frame(None)
            return
        self._anim_series(); self.anim_apply(force=True)

    def anim_show(self):
        self.dock_anim.show()

    def _anim_activate(self):
        """Dari tampilan puncak (statis) -> mulai mewarnai per waktu."""
        P = self.anim_panel
        if P.cn.currentIndex() == 0 and P.cl.currentIndex() == 0:
            P.cn.blockSignals(True); P.cl.blockSignals(True); P.cn.setCurrentIndex(1); P.cl.setCurrentIndex(1); P.cn.blockSignals(False); P.cl.blockSignals(False)

    def anim_toggle(self):
        if self._anim_arrays() is None: self.statusBar().showMessage("Run a simulation first"); return
        self.dock_anim.show(); self._anim_activate()
        self.anim_playing = not self.anim_playing; self.anim_panel.bplay.setText("⏸" if self.anim_playing else "▶")
        if self.anim_playing:
            n = len(self._an["t"])
            if self.anim_pos >= n - 1 - 1e-9: self.anim_pos = 0.0
            self._anim_t = time.perf_counter(); self._anim_timer.start()
        else: self._anim_timer.stop()

    def _anim_tick(self):
        now = time.perf_counter(); dt = now - self._anim_t; self._anim_t = now
        A = self._anim_arrays()
        if A is None: self._anim_timer.stop(); return
        n = len(A["t"]); self.net_view.flow_phase = (self.net_view.flow_phase + dt * 6.0) % 1000.0
        self.anim_pos += dt * self.anim_panel.speed.currentData()
        if self.anim_pos >= n - 1:
            if self.anim_panel.loop.isChecked(): self.anim_pos = 0.0
            else: self.anim_pos = float(n - 1); self.anim_playing = False; self.anim_panel.bplay.setText("▶"); self._anim_timer.stop()
        self.anim_apply()

    def anim_step(self, d):
        A = self._anim_arrays()
        if A is None: return
        self._anim_activate(); self.anim_pos = float(min(max(round(self.anim_pos) + d, 0), len(A["t"]) - 1)); self.anim_apply(force=True)

    def anim_goto(self, pos, from_slider=False):
        A = self._anim_arrays()
        if A is None: return
        self._anim_activate(); self.anim_pos = float(min(max(pos, 0.0), len(A["t"]) - 1)); self.anim_apply(force=True, from_slider=from_slider)

    # ---- terapkan ke peta
    def anim_apply(self, force=False, from_slider=False):
        A = self._anim_arrays(); P = self.anim_panel; v = self.net_view
        if A is None: return
        n = len(A["t"]); pos = min(max(self.anim_pos, 0.0), n - 1)
        if not from_slider:
            P.sl.blockSignals(True); P.sl.setValue(int(round(pos))); P.sl.blockSignals(False)
        i = int(pos); t_h = A["t"][i] + (A["t"][min(i + 1, n - 1)] - A["t"][i]) * (pos - i); self.anim_t_h = float(t_h)
        P.lbl.setText(f"T+ {fmt_time(t_h / 24.0)}   frame {pos + 1:.1f}/{n}"); P.plot.set_cursor(pos)
        s = self.anim_sample(pos); depth, head, flow, vel = s; r = self.result
        nm, lm = P.cn.currentIndex(), P.cl.currentIndex()
        v.anim_label = f"T+ {fmt_time(t_h / 24.0)}"
        v.flow_on = bool(P.arrows.isChecked()) and not (nm == 0 and lm == 0)
        nodes = self.nodes
        # ---- node
        v.node_fill = {}
        for k, nme in enumerate(r.node_names):
            nd = nodes.get(nme)
            if nd is not None and nd.kind == "STORAGE" and nd.max_depth > 0: v.node_fill[nme] = (float(depth[k]), float(depth[k] / nd.max_depth))
        if nm == 0 and lm == 0:
            v.link_flow_dir, v.link_wscale = {}, {}
            if force: self._apply_legends()
            v.update()
            if hasattr(self, "view3d"): self.view3d.set_frame(pos)
            return
        else:
            v.node_color, v.link_color, title, hi_lo = {}, {}, [], None
            if nm == 1: v.node_color = {nme: float(min(depth[k] / nodes[nme].max_depth, 1.0)) if nme in nodes and nodes[nme].max_depth > 0 else 0.0 for k, nme in enumerate(r.node_names)}; title.append("Depth / max depth")
            elif nm == 2:
                hi = max(float(A["depth"].max()), 1e-6); v.node_color = {nme: float(depth[k] / hi) for k, nme in enumerate(r.node_names)}; title.append(f"Depth m (max {hi:.2f})")
            elif nm == 3:
                lo, hi = float(A["head"].min()), max(float(A["head"].max()), float(A["head"].min()) + 1e-6); v.node_color = {nme: float((head[k] - lo) / (hi - lo)) for k, nme in enumerate(r.node_names)}; title.append(f"Head m ({lo:.2f}–{hi:.2f})")
            if lm == 1: v.link_color = {nme: float(min(abs(flow[k]) / A["full"][k] / 1.2, 1.0)) if A["full"][k] else 0.0 for k, nme in enumerate(r.link_names)}; title.append("Q/Qfull (0–1.2)")
            elif lm == 2: v.link_color = {nme: float(abs(flow[k]) / A["qmax"]) for k, nme in enumerate(r.link_names)}; title.append(f"Flow (max {A['qmax']:.3g})")
            elif lm == 3: v.link_color = {nme: float(abs(vel[k]) / A["vmax"]) for k, nme in enumerate(r.link_names)}; title.append(f"Velocity (max {A['vmax']:.2f})")
            v.legend = (" | ".join(title), 0.0, 1.0)
        # ---- arah & lebar aliran
        v.link_flow_dir, v.link_wscale = {}, {}
        qmax = A["qmax"]
        for k, nme in enumerate(r.link_names):
            q = float(flow[k])
            if abs(q) > 1e-5 * max(qmax, 1.0) and abs(q) > 1e-6:
                v.link_flow_dir[nme] = 1 if q >= 0 else -1
                if P.thick.isChecked(): v.link_wscale[nme] = 0.7 + 1.6 * (abs(q) / qmax) ** 0.5
        v.update()
        if hasattr(self, "view3d"): self.view3d.set_frame(pos)

    def _anim_series(self):
        """Grafik mini: deret waktu elemen terpilih."""
        A = self._anim_arrays(); r = self.result
        if A is None: return
        v = self.net_view; pl = self.anim_panel.plot
        if v.sel_node in r.node_names:
            k = r.node_names.index(v.sel_node); pl.set_series(A["t"], A["depth"][:, k], f"{v.sel_node} depth", "m")
        elif v.sel in r.link_names:
            k = r.link_names.index(v.sel); pl.set_series(A["t"], np.abs(A["flow"][:, k]), f"{v.sel} flow", "m³/s")
        else: pl.set_series([], [], "", "")

    # ---- ekspor
    def _anim_widget(self, src):
        if src == "3D view" and hasattr(self, "view3d"): self.tabs.setCurrentWidget(self.view3d); return self.view3d.canvas
        self.tabs.setCurrentWidget(self.net_panel); return self.net_view

    def anim_save_frame(self):
        if self._anim_arrays() is None: self.statusBar().showMessage("Run a simulation first"); return
        p = QFileDialog.getSaveFileName(self, "Save current frame", "frame.png", "PNG (*.png)")[0]
        if p: (self.view3d.canvas if self.tabs.currentWidget() is getattr(self, "view3d", None) else self.net_view).grab().save(p)

    def anim_export(self):
        A = self._anim_arrays()
        if A is None: QMessageBox.information(self, "Animation", "Run a simulation first."); return
        n = len(A["t"]); d = ExportAnimDialog(self, n)
        if d.exec() != QDialog.Accepted: return
        a, b = sorted((d.a.value() - 1, d.b.value() - 1)); sub = d.sub.value(); fps = d.fps.value(); wpx = d.w.value(); fmt = d.fmt.currentText()
        ext = "gif" if fmt == "GIF" else "mp4"
        path = QFileDialog.getSaveFileName(self, "Save animation", f"animation.{ext}", f"{fmt} (*.{ext})")[0]
        if not path: return
        self.anim_export_to(path, a, b, sub, fps, wpx, d.src.currentText())

    def anim_export_to(self, path, a, b, sub=2, fps=15, wpx=1000, src="2D map", progress=True):
        from PIL import Image
        was = self.anim_playing
        if was: self.anim_toggle()
        w = self._anim_widget(src); poss = [a + k / sub for k in range(int((b - a) * sub) + 1)] if b > a else [float(a)]
        dlg = None
        if progress: dlg = QProgressDialog("Rendering frames…", "Cancel", 0, len(poss), self); dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(0)
        frames = []
        phase0 = self.net_view.flow_phase
        for k, pos in enumerate(poss):
            if dlg is not None:
                dlg.setValue(k)
                if dlg.wasCanceled(): self.net_view.flow_phase = phase0; return
            self.net_view.flow_phase = phase0 + k * 0.9
            self.anim_pos = float(pos); self.anim_apply(force=True); QApplication.processEvents()
            q = w.grab().toImage().convertToFormat(__import__("PySide6.QtGui", fromlist=["QImage"]).QImage.Format_RGB888)
            W, H = q.width(), q.height(); im = Image.frombytes("RGB", (W, H), bytes(q.constBits()), "raw", "RGB", q.bytesPerLine())
            if wpx and W != wpx: im = im.resize((wpx, max(1, int(H * wpx / W))), Image.LANCZOS)
            if path.lower().endswith(".mp4"): im = im.resize((im.size[0] // 2 * 2, im.size[1] // 2 * 2))
            frames.append(im)
        if dlg is not None: dlg.setValue(len(poss))
        if path.lower().endswith(".gif"):
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=int(1000 / fps), loop=0, disposal=2)
        else:
            import subprocess
            exe = _ffmpeg_exe()
            if exe is None: raise RuntimeError("MP4 needs ffmpeg on PATH (or pip install imageio-ffmpeg). Use GIF instead.")
            W, H = frames[0].size
            pr = subprocess.Popen([exe, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", path],
                                  stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
            for im in frames: pr.stdin.write(im.tobytes())
            pr.stdin.close(); pr.wait()
            if pr.returncode != 0: raise RuntimeError("ffmpeg failed to encode the video")
        self.statusBar().showMessage(f"Animation saved: {path}  ({len(frames)} frames, {fps} fps)")
