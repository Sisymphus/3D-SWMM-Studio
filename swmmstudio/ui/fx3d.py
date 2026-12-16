"""Efek animasi di tampilan 3D: hujan (mengikuti hyetograph) dan partikel aliran di dalam saluran (mengikuti debit / kecepatan hasil simulasi).
Digambar sebagai overlay QPainter, jadi jalan di renderer OpenGL maupun software."""
from __future__ import annotations
import numpy as np
from PySide6.QtCore import Qt, QPointF, QLineF
from PySide6.QtGui import QColor, QPen, QPolygonF

_RNG = np.random.RandomState(7)
_SEED = _RNG.rand(1400, 2)


def _rain_series(o):
    inp = o.win.inp
    if inp is None: return None
    key = id(inp)
    if getattr(o, "_rain_key", None) != key:
        from ..core import rain
        try: o._rain = rain.series(inp)
        except Exception: o._rain = None
        o._rain_key = key
    return o._rain


def paint_rain(c, p):
    o = c.o; th = getattr(o.win, "anim_t_h", None)
    if th is None or not o.has_frame: return
    s = _rain_series(o)
    if not s: return
    from ..core import rain
    i = rain.intensity_at(s, th); imax = max(s[1]) or 1.0
    txt = f"Rain {i:g} {s[3]}" if i > 0 else "No rain"; fm = p.fontMetrics(); tw = fm.horizontalAdvance(txt) + 14
    p.setBrush(QColor(20, 40, 80, 200)); p.setPen(Qt.NoPen); p.drawRoundedRect(8, c.height() - 28, tw, 20, 4, 4); p.setPen(QColor(255, 255, 255)); p.drawText(QPointF(15, c.height() - 13), txt)
    if i <= 0: return
    f = min(1.0, i / imax); n = int(150 + 1250 * f); W, H = c.width(), c.height(); ph = o.win.net_view.flow_phase * 0.25
    p.fillRect(0, 0, W, H, QColor(20, 35, 70, int(18 + 40 * f)))
    ln = 12 + 16 * f; sx = -0.22 * ln; pts = _SEED[:n]
    ys = ((pts[:, 1] + ph) % 1.0) * (H + ln) - ln; xs = (pts[:, 0] * (W + 80) + ((pts[:, 1] + ph) % 1.0) * 0 ) - 20
    pen = QPen(QColor(170, 205, 245, 150), 1.2); p.setPen(pen)
    p.drawLines([QLineF(float(x), float(y), float(x + sx), float(y + ln)) for x, y in zip(xs, ys)])


def _chan_cache(o):
    sc = o.scene
    if sc is None: return []
    if getattr(sc, "_fx", None) is None:
        out = []
        for ch in sc.chan:
            P3 = ch["P3"]; seg = np.hypot(*np.diff(P3[:, :2], axis=0).T); L = float(seg.sum())
            if L < 1e-6: continue
            out.append((ch, P3, ch["cum"], L, int(np.clip(round(L / 6.0), 1, 30))))
        sc._fx = out
    return sc._fx


def paint_particles(c, p):
    o = c.o; w = o.win
    if not o.has_frame or o._frame is None or w.result is None or not o.show_water: return
    smp = w.anim_sample(o._frame)
    if smp is None: return
    depth, head, flow, vel = smp; r = w.result; nidx = {n: i for i, n in enumerate(r.node_names)}; lidx = {n: i for i, n in enumerate(r.link_names)}
    z0 = o.c0[2]; ph = w.net_view.flow_phase; pts = []; fast = []
    for ch, P3, cum, L, n in _chan_cache(o):
        li = lidx.get(ch["name"]); iu, idn = nidx.get(ch["up"]), nidx.get(ch["dn"])
        if li is None or iu is None or idn is None: continue
        q = float(flow[li]); v = abs(float(vel[li]))
        if abs(q) < 1e-4: continue
        s = (np.arange(n) / n + ph * 1.4 * max(v, 0.3) / L) % 1.0
        if q < 0: s = 1.0 - s
        x = np.interp(s, cum, P3[:, 0]); y = np.interp(s, cum, P3[:, 1]); zb = np.interp(s, cum, P3[:, 2])
        hu, hd = head[iu] - z0, head[idn] - z0; d = np.clip(hu + (hd - hu) * s - zb, 0.0, ch["hfull"])
        ok = d > 0.02
        if not ok.any(): continue
        xyz = np.column_stack([x, y, zb + d * 0.92])[ok]; pts.append(xyz); fast.append(np.full(len(xyz), v))
    if not pts: return
    A = np.vstack(pts); vv = np.concatenate(fast); sx, sy, zc = c.project(c.V(A)); ok = zc > 0.05
    sx, sy, vv = sx[ok], sy[ok], vv[ok]
    for lo, hi, col, wd in ((0, 1.5, QColor(190, 230, 255, 220), 2.6), (1.5, 3.5, QColor(255, 255, 255, 235), 3.0), (3.5, 1e9, QColor(255, 235, 150, 240), 3.4)):
        m = (vv >= lo) & (vv < hi)
        if m.any(): pen = QPen(col, wd); pen.setCapStyle(Qt.RoundCap); p.setPen(pen); p.drawPoints(QPolygonF([QPointF(float(a), float(b)) for a, b in zip(sx[m], sy[m])]))


def paint(c, p):
    o = c.o
    if getattr(o, "particles_on", True):
        try: paint_particles(c, p)
        except Exception as ex: print("flow particles:", ex)
    if getattr(o, "rain_on", True):
        try: paint_rain(c, p)
        except Exception as ex: print("rain:", ex)
