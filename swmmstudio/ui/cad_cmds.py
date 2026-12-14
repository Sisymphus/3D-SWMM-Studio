"""Perintah GAMBAR (Draw) + anotasi ala AutoCAD.  Daftar perintah & alias ada di decorator @command."""
from __future__ import annotations
import math
import numpy as np
from ezdxf.math import Matrix44, Vec3
from ..core import cadgeom as G
from ..core.caddoc import hatch_pattern_lines
from .cad_engine import command, CadCancel

PI = math.pi


# ------------------------------------------------------------------ util
def circ3(a, b, c):
    ax, ay = a; bx, by = b; cx, cy = c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12: return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return (ux, uy), math.hypot(ax - ux, ay - uy)


def arc_3p(a, b, c):
    """-> (center, r, a_start, sweep) CCW+/- yang melewati a,b,c (urut)."""
    r = circ3(a, b, c)
    if r is None: return None
    ctr, rad = r; a0 = G.ang(ctr, a); a1 = G.ang(ctr, b); a2 = G.ang(ctr, c)
    ccw = (a1 - a0) % G.TAU < (a2 - a0) % G.TAU
    sw = (a2 - a0) % G.TAU if ccw else -((a0 - a2) % G.TAU)
    return ctr, rad, a0, sw


def add_arc_geom(c, ctr, r, a0, sw):
    s, e = (a0, a0 + sw) if sw >= 0 else (a0 + sw, a0)
    return c.msp.add_arc(ctr, r, math.degrees(s) % 360, math.degrees(e) % 360, dxfattribs=c.doc.attribs())


def add_poly(c, verts, closed=False, widths=None):
    """verts [(x,y,bulge)] -> LWPOLYLINE"""
    pl = c.msp.add_lwpolyline([(x, y, (widths or (0, 0))[0], (widths or (0, 0))[1], b) for x, y, b in verts], format="xyseb", close=closed, dxfattribs=c.doc.attribs())
    return pl


def arc_items(ctr, r, a0, sw): return ("arc", ctr, r, a0, sw)


# ------------------------------------------------------------------ DRAW
@command("LINE", "L", cat="Draw")
def cmd_line(c):
    p1 = yield from c.point("Specify first point:", rubber=False)
    if p1 is None:
        if c.eng.last_point is None: return
        p1 = c.eng.last_point
    pts = [p1]; made = []
    while True:
        opts = ["Undo"] + (["Close"] if len(made) >= 2 else [])
        p = yield from c.point("Specify next point or", base=pts[-1], opts=opts)
        if p is None: break
        if p == "Undo":
            if made: e = made.pop(); c.msp.delete_entity(e); pts.pop(); c.changed()
            continue
        if p == "Close":
            made.append(c.msp.add_line((*pts[-1], 0), (*pts[0], 0), dxfattribs=c.doc.attribs())); c.changed(); break
        made.append(c.msp.add_line((*pts[-1], 0), (*p, 0), dxfattribs=c.doc.attribs())); pts.append(p); c.changed()


@command("XLINE", "XL", cat="Draw")
def cmd_xline(c):
    while True:
        p = yield from c.point("Specify a point or", opts=["Hor", "Ver", "Ang", "Bisect", "Offset"], rubber=False)
        if p is None: return
        if p == "Hor" or p == "Ver":
            q = yield from c.point("Specify through point:", rubber=False)
            if q is None: return
            c.msp.add_xline((*q, 0), (1, 0, 0) if p == "Hor" else (0, 1, 0), dxfattribs=c.doc.attribs())
        elif p == "Ang":
            a = yield from c.angle("Enter angle of xline (0) in degrees:", default=0.0)
            if a is None: return
            q = yield from c.point("Specify through point:", rubber=False)
            if q is None: return
            c.msp.add_xline((*q, 0), (math.cos(a), math.sin(a), 0), dxfattribs=c.doc.attribs())
        elif p == "Bisect":
            v = yield from c.point("Specify angle vertex point:", rubber=False)
            if v is None: return
            s = yield from c.point("Specify angle start point:", base=v)
            if s is None: return
            e = yield from c.point("Specify angle end point:", base=v)
            if e is None: return
            a = (G.ang(v, s) + G.ang(v, e)) / 2
            if abs(((G.ang(v, e) - G.ang(v, s) + PI) % G.TAU) - PI) > PI / 2 + 1e-9 and False: a += PI
            c.msp.add_xline((*v, 0), (math.cos(a), math.sin(a), 0), dxfattribs=c.doc.attribs())
        elif p == "Offset":
            d = yield from c.dist("Specify offset distance:", default=c.sysvar("offsetdist"))
            if d is None: return
            r = yield from c.entity("Select a line object:", filt=lambda e: e.dxftype() in ("LINE", "XLINE"))
            if r is None: return
            if isinstance(r, str): continue
            e = c.doc.get(r[0]); s = Vec3(e.dxf.start) if e.dxftype() == "LINE" else Vec3(e.dxf.start)
            dv = (Vec3(e.dxf.end) - s).normalize() if e.dxftype() == "LINE" else Vec3(e.dxf.unit_vector)
            side = yield from c.point("Specify side to offset:")
            if side is None: return
            nl = (-dv.y, dv.x); sgn = 1 if ((side[0] - s.x) * nl[0] + (side[1] - s.y) * nl[1]) >= 0 else -1
            c.msp.add_xline((s.x + nl[0] * d * sgn, s.y + nl[1] * d * sgn, 0), (dv.x, dv.y, 0), dxfattribs=c.doc.attribs())
        else:
            q = yield from c.point("Specify through point:", base=p)
            if q is None: return
            d = G.unit((q[0] - p[0], q[1] - p[1])); c.msp.add_xline((*p, 0), (d[0], d[1], 0), dxfattribs=c.doc.attribs())
        c.changed()


@command("RAY", cat="Draw")
def cmd_ray(c):
    s = yield from c.point("Specify start point:", rubber=False)
    if s is None: return
    while True:
        q = yield from c.point("Specify through point:", base=s)
        if q is None: return
        d = G.unit((q[0] - s[0], q[1] - s[1])); c.msp.add_ray((*s, 0), (d[0], d[1], 0), dxfattribs=c.doc.attribs()); c.changed()


@command("PLINE", "PL", cat="Draw")
def cmd_pline(c):
    p0 = yield from c.point("Specify start point:", rubber=False)
    if p0 is None: return
    V = [[p0[0], p0[1], 0.0, 0.0, 0.0]]       # x,y,start_w,end_w,bulge
    arc_mode = False; wid = (0.0, 0.0); theta = None; ent = None; undo_stack = []

    def redraw(closed=False):
        nonlocal ent
        if ent is not None and ent.is_alive: c.msp.delete_entity(ent)
        ent = None
        if len(V) >= 2:
            ent = c.msp.add_lwpolyline([tuple(v) for v in V], format="xyseb", close=closed, dxfattribs=c.doc.attribs()); c.changed()

    def tangent_bulge(a, b, th):
        phi = G.ang(a, b); sw = 2 * ((phi - th + PI) % G.TAU - PI)
        if abs(sw) < 1e-9: return 0.0, th
        if abs(sw) > 2 * PI - 1e-6: sw = math.copysign(2 * PI - 1e-3, sw)
        return math.tan(sw / 4), th + sw

    while True:
        last = (V[-1][0], V[-1][1])
        if not arc_mode:
            opts = ["Arc", "Length", "Undo", "Width"] + (["Close"] if len(V) > 2 else [])
        else:
            opts = ["Line", "Undo", "Width"] + (["CLose"] if len(V) > 2 else [])
        def prev(pt, arc=arc_mode, last=last, th=theta):
            if not arc or th is None:
                items = [("line", last, pt)]
            else:
                b, _ = tangent_bulge(last, pt, th)
                if abs(b) < 1e-9: items = [("line", last, pt)]
                else:
                    cc, r, a0, sw = G.Part(last, pt, b).arc(); items = [("arc", cc, r, a0, sw)]
            return items
        p = yield from c.point("Specify next point or", base=last, opts=opts, preview=prev)
        if p is None: break
        if p == "Arc": arc_mode = True; continue
        if p == "Line": arc_mode = False; continue
        if p == "Width":
            w0 = yield from c.dist("Specify starting width:", default=wid[0])
            if w0 is None: continue
            w1 = yield from c.dist("Specify ending width:", default=w0)
            wid = (w0, w0 if w1 is None else w1); continue
        if p == "Length":
            ln = yield from c.dist("Specify length of line:")
            if ln is None or theta is None and len(V) < 2 and False: continue
            th = theta if theta is not None else 0.0
            p = G.polar(last, th, ln)
        if p in ("Close", "CLose"):
            if arc_mode and theta is not None:
                V[-1][4], _ = tangent_bulge(last, (V[0][0], V[0][1]), theta)
            redraw(True); return
        if p == "Undo":
            if len(V) > 1:
                V.pop(); V[-1][4] = 0.0; theta = undo_stack.pop() if undo_stack else None; redraw()
            continue
        # titik baru
        V[-1][2], V[-1][3] = wid
        if arc_mode:
            th_in = theta if theta is not None else G.ang(last, p)
            b, th_out = tangent_bulge(last, p, th_in); V[-1][4] = b; undo_stack.append(theta); theta = th_out if abs(b) > 1e-9 else G.ang(last, p)
        else:
            V[-1][4] = 0.0; undo_stack.append(theta); theta = G.ang(last, p)
        V.append([p[0], p[1], wid[0], wid[1], 0.0]); redraw()


@command("POLYGON", "POL", cat="Draw")
def cmd_polygon(c):
    n = yield from c.integer("Enter number of sides", default=c.sysvar("sides", 4))
    if n is None: return
    n = max(3, min(1024, int(n))); c.h.sv["sides"] = n
    ctr = yield from c.point("Specify center of polygon or", opts=["Edge"], rubber=False)
    if ctr is None: return
    if ctr == "Edge":
        a = yield from c.point("Specify first endpoint of edge:", rubber=False)
        if a is None: return
        b = yield from c.point("Specify second endpoint of edge:", base=a)
        if b is None: return
        L = G.d2(a, b); R = L / (2 * math.sin(PI / n)); th0 = G.ang(a, b); cen = G.polar(G.polar(a, th0, L / 2), th0 + PI / 2, R * math.cos(PI / n))
        verts = [(*G.polar(cen, th0 - PI / 2 - PI / n + 2 * PI * k / n + PI / n * 0, R), 0.0) for k in range(n)]
        # sisi pertama a->b: susun ulang agar mulai dari a
        pts = [G.polar(cen, G.ang(cen, a) + 2 * PI * k / n, R) for k in range(n)]
        add_poly(c, [(x, y, 0.0) for x, y in pts], True); c.changed(); return
    mode = yield from c.keyword("Enter an option [Inscribed in circle/Circumscribed about circle]", ["Inscribed", "Circumscribed"], default="Inscribed")
    insc = mode in (None, "Inscribed")

    def mk(pt):
        r = G.d2(ctr, pt); a = G.ang(ctr, pt)
        if not insc: r = r / math.cos(PI / n); a -= PI / n
        return [G.polar(ctr, a + 2 * PI * k / n, r) for k in range(n)]
    pt = yield from c.point("Specify radius of circle:", base=ctr, preview=lambda q: [("poly", mk(q), True), ("line", ctr, q)])
    if pt is None or isinstance(pt, str): return
    add_poly(c, [(x, y, 0.0) for x, y in mk(pt)], True); c.changed()


@command("RECTANG", "REC", "RECTANGLE", cat="Draw")
def cmd_rect(c):
    fil = 0.0; cham = None; wid = 0.0
    while True:
        p1 = yield from c.point("Specify first corner point or", opts=["Chamfer", "Fillet", "Width"], rubber=False)
        if p1 == "Fillet":
            v = yield from c.dist("Specify fillet radius for rectangles:", default=fil)
            fil = v or 0.0; cham = None; continue
        if p1 == "Chamfer":
            d1 = yield from c.dist("Specify first chamfer distance:", default=0.0); d2_ = yield from c.dist("Specify second chamfer distance:", default=d1)
            cham = (d1 or 0.0, d2_ if d2_ is not None else (d1 or 0.0)); fil = 0.0; continue
        if p1 == "Width":
            v = yield from c.dist("Specify line width for rectangles:", default=wid); wid = v or 0.0; continue
        break
    if p1 is None: return

    def corners(q): return [(p1[0], p1[1]), (q[0], p1[1]), (q[0], q[1]), (p1[0], q[1])]
    def build(q):
        P = G.Poly([(x, y, 0.0) for x, y in corners(q)], True)
        if fil > 0 or cham: P, _ok, _f = G.fillet_poly(P, fil, cham)
        return P
    while True:
        q = yield from c.point("Specify other corner point or", base=p1, opts=["Area", "Dimensions", "Rotation"], preview=lambda q: [("poly", G.flatten(build(q)), True)])
        if q is None: return
        if q == "Dimensions":
            w = yield from c.dist("Specify length for rectangles:", default=10.0); h = yield from c.dist("Specify width for rectangles:", default=10.0)
            if w is None or h is None: return
            q2 = yield from c.point("Specify other corner point or [Dimensions]:", base=p1)
            if q2 is None or isinstance(q2, str): return
            q = (p1[0] + math.copysign(w, q2[0] - p1[0]), p1[1] + math.copysign(h, q2[1] - p1[1]))
        elif isinstance(q, str): continue
        break
    P = build(q); ent = add_poly(c, [(x, y, b) for x, y, b in P.v], True, widths=(wid, wid)); c.changed()


@command("CIRCLE", "C", cat="Draw")
def cmd_circle(c):
    p = yield from c.point("Specify center point for circle or", opts=["3P", "2P", "Ttr"], rubber=False)
    if p is None: return
    if p == "3P":
        a = yield from c.point("Specify first point on circle:", rubber=False)
        if a is None: return
        b = yield from c.point("Specify second point on circle:", base=a)
        if b is None: return
        d = yield from c.point("Specify third point on circle:", base=b, preview=lambda q: ([("circle", *circ3(a, b, q))] if circ3(a, b, q) else []))
        if d is None: return
        r = circ3(a, b, d)
        if not r: c.say("Points are collinear."); return
        c.msp.add_circle(r[0], r[1], dxfattribs=c.doc.attribs()); c.changed(); return
    if p == "2P":
        a = yield from c.point("Specify first end point of circle's diameter:", rubber=False)
        if a is None: return
        b = yield from c.point("Specify second end point of circle's diameter:", base=a, preview=lambda q: [("circle", ((a[0] + q[0]) / 2, (a[1] + q[1]) / 2), G.d2(a, q) / 2)])
        if b is None: return
        c.msp.add_circle(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), G.d2(a, b) / 2, dxfattribs=c.doc.attribs()); c.changed(); return
    if p == "Ttr":
        flt = lambda e: e.dxftype() in ("LINE", "CIRCLE", "ARC", "LWPOLYLINE")
        r1 = yield from c.entity("Specify point on object for first tangent of circle:", filt=flt)
        if r1 is None or isinstance(r1, str): return
        r2 = yield from c.entity("Specify point on object for second tangent of circle:", filt=flt)
        if r2 is None or isinstance(r2, str): return
        rad = yield from c.dist("Specify radius of circle:", default=c.sysvar("offsetdist"))
        if rad is None: return
        res = ttr_circle(c, r1, r2, rad)
        if res is None: c.say("Circle does not exist."); return
        c.msp.add_circle(res, rad, dxfattribs=c.doc.attribs()); c.changed(); return
    ctr = p; last = c.sysvar("circ_r", 5.0)
    r = yield from c.dist("Specify radius of circle or", base=ctr, opts=["Diameter"], default=last, preview=lambda q: [("circle", ctr, G.d2(ctr, q))])
    if r is None: return
    if r == "Diameter":
        d = yield from c.dist("Specify diameter of circle:", base=ctr, default=last * 2, preview=lambda q: [("circle", ctr, G.d2(ctr, q) / 2)])
        if d is None: return
        r = d / 2
    c.h.sv["circ_r"] = r; c.msp.add_circle(ctr, r, dxfattribs=c.doc.attribs()); c.changed()


def _tan_curves(c, h, pt, r):
    """lokus pusat lingkaran radius r yang menyinggung entity h: daftar Part (garis ext panjang / busur)."""
    e = c.doc.get(h); P = c.doc.poly_of(e); out = []
    for pa in P.parts():
        if not pa.is_arc:
            dv = G.unit(G.sub(pa.q, pa.p)); nl = (-dv[1], dv[0])
            for sg in (1, -1):
                s = (pa.p[0] + nl[0] * r * sg, pa.p[1] + nl[1] * r * sg); t = (pa.q[0] + nl[0] * r * sg, pa.q[1] + nl[1] * r * sg); out.append(("line", G.Part(s, t, 0.0), pa))
        else:
            cc, rr, _a0, _th = pa.arc()
            for r2 in (rr + r, abs(rr - r)):
                if r2 < 1e-9: continue
                out.append(("circ", G.Part((cc[0] + r2, cc[1]), (cc[0] - r2, cc[1]), 1.0), G.Part((cc[0] - r2, cc[1]), (cc[0] + r2, cc[1]), 1.0), pa, cc, r2))
    return out


def ttr_circle(c, r1, r2, rad):
    A = _tan_curves(c, r1[0], r1[1], rad); B = _tan_curves(c, r2[0], r2[1], rad); best = None
    def parts_of(x): return [x[1]] if x[0] == "line" else [x[1], x[2]]
    for a in A:
        for b in B:
            for pa in parts_of(a):
                for pb in parts_of(b):
                    for _ta, _tb, pt in G.intersect_parts(pa, pb, ext_a=a[0] == "line", ext_b=b[0] == "line"):
                        e1 = c.doc.poly_of(c.doc.get(r1[0])).closest(pt); e2 = c.doc.poly_of(c.doc.get(r2[0])).closest(pt)
                        sc = G.d2(e1[2], r1[1]) + G.d2(e2[2], r2[1])
                        if abs(e1[0] - rad) < 1e-4 * max(rad, 1) and abs(e2[0] - rad) < 1e-4 * max(rad, 1) and (best is None or sc < best[0]): best = (sc, pt)
    return best[1] if best else None


@command("ARC", "A", cat="Draw")
def cmd_arc(c):
    p = yield from c.point("Specify start point of arc or", opts=["Center"], rubber=False)
    if p is None: return
    if p == "Center":
        ctr = yield from c.point("Specify center point of arc:", rubber=False)
        if ctr is None: return
        s = yield from c.point("Specify start point of arc:", base=ctr)
        if s is None: return
        r = G.d2(ctr, s); a0 = G.ang(ctr, s)
        def prev(q): return [arc_items(ctr, r, a0, ((G.ang(ctr, q) - a0) % G.TAU))]
        e = yield from c.point("Specify end point of arc or", base=ctr, opts=["Angle", "chord Length"], preview=prev)
        if e is None: return
        if e == "Angle":
            a = yield from c.angle("Specify included angle:", base=ctr)
            if a is None: return
            add_arc_geom(c, ctr, r, a0, a)
        elif e == "chord Length":
            L = yield from c.dist("Specify length of chord:")
            if L is None or L > 2 * r: return
            add_arc_geom(c, ctr, r, a0, 2 * math.asin(L / (2 * r)))
        else: add_arc_geom(c, ctr, r, a0, (G.ang(ctr, e) - a0) % G.TAU)
        c.changed(); return
    s = p
    q = yield from c.point("Specify second point of arc or", base=s, opts=["Center", "End"])
    if q is None: return
    if q == "Center":
        ctr = yield from c.point("Specify center point of arc:", base=s)
        if ctr is None: return
        r = G.d2(ctr, s); a0 = G.ang(ctr, s)
        e = yield from c.point("Specify end point of arc or", base=ctr, opts=["Angle", "chord Length"], preview=lambda t: [arc_items(ctr, r, a0, (G.ang(ctr, t) - a0) % G.TAU)])
        if e is None: return
        if e == "Angle":
            a = yield from c.angle("Specify included angle:", base=ctr)
            if a is None: return
            add_arc_geom(c, ctr, r, a0, a)
        elif e == "chord Length":
            L = yield from c.dist("Specify length of chord:")
            if L is None or L > 2 * r: return
            add_arc_geom(c, ctr, r, a0, 2 * math.asin(L / (2 * r)))
        else: add_arc_geom(c, ctr, r, a0, (G.ang(ctr, e) - a0) % G.TAU)
        c.changed(); return
    if q == "End":
        en = yield from c.point("Specify end point of arc:", base=s)
        if en is None: return
        k = yield from c.point("Specify center point of arc or", base=s, opts=["Angle", "Direction", "Radius"], preview=None)
        if k is None: return
        if k == "Angle":
            a = yield from c.angle("Specify included angle:")
            if a is None: return
            ch = G.d2(s, en); r = ch / (2 * math.sin(abs(a) / 2)); mid = ((s[0] + en[0]) / 2, (s[1] + en[1]) / 2); dv = G.unit(G.sub(en, s)); nl = (-dv[1], dv[0]); h = r * math.cos(a / 2)
            ctr = (mid[0] - nl[0] * h * (1 if a > 0 else -1), mid[1] - nl[1] * h * (1 if a > 0 else -1)); add_arc_geom(c, ctr, r, G.ang(ctr, s), a)
        elif k == "Radius":
            r = yield from c.dist("Specify radius of arc:")
            if r is None or r * 2 < G.d2(s, en): return
            ch = G.d2(s, en); a = 2 * math.asin(ch / (2 * r)); b = G.bulge_of(a); cc, rr, a0, th = G.Part(s, en, b).arc(); add_arc_geom(c, cc, rr, a0, th)
        elif k == "Direction":
            d = yield from c.angle("Specify tangent direction for the start point of arc:", base=s)
            if d is None: return
            phi = G.ang(s, en); sw = 2 * ((phi - d + PI) % G.TAU - PI); b = math.tan(sw / 4); cc, rr, a0, th = G.Part(s, en, b).arc(); add_arc_geom(c, cc, rr, a0, th)
        else:
            ctr = k; r = G.d2(ctr, s); a0 = G.ang(ctr, s); sw = (G.ang(ctr, en) - a0) % G.TAU; add_arc_geom(c, ctr, r, a0, sw)
        c.changed(); return
    e = yield from c.point("Specify end point of arc:", base=q, preview=lambda t: ([arc_items(*arc_3p(s, q, t))] if arc_3p(s, q, t) else []))
    if e is None: return
    r = arc_3p(s, q, e)
    if r is None: c.say("Points are collinear."); return
    add_arc_geom(c, *r); c.changed()


@command("ELLIPSE", "EL", cat="Draw")
def cmd_ellipse(c):
    p = yield from c.point("Specify axis endpoint of ellipse or", opts=["Center"], rubber=False)
    if p is None: return
    if p == "Center":
        ctr = yield from c.point("Specify center of ellipse:", rubber=False)
        if ctr is None: return
        a = yield from c.point("Specify endpoint of axis:", base=ctr)
        if a is None: return
    else:
        a0 = p; a1 = yield from c.point("Specify other endpoint of axis:", base=a0)
        if a1 is None: return
        ctr = ((a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2); a = a1
    ax = (a[0] - ctr[0], a[1] - ctr[1]); L = math.hypot(*ax)
    def prev(q):
        rr = G.d2(ctr, q); t = np.linspace(0, 2 * PI, 72); th = math.atan2(ax[1], ax[0])
        pts = [(ctr[0] + L * math.cos(u) * math.cos(th) - rr * math.sin(u) * math.sin(th), ctr[1] + L * math.cos(u) * math.sin(th) + rr * math.sin(u) * math.cos(th)) for u in t]
        return [("poly", pts, True)]
    q = yield from c.point("Specify distance to other axis:", base=ctr, preview=prev)
    if q is None or isinstance(q, str): return
    ratio = max(min(G.d2(ctr, q) / L, 1.0), 1e-4)
    c.msp.add_ellipse((*ctr, 0), major_axis=(ax[0], ax[1], 0), ratio=ratio, dxfattribs=c.doc.attribs()); c.changed()


@command("SPLINE", "SPL", cat="Draw")
def cmd_spline(c):
    p0 = yield from c.point("Specify first point:", rubber=False)
    if p0 is None: return
    pts = [p0]
    def prev(q):
        from ezdxf.math import fit_points_to_cad_cv
        try:
            sp = [Vec3(*p, 0) for p in pts + [q]]
            if len(sp) < 3: return [("line", pts[-1], q)]
            from ezdxf.math import BSpline
            bs = fit_points_to_cad_cv(sp); return [("poly", [(v.x, v.y) for v in BSpline(bs.control_points, bs.order).flattening(0.05)], False)] if False else [("poly", [(p[0], p[1]) for p in pts] + [q], False)]
        except Exception: return [("line", pts[-1], q)]
    while True:
        q = yield from c.point("Specify next point or", base=pts[-1], opts=["Close", "Undo"], preview=prev)
        if q is None: break
        if q == "Undo":
            if len(pts) > 1: pts.pop()
            continue
        if q == "Close":
            pts.append(pts[0]); break
        pts.append(q)
    if len(pts) >= 3: c.msp.add_spline(fit_points=[(*p, 0) for p in pts], dxfattribs=c.doc.attribs()); c.changed()
    elif len(pts) == 2: c.msp.add_line((*pts[0], 0), (*pts[1], 0), dxfattribs=c.doc.attribs()); c.changed()


@command("POINT", "PO", cat="Draw")
def cmd_point(c):
    while True:
        p = yield from c.point("Specify a point:", rubber=False)
        if p is None: return
        c.msp.add_point((*p, 0), dxfattribs=c.doc.attribs()); c.changed()


@command("DONUT", "DO", cat="Draw")
def cmd_donut(c):
    di = yield from c.dist("Specify inside diameter of donut:", default=c.sysvar("donut_in", 0.0)); do = yield from c.dist("Specify outside diameter of donut:", default=c.sysvar("donut_out", 10.0))
    if di is None or do is None: return
    c.h.sv["donut_in"], c.h.sv["donut_out"] = di, do
    while True:
        p = yield from c.point("Specify center of donut or <exit>:", rubber=False)
        if p is None: return
        h = c.msp.add_hatch(dxfattribs=c.doc.attribs()); h.set_solid_fill()
        h.paths.add_polyline_path([(p[0] + do / 2, p[1], 1.0), (p[0] - do / 2, p[1], 1.0)], is_closed=True)
        if di > 0: h.paths.add_polyline_path([(p[0] + di / 2, p[1], 1.0), (p[0] - di / 2, p[1], 1.0)], is_closed=True)
        c.changed()


# ------------------------------------------------------------------ HATCH & BOUNDARY
def boundary_from_point(c, pt, include=None):
    """-> list ring [(x,y)...] (luar, lalu lubang-lubang) atau None.  Memakai semua objek terlihat (flatten)."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union, polygonize
    lines = []
    for e in c.doc.entities():
        if not c.doc.visible(e) or e.dxftype() in ("HATCH", "TEXT", "MTEXT", "POINT", "XLINE", "RAY"): continue
        if include is not None and e.dxf.handle not in include: continue
        for arr, _cl in c.h.geo(e)[1]:
            if len(arr) >= 2: lines.append(LineString(arr))
    if not lines: return None
    net = unary_union(lines); polys = list(polygonize(net)); p = Point(pt)
    cand = [g for g in polys if g.contains(p)]
    if not cand: return None
    g = min(cand, key=lambda x: x.area)
    rings = [list(g.exterior.coords)[:-1]] + [list(i.coords)[:-1] for i in g.interiors]
    # pulau di dalam (polygon lain yang seluruhnya berada di dalam g tetapi tidak di lubang) tidak disertakan: lubang sudah termasuk
    return rings


@command("BOUNDARY", "BO", cat="Draw")
def cmd_boundary(c):
    while True:
        p = yield from c.point("Specify internal point or [Advanced options]:", rubber=False)
        if p is None: return
        rings = boundary_from_point(c, p)
        if not rings: c.say("Valid hatch boundary not found."); continue
        for r in rings: add_poly(c, [(x, y, 0.0) for x, y in r], True)
        c.say("BOUNDARY created %d polyline(s)" % len(rings)); c.changed()


@command("HATCH", "H", "BHATCH", "GRADIENT", cat="Draw")
def cmd_hatch(c):
    hv = dict(c.sysvar("hatch"))
    res = c.dialog("hatch", params=hv)
    if res is None: raise CadCancel()
    c.h.sv["hatch"] = hv = res
    while True:
        p = yield from c.point("Pick internal point or [Select objects/seTtings]:", opts=["Select objects", "seTtings"], rubber=False)
        if p is None: break
        if p == "seTtings":
            r2 = c.dialog("hatch", params=hv)
            if r2: c.h.sv["hatch"] = hv = r2
            continue
        rings = None
        if p == "Select objects":
            hs = yield from c.select("Select objects:", filt=lambda e: e.dxftype() in ("LINE", "ARC", "CIRCLE", "LWPOLYLINE", "ELLIPSE", "SPLINE"))
            if not hs: continue
            from shapely.geometry import LineString
            from shapely.ops import unary_union, polygonize
            ls = [LineString(a) for h in hs for a, _ in c.h.geo(c.doc.get(h))[1] if len(a) >= 2]
            pg = list(polygonize(unary_union(ls)))
            if not pg: c.say("Valid hatch boundary not found."); continue
            pg.sort(key=lambda g: -g.area); g0 = pg[0]; rings = [list(g0.exterior.coords)[:-1]] + [list(i.coords)[:-1] for i in g0.interiors]
        else: rings = boundary_from_point(c, p)
        if not rings: c.say("Valid hatch boundary not found."); continue
        att = c.doc.attribs()
        if hv["color"] != 256: att["color"] = hv["color"]
        h = c.msp.add_hatch(dxfattribs=att)
        for i, r in enumerate(rings): h.paths.add_polyline_path([(x, y) for x, y in r], is_closed=True, flags=1 if i == 0 else 16)
        if hv["solid"]: h.set_solid_fill()
        else: h.set_pattern_fill(hv["pattern"], scale=hv["scale"], angle=math.degrees(hv["angle"]) if hv["angle"] < 6.4 and False else hv["angle"])
        c.changed()


# ------------------------------------------------------------------ TEXT
@command("TEXT", "DT", "DTEXT", cat="Annotation")
def cmd_text(c):
    p = yield from c.point("Specify start point of text or [Justify/Style]:", opts=["Justify", "Style"], rubber=False)
    if p is None or isinstance(p, str): return
    h = yield from c.dist("Specify height <%g>:" % c.sysvar("textsize"), base=p, default=c.sysvar("textsize"))
    if h is None: return
    c.h.sv["textsize"] = h
    rot = yield from c.angle("Specify rotation angle of text <0>:", base=p, default=0.0)
    if rot is None: return
    while True:
        s = yield from c.string("Enter text:")
        if s is None or s == "": break
        c.msp.add_text(s, height=h, rotation=math.degrees(rot), dxfattribs={**c.doc.attribs(), "insert": (p[0], p[1], 0)}); c.changed()
        p = (p[0] - math.sin(rot) * h * 1.7, p[1] + math.cos(rot) * h * 1.7)


@command("MTEXT", "MT", "T", cat="Annotation")
def cmd_mtext(c):
    p1 = yield from c.point("Specify first corner:", rubber=False)
    if p1 is None: return
    h = c.sysvar("textsize")
    while True:
        p2 = yield from c.point("Specify opposite corner or [Height/Rotation/Width]:", base=p1, opts=["Height", "Rotation", "Width"], preview=lambda q: [("rect", p1, q)])
        if p2 == "Height":
            v = yield from c.dist("Specify height <%g>:" % h, default=h); h = v or h; continue
        if p2 in ("Rotation", "Width"): continue
        break
    if p2 is None: return
    txt = c.dialog("mtext", text="", height=h)
    if not txt: return
    c.h.sv["textsize"] = h
    m = c.msp.add_mtext(txt[0] if isinstance(txt, tuple) else txt, dxfattribs=c.doc.attribs()); m.dxf.char_height = h; m.dxf.insert = (min(p1[0], p2[0]), max(p1[1], p2[1]), 0); m.dxf.attachment_point = 1
    w = abs(p2[0] - p1[0]); m.dxf.width = w if w > 1e-9 else 0; c.changed()


@command("TEXTEDIT", "ED", "DDEDIT", cat="Annotation")
def cmd_textedit(c):
    while True:
        if c.h.sel and len(c.h.sel) == 1 and c.doc.get(next(iter(c.h.sel))).dxftype() in ("TEXT", "MTEXT"):
            h = next(iter(c.h.sel)); c.h.sel.clear()
        else:
            r = yield from c.entity("Select an annotation object:", filt=lambda e: e.dxftype() in ("TEXT", "MTEXT"))
            if r is None or isinstance(r, str): return
            h = r[0]
        e = c.doc.get(h); cur = e.dxf.text if e.dxftype() == "TEXT" else e.text
        new = c.dialog("mtext", text=cur, height=(e.dxf.height if e.dxftype() == "TEXT" else e.dxf.char_height))
        if new is None: return
        t = new[0] if isinstance(new, tuple) else new
        if e.dxftype() == "TEXT": e.dxf.text = t.replace("\n", " ")
        else: e.text = t
        c.changed()


# ------------------------------------------------------------------ DIMENSIONS
def _dimstyle(c): return c.sysvar("dimstyle", "Standard")


def _finish_dim(c, d):
    d.render(); c.changed()


@command("DIMLINEAR", "DLI", "DIMLIN", cat="Annotation")
def cmd_dimlinear(c):
    p1 = yield from c.point("Specify first extension line origin or <select object>:", rubber=False)
    if p1 is None:
        r = yield from c.entity("Select object to dimension:", filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
        if r is None or isinstance(r, str): return
        P = c.doc.poly_of(c.doc.get(r[0])); pa = P.parts()[0]; p1, p2 = pa.p, pa.q
    else:
        p2 = yield from c.point("Specify second extension line origin:", base=p1)
        if p2 is None: return
    fixed = None; text = None
    while True:
        def prev(q):
            ang = _dim_angle(p1, p2, q, fixed)
            return _dim_ghost(p1, p2, q, ang)
        q = yield from c.point("Specify dimension line location or [Mtext/Text/Angle/Horizontal/Vertical/Rotated]:", base=p2, opts=["Mtext", "Text", "Angle", "Horizontal", "Vertical", "Rotated"], preview=prev)
        if q is None: return
        if q == "Horizontal": fixed = 0.0; continue
        if q == "Vertical": fixed = 90.0; continue
        if q == "Rotated":
            a = yield from c.angle("Specify angle of dimension line:", default=0.0)
            if a is not None: fixed = math.degrees(a)
            continue
        if q in ("Text", "Mtext"):
            t = yield from c.string("Enter dimension text <>:")
            text = t if t else None; continue
        break
    ang = _dim_angle(p1, p2, q, fixed)
    d = c.msp.add_linear_dim(base=q, p1=p1, p2=p2, angle=ang, text=text or "<>", dimstyle=_dimstyle(c), dxfattribs=c.doc.attribs()); _finish_dim(c, d)


def _dim_angle(p1, p2, q, fixed):
    if fixed is not None: return fixed
    x0, x1 = sorted((p1[0], p2[0])); y0, y1 = sorted((p1[1], p2[1]))
    dx = max(x0 - q[0], q[0] - x1, 0.0); dy = max(y0 - q[1], q[1] - y1, 0.0)
    return 0.0 if dy >= dx else 90.0


def _dim_ghost(p1, p2, q, ang):
    a = math.radians(ang); u = (math.cos(a), math.sin(a)); n = (-u[1], u[0]); off = (q[0] - p1[0]) * n[0] + (q[1] - p1[1]) * n[1]
    a1 = (p1[0] + n[0] * off, p1[1] + n[1] * off); t = (p2[0] - p1[0]) * u[0] + (p2[1] - p1[1]) * u[1]; a2 = (a1[0] + u[0] * t, a1[1] + u[1] * t)
    off2 = (q[0] - p2[0]) * n[0] + (q[1] - p2[1]) * n[1]; a2 = (p2[0] + n[0] * off2, p2[1] + n[1] * off2)
    return [("line", p1, a1), ("line", p2, a2), ("line", a1, a2)]


@command("DIMALIGNED", "DAL", "DIMALI", cat="Annotation")
def cmd_dimaligned(c):
    p1 = yield from c.point("Specify first extension line origin or <select object>:", rubber=False)
    if p1 is None:
        r = yield from c.entity("Select object to dimension:", filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
        if r is None or isinstance(r, str): return
        pa = c.doc.poly_of(c.doc.get(r[0])).parts()[0]; p1, p2 = pa.p, pa.q
    else:
        p2 = yield from c.point("Specify second extension line origin:", base=p1)
        if p2 is None: return
    a = math.degrees(G.ang(p1, p2))
    q = yield from c.point("Specify dimension line location:", base=p2, preview=lambda q: _dim_ghost(p1, p2, q, a))
    if q is None or isinstance(q, str): return
    u = G.unit(G.sub(p2, p1)); n = (-u[1], u[0]); dist = (q[0] - p1[0]) * n[0] + (q[1] - p1[1]) * n[1]
    d = c.msp.add_aligned_dim(p1=p1, p2=p2, distance=dist, dimstyle=_dimstyle(c), dxfattribs=c.doc.attribs()); _finish_dim(c, d)


def _circ_info(c, h):
    e = c.doc.get(h)
    if e.dxftype() == "CIRCLE": return (e.dxf.center.x, e.dxf.center.y), e.dxf.radius
    if e.dxftype() == "ARC": return (e.dxf.center.x, e.dxf.center.y), e.dxf.radius
    for pa in c.doc.poly_of(e).parts():
        if pa.is_arc: cc, r, _a, _t = pa.arc(); return cc, r
    return None


@command("DIMRADIUS", "DRA", "DIMRAD", cat="Annotation")
def cmd_dimradius(c):
    r = yield from c.entity("Select arc or circle:", filt=lambda e: e.dxftype() in ("CIRCLE", "ARC", "LWPOLYLINE"))
    if r is None or isinstance(r, str): return
    ci = _circ_info(c, r[0])
    if not ci: c.say("Select arc or circle."); return
    ctr, rad = ci
    q = yield from c.point("Specify dimension line location:", base=ctr, preview=lambda q: [("line", ctr, G.polar(ctr, G.ang(ctr, q), max(rad, G.d2(ctr, q))))])
    if q is None or isinstance(q, str): return
    mp = G.polar(ctr, G.ang(ctr, q), rad); d = c.msp.add_radius_dim(center=ctr, mpoint=mp, dimstyle=_dimstyle(c), dxfattribs=c.doc.attribs()); _finish_dim(c, d)


@command("DIMDIAMETER", "DDI", "DIMDIA", cat="Annotation")
def cmd_dimdiameter(c):
    r = yield from c.entity("Select arc or circle:", filt=lambda e: e.dxftype() in ("CIRCLE", "ARC", "LWPOLYLINE"))
    if r is None or isinstance(r, str): return
    ci = _circ_info(c, r[0])
    if not ci: c.say("Select arc or circle."); return
    ctr, rad = ci
    q = yield from c.point("Specify dimension line location:", base=ctr, preview=lambda q: [("line", G.polar(ctr, G.ang(ctr, q) + PI, rad), G.polar(ctr, G.ang(ctr, q), rad))])
    if q is None or isinstance(q, str): return
    mp = G.polar(ctr, G.ang(ctr, q), rad); d = c.msp.add_diameter_dim(center=ctr, mpoint=mp, dimstyle=_dimstyle(c), dxfattribs=c.doc.attribs()); _finish_dim(c, d)


@command("DIMANGULAR", "DAN", "DIMANG", cat="Annotation")
def cmd_dimangular(c):
    r = yield from c.entity("Select arc, circle, line, or <specify vertex>:", filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
    if r is None:
        v = yield from c.point("Specify angle vertex:", rubber=False)
        if v is None: return
        a = yield from c.point("Specify first angle endpoint:", base=v)
        if a is None: return
        b = yield from c.point("Specify second angle endpoint:", base=v)
        if b is None: return
        q = yield from c.point("Specify dimension arc line location:", base=v)
        if q is None or isinstance(q, str): return
        d = c.msp.add_angular_dim_3p(base=q, center=v, p1=a, p2=b, dimstyle=_dimstyle(c), dxfattribs=c.doc.attribs()); _finish_dim(c, d); return
    if isinstance(r, str): return
    l1 = c.doc.poly_of(c.doc.get(r[0])).parts()[0]
    r2 = yield from c.entity("Select second line:", filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
    if r2 is None or isinstance(r2, str): return
    l2 = c.doc.poly_of(c.doc.get(r2[0])).parts()[0]
    q = yield from c.point("Specify dimension arc line location:")
    if q is None or isinstance(q, str): return
    d = c.msp.add_angular_dim_2l(base=q, line1=(l1.p, l1.q), line2=(l2.p, l2.q), dimstyle=_dimstyle(c), dxfattribs=c.doc.attribs()); _finish_dim(c, d)


@command("DIMCONTINUE", "DCO", cat="Annotation")
def cmd_dimcontinue(c):
    """Lanjutan dimensi linear terakhir: titik ekstensi berikutnya memakai garis dimensi yang sama."""
    last = [e for e in c.msp if e.dxftype() == "DIMENSION" and (e.dxf.dimtype & 7) in (0, 1)]
    if not last: c.say("No linear dimension found."); return
    d = last[-1]; p1 = (d.dxf.defpoint3.x, d.dxf.defpoint3.y); p2 = (d.dxf.defpoint2.x, d.dxf.defpoint2.y); ang = d.dxf.get("angle", 0.0); base = (d.dxf.defpoint.x, d.dxf.defpoint.y)
    cur = p2
    while True:
        q = yield from c.point("Specify a second extension line origin or [Undo/Select] <Select>:", base=cur, opts=["Undo", "Select"], preview=lambda q: [("line", cur, q)])
        if q is None: return
        if isinstance(q, str): continue
        nd = c.msp.add_linear_dim(base=base, p1=cur, p2=q, angle=ang, dimstyle=d.dxf.dimstyle, dxfattribs=c.doc.attribs()); nd.render(); c.changed(); cur = q


@command("DIMBASELINE", "DBA", cat="Annotation")
def cmd_dimbaseline(c):
    last = [e for e in c.msp if e.dxftype() == "DIMENSION" and (e.dxf.dimtype & 7) in (0, 1)]
    if not last: c.say("No linear dimension found."); return
    d = last[-1]; p1 = (d.dxf.defpoint3.x, d.dxf.defpoint3.y); ang = d.dxf.get("angle", 0.0); base = (d.dxf.defpoint.x, d.dxf.defpoint.y)
    a = math.radians(ang); n = (-math.sin(a), math.cos(a)); sp = c.sysvar("dimbase", 0.0) or 7.0
    k = 1
    while True:
        q = yield from c.point("Specify a second extension line origin or [Undo/Select] <Select>:", base=p1, opts=["Undo", "Select"])
        if q is None: return
        if isinstance(q, str): continue
        b2 = (base[0] + n[0] * sp * k, base[1] + n[1] * sp * k); nd = c.msp.add_linear_dim(base=b2, p1=p1, p2=q, angle=ang, dimstyle=d.dxf.dimstyle, dxfattribs=c.doc.attribs()); nd.render(); c.changed(); k += 1


@command("LEADER", "LE", "QLEADER", "MLEADER", "MLD", cat="Annotation")
def cmd_leader(c):
    p1 = yield from c.point("Specify first leader point:", rubber=False)
    if p1 is None: return
    pts = [p1]
    while True:
        q = yield from c.point("Specify next point:", base=pts[-1])
        if q is None: break
        pts.append(q)
        if len(pts) >= 2 and len(pts) >= 2: break
    if len(pts) < 2: return
    txt = c.dialog("mtext", text="", height=c.sysvar("textsize"))
    t = (txt[0] if isinstance(txt, tuple) else txt) or ""
    h = c.sysvar("textsize")
    try:
        from ezdxf.render.mleader import ConnectionSide
        ml = c.msp.add_multileader_mtext(style="Standard", dxfattribs=c.doc.attribs())
        ml.set_content(t, char_height=h, alignment=1) if t else None
        ml.add_leader_line(ConnectionSide.right if pts[-1][0] >= pts[0][0] else ConnectionSide.left, [Vec3(pts[0][0], pts[0][1])] if False else [Vec3(*pts[0], 0)])
        ml.build(insert=Vec3(*pts[-1], 0))
    except Exception:
        # cadangan: garis + panah + teks
        c.msp.add_line((*pts[0], 0), (*pts[-1], 0), dxfattribs=c.doc.attribs()); a = G.ang(pts[0], pts[-1]); L = h
        c.msp.add_solid([(*pts[0], 0), (*G.polar(pts[0], a + 0.15, L), 0), (*G.polar(pts[0], a - 0.15, L), 0)], dxfattribs=c.doc.attribs())
        if t: c.msp.add_text(t, height=h, dxfattribs={**c.doc.attribs(), "insert": (pts[-1][0] + h * 0.3, pts[-1][1] + h * 0.3, 0)})
    c.changed()


@command("DIMSTYLE", "D", "DDIM", cat="Annotation")
def cmd_dimstyle(c):
    c.dialog("dimstyle"); c.invalidate_all() if hasattr(c, "invalidate_all") else c.h.invalidate()
    return
    yield
