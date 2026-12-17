"""Widget gambar: potongan melintang saluran-jalan & profil memanjang (QPainter, tanpa dependensi lain)."""
from __future__ import annotations
import math
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter, QPen, QColor, QPolygonF, QFont, QBrush
from PySide6.QtWidgets import QWidget
from ..core import snap as _snap


def _ramp(t: float) -> QColor:
    """0..1 -> biru -> hijau -> kuning -> merah."""
    t = max(0.0, min(1.0, t))
    stops = [(0.0, (40, 90, 200)), (0.35, (40, 170, 90)), (0.65, (240, 210, 40)), (1.0, (210, 40, 40))]
    for (a, ca), (b, cb) in zip(stops[:-1], stops[1:]):
        if t <= b:
            f = (t - a) / (b - a); return QColor(*(int(ca[i] + (cb[i] - ca[i]) * f) for i in range(3)))
    return QColor(*stops[-1][1])


class _Base(QWidget):
    M = 50  # margin

    def __init__(self):
        super().__init__()
        self.setMinimumSize(240, 160)
        self._bounds = (0, 1, 0, 1)

    def _setup(self, xs, zs, vexag=1.0):
        x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
        pad = max((z1 - z0) * 0.15, 0.3)
        self._bounds = (x0, x1, z0 - pad, z1 + pad)

    def tp(self, x, z) -> QPointF:
        x0, x1, z0, z1 = self._bounds
        w, h = self.width() - 2 * self.M, self.height() - 2 * self.M
        return QPointF(self.M + (x - x0) / (x1 - x0 or 1) * w, self.M + (1 - (z - z0) / (z1 - z0 or 1)) * h)

    def _grid(self, p: QPainter, xlabel="", unit_x="m"):
        x0, x1, z0, z1 = self._bounds
        p.setPen(QPen(QColor(225, 225, 225), 1))
        p.setFont(QFont("Sans", 8))
        step = _nice((z1 - z0) / 6)
        z = (int(z0 / step) + 1) * step
        while z < z1:
            a, b = self.tp(x0, z), self.tp(x1, z)
            p.setPen(QPen(QColor(225, 225, 225), 1)); p.drawLine(a, b)
            p.setPen(QColor(110, 110, 110)); p.drawText(QPointF(4, a.y() + 4), f"{z:.2f}")
            z += step
        p.setPen(QColor(110, 110, 110))
        p.drawText(QPointF(self.M, self.height() - 8), f"{xlabel} ({unit_x})   |   elevation (m)")


def _nice(v):
    import math
    if v <= 0: return 1.0
    e = 10 ** math.floor(math.log10(v)); f = v / e
    return (1 if f < 1.5 else 2 if f < 3.5 else 5 if f < 7.5 else 10) * e


class SectionView(_Base):
    """Potongan melintang: jalan + saluran + muka air maks + dimensi vertikal."""
    def __init__(self):
        super().__init__(); self.sec = None

    def set_section(self, sec):
        self.sec = sec
        if sec:
            xs = [x for x, _ in sec.road_line + sec.channel_poly]
            zs = [z for _, z in sec.road_line + sec.channel_poly] + ([sec.wse] if sec.wse else [])
            self._setup(xs, zs)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), Qt.white)
        s = self.sec
        if not s:
            p.setPen(QColor(120, 120, 120)); p.drawText(self.rect(), Qt.AlignCenter, "No road data / channel placement yet"); return
        self._grid(p, f"offset from {s.road_name} centerline")
        # tubuh jalan (isi sampai bawah)
        zb = self._bounds[2]
        road = QPolygonF([self.tp(x, z) for x, z in s.road_line] +
                         [self.tp(s.road_line[-1][0], zb), self.tp(s.road_line[0][0], zb)])
        p.setBrush(QBrush(QColor(215, 205, 190))); p.setPen(Qt.NoPen); p.drawPolygon(road)
        p.setPen(QPen(QColor(70, 60, 50), 2)); p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([self.tp(x, z) for x, z in s.road_line]))
        # saluran (potong dari tanah)
        ch = QPolygonF([self.tp(x, z) for x, z in s.channel_poly])
        p.setBrush(QBrush(QColor(255, 255, 255))); p.setPen(QPen(QColor(40, 90, 160), 2)); p.drawPolygon(ch)
        # muka air maks
        if s.wse is not None and s.wse > s.invert:
            xs = [x for x, _ in s.channel_poly]
            wl = QPolygonF([self.tp(min(xs), s.invert), self.tp(max(xs), s.invert),
                            self.tp(max(xs), s.wse), self.tp(min(xs), s.wse)])
            p.save(); p.setClipRegion(__import__("PySide6.QtGui", fromlist=["QRegion"]).QRegion(ch.toPolygon()))
            p.setBrush(QBrush(QColor(80, 160, 230, 150))); p.setPen(Qt.NoPen); p.drawPolygon(wl); p.restore()
            p.setPen(QPen(QColor(20, 90, 200), 1, Qt.DashLine))
            p.drawLine(self.tp(min(xs) - 0.4, s.wse), self.tp(max(xs) + 0.4, s.wse))
            p.drawText(self.tp(max(xs) + 0.45, s.wse) + QPointF(0, 4), f"Max WL {s.wse:.2f}")
        # dimensi: dasar -> permukaan jalan di tepi dalam
        xin = s.channel_poly[0][0]
        a, b = self.tp(xin - (0.3 if xin > 0 else -0.3), s.invert), self.tp(xin - (0.3 if xin > 0 else -0.3), s.road_edge_z)
        p.setPen(QPen(QColor(200, 40, 40), 1.5)); p.drawLine(a, b)
        p.setFont(QFont("Sans", 9, QFont.Bold)); p.drawText(a + QPointF(-70 if xin > 0 else 6, (b.y() - a.y()) / 2 + 4),
                                                            f"{s.depth_below_road:.2f} m")
        p.setFont(QFont("Sans", 9)); p.setPen(QColor(40, 40, 40))
        lines = [f"Sta {s.sta:.1f}   channel bed EL {s.invert:.2f}   road (inner edge) EL {s.road_edge_z:.2f}"]
        if s.cover is not None: lines.append(f"Culvert cover: {s.cover:.2f} m")
        if s.freeboard is not None: lines.append(f"Freeboard of max WL below road: {s.freeboard:.2f} m")
        for i, t in enumerate(lines): p.drawText(QPointF(self.M, 16 + i * 14), t)
        for i, f in enumerate(s.flags):
            p.setPen(QColor(190, 30, 30)); p.drawText(QPointF(self.M, 16 + (len(lines) + i) * 14), "! " + f)


class ProfileView(_Base):
    """Profil memanjang: permukaan jalan (tepi dalam), dasar saluran, tepi atas, muka air maks."""
    def __init__(self):
        super().__init__(); self.secs = []

    def set_profile(self, secs):
        self.secs = secs
        if secs:
            xs = [s.sta for s in secs]
            zs = [s.road_edge_z for s in secs] + [s.invert for s in secs] + [s.top for s in secs]
            self._setup(xs, zs)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), Qt.white)
        if not self.secs:
            p.setPen(QColor(120, 120, 120)); p.drawText(self.rect(), Qt.AlignCenter, "No data yet"); return
        self._grid(p, "station", "m")
        def line(get, color, w=2, style=Qt.SolidLine, label=""):
            pts = [(s.sta, get(s)) for s in self.secs if get(s) is not None]
            if len(pts) < 2: return
            p.setPen(QPen(QColor(*color), w, style)); p.drawPolyline(QPolygonF([self.tp(x, z) for x, z in pts]))
            e = self.tp(*pts[-1]); p.drawText(e + QPointF(-60, -6), label)
        line(lambda s: s.road_edge_z, (110, 90, 70), 3, label="road")
        line(lambda s: s.top, (40, 90, 160), 1, Qt.DashLine, "top edge")
        line(lambda s: s.invert, (40, 90, 160), 2, label="bed")
        line(lambda s: s.wse, (20, 120, 220), 1, Qt.DotLine, "Max WL")


class NetworkView(QWidget):
    """Peta 2D jaringan: catchment, as jalan, saluran (dgn arah aliran), node. Roda mouse = zoom, drag = geser."""
    cursor_moved = Signal(float, float, str)      # x, y dunia (sudah di-snap bila aktif), keterangan snap
    row_clash_changed = Signal(list)              # [(saluran, jenis, m2)] tabrakan saluran vs trotoar / utility
    scale_changed = Signal(float)                 # penyebut skala (1:N)
    region_selected = Signal(object, object)       # sets of node names, link names
    picked = Signal(float, float)                 # titik yang diklik (koordinat dunia)
    tool_click = Signal(float, float, str, str)   # x, y (snapped), node under cursor, link under cursor (edit tools)
    tool_finish = Signal()                        # Enter / right-click while an edit tool is active
    tool_cancel = Signal()                        # Esc
    item_open = Signal(str, str)                  # ("node"|"link", name): double-click in Select tool
    delete_key = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(240, 180); self.setMouseTracking(True); self.setFocusPolicy(Qt.StrongFocus)
        self.snap_engine = _snap.SnapEngine(); self.snap_on = True; self.snap_modes = {"node", "end", "mid", "int"}
        self.aperture_px = 12; self.cur = None; self.cur_snap = None; self.measure = False; self.mpts = []; self.marker = None
        self.nodes, self.links, self.polys, self.roads = {}, {}, {}, []
        self.kinds, self.rpolys = {}, {}
        self.sel = None; self.sel_node = None
        self.tool = "select"; self.pending = None; self.poly = []; self.has_model = False
        self.sel_nodes, self.sel_links, self.region = set(), set(), None
        self.flow_on, self.flow_phase, self.link_flow_dir, self.link_wscale, self.node_fill, self.anim_label = False, 0.0, {}, {}, {}, ""
        self.backdrop = []; self.backdrops = []; self.calib_pts = []; self.show = dict(subcatch=True, nodes=True, links=True, labels=True, backdrop=True, roads=True, qlabels=True)
        self.node_r, self.link_w, self.bg = 6, 2.5, QColor(250, 250, 248)
        self.link_color, self.node_color, self.legend = {}, {}, None   # {name: 0..1}, legend = (title_links, title_nodes, ...)
        self.link_rgb, self.node_flood, self.legend_box, self.catch_conn, self.sel_catch = {}, {}, None, {}, None
        self.link_q = {}; self.link_bed = {}
        self.s, self.s0, self.ox, self.oy, self._moved, self._drag = 1.0, 1.0, 0.0, 0.0, False, None

    def set_model(self, inp, road=None, site=None, keep_view=False):
        self.has_model = True
        self.nodes = {n: (v.x, v.y, v.kind) for n, v in inp.nodes().items()}
        try:
            from ..core import roles as _RC
            self.catch_conn = _RC.catch_connections(inp)
        except Exception:
            self.catch_conn = {}
        vert = {}
        for r in inp.rows("VERTICES"):
            vert.setdefault(r[0], []).append((float(r[1]), float(r[2])))
        self.links = {}
        from ..core.reservoir import virtual_links
        virt = virtual_links(inp)       # port reservoir: tidak digambar
        for n, c in inp.conduits().items():
            if n in virt: continue
            if c.from_node in self.nodes and c.to_node in self.nodes:
                a, b = self.nodes[c.from_node], self.nodes[c.to_node]
                self.links[n] = [(a[0], a[1])] + vert.get(n, []) + [(b[0], b[1])]
        try:
            from ..core.design import link_slopes
            self.link_bed = {n: (-1 if sl < -1e-9 else 1) for n, sl in link_slopes(inp).items()}   # arah menurut elevasi dasar
        except Exception:
            self.link_bed = {}
        self.kinds = {}
        for sec, kind in (("WEIRS", "WEIR"), ("ORIFICES", "ORIFICE")):
            for r in inp.rows(sec):
                if r[1] in self.nodes and r[2] in self.nodes:
                    a, b = self.nodes[r[1]], self.nodes[r[2]]
                    self.links[r[0]] = [(a[0], a[1])] + vert.get(r[0], []) + [(b[0], b[1])]
                    self.kinds[r[0]] = kind
        try:
            from ..core import roles as _RL
            self.roles = _RL.all_roles(inp)
        except Exception:
            self.roles = {}
        self.node_info = {}
        for r in inp.rows("STORAGE"):
            try: self.node_info[r[0]] = f"bed {float(r[1]):.2f} / TWL {float(r[1]) + float(r[2]):.2f}"
            except (ValueError, IndexError): pass
        self.rpolys = {n: [tuple(p) for p in d["poly"]] for n, d in (site or {}).get("reservoirs", {}).items()}
        self.polys = {}
        for r in inp.rows("POLYGONS"):
            self.polys.setdefault(r[0], []).append((float(r[1]), float(r[2])))
        self.roads = [r.centerline for r in road.roads.values() if r.centerline] if road else []
        self.inp_ref = inp; self._row_sig = None; self._build_row_paths(road); self.row_clash_changed.emit(getattr(self, 'row_clash_rows', []))
        self._rebuild_snap()
        if keep_view and self._moved: self.update(); return
        self._moved = False; self.fit(); self.update(); self._emit_scale()

    _ROW_COL = {"RD_ASPAL": "#5d6066", "RD_MEDIAN": "#3f8f4f", "RD_KANSTIN": "#d8d8d8", "RD_PAVING": "#c98f55", "RD_TAMAN": "#7fc27f",
                "RD_SALURAN": "#3d7fd1", "RD_UTILITY": "#b9b56e"}

    def _build_row_paths(self, road):
        """Poligon ROW penuh (skala sebenarnya) sebagai QPainterPath dalam koordinat dunia; dihitung ulang hanya bila geometri jalan berubah."""
        from PySide6.QtGui import QPainterPath
        sig = (tuple((n, len(r.centerline), str(r.row_runs)) for n, r in road.roads.items()), str(road.xs)) if road else ()
        if sig == getattr(self, "_row_sig", None): return
        self._row_sig = sig; self.row_paths = []; self.row_batas = QPainterPath(); self.row_plain = list(self.roads)
        if not road or not any(r.row_runs for r in road.roads.values()): return
        try:
            from ..core import row_sections as RS
            zones, edges = RS.project_zones(road)
            self.row_clash_rows, cg = RS.clashes(zones, self.inp_ref) if getattr(self, "inp_ref", None) else ([], {})
        except Exception: return
        for lay in ("RD_UTILITY", "RD_TAMAN", "RD_SALURAN", "RD_PAVING", "RD_KANSTIN", "RD_ASPAL", "RD_MEDIAN"):
            pa = QPainterPath()
            for g in zones.get(lay, []):
                for ring in [g.exterior] + list(g.interiors):
                    pa.addPolygon(QPolygonF([QPointF(x, y) for x, y in ring.coords])); pa.closeSubpath()
            self.row_paths.append((QColor(self._ROW_COL[lay]), pa))
        for e in edges:
            pa = QPolygonF([QPointF(x, y) for x, y in e]); self.row_batas.addPolygon(pa)
        self.row_plain = [r.centerline for r in road.roads.values() if r.centerline and not r.row_runs]
        self.row_clash = QPainterPath()
        for g in sum(cg.values(), []): self.row_clash.addPolygon(QPolygonF([QPointF(x, y) for x, y in g.exterior.coords])); self.row_clash.closeSubpath()

    # ------------------------------------------------------------------ snap / skala / koordinat
    def _rebuild_snap(self):
        bd = self.backdrop if sum(len(b) for b in self.backdrop) <= 40000 else []
        self.snap_engine.set_geometry(self.nodes, self.links, {**self.polys, **self.rpolys}, list(self.roads) + list(bd))

    def dpi(self) -> float:
        try: return float(self.logicalDpiX()) or 96.0
        except Exception: return 96.0

    def scale_denominator(self) -> float:
        return _snap.scale_for_px_per_m(self.s, self.dpi())

    def set_scale(self, denom: float, center=None):
        """Atur skala tampilan 1:denom (seperti SCALE di AutoCAD) dengan titik tengah tetap."""
        if denom <= 0: return
        cx, cy = center if center else self.screen_to_world(self.width() / 2, self.height() / 2)
        self.s = _snap.px_per_m_for_scale(denom, self.dpi()); self.center_on(cx, cy); self._moved = True; self.update(); self._emit_scale()

    def center_on(self, x, y):
        self.ox = self.width() / 2 - x * self.s; self.oy = self.height() / 2 + y * self.s; self._moved = True; self.update()

    def _emit_scale(self): self.scale_changed.emit(self.scale_denominator())

    def screen_to_world(self, px, py):
        return (px - self.ox) / self.s, (self.oy - py) / self.s

    def set_snap(self, on=None, modes=None):
        if on is not None: self.snap_on = on
        if modes is not None: self.snap_modes = set(modes)
        self.cur_snap = None; self.update()

    def goto(self, x, y):
        self.marker = (x, y); self.center_on(x, y)

    def _snapped(self, px, py):
        x, y = self.screen_to_world(px, py)
        if self.snap_on and self.snap_modes:
            r = self.snap_engine.snap(x, y, self.aperture_px / self.s, self.snap_modes)
            if r: return r[2], r[3], r
        return x, y, None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.mpts = []; self.measure = False; self.tool_cancel.emit(); self.update()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter): self.tool_finish.emit()
        elif e.key() == Qt.Key_Delete: self.delete_key.emit()
        elif e.key() == Qt.Key_F3: self.set_snap(on=not self.snap_on)
        else: super().keyPressEvent(e)

    def set_selected(self, link):
        self.sel = link; self.update()

    def _all_pts(self):
        pts = [(x, y) for x, y, _ in self.nodes.values()]
        for p in list(self.polys.values()) + list(self.roads) + list(self.rpolys.values()):
            pts += list(p)
        return pts

    def fit(self):
        pts = self._all_pts()
        if not pts:
            for bd in self.backdrops:
                e = bd.extent()
                if e: pts += [(e[0], e[1]), (e[2], e[3])]
        if not pts:
            self.s = _snap.px_per_m_for_scale(500, self.dpi()); self.s0 = self.s
            self.ox, self.oy = self.width() / 2, self.height() / 2; return
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        w, h = max(max(xs) - min(xs), 1e-6), max(max(ys) - min(ys), 1e-6)
        m = 40
        self.s = min((self.width() - 2 * m) / w, (self.height() - 2 * m) / h)
        self.ox = m - min(xs) * self.s + (self.width() - 2 * m - w * self.s) / 2
        self.oy = self.height() - m + min(ys) * self.s - (self.height() - 2 * m - h * self.s) / 2
        self.s0 = self.s

    def W(self, x, y):
        return QPointF(x * self.s + self.ox, -y * self.s + self.oy)

    def resizeEvent(self, _):
        if not self._moved: self.fit()

    def wheelEvent(self, e):
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        pos = e.position()
        self.ox = pos.x() - (pos.x() - self.ox) * f; self.oy = pos.y() - (pos.y() - self.oy) * f
        self.s *= f; self._moved = True; self.update(); self._emit_scale()

    def mousePressEvent(self, e):
        self._drag = e.position(); self._press = e.position(); self.setFocus()

    def mouseMoveEvent(self, e):
        if self.tool == "region" and self._drag is not None and e.buttons():
            self.region = (self._press, e.position()); x, y, r = self._snapped(e.position().x(), e.position().y()); self.cur = (x, y); self.update(); return
        if self._drag is not None and e.buttons():
            d = e.position() - self._drag; self._drag = e.position()
            self.ox += d.x(); self.oy += d.y(); self._moved = True
        x, y, r = self._snapped(e.position().x(), e.position().y()); self.cur = (x, y); self.cur_snap = r
        self.cursor_moved.emit(x, y, (f"{_snap.MODE_LABEL[r[0]]}: {r[1]}" if r else "")); self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.RightButton and (self.measure or self.mpts): self.mpts = []; self.update(); self._drag = None; return
        if e.button() == Qt.RightButton and self.tool not in (None, "select"):
            self._drag = None; self.tool_finish.emit(); return
        moved = (e.position() - getattr(self, "_press", e.position())).manhattanLength() > 4
        self._drag = None
        if self.tool == "region" and e.button() == Qt.LeftButton:
            if moved: self._finish_region(e.position())
            self.region = None; self.update(); return
        if moved or e.button() != Qt.LeftButton: return
        x, y, r = self._snapped(e.position().x(), e.position().y())
        if e.modifiers() & Qt.ControlModifier:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(f"{x:.3f},{y:.3f}")
        if self.measure: self.mpts.append((x, y))
        elif self.tool not in (None, "pan", "region"):
            pos = e.position(); self.tool_click.emit(x, y, self.hit_node(pos.x(), pos.y()), self.hit_link(pos.x(), pos.y()))
        self.picked.emit(x, y); self.update()

    def _finish_region(self, end):
        a = self._press; x0, x1 = sorted((a.x(), end.x())); y0, y1 = sorted((a.y(), end.y()))
        inside = lambda x, y: (lambda c: x0 <= c.x() <= x1 and y0 <= c.y() <= y1)(self.W(x, y))
        nn = {n for n, (x, y, _k) in self.nodes.items() if inside(x, y)}
        ll = {l for l, pts in self.links.items() if all(inside(x, y) for x, y in pts) or (len(pts) and inside(*pts[len(pts) // 2]))}
        self.sel_nodes, self.sel_links = nn, ll; self.region_selected.emit(nn, ll)

    def zoom_by(self, f):
        cx, cy = self.width() / 2, self.height() / 2
        self.ox = cx - (cx - self.ox) * f; self.oy = cy - (cy - self.oy) * f; self.s *= f; self._moved = True; self.update(); self._emit_scale()

    def fit_rect(self, x0, y0, x1, y1):
        w, h = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6); m = 30
        self.s = min((self.width() - 2 * m) / w, (self.height() - 2 * m) / h)
        self.center_on((x0 + x1) / 2, (y0 + y1) / 2); self._emit_scale()

    def hit_node(self, px, py, tol=10):
        best, bd = "", tol
        for n, (x, y, _k) in self.nodes.items():
            c = self.W(x, y); d = math.hypot(c.x() - px, c.y() - py)
            if d <= bd: best, bd = n, d
        return best

    def hit_link(self, px, py, tol=7):
        best, bd = "", tol
        for n, pts in self.links.items():
            q = [self.W(x, y) for x, y in pts]
            for a, b in zip(q[:-1], q[1:]):
                dx, dy = b.x() - a.x(), b.y() - a.y(); L2 = dx * dx + dy * dy
                t = 0 if L2 == 0 else max(0, min(1, ((px - a.x()) * dx + (py - a.y()) * dy) / L2))
                d = math.hypot(px - (a.x() + t * dx), py - (a.y() + t * dy))
                if d <= bd: best, bd = n, d
        return best

    def mouseDoubleClickEvent(self, e):
        if self.tool == "select":
            pos = e.position(); n = self.hit_node(pos.x(), pos.y()); l = self.hit_link(pos.x(), pos.y())
            cn = self.catch_at(*self.screen_to_world(pos.x(), pos.y()))
            if cn and not n: self.item_open.emit("catch", cn); return
            if n: self.item_open.emit("node", n); return
            if l: self.item_open.emit("link", l); return
        elif self.tool is not None: return
        self._moved = False; self.fit(); self.update(); self._emit_scale()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), self.bg)
        if not self.has_model:
            p.setPen(QColor(120, 120, 120)); p.drawText(self.rect(), Qt.AlignCenter, "Open an .inp, import CAD, or start a new model (File → New model, Ctrl+N)"); return
        from .backdrops import paint_backdrops
        paint_backdrops(self, p)
        for name, poly in (self.polys.items() if self.show["subcatch"] else ()):
            pg = QPolygonF([self.W(x, y) for x, y in poly])
            p.setBrush(QColor(120, 190, 120, 60)); p.setPen(QPen(QColor(70, 150, 70), 1, Qt.DashLine)); p.drawPolygon(pg)
            c = pg.boundingRect().center(); p.setPen(QColor(50, 120, 50)); p.setFont(QFont("Sans", 8)); p.drawText(c, name)
        if self.show["subcatch"]: self._paint_catch_links(p)
        for name, poly in self.rpolys.items():
            pg = QPolygonF([self.W(x, y) for x, y in poly])
            p.setBrush(QColor(70, 130, 220, 90)); p.setPen(QPen(QColor(30, 80, 170), 2)); p.drawPolygon(pg)
            fill = self.node_fill.get(name); br = pg.boundingRect()
            if fill:                                              # muka air reservoir naik/turun mengikuti animasi
                from PySide6.QtGui import QPainterPath
                path = QPainterPath(); path.addPolygon(pg); p.save(); p.setClipPath(path)
                y = br.bottom() - br.height() * max(0.0, min(fill[1], 1.0)); p.setPen(Qt.NoPen); p.setBrush(QColor(30, 110, 225, 170)); p.drawRect(QRectF(br.left(), y, br.width(), br.bottom() - y + 1)); p.restore()
            p.setPen(QColor(20, 60, 140)); p.setFont(QFont("Sans", 9, QFont.Bold))
            p.drawText(br.center() + QPointF(-30, -12), f"{name} reservoir")
            if fill: p.setFont(QFont("Sans", 8)); p.drawText(br.center() + QPointF(-30, 2), f"h = {fill[0]:.2f} m  ({fill[1] * 100:.0f}%)")
        p.setBrush(Qt.NoBrush)
        if self.show["roads"] and getattr(self, "row_paths", None):
            p.save(); p.translate(self.ox, self.oy); p.scale(self.s, -self.s)    # dunia -> layar: ROW tergambar sesuai skala (m)
            p.setPen(Qt.NoPen)
            for col, pa in self.row_paths: p.setBrush(col); p.drawPath(pa)
            p.setBrush(Qt.NoBrush); pen = QPen(QColor(200, 60, 60), 1, Qt.DashLine); pen.setCosmetic(True); p.setPen(pen); p.drawPath(self.row_batas)
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 0, 0, 200)); p.drawPath(self.row_clash)       # tabrakan saluran vs trotoar / utility
            p.restore()
        for cl in (getattr(self, "row_plain", self.roads) if self.show["roads"] else ()):
            p.setPen(QPen(QColor(150, 130, 100), 6, Qt.SolidLine, Qt.RoundCap)); p.drawPolyline(QPolygonF([self.W(x, y) for x, y in cl]))
            p.setPen(QPen(QColor(235, 225, 205), 3, Qt.SolidLine, Qt.RoundCap)); p.drawPolyline(QPolygonF([self.W(x, y) for x, y in cl]))
        for name, pts in (self.links.items() if self.show["links"] else ()):
            sel = name == self.sel or name in self.sel_links
            kind = self.kinds.get(name)
            col = QColor(220, 90, 20) if sel else (QColor(*self.link_rgb[name][:3]) if name in self.link_rgb else _ramp(self.link_color[name]) if name in self.link_color else QColor(200, 40, 160) if kind == "WEIR" else
                                                    QColor(130, 60, 190) if kind == "ORIFICE" else QColor(30, 90, 170))
            lw = self.link_w * self.link_wscale.get(name, 1.0) * (1.0 + 0.45 * max(0, (self.link_rgb[name][3] if name in self.link_rgb else 0) - 1))
            p.setPen(QPen(col, lw + 1.5 if sel else lw, Qt.DashLine if kind == "WEIR" else Qt.DotLine if kind == "ORIFICE" else Qt.SolidLine))
            q = [self.W(x, y) for x, y in pts]; p.drawPolyline(QPolygonF(q))
            if self.flow_on and name in self.link_flow_dir:      # titik putih bergerak searah aliran
                pen = QPen(QColor(255, 255, 255, 235), max(1.4, lw * 0.5)); pen.setCapStyle(Qt.RoundCap); pen.setDashPattern([0.1, 5.0])
                pen.setDashOffset(-self.link_flow_dir[name] * self.flow_phase * 2.5); p.setPen(pen); p.drawPolyline(QPolygonF(q))
            a, b = q[len(q) // 2 - 1], q[len(q) // 2]          # panah arah aliran di tengah
            mid = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
            import math
            bed = self.link_bed.get(name, 1)                   # -1 bila dasar saluran turun dari ujung 'to' ke 'from'
            ang = math.atan2(b.y() - a.y(), b.x() - a.x()) + (math.pi if bed < 0 else 0.0)
            tri = QPolygonF([mid + QPointF(9 * math.cos(ang), 9 * math.sin(ang)),
                             mid + QPointF(-5 * math.cos(ang) + 5 * math.sin(ang), -5 * math.sin(ang) - 5 * math.cos(ang)),
                             mid + QPointF(-5 * math.cos(ang) - 5 * math.sin(ang), -5 * math.sin(ang) + 5 * math.cos(ang))])
            p.setBrush(QColor(200, 40, 40) if bed < 0 else QColor(30, 90, 170)); p.setPen(Qt.NoPen); p.drawPolygon(tri); p.setBrush(Qt.NoBrush)
            plen = sum(((q[i + 1].x() - q[i].x()) ** 2 + (q[i + 1].y() - q[i].y()) ** 2) ** 0.5 for i in range(len(q) - 1))
            if self.show["labels"] and (plen > 90 or sel):      # label saluran hanya bila cukup panjang di layar
                p.setPen(QColor(20, 60, 120)); p.setFont(QFont("Sans", 8)); p.drawText(mid + QPointF(6, -6), name)
                if self.show.get("qlabels") and name in self.link_q:
                    p.setPen(QColor(150, 40, 20)); p.setFont(QFont("Sans", 8, QFont.Bold)); p.drawText(mid + QPointF(6, 6), f"{self.link_q[name]:.2f} m³/s")
        for name, (x, y, kind) in (self.nodes.items() if self.show["nodes"] else ()):
            c = self.W(x, y)
            if name in self.sel_nodes: p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(220, 90, 20), 3)); p.drawEllipse(c, self.node_r + 5, self.node_r + 5)
            if kind == "STORAGE":
                p.setBrush(QColor(40, 100, 200)); p.setPen(QPen(Qt.white, 1.5)); p.drawRoundedRect(QRectF(c.x() - 8, c.y() - 8, 16, 16), 3, 3)
            elif kind == "OUTFALL":
                p.setBrush(QColor(200, 50, 50)); p.setPen(QPen(Qt.white, 1)); p.drawRect(QRectF(c.x() - 6, c.y() - 6, 12, 12))
            elif getattr(self, "roles", {}).get(name) == "CATCH_OUT":      # junction buangan catchment: belah ketupat hijau
                R_ = self.node_r + 3; p.setBrush(QColor(46, 160, 80)); p.setPen(QPen(Qt.white, 1.2))
                p.drawPolygon(QPolygonF([QPointF(c.x(), c.y() - R_), QPointF(c.x() + R_, c.y()), QPointF(c.x(), c.y() + R_), QPointF(c.x() - R_, c.y())]))
            elif getattr(self, "roles", {}).get(name) in ("RES_IN", "RES_OUT"):   # titik masuk (segitiga cyan) / keluar (segitiga ungu) reservoir
                R_ = self.node_r + 4; up = self.roles[name] == "RES_IN"
                p.setBrush(QColor(0, 150, 170) if up else QColor(140, 70, 190)); p.setPen(QPen(Qt.white, 1.2))
                p.drawPolygon(QPolygonF([QPointF(c.x(), c.y() + R_ if up else c.y() - R_), QPointF(c.x() - R_, c.y() - R_ if up else c.y() + R_), QPointF(c.x() + R_, c.y() - R_ if up else c.y() + R_)]))
            else:
                p.setBrush(_ramp(self.node_color[name]) if (name in self.node_color and not self.legend_box) else QColor(255, 255, 255)); p.setPen(QPen(QColor(30, 60, 120), 2)); p.drawEllipse(c, self.node_r, self.node_r)
            if self.show["labels"] and (self.s >= self.s0 * 2.5 or kind in ("OUTFALL", "STORAGE") or getattr(self, "roles", {}).get(name) in ("CATCH_OUT", "RES_IN", "RES_OUT")):   # label node muncul saat di-zoom
                p.setPen(QColor(40, 40, 40)); p.setFont(QFont("Sans", 8, QFont.Bold)); p.drawText(c + QPointF(8, 14), name)
                if kind == "STORAGE" and name in self.node_info: p.setFont(QFont("Sans", 8)); p.setPen(QColor(20, 70, 160)); p.drawText(c + QPointF(8, 27), self.node_info[name])
        p.setPen(QColor(110, 110, 110)); p.setFont(QFont("Sans", 8))
        p.drawText(QPointF(8, 14), f"{len(self.nodes)} nodes · {len(self.links)} channels · {len(self.polys)} catchments   |   wheel = zoom, drag = pan, double-click = fit, F3 = snap, Ctrl+click = copy coordinates")
        self._paint_overlay(p)

    def _paint_catch_links(self, p):
        """Titik catchment (lingkaran hijau di centroid) + panah ke node tempat air pertama masuk jaringan, dengan persen bila dibagi."""
        for name, ((cx, cy), outs) in self.catch_conn.items():
            c = self.W(cx, cy); sel = name == self.sel_catch
            for node, f in outs:
                if node not in self.nodes: continue
                q = self.W(*self.nodes[node][:2]); p.setPen(QPen(QColor(30, 140, 60) if not sel else QColor(220, 90, 20), 1.6 + 1.6 * f, Qt.DashLine)); p.drawLine(c, q)
                dx, dy = q.x() - c.x(), q.y() - c.y(); L = math.hypot(dx, dy) or 1.0; ux, uy = dx / L, dy / L; tip = QPointF(q.x() - ux * 9, q.y() - uy * 9)
                p.setBrush(QColor(30, 140, 60) if not sel else QColor(220, 90, 20)); p.setPen(Qt.NoPen)
                p.drawPolygon(QPolygonF([tip, QPointF(tip.x() - ux * 9 - uy * 4.5, tip.y() - uy * 9 + ux * 4.5), QPointF(tip.x() - ux * 9 + uy * 4.5, tip.y() - uy * 9 - ux * 4.5)]))
                if len(outs) > 1:
                    p.setFont(QFont("Sans", 8, QFont.Bold)); p.setPen(QColor(20, 100, 40)); p.drawText(QPointF((c.x() + q.x()) / 2 + 4, (c.y() + q.y()) / 2 - 3), f"{f * 100:.0f}%")
            p.setBrush(QColor(255, 255, 255)); p.setPen(QPen(QColor(30, 140, 60) if not sel else QColor(220, 90, 20), 2.2)); p.drawEllipse(c, 7, 7)
            p.setBrush(QColor(30, 140, 60) if not sel else QColor(220, 90, 20)); p.setPen(Qt.NoPen); p.drawEllipse(c, 3, 3)

    def catch_pick(self, x, y):
        """Catchment di titik (x,y): titik hijau dulu, lalu di dalam poligonnya."""
        c = self.catch_at(x, y)
        if c: return c
        for name in self.catch_conn:
            pts = self.polys.get(name)
            if not pts or len(pts) < 3: continue
            ins = False; j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]; xj, yj = pts[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi: ins = not ins
                j = i
            if ins: return name
        return None

    def catch_at(self, x, y, tol_px=11):
        best, bd = None, tol_px / max(self.s, 1e-9)
        for name, ((cx, cy), _o) in self.catch_conn.items():
            d = math.hypot(cx - x, cy - y)
            if d <= bd: best, bd = name, d
        return best

    def _paint_flood(self, p):
        for name, rel in self.node_flood.items():
            if name not in self.nodes: continue
            c = self.W(*self.nodes[name][:2]); r = self.node_r + 7 + 14 * math.sqrt(max(min(rel, 1.0), 0.05))
            p.setBrush(QColor(220, 30, 40, 70)); p.setPen(QPen(QColor(220, 30, 40, 200), 1.5)); p.drawEllipse(c, r, r)
            p.setBrush(QColor(220, 30, 40)); p.setPen(QPen(Qt.white, 1.2)); p.drawEllipse(c, self.node_r + 1, self.node_r + 1)
            p.setPen(QColor(255, 255, 255)); p.setFont(QFont("Sans", 7, QFont.Bold)); p.drawText(QRectF(c.x() - 8, c.y() - 8, 16, 16), Qt.AlignCenter, "!")

    def _paint_overlay(self, p):
        if self.node_flood: self._paint_flood(p)
        if self.legend_box:
            title, items = self.legend_box; p.setFont(QFont("Sans", 8)); tw = max(p.fontMetrics().horizontalAdvance(t) for _, t in items + [(None, title)]) + 34
            h = 20 + 17 * len(items); x0, y0 = self.width() - tw - 10, 10
            p.setBrush(QColor(255, 255, 255, 225)); p.setPen(QPen(QColor(150, 150, 150), 1)); p.drawRoundedRect(QRectF(x0, y0, tw, h), 4, 4)
            p.setFont(QFont("Sans", 8, QFont.Bold)); p.setPen(QColor(30, 30, 30)); p.drawText(QPointF(x0 + 8, y0 + 14), title); p.setFont(QFont("Sans", 8))
            for i, (col, t) in enumerate(items):
                yy = y0 + 22 + 17 * i; p.setBrush(col); p.setPen(Qt.NoPen); p.drawRect(QRectF(x0 + 8, yy, 16, 9)); p.setPen(QColor(30, 30, 30)); p.drawText(QPointF(x0 + 30, yy + 9), t)
        if self.sel_node in self.nodes:
            c = self.W(*self.nodes[self.sel_node][:2]); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(220, 90, 20), 3)); p.drawEllipse(c, 11, 11)
        if self.region:
            a, b = self.region; r = QRectF(a, b).normalized(); p.setBrush(QColor(80, 140, 255, 40)); p.setPen(QPen(QColor(40, 90, 220), 1, Qt.DashLine)); p.drawRect(r); p.setBrush(Qt.NoBrush)
        if self.anim_label:
            p.setFont(QFont("Sans", 13, QFont.Bold)); tw = p.fontMetrics().horizontalAdvance(self.anim_label) + 20
            p.setBrush(QColor(255, 255, 255, 215)); p.setPen(QPen(QColor(30, 100, 190), 1.5)); p.drawRoundedRect(QRectF(8, 56, tw, 28), 5, 5)
            p.setPen(QColor(20, 70, 150)); p.drawText(QRectF(8, 56, tw, 28), Qt.AlignCenter, self.anim_label)
        if self.legend and not self.legend_box:
            title, lo, hi = self.legend; x0, y0 = self.width() - 150, 12; lines = title.split(" | "); yy = (len(lines) - 1) * 12
            p.setFont(QFont("Sans", 8, QFont.Bold)); p.setPen(QColor(30, 30, 30))
            for k, ln in enumerate(lines): p.drawText(QPointF(x0, y0 + 10 + 12 * k), ln)
            for i in range(60): p.fillRect(QRectF(x0, y0 + 16 + yy + i * 2, 18, 2), _ramp(1 - i / 59))
            p.setFont(QFont("Sans", 8)); p.drawText(QPointF(x0 + 24, y0 + 28 + yy), f"{hi:.3g}"); p.drawText(QPointF(x0 + 24, y0 + 16 + yy + 120), f"{lo:.3g}")
        if self.pending is not None and self.cur:
            a = self.W(*self.pending); b = self.W(*self.cur); p.setPen(QPen(QColor(220, 90, 20), 2, Qt.DashLine)); p.drawLine(a, b)
            p.setBrush(QColor(220, 90, 20)); p.drawEllipse(a, 4, 4); p.setBrush(Qt.NoBrush)
        if self.poly:
            pts = self.poly + ([self.cur] if self.cur else [])
            p.setPen(QPen(QColor(40, 150, 40), 2, Qt.DashLine)); p.drawPolyline(QPolygonF([self.W(*q) for q in pts] + [self.W(*self.poly[0])]))
            for q in self.poly: p.drawEllipse(self.W(*q), 3, 3)
        if self.tool not in (None, "select"):
            hint = {"junction": "Click to place a junction", "outfall": "Click to place an outfall", "storage": "Click to place a reservoir",
                    "link": "Click start node (or empty point), then end points; right-click/Esc = stop",
                    "move": "Click a node, then click its new position", "delete": "Click a node or channel to delete (Ctrl+Z to undo)",
                    "catchment": "Click polygon corners; Enter or right-click = finish, Esc = cancel",
                    "catchsplit": "Click point A, then point B: the straight line through A-B cuts the catchment under it into two parts. Esc/right-click = cancel",
                    "catchlink": "Click a catchment (inside it or its green dot), then click the node or channel where its water enters. Shift+click = add another direction. Right-click/Esc = cancel",
                    "calib": "Calibrate backdrop: click point A, then point B (snap helps); Esc = cancel"}.get(self.tool, "")
            p.setFont(QFont("Sans", 9, QFont.Bold)); p.setPen(QColor(200, 70, 0)); p.drawText(QPointF(8, 48), f"[{self.tool.upper()}] {hint}")
        for i, (cx, cy) in enumerate(self.calib_pts):
            c = self.W(cx, cy); p.setPen(QPen(QColor(220, 30, 30), 2)); p.drawLine(c + QPointF(-10, 0), c + QPointF(10, 0)); p.drawLine(c + QPointF(0, -10), c + QPointF(0, 10))
            p.drawEllipse(c, 6, 6); p.setFont(QFont("Sans", 10, QFont.Bold)); p.drawText(c + QPointF(10, -8), "AB"[i])
        # titik tujuan "goto"
        if self.marker:
            c = self.W(*self.marker); p.setPen(QPen(QColor(220, 40, 40), 2)); p.drawLine(c + QPointF(-8, 0), c + QPointF(8, 0)); p.drawLine(c + QPointF(0, -8), c + QPointF(0, 8))
        # pengukuran jarak
        if self.mpts:
            pts = self.mpts + ([self.cur] if self.cur else [])
            p.setPen(QPen(QColor(230, 120, 0), 2, Qt.DashLine)); p.drawPolyline(QPolygonF([self.W(*q) for q in pts]))
            tot = 0.0; p.setFont(QFont("Sans", 8)); p.setPen(QColor(180, 80, 0))
            for a, b in zip(pts[:-1], pts[1:]):
                d = _snap.distance_info(a, b); tot += d["dist"]; m = self.W((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                p.drawText(m + QPointF(6, -6), f"{d['dist']:.2f} m  ∠{d['angle']:.1f}°")
            p.setFont(QFont("Sans", 9, QFont.Bold)); p.drawText(QPointF(8, 32), f"Measure: total {tot:.2f} m  (click = point, right-click/Esc = finish)")
        # marker snap ala AutoCAD
        if self.cur_snap and self.snap_on:
            mode, lab, sx, sy = self.cur_snap; c = self.W(sx, sy); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(0, 170, 60), 2))
            if mode in ("node", "end"): p.drawRect(QRectF(c.x() - 6, c.y() - 6, 12, 12))
            elif mode == "mid": p.drawPolygon(QPolygonF([c + QPointF(0, -7), c + QPointF(7, 6), c + QPointF(-7, 6)]))
            elif mode == "int": p.drawLine(c + QPointF(-6, -6), c + QPointF(6, 6)); p.drawLine(c + QPointF(-6, 6), c + QPointF(6, -6))
            else: p.drawLine(c + QPointF(-6, -6), c + QPointF(6, -6)); p.drawLine(c + QPointF(6, -6), c + QPointF(-6, 6)); p.drawLine(c + QPointF(-6, 6), c + QPointF(6, 6))
            p.setFont(QFont("Sans", 8)); tx = f"{_snap.MODE_LABEL[mode]}: {lab}"; w = p.fontMetrics().horizontalAdvance(tx) + 10
            p.setBrush(QColor(255, 255, 225)); p.setPen(QPen(QColor(120, 120, 80), 1)); p.drawRect(QRectF(c.x() + 12, c.y() + 10, w, 18))
            p.setPen(QColor(40, 40, 20)); p.drawText(QPointF(c.x() + 17, c.y() + 23), tx)
        # scale bar + skala + koordinat kursor
        mpp = 1.0 / self.s; L = _snap.nice_bar_length(mpp); px = L / mpp; y0 = self.height() - 22
        p.setPen(QPen(QColor(30, 30, 30), 2)); p.drawLine(QPointF(12, y0), QPointF(12 + px, y0)); p.drawLine(QPointF(12, y0 - 5), QPointF(12, y0 + 5)); p.drawLine(QPointF(12 + px, y0 - 5), QPointF(12 + px, y0 + 5))
        p.setFont(QFont("Sans", 8)); p.drawText(QPointF(16, y0 - 7), f"{L:g} m   |   scale ≈ 1:{self.scale_denominator():.0f}  (screen {self.dpi():.0f} dpi)")
        if self.cur:
            tx = f"X = {self.cur[0]:.3f}    Y = {self.cur[1]:.3f}" + ("   [snap]" if self.cur_snap else "")
            p.setFont(QFont("Sans", 9, QFont.Bold)); w = p.fontMetrics().horizontalAdvance(tx) + 14
            p.setBrush(QColor(255, 255, 255, 220)); p.setPen(QPen(QColor(140, 140, 140), 1)); p.drawRect(QRectF(self.width() - w - 8, self.height() - 28, w, 20))
            p.setPen(QColor(20, 20, 20)); p.drawText(QPointF(self.width() - w, self.height() - 13), tx)



def _hscroll(w):
    """Bungkus toolbar dalam scroll horizontal: window bisa dikecilkan tanpa tombol terjepit."""
    from PySide6.QtWidgets import QScrollArea, QFrame
    sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame); sa.setWidget(w)
    sa.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    sa.setFixedHeight(w.sizeHint().height() + 14); return sa


def _fit_btn(b, extra=26):
    b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text().replace("&", "")) + extra); return b


class NetworkPanel(QWidget):
    """Toolbar (skala, snap, koordinat, ukur) + NetworkView, seperti baris status AutoCAD."""
    def __init__(self, view: "NetworkView"):
        super().__init__()
        from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QComboBox, QPushButton, QLineEdit, QCheckBox, QLabel
        self.view = view; lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        from PySide6.QtWidgets import QWidget as _W
        self.bar_view = _W(); bar = QHBoxLayout(self.bar_view); bar.setContentsMargins(6, 4, 6, 4)
        bar.addWidget(QLabel("Scale 1 :"))
        self.cb = QComboBox(); self.cb.setEditable(True); self.cb.setFixedWidth(90); self.cb.addItems(["100", "200", "250", "500", "1000", "1500", "2000", "2500", "5000", "10000"])
        self.cb.lineEdit().returnPressed.connect(self._apply_scale); self.cb.activated.connect(lambda _: self._apply_scale()); bar.addWidget(self.cb)
        bf = _fit_btn(QPushButton("Fit"), 34); bf.clicked.connect(lambda: (setattr(view, "_moved", False), view.fit(), view.update(), view._emit_scale())); bar.addWidget(bf)
        bar.addSpacing(12)
        self.sn = QCheckBox("Snap (F3)"); self.sn.setChecked(True); self.sn.toggled.connect(lambda v: view.set_snap(on=v)); bar.addWidget(self.sn)
        self.mode_cb = {}
        for m, lab, on in (("node", "Node", True), ("end", "Endpoint", True), ("mid", "Midpoint", True), ("int", "Intersection", True), ("near", "Nearest", False)):
            c = QCheckBox(lab); c.setChecked(on); c.toggled.connect(self._modes); self.mode_cb[m] = c; bar.addWidget(c)
        bar.addSpacing(12)
        self.bm = _fit_btn(QPushButton("Measure")); self.bm.setCheckable(True); self.bm.toggled.connect(self._measure); bar.addWidget(self.bm)
        bar.addSpacing(12); bar.addWidget(QLabel("Go to X,Y:"))
        self.ed = QLineEdit(); self.ed.setPlaceholderText("406700, 116500"); self.ed.setFixedWidth(170); self.ed.returnPressed.connect(self._goto); bar.addWidget(self.ed)
        bar.addStretch(); self.box_view = _hscroll(self.bar_view); lay.addWidget(self.box_view)
        self.bar_edit = _W(); ebar = QHBoxLayout(self.bar_edit); ebar.setContentsMargins(6, 0, 6, 4); ebar.addWidget(QLabel("Edit:"))
        from PySide6.QtWidgets import QButtonGroup
        self.grp = QButtonGroup(self); self.grp.setExclusive(True); self.tool_btn = {}
        for key, lab, tip in (("select", "Select", "Select / double-click to edit properties"), ("region", "Region", "Drag a rectangle to select several objects"), ("pan", "Pan", "Drag to pan (no editing)"),
                              ("junction", "+ Junction", "Add a junction (manhole/chamber)"),
                              ("outfall", "+ Outfall", "Add an outfall"), ("storage", "+ Reservoir", "Add a storage/reservoir node"),
                              ("link", "+ Channel", "Draw channels between nodes (click start, then end points)"),
                              ("move", "Move", "Move a node"), ("catchment", "+ Catchment", "Draw a catchment polygon"),
                              ("catchsplit", "Split catchment", "Cut a catchment polygon into parts: click two points to define the cut line (the line is extended across the polygon)"),
                              ("catchlink", "Link catchment", "Click a catchment, then click the node or channel point where its water enters (Shift+click = add a second direction, split equally)"),
                              ("road", "+ Road", "Draw a road centreline: click the points, Enter or right-click to finish, then set the widths (road, median, sidewalk, utility ...)"),
                              ("delete", "Delete", "Delete a node, channel, catchment or road (click on the road strip)")):
            b = QPushButton(lab); b.setCheckable(True); b.setToolTip(tip); self.grp.addButton(b); self.tool_btn[key] = b
            b.toggled.connect(lambda on, k=key: on and self.set_tool(k)); ebar.addWidget(_fit_btn(b))
        self.tool_btn["select"].setChecked(True)
        ebar.addStretch(); self.box_edit = _hscroll(self.bar_edit); lay.addWidget(self.box_edit); lay.addWidget(view, 1)
        compact = "QPushButton{padding:2px 9px;min-height:20px;max-height:24px} QComboBox{min-height:20px;max-height:24px} QLineEdit{min-height:20px;max-height:24px} QCheckBox{spacing:3px}"
        for b_ in (self.bar_view, self.bar_edit):          # toolbar dipadatkan supaya canvas lebih tinggi
            b_.setStyleSheet(compact); b_.layout().setContentsMargins(6, 0, 6, 0); b_.ensurePolished()
        for box_, b_ in ((self.box_view, self.bar_view), (self.box_edit, self.bar_edit)):
            box_.setFixedHeight(b_.sizeHint().height() + 12)   # +12: ruang scrollbar horizontal bila jendela sempit
        view.scale_changed.connect(self._show_scale)

    def set_tool(self, key):
        self.view.tool = key; self.view.pending = None; self.view.poly = []; self.view.sel_node = None
        self.view.setCursor(Qt.OpenHandCursor if key == "pan" else Qt.ArrowCursor if key in ("select", "region") else Qt.CrossCursor); self.view.update(); self.view.setFocus()

    def _modes(self, *_):
        self.view.set_snap(modes=[m for m, c in self.mode_cb.items() if c.isChecked()])

    def _measure(self, on):
        self.view.measure = on; self.view.mpts = []; self.view.update(); self.view.setFocus()

    def _apply_scale(self):
        v = _snap.parse_scale(self.cb.currentText())
        if v: self.view.set_scale(v)

    def _show_scale(self, d):
        self.cb.blockSignals(True); self.cb.setEditText(f"{d:.0f}"); self.cb.blockSignals(False)

    def _goto(self):
        xy = _snap.parse_xy(self.ed.text())
        if xy: self.view.goto(*xy)
