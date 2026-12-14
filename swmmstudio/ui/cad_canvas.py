"""Kanvas gambar 2D ala AutoCAD: render, zoom/pan, osnap, ortho/polar, seleksi (window/crossing), grips, dynamic input."""
from __future__ import annotations
import math
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QTimer
from PySide6.QtGui import (QPainter, QPen, QColor, QBrush, QPainterPath, QPolygonF, QFont, QCursor, QImage, QPdfWriter, QPageSize, QPageLayout, QFontMetricsF)
from PySide6.QtWidgets import QWidget, QMenu, QApplication
from shapely.geometry import LineString, box as sbox

from ..core import cadgeom as G
from ..core.caddoc import CadDoc, Geo
from .cad_engine import Engine, REGISTRY, resolve, Prompt, CadCancel
from . import cad_cmds

BG = QColor(33, 40, 48)
LT_PATTERNS = {"DASHED": [8, 4], "DASHED2": [5, 2.5], "DASHEDX2": [16, 8], "HIDDEN": [4, 3], "HIDDEN2": [2, 1.5], "CENTER": [18, 4, 4, 4], "CENTER2": [11, 3, 3, 3], "PHANTOM": [18, 4, 4, 4, 4, 4],
               "DOT": [1, 4], "DOT2": [1, 2], "DASHDOT": [8, 4, 1, 4], "DIVIDE": [8, 4, 1, 4, 1, 4], "BORDER": [12, 4, 12, 4, 1, 4], "ACAD_ISO02W100": [12, 3], "ACAD_ISO04W100": [12, 3, 1, 3]}
OS_ALL = ["END", "MID", "CEN", "NOD", "QUA", "INT", "INS", "PER", "TAN", "NEA"]
RANK = dict(INT=0, END=1, CEN=2, NOD=2, INS=2, QUA=3, TAN=4, PER=4, MID=5, NEA=9)
OS_NAMES = dict(END="Endpoint", MID="Midpoint", CEN="Center", NOD="Node", QUA="Quadrant", INT="Intersection", INS="Insertion", PER="Perpendicular", TAN="Tangent", NEA="Nearest")


def _poly(arr):
    return QPolygonF([QPointF(float(x), float(y)) for x, y in arr])


class CadCanvas(QWidget):
    typed = Signal(str)
    status = Signal(str)
    sel_changed = Signal()
    prompt_changed = Signal(str)
    log = Signal(str)
    modes_changed = Signal()
    doc_changed = Signal()

    def __init__(self, cd: CadDoc | None = None):
        super().__init__()
        self.setMouseTracking(True); self.setFocusPolicy(Qt.StrongFocus); self.setCursor(Qt.BlankCursor); self.setMinimumSize(200, 150)
        self.cd = cd or CadDoc()
        self.sv = dict(snap=False, grid=True, ortho=False, polar=False, osnap=True, dyn=True, lwt=False, osnap_modes=set(["END", "MID", "CEN", "INT"]),
                       grid_sp=10.0, snap_sp=5.0, polar_inc=45.0, pickbox=6, apert=14, ltscale=1.0, textsize=2.5, filletrad=0.0, chamfer=(0.0, 0.0), offsetdist=10.0,
                       hatch=dict(pattern="ANSI31", scale=1.0, angle=0.0, solid=False, color=256), sides=4, dimstyle="Standard", trimmode=True, mtext_w=0.0)
        self.sysvars = self.sv
        self.cx = 0.0; self.cy = 0.0; self.scale = 4.0; self._views = []
        self.sel: set[str] = set(); self.hover = None
        self.cursor_w = (0.0, 0.0); self.raw_w = (0.0, 0.0); self.snap_hit = None; self.track = None
        self._cache = {}; self.eng = Engine(self); self.prompt: Prompt | None = None
        self.psel: list[str] = []; self.force_win = None; self.last_sel: list[str] = []; self.prev_sel: list[str] = []
        self.press = None; self.drag_win = None; self.panning = None; self.hot = None; self.hot_ghost = None
        self.dialogs = {}; self.cmd_history = []; self.clip = None; self.fence = None
        self.fit_pending = True; self.last_window = None

    # ------------------------------------------------------------------ hos engine
    def say(self, t): self.log.emit(str(t))
    def set_prompt(self, p):
        self.prompt = p; self.prompt_changed.emit(p.label() if p else "")
        if p is not None and p.kind == "select" and p.pick_first and self.sel and not self.psel and not self.eng.ovr:
            h = [x for x in self.sel if self._editable(x)]
            if h: self.psel = list(h); self.say(f"{len(h)} found"); self.eng.feed(self._take_psel())
        self.update()

    def cmd_end(self, modified):
        self.psel = []; self.hot = None
        if modified: self.cd.commit(); self.sel.clear(); self.invalidate(); self.doc_changed.emit()
        self.sel_changed.emit(); self.update()

    def invalidate(self):
        self._cache.clear(); self.sel = {h for h in self.sel if self.cd.get(h) is not None}; self.update()
    def update_view(self): self.update()

    def run_dialog(self, name, **kw):
        f = self.dialogs.get(name)
        return f(self, **kw) if f else None

    # ------------------------------------------------------------------ view
    def w2s(self, x, y): return (x - self.cx) * self.scale + self.width() / 2, self.height() / 2 - (y - self.cy) * self.scale
    def s2w(self, sx, sy): return (sx - self.width() / 2) / self.scale + self.cx, (self.height() / 2 - sy) / self.scale + self.cy

    def _push_view(self):
        self._views.append((self.cx, self.cy, self.scale)); self._views = self._views[-20:]

    def zoom_prev(self):
        if self._views: self.cx, self.cy, self.scale = self._views.pop(); self.update()

    def zoom_to(self, x0, y0, x1, y1, margin=0.06):
        self._push_view(); w = max(x1 - x0, 1e-6); h = max(y1 - y0, 1e-6)
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.scale = min(self.width() / w, self.height() / h) * (1 - margin); self.update()

    def zoom_extents(self, handles=None):
        bb = self.cd.bbox(handles)
        if bb is None: self._push_view(); self.cx = self.cy = 0.0; self.scale = 4.0; self.update(); return
        x0, y0, x1, y1 = bb
        if x1 - x0 < 1e-6 and y1 - y0 < 1e-6: x0 -= 5; x1 += 5; y0 -= 5; y1 += 5
        self.zoom_to(x0, y0, x1, y1)

    def zoom_factor(self, f, around=None):
        self._push_view()
        if around is None: around = (self.width() / 2, self.height() / 2)
        wx, wy = self.s2w(*around); self.scale = min(max(self.scale * f, 1e-5), 1e7)
        nx, ny = self.s2w(*around); self.cx += wx - nx; self.cy += wy - ny; self.update()

    def resizeEvent(self, e):
        if self.fit_pending and self.width() > 50:
            self.fit_pending = False; self.zoom_extents(); self._views.clear()

    # ------------------------------------------------------------------ cache geometri
    def geo(self, e):
        h = e.dxf.handle; c = self._cache.get(h)
        if c is None:
            g = self.cd.geometry(e); lines = g.sample_lines(48); bb = None
            xs = [l[0][:, 0] for l in lines if len(l[0])] + [np.array([p[0] for p in g.points])] * bool(g.points)
            ys = [l[0][:, 1] for l in lines if len(l[0])] + [np.array([p[1] for p in g.points])] * bool(g.points)
            tb = []
            for (x, y, hh, rot, s, ha) in g.all_texts():
                w = 0.62 * hh * max(max((len(t) for t in s.split("\n")), default=1), 1); n = s.count("\n") + 1
                co, si = math.cos(rot), math.sin(rot)
                for dx, dy in ((0, 0), (w, 0), (w, hh * n), (0, hh * n)): tb.append((x + dx * co - dy * si, y + dx * si + dy * co))
            if tb: xs.append(np.array([t[0] for t in tb])); ys.append(np.array([t[1] for t in tb]))
            if g.xlines: bb = (-1e18, -1e18, 1e18, 1e18)
            elif xs: bb = (min(float(a.min()) for a in xs), min(float(a.min()) for a in ys), max(float(a.max()) for a in xs), max(float(a.max()) for a in ys))
            c = (g, lines, bb); self._cache[h] = c
        return c

    def _editable(self, h):
        e = self.cd.get(h); return e is not None and self.cd.visible(e) and not self.cd.layer_locked(e.dxf.layer)

    def _near(self, x, y, r):
        out = []
        for e in self.cd.entities():
            if not self.cd.visible(e): continue
            bb = self.geo(e)[2]
            if bb and bb[0] - r <= x <= bb[2] + r and bb[1] - r <= y <= bb[3] + r: out.append(e)
        return out

    # ------------------------------------------------------------------ hit-test
    def _dist_entity(self, e, x, y):
        g, lines, bb = self.geo(e); best = 1e300
        for pts, _c in lines:
            if len(pts) < 2: continue
            a = pts[:-1]; b = pts[1:]; d = b - a; L2 = (d ** 2).sum(1); L2[L2 == 0] = 1e-18
            t = np.clip(((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / L2, 0, 1)
            px = a[:, 0] + t * d[:, 0]; py = a[:, 1] + t * d[:, 1]; best = min(best, float(np.min(np.hypot(px - x, py - y))))
        for (px, py) in g.points: best = min(best, math.hypot(px - x, py - y))
        for (x0, y0, dx, dy, both) in g.xlines:
            t = (x - x0) * dx + (y - y0) * dy
            if not both and t < 0: best = min(best, math.hypot(x - x0, y - y0))
            else: best = min(best, abs((x - x0) * dy - (y - y0) * dx))
        for part, _c in g.parts:
            pass
        for (tx, ty, hh, rot, s, ha) in g.all_texts():
            co, si = math.cos(-rot), math.sin(-rot); lx = (x - tx) * co - (y - ty) * si; ly = (x - tx) * si + (y - ty) * co
            w = 0.62 * hh * max(max((len(t) for t in s.split("\n")), default=1), 1); n = s.count("\n") + 1
            if -0.2 * hh <= lx <= w + 0.2 * hh and -0.3 * hh <= ly <= hh * n: best = min(best, 0.0)
        return best

    def hit(self, wx, wy, filt=None, tol_px=None):
        tol = (tol_px or self.sv["pickbox"] + 2) / self.scale; best = None; bd = tol
        for e in self._near(wx, wy, tol):
            if self.cd.layer_locked(e.dxf.layer) or (filt and not filt(e)): continue
            d = self._dist_entity(e, wx, wy)
            if d <= bd + 1e-12: best, bd = e.dxf.handle, d
        return best

    def pick_entity(self, pt, filt=None): return self.hit(pt[0], pt[1], filt)
    def shift_down(self): return bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)

    def set_doc(self, cd):
        self.cd = cd; self.sel.clear(); self._cache.clear(); self.fit_pending = False; self.zoom_extents(); self._views.clear(); self.doc_changed.emit(); self.sel_changed.emit()

    # ------------------------------------------------------------------ seleksi (host untuk engine)
    def _take_psel(self):
        out = list(self.psel); self.psel = []
        if out: self.prev_sel = self.last_sel; self.last_sel = list(out)
        return out

    def _addsel(self, hs, remove=False):
        if remove:
            for h in hs:
                if h in self.psel: self.psel.remove(h)
        else:
            for h in hs:
                if h not in self.psel: self.psel.append(h)
        self.sel = set(self.psel) | (self.sel if self.eng.prompt is None else set()); self.update()

    def select_click(self, pt, p: Prompt, remove=False):
        h = self.hit(pt[0], pt[1], p.filt)
        if h is None: self.say("Nothing selected."); return
        self._addsel([h], remove)
        self.say(f"{len(self.psel)} found")
        if p.single and self.psel: self.eng.feed(self._take_psel())

    def select_window(self, p1, p2, crossing, p: Prompt, remove=False):
        hs = self.in_window(p1, p2, crossing, p.filt); self.last_window = (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]))
        self._addsel(hs, remove); self.say(f"{len(hs)} found, {len(self.psel)} total")
        if p.single and self.psel: self.eng.feed(self._take_psel())

    def finish_select(self, p):
        out = self._take_psel(); self.sel = set(); self.update(); return out

    def select_option(self, opt, p):
        o = opt.lower()
        if o == "all": self._addsel([e.dxf.handle for e in self.cd.entities() if self._editable(e.dxf.handle) and (not p.filt or p.filt(e))]); self.say(f"{len(self.psel)} found")
        elif o == "last":
            es = [e for e in self.cd.entities() if self._editable(e.dxf.handle)]
            if es: self._addsel([es[-1].dxf.handle])
        elif o == "previous": self._addsel([h for h in self.last_sel if self.cd.get(h)])
        elif o in ("window", "crossing"): self.force_win = o; self.say(f"Specify two corners ({o}).")
        else: self.say("Option not available.")

    def in_window(self, p1, p2, crossing, filt=None):
        x0, x1 = sorted((p1[0], p2[0])); y0, y1 = sorted((p1[1], p2[1])); out = []; rect = sbox(x0, y0, x1, y1)
        for e in self.cd.entities():
            if not self._editable(e.dxf.handle) or (filt and not filt(e)): continue
            g, lines, bb = self.geo(e)
            if bb is None: continue
            if bb[2] < x0 or bb[0] > x1 or bb[3] < y0 or bb[1] > y1: continue
            inside = bb[0] >= x0 and bb[2] <= x1 and bb[1] >= y0 and bb[3] <= y1
            if not crossing:
                if inside and not g.xlines: out.append(e.dxf.handle)
                continue
            if inside: out.append(e.dxf.handle); continue
            ok = False
            for pts, _c in lines:
                if len(pts) >= 2 and rect.intersects(LineString(pts)): ok = True; break
                if len(pts) == 1 and x0 <= pts[0][0] <= x1 and y0 <= pts[0][1] <= y1: ok = True; break
            if not ok:
                for (px, py) in g.points:
                    if x0 <= px <= x1 and y0 <= py <= y1: ok = True
            if not ok and (g.all_texts() or g.xlines): ok = True
            if ok: out.append(e.dxf.handle)
        return out

    # ------------------------------------------------------------------ OSNAP
    def snap_candidates(self, wx, wy, base=None):
        r = self.sv["apert"] / self.scale; modes = self.sv["osnap_modes"] if self.sv["osnap"] else set()
        if self.eng.ovr: modes = {self.eng.ovr.upper()[:3] if self.eng.ovr != "none" else ""}
        if not modes or modes == {""}: return []
        cands = []; ents = self._near(wx, wy, r)[:80]; P = []
        for e in ents:
            t = e.dxftype(); poly = self.cd.poly_of(e) if t in ("LINE", "LWPOLYLINE", "ARC", "CIRCLE") else None
            if poly is not None:
                parts = poly.parts(); P.append((e, parts))
                if t != "CIRCLE":
                    if "END" in modes:
                        for p in parts: cands.append(("END", p.p))
                        if parts and not poly.closed: cands.append(("END", parts[-1].q))
                    if "MID" in modes:
                        for p in parts: cands.append(("MID", p.at(0.5)))
                for p in parts:
                    if p.is_arc:
                        c, rr, a0, th = p.arc()
                        if "CEN" in modes: cands.append(("CEN", c))
                        if "QUA" in modes:
                            for k in range(4):
                                a = k * math.pi / 2; rel = (a - a0) % G.TAU if th > 0 else (a0 - a) % G.TAU
                                if rel <= abs(th) + 1e-9: cands.append(("QUA", G.polar(c, a, rr)))
                        if "TAN" in modes and base is not None:
                            dd = G.d2(base, c)
                            if dd > rr:
                                a = math.acos(rr / dd); th0 = G.ang(c, base)
                                for s in (-1, 1): cands.append(("TAN", G.polar(c, th0 + s * a, rr)))
                if t == "CIRCLE" and "TAN" in modes and base is not None:
                    c = (e.dxf.center.x, e.dxf.center.y); rr = e.dxf.radius; dd = G.d2(base, c)
                    if dd > rr:
                        a = math.acos(rr / dd); th0 = G.ang(c, base)
                        for s in (-1, 1): cands.append(("TAN", G.polar(c, th0 + s * a, rr)))
                if t == "CIRCLE":
                    c = (e.dxf.center.x, e.dxf.center.y); rr = e.dxf.radius
                    if "CEN" in modes: cands.append(("CEN", c))
                    if "QUA" in modes:
                        for k in range(4): cands.append(("QUA", G.polar(c, k * math.pi / 2, rr)))
                if base is not None and "PER" in modes:
                    for p in parts:
                        if not p.is_arc:
                            tt = p.t_of(base)
                            if 0 <= tt <= 1: cands.append(("PER", p.at(tt)))
                        else:
                            c, rr, a0, th = p.arc(); tt = p.t_of(base)
                            if 0 <= tt <= 1: cands.append(("PER", p.at(tt)))
                if "NEA" in modes:
                    b = poly.closest((wx, wy))
                    if b: cands.append(("NEA", b[2]))
            elif t == "POINT" and "NOD" in modes: cands.append(("NOD", (e.dxf.location.x, e.dxf.location.y)))
            elif t in ("INSERT", "TEXT", "MTEXT") and "INS" in modes: cands.append(("INS", (e.dxf.insert.x, e.dxf.insert.y)))
            elif t in ("ELLIPSE", "SPLINE", "HATCH", "DIMENSION"):
                g, lines, _ = self.geo(e)
                if "END" in modes and t in ("ELLIPSE", "SPLINE"):
                    for pts, _c in lines[:1]:
                        if len(pts): cands.append(("END", tuple(pts[0]))); cands.append(("END", tuple(pts[-1])))
                if "NEA" in modes:
                    for pts, _c in lines:
                        if len(pts) >= 2:
                            ls = LineString(pts); from shapely.ops import nearest_points
                            q = nearest_points(ls, __import__("shapely").geometry.Point(wx, wy))[0]; cands.append(("NEA", (q.x, q.y)))
        if "INT" in modes and len(P) >= 2:
            for i in range(len(P)):
                for j in range(i + 1, len(P)):
                    for a in P[i][1]:
                        for b in P[j][1]:
                            for _ta, _tb, pt in G.intersect_parts(a, b): cands.append(("INT", pt))
        return cands

    def snap_point(self, wx, wy, base=None):
        """-> (pt, info) ; info = (mode, pt) bila kena osnap."""
        r = self.sv["apert"] / self.scale
        best = None; bd = r
        for mode, pt in self.snap_candidates(wx, wy, base):
            d = G.d2(pt, (wx, wy)) + RANK.get(mode, 5) * r * 1e-4      # titik yang sama: INT > END > CEN > QUA > MID
            if mode == "NEA": d += r * 0.5      # NEA kalah dari titik lain
            if d < bd: best, bd = (mode, pt), d
        if best: return best[1], best
        return (wx, wy), None

    # ------------------------------------------------------------------ hitung kursor
    def _base(self):
        p = self.prompt
        if p is not None:
            if p.base is not None: return p.base
            if p.kind in ("dist", "angle") and self.eng.last_point: return self.eng.last_point
        return None

    def compute_cursor(self, sx, sy):
        wx, wy = self.s2w(sx, sy); self.raw_w = (wx, wy); base = self._base(); self.track = None; info = None
        active = self.prompt is not None and self.prompt.kind in ("point", "dist", "angle", "entity", "select")
        if (active or self.hot) and self.prompt is not None and self.prompt.kind in ("point", "dist", "angle") or self.hot:
            pt, info = self.snap_point(wx, wy, base)
        elif self.prompt is None:
            pt, info = self.snap_point(wx, wy, None) if self.sel and False else ((wx, wy), None)
        else: pt = (wx, wy)
        if info is None and base is not None and (self.prompt is not None or self.hot):
            dx, dy = pt[0] - base[0], pt[1] - base[1]; L = math.hypot(dx, dy)
            if L > 1e-12:
                if self.sv["ortho"]:
                    if abs(dx) >= abs(dy): pt = (pt[0], base[1])
                    else: pt = (base[0], pt[1])
                elif self.sv["polar"]:
                    a = math.degrees(math.atan2(dy, dx)) % 360; inc = max(self.sv["polar_inc"], 1.0); k = round(a / inc) * inc
                    if abs(a - k) * math.pi / 180 * L * self.scale < 8 or abs(a - k) < 2.0:
                        pt = G.polar(base, math.radians(k), L); self.track = (base, pt, k % 360)
                elif self.sv["snap"]:
                    s = self.sv["snap_sp"]; pt = (round(pt[0] / s) * s, round(pt[1] / s) * s)
        elif info is None and self.sv["snap"]:
            s = self.sv["snap_sp"]; pt = (round(pt[0] / s) * s, round(pt[1] / s) * s)
        self.cursor_w = pt; self.snap_hit = info
        self.status.emit(f"{pt[0]:.4f}, {pt[1]:.4f}, 0.0000")

    # ------------------------------------------------------------------ mouse
    def mouseMoveEvent(self, ev):
        pos = ev.position(); sx, sy = pos.x(), pos.y()
        if self.panning:
            ox, oy = self.panning; self.cx -= (sx - ox) / self.scale; self.cy += (sy - oy) / self.scale; self.panning = (sx, sy); self.update(); return
        self.compute_cursor(sx, sy)
        if self.press and (ev.buttons() & Qt.LeftButton):
            px, py, wx0 = self.press
            if self.drag_win is None and math.hypot(sx - px, sy - py) > 4: self.drag_win = (wx0, self.cursor_w, sx >= px and not (self.force_win == "crossing") or self.force_win == "window")
            if self.drag_win: self.drag_win = (self.drag_win[0], self.raw_w, (self.s2w(px, 0)[0] <= self.raw_w[0]) if self.force_win is None else self.force_win == "window")
        if self.prompt is None and not self.hot and not self.drag_win:
            self.hover = self.hit(*self.raw_w) if not self.eng.active() else None
        self.update()

    def mousePressEvent(self, ev):
        self.setFocus(); pos = ev.position(); sx, sy = pos.x(), pos.y(); self.compute_cursor(sx, sy)
        if ev.button() == Qt.MiddleButton: self.panning = (sx, sy); return
        if ev.button() == Qt.RightButton: self._context_menu(ev.globalPosition().toPoint()); return
        if ev.button() != Qt.LeftButton: return
        p = self.prompt
        if self.hot:
            self._apply_hot(self.cursor_w); return
        if p is not None:
            if p.kind in ("point", "dist", "angle", "entity"): self.eng.on_point(self.cursor_w); return
            if p.kind == "select": self.press = (sx, sy, self.raw_w); self.drag_win = None; return
            return
        # idle: grip? lalu seleksi
        g = self._grip_at(sx, sy)
        if g is not None: self.hot = g; self.say("** STRETCH ** Specify stretch point"); self.update(); return
        self.press = (sx, sy, self.raw_w); self.drag_win = None

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MiddleButton: self.panning = None; return
        if ev.button() != Qt.LeftButton or not self.press: return
        px, py, wp = self.press; self.press = None; shift = bool(ev.modifiers() & Qt.ShiftModifier); dw = self.drag_win; self.drag_win = None
        p = self.prompt
        if p is not None and p.kind == "select":
            if dw: self.eng.on_window(dw[0], dw[1], not dw[2], remove=shift); self.force_win = None
            else: self.select_click(wp, p, remove=shift)
            return
        # idle
        if dw:
            hs = self.in_window(dw[0], dw[1], not dw[2])
            if shift: self.sel ^= set(hs)
            else: self.sel |= set(hs)
            self.sel_changed.emit()
        else:
            h = self.hit(*wp)
            if h is None:
                if not shift: self.sel.clear()
            elif shift and h in self.sel: self.sel.discard(h)
            else:
                if not shift: self.sel.clear()
                self.sel.add(h)
            self.sel_changed.emit()
        self.update()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.MiddleButton: self.zoom_extents()
        elif ev.button() == Qt.LeftButton and self.prompt is None:
            h = self.hit(*self.raw_w)
            if h:
                e = self.cd.get(h); self.sel = {h}
                if e.dxftype() in ("TEXT", "MTEXT"): self.run_command("TEXTEDIT")
                else: self.run_command("PROPERTIES")

    def wheelEvent(self, ev):
        f = 1.25 if ev.angleDelta().y() > 0 else 0.8; pos = ev.position(); self.zoom_factor(f, (pos.x(), pos.y())); self.compute_cursor(pos.x(), pos.y())

    def leaveEvent(self, ev): self.update()

    # ------------------------------------------------------------------ grips
    def grips(self, e):
        """-> [(idx, (x,y), kind)]"""
        t = e.dxftype(); out = []
        try:
            if t == "LINE": s = (e.dxf.start.x, e.dxf.start.y); en = (e.dxf.end.x, e.dxf.end.y); out = [(0, s, "v"), (1, ((s[0] + en[0]) / 2, (s[1] + en[1]) / 2), "m"), (2, en, "v")]
            elif t == "LWPOLYLINE":
                for i, v in enumerate(e.get_points("xy")): out.append((i, (v[0], v[1]), "v"))
                P = self.cd.poly_of(e); parts = P.parts()
                for i, pa in enumerate(parts): out.append((1000 + i, pa.at(0.5), "m"))
            elif t == "CIRCLE":
                c = (e.dxf.center.x, e.dxf.center.y); r = e.dxf.radius; out = [(0, c, "m")] + [(k + 1, G.polar(c, k * math.pi / 2, r), "v") for k in range(4)]
            elif t == "ARC":
                P = self.cd.poly_of(e); c = (e.dxf.center.x, e.dxf.center.y); r = e.dxf.radius; a0 = math.radians(e.dxf.start_angle); a1 = math.radians(e.dxf.end_angle); sw = (a1 - a0) % G.TAU
                out = [(0, G.polar(c, a0, r), "v"), (1, G.polar(c, a1, r), "v"), (2, G.polar(c, a0 + sw / 2, r), "m"), (3, c, "m")]
            elif t in ("TEXT", "MTEXT", "INSERT", "ATTRIB"): out = [(0, (e.dxf.insert.x, e.dxf.insert.y), "m")]
            elif t == "POINT": out = [(0, (e.dxf.location.x, e.dxf.location.y), "m")]
            elif t == "ELLIPSE": out = [(0, (e.dxf.center.x, e.dxf.center.y), "m")]
            elif t == "SPLINE":
                out = [(i, (p[0], p[1]), "v") for i, p in enumerate(e.fit_points or e.control_points)]
            elif t == "HATCH" or t == "DIMENSION":
                bb = self.geo(e)[2]
                if bb: out = [(0, ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), "m")]
        except Exception: pass
        return out

    def _grip_at(self, sx, sy):
        if len(self.sel) > 100: return None
        for h in self.sel:
            e = self.cd.get(h)
            if e is None or not self._editable(h): continue
            for idx, pt, kind in self.grips(e):
                gx, gy = self.w2s(*pt)
                if abs(gx - sx) <= 6 and abs(gy - sy) <= 6: return (h, idx, pt)
        return None

    def _apply_hot(self, pt):
        h, idx, p0 = self.hot; self.hot = None; e = self.cd.get(h)
        if e is None: return
        try: self.apply_grip(e, idx, p0, pt)
        except Exception as ex: self.say(f"Grip failed: {ex}")
        self.cd.commit(); self.invalidate(); self.doc_changed.emit(); self.sel_changed.emit()

    def apply_grip(self, e, idx, p0, pt):
        from ezdxf.math import Matrix44
        t = e.dxftype(); dx, dy = pt[0] - p0[0], pt[1] - p0[1]
        if t == "LINE":
            if idx == 0: e.dxf.start = (pt[0], pt[1], 0)
            elif idx == 2: e.dxf.end = (pt[0], pt[1], 0)
            else: e.transform(Matrix44.translate(dx, dy, 0))
        elif t == "LWPOLYLINE":
            if idx < 1000:
                pts = list(e.get_points("xyseb")); x, y, s, en, b = pts[idx]; pts[idx] = (pt[0], pt[1], s, en, b); e.set_points(pts, format="xyseb")
            else: e.transform(Matrix44.translate(dx, dy, 0))
        elif t == "CIRCLE":
            if idx == 0: e.transform(Matrix44.translate(dx, dy, 0))
            else: e.dxf.radius = max(G.d2((e.dxf.center.x, e.dxf.center.y), pt), 1e-9)
        elif t == "ARC":
            c = (e.dxf.center.x, e.dxf.center.y)
            if idx == 0: e.dxf.start_angle = math.degrees(G.ang(c, pt)) % 360
            elif idx == 1: e.dxf.end_angle = math.degrees(G.ang(c, pt)) % 360
            elif idx == 2: e.dxf.radius = max(G.d2(c, pt), 1e-9)
            else: e.transform(Matrix44.translate(dx, dy, 0))
        elif t == "SPLINE":
            fp = list(e.fit_points) if e.fit_points else None
            if fp: fp[idx] = (pt[0], pt[1], 0); e.fit_points = fp
            else: cp = list(e.control_points); cp[idx] = (pt[0], pt[1], 0); e.control_points = cp
        else: e.transform(Matrix44.translate(dx, dy, 0)); self.cd._post(e)

    # ------------------------------------------------------------------ keyboard
    def keyPressEvent(self, ev):
        k = ev.key(); m = ev.modifiers(); txt = ev.text()
        if m & Qt.ControlModifier:
            c = {Qt.Key_Z: "UNDO", Qt.Key_Y: "REDO", Qt.Key_C: "COPYCLIP", Qt.Key_X: "CUTCLIP", Qt.Key_V: "PASTECLIP", Qt.Key_A: "SELECTALL", Qt.Key_S: "QSAVE", Qt.Key_O: "OPEN", Qt.Key_N: "NEW", Qt.Key_P: "PLOT"}.get(k)
            if c:
                if self.eng.active(): self.eng.cancel(silent=True)
                self.run_command(c); return
        if k == Qt.Key_Escape:
            if self.hot: self.hot = None; self.say("*Cancel*")
            elif self.eng.active(): self.eng.cancel()
            else: self.sel.clear(); self.sel_changed.emit()
            self.press = None; self.drag_win = None; self.update(); return
        if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if self.eng.active(): self.eng.on_text("")
            elif self.eng.last: self.run_command(self.eng.last)
            return
        if k == Qt.Key_Delete and not self.eng.active() and self.sel: self.run_command("ERASE"); return
        fk = {Qt.Key_F3: "osnap", Qt.Key_F7: "grid", Qt.Key_F8: "ortho", Qt.Key_F9: "snap", Qt.Key_F10: "polar", Qt.Key_F12: "dyn"}.get(k)
        if fk: self.toggle(fk); return
        if txt and txt.isprintable() and not (m & Qt.ControlModifier): self.typed.emit(txt)

    def toggle(self, key, val=None):
        if key in ("ortho", "polar"):
            v = (not self.sv[key]) if val is None else val; self.sv[key] = v
            if v and key == "ortho": self.sv["polar"] = False
            if v and key == "polar": self.sv["ortho"] = False
        else: self.sv[key] = (not self.sv[key]) if val is None else val
        self.say(f"<{key.upper()} {'on' if self.sv[key] else 'off'}>"); self.modes_changed.emit(); self.update()

    def run_command(self, text):
        if text: self.eng.start(text)
        self.setFocus()

    def _context_menu(self, gpos):
        m = QMenu(self); eng = self.eng
        if eng.active():
            m.addAction("Enter", lambda: eng.on_text("")); m.addAction("Cancel", lambda: eng.cancel())
            if self.prompt and self.prompt.opts:
                m.addSeparator()
                for o in self.prompt.opts: m.addAction(o, lambda o=o: eng.on_text(o))
        else:
            if eng.last: m.addAction(f"Repeat {eng.last}", lambda: self.run_command(eng.last))
            m.addSeparator()
            for c in ("ERASE", "COPY", "MOVE", "ROTATE", "SCALE", "MIRROR", "PROPERTIES"):
                if self.sel: m.addAction(c.title(), lambda c=c: self.run_command(c))
            if self.sel: m.addSeparator()
            m.addAction("Select All", lambda: self.run_command("SELECTALL")); m.addAction("Paste", lambda: self.run_command("PASTECLIP"))
            m.addSeparator(); m.addAction("Zoom Extents", self.zoom_extents); m.addAction("Zoom Previous", self.zoom_prev); m.addAction("Pan (hold middle button)", lambda: None)
        m.exec(gpos)

    # ------------------------------------------------------------------ gambar
    def _pen(self, rgb, w, lt, plot=False):
        col = QColor(*rgb)
        if plot and min(rgb) > 235: col = QColor(0, 0, 0)
        pen = QPen(col); pen.setWidthF(max(1.0, w)); pen.setCapStyle(Qt.FlatCap); pen.setJoinStyle(Qt.RoundJoin)
        pat = LT_PATTERNS.get(lt)
        if pat:
            k = max(self.sv["ltscale"], 0.05) / max(pen.widthF(), 1.0); pen.setDashPattern([max(x * k, 0.2) for x in pat])
        return pen

    def paint_scene(self, p: QPainter, plot=False, selection=True):
        cd = self.cd; W, H = self.width(), self.height(); s = self.scale
        x0, y0 = self.s2w(0, H); x1, y1 = self.s2w(W, 0); margin = 2 / s
        groups: dict = {}; fills = []; texts = []; hatches = {}; pts = []; xl = []
        for e in cd.entities():
            if not cd.visible(e): continue
            g, lines, bb = self.geo(e)
            if bb is None or bb[2] < x0 - margin or bb[0] > x1 + margin or bb[3] < y0 - margin or bb[1] > y1 + margin: continue
            rgb = cd.entity_rgb(e); lt = cd.entity_linetype(e); lw = cd.entity_lineweight(e) / 25.0 if self.sv["lwt"] else 1.0
            self._collect(g, rgb, lt, lw, groups, fills, texts, hatches, pts, xl, cd, e, 0)
        for (rgb, rings) in fills:
            path = QPainterPath(); path.setFillRule(Qt.OddEvenFill)
            for r in rings:
                sc = np.column_stack([(r[:, 0] - self.cx) * s + W / 2, H / 2 - (r[:, 1] - self.cy) * s]); path.addPolygon(_poly(sc)); path.closeSubpath()
            c = QColor(*rgb); c.setAlpha(120 if not plot else 255); p.fillPath(path, QBrush(c if not (plot and min(rgb) > 235) else QColor(0, 0, 0)))
        p.setBrush(Qt.NoBrush)
        for (rgb, lt), segs in hatches.items():
            path = QPainterPath()
            for a in segs:
                sa = np.column_stack([(a[:, 0] - self.cx) * s + W / 2, H / 2 - (a[:, 1] - self.cy) * s]); path.moveTo(*sa[0]); path.lineTo(*sa[1])
            p.setPen(self._pen(rgb, 1, "", plot)); p.drawPath(path)
        for (rgb, lt, lw), arrs in groups.items():
            path = QPainterPath()
            for arr in arrs:
                sc = np.column_stack([(arr[:, 0] - self.cx) * s + W / 2, H / 2 - (arr[:, 1] - self.cy) * s]); path.addPolygon(_poly(sc))
            p.setPen(self._pen(rgb, lw, lt, plot)); p.drawPath(path)
        for (rgb, x, y) in pts:
            sx, sy = self.w2s(x, y); p.setPen(self._pen(rgb, 1, "", plot)); p.drawLine(QPointF(sx - 3, sy), QPointF(sx + 3, sy)); p.drawLine(QPointF(sx, sy - 3), QPointF(sx, sy + 3))
        for (rgb, x, y, dx, dy, both) in xl:
            sx, sy = self.w2s(x, y); L = (W + H) * 2; ddx, ddy = dx, -dy
            p.setPen(self._pen(rgb, 1, "", plot)); p.drawLine(QPointF(sx - ddx * L * (1 if both else 0), sy - ddy * L * (1 if both else 0)), QPointF(sx + ddx * L, sy + ddy * L))
        for (rgb, x, y, h, rot, s_, ha) in texts: self._draw_text(p, rgb, x, y, h, rot, s_, ha, plot)
        if selection:
            hp = QPen(QColor(120, 190, 255)); hp.setWidthF(2.0); hp.setStyle(Qt.DashLine)
            for h in list(self.sel) + ([self.hover] if self.hover and self.hover not in self.sel and self.prompt is None else []):
                e = cd.get(h)
                if e is None: continue
                g, lines, bb = self.geo(e)
                pen = QPen(hp) if h in self.sel else QPen(QColor(255, 255, 255, 140), 2.0)
                p.setPen(pen)
                for arr, _c in lines:
                    sc = np.column_stack([(arr[:, 0] - self.cx) * s + W / 2, H / 2 - (arr[:, 1] - self.cy) * s]); p.drawPolyline(_poly(sc))
                for (x, y) in g.points:
                    sx, sy = self.w2s(x, y); p.drawEllipse(QPointF(sx, sy), 5, 5)
                for (x, y, hh, rot, s_, ha) in g.all_texts():
                    sx, sy = self.w2s(x, y); p.drawRect(QRectF(sx - 2, sy - hh * s - 2, 0.62 * hh * s * max(len(s_), 1) + 4, hh * s + 4))
            if self.prompt is None and len(self.sel) <= 100:
                for h in self.sel:
                    e = cd.get(h)
                    if e is None: continue
                    for idx, pt, kind in self.grips(e):
                        gx, gy = self.w2s(*pt); hot = self.hot and self.hot[0] == h and self.hot[1] == idx
                        p.setPen(QPen(QColor(255, 255, 255), 1)); p.setBrush(QBrush(QColor(255, 80, 60) if hot else QColor(40, 110, 230) if kind == "v" else QColor(70, 160, 255))); p.drawRect(QRectF(gx - 4, gy - 4, 8, 8))

    def _collect(self, g, rgb, lt, lw, groups, fills, texts, hatches, pts, xl, cd, e, depth):
        if g.inh_color is not None and depth: rgb = g.inh_color
        for arr, closed in g.sample_lines_flat() if hasattr(g, "sample_lines_flat") else self._own_lines(g):
            if len(arr) >= 2: groups.setdefault((rgb, lt, lw), []).append(arr)
        for rings in g.fills: fills.append((rgb, rings))
        if g.hatch_lines: hatches.setdefault((rgb, lt), []).extend(g.hatch_lines)
        for (x, y, h, rot, s_, ha) in g.texts: texts.append((rgb, x, y, h, rot, s_, ha))
        for (x, y) in g.points: pts.append((rgb, x, y))
        for (x, y, dx, dy, both) in g.xlines: xl.append((rgb, x, y, dx, dy, both))
        for part, col in g.parts:
            self._collect(part, col if col else rgb, lt, lw, groups, fills, texts, hatches, pts, xl, cd, e, depth + 1)

    @staticmethod
    def _own_lines(g):
        out = list(g.lines)
        for cx, cy, r, a0, sw in g.arcs:
            n = max(8, int(abs(sw) / (2 * math.pi) * 96)); t = a0 + sw * np.linspace(0, 1, n + 1); out.append((np.column_stack([cx + r * np.cos(t), cy + r * np.sin(t)]), False))
        for cx, cy, r in g.circles:
            t = np.linspace(0, 2 * math.pi, 97); out.append((np.column_stack([cx + r * np.cos(t), cy + r * np.sin(t)]), True))
        return out

    def _draw_text(self, p, rgb, x, y, h, rot, s, ha, plot):
        px = h * self.scale
        if px < 2.5:
            return
        sx, sy = self.w2s(x, y); p.save(); p.translate(sx, sy); p.rotate(-math.degrees(rot))
        col = QColor(*rgb)
        if plot and min(rgb) > 235: col = QColor(0, 0, 0)
        p.setPen(col); f = QFont("Sans"); f.setPixelSize(max(int(px * 0.9), 3)); p.setFont(f); fm = QFontMetricsF(f)
        lines = s.split("\n"); lh = px * 1.15
        for i, ln in enumerate(lines):
            w = fm.horizontalAdvance(ln); dx = 0.0
            if ha in (1, 4) or ha in (102, 105, 108): dx = -w / 2
            elif ha in (2, 3) or ha in (103, 106, 109): dx = -w
            dy = 0.0 if ha < 100 else (px if ha in (101, 102, 103) else px / 2 if ha in (104, 105, 106) else 0)
            if ha in (4, 5): dy = px * 0.35
            p.drawText(QPointF(dx, i * lh + dy if ha >= 100 else -(len(lines) - 1 - i) * lh + dy - 0), ln) if False else p.drawText(QPointF(dx, i * lh + dy - (0 if ha >= 100 else 0)), ln)
        p.restore()

    # ------------------------------------------------------------------ preview / ghost
    def _ghost_items(self, pt):
        p = self.prompt; items = []
        if p is None: return items
        if p.preview is not None:
            try: items = p.preview(pt) or []
            except Exception: items = []
        elif p.rubber and p.kind in ("point", "dist", "angle") and p.base is not None: items = [("line", p.base, pt)]
        elif p.kind in ("dist", "angle") and self.eng.last_point and p.base is None and p.rubber: items = [("line", self.eng.last_point, pt)]
        return items

    def _draw_items(self, p, items, col=QColor(255, 255, 255, 200)):
        pen = QPen(col); pen.setStyle(Qt.DashLine); pen.setWidthF(1.0); p.setPen(pen); p.setBrush(Qt.NoBrush); s = self.scale; H = self.height(); W = self.width()
        for it in items:
            k = it[0]
            if k == "line": a = self.w2s(*it[1]); b = self.w2s(*it[2]); p.drawLine(QPointF(*a), QPointF(*b))
            elif k == "poly":
                arr = np.array(it[1], float)
                if len(arr) >= 2:
                    sc = np.column_stack([(arr[:, 0] - self.cx) * s + W / 2, H / 2 - (arr[:, 1] - self.cy) * s]); poly = _poly(sc)
                    p.drawPolygon(poly) if (len(it) > 2 and it[2]) else p.drawPolyline(poly)
            elif k == "circle": c = self.w2s(*it[1]); r = it[2] * s; p.drawEllipse(QPointF(*c), r, r)
            elif k == "arc":
                c, r, a0, sw = it[1], it[2], it[3], it[4]; n = max(8, int(abs(sw) / (2 * math.pi) * 96)); t = a0 + sw * np.linspace(0, 1, n + 1)
                arr = np.column_stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)]); sc = np.column_stack([(arr[:, 0] - self.cx) * s + W / 2, H / 2 - (arr[:, 1] - self.cy) * s]); p.drawPolyline(_poly(sc))
            elif k == "ents":
                hs, m = it[1], it[2]
                for h in hs:
                    e = self.cd.get(h)
                    if e is None: continue
                    for arr, _c in self.geo(e)[1]:
                        if len(arr) < 2: continue
                        a = np.column_stack([arr, np.zeros(len(arr)), np.ones(len(arr))]); mm = np.array(m.get_row(0)[:4] + m.get_row(1)[:4] + m.get_row(2)[:4] + m.get_row(3)[:4]).reshape(4, 4)
                        q = a @ mm; sc = np.column_stack([(q[:, 0] - self.cx) * s + W / 2, H / 2 - (q[:, 1] - self.cy) * s]); p.drawPolyline(_poly(sc))
            elif k == "text":
                sx, sy = self.w2s(*it[1]); p.save(); p.translate(sx, sy); p.rotate(-math.degrees(it[4] if len(it) > 4 else 0)); f = QFont("Sans"); f.setPixelSize(max(int(it[2] * s), 4)); p.setFont(f); p.drawText(QPointF(0, 0), it[3]); p.restore()
            elif k == "rect":
                a = self.w2s(*it[1]); b = self.w2s(*it[2]); p.drawRect(QRectF(QPointF(*a), QPointF(*b)).normalized())

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing, False); p.fillRect(self.rect(), BG); W, H = self.width(), self.height()
        # grid
        if self.sv["grid"]:
            sp = self.sv["grid_sp"]; px = sp * self.scale
            while px < 8 and sp < 1e9: sp *= 5 if int(round(math.log10(sp) * 1000)) % 1000 < 5 else 2; px = sp * self.scale
            x0, y0 = self.s2w(0, H); x1, y1 = self.s2w(W, 0)
            if (x1 - x0) / sp < 400 and (y1 - y0) / sp < 400:
                p.setPen(QPen(QColor(70, 80, 92), 1)); xs = np.arange(math.floor(x0 / sp) * sp, x1 + sp, sp); ys = np.arange(math.floor(y0 / sp) * sp, y1 + sp, sp)
                for x in xs:
                    sx = (x - self.cx) * self.scale + W / 2
                    for y in ys: p.drawPoint(QPointF(sx, H / 2 - (y - self.cy) * self.scale))
        # sumbu
        ox, oy = self.w2s(0, 0)
        if 0 <= ox <= W: p.setPen(QPen(QColor(120, 50, 50), 1)); p.drawLine(QPointF(ox, 0), QPointF(ox, H))
        if 0 <= oy <= H: p.setPen(QPen(QColor(50, 120, 50), 1)); p.drawLine(QPointF(0, oy), QPointF(W, oy))
        self.paint_scene(p)
        # preview
        pt = self.cursor_w; items = self._ghost_items(pt) if self.prompt is not None else []
        if self.hot:
            h, idx, p0 = self.hot; e = self.cd.get(h)
            items = [("line", p0, pt)]
        if items: self._draw_items(p, items)
        # window selection
        if self.drag_win:
            a, b, win = self.drag_win; sa = self.w2s(*a); sb = self.w2s(*b); r = QRectF(QPointF(*sa), QPointF(*sb)).normalized()
            col = QColor(90, 150, 255, 60) if win else QColor(90, 255, 130, 60); p.fillRect(r, col); pen = QPen(QColor(200, 220, 255) if win else QColor(160, 255, 180)); pen.setStyle(Qt.SolidLine if win else Qt.DashLine); p.setPen(pen); p.drawRect(r)
        # polar tracking
        if self.track:
            b, q, ang = self.track; pen = QPen(QColor(120, 255, 160)); pen.setStyle(Qt.DotLine); p.setPen(pen); a = self.w2s(*b); L = G.unit((q[0] - b[0], q[1] - b[1])); far = (b[0] + L[0] * 1e6 / self.scale * 0.01 * self.width(), b[1] + L[1] * 1e6 / self.scale * 0.01 * self.width())
            p.drawLine(QPointF(*a), QPointF(*self.w2s(*far)))
        # osnap marker
        if self.snap_hit:
            mode, q = self.snap_hit; sx, sy = self.w2s(*q); pen = QPen(QColor(255, 235, 60), 2); p.setPen(pen); p.setBrush(Qt.NoBrush)
            if mode == "END": p.drawRect(QRectF(sx - 5, sy - 5, 10, 10))
            elif mode == "MID": p.drawPolygon(QPolygonF([QPointF(sx - 6, sy + 5), QPointF(sx + 6, sy + 5), QPointF(sx, sy - 6)]))
            elif mode == "CEN": p.drawEllipse(QPointF(sx, sy), 5, 5)
            elif mode == "INT": p.drawLine(QPointF(sx - 5, sy - 5), QPointF(sx + 5, sy + 5)); p.drawLine(QPointF(sx - 5, sy + 5), QPointF(sx + 5, sy - 5))
            elif mode == "QUA": p.drawPolygon(QPolygonF([QPointF(sx, sy - 6), QPointF(sx + 6, sy), QPointF(sx, sy + 6), QPointF(sx - 6, sy)]))
            elif mode == "NOD": p.drawEllipse(QPointF(sx, sy), 4, 4); p.drawLine(QPointF(sx - 4, sy - 4), QPointF(sx + 4, sy + 4)); p.drawLine(QPointF(sx - 4, sy + 4), QPointF(sx + 4, sy - 4))
            elif mode == "PER": p.drawLine(QPointF(sx - 5, sy + 5), QPointF(sx - 5, sy - 5)); p.drawLine(QPointF(sx - 5, sy + 5), QPointF(sx + 5, sy + 5)); p.drawRect(QRectF(sx - 5, sy, 5, 5))
            elif mode == "TAN": p.drawEllipse(QPointF(sx, sy), 4, 4); p.drawLine(QPointF(sx - 6, sy - 6), QPointF(sx + 6, sy - 6))
            elif mode == "NEA": p.drawLine(QPointF(sx - 5, sy - 5), QPointF(sx + 5, sy + 5)); p.drawLine(QPointF(sx - 5, sy + 5), QPointF(sx + 5, sy - 5)); p.drawLine(QPointF(sx - 5, sy - 5), QPointF(sx + 5, sy - 5)); p.drawLine(QPointF(sx - 5, sy + 5), QPointF(sx + 5, sy + 5))
            else: p.drawRect(QRectF(sx - 5, sy - 5, 10, 10))
            p.setPen(QColor(255, 235, 60)); p.drawText(QPointF(sx + 10, sy + 18), OS_NAMES.get(mode, mode))
        # crosshair
        sx, sy = self.w2s(*self.cursor_w); sel_mode = self.prompt is not None and self.prompt.kind in ("select", "entity")
        if self.underMouse() or True:
            p.setPen(QPen(QColor(255, 255, 255), 1))
            if not sel_mode and not (self.prompt is None and not self.hot):
                p.drawLine(QPointF(sx - 40, sy), QPointF(sx + 40, sy)); p.drawLine(QPointF(sx, sy - 40), QPointF(sx, sy + 40))
            elif self.prompt is None: p.drawLine(QPointF(sx - 40, sy), QPointF(sx + 40, sy)); p.drawLine(QPointF(sx, sy - 40), QPointF(sx, sy + 40))
            pb = self.sv["pickbox"]
            if sel_mode or self.prompt is None: p.drawRect(QRectF(sx - pb, sy - pb, 2 * pb, 2 * pb))
        # dynamic input
        if self.sv["dyn"] and self.prompt is not None:
            base = self._base(); lab = self.prompt.label()
            if base is not None and self.prompt.kind in ("point", "dist", "angle"):
                dx, dy = self.cursor_w[0] - base[0], self.cursor_w[1] - base[1]; txt = f"{math.hypot(dx, dy):.3f} < {math.degrees(math.atan2(dy, dx)) % 360:.1f}°"
            elif self.prompt.kind == "point": txt = f"{self.cursor_w[0]:.3f}, {self.cursor_w[1]:.3f}"
            else: txt = ""
            lines = [l for l in (lab, txt) if l]
            if lines:
                f = QFont("Sans", 9); p.setFont(f); fm = QFontMetricsF(f); w = max(fm.horizontalAdvance(l) for l in lines) + 10; h = len(lines) * 16 + 6
                r = QRectF(sx + 16, sy + 16, w, h)
                if r.right() > W: r.moveRight(sx - 16)
                if r.bottom() > H: r.moveBottom(sy - 16)
                p.fillRect(r, QColor(40, 40, 40, 220)); p.setPen(QColor(200, 200, 200)); p.drawRect(r)
                for i, l in enumerate(lines): p.drawText(QPointF(r.x() + 5, r.y() + 16 + i * 16), l)
        # UCS icon
        p.setPen(QPen(QColor(220, 60, 60), 2)); p.drawLine(QPointF(30, H - 30), QPointF(60, H - 30)); p.setPen(QPen(QColor(60, 200, 60), 2)); p.drawLine(QPointF(30, H - 30), QPointF(30, H - 60))
        p.setPen(QColor(220, 220, 220)); p.drawText(QPointF(62, H - 26), "X"); p.drawText(QPointF(26, H - 64), "Y")
        p.end()

    # ------------------------------------------------------------------ ekspor
    def render_to_image(self, w=1600, h=1000, white=True, handles=None):
        old = (self.cx, self.cy, self.scale, self.width, self.height)
        bb = self.cd.bbox(handles) or (0, 0, 10, 10); x0, y0, x1, y1 = bb; dx = max(x1 - x0, 1e-6); dy = max(y1 - y0, 1e-6)
        img = QImage(w, h, QImage.Format_ARGB32); img.fill(QColor(255, 255, 255) if white else BG)
        self.width = lambda: w; self.height = lambda: h
        try:
            self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2; self.scale = min(w / dx, h / dy) * 0.94
            p = QPainter(img); p.setRenderHint(QPainter.Antialiasing, True); self.paint_scene(p, plot=white, selection=False); p.end()
        finally:
            self.cx, self.cy, self.scale = old[0], old[1], old[2]; del self.width; del self.height
        return img

    def export_pdf(self, path, white=True):
        from PySide6.QtCore import QMarginsF
        bb = self.cd.bbox() or (0, 0, 10, 10); dx = bb[2] - bb[0]; dy = bb[3] - bb[1]
        pw = QPdfWriter(path); pw.setPageSize(QPageSize(QPageSize.A3)); pw.setPageOrientation(QPageLayout.Landscape if dx >= dy else QPageLayout.Portrait); pw.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
        r = pw.pageLayout().paintRectPixels(pw.resolution()); w, h = r.width(), r.height()
        old = (self.cx, self.cy, self.scale); self.width = lambda: w; self.height = lambda: h
        try:
            self.cx, self.cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2; self.scale = min(w / max(dx, 1e-6), h / max(dy, 1e-6)) * 0.96
            p = QPainter(pw); self.paint_scene(p, plot=True, selection=False); p.end()
        finally:
            self.cx, self.cy, self.scale = old; del self.width; del self.height
