"""Geometri 2D untuk perintah edit ala AutoCAD (TRIM, EXTEND, FILLET, CHAMFER, OFFSET, BREAK, JOIN, ...).  Tanpa Qt.

Semua objek lurus/lengkung (LINE, ARC, CIRCLE, LWPOLYLINE dengan bulge) diubah ke `Poly`: daftar vertex (x, y, bulge) + flag tertutup.
Satu "bagian" (Part) = satu segmen: garis atau busur.  Parameter t pada bagian: 0 = awal, 1 = akhir (boleh di luar [0,1] untuk EXTEND).
"""
from __future__ import annotations
import math
from dataclasses import dataclass

EPS = 1e-9
TAU = 2 * math.pi


def d2(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def ang(a, b): return math.atan2(b[1] - a[1], b[0] - a[0])
def nang(a): return a % TAU
def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def mul(a, k): return (a[0] * k, a[1] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1]
def cross(a, b): return a[0] * b[1] - a[1] * b[0]
def unit(a):
    l = math.hypot(*a); return (a[0] / l, a[1] / l) if l > EPS else (0.0, 0.0)
def polar(c, a, r): return (c[0] + r * math.cos(a), c[1] + r * math.sin(a))
def same(a, b, tol=1e-7): return d2(a, b) <= tol


def bulge_of(sweep: float) -> float:
    """sweep bertanda (CCW +) -> bulge."""
    return math.tan(sweep / 4.0)


# ------------------------------------------------------------------ bagian (segmen)
@dataclass
class Part:
    p: tuple
    q: tuple
    b: float = 0.0        # bulge; 0 = garis

    @property
    def is_arc(self): return abs(self.b) > 1e-12

    def arc(self):
        """-> (center, r, a_start, sweep) ; sweep bertanda (CCW +), mulai dari p."""
        th = 4 * math.atan(self.b); c = d2(self.p, self.q)
        r = c / (2 * math.sin(abs(th) / 2)); mid = ((self.p[0] + self.q[0]) / 2, (self.p[1] + self.q[1]) / 2)
        d = unit(sub(self.q, self.p)); nl = (-d[1], d[0]); k = r * math.cos(th / 2) * (1 if self.b > 0 else -1)
        ctr = (mid[0] + nl[0] * k, mid[1] + nl[1] * k)
        return ctr, r, ang(ctr, self.p), th

    def length(self):
        if not self.is_arc: return d2(self.p, self.q)
        _, r, _, th = self.arc(); return abs(th) * r

    def at(self, t: float):
        if not self.is_arc: return (self.p[0] + (self.q[0] - self.p[0]) * t, self.p[1] + (self.q[1] - self.p[1]) * t)
        c, r, a0, th = self.arc(); return polar(c, a0 + th * t, r)

    def t_of(self, pt) -> float:
        """parameter titik terdekat pada geometri tak-terbatas (garis/lingkaran), tidak dibatasi."""
        if not self.is_arc:
            dd = sub(self.q, self.p); L2 = dot(dd, dd)
            return 0.0 if L2 < EPS else dot(sub(pt, self.p), dd) / L2
        c, r, a0, th = self.arc(); a = ang(c, pt); rel = (a - a0) % TAU if th > 0 else (a0 - a) % TAU
        t = rel / abs(th)
        return t if rel <= abs(th) + 1e-9 else (t if rel - abs(th) < TAU - rel else t - TAU / abs(th))

    def closest(self, pt):
        t = min(max(self.t_of(pt), 0.0), 1.0); q = self.at(t); return q, d2(q, pt), t

    def sub(self, t0: float, t1: float) -> "Part":
        a, b = self.at(t0), self.at(t1)
        if not self.is_arc: return Part(a, b, 0.0)
        _, _, _, th = self.arc(); return Part(a, b, bulge_of(th * (t1 - t0)))

    def reversed(self) -> "Part": return Part(self.q, self.p, -self.b)


def _circle_pts(c1, r1, c2, r2):
    d = d2(c1, c2)
    if d < EPS or d > r1 + r2 + 1e-9 or d < abs(r1 - r2) - 1e-9: return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d); h2 = r1 * r1 - a * a; h = math.sqrt(max(h2, 0.0))
    m = (c1[0] + a * (c2[0] - c1[0]) / d, c1[1] + a * (c2[1] - c1[1]) / d); ux, uy = (c2[0] - c1[0]) / d, (c2[1] - c1[1]) / d
    pts = [(m[0] - h * uy, m[1] + h * ux)]
    if h > 1e-9: pts.append((m[0] + h * uy, m[1] - h * ux))
    return pts


def intersect_parts(A: Part, B: Part, ext_a=False, ext_b=False):
    """-> list (t_a, t_b, pt)."""
    out = []
    lo, hi = -1e-9, 1 + 1e-9
    if not A.is_arc and not B.is_arc:
        r = sub(A.q, A.p); s = sub(B.q, B.p); den = cross(r, s)
        if abs(den) < 1e-14: return []
        qp = sub(B.p, A.p); t = cross(qp, s) / den; u = cross(qp, r) / den
        if (ext_a or lo <= t <= hi) and (ext_b or lo <= u <= hi): out.append((t, u, A.at(t)))
        return out
    if A.is_arc and B.is_arc:
        ca, ra, _, _ = A.arc(); cb, rb, _, _ = B.arc(); pts = _circle_pts(ca, ra, cb, rb)
    else:
        L, Ar = (A, B) if not A.is_arc else (B, A)
        c, r, _, _ = Ar.arc(); d = sub(L.q, L.p); f = sub(L.p, c); aa = dot(d, d); bb = 2 * dot(f, d); cc = dot(f, f) - r * r
        disc = bb * bb - 4 * aa * cc; pts = []
        if aa > EPS and disc >= -1e-12:
            sq = math.sqrt(max(disc, 0.0)); ts = [(-bb - sq) / (2 * aa), (-bb + sq) / (2 * aa)] if sq > 1e-9 else [-bb / (2 * aa)]
            pts = [(L.p[0] + d[0] * t, L.p[1] + d[1] * t) for t in ts]
    for pt in pts:
        ta, tb = A.t_of(pt), B.t_of(pt)
        okA = ext_a or lo <= ta <= hi; okB = ext_b or lo <= tb <= hi
        if okA and okB: out.append((ta, tb, pt))
    return out


# ------------------------------------------------------------------ polyline umum
@dataclass
class Poly:
    v: list            # [(x, y, bulge)]
    closed: bool = False

    def parts(self) -> list:
        n = len(self.v); m = n if self.closed else n - 1
        return [Part(self.v[i][:2], self.v[(i + 1) % n][:2], self.v[i][2]) for i in range(max(m, 0))]

    @staticmethod
    def from_parts(parts: list, closed=False) -> "Poly":
        if not parts: return Poly([], False)
        v = [(p.p[0], p.p[1], p.b) for p in parts]
        if not closed: v.append((parts[-1].q[0], parts[-1].q[1], 0.0))
        return Poly(v, closed)

    def length(self): return sum(p.length() for p in self.parts())

    def closest(self, pt):
        best = None
        for i, p in enumerate(self.parts()):
            q, dd, t = p.closest(pt)
            if best is None or dd < best[0]: best = (dd, i + t, q)
        return best          # (dist, g, point) ; g = indeks + t

    def at(self, g: float):
        P = self.parts(); n = len(P)
        if n == 0: return self.v[0][:2]
        g = min(max(g, 0.0), n) if not self.closed else g % n if g != n else n
        i = min(int(g), n - 1); return P[i].at(g - i)

    def piece(self, g0: float, g1: float) -> "Poly":
        """bagian terbuka dari g0 ke g1 (g1 > g0; pada polyline tertutup boleh melewati n)."""
        P = self.parts(); n = len(P); out = []
        i = int(math.floor(g0 + 1e-12)); g = g0
        while g < g1 - 1e-12:
            k = i % n; nxt = min(i + 1, g1); t0 = g - i; t1 = nxt - i
            seg = P[k]
            if t1 - t0 > 1e-12: out.append(seg.sub(t0, t1))
            g = nxt; i += 1
        return Poly.from_parts(out, False)

    def intersections(self, other_parts: list, ext_self=False):
        """parameter global g sepanjang self untuk perpotongan dengan bagian-bagian lain: [(g, pt)]"""
        res = []
        for i, a in enumerate(self.parts()):
            for b in other_parts:
                for ta, _tb, pt in intersect_parts(a, b, ext_a=ext_self):
                    res.append((i + ta, pt))
        return res


def dedupe(vals, tol=1e-7):
    out = []
    for g, pt in sorted(vals, key=lambda x: x[0]):
        if not out or abs(g - out[-1][0]) > tol: out.append((g, pt))
    return out


# ------------------------------------------------------------------ TRIM / EXTEND / BREAK
def trim_poly(P: Poly, cutters: list, pick) -> list:
    """Hapus bagian P di sekitar titik pick yang dibatasi perpotongan dengan `cutters` (daftar Part).
    -> daftar Poly sisa, atau None bila tidak ada perpotongan."""
    n = len(P.parts())
    if n == 0: return None
    G = dedupe(P.intersections(cutters))
    if P.closed and len(G) < 2: return None
    if not P.closed and not G: return None
    _d, gp, _q = P.closest(pick)
    gs = [g for g, _ in G]
    lower = [g for g in gs if g < gp - 1e-9]; upper = [g for g in gs if g > gp + 1e-9]
    if P.closed:
        prev = max(lower) if lower else max(gs) - n; nxt = min(upper) if upper else min(gs) + n
        if abs(nxt - prev) < 1e-9: return None
        return [P.piece(nxt, prev + n)]
    out = []
    if lower: out.append(P.piece(0.0, max(lower)))
    if upper: out.append(P.piece(min(upper), float(n)))
    return out


def extend_poly(P: Poly, boundaries: list, pick) -> Poly | None:
    """Perpanjang ujung terdekat dari pick sampai batas terdekat. -> Poly baru atau None."""
    if P.closed or len(P.v) < 2: return None
    parts = P.parts(); d_s = d2(pick, parts[0].p); d_e = d2(pick, parts[-1].q)
    at_end = d_e <= d_s; seg = parts[-1] if at_end else parts[0]
    best = None
    for b in boundaries:
        for ta, _tb, pt in intersect_parts(seg, b, ext_a=True):
            if at_end and ta > 1 + 1e-7:
                if best is None or ta < best[0]: best = (ta, pt)
            if not at_end and ta < -1e-7:
                if best is None or ta > best[0]: best = (ta, pt)
    if best is None: return None
    ta, _pt = best
    if seg.is_arc and abs(ta if at_end else 1 - ta) * abs(seg.arc()[3]) > TAU: return None
    new = seg.sub(0.0, ta) if at_end else seg.sub(ta, 1.0)
    parts = parts[:-1] + [new] if at_end else [new] + parts[1:]
    # sambungkan ulang (ujung lain bergeser = tetap)
    return Poly.from_parts(parts, False)


def break_poly(P: Poly, p1, p2) -> list:
    """BREAK pada dua titik -> Poly sisa (0..2). Untuk titik yang sama = pecah di satu titik."""
    n = len(P.parts()); g1 = P.closest(p1)[1]; g2 = P.closest(p2)[1]
    if g1 > g2: g1, g2 = g2, g1
    if P.closed:
        if abs(g2 - g1) < 1e-9: return [P.piece(g1, g1 + n)] if False else [Poly(P.v, True)]
        return [P.piece(g2, g1 + n)]
    out = []
    if g1 > 1e-9: out.append(P.piece(0.0, g1))
    if g2 < n - 1e-9: out.append(P.piece(g2, float(n)))
    return out


def join_polys(polys: list, tol=1e-6) -> list:
    """Gabungkan Poly terbuka yang ujungnya bertemu. -> daftar Poly hasil."""
    pool = [Poly(list(p.v), p.closed) for p in polys]; done = []
    while pool:
        cur = pool.pop(0)
        if cur.closed: done.append(cur); continue
        changed = True
        while changed:
            changed = False
            for i, o in enumerate(pool):
                if o.closed: continue
                a, b = cur.parts(), o.parts(); cs, ce = a[0].p, a[-1].q; os_, oe = b[0].p, b[-1].q
                if same(ce, os_, tol): new = a + b
                elif same(ce, oe, tol): new = a + [x.reversed() for x in reversed(b)]
                elif same(cs, oe, tol): new = b + a
                elif same(cs, os_, tol): new = [x.reversed() for x in reversed(b)] + a
                else: continue
                pool.pop(i); cur = Poly.from_parts(new, False); changed = True; break
        parts = cur.parts()
        if len(parts) >= 2 and same(parts[0].p, parts[-1].q, tol): cur = Poly.from_parts(parts, True)
        done.append(cur)
    return done


# ------------------------------------------------------------------ FILLET / CHAMFER
def _corner(l1, l2, p1, p2):
    """l1,l2 = (a,b) garis lurus. -> (X, d1, d2, far1, far2) dengan d* = arah dari X ke sisi yang dipilih."""
    r = sub(l1[1], l1[0]); s = sub(l2[1], l2[0]); den = cross(r, s)
    if abs(den) < 1e-12: return None
    qp = sub(l2[0], l1[0]); t = cross(qp, s) / den; X = (l1[0][0] + r[0] * t, l1[0][1] + r[1] * t)
    def side(l, pk):
        dv = unit(sub(l[1], l[0])); sgn = 1.0 if dot(sub(pk, X), dv) >= 0 else -1.0; dd = (dv[0] * sgn, dv[1] * sgn)
        far = max(l, key=lambda e: dot(sub(e, X), dd)); return dd, far
    d1, f1 = side(l1, p1); d2_, f2 = side(l2, p2)
    return X, d1, d2_, f1, f2


def fillet_lines(l1, l2, p1, p2, radius):
    """-> dict(line1=(a,b), line2=(a,b), arc=(center, r, a0, a1)|None) atau None/str(error)."""
    c = _corner(l1, l2, p1, p2)
    if c is None: return "Lines are parallel"
    X, d1, d2_, f1, f2 = c
    if radius <= 1e-12: return dict(line1=(X, f1), line2=(X, f2), arc=None)
    cosphi = max(-1.0, min(1.0, dot(d1, d2_))); phi = math.acos(cosphi)
    if phi < 1e-6 or abs(phi - math.pi) < 1e-6: return "Lines are collinear"
    t = radius / math.tan(phi / 2)
    if dot(sub(f1, X), d1) < t - 1e-9 or dot(sub(f2, X), d2_) < t - 1e-9: return "Radius too large"
    T1, T2 = add(X, mul(d1, t)), add(X, mul(d2_, t)); bis = unit(add(d1, d2_)); cd = radius / math.sin(phi / 2); C = add(X, mul(bis, cd))
    a1, a2 = ang(C, T1), ang(C, T2)
    arc = (C, radius, a1, a2) if cross(sub(T1, C), sub(T2, C)) > 0 else (C, radius, a2, a1)
    return dict(line1=(T1, f1), line2=(T2, f2), arc=arc)


def chamfer_lines(l1, l2, p1, p2, dist1, dist2):
    c = _corner(l1, l2, p1, p2)
    if c is None: return "Lines are parallel"
    X, d1, d2_, f1, f2 = c
    if dot(sub(f1, X), d1) < dist1 - 1e-9 or dot(sub(f2, X), d2_) < dist2 - 1e-9: return "Distance too large"
    T1, T2 = add(X, mul(d1, dist1)), add(X, mul(d2_, dist2))
    return dict(line1=(T1, f1), line2=(T2, f2), seg=(T1, T2))


def fillet_poly(P: Poly, radius: float, chamfer=None):
    """Fillet (atau chamfer bila chamfer=(d1,d2)) semua sudut dari polyline bersegmen lurus. -> (Poly, jumlah sudut, jumlah gagal)."""
    pts = [v[:2] for v in P.v]; n = len(pts); out = []; ok = fail = 0
    idx = range(n) if P.closed else range(1, n - 1)
    cut = {}
    for i in idx:
        a, b, c = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        if P.v[(i - 1) % n][2] or P.v[i][2]: fail += 1; continue
        u, w = unit(sub(a, b)), unit(sub(c, b)); phi = math.acos(max(-1, min(1, dot(u, w))))
        if phi < 1e-6 or abs(phi - math.pi) < 1e-6: continue
        t1, t2 = (radius / math.tan(phi / 2),) * 2 if chamfer is None else chamfer
        if t1 > d2(a, b) - 1e-9 or t2 > d2(b, c) - 1e-9: fail += 1; continue
        cut[i] = (add(b, mul(u, t1)), add(b, mul(w, t2)), phi, cross(u, w)); ok += 1
    for i in range(n):
        if i in cut:
            T1, T2, phi, cr = cut[i]; sweep = math.pi - phi
            bu = 0.0 if chamfer is not None else (bulge_of(-sweep) if cr > 0 else bulge_of(sweep))
            out.append((T1[0], T1[1], bu)); out.append((T2[0], T2[1], 0.0))
        else: out.append((pts[i][0], pts[i][1], P.v[i][2]))
    return Poly(out, P.closed), ok, fail


# ------------------------------------------------------------------ OFFSET
def offset_poly(P: Poly, dist: float, side_pt):
    """Offset ke sisi tempat side_pt berada. Garis lurus & lingkaran/busur tepat; polyline bulge didekati (busur dipecah)."""
    from shapely.geometry import LineString, Polygon, Point
    parts = P.parts()
    if len(parts) == 1 and not P.closed:
        pa = parts[0]
        if not pa.is_arc:
            dv = unit(sub(pa.q, pa.p)); nl = (-dv[1], dv[0]); sgn = 1.0 if dot(sub(side_pt, pa.p), nl) >= 0 else -1.0
            sh = (nl[0] * dist * sgn, nl[1] * dist * sgn); return Poly([(pa.p[0] + sh[0], pa.p[1] + sh[1], 0.0), (pa.q[0] + sh[0], pa.q[1] + sh[1], 0.0)], False)
        c, r, a0, th = pa.arc(); r2 = r + dist if d2(side_pt, c) > r else r - dist
        if r2 <= 1e-9: return None
        return Poly([(*polar(c, a0, r2), pa.b), (*polar(c, a0 + th, r2), 0.0)], False)
    pts = flatten(P)
    if P.closed:
        poly = Polygon(pts); inside = poly.contains(Point(side_pt))
        g = poly.buffer(-dist if inside else dist, join_style=2, mitre_limit=10.0)
        if g.is_empty: return None
        if g.geom_type == "MultiPolygon": g = max(g.geoms, key=lambda x: x.area)
        co = list(g.exterior.coords)[:-1]; return Poly([(x, y, 0.0) for x, y in co], True)
    ls = LineString(pts); cl = ls.project(Point(side_pt)); q = ls.interpolate(cl); q2 = ls.interpolate(min(cl + 1e-6, ls.length))
    dv = unit(sub((q2.x, q2.y), (q.x, q.y))); nl = (-dv[1], dv[0]); sgn = 1.0 if dot(sub(side_pt, (q.x, q.y)), nl) >= 0 else -1.0
    off = ls.offset_curve(dist * sgn, join_style=2, mitre_limit=10.0)
    if off.is_empty: return None
    if off.geom_type == "MultiLineString": off = max(off.geoms, key=lambda x: x.length)
    return Poly([(x, y, 0.0) for x, y in off.coords], False)


def flatten(P: Poly, seg_deg=6.0):
    """Titik-titik hampiran polyline (busur dipecah)."""
    pts = []
    for p in P.parts():
        if not p.is_arc: pts.append(p.p)
        else:
            c, r, a0, th = p.arc(); k = max(2, int(abs(math.degrees(th)) / seg_deg))
            pts += [polar(c, a0 + th * i / k, r) for i in range(k)]
    last = P.parts()[-1].q if P.parts() else (P.v[0][:2] if P.v else (0, 0))
    if P.closed: return pts
    return pts + [last]


def poly_area(P: Poly) -> float:
    """luas bertanda (CCW +) termasuk busur."""
    a = 0.0
    for p in P.parts():
        a += (p.p[0] * p.q[1] - p.q[0] * p.p[1]) / 2
        if p.is_arc:
            _, r, _, th = p.arc(); a += r * r * (th - math.sin(th)) / 2
    return a
