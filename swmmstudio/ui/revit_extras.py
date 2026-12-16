"""Fitur ala Revit: Family schedule (sort / filter / CSV), Color-by-parameter + Phase, Section callout (potongan ROW + saluran pada stasiun jalan)."""
from __future__ import annotations
import csv, math
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QComboBox, QListWidget, QListWidgetItem,
                               QFileDialog, QAbstractItemView, QWidget, QDoubleSpinBox)
from ..core import families as FM, row_sections as RS, xs as XSM

PHASES = ("New", "Existing", "Demolished")
PARAMS = ["Channel type", "Raise type", "Phase", "Size (B x H)", "Width", "Height", "ROW class", "Road", "Clash"]
_PAL = ["#1f77b4", "#e6550d", "#2ca02c", "#9467bd", "#8c564b", "#d62728", "#17becf", "#bcbd22", "#e377c2", "#7f7f7f"]


def link_params(w):
    """-> {link: {parametername: value}} untuk semua saluran (bukan port reservoir)."""
    from ..core.reservoir import virtual_links
    inp, road = w.inp, w.road; xs = {r[0]: r for r in inp.rows("XSECTIONS")}; virt = virtual_links(inp); out = {}
    clash = {}
    for l, k, _a in getattr(w.net_view, "row_clash_rows", []): clash.setdefault(l, set()).add(k)
    for l in inp.conduits():
        if l in virt or l not in xs: continue
        x = xs[l]; fo = road.fam_of.get(l, {}); pl = road.placements.get(l); rd = road.roads.get(pl.road) if pl else None
        try: H, B, nb = float(x[2]), float(x[3]), (int(float(x[6])) if len(x) > 6 else 1)
        except ValueError: continue
        out[l] = {"Channel type": fo.get("Channel", "-"), "Raise type": fo.get("Raise", "-"), "Phase": fo.get("Phase", "New"), "Size (B x H)": f"{B:g} x {H:g}" + (f" x{nb}" if nb > 1 else ""),
                  "Width": f"{B * nb:g}", "Height": f"{H:g}", "ROW class": rd.row_runs[0][2] if rd and rd.row_runs else "-", "Road": pl.road if pl else "-", "Clash": "+".join(sorted(clash.get(l, []))) or "-"}
    return out


class ScheduleDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Family schedule"); self.resize(980, 560); self.P = link_params(win)
        self.flt = QLineEdit(); self.flt.setPlaceholderText("Filter (any column), e.g. OVER, ROW 50, Precast, Demolished"); self.flt.textChanged.connect(self.fill)
        self.tb = QTableWidget(0, len(PARAMS) + 1); self.tb.setHorizontalHeaderLabels(["Channel"] + PARAMS); self.tb.setSortingEnabled(True); self.tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tb.horizontalHeader().setStretchLastSection(True); self.tb.cellDoubleClicked.connect(self.go)
        b = QPushButton("Save CSV…"); b.clicked.connect(self.save)
        v = QVBoxLayout(self); v.addWidget(self.flt); v.addWidget(self.tb, 1); v.addWidget(b); self.fill()

    def fill(self):
        q = self.flt.text().lower().strip(); rows = [(l, p) for l, p in self.P.items() if not q or q in (l + " " + " ".join(p.values())).lower()]
        self.tb.setSortingEnabled(False); self.tb.setRowCount(len(rows))
        for i, (l, p) in enumerate(rows):
            for j, v in enumerate([l] + [p[k] for k in PARAMS]):
                it = QTableWidgetItem(); it.setData(Qt.DisplayRole, float(v) if PARAMS[j - 1] in ("Width", "Height") and j else v); self.tb.setItem(i, j, it)
        self.tb.setSortingEnabled(True); self.setWindowTitle(f"Family schedule - {len(rows)} channels")

    def go(self, r, c):
        n = self.tb.item(r, 0).text(); nv = self.win.net_view
        if n in nv.links:
            pts = nv.links[n]; xs, ys = [p[0] for p in pts], [p[1] for p in pts]; m = max(max(xs) - min(xs), max(ys) - min(ys), 20) * 0.6
            nv.fit_rect(min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m); nv.set_selected(n); nv.update()

    def save(self):
        p = QFileDialog.getSaveFileName(self, "Save", "family_schedule.csv", "CSV (*.csv)")[0]
        if not p: return
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["Channel"] + PARAMS)
            for r in range(self.tb.rowCount()): w.writerow([self.tb.item(r, c).text() for c in range(self.tb.columnCount())])


class ColorByDialog(QDialog):
    """Warnai saluran menurut parameter; centang nilai = filter (yang tidak dicentang jadi abu-abu). Phase bisa diatur untuk saluran terpilih."""
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Color by parameter / phase"); self.resize(380, 520); self.P = link_params(win)
        self.cb = QComboBox(); self.cb.addItems(PARAMS); self.lst = QListWidget(); self.cb.currentIndexChanged.connect(self.fill)
        bp = QPushButton("Apply colors"); bp.clicked.connect(self.apply); br = QPushButton("Reset colors"); br.clicked.connect(self.reset)
        self.ph = QComboBox(); self.ph.addItems(PHASES); bs = QPushButton("Set phase of selected channels"); bs.clicked.connect(self.set_phase)
        v = QVBoxLayout(self); v.addWidget(QLabel("Color by:")); v.addWidget(self.cb); v.addWidget(self.lst, 1)
        h = QHBoxLayout(); h.addWidget(bp); h.addWidget(br); v.addLayout(h); h2 = QHBoxLayout(); h2.addWidget(self.ph); h2.addWidget(bs); v.addLayout(h2); self.fill()

    def vals(self): return sorted({p[self.cb.currentText()] for p in self.P.values()})

    def fill(self):
        self.lst.clear()
        for i, val in enumerate(self.vals()):
            it = QListWidgetItem(f"{val}   [{sum(1 for p in self.P.values() if p[self.cb.currentText()] == val)}]"); it.setData(Qt.UserRole, val); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked); it.setBackground(QColor(_PAL[i % len(_PAL)] + "40")); self.lst.addItem(it)

    def apply(self):
        k = self.cb.currentText(); vals = self.vals(); col = {v: QColor(_PAL[i % len(_PAL)]) for i, v in enumerate(vals)}
        on = {self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count()) if self.lst.item(i).checkState() == Qt.Checked}; nv = self.win.net_view
        nv.link_rgb = {l: ((col[p[k]].red(), col[p[k]].green(), col[p[k]].blue(), 1) if p[k] in on else (200, 200, 200, 1)) for l, p in self.P.items()}
        nv.legend_box = (f"Color by: {k}", [(col[v], v) for v in vals if v in on]); nv.update()

    def reset(self): nv = self.win.net_view; nv.link_rgb = {}; nv.legend_box = None; nv.update()

    def set_phase(self):
        w = self.win; sel = sorted(set(getattr(w.net_view, "sel_links", ()) or ([w.net_view.sel] if w.net_view.sel in w.conduits else [])))
        for l in sel: w.road.fam_of.setdefault(l, {})["Phase"] = self.ph.currentText()
        w.dirty = True; self.P = link_params(w); self.fill(); w.statusBar().showMessage(f"Phase {self.ph.currentText()} set on {len(sel)} channel(s)")


def draw_channel(p, X, Z, d, labels=True, fs=8):
    """Penampang saluran sebenarnya: U precast (dinding tirus + siku dalam), peninggian cor di atasnya, pasir urug, lantai kerja; nb barrel berdampingan."""
    from PySide6.QtGui import QPolygonF
    wo = d["B"] + 2 * d["tw"]; x0 = d["off"] - wo * d["nb"] / 2; bed, tw, tt, tb, hn = d["bed"], d["tw"], d["tt"], d["tb"], d["hn"]; zb, zt = bed - tb, bed + d["Hu"]
    P = lambda pts: QPolygonF([QPointF(X(x), Z(z)) for x, z in pts])
    for i in range(d["nb"]):
        xl = x0 + i * wo; xr = xl + wo
        if d["bd"] > 0: p.setPen(Qt.NoPen); p.setBrush(QColor("#c8b27a")); p.drawPolygon(P([(xl - 0.1, zb - d["bd"]), (xr + 0.1, zb - d["bd"]), (xr + 0.1, zb), (xl - 0.1, zb)]))
        if d["lean"] > 0: p.setPen(Qt.NoPen); p.setBrush(QColor("#9a9a9a")); p.drawPolygon(P([(xl - 0.1, zb - d["lean"]), (xr + 0.1, zb - d["lean"]), (xr + 0.1, zb), (xl - 0.1, zb)]))
        u = [(xl, zb), (xr, zb), (xr, zt), (xr - tt, zt), (xr - tw, bed + hn), (xr - tw - hn, bed), (xl + tw + hn, bed), (xl + tw, bed + hn), (xl + tt, zt), (xl, zt)]
        p.setPen(QPen(QColor("#ffd400"), 1.6)); p.setBrush(QColor(220, 40, 40)); p.drawPolygon(P(u))
        if d["ext"] > 1e-6:
            te = d["te"]; p.setBrush(QColor(255, 140, 0)); p.setPen(QPen(QColor("#ffd400"), 1.6))
            p.drawPolygon(P([(xl, zt), (xl + te, zt), (xl + te, zt + d["ext"]), (xl, zt + d["ext"])])); p.drawPolygon(P([(xr - te, zt), (xr, zt), (xr, zt + d["ext"]), (xr - te, zt + d["ext"])]))
    if labels:
        p.setFont(QFont("Sans", fs, QFont.Bold)); p.setPen(QColor("#6dff6d")); p.drawText(QPointF(X(x0), Z(d["top"] + 0.05) - 5), f"{d['name']}  {d['unit'] or d['kind']}" + (f" x{d['nb']}" if d["nb"] > 1 else ""))


class _Detail(QWidget):
    """Detail saluran skala besar: dinding, pelat dasar, siku, peninggian, pasir urug, lantai kerja + dimensi."""
    def __init__(self): super().__init__(); self.d = None; self.setMinimumSize(900, 300)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor("#101010")); d = self.d
        if not d: p.setPen(QColor("white")); p.drawText(self.rect(), Qt.AlignCenter, "No channel cut at this station"); return
        wo = d["B"] + 2 * d["tw"]; tot = wo * d["nb"]; zlo = d["bed"] - d["tb"] - max(d["bd"], d["lean"]) - 0.2; zhi = d["top"] + 0.5
        s = min((self.width() - 380) / (tot + 0.4), (self.height() - 70) / (zhi - zlo)); ox = 40 - (d["off"] - tot / 2 - 0.2) * s
        X = lambda x: ox + x * s; Z = lambda z: 20 + (zhi - z) * s; draw_channel(p, X, Z, d, labels=False)
        p.setFont(QFont("Sans", 9)); p.setPen(QColor("#6dff6d")); x = X(d["off"] + tot / 2) + 120; y = 28
        rows = [f"{d['name']}   {d['unit'] or d['kind']}  ({d['kind']})", f"inner width B = {d['B'] * 1000:.0f} mm   barrels = {d['nb']}", f"wall t = {d['tw'] * 1000:.0f} (base) / {d['tt'] * 1000:.0f} (top) mm",
                f"base slab = {d['tb'] * 1000:.0f} mm   haunch = {d['hn'] * 1000:.0f} mm", f"precast height = {d['Hu'] * 1000:.0f} mm", f"added wall (cast) = {d['ext'] * 1000:.0f} mm  t = {d['te'] * 1000:.0f} mm",
                f"total height = {(d['Hu'] + d['ext']) * 1000:.0f} mm", f"bedding sand = {d['bd'] * 1000:.0f} mm   lean concrete = {d['lean'] * 1000:.0f} mm", f"bed EL {d['bed']:.2f}   top EL {d['top']:.2f}  (rel. sidewalk level)"]
        for r in rows: p.drawText(QPointF(x, y), r); y += 20
        xl = d["off"] - tot / 2; p.setPen(QPen(QColor("#bbb"), 1)); p.setFont(QFont("Sans", 9))
        yb = Z(d["bed"] + 0.35); xi0, xi1 = X(xl + d["tw"]), X(xl + d["tw"] + d["B"])                                # lebar dalam
        p.drawLine(QPointF(xi0, yb), QPointF(xi1, yb)); p.setPen(QColor("white")); p.drawText(QRectF(xi0, yb - 16, xi1 - xi0, 14), Qt.AlignCenter, f"B {d['B'] * 1000:.0f}"); p.setPen(QPen(QColor("#bbb"), 1))
        xh = X(xl) - 14; p.drawLine(QPointF(xh, Z(d["bed"] - d["tb"])), QPointF(xh, Z(d["bed"] + d["Hu"] + d["ext"])))        # tinggi total
        p.save(); p.translate(xh - 6, Z(d["bed"] + (d["Hu"] + d["ext"]) / 2)); p.rotate(-90); p.setPen(QColor("white")); p.drawText(QRectF(-60, -4, 120, 14), Qt.AlignCenter, f"H {(d['Hu'] + d['ext']) * 1000:.0f}"); p.restore()
        for zz, lab in ((d["bed"], f"bed {d['bed']:.2f}"), (d["top"], f"top {d['top']:.2f}")):                          # garis elevasi
            p.setPen(QPen(QColor("#6dff6d"), 1, Qt.DashLine)); p.drawLine(QPointF(X(xl) - 10, Z(zz)), QPointF(X(xl + tot) + 24, Z(zz))); p.drawText(QPointF(X(xl + tot) + 28, Z(zz) + 4), lab)
        p.setPen(QPen(QColor("#bbb"), 1)); yy = Z(d["bed"] - d["tb"] - max(d["bd"], d["lean"])) + 14
        p.drawLine(QPointF(X(xl), yy), QPointF(X(xl + tot), yy)); p.drawText(QPointF(X(xl + tot / 2) - 20, yy + 14), f"{tot * 1000:.0f}")


class _Cut(QWidget):
    """Potongan ROW ala gambar 'TAMPAK JALAN': tanah berarsir, profil jalan / median / kanstin / saluran, tiang lampu, rantai dimensi (mm).
    Lebar strip dan elevasi saluran = data model; profil tanah (kemiringan melintang jalan, median turun 0.25, kanstin +0.15) bersifat skematik."""
    def __init__(self): super().__init__(); self.strips, self.chans, self.title, self.slope, self.side_z, self.kslope = [], [], "", 0.02, {}, {}; self.setMinimumSize(900, 300)

    def _profile(self):
        """-> [(x, z)] muka tanah kiri -> kanan (m). Trotoar / kanstin / strip saluran sejajar (rata) dengan puncak saluran S; tepi aspal S-0.15; aspal naik ke crown; median sedikit turun; slope utility naik ke luar."""
        out = []
        for sg in (1, -1):
            side = sorted([t for t in self.strips if (t[0] >= -1e-9) == (sg > 0)], key=lambda t: abs(t[0] + t[1]) / 2)
            S = self.side_z.get(sg, 0.0); wa = sum(b - a for a, b, k, _c in side if k == "ASPAL"); sl = self.kslope.get((sg, "ASPAL"), self.slope * 100) / 100.0; crown = S - 0.15 + wa * sl
            for a, b, k, _c in side:
                near, far = (a, b) if sg > 0 else (b, a)
                if k == "MEDIAN": z0 = z1 = crown - 0.1
                elif k == "ASPAL": z0, z1 = crown, S - 0.15
                elif k in ("SLOPE TAMAN UTILITY",): z0, z1 = S, S + 0.4
                else: z0 = z1 = S
                out += [(near, z0), (far, z1)]
        return sorted(out)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor("#101010")); d = self.d
        if not d: p.setPen(QColor("white")); p.drawText(self.rect(), Qt.AlignCenter, "No channel cut at this station"); return
        wo = d["B"] + 2 * d["tw"]; tot = wo * d["nb"]; zlo = d["bed"] - d["tb"] - max(d["bd"], d["lean"]) - 0.2; zhi = d["top"] + 0.5
        s = min((self.width() - 380) / (tot + 0.4), (self.height() - 70) / (zhi - zlo)); ox = 40 - (d["off"] - tot / 2 - 0.2) * s
        X = lambda x: ox + x * s; Z = lambda z: 20 + (zhi - z) * s; draw_channel(p, X, Z, d, labels=False)
        p.setFont(QFont("Sans", 9)); p.setPen(QColor("#6dff6d")); x = X(d["off"] + tot / 2) + 120; y = 28
        rows = [f"{d['name']}   {d['unit'] or d['kind']}  ({d['kind']})", f"inner width B = {d['B'] * 1000:.0f} mm   barrels = {d['nb']}", f"wall t = {d['tw'] * 1000:.0f} (base) / {d['tt'] * 1000:.0f} (top) mm",
                f"base slab = {d['tb'] * 1000:.0f} mm   haunch = {d['hn'] * 1000:.0f} mm", f"precast height = {d['Hu'] * 1000:.0f} mm", f"added wall (cast) = {d['ext'] * 1000:.0f} mm  t = {d['te'] * 1000:.0f} mm",
                f"total height = {(d['Hu'] + d['ext']) * 1000:.0f} mm", f"bedding sand = {d['bd'] * 1000:.0f} mm   lean concrete = {d['lean'] * 1000:.0f} mm", f"bed EL {d['bed']:.2f}   top EL {d['top']:.2f}  (rel. sidewalk level)"]
        for r in rows: p.drawText(QPointF(x, y), r); y += 20
        xl = d["off"] - tot / 2; p.setPen(QPen(QColor("#bbb"), 1)); p.setFont(QFont("Sans", 9))
        yb = Z(d["bed"] + 0.35); xi0, xi1 = X(xl + d["tw"]), X(xl + d["tw"] + d["B"])                                # lebar dalam
        p.drawLine(QPointF(xi0, yb), QPointF(xi1, yb)); p.setPen(QColor("white")); p.drawText(QRectF(xi0, yb - 16, xi1 - xi0, 14), Qt.AlignCenter, f"B {d['B'] * 1000:.0f}"); p.setPen(QPen(QColor("#bbb"), 1))
        xh = X(xl) - 14; p.drawLine(QPointF(xh, Z(d["bed"] - d["tb"])), QPointF(xh, Z(d["bed"] + d["Hu"] + d["ext"])))        # tinggi total
        p.save(); p.translate(xh - 6, Z(d["bed"] + (d["Hu"] + d["ext"]) / 2)); p.rotate(-90); p.setPen(QColor("white")); p.drawText(QRectF(-60, -4, 120, 14), Qt.AlignCenter, f"H {(d['Hu'] + d['ext']) * 1000:.0f}"); p.restore()
        for zz, lab in ((d["bed"], f"bed {d['bed']:.2f}"), (d["top"], f"top {d['top']:.2f}")):                          # garis elevasi
            p.setPen(QPen(QColor("#6dff6d"), 1, Qt.DashLine)); p.drawLine(QPointF(X(xl) - 10, Z(zz)), QPointF(X(xl + tot) + 24, Z(zz))); p.drawText(QPointF(X(xl + tot) + 28, Z(zz) + 4), lab)
        p.setPen(QPen(QColor("#bbb"), 1)); yy = Z(d["bed"] - d["tb"] - max(d["bd"], d["lean"])) + 14
        p.drawLine(QPointF(X(xl), yy), QPointF(X(xl + tot), yy)); p.drawText(QPointF(X(xl + tot / 2) - 20, yy + 14), f"{tot * 1000:.0f}")


class _Cut(QWidget):
    """Potongan ROW ala gambar 'TAMPAK JALAN': tanah berarsir, profil jalan / median / kanstin / saluran, tiang lampu, rantai dimensi (mm).
    Lebar strip dan elevasi saluran = data model; profil tanah (kemiringan melintang jalan, median turun 0.25, kanstin +0.15) bersifat skematik."""
    def __init__(self): super().__init__(); self.strips, self.chans, self.title, self.slope, self.side_z, self.kslope = [], [], "", 0.02, {}, {}; self.setMinimumSize(900, 300)

    def _profile(self):
        """-> [(x, z)] garis muka tanah dari kiri ke kanan (m, relatif crown)."""
        pts = []
        for a, b, k, _c in sorted(self.strips):
            left = a < 0
            if k == "ASPAL":
                za = 0.0 if left and b > -1e-9 else None
            pts.append((a, b, k))
        out = []; edge = {}
        for sg in (-1, 1):
            side = sorted([t for t in pts if (t[0] >= -1e-9) == (sg > 0)], key=lambda t: t[0] if sg > 0 else -t[1])
            z = 0.0
            for a, b, k in side:
                near, far = (a, b) if sg > 0 else (b, a)
                if k == "MEDIAN": z0 = z1 = -0.25
                elif k == "ASPAL": z0, z1 = z, z - abs(b - a) * self.slope
                elif k in ("KANSTIN", "PAVING BLOCK", "TROTOAR", "BAHU"): z0 = z1 = z + (0.15 if k == "KANSTIN" else 0.0)
                elif k == "SALURAN": z0 = z1 = z
                elif k in ("SLOPE TAMAN UTILITY", "UTILITY"): z0, z1 = z, z + 0.4
                else: z0 = z1 = z
                out += [(near, z0), (far, z1)]; z = z1
        return sorted(out)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor("#101010"))
        if not self.strips: p.setPen(QColor("white")); p.drawText(self.rect(), Qt.AlignCenter, "No section"); return
        x0, x1 = min(a for a, *_ in self.strips), max(b for _, b, *_ in self.strips); prof = self._profile()
        zs = [z for c in self.chans for z in (c['bed'] - c['tb'] - c['bd'], c['top'])] + [z for _, z in prof]; zmin, zmax = min(zs) - 1.0, max(zs) + 9.5
        W, H = self.width() - 60, self.height() - 150; s = min(W / (x1 - x0), H / (zmax - zmin)); X = lambda x: 30 + (x - x0) * s; Z = lambda z: 15 + (zmax - z) * s; yb = Z(zmin)
        from PySide6.QtGui import QPolygonF
        poly = QPolygonF([QPointF(X(x), Z(z)) for x, z in prof] + [QPointF(X(prof[-1][0]), yb), QPointF(X(prof[0][0]), yb)])
        p.setPen(Qt.NoPen); p.setBrush(QBrush(QColor(150, 150, 150), Qt.BDiagPattern)); p.drawPolygon(poly)
        p.setPen(QPen(QColor("#e8e8e8"), 1.4)); p.drawPolyline(QPolygonF([QPointF(X(x), Z(z)) for x, z in prof]))
        for a, b, kind, col in self.strips:                                   # pita warna tipis di muka tanah
            za = min(z for x, z in prof if a - 1e-6 <= x <= b + 1e-6) if prof else 0; p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawRect(QRectF(X(a), Z(za) - 3, (b - a) * s, 3))
        for a, b, kind, col in self.strips:                                   # kemiringan melintang jalan (i %) + turun total
            if kind == "ASPAL":
                sg = 1 if a >= 0 else -1; i = self.kslope.get((sg, "ASPAL"), self.slope * 100); xm = (a + b) / 2
                zin = min(z for x, z in prof if abs(x - (a if sg > 0 else b)) < 0.05 and True) if prof else 0
                p.setPen(QColor("#ffb347")); p.setFont(QFont("Sans", 8, QFont.Bold)); p.drawText(QPointF(X(xm) - 48, Z(max(z for x, z in prof if a - 1e-6 <= x <= b + 1e-6)) - 8), f"i = {i:g}%  (drop {abs(b - a) * i * 10:.0f} mm)")
        for d in self.chans:                                                  # galian: tanah tidak boleh menutup saluran
            tot = (d['B'] + 2 * d['tw']) * d['nb']; zl = d['bed'] - d['tb'] - max(d['bd'], d['lean']); p.setPen(Qt.NoPen); p.setBrush(QColor('#101010'))
            p.drawRect(QRectF(X(d['off'] - tot / 2 - 0.1), Z(d['top'] + 0.02), (tot + 0.2) * s, (d['top'] + 0.02 - zl) * s))
        for d in self.chans: draw_channel(p, X, Z, d)
        for a, b, kind, col in self.strips:                                   # tiang lampu di tepi dalam strip saluran
            if kind == "SALURAN":
                px = X(a if a < 0 else b); gz = min(z for x, z in prof if abs(x - (a if a < 0 else b)) < 0.05) if prof else 0
                p.setPen(QPen(QColor("#ffee00"), 3)); p.drawLine(QPointF(px, Z(gz)), QPointF(px, Z(gz + 8.0)))
        p.setPen(QPen(QColor("#777"), 1, Qt.DashDotLine)); p.drawLine(X(0), 8, X(0), yb + 20)
        yd = yb + 18; p.setFont(QFont("Sans", 7)); p.setPen(QPen(QColor("#bbb"), 1))                 # rantai dimensi (mm)
        for row, groups in enumerate(([(a, b) for a, b, *_ in self.strips], [(x0, 0.0), (0.0, x1)], [(x0, x1)])):
            y = yd + row * 15; p.drawLine(QPointF(X(groups[0][0]), y), QPointF(X(groups[-1][1]), y))
            for a, b in groups:
                p.drawLine(QPointF(X(a), y - 4), QPointF(X(a), y + 4)); p.drawLine(QPointF(X(b), y - 4), QPointF(X(b), y + 4))
                if (b - a) * s > 22: p.setPen(QColor("#6dff6d")); p.drawText(QRectF(X(a), y - 12, (b - a) * s, 11), Qt.AlignCenter, f"{(b - a) * 1000:.0f}"); p.setPen(QPen(QColor("#bbb"), 1))
        p.setFont(QFont("Sans", 11, QFont.Bold)); p.setPen(QColor("#ff2020")); p.drawText(QPointF(30, self.height() - 14), self.title)
        p.setFont(QFont("Sans", 7)); p.setPen(QColor("#999")); p.drawText(QPointF(self.width() - 330, self.height() - 14), "widths + channel EL = model data; ground profile is schematic")


class CalloutDialog(QDialog):
    """Potongan melintang ROW (skala sebenarnya, lebar tiap strip) + saluran yang terpotong pada stasiun jalan."""
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Section callout"); self.resize(980, 860); self.cut = _Cut(); self.det = _Detail(); self.chsel = QComboBox(); self.chsel.currentIndexChanged.connect(self._pick)
        self.rd = QComboBox(); self.rd.addItems(list(win.road.roads)); self.st = QDoubleSpinBox(); self.st.setRange(0, 1e6); self.st.setDecimals(1); self.st.setSingleStep(10); self.st.setSuffix(" m")
        self.info = QLabel(""); h = QHBoxLayout(); h.addWidget(QLabel("Road")); h.addWidget(self.rd); h.addWidget(QLabel("Station")); h.addWidget(self.st); h.addStretch()
        v = QVBoxLayout(self); h.addWidget(QLabel("Channel detail")); h.addWidget(self.chsel); v.addLayout(h); v.addWidget(self.cut, 3); v.addWidget(self.det, 3); v.addWidget(self.info)
        self.rd.currentIndexChanged.connect(self.draw); self.st.valueChanged.connect(self.draw); self.draw()

    def _pick(self, *_):
        n = self.chsel.currentText(); self.det.d = next((d for d in self.cut.chans if d["name"] == n), None); self.det.update()

    def draw(self):
        from shapely.geometry import LineString
        w = self.win; r = w.road.roads.get(self.rd.currentText())
        if r is None or len(r.centerline) < 2: return
        ls = LineString([tuple(p) for p in r.centerline]); s = min(max(self.st.value(), 0.0), ls.length); a, b = ls.interpolate(max(s - 1, 0)), ls.interpolate(min(s + 1, ls.length))
        tx, ty = b.x - a.x, b.y - a.y; n = math.hypot(tx, ty) or 1.0; nx, ny = -ty / n, tx / n; c = ls.interpolate(s)
        cls = next((k for d0, d1, k in r.row_runs if d0 <= s <= d1), r.row_runs[0][2] if r.row_runs else "ROW 32")
        x = XSM.XS.from_dict(w.road.xs[cls]) if cls in w.road.xs else XSM.from_template(cls); colors = XSM.COLORS; strips = []
        for side, sg in (("L", 1), ("R", -1)):
            o = 0.0
            for k, wd, *_ in x.half(side):
                wd = float(wd)
                if wd <= 0: continue
                strips.append((o * sg if sg > 0 else -(o + wd), (o + wd) * sg if sg > 0 else -o, k, colors.get(k, "#999"))); o += wd
        strips = [(min(a_, b_), max(a_, b_), k, col) for a_, b_, k, col in strips]
        R = x.half_width("L") + x.half_width("R"); cut = LineString([(c.x + nx * R, c.y + ny * R), (c.x - nx * R, c.y - ny * R)]); chans = []
        from ..core import edit
        xs = {q[0]: q for q in w.inp.rows("XSECTIONS")}; nodes = w.inp.nodes()
        z0c = 0.0
        for l, cd in w.inp.conduits().items():
            if l not in xs or cd.from_node not in nodes or cd.to_node not in nodes: continue
            A, Bn = nodes[cd.from_node], nodes[cd.to_node]; seg = LineString([(A.x, A.y), (Bn.x, Bn.y)]); i = seg.intersection(cut)
            if i.is_empty or i.geom_type != "Point": continue
            t = seg.project(i) / (seg.length or 1.0); bu, bd, tu, td = edit.link_tops(w.inp, l); off = (i.x - c.x) * nx + (i.y - c.y) * ny
            try: B = float(xs[l][3]) * (int(float(xs[l][6])) if len(xs[l]) > 6 else 1)
            except ValueError: continue
            from ..core import section as SC, precast as PC
            from ..core.design import link_barrels
            bed, top = bu + (bd - bu) * t, tu + (td - tu) * t; B1 = float(xs[l][3]); nb = link_barrels(w.inp).get(l, 1); sec = SC.get(w.road, l, B1); m = PC.match(B1); hh = top - bed
            Hu = min(hh, m[2]) if (sec.kind == "precast" and m) else hh
            chans.append(dict(name=l, off=off, B=B1, nb=nb, bed=bed, top=top, Hu=Hu, ext=max(0.0, hh - Hu), tw=sec.t_wall, tt=sec.t_top or sec.t_wall, tb=sec.t_base, hn=sec.haunch,
                              te=sec.t_ext, bd=sec.bedding, lean=sec.lean, kind=sec.kind, unit=m[0] if m else ""))
        if chans:                                                            # datum = rata-rata puncak saluran: trotoar rata dengan saluran
            z0c = sum(d["top"] for d in chans) / len(chans)
            for d in chans: d["bed"] -= z0c; d["top"] -= z0c
        self.cut.side_z = {sg: (min([d["top"] for d in chans if (d["off"] >= 0) == (sg > 0)] or [0.0])) for sg in (1, -1)}
        self.cut.kslope = {(1 if side == 'L' else -1, k): float(st[2]) for side in ('L', 'R') for st in x.half(side) for k in [st[0]] if k == 'ASPAL' and len(st) > 2 and st[2]}; self.cut.title = f"TAMPAK JALAN {cls}"; self.cut.slope = r.cross_slope; self.cut.strips = strips; self.cut.chans = chans
        self.chsel.blockSignals(True); self.chsel.clear(); [self.chsel.addItem(d["name"]) for d in chans]; self.chsel.blockSignals(False); self._pick()
        self.cut.update(); self.info.setText(f"{r.name}  sta {s:.1f}  {cls}  total {R:g} m   |   elevations relative to sidewalk level = channel top EL {z0c:.2f} m   |   {len(chans)} channel(s) cut"); self.cut.update()
