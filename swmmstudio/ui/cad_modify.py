"""Perintah MODIFY, inquiry, layer, view, utilitas, dan jembatan ke model SWMM."""
from __future__ import annotations
import math
import numpy as np
from ezdxf.math import Matrix44, Vec3
from ..core import cadgeom as G
from .cad_engine import command, CadCancel, REGISTRY, ALIASES
from .cad_cmds import add_poly, boundary_from_point

PI = math.pi
SELOPTS = ["All", "Last", "Previous", "Window", "Crossing"]
POLYABLE = ("LINE", "ARC", "CIRCLE", "LWPOLYLINE")


def cutter_parts(c, e):
    P = c.doc.poly_of(e)
    if P is not None: return P.parts()
    parts = []
    for arr, _ in c.h.geo(e)[1]:
        for i in range(len(arr) - 1): parts.append(G.Part((float(arr[i][0]), float(arr[i][1])), (float(arr[i + 1][0]), float(arr[i + 1][1])), 0.0))
    return parts


def _sel(c, msg="Select objects:", filt=None, single=False):
    return (yield from c.select(msg, filt=filt, opts=SELOPTS, single=single))


def _ghost(hs, m): return [("ents", hs, m)]


# ------------------------------------------------------------------ basic
@command("ERASE", "E", "DEL", cat="Modify")
def cmd_erase(c):
    hs = yield from _sel(c)
    if not hs: return
    n = c.doc.erase(hs); c.say(f"{n} object(s) erased"); c.changed()


@command("COPY", "CO", "CP", cat="Modify")
def cmd_copy(c):
    hs = yield from _sel(c)
    if not hs: return
    b = yield from c.point("Specify base point or [Displacement]:", opts=["Displacement"], rubber=False)
    if b is None: return
    if b == "Displacement":
        d = yield from c.point("Specify displacement <0,0>:", base=(0, 0), rubber=False)
        if d is None: return
        c.doc.move(hs, d[0], d[1], copy=True); c.changed(); return
    n = 0
    while True:
        p = yield from c.point("Specify second point or [Array/Exit/Undo] <Exit>:", base=b, opts=["Exit", "Undo"], preview=lambda q: _ghost(hs, Matrix44.translate(q[0] - b[0], q[1] - b[1], 0)))
        if p is None or p == "Exit": break
        if p == "Undo": c.say("Use UNDO to revert."); continue
        c.doc.move(hs, p[0] - b[0], p[1] - b[1], copy=True); n += 1; c.changed()


@command("MOVE", "M", cat="Modify")
def cmd_move(c):
    hs = yield from _sel(c)
    if not hs: return
    b = yield from c.point("Specify base point or [Displacement]:", opts=["Displacement"], rubber=False)
    if b is None: return
    if b == "Displacement":
        d = yield from c.point("Specify displacement <0,0>:", base=(0, 0), rubber=False)
        if d is None: return
        c.doc.move(hs, d[0], d[1]); c.changed(); return
    p = yield from c.point("Specify second point or <use first point as displacement>:", base=b, preview=lambda q: _ghost(hs, Matrix44.translate(q[0] - b[0], q[1] - b[1], 0)))
    if p is None: dx, dy = b
    elif isinstance(p, str): return
    else: dx, dy = p[0] - b[0], p[1] - b[1]
    c.doc.move(hs, dx, dy); c.changed()


def _rot_m(b, a): return Matrix44.chain(Matrix44.translate(-b[0], -b[1], 0), Matrix44.z_rotate(a), Matrix44.translate(b[0], b[1], 0))
def _scl_m(b, k): return Matrix44.chain(Matrix44.translate(-b[0], -b[1], 0), Matrix44.scale(k, k, k), Matrix44.translate(b[0], b[1], 0))


@command("ROTATE", "RO", cat="Modify")
def cmd_rotate(c):
    hs = yield from _sel(c)
    if not hs: return
    b = yield from c.point("Specify base point:", rubber=False)
    if b is None: return
    cp = False; ref0 = 0.0
    while True:
        a = yield from c.angle("Specify rotation angle or [Copy/Reference]:", base=b, opts=["Copy", "Reference"], preview=lambda q: _ghost(hs, _rot_m(b, G.ang(b, q) - ref0 if False else q if False else (G.ang(b, q) - ref0))))
        if a == "Copy": cp = True; continue
        if a == "Reference":
            r0 = yield from c.angle("Specify the reference angle <0>:", base=b, default=0.0)
            if r0 is None or isinstance(r0, str): return
            ref0 = r0
            a1 = yield from c.angle("Specify the new angle:", base=b, preview=lambda q: _ghost(hs, _rot_m(b, G.ang(b, q) - ref0)))
            if a1 is None or isinstance(a1, str): return
            a = a1 - ref0 if False else a1 - ref0
            break
        break
    if a is None or isinstance(a, str): return
    # `a` dari prompt sudut = sudut absolut kursor; relatif ke 0 bila tidak ada referensi
    ang = a if ref0 == 0.0 or True else a
    c.doc.rotate(hs, b, ang, copy=cp); c.changed()


@command("SCALE", "SC", cat="Modify")
def cmd_scale(c):
    hs = yield from _sel(c)
    if not hs: return
    b = yield from c.point("Specify base point:", rubber=False)
    if b is None: return
    cp = False
    while True:
        k = yield from c.dist("Specify scale factor or [Copy/Reference]:", base=b, opts=["Copy", "Reference"], preview=lambda q: _ghost(hs, _scl_m(b, max(G.d2(b, q), 1e-9))))
        if k == "Copy": cp = True; continue
        if k == "Reference":
            r0 = yield from c.dist("Specify reference length <1>:", base=b, default=1.0)
            if r0 is None or isinstance(r0, str): return
            n1 = yield from c.dist("Specify new length:", base=b, preview=lambda q: _ghost(hs, _scl_m(b, max(G.d2(b, q), 1e-9) / max(r0, 1e-9))))
            if n1 is None or isinstance(n1, str): return
            k = n1 / r0
        break
    if k is None or isinstance(k, str) or k <= 0: return
    c.doc.scale(hs, b, k, copy=cp); c.changed()


@command("MIRROR", "MI", cat="Modify")
def cmd_mirror(c):
    hs = yield from _sel(c)
    if not hs: return
    p1 = yield from c.point("Specify first point of mirror line:", rubber=False)
    if p1 is None: return
    def mm(q):
        a = G.ang(p1, q); return Matrix44.chain(Matrix44.translate(-p1[0], -p1[1], 0), Matrix44.z_rotate(-a), Matrix44.scale(1, -1, 1), Matrix44.z_rotate(a), Matrix44.translate(p1[0], p1[1], 0))
    p2 = yield from c.point("Specify second point of mirror line:", base=p1, preview=lambda q: _ghost(hs, mm(q)) + [("line", p1, q)] if G.d2(p1, q) > 1e-9 else [])
    if p2 is None or isinstance(p2, str): return
    d = yield from c.keyword("Erase source objects? [Yes/No] <N>:", ["Yes", "No"], default="No")
    c.doc.mirror(hs, p1, p2, delete=(d == "Yes")); c.changed()


@command("OFFSET", "O", cat="Modify")
def cmd_offset(c):
    d = c.sysvar("offsetdist"); thr = False; erase = False
    r = yield from c.dist("Specify offset distance or [Through/Erase/Layer] <Through>:" if False else "Specify offset distance or [Through/Erase] <%g>:" % d, opts=["Through", "Erase"], default=d)
    while r == "Erase":
        v = yield from c.keyword("Erase source object after offsetting? [Yes/No] <No>:", ["Yes", "No"], default="No"); erase = v == "Yes"
        r = yield from c.dist("Specify offset distance or [Through/Erase] <%g>:" % d, opts=["Through", "Erase"], default=d)
    if r is None: return
    if r == "Through": thr = True
    else: d = r; c.h.sv["offsetdist"] = d
    while True:
        s = yield from c.entity("Select object to offset or [Exit/Undo] <Exit>:", filt=lambda e: e.dxftype() in POLYABLE + ("ELLIPSE", "SPLINE"))
        if s is None or isinstance(s, str): return
        h, pt = s; e = c.doc.get(h)
        if thr:
            tp = yield from c.point("Specify through point or [Exit/Multiple/Undo] <Exit>:", rubber=False)
            if tp is None: return
            dd = None
        else:
            tp = yield from c.point("Specify point on side to offset or [Exit/Multiple/Undo] <Exit>:", rubber=False)
            if tp is None: return
            dd = d
        if isinstance(tp, str): continue
        t = e.dxftype()
        try:
            if t == "CIRCLE":
                cc = (e.dxf.center.x, e.dxf.center.y); dist = abs(G.d2(cc, tp) - e.dxf.radius) if thr else dd
                r2 = e.dxf.radius + dist if G.d2(cc, tp) > e.dxf.radius else e.dxf.radius - dist
                if r2 <= 1e-9: c.say("Offset would be too small."); continue
                n = e.copy(); c.msp.add_entity(n); n.dxf.radius = r2
            else:
                P = c.doc.poly_of(e)
                if P is None:
                    from shapely.geometry import LineString
                    arr = c.h.geo(e)[1][0][0]; P = G.Poly([(float(x), float(y), 0.0) for x, y in arr], False)
                dist = P.closest(tp)[0] if thr else dd
                R = G.offset_poly(P, dist, tp)
                if R is None: c.say("Offset failed."); continue
                c.doc.add_poly_like(R, like=e)
            if erase: c.msp.delete_entity(e)
            c.changed()
        except Exception as ex: c.say(f"Offset failed: {ex}")


# ------------------------------------------------------------------ TRIM / EXTEND
def _replace(c, e, pieces):
    for P in pieces:
        if P is not None and len(P.parts()) and P.length() > 1e-9: c.doc.add_poly_like(P, like=e)
    c.msp.delete_entity(e)


@command("TRIM", "TR", cat="Modify")
def cmd_trim(c):
    c.say("Current settings: Projection=None, Edge=None")
    cut = yield from c.select("Select cutting edges ... Select objects or <select all>:", opts=SELOPTS)
    allm = not cut
    while True:
        r = yield from c.entity("Select object to trim or shift-select to extend:", filt=lambda e: e.dxftype() in POLYABLE)
        if r is None or isinstance(r, str): return
        h, pt = r; e = c.doc.get(h)
        srcs = [c.doc.get(x) for x in (cut if not allm else [q.dxf.handle for q in c.doc.entities() if c.doc.visible(q)]) if x != h and c.doc.get(x) is not None]
        parts = [pp for s in srcs for pp in cutter_parts(c, s)]
        P = c.doc.poly_of(e)
        if c.h.shift_down():
            R = G.extend_poly(P, parts, pt)
            if R is None: c.say("No edge in that direction."); continue
            _replace(c, e, [R])
        else:
            res = G.trim_poly(P, parts, pt)
            if res is None: c.say("Object does not intersect an edge."); continue
            _replace(c, e, res)
        c.changed()


@command("EXTEND", "EX", cat="Modify")
def cmd_extend(c):
    cut = yield from c.select("Select boundary edges ... Select objects or <select all>:", opts=SELOPTS)
    allm = not cut
    while True:
        r = yield from c.entity("Select object to extend or shift-select to trim:", filt=lambda e: e.dxftype() in ("LINE", "ARC", "LWPOLYLINE"))
        if r is None or isinstance(r, str): return
        h, pt = r; e = c.doc.get(h)
        srcs = [c.doc.get(x) for x in (cut if not allm else [q.dxf.handle for q in c.doc.entities() if c.doc.visible(q)]) if x != h and c.doc.get(x) is not None]
        parts = [pp for s in srcs for pp in cutter_parts(c, s)]
        P = c.doc.poly_of(e)
        if c.h.shift_down():
            res = G.trim_poly(P, parts, pt)
            if res is None: c.say("Object does not intersect an edge."); continue
            _replace(c, e, res)
        else:
            R = G.extend_poly(P, parts, pt)
            if R is None: c.say("No edge in that direction."); continue
            if e.dxftype() == "LWPOLYLINE":
                e.set_points([(x, y, 0, 0, b) for x, y, b in R.v], format="xyseb")
            else: _replace(c, e, [R])
        c.changed()


# ------------------------------------------------------------------ FILLET / CHAMFER
def _line_of(c, h):
    e = c.doc.get(h)
    if e.dxftype() == "LINE": return e, ((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y))
    return e, None


def _set_line(e, a, b): e.dxf.start = (a[0], a[1], 0); e.dxf.end = (b[0], b[1], 0)


@command("FILLET", "F", cat="Modify")
def cmd_fillet(c):
    multi = False
    while True:
        rad = c.sysvar("filletrad"); trim = c.sysvar("trimmode")
        r1 = yield from c.entity("Select first object or [Polyline/Radius/Trim/Multiple] (R=%g):" % rad, opts=["Polyline", "Radius", "Trim", "Multiple"], filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
        if r1 is None: return
        if r1 == "Radius":
            v = yield from c.dist("Specify fillet radius <%g>:" % rad, default=rad)
            if v is not None and not isinstance(v, str): c.h.sv["filletrad"] = v
            continue
        if r1 == "Trim":
            v = yield from c.keyword("Enter Trim mode option [Trim/No trim] <Trim>:", ["Trim", "No trim"], default="Trim"); c.h.sv["trimmode"] = (v != "No trim"); continue
        if r1 == "Multiple": multi = True; continue
        if r1 == "Polyline":
            rp = yield from c.entity("Select 2D polyline:", filt=lambda e: e.dxftype() == "LWPOLYLINE")
            if rp is None or isinstance(rp, str): return
            e = c.doc.get(rp[0]); P = c.doc.poly_of(e); Q, ok, fail = G.fillet_poly(P, rad)
            e.set_points([(x, y, 0, 0, b) for x, y, b in Q.v], format="xyseb"); c.say(f"{ok} were filleted" + (f", {fail} skipped" if fail else "")); c.changed()
            if not multi: return
            continue
        h1, p1 = r1
        r2 = yield from c.entity("Select second object or shift-select to apply corner:", filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
        if r2 is None or isinstance(r2, str): return
        h2, p2 = r2; e1, l1 = _line_of(c, h1); e2, l2 = _line_of(c, h2)
        if l1 is None or l2 is None: c.say("Use FILLET > Polyline for polylines; only LINE-LINE here."); return
        R = 0.0 if c.h.shift_down() else rad
        res = G.fillet_lines(l1, l2, p1, p2, R)
        if isinstance(res, str): c.say(res); continue
        if trim: _set_line(e1, *res["line1"]); _set_line(e2, *res["line2"])
        if res["arc"]:
            ctr, rr, a1, a2 = res["arc"]; c.msp.add_arc(ctr, rr, math.degrees(a1) % 360, math.degrees(a2) % 360, dxfattribs=c.doc.attribs())
        c.changed()
        if not multi: return


@command("CHAMFER", "CHA", cat="Modify")
def cmd_chamfer(c):
    multi = False
    while True:
        d1, d2_ = c.sysvar("chamfer")
        r1 = yield from c.entity("Select first line or [Polyline/Distance/Trim/Multiple] (D1=%g,D2=%g):" % (d1, d2_), opts=["Polyline", "Distance", "Trim", "Multiple"], filt=lambda e: e.dxftype() in ("LINE", "LWPOLYLINE"))
        if r1 is None: return
        if r1 == "Distance":
            a = yield from c.dist("Specify first chamfer distance <%g>:" % d1, default=d1); b = yield from c.dist("Specify second chamfer distance <%g>:" % (a or d1), default=a)
            if a is not None and b is not None and not isinstance(a, str) and not isinstance(b, str): c.h.sv["chamfer"] = (a, b)
            continue
        if r1 == "Trim":
            v = yield from c.keyword("Enter Trim mode option [Trim/No trim] <Trim>:", ["Trim", "No trim"], default="Trim"); c.h.sv["trimmode"] = (v != "No trim"); continue
        if r1 == "Multiple": multi = True; continue
        if r1 == "Polyline":
            rp = yield from c.entity("Select 2D polyline:", filt=lambda e: e.dxftype() == "LWPOLYLINE")
            if rp is None or isinstance(rp, str): return
            e = c.doc.get(rp[0]); Q, ok, fail = G.fillet_poly(c.doc.poly_of(e), 0.0, chamfer=(d1, d2_))
            e.set_points([(x, y, 0, 0, b) for x, y, b in Q.v], format="xyseb"); c.say(f"{ok} were chamfered"); c.changed()
            if not multi: return
            continue
        h1, p1 = r1
        r2 = yield from c.entity("Select second line or shift-select to apply corner:", filt=lambda e: e.dxftype() == "LINE")
        if r2 is None or isinstance(r2, str): return
        h2, p2 = r2; e1, l1 = _line_of(c, h1); e2, l2 = _line_of(c, h2)
        if l1 is None or l2 is None: c.say("Only LINE objects (use Polyline option for polylines)."); return
        dd = (0.0, 0.0) if c.h.shift_down() else (d1, d2_)
        res = G.chamfer_lines(l1, l2, p1, p2, *dd)
        if isinstance(res, str): c.say(res); continue
        if c.sysvar("trimmode"): _set_line(e1, *res["line1"]); _set_line(e2, *res["line2"])
        if dd != (0.0, 0.0): c.msp.add_line((*res["seg"][0], 0), (*res["seg"][1], 0), dxfattribs=c.doc.attribs())
        c.changed()
        if not multi: return


# ------------------------------------------------------------------ STRETCH
def stretch_entity(c, e, win, dx, dy):
    x0, y0, x1, y1 = win; ins = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1; t = e.dxftype(); mv = Matrix44.translate(dx, dy, 0)
    if t == "LINE":
        s = (e.dxf.start.x, e.dxf.start.y); en = (e.dxf.end.x, e.dxf.end.y); a, b = ins(s), ins(en)
        if a: e.dxf.start = (s[0] + dx, s[1] + dy, 0)
        if b: e.dxf.end = (en[0] + dx, en[1] + dy, 0)
        return a or b
    if t == "LWPOLYLINE":
        pts = list(e.get_points("xyseb")); ch = False
        for i, p in enumerate(pts):
            if ins((p[0], p[1])): pts[i] = (p[0] + dx, p[1] + dy, p[2], p[3], p[4]); ch = True
        if ch: e.set_points(pts, format="xyseb")
        return ch
    if t in ("CIRCLE", "ARC", "ELLIPSE"):
        if ins((e.dxf.center.x, e.dxf.center.y)): e.transform(mv); return True
        return False
    if t in ("TEXT", "MTEXT", "INSERT"):
        if ins((e.dxf.insert.x, e.dxf.insert.y)): e.transform(mv); return True
        return False
    if t == "POINT":
        if ins((e.dxf.location.x, e.dxf.location.y)): e.transform(mv); return True
        return False
    bb = c.h.geo(e)[2]
    if bb and bb[0] >= x0 and bb[2] <= x1 and bb[1] >= y0 and bb[3] <= y1: e.transform(mv); c.doc._post(e); return True
    return False


@command("STRETCH", "S", cat="Modify")
def cmd_stretch(c):
    c.h.last_window = None
    c.say("Select objects to stretch by crossing-window (right-to-left drag):")
    hs = yield from c.select("Select objects:", opts=["Crossing"])
    if not hs: return
    win = c.h.last_window
    if win is None: c.say("Use a crossing window (drag right to left)."); return
    b = yield from c.point("Specify base point or [Displacement]:", rubber=False)
    if b is None or isinstance(b, str): return
    def prev(q):
        dx, dy = q[0] - b[0], q[1] - b[1]; items = [("line", b, q)]
        for h in hs:
            e = c.doc.get(h)
            if e is None: continue
            bb = c.h.geo(e)[2]
            if bb and bb[0] >= win[0] and bb[2] <= win[2] and bb[1] >= win[1] and bb[3] <= win[3]: items.append(("ents", [h], Matrix44.translate(dx, dy, 0)))
        return items
    p = yield from c.point("Specify second point or <use first point as displacement>:", base=b, preview=prev)
    if p is None: dx, dy = b
    elif isinstance(p, str): return
    else: dx, dy = p[0] - b[0], p[1] - b[1]
    n = sum(1 for h in hs if c.doc.get(h) is not None and c.doc._editable([h]) and stretch_entity(c, c.doc.get(h), win, dx, dy)); c.say(f"{n} object(s) stretched"); c.changed()


# ------------------------------------------------------------------ ARRAY
@command("ARRAY", "AR", "ARRAYRECT", "ARRAYPOLAR", cat="Modify")
def cmd_array(c):
    hs = yield from _sel(c)
    if not hs: return
    t = yield from c.keyword("Enter array type [Rectangular/Polar] <Rectangular>:", ["Rectangular", "Polar"], default="Rectangular")
    bb = c.doc.bbox(hs) or (0, 0, 1, 1); w = (bb[2] - bb[0]) or 1.0; h = (bb[3] - bb[1]) or 1.0
    if t == "Polar":
        ctr = yield from c.point("Specify center point of array:", rubber=False)
        if ctr is None or isinstance(ctr, str): return
        n = yield from c.integer("Enter number of items in array <6>:", default=6)
        if n is None: return
        a = yield from c.angle("Specify the angle to fill (+=ccw, -=cw) <360>:", default=2 * PI)
        if a is None or isinstance(a, str): return
        rot = yield from c.keyword("Rotate arrayed items? [Yes/No] <Yes>:", ["Yes", "No"], default="Yes")
        c.doc.array_polar(hs, ctr, int(n), a, rotate_items=(rot != "No")); c.changed(); return
    rows = yield from c.integer("Enter the number of rows <3>:", default=3); cols = yield from c.integer("Enter the number of columns <4>:", default=4)
    if rows is None or cols is None: return
    dr = yield from c.dist("Specify the distance between rows:", default=round(h * 1.5, 6)); dc = yield from c.dist("Specify the distance between columns:", default=round(w * 1.5, 6))
    if dr is None or dc is None or isinstance(dr, str) or isinstance(dc, str): return
    c.doc.array_rect(hs, int(rows), int(cols), dr, dc); c.changed()


@command("BREAK", "BR", cat="Modify")
def cmd_break(c):
    r = yield from c.entity("Select object:", filt=lambda e: e.dxftype() in POLYABLE)
    if r is None or isinstance(r, str): return
    h, p1 = r; e = c.doc.get(h)
    q = yield from c.point("Specify second break point or [First point]:", opts=["First point"], rubber=False)
    if q is None: return
    if q == "First point":
        p1 = yield from c.point("Specify first break point:", rubber=False)
        if p1 is None: return
        q = yield from c.point("Specify second break point:", base=p1)
        if q is None: return
    P = c.doc.poly_of(e); res = G.break_poly(P, p1, q)
    if e.dxftype() == "CIRCLE" and len(res) == 1 and res[0].closed: c.say("Pick two different points on a circle."); return
    _replace(c, e, res); c.changed()


@command("BREAKATPOINT", cat="Modify")
def cmd_breakatpoint(c):
    r = yield from c.entity("Select object:", filt=lambda e: e.dxftype() in ("LINE", "ARC", "LWPOLYLINE"))
    if r is None or isinstance(r, str): return
    e = c.doc.get(r[0]); q = yield from c.point("Specify break point:", rubber=False)
    if q is None or isinstance(q, str): return
    P = c.doc.poly_of(e); _d, g, pt = P.closest(q); n = len(P.parts())
    if P.closed: c.say("Closed objects cannot be broken at a point."); return
    res = []
    if g > 1e-9: res.append(P.piece(0.0, g))
    if g < n - 1e-9: res.append(P.piece(g, float(n)))
    _replace(c, e, res); c.changed()


@command("JOIN", "J", cat="Modify")
def cmd_join(c):
    hs = yield from c.select("Select source object or objects to join:", filt=lambda e: e.dxftype() in ("LINE", "ARC", "LWPOLYLINE"), opts=SELOPTS)
    if not hs: return
    ents = [c.doc.get(h) for h in hs]; polys = [c.doc.poly_of(e) for e in ents]
    res = G.join_polys(polys)
    if len(res) >= len(polys): c.say("0 objects joined"); return
    like = ents[0]
    for P in res: c.doc.add_poly_like(P, like=like, kind="poly" if len(P.parts()) > 1 else None)
    for e in ents: c.msp.delete_entity(e)
    c.say(f"{len(polys)} objects joined into {len(res)}"); c.changed()


@command("EXPLODE", "X", cat="Modify")
def cmd_explode(c):
    hs = yield from _sel(c)
    if not hs: return
    new = c.doc.explode(hs); c.say(f"{len(new)} object(s) created"); c.changed()


@command("PEDIT", "PE", cat="Modify")
def cmd_pedit(c):
    r = yield from c.entity("Select polyline or [Multiple]:", opts=["Multiple"], filt=lambda e: e.dxftype() in ("LINE", "ARC", "LWPOLYLINE"))
    if r is None or isinstance(r, str): return
    e = c.doc.get(r[0])
    if e.dxftype() != "LWPOLYLINE":
        v = yield from c.keyword("Object selected is not a polyline. Do you want to turn it into one? [Yes/No] <Y>:", ["Yes", "No"], default="Yes")
        if v == "No": return
        P = c.doc.poly_of(e); n = add_poly(c, [(x, y, b) for x, y, b in P.v], P.closed); c.msp.delete_entity(e); e = n; c.changed()
    while True:
        opts = ["Open" if e.closed else "Close", "Join", "Width", "Reverse", "eXit"]
        o = yield from c.keyword("Enter an option [%s]:" % "/".join(opts), opts, default="eXit")
        if o in (None, "eXit"): return
        if o == "Close": e.close(True)
        elif o == "Open": e.close(False)
        elif o == "Reverse":
            P = c.doc.poly_of(e); parts = [p.reversed() for p in reversed(P.parts())]; Q = G.Poly.from_parts(parts, P.closed); e.set_points([(x, y, 0, 0, b) for x, y, b in Q.v], format="xyseb")
        elif o == "Width":
            w = yield from c.dist("Specify new width for all segments:", default=0.0)
            if w is None or isinstance(w, str): continue
            e.dxf.const_width = w
        elif o == "Join":
            hs = yield from c.select("Select objects to join:", filt=lambda x: x.dxftype() in ("LINE", "ARC", "LWPOLYLINE"), opts=SELOPTS)
            others = [c.doc.get(h) for h in hs if h != e.dxf.handle]
            res = G.join_polys([c.doc.poly_of(e)] + [c.doc.poly_of(x) for x in others])
            if res:
                R = res[0]; e.set_points([(x, y, 0, 0, b) for x, y, b in R.v], format="xyseb"); e.close(R.closed)
                for x in others: c.msp.delete_entity(x)
        c.changed()


@command("LENGTHEN", "LEN", cat="Modify")
def cmd_lengthen(c):
    o = yield from c.keyword("Select an object or [DElta/Percent/Total]:", ["DElta", "Percent", "Total"], default="DElta")
    val = yield from c.number({"DElta": "Enter delta length <0>:", "Percent": "Enter percentage length <100>:", "Total": "Specify total length:"}[o], default=0.0 if o == "DElta" else 100.0 if o == "Percent" else None)
    if val is None: return
    while True:
        r = yield from c.entity("Select an object to change or [Undo]:", filt=lambda e: e.dxftype() in ("LINE", "ARC"))
        if r is None or isinstance(r, str): return
        e = c.doc.get(r[0]); pt = r[1]
        if e.dxftype() == "LINE":
            s = (e.dxf.start.x, e.dxf.start.y); en = (e.dxf.end.x, e.dxf.end.y); L = G.d2(s, en); newL = L + val if o == "DElta" else L * val / 100 if o == "Percent" else val
            if newL <= 1e-9: c.say("Resulting length too small."); continue
            u = G.unit(G.sub(en, s))
            if G.d2(pt, en) <= G.d2(pt, s): e.dxf.end = (s[0] + u[0] * newL, s[1] + u[1] * newL, 0)
            else: e.dxf.start = (en[0] - u[0] * newL, en[1] - u[1] * newL, 0)
        else:
            rr = e.dxf.radius; a0 = math.radians(e.dxf.start_angle); sw = (math.radians(e.dxf.end_angle) - a0) % G.TAU; L = sw * rr
            newL = L + val if o == "DElta" else L * val / 100 if o == "Percent" else val; nsw = newL / rr
            if nsw <= 1e-9 or nsw >= G.TAU: c.say("Resulting length invalid."); continue
            ctr = (e.dxf.center.x, e.dxf.center.y); s = G.polar(ctr, a0, rr); en = G.polar(ctr, a0 + sw, rr)
            if G.d2(pt, en) <= G.d2(pt, s): e.dxf.end_angle = math.degrees(a0 + nsw) % 360
            else: e.dxf.start_angle = math.degrees(a0 + sw - nsw) % 360
        c.changed()


@command("ALIGN", "AL", cat="Modify")
def cmd_align(c):
    hs = yield from _sel(c)
    if not hs: return
    s1 = yield from c.point("Specify first source point:", rubber=False)
    if s1 is None: return
    d1 = yield from c.point("Specify first destination point:", base=s1)
    if d1 is None: return
    s2 = yield from c.point("Specify second source point:", rubber=False)
    if s2 is None:
        c.doc.move(hs, d1[0] - s1[0], d1[1] - s1[1]); c.changed(); return
    d2_ = yield from c.point("Specify second destination point:", base=d1)
    if d2_ is None: return
    sc = yield from c.keyword("Scale objects based on alignment points? [Yes/No] <No>:", ["Yes", "No"], default="No")
    a = G.ang(d1, d2_) - G.ang(s1, s2); k = (G.d2(d1, d2_) / max(G.d2(s1, s2), 1e-12)) if sc == "Yes" else 1.0
    m = Matrix44.chain(Matrix44.translate(-s1[0], -s1[1], 0), Matrix44.scale(k, k, k), Matrix44.z_rotate(a), Matrix44.translate(d1[0], d1[1], 0)); c.doc.transform(hs, m); c.changed()


@command("MATCHPROP", "MA", cat="Modify")
def cmd_matchprop(c):
    r = yield from c.entity("Select source object:")
    if r is None or isinstance(r, str): return
    src = c.doc.get(r[0])
    hs = yield from c.select("Select destination object(s) or [Settings]:", opts=SELOPTS)
    for h in hs or []:
        e = c.doc.get(h)
        if e is None: continue
        e.dxf.layer = src.dxf.layer
        for k in ("color", "linetype", "lineweight", "true_color", "ltscale"):
            if src.dxf.hasattr(k): e.dxf.set(k, src.dxf.get(k))
            elif e.dxf.hasattr(k): e.dxf.discard(k)
    c.changed()


def _along(P, s):
    for pa in P.parts():
        L = pa.length()
        if s <= L + 1e-9: return pa.at(min(max(s / max(L, 1e-12), 0.0), 1.0))
        s -= L
    return P.parts()[-1].q


@command("DIVIDE", "DIV", cat="Draw")
def cmd_divide(c):
    r = yield from c.entity("Select object to divide:", filt=lambda e: e.dxftype() in POLYABLE)
    if r is None or isinstance(r, str): return
    P = c.doc.poly_of(c.doc.get(r[0])); n = yield from c.integer("Enter the number of segments:", default=4)
    if not n or n < 2: return
    L = P.length(); rng = range(1, n + (1 if P.closed and False else 0))
    for k in rng: q = _along(P, L * k / n); c.msp.add_point((*q, 0), dxfattribs=c.doc.attribs())
    c.changed()


@command("MEASURE", "ME", cat="Draw")
def cmd_measure(c):
    r = yield from c.entity("Select object to measure:", filt=lambda e: e.dxftype() in POLYABLE)
    if r is None or isinstance(r, str): return
    P = c.doc.poly_of(c.doc.get(r[0])); d = yield from c.dist("Specify length of segment:")
    if not d or d <= 0: return
    L = P.length(); s = d
    while s < L - 1e-9: q = _along(P, s); c.msp.add_point((*q, 0), dxfattribs=c.doc.attribs()); s += d
    c.changed()


@command("BLOCK", "B", cat="Draw")
def cmd_block(c):
    name = yield from c.string("Enter block name:")
    if not name: return
    name = name.strip()
    if name in c.doc.doc.blocks: c.say("Block already exists."); return
    b = yield from c.point("Specify insertion base point:", rubber=False)
    if b is None or isinstance(b, str): return
    hs = yield from _sel(c)
    if not hs: return
    blk = c.doc.doc.blocks.new(name)
    for e in c.doc._editable(hs):
        cp = e.copy(); cp.transform(Matrix44.translate(-b[0], -b[1], 0)); blk.add_entity(cp)
    c.doc.erase(hs); c.msp.add_blockref(name, (b[0], b[1], 0), dxfattribs=c.doc.attribs()); c.say(f'Block "{name}" created'); c.changed()


@command("INSERT", "I", "DDINSERT", cat="Draw")
def cmd_insert(c):
    names = [b.name for b in c.doc.doc.blocks if not b.name.startswith("*") and not b.name.startswith("_")]
    if not names: c.say("No blocks defined (use BLOCK first)."); return
    c.say("Blocks: " + ", ".join(names))
    n = yield from c.string("Enter block name or [?] <%s>:" % names[0], default=names[0])
    if n not in names: c.say("Block not found."); return
    sc = c.sysvar("ins_scale", 1.0); rot = 0.0
    p = yield from c.point("Specify insertion point or [Scale/Rotate]:", opts=["Scale", "Rotate"], rubber=False)
    while p in ("Scale", "Rotate"):
        if p == "Scale":
            v = yield from c.number("Specify scale factor <%g>:" % sc, default=sc); sc = v or sc; c.h.sv["ins_scale"] = sc
        else:
            v = yield from c.angle("Specify rotation angle <0>:", default=0.0); rot = v or 0.0
        p = yield from c.point("Specify insertion point or [Scale/Rotate]:", opts=["Scale", "Rotate"], rubber=False)
    if p is None: return
    c.msp.add_blockref(n, (p[0], p[1], 0), dxfattribs={**c.doc.attribs(), "xscale": sc, "yscale": sc, "zscale": sc, "rotation": math.degrees(rot)}); c.changed()


@command("OVERKILL", cat="Modify")
def cmd_overkill(c):
    seen = set(); n = 0
    for e in list(c.doc.entities()):
        t = e.dxftype(); k = None
        if t == "LINE":
            a = (round(e.dxf.start.x, 6), round(e.dxf.start.y, 6)); b = (round(e.dxf.end.x, 6), round(e.dxf.end.y, 6)); k = (t, e.dxf.layer) + tuple(sorted((a, b)))
        elif t == "CIRCLE": k = (t, e.dxf.layer, round(e.dxf.center.x, 6), round(e.dxf.center.y, 6), round(e.dxf.radius, 6))
        elif t == "ARC": k = (t, e.dxf.layer, round(e.dxf.center.x, 6), round(e.dxf.center.y, 6), round(e.dxf.radius, 6), round(e.dxf.start_angle, 4), round(e.dxf.end_angle, 4))
        elif t == "POINT": k = (t, e.dxf.layer, round(e.dxf.location.x, 6), round(e.dxf.location.y, 6))
        if k is None: continue
        if k in seen: c.msp.delete_entity(e); n += 1
        else: seen.add(k)
    c.say(f"{n} duplicate object(s) deleted");
    if n: c.changed()
    return
    yield


@command("PURGE", "PU", cat="Utility")
def cmd_purge(c):
    n = c.doc.purge(); c.say(f"{n} unused item(s) purged")
    if n: c.changed()
    return
    yield


@command("SELECTALL", cat="Select")
def cmd_selectall(c):
    c.h.sel = {e.dxf.handle for e in c.doc.entities() if c.h._editable(e.dxf.handle)}; c.say(f"{len(c.h.sel)} found"); c.h.sel_changed.emit(); c.h.update()
    return
    yield


# ------------------------------------------------------------------ inquiry
@command("ID", cat="Inquiry")
def cmd_id(c):
    p = yield from c.point("Specify point:", rubber=False)
    if p is None or isinstance(p, str): return
    c.say(f"X = {p[0]:.4f}  Y = {p[1]:.4f}  Z = 0.0000")


@command("DIST", "DI", cat="Inquiry")
def cmd_dist(c):
    a = yield from c.point("Specify first point:", rubber=False)
    if a is None or isinstance(a, str): return
    b = yield from c.point("Specify second point:", base=a)
    if b is None or isinstance(b, str): return
    dx, dy = b[0] - a[0], b[1] - a[1]
    c.say(f"Distance = {math.hypot(dx, dy):.4f},  Angle in XY Plane = {math.degrees(math.atan2(dy, dx)) % 360:.4f},  Delta X = {dx:.4f}, Delta Y = {dy:.4f}")


@command("AREA", "AA", cat="Inquiry")
def cmd_area(c):
    p = yield from c.point("Specify first corner point or [Object]:", opts=["Object"], rubber=False)
    if p is None: return
    if p == "Object":
        r = yield from c.entity("Select objects:", filt=lambda e: e.dxftype() in POLYABLE)
        if r is None or isinstance(r, str): return
        e = c.doc.get(r[0])
        if e.dxftype() == "CIRCLE": c.say(f"Area = {PI * e.dxf.radius ** 2:.4f},  Circumference = {2 * PI * e.dxf.radius:.4f}"); return
        P = c.doc.poly_of(e); c.say(f"Area = {abs(G.poly_area(P)):.4f},  Perimeter = {P.length():.4f}" + ("" if P.closed else "  (open object: area computed as if closed)")); return
    pts = [p]
    while True:
        q = yield from c.point("Specify next corner point or <total>:", base=pts[-1], preview=lambda q: [("poly", pts + [q], True)])
        if q is None or isinstance(q, str): break
        pts.append(q)
    if len(pts) < 3: return
    P = G.Poly([(x, y, 0.0) for x, y in pts], True); c.say(f"Area = {abs(G.poly_area(P)):.4f},  Perimeter = {P.length():.4f}")


@command("LIST", "LI", "LS", cat="Inquiry")
def cmd_list(c):
    hs = yield from _sel(c)
    for h in hs or []:
        e = c.doc.get(h); t = e.dxftype(); L = [f"{t}   Layer: {e.dxf.layer}   Handle = {h}"]
        if t == "LINE": s, en = e.dxf.start, e.dxf.end; L.append(f"from ({s.x:.4f}, {s.y:.4f}) to ({en.x:.4f}, {en.y:.4f})  Length = {G.d2((s.x, s.y), (en.x, en.y)):.4f}  Angle = {math.degrees(G.ang((s.x, s.y), (en.x, en.y))) % 360:.2f}")
        elif t == "CIRCLE": L.append(f"center ({e.dxf.center.x:.4f}, {e.dxf.center.y:.4f})  radius {e.dxf.radius:.4f}  circumference {2 * PI * e.dxf.radius:.4f}  area {PI * e.dxf.radius ** 2:.4f}")
        elif t == "ARC": L.append(f"center ({e.dxf.center.x:.4f}, {e.dxf.center.y:.4f})  radius {e.dxf.radius:.4f}  start {e.dxf.start_angle:.2f}  end {e.dxf.end_angle:.2f}")
        elif t == "LWPOLYLINE": P = c.doc.poly_of(e); L.append(f"{'Closed' if e.closed else 'Open'}  vertices {len(e)}  length {P.length():.4f}" + (f"  area {abs(G.poly_area(P)):.4f}" if e.closed else ""))
        elif t in ("TEXT", "MTEXT"): L.append(f"at ({e.dxf.insert.x:.4f}, {e.dxf.insert.y:.4f})  text: {e.dxf.text if t == 'TEXT' else e.plain_text()}")
        elif t == "INSERT": L.append(f"block {e.dxf.name} at ({e.dxf.insert.x:.4f}, {e.dxf.insert.y:.4f})")
        for l in L: c.say(l)


# ------------------------------------------------------------------ view
@command("ZOOM", "Z", cat="View")
def cmd_zoom(c):
    r = yield from c.point("Specify corner of window, enter a scale factor (nX), or [All/Center/Extents/Previous/Scale/Window/Object]:", opts=["All", "Center", "Extents", "Previous", "Scale", "Window", "Object", "In", "Out"], number_ok=True, rubber=False)
    h = c.h
    if r is None: return
    if r in ("All", "Extents"): h.zoom_extents()
    elif r == "Previous": h.zoom_prev()
    elif r == "In": h.zoom_factor(2.0)
    elif r == "Out": h.zoom_factor(0.5)
    elif r == "Object":
        hs = yield from _sel(c)
        if hs: h.zoom_extents(hs)
    elif r == "Center":
        p = yield from c.point("Specify center point:", rubber=False)
        if p is None or isinstance(p, str): return
        hh = yield from c.dist("Enter magnification or height <%g>:" % (h.height() / h.scale), default=h.height() / h.scale)
        if hh: h._push_view(); h.cx, h.cy = p; h.scale = h.height() / hh; h.update()
    elif r == "Scale":
        k = yield from c.number("Enter a scale factor (nX or nXP):", default=1.0)
        if k: h.zoom_factor(k)
    elif isinstance(r, float): h.zoom_factor(r)
    elif isinstance(r, str) and r.endswith(("x", "xp")): h.zoom_factor(float(r.rstrip("xp")))
    elif r == "Window" or isinstance(r, tuple):
        p1 = r if isinstance(r, tuple) else (yield from c.point("Specify first corner:", rubber=False))
        if p1 is None or isinstance(p1, str): return
        p2 = yield from c.point("Specify opposite corner:", base=p1, preview=lambda q: [("rect", p1, q)])
        if p2 is None or isinstance(p2, str): return
        h.zoom_to(min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]), 0.0)


@command("PAN", "P", cat="View")
def cmd_pan(c):
    a = yield from c.point("Specify base point or displacement:", rubber=False)
    if a is None or isinstance(a, str): return
    b = yield from c.point("Specify second point:", base=a)
    if b is None or isinstance(b, str): return
    h = c.h; h._push_view(); h.cx -= b[0] - a[0]; h.cy -= b[1] - a[1]; h.update()


@command("REGEN", "RE", "REDRAW", "R", cat="View")
def cmd_regen(c):
    c.h.invalidate()
    return
    yield


# ------------------------------------------------------------------ layer
def _layer_of(c, msg):
    r = yield from c.entity(msg)
    if r is None or isinstance(r, str): return None
    return c.doc.get(r[0]).dxf.layer


@command("LAYER", "LA", "LAYERP", cat="Layer")
def cmd_layer(c):
    c.dialog("layers")
    return
    yield


@command("LAYMCUR", "LAYCUR", cat="Layer")
def cmd_laymcur(c):
    l = yield from _layer_of(c, "Select object whose layer will become current:")
    if l: c.doc.cur["layer"] = l; c.say(f"{l} is now the current layer."); c.h.modes_changed.emit()


def _layer_cmd(name, alias, msg, **kw):
    @command(name, *alias, cat="Layer")
    def cmd(c):
        while True:
            l = yield from _layer_of(c, msg)
            if not l: return
            c.doc.set_layer(l, **kw); c.say(f"Layer {l} " + ", ".join(f"{k}={v}" for k, v in kw.items())); c.changed(); c.h.modes_changed.emit()
    return cmd


_layer_cmd("LAYOFF", (), "Select an object on the layer to be turned off:", on=False)
_layer_cmd("LAYFRZ", (), "Select an object on the layer to be frozen:", freeze=True)
_layer_cmd("LAYLCK", (), "Select an object on the layer to be locked:", lock=True)


@command("LAYISO", cat="Layer")
def cmd_layiso(c):
    hs = yield from _sel(c, "Select objects on the layers to be isolated:")
    keep = {c.doc.get(h).dxf.layer for h in hs or []}
    if not keep: return
    c.h.sv["_layiso"] = {L["name"]: L["on"] for L in c.doc.layers()}
    for L in c.doc.layers():
        if L["name"] not in keep: c.doc.set_layer(L["name"], on=False)
    c.changed(); c.h.modes_changed.emit()


@command("LAYUNISO", cat="Layer")
def cmd_layuniso(c):
    for n, on in (c.h.sv.pop("_layiso", None) or {}).items():
        if n in c.doc.doc.layers: c.doc.set_layer(n, on=on)
    c.changed(); c.h.modes_changed.emit()
    return
    yield


def _all_layers_cmd(name, **kw):
    @command(name, cat="Layer")
    def cmd(c):
        for L in c.doc.layers(): c.doc.set_layer(L["name"], **kw)
        c.changed(); c.h.modes_changed.emit()
        return
        yield
_all_layers_cmd("LAYON", on=True); _all_layers_cmd("LAYTHW", freeze=False); _all_layers_cmd("LAYULK", lock=False)


@command("LAYDEL", cat="Layer")
def cmd_laydel(c):
    l = yield from _layer_of(c, "Select object on the layer to delete:")
    if not l or l == "0": return
    for e in list(c.msp):
        if e.dxf.layer == l: c.msp.delete_entity(e)
    if l == c.doc.cur["layer"]: c.doc.cur["layer"] = "0"
    try: c.doc.doc.layers.remove(l)
    except Exception: pass
    c.say(f"Layer {l} deleted with its objects."); c.changed(); c.h.modes_changed.emit()


@command("PROPERTIES", "PR", "CH", "MO", "PROPS", cat="Properties")
def cmd_props(c):
    c.dialog("props")
    return
    yield


@command("COLOR", "COL", cat="Properties")
def cmd_color(c):
    v = c.dialog("color", current=c.doc.cur["color"])
    if v is not None: c.doc.cur["color"] = v; c.h.modes_changed.emit()
    return
    yield


@command("LINETYPE", "LT", cat="Properties")
def cmd_linetype(c):
    v = c.dialog("linetype", current=c.doc.cur["linetype"])
    if v is not None: c.doc.cur["linetype"] = v; c.h.modes_changed.emit()
    return
    yield


@command("LWEIGHT", "LW", cat="Properties")
def cmd_lweight(c):
    v = yield from c.number("Enter lineweight in 1/100 mm (-1 = ByLayer) <%d>:" % c.doc.cur["lineweight"], default=float(c.doc.cur["lineweight"]))
    if v is not None: c.doc.cur["lineweight"] = int(v); c.h.modes_changed.emit()


@command("LTSCALE", "LTS", cat="Properties")
def cmd_ltscale(c):
    v = yield from c.number("Enter new linetype scale factor <%g>:" % c.h.sv["ltscale"], default=c.h.sv["ltscale"])
    if v and v > 0: c.h.sv["ltscale"] = v; c.h.update()


# ------------------------------------------------------------------ undo/clipboard/file
@command("UNDO", "U", cat="Utility")
def cmd_undo(c):
    n = c.doc.undo(); c.say(f"UNDO ({n})" if n else "Nothing to undo"); c.h.sel.clear(); c.h.invalidate(); c.h.doc_changed.emit()
    return
    yield


@command("REDO", cat="Utility")
def cmd_redo(c):
    n = c.doc.redo(); c.say("REDO" if n else "Nothing to redo"); c.h.sel.clear(); c.h.invalidate(); c.h.doc_changed.emit()
    return
    yield


@command("COPYCLIP", cat="Utility")
def cmd_copyclip(c):
    hs = yield from _sel(c)
    if not hs: return
    c.h.clip = c.doc.to_clip(hs); c.say(f"{len(hs)} object(s) copied to clipboard")


@command("CUTCLIP", cat="Utility")
def cmd_cutclip(c):
    hs = yield from _sel(c)
    if not hs: return
    c.h.clip = c.doc.to_clip(hs); c.doc.erase(hs); c.changed()


@command("PASTECLIP", cat="Utility")
def cmd_pasteclip(c):
    if not c.h.clip: c.say("Clipboard is empty."); return
    before = {e.dxf.handle for e in c.msp}
    c.doc.from_clip(c.h.clip); new = [e.dxf.handle for e in c.msp if e.dxf.handle not in before]; c.h.invalidate()
    if not new: return
    bb = c.doc.bbox(new); base = (bb[0], bb[1])
    p = yield from c.point("Specify insertion point:", base=base, preview=lambda q: [("rect", base, q)] if False else [("ents", new, Matrix44.translate(q[0] - base[0], q[1] - base[1], 0))])
    if p is None or isinstance(p, str):
        c.doc.erase(new); c.changed(); return
    c.doc.move(new, p[0] - base[0], p[1] - base[1]); c.changed()


@command("NEW", "QNEW", cat="File")
def cmd_new(c):
    if c.doc.dirty and not c.dialog("confirm", text="Discard unsaved changes in the drawing?"): return
    from ..core.caddoc import CadDoc
    c.h.set_doc(CadDoc())
    return
    yield


@command("OPEN", cat="File")
def cmd_open(c):
    path = c.dialog("file_open")
    if not path: return
    if c.doc.dirty and not c.dialog("confirm", text="Discard unsaved changes in the drawing?"): return
    from ..core.caddoc import CadDoc
    try: c.h.set_doc(CadDoc(path)); c.say(f"Opened {path}")
    except Exception as ex: c.say(f"Cannot open: {ex}")
    return
    yield


@command("QSAVE", "SAVE", cat="File")
def cmd_qsave(c):
    path = c.doc.path or c.dialog("file_save", filter="AutoCAD DXF (*.dxf)", default="drawing.dxf")
    if not path: return
    if not path.lower().endswith(".dxf"): path += ".dxf"
    c.doc.save(path); c.say(f"Saved {path}"); c.h.doc_changed.emit()
    return
    yield


@command("SAVEAS", cat="File")
def cmd_saveas(c):
    path = c.dialog("file_save", filter="AutoCAD DXF (*.dxf)", default=c.doc.path or "drawing.dxf")
    if not path: return
    if not path.lower().endswith(".dxf"): path += ".dxf"
    c.doc.save(path); c.say(f"Saved {path}"); c.h.doc_changed.emit()
    return
    yield


@command("PLOT", "PRINT", "EXPORT", "EXP", cat="File")
def cmd_plot(c):
    path = c.dialog("file_save", filter="PDF (*.pdf);;PNG image (*.png)", default="drawing.pdf")
    if not path: return
    if path.lower().endswith(".png"): c.h.render_to_image(2400, 1600, white=True).save(path)
    else:
        if not path.lower().endswith(".pdf"): path += ".pdf"
        c.h.export_pdf(path)
    c.say(f"Plotted to {path}")
    return
    yield


# ------------------------------------------------------------------ toggles & settings
def _toggle(name, key):
    @command(name, cat="Settings")
    def cmd(c):
        c.h.toggle(key)
        return
        yield
    return cmd


for _n, _k in (("ORTHO", "ortho"), ("POLAR", "polar"), ("GRID", "grid"), ("SNAP", "snap"), ("OSNAP", "osnap"), ("DYN", "dyn"), ("LWDISPLAY", "lwt")): _toggle(_n, _k)
ALIASES.update({"OS": "OSNAP", "GR": "GRID", "SN": "SNAP", "LWT": "LWDISPLAY"})


@command("DSETTINGS", "DS", "SE", "OSETTINGS", "DDOSNAP", cat="Settings")
def cmd_dsettings(c):
    c.dialog("dsettings")
    return
    yield


@command("HELP", "?", cat="Settings")
def cmd_help(c):
    cats = {}
    for n, en in REGISTRY.items(): cats.setdefault(en.cat or "Other", []).append(n)
    inv = {}
    for a, n in ALIASES.items(): inv.setdefault(n, []).append(a)
    for k, v in cats.items():
        c.say(f"[{k}]  " + "  ".join(n + ("(" + ",".join(sorted(inv.get(n, []))) + ")" if inv.get(n) else "") for n in sorted(v)))
    return
    yield


# ------------------------------------------------------------------ jembatan ke SWMM
@command("FROMMODEL", cat="SWMM")
def cmd_frommodel(c):
    """Salin geometri jaringan SWMM yang sedang terbuka ke gambar (layer SWMM_LINK / SWMM_NODE / SWMM_TEXT)."""
    data = c.h.model_provider() if getattr(c.h, "model_provider", None) else None
    if not data or not (data["nodes"] or data["links"]): c.say("No SWMM model open."); return
    for n, col in (("SWMM_LINK", 4), ("SWMM_NODE", 1), ("SWMM_TEXT", 3), ("SWMM_CATCH", 3)): c.doc.add_layer(n, col)
    h = max(1.0, c.h.sv["textsize"])
    for (name, x1, y1, x2, y2) in data["links"]: c.msp.add_line((x1, y1, 0), (x2, y2, 0), dxfattribs={"layer": "SWMM_LINK"})
    for (name, x, y, kind) in data["nodes"]:
        c.msp.add_circle((x, y), h * 0.6, dxfattribs={"layer": "SWMM_NODE"}); c.msp.add_text(name, height=h * 0.8, dxfattribs={"layer": "SWMM_TEXT", "insert": (x + h, y + h)})
    for (name, pts) in data.get("catch", []): c.msp.add_lwpolyline([(x, y) for x, y in pts], close=True, dxfattribs={"layer": "SWMM_CATCH"})
    c.say(f"{len(data['nodes'])} nodes, {len(data['links'])} links copied."); c.changed(); c.h.zoom_extents()
    return
    yield


@command("TOMODEL", cat="SWMM")
def cmd_tomodel(c):
    """Kirim gambar ini ke SWMM Studio sebagai input CAD (dialog impor layer akan terbuka)."""
    if getattr(c.h, "to_model_hook", None) is None: c.say("Not available."); return
    c.h.to_model_hook(); return
    yield


@command("BACKDROP", "SWMMBACKDROP", cat="SWMM")
def cmd_backdrop(c):
    """Pakai gambar ini sebagai backdrop berskala di bawah jaringan SWMM."""
    if getattr(c.h, "backdrop_hook", None) is None: c.say("Not available."); return
    c.h.backdrop_hook(); return
    yield
