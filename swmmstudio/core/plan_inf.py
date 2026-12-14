"""Gambar CAD saluran berbasis LAYOUT FILE CAD SALURAN (layer SALURAN U 80 = muka luar saluran sisi jalan).

SWMM hanya dipakai untuk: ukuran saluran, invert level, dan data bak kontrol. Bentuk/jalur saluran mengikuti garis INF:
  - muka luar sisi jalan = garis INF (flush), badan saluran menjauhi as jalan masterplan
  - link penyeberangan jalan (tak ada garis sejajar jalan) = garis lurus node-ke-node, saluran simetris
  - bentuk saluran digambar sebagai UNION footprint semua link -> pertemuan 2/3/4 saluran otomatis bersih
  - bak kontrol = persegi panjang di irisan strip saluran yang bertemu (lurus mengikuti arah saluran)
"""
from __future__ import annotations
import csv, json, math, os, re
from collections import defaultdict
from .inp import InpModel

WALL = 0.15
LAYER_INF = "SALURAN U 80"


# ---------------------------------------------------------------- baca layout INF
def read_inf_lines(dxf_path: str, bbox, cache: str | None = None, layer: str = LAYER_INF):
    if cache and os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(dxf_path):
        return [[tuple(p) for p in P] for P in json.load(open(cache))]
    import ezdxf
    ms = ezdxf.readfile(dxf_path).modelspace(); out = []
    inb = lambda x, y: bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]
    for e in ms.query(f'*[layer=="{layer}"]'):
        t = e.dxftype()
        if t == "LWPOLYLINE": P = [(p[0], p[1]) for p in e.get_points("xy")]; P = P + [P[0]] if e.closed else P
        elif t == "LINE": P = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
        else: continue
        if len(P) > 1 and any(inb(*q) for q in P): out.append(P)
    if cache: json.dump(out, open(cache, "w"))
    return out


# ---------------------------------------------------------------- graf garis INF
def build_graph(lines, node_xy: dict, tol=3.0, bridge=30.0):
    import networkx as nx
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union, substring
    U = unary_union([LineString(P) for P in lines if len(P) > 1]); segs = list(getattr(U, "geoms", [U]))
    cuts = {i: [] for i in range(len(segs))}
    for n, (x, y) in node_xy.items():
        p = Point(x, y)
        if U.distance(p) > tol: continue
        i = min(range(len(segs)), key=lambda i: segs[i].distance(p)); cuts[i].append((segs[i].project(p), n))
    for i, sg in enumerate(segs):
        for e in (Point(sg.coords[0]), Point(sg.coords[-1])):
            for j, sj in enumerate(segs):
                if j == i: continue
                dd = sj.distance(e)
                if 1e-6 < dd <= tol and min(e.distance(Point(sj.coords[0])), e.distance(Point(sj.coords[-1]))) > tol: cuts[j].append((sj.project(e), None))
    pieces = []
    for i, sg in enumerate(segs):
        cs = sorted(cuts[i]); pts = [(0, None)] + cs + [(sg.length, None)]
        for (s0, _), (s1, _) in zip(pts[:-1], pts[1:]):
            if s1 - s0 > 1e-6: pieces.append(substring(sg, s0, s1))
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    K = lambda c: (round(c[0], 2), round(c[1], 2))
    ks = sorted({K(c) for pc in pieces for c in (pc.coords[0], pc.coords[-1])})
    for k in ks: find(k)
    for a in range(len(ks)):
        for b in range(a + 1, len(ks)):
            if math.dist(ks[a], ks[b]) <= tol: parent[find(ks[a])] = find(ks[b])
    G = nx.Graph()
    for pc in pieces:
        a, b = find(K(pc.coords[0])), find(K(pc.coords[-1]))
        if a == b: continue
        if G.has_edge(a, b) and G[a][b]["length"] <= pc.length: continue
        G.add_edge(a, b, geom=pc, length=pc.length)
    nodekey = {}
    for i, sg in enumerate(segs):
        for s, n in cuts[i]:
            if n: p = sg.interpolate(s); nodekey[n] = find(K((p.x, p.y)))
    # jembatani celah antar-komponen: ujung menggantung <= `bridge` m dari garis lain
    def add_bridge(a, u, v, d):
        g = G[u][v]["geom"]; s = g.project(Point(a)); m = g.interpolate(s); mk = K((m.x, m.y))
        if mk not in (u, v) and 0.01 < s < g.length - 0.01:
            G.remove_edge(u, v); G.add_edge(u, mk, geom=substring(g, 0, s), length=s); G.add_edge(mk, v, geom=substring(g, s, g.length), length=g.length - s)
        else: mk = u if s < g.length / 2 else v
        if math.dist(a, mk) > 1e-6: G.add_edge(a, mk, geom=LineString([a, mk]), length=max(d, math.dist(a, mk)), bridge=True)
    for _ in range(3):
        comp = {}
        for ci, c in enumerate(nx.connected_components(G)):
            for v in c: comp[v] = ci
        ends = [v for v in G.nodes if G.degree(v) == 1]; done = False
        for a in ends:
            if a not in G or G.degree(a) != 1: continue
            best = None
            for u, v, dat in list(G.edges(data=True)):
                if comp.get(u) == comp.get(a): continue
                d = dat["geom"].distance(Point(a))
                if d <= bridge and (best is None or d < best[0]): best = (d, u, v)
            if best: add_bridge(a, best[1], best[2], best[0]); done = True; break
        if not done: break
        # (satu jembatan per putaran agar komponen diperbarui)
    return G, nodekey


def _orient(coords, start):
    return list(coords) if math.dist(coords[0], start) <= math.dist(coords[-1], start) else list(coords)[::-1]


def graph_path(G, ka, kb):
    import networkx as nx
    if ka not in G or kb not in G: return None
    try: p = nx.shortest_path(G, ka, kb, weight="length")
    except nx.NetworkXNoPath: return None
    pts = [ka]
    for u, v in zip(p[:-1], p[1:]):
        c = _orient(G[u][v]["geom"].coords, u)
        pts += [tuple(q) for q in c[1:]]
    return pts


def _clean(P, eps=0.05):
    out = [P[0]]
    for q in P[1:]:
        if math.dist(q, out[-1]) > eps: out.append(q)
    return out if len(out) > 1 else [P[0], P[-1]]


# ---------------------------------------------------------------- bantu geometri
def _unit(v):
    n = math.hypot(*v); return (v[0] / n, v[1] / n) if n > 1e-12 else (1.0, 0.0)


def _tangent(P, at_start=True, span=8.0):
    from shapely.geometry import LineString
    L = LineString(P); s = min(span, L.length)
    a, b = (L.interpolate(0), L.interpolate(s)) if at_start else (L.interpolate(L.length - s), L.interpolate(L.length))
    return _unit((b.x - a.x, b.y - a.y))


def _extend(P, e0, e1):
    P = list(P)
    if e0 > 0: t = _tangent(P, True); P = [(P[0][0] - t[0] * e0, P[0][1] - t[1] * e0)] + P
    if e1 > 0: t = _tangent(P, False); P = P + [(P[-1][0] + t[0] * e1, P[-1][1] + t[1] * e1)]
    return P


def _band(F, s, a, b, e0=0.0, e1=0.0):
    """strip antara offset a..b di sisi s (+1 kiri, -1 kanan) dari polyline F; s=0 -> simetris +-b."""
    from shapely.geometry import LineString
    L = LineString(_extend(F, e0, e1)); kw = dict(cap_style=2, join_style=2, mitre_limit=4.0)
    if s == 0: return L.buffer(b, **kw)
    big = L.buffer(s * b, single_sided=True, **kw)
    return big.difference(L.buffer(s * a, single_sided=True, **kw)) if a > 1e-9 else big


def clear_width(c):
    if c.shape == "TRAPEZOIDAL": return c.width + sum(c.side_slopes) * c.depth
    if c.shape == "CIRCULAR": return c.depth
    return c.width


# ---------------------------------------------------------------- jalur muka saluran per link
def link_faces(inp: InpModel, G, nodekey, lines, as_lines, spolys: dict, max_ratio=1.35):
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    nodes, cond = inp.nodes(), inp.conduits(); U = unary_union([LineString(P) for P in lines if len(P) > 1]); buf = U.buffer(1.5)
    ASL = [LineString(P) for P in as_lines]; out = {}
    for l, c in cond.items():
        a, b = nodes[c.from_node], nodes[c.to_node]; A, B = (a.x, a.y), (b.x, b.y); kind = "chord"; F = [A, B]; note = ""
        touch = [n for n in (c.from_node, c.to_node) if nodes[n].kind == "STORAGE" and n in spolys]
        if touch:                                       # sambungan inlet ke reservoir: node -> tepi poligon terdekat
            from shapely.geometry import Polygon
            poly = Polygon(spolys[touch[0]]); other = B if touch[0] == c.from_node else A
            on = c.from_node if touch[0] == c.to_node else c.to_node
            cen = poly.centroid; kind = "stub"; note = ""
            # arah saluran yang disadap (link buntu di node ini) -> inlet = sambungan TEGAK LURUS saluran itu menuju dinding reservoir
            t_dir = None
            for l2, c2 in cond.items():
                if l2 == l or on not in (c2.from_node, c2.to_node) or c2.from_node in spolys or c2.to_node in spolys: continue
                pn = nodes[c2.to_node if c2.from_node == on else c2.from_node]; t_dir = _unit((nodes[on].x - pn.x, nodes[on].y - pn.y)); break
            if poly.contains(Point(other)):
                F = [other, other]; kind = "stub_dalam"
                note = f"node {on} berada {poly.exterior.distance(Point(other)):.1f} m DI DALAM garis reservoir (badan saluran menimpa area reservoir)"
            else:
                q = poly.exterior.interpolate(poly.exterior.project(Point(other)))
                if t_dir:
                    n1 = (-t_dir[1], t_dir[0]); n2 = (t_dir[1], -t_dir[0]); tc = (cen.x - other[0], cen.y - other[1])
                    n = n1 if n1[0] * tc[0] + n1[1] * tc[1] > 0 else n2
                    x = LineString([other, (other[0] + n[0] * 60, other[1] + n[1] * 60)]).intersection(poly.exterior)
                    pts = [x] if x.geom_type == "Point" else [g for g in getattr(x, "geoms", []) if g.geom_type == "Point"]
                    if pts: q = min(pts, key=lambda g: g.distance(Point(other)))
                F = [other, (q.x, q.y)]
                if poly.exterior.distance(Point(other)) < 0.5: kind = "stub_dalam"; F = [other, other]
            F = F if touch[0] == c.to_node else F[::-1]
        elif c.from_node.startswith("RO_") or c.to_node.startswith("RO_"):
            kind = "outlet"; ro = c.from_node if c.from_node.startswith("RO_") else c.to_node; res = ro[3:]
            other = B if ro == c.from_node else A
            if res in spolys:
                from shapely.geometry import Polygon
                poly = Polygon(spolys[res]); cand = [v for v in G.nodes if math.dist(v, (poly.centroid.x, poly.centroid.y)) < 1e9]
                vstart = min(cand, key=lambda v: poly.exterior.distance(Point(v))); ko = nodekey.get(c.to_node if ro == c.from_node else c.from_node)
                path = graph_path(G, vstart, ko) if ko else None
                q = poly.exterior.interpolate(poly.exterior.project(Point(vstart)))
                F = [(q.x, q.y)] + (path or [vstart, other])
                F = _clean(F + ([other] if math.dist(F[-1], other) > 0.3 else []))
                if ro != c.from_node: F = F[::-1]
                note = "pipa outlet mengikuti jalur saluran"
        else:
            ch = LineString([A, B])
            ka, kb = nodekey.get(c.from_node), nodekey.get(c.to_node); path = graph_path(G, ka, kb) if ka and kb else None
            L = sum(math.dist(p, q) for p, q in zip(path[:-1], path[1:])) if path else None
            if path and ch.length > 0.5 and L / ch.length <= max_ratio and not (ch.intersection(buf).length / ch.length > 0.97 and L / ch.length > 1.02):
                F = _clean([A] + path[1:-1] + [B]); kind = "garis_INF"
            elif ch.length > 0.5 and ch.intersection(buf).length / ch.length > 0.97: kind = "garis_INF"; F = [A, B]
            else: kind = "lurus"; note = "tidak ada garis INF sejajar (penyeberangan/sambungan) - garis lurus antar node"
        # sisi badan saluran: menjauhi as jalan terdekat; hanya untuk garis INF sejajar jalan
        side = 0
        if kind == "garis_INF" and ASL:
            m = LineString(F).interpolate(0.5, normalized=True); ar = min(ASL, key=lambda s: s.distance(m))
            if ar.distance(m) < 60:
                q = ar.interpolate(ar.project(m)); t1 = _tangent(F, True, max(LineString(F).length * 0.5, 1)); s2 = ar.project(m)
                qa, qb = ar.interpolate(max(s2 - 1, 0)), ar.interpolate(min(s2 + 1, ar.length)); t2 = _unit((qb.x - qa.x, qb.y - qa.y))
                mt = LineString(F); pa, pb = mt.interpolate(max(mt.length * 0.5 - 1, 0)), mt.interpolate(min(mt.length * 0.5 + 1, mt.length)); t1 = _unit((pb.x - pa.x, pb.y - pa.y))
                if abs(t1[0] * t2[0] + t1[1] * t2[1]) > 0.7:
                    away = (m.x - q.x, m.y - q.y); left = (-t1[1], t1[0])
                    side = 1 if away[0] * left[0] + away[1] * left[1] > 0 else -1
        out[l] = dict(F=F, kind=kind, side=side, note=note, stub=bool(touch), B=(min(clear_width(c), 3.0) if bool(touch) else clear_width(c)), B_model=clear_width(c))
    return out


# ---------------------------------------------------------------- footprint & bak
def build_footprints(inp, FL, wall=WALL):
    from shapely.geometry import LineString
    cond = inp.conduits(); res = {}
    for l, c in cond.items():
        f = FL[l]; F = f["F"]; B = f["B"]; s = f["side"]
        if f["kind"] in ("outlet", "stub_dalam"): res[l] = dict(clear=None, outer=None, C=F, L=LineString(F).length); continue
        e = 0.0 if f["stub"] else wall + 0.05
        if s:
            clear = _band(F, s, wall, wall + B, e, e); outer = _band(F, s, 0, B + 2 * wall, 0, 0)
            C = LineString(F).offset_curve(s * (wall + B / 2), join_style=2, mitre_limit=4.0)
            C = list(C.coords) if C.geom_type == "LineString" else F
        else:
            clear = _band(F, 0, 0, B / 2, e, e); outer = _band(F, 0, 0, B / 2 + wall, 0, 0); C = F
        # stub: ujung reservoir tanpa perpanjangan
        res[l] = dict(clear=clear, outer=outer, C=C, L=LineString(C).length)
    return res


def _arms(inp, FL, FP):
    nodes, cond = inp.nodes(), inp.conduits(); arms = defaultdict(list)
    for l, c in cond.items():
        f = FL[l]; F = f["F"]
        for end, nname in (("from", c.from_node), ("to", c.to_node)):
            if f["kind"] in ("outlet", "stub_dalam"): continue
            u = _tangent(F, True) if end == "from" else _tangent(F, False)
            u = u if end == "from" else (-u[0], -u[1])             # menjauhi node
            t0 = _tangent(F, True); left = (-t0[1], t0[0]); body = (0.0, 0.0)
            if f["side"]:
                tt = _tangent(F, True, max(0.5, 1e-9)); left = (-tt[1], tt[0]); body = (left[0] * f["side"], left[1] * f["side"])
            arms[nname].append(dict(link=l, end=end, u=u, B=f["B"], body=body, side=f["side"], kind=f["kind"], stub=f["stub"]))
    return arms


def chamber(nname, nd, arms, wall=WALL, lb_min=2.0):
    """Persegi panjang bak = irisan strip saluran yang bertemu (sejajar arah saluran terlebar)."""
    from shapely.geometry import Polygon, Point, LineString
    from shapely.ops import unary_union
    if not arms: return None
    node = (nd.x, nd.y)
    arms = sorted(arms, key=lambda a: -a["B"]); groups = []
    for a in arms:
        ang = math.atan2(a["u"][1], a["u"][0]) % math.pi
        for g in groups:
            dd = abs(ang - g["ang"]); dd = min(dd, math.pi - dd)
            if dd < math.radians(20): g["arms"].append(a); break
        else: groups.append(dict(ang=ang, arms=[a], d=(math.cos(ang), math.sin(ang))))
    T = 80.0
    def strip(g):
        d = g["d"]; w = g["arms"][0]; Bm = max(x["B"] for x in g["arms"]); b = w["body"]
        if b == (0.0, 0.0) or w["side"] == 0:
            y0, y1, bb = -Bm / 2, Bm / 2, (-d[1], d[0])
        else: y0, y1, bb = wall, wall + Bm, b
        pts = [(node[0] + d[0] * t + bb[0] * y, node[1] + d[1] * t + bb[1] * y) for t, y in ((-T, y0), (T, y0), (T, y1), (-T, y1))]
        return Polygon(pts), d, bb, y0, y1
    g0 = groups[0]
    if len(groups) == 1:
        S, d, bb, y0, y1 = strip(g0); ts = [a["u"][0] * d[0] + a["u"][1] * d[1] for a in g0["arms"]]
        Bm = max(a["B"] for a in g0["arms"]); lb = max(lb_min, 0.35 * Bm)
        if any(t > 0.3 for t in ts) and any(t < -0.3 for t in ts): t0, t1 = -lb / 2, lb / 2
        elif all(t >= -0.3 for t in ts): t0, t1 = 0.0, lb
        else: t0, t1 = -lb, 0.0
    else:
        polys = []; S0, d, bb, y0, y1 = strip(g0)
        for g in groups[1:]:
            S1 = strip(g)[0]; I = S0.intersection(S1)
            if not I.is_empty and I.area > 0.01: polys.append(I)
        if not polys: return None
        P = unary_union(polys); n1 = bb
        co = [((x - node[0]) * d[0] + (y - node[1]) * d[1], (x - node[0]) * n1[0] + (y - node[1]) * n1[1]) for x, y in (P.convex_hull.exterior.coords if P.geom_type != "LineString" else [])]
        t0, t1 = min(c[0] for c in co), max(c[0] for c in co); y0, y1 = min(c[1] for c in co), max(c[1] for c in co)
        if t1 - t0 < 1.2: m = (t0 + t1) / 2; t0, t1 = m - 0.6, m + 0.6
        if y1 - y0 < 1.2: m = (y0 + y1) / 2; y0, y1 = m - 0.6, m + 0.6
    rect = [(node[0] + d[0] * t + bb[0] * y, node[1] + d[1] * t + bb[1] * y) for t, y in ((t0, y0), (t1, y0), (t1, y1), (t0, y1))]
    return Polygon(rect)


# ---------------------------------------------------------------- DXF
def read_steps(csv_path):
    out = []
    if not csv_path or not os.path.exists(csv_path): return out
    sec = 0
    for r in csv.reader(open(csv_path, encoding="utf-8")):
        if r and r[0].startswith("TERJUNAN"): sec = 1; continue
        if sec == 1 and r and r[0] == "saluran": continue
        if sec == 1 and r and r[0].startswith("C"):
            try: out.append(dict(link=r[0], tipe=r[1], tinggi=float(r[2]), n_anak_tangga=int(float(r[3])), riser=float(r[4])))
            except Exception: pass
        elif sec == 1 and not r: break
    return out


def _boundary_lines(g):
    res = []
    for p in (g.geoms if hasattr(g, "geoms") else [g]):
        if p.geom_type != "Polygon" or p.is_empty: continue
        res.append(list(p.exterior.coords)); res += [list(i.coords) for i in p.interiors]
    return res


def build_plan(inp: InpModel, FL, FP, path, as_lines=None, steps=None, inf_lines=None, plot_scale=1000, hook=None, setback_note="", wall=WALL, tag_txt=True):
    import ezdxf
    from ezdxf import bbox as ebbox, zoom as ezoom
    from shapely.geometry import Polygon, Point
    from shapely.ops import unary_union
    nodes, cond = inp.nodes(), inp.conduits(); th = 1.2e-3 * plot_scale; lh = 0.7 * th
    doc = ezdxf.new("R2010", setup=True); doc.header["$INSUNITS"] = 6; doc.header["$MEASUREMENT"] = 1
    doc.styles.add("ARIAL", font="arial.ttf") if "ARIAL" not in doc.styles else None
    L = {"JALAN_AS": 9, "SAL_AS": 1, "SAL_LUAR": 7, "SAL_DALAM": 4, "BAK_KONTROL": 6, "ARAH_ALIRAN": 3, "TEKS_IL": 2, "TEKS_KOORD": 5,
         "TEKS_SALURAN": 7, "RESERVOIR": 140, "PIPA_OUTLET": 6, "KETERANGAN": 7, "LAYOUT_INF": 8}
    for n, col in L.items(): doc.layers.add(n, color=col)
    doc.layers.get("SAL_AS").dxf.linetype = "CENTER"; doc.layers.get("PIPA_OUTLET").dxf.linetype = "DASHED"
    msp = doc.modelspace(); at = lambda lay, **k: dict(layer=lay, **k)
    txt = lambda s, p, h, lay, rot=0, ap=5: msp.add_mtext(s, dxfattribs={"layer": lay, "char_height": h, "insert": p, "attachment_point": ap, "rotation": rot, "style": "ARIAL"})
    if hook: hook(doc, msp)                      # layer ROW digambar dulu (di bawah saluran)
    arms = _arms(inp, FL, FP); chambers = {}
    for k, nd in nodes.items():
        if nd.kind == "STORAGE" or k.startswith("RO_"): continue
        ch = chamber(k, nd, arms.get(k, []), wall)
        if ch is not None: chambers[k] = ch
    outer_polys = [fp["outer"] for fp in FP.values() if fp["outer"] is not None] + [c.buffer(wall, join_style=2) for c in chambers.values()]
    clear_polys = [fp["clear"] for fp in FP.values() if fp["clear"] is not None] + list(chambers.values())
    OU = unary_union([p.buffer(0) for p in outer_polys]); CU = unary_union([p.buffer(0) for p in clear_polys]).intersection(OU)
    for P in _boundary_lines(OU): msp.add_lwpolyline(P, close=True, dxfattribs=at("SAL_LUAR"))
    for P in _boundary_lines(CU): msp.add_lwpolyline(P, close=True, dxfattribs=at("SAL_DALAM"))
    for k, ch in chambers.items():
        cc = list(ch.exterior.coords)[:-1]; msp.add_lwpolyline(cc, close=True, dxfattribs=at("BAK_KONTROL", lineweight=50))
        msp.add_line(cc[0], cc[2], dxfattribs=at("BAK_KONTROL")); msp.add_line(cc[1], cc[3], dxfattribs=at("BAK_KONTROL"))
    for P in (as_lines or []): msp.add_lwpolyline(P, dxfattribs=at("JALAN_AS", linetype="CENTER"))
    for P in (inf_lines or []): msp.add_lwpolyline(P, dxfattribs=at("LAYOUT_INF"))
    # reservoir
    polys = defaultdict(list)
    for r in inp.rows("POLYGONS"): polys[r[0]].append((float(r[1]), float(r[2])))
    for r in inp.rows("SUBCATCHMENTS"):
        if r[2] in nodes and nodes[r[2]].kind == "STORAGE" and polys.get(r[0]):
            P = polys[r[0]]; msp.add_lwpolyline(P, close=True, dxfattribs=at("RESERVOIR", lineweight=50))
            cx, cy = sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P); txt(f"RESERVOIR {r[2]}", (cx, cy), th * 1.2, "RESERVOIR")
    stepinfo = {s["link"]: s for s in (steps or [])}
    elev = (inp.option("LINK_OFFSETS", "DEPTH") or "DEPTH").upper() == "ELEVATION"
    il_up = lambda c: (c.in_offset if elev else nodes[c.from_node].invert + c.in_offset)
    il_dn = lambda c: (c.out_offset if elev else nodes[c.to_node].invert + c.out_offset)
    from shapely.geometry import LineString
    node_il = defaultdict(list); tables = []
    for l, c in cond.items():
        f, fp = FL[l], FP[l]; Cl = fp["C"]; Lc = LineString(Cl).length; up, dn = il_up(c), il_dn(c)
        slope = (up - dn) / fp["L"] if fp["L"] > 0 else 0
        if f["kind"] == "stub_dalam":
            node_il[c.from_node].append(up); node_il[c.to_node].append(dn)
            tables.append([l, c.from_node, c.to_node, round(c.length, 2), round(up, 3), round(dn, 3), 0, c.width, c.depth, round(c.out_offset, 3), f["kind"], f["note"]]); continue
        if f["kind"] == "outlet":
            msp.add_lwpolyline(Cl, dxfattribs=at("PIPA_OUTLET"))
            mp_ = LineString(Cl).interpolate(0.5, normalized=True)
            txt(f"PIPA OUTLET {l}\\P{c.width:.1f}x{c.depth:.1f} | L={c.length:.0f} m (model) | mengikuti jalur saluran", (mp_.x, mp_.y + lh * 2), lh, "TEKS_SALURAN")
            node_il[c.to_node].append(dn); continue
        msp.add_lwpolyline(Cl, dxfattribs=at("SAL_AS", linetype="CENTER"))
        node_il[c.from_node].append(up); node_il[c.to_node].append(dn)
        size = f"{c.width:.2f}x{c.depth:.2f}" if c.shape != "CIRCULAR" else f"Ø{c.depth * 1000:.0f}"
        extra = ""
        if c.out_offset > 0.05:
            s = stepinfo.get(l); extra = f"  TANGGA {s['n_anak_tangga']}x{s['riser']:.2f}" if s and s["tipe"] == "tangga" else f"  TERJUN {c.out_offset:.2f} m"
        line = LineString(Cl); n = max(1, round(line.length / 150.0))
        for i in range(n):
            pt = line.interpolate((i + 0.5) / n, normalized=True); pa = line.interpolate(max(line.length * (i + .5) / n - 1, 0)); pb = line.interpolate(min(line.length * (i + .5) / n + 1, line.length))
            ux, uy = _unit((pb.x - pa.x, pb.y - pa.y)); s0 = min(lh * 1.6, max(f["B"] * 0.45, 0.8))
            tail = (pt.x - ux * s0, pt.y - uy * s0); head = (pt.x + ux * s0, pt.y + uy * s0)
            msp.add_line(tail, head, dxfattribs=at("ARAH_ALIRAN")); wx, wy = -uy * s0 * 0.4, ux * s0 * 0.4
            bx, by = head[0] - ux * s0 * 0.8, head[1] - uy * s0 * 0.8
            msp.add_solid([head, (bx + wx, by + wy), (bx - wx, by - wy), (bx - wx, by - wy)], dxfattribs=at("ARAH_ALIRAN"))
            ang = math.degrees(math.atan2(uy, ux)); rot = ang + 180 if (ang > 90 or ang <= -90) else ang
            label = f"i={slope * 100:.2f}%  L={fp['L']:.2f} m  {size}{extra}"
            tl = 0.55 * lh * len(label); inside = f["B"] >= lh * 1.6 and line.length >= tl + 4 and i == n // 2
            if inside: txt(label, (pt.x - uy * 0.0, pt.y), lh * 0.9, "TEKS_SALURAN", rot, 5) if False else None
            lft = (-uy, ux); sg = -f["side"] if f["side"] else 1
            if inside: off = lh * 1.1
            else: off = (f["B"] / 2 + wall + lh * 1.3) if not f["side"] else (f["B"] / 2 + wall + lh * 1.3)
            if inside:
                tp = (pt.x + lft[0] * off, pt.y + lft[1] * off)           # di atas panah, dalam saluran
            else:
                tp = (pt.x + lft[0] * sg * (off + f["B"] / 2 * 0 + lh * 0.0), pt.y + lft[1] * sg * (off))
            if inside or i == 0 or n > 1: txt(label, tp, lh * (0.9 if inside else 1.0), "TEKS_SALURAN", rot, 5)
        tables.append([l, c.from_node, c.to_node, round(fp["L"], 2), round(up, 3), round(dn, 3), round(slope * 100, 3), c.width, c.depth,
                       round(c.out_offset, 3), f["kind"], f["note"]])
    # bak: tag + IL
    stats = dict(bak=0)
    for k, nd in nodes.items():
        if nd.kind == "STORAGE" or k.startswith("RO_"): continue
        ch = chambers.get(k)
        if ch is None: continue
        cx, cy = ch.centroid.x, ch.centroid.y; bx0, by0, bx1, by1 = ch.bounds; R = 0.5 * math.hypot(bx1 - bx0, by1 - by0)
        A = arms.get(k, []); used = [math.atan2(a["u"][1], a["u"][0]) for a in A]
        def free_angle():
            cands = [math.radians(a) for a in range(0, 360, 15)]
            sc = lambda a: min([abs(math.atan2(math.sin(a - u), math.cos(a - u))) for u in used] + [3.0])
            a = max(cands, key=sc); used.append(a); return a
        # IL: kotak kecil di tiap arm, sejajar arah saluran, di dalam bak/saluran dekat bak
        seen = []
        for a in A:
            il = (il_up(cond[a["link"]]) if a["end"] == "from" else il_dn(cond[a["link"]]))
            if any(abs(il - v) < 0.004 and abs(math.atan2(math.sin(math.atan2(a["u"][1], a["u"][0]) - s_), math.cos(math.atan2(a["u"][1], a["u"][0]) - s_))) < 0.35 for v, s_ in seen): continue
            seen.append((il, math.atan2(a["u"][1], a["u"][0])))
            s = f"IL{il:+.2f}"; w = 0.6 * th * len(s) + th * 0.5; hh = th * 1.3
            body = a["body"] if a["side"] else (0.0, 0.0); cl0 = (nd.x + body[0] * (wall + a["B"] / 2), nd.y + body[1] * (wall + a["B"] / 2))
            dist = R + w / 2 + 0.8
            px, py = cl0[0] + a["u"][0] * dist, cl0[1] + a["u"][1] * dist
            rot = math.degrees(math.atan2(a["u"][1], a["u"][0])); rot = rot + 180 if (rot > 90 or rot <= -90) else rot
            r_ = math.radians(rot); ex, ey = math.cos(r_) * w / 2, math.sin(r_) * w / 2; fx, fy = -math.sin(r_) * hh / 2, math.cos(r_) * hh / 2
            msp.add_lwpolyline([(px - ex - fx, py - ey - fy), (px + ex - fx, py + ey - fy), (px + ex + fx, py + ey + fy), (px - ex + fx, py - ey + fy)], close=True, dxfattribs=at("TEKS_IL"))
            txt(s, (px, py), th, "TEKS_IL", rot)
            msp.add_line((cx, cy), (px - a["u"][0] * w / 2 * abs(math.cos(math.radians(rot - math.degrees(math.atan2(a["u"][1], a["u"][0]))))), py - a["u"][1] * w / 2 * 0), dxfattribs=at("TEKS_IL")) if False else None
        ang = free_angle(); dtag = R + th * 1.5
        kind = "OUTFALL " if nd.kind == "OUTFALL" else ""
        txt(f"{kind}{k}\\PX={cx:.3f}\\PY={cy:.3f}\\PIL dasar bak {nd.invert:+.2f}", (cx + math.cos(ang) * dtag, cy + math.sin(ang) * dtag), lh * 0.9, "TEKS_KOORD", 0, 5)
        msp.add_line((cx + math.cos(ang) * R, cy + math.sin(ang) * R), (cx + math.cos(ang) * (dtag - th * 0.8), cy + math.sin(ang) * (dtag - th * 0.8)), dxfattribs=at("TEKS_KOORD"))
        stats["bak"] += 1
    ext = ebbox.extents(msp); x0, y0 = ext.extmin.x, ext.extmin.y
    note = ("KETERANGAN\\P- Layout saluran mengikuti file CAD saluran (layer SALURAN U 80): garis = muka luar saluran sisi jalan (flush)\\P"
            "- Ukuran saluran, IL, dan data bak dari analisis SWMM | panjang = center line | i = kemiringan dasar\\P"
            "- Panah = arah aliran | persegi tebal = bak kontrol (koordinat = titik pusat bak)\\P"
            f"- {setback_note}\\P- Tebal dinding {wall * 100:.0f} cm | skala cetak 1:{plot_scale} | satuan meter")
    txt(note, (x0, y0 - th * 6), th * 0.8, "KETERANGAN", 0, 7)
    ext = ebbox.extents(msp)
    doc.header["$EXTMIN"] = (ext.extmin.x, ext.extmin.y, 0); doc.header["$EXTMAX"] = (ext.extmax.x, ext.extmax.y, 0)
    ezoom.extents(msp); errs = len(doc.audit().errors)
    doc.header["$EXTMIN"] = (ext.extmin.x, ext.extmin.y, 0.0); doc.header["$EXTMAX"] = (ext.extmax.x, ext.extmax.y, 0.0)
    doc.header["$LIMMIN"] = (ext.extmin.x, ext.extmin.y); doc.header["$LIMMAX"] = (ext.extmax.x, ext.extmax.y)
    doc.saveas(path)
    t = open(path, encoding="utf-8", errors="replace").read()
    if re.search(r"\$EXTMIN\n\s*10\n1e\+?20", t) or "1e+20" in t[:6000]:
        for var, (x, y) in (("$EXTMIN", (ext.extmin.x, ext.extmin.y)), ("$EXTMAX", (ext.extmax.x, ext.extmax.y))):
            t = re.sub(r"(\n\s*9\n%s\n\s*10\n)[^\n]*(\n\s*20\n)[^\n]*(\n\s*30\n)[^\n]*" % re.escape(var), lambda m: f"{m.group(1)}{x:.6f}{m.group(2)}{y:.6f}{m.group(3)}0.0", t, count=1)
        open(path, "w", encoding="utf-8").write(t)
    return dict(link=len(cond), bak=stats["bak"], audit_error=errs, tabel=tables, chambers=chambers, OU=OU, CU=CU)


# ---------------------------------------------------------------- pipeline
def export_plan(inp: InpModel, inf_dxf: str, masterplan_dxf: str, out_dxf: str, steps_csv: str | None = None, plot_scale=1000,
                with_row=True, update_model=True, snap=True, snap_dxf=None, only_channels=False) -> dict:
    from .masterplan import model_bbox
    from . import row_sections as rs
    nodes = inp.nodes(); bb = model_bbox(inp, 300)
    lines = read_inf_lines(inf_dxf, bb, os.path.splitext(inf_dxf)[0] + ".salcache.json")
    snaplog = []
    if snap:
        from . import cad_check
        lines, N2, snaplog = cad_check.snap_layout(lines, {k: (v.x, v.y) for k, v in nodes.items()})
        inp.set_rows("COORDINATES", [[r[0], f"{N2[r[0]][0]:.3f}", f"{N2[r[0]][1]:.3f}"] if r[0] in N2 else r for r in inp.rows("COORDINATES")])
        nodes = inp.nodes()
        if snap_dxf: cad_check.write_snap_dxf(lines, snap_dxf)
    G, nodekey = build_graph(lines, {k: (v.x, v.y) for k, v in nodes.items()})
    cache = os.path.splitext(masterplan_dxf)[0] + ".rowcache.json"
    if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(masterplan_dxf): raw = {k: [[tuple(p) for p in P] for P in v] for k, v in json.load(open(cache)).items()}
    else: raw = rs.extract_raw(masterplan_dxf, cache)
    roads = rs.classify(raw, bb); as_lines = [r["pts"] for r in roads]
    spolys = {}
    pl = defaultdict(list)
    for r in inp.rows("POLYGONS"): pl[r[0]].append((float(r[1]), float(r[2])))
    for r in inp.rows("SUBCATCHMENTS"):
        if r[2] in nodes and nodes[r[2]].kind == "STORAGE" and pl.get(r[0]): spolys[r[2]] = pl[r[0]]
    FL = link_faces(inp, G, nodekey, lines, as_lines, spolys); FP = build_footprints(inp, FL)
    if update_model:
        inp.update_rows("CONDUITS", lambda r: (r.__setitem__(3, f"{FP[r[0]]['L']:.2f}") or r) if r[0] in FP and not FL[r[0]]["stub"] and FL[r[0]]["kind"] != "outlet" else None)
        newv = []
        for l, f in FL.items():
            C = FP[l]["C"]
            for p in C[1:-1]: newv.append([l, f"{p[0]:.3f}", f"{p[1]:.3f}"])
        inp.set_rows("VERTICES", newv)
    steps = read_steps(steps_csv)
    if only_channels:
        st = build_channels_only(inp, FL, FP, out_dxf, plot_scale)
        return dict(snaplog=snaplog, st=st, FL=FL, FP=FP)
    hook = None
    if with_row:
        zones, asp, edges, rowe = rs.build_zones(roads)
        def hook(doc, msp):
            from ezdxf import bbox as eb
            rs.add_row_layers(doc, msp, zones, edges, rowe, roads, True)
            e = eb.extents(msp); rs.add_typical_sections(doc, msp, e.extmin.x, e.extmin.y - 60)
    st = build_plan(inp, FL, FP, out_dxf, as_lines, steps, lines, plot_scale, hook,
                    setback_note="komponen jalan (RD_*) dari template ROW 60/50/32/23; badan saluran menjauhi as jalan")
    from collections import Counter
    from shapely.geometry import LineString as _LS
    from shapely.ops import unary_union as _uu
    UI = _uu([_LS(P) for P in lines if len(P) > 1])
    for l, f in FL.items():
        f["dev"] = max((UI.distance(__import__("shapely.geometry", fromlist=["Point"]).Point(p)) for p in _LS(f["F"]).segmentize(5).coords), default=0.0) if f["kind"] == "garis_INF" else None
    conflicts = rs.conflict_table(inp, roads) if with_row else []
    return dict(snaplog=snaplog, st=st, FL=FL, FP=FP, kinds=dict(Counter(f["kind"] for f in FL.values())), roads=roads, conflicts=conflicts)


def build_channels_only(inp: InpModel, FL, FP, path, plot_scale=1000):
    """Gambar CAD minimal: HANYA outline saluran (union footprint, pertemuan bersih) + label ukuran B x H. Tanpa jalan, bak, IL, panah, reservoir."""
    import ezdxf
    from ezdxf import bbox as ebbox, zoom as ezoom
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    cond = inp.conduits(); th = 1.2e-3 * plot_scale
    doc = ezdxf.new("R2010", setup=True); doc.header["$INSUNITS"] = 6; doc.header["$MEASUREMENT"] = 1
    doc.layers.add("SALURAN", color=5); doc.layers.add("UKURAN_SALURAN", color=7); msp = doc.modelspace()
    outer = [fp["outer"] for fp in FP.values() if fp["outer"] is not None]; clear = [fp["clear"] for fp in FP.values() if fp["clear"] is not None]
    OU = unary_union([p.buffer(0) for p in outer]); CU = unary_union([p.buffer(0) for p in clear]).intersection(OU)
    for g, lw in ((OU, 25), (CU, 13)):
        for P in _boundary_lines(g): msp.add_lwpolyline(P, close=True, dxfattribs={"layer": "SALURAN", "lineweight": lw})
    n = 0
    for l, c in cond.items():
        f, fp = FL[l], FP[l]
        if fp["clear"] is None: continue
        line = LineString(fp["C"]); pt = line.interpolate(0.5, normalized=True)
        pa = line.interpolate(max(line.length * 0.5 - 1, 0)); pb = line.interpolate(min(line.length * 0.5 + 1, line.length))
        ux, uy = _unit((pb.x - pa.x, pb.y - pa.y)); ang = math.degrees(math.atan2(uy, ux)); rot = ang + 180 if (ang > 90 or ang <= -90) else ang
        size = f"{c.width:.2f}x{c.depth:.2f}" if c.shape != "CIRCULAR" else f"Ø{c.depth * 1000:.0f}"
        if f["stub"]: size = f"{f['B_model']:.2f}x{c.depth:.2f}" if False else size
        inside = f["B"] >= th * 1.3 and line.length >= 0.6 * th * len(size) + 2
        off = 0.0 if inside else (f["B"] / 2 + WALL + th * 1.1)
        lft = (-uy, ux); sg = 1
        msp.add_mtext(size, dxfattribs={"layer": "UKURAN_SALURAN", "char_height": th, "insert": (pt.x + lft[0] * off, pt.y + lft[1] * off), "attachment_point": 5, "rotation": rot})
        n += 1
    e = ebbox.extents(msp)
    doc.header["$EXTMIN"] = (e.extmin.x, e.extmin.y, 0.0); doc.header["$EXTMAX"] = (e.extmax.x, e.extmax.y, 0.0)
    doc.header["$LIMMIN"] = (e.extmin.x, e.extmin.y); doc.header["$LIMMAX"] = (e.extmax.x, e.extmax.y)
    ezoom.extents(msp); errs = len(doc.audit().errors); doc.saveas(path)
    t = open(path, encoding="utf-8", errors="replace").read()
    if "1e+20" in t[:6000]:
        for var, (x, y) in (("$EXTMIN", (e.extmin.x, e.extmin.y)), ("$EXTMAX", (e.extmax.x, e.extmax.y))):
            t = re.sub(r"(\n\s*9\n%s\n\s*10\n)[^\n]*(\n\s*20\n)[^\n]*(\n\s*30\n)[^\n]*" % re.escape(var), lambda m: f"{m.group(1)}{x:.6f}{m.group(2)}{y:.6f}{m.group(3)}0.0", t, count=1)
        open(path, "w", encoding="utf-8").write(t)
    return dict(label=n, audit_error=errs)
