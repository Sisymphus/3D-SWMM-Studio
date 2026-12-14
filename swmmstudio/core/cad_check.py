"""Pemeriksa kualitas file CAD input (layout saluran) SEBELUM dipakai program.

Masalah yang dideteksi (penyebab gambar/sambungan saluran jadi acak-acakan):
  CELAH        ujung garis hampir menyentuh garis lain tapi tidak tersambung (0 < jarak <= 30 m)
  MENGGANTUNG  ujung garis bebas, tidak menyentuh apa pun (dan bukan outfall/ujung hulu yang disengaja)
  SILANG       dua garis berpotongan tanpa vertex bersama (tak ada titik sambung/bak di perpotongan)
  TUMPANG      dua garis sejajar menumpuk (duplikat / tergambar dobel)
  NODE_JAUH    node model > 0.5 m dari garis layout
  NODE_DEMPET  dua node < 3 m (bak ganda)
  SEGMEN_PENDEK segmen < 0.5 m (sisa trim)
  BUSUR        polyline berbusur (bulge) -> diratakan program, cek hasil
  KOMPONEN     jaringan terpecah dalam beberapa komponen (tak semua terhubung ke outfall)
  LINK_LURUS   link model tak punya garis layout sejajar (digambar lurus node-ke-node)
"""
from __future__ import annotations
import csv, math
from collections import defaultdict


def check_layout(lines, nodes: dict, outfalls: list | None = None, tol=3.0, gap_max=30.0, link_flags: dict | None = None):
    """lines: [[(x,y)..]]; nodes: {nama: (x,y)}; link_flags: {link: kind} dari plan_inf.link_faces. -> list issue."""
    import networkx as nx
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    iss = []
    add = lambda t, sev, x, y, d, fix: iss.append(dict(id=len(iss) + 1, jenis=t, tingkat=sev, x=round(x, 2), y=round(y, 2), detail=d, perbaikan=fix))
    LS = [LineString(P) for P in lines if len(P) > 1]
    nodepts = {k: Point(v) for k, v in nodes.items()}
    # 1. segmen pendek
    for P in lines:
        for a, b in zip(P[:-1], P[1:]):
            if 0 < math.dist(a, b) < 0.5: add("SHORT_SEGMENT", "rendah", a[0], a[1], f"segment {math.dist(a, b):.2f} m", "remove redundant vertices (PEDIT/OVERKILL)")
    # 2. ujung: sambung / celah / menggantung
    ends = []
    for i, L in enumerate(LS):
        for e in (L.coords[0], L.coords[-1]):
            if math.dist(L.coords[0], L.coords[-1]) < 1e-6 and e is L.coords[-1]: continue     # poligon tertutup
            ends.append((i, e))
    nearnode = lambda p, r=tol: any(n.distance(Point(p)) <= r for n in nodepts.values())
    for i, e in ends:
        p = Point(e); best = None
        for j, L in enumerate(LS):
            if j == i: continue
            d = L.distance(p)
            if best is None or d < best[0]: best = (d, j)
        if best is None: continue
        d, j = best
        if d <= 0.05: continue                                    # tersambung (menyentuh)
        if d <= gap_max: add("GAP", "tinggi" if d > tol else "sedang", e[0], e[1], f"line end is {d:.1f} m from another line, not connected", "SNAP/EXTEND the end to the target line (distance 0)")
        elif not nearnode(e): add("DANGLING", "sedang", e[0], e[1], "free end far from other lines and from any node", "connect or delete; add a node if it is an upstream end/outfall")
    # 3. silang tanpa vertex bersama / tumpang
    for i in range(len(LS)):
        for j in range(i + 1, len(LS)):
            a, b = LS[i], LS[j]
            if not a.intersects(b): continue
            x = a.intersection(b)
            if x.geom_type == "Point" or x.geom_type == "MultiPoint":
                for p in ([x] if x.geom_type == "Point" else list(x.geoms)):
                    va = any(math.dist(p.coords[0], c) < 0.05 for c in a.coords); vb = any(math.dist(p.coords[0], c) < 0.05 for c in b.coords)
                    if not (va and vb): add("CROSSING", "tinggi" if not (va or vb) else "sedang", p.x, p.y, "two lines cross without a shared vertex" + (" (T: one end/vertex)" if va or vb else ""), "BREAK both lines at this point and place a manhole/chamber")
            elif x.length > 1.0:
                c = x.centroid; add("OVERLAP", "tinggi", c.x, c.y, f"lines overlap for {x.length:.1f} m", "delete the duplicate line (OVERKILL)")
    # 4. node
    U = unary_union(LS) if LS else None
    for k, p in nodepts.items():
        if U is not None and U.distance(p) > 0.5 and not k.startswith(("RES", "RO_")):
            add("NODE_FAR", "tinggi", p.x, p.y, f"{k}: {U.distance(p):.1f} m from the layout line", "move the node/line end so it sits exactly on the line")
    ks = list(nodepts)
    for a in range(len(ks)):
        for b in range(a + 1, len(ks)):
            d = nodepts[ks[a]].distance(nodepts[ks[b]])
            if d < tol and not (ks[a].startswith(("RES", "RO_")) or ks[b].startswith(("RES", "RO_"))): add("NODES_TOO_CLOSE", "sedang", nodepts[ks[a]].x, nodepts[ks[a]].y, f"{ks[a]} & {ks[b]} are {d:.1f} m apart", "merge into one chamber or separate by >= 3 m")
    # 5. komponen
    G = nx.Graph()
    for L in LS:
        c = list(L.coords)
        for a, b in zip(c[:-1], c[1:]): G.add_edge((round(a[0], 1), round(a[1], 1)), (round(b[0], 1), round(b[1], 1)))
    # (komponen dihitung setelah menyambung celah <= tol)
    pts = list(G.nodes)
    for a in range(len(pts)):
        for b in range(a + 1, len(pts)):
            if math.dist(pts[a], pts[b]) <= tol: G.add_edge(pts[a], pts[b])
    comps = [c for c in nx.connected_components(G) if len(c) > 2]
    if len(comps) > 1:
        for c in sorted(comps, key=len)[:-1]:
            p = next(iter(c)); add("DISCONNECTED", "sedang", p[0], p[1], f"network part ({len(c)} points) separate from the main network", "make sure it is connected, or confirm it is a separate system")
    # 6. link tanpa garis
    for l, kind in (link_flags or {}).items():
        if kind == "lurus": add("STRAIGHT_LINK", "sedang", 0, 0, f"link {l} has no parallel layout line (drawn straight)", "draw a channel line for this link or confirm it is a crossing")
    return iss


def write_issues(iss, csv_path, dxf_path=None):
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["id", "type", "severity", "x", "y", "detail", "fix"])
        for r in iss: w.writerow([r["id"], r["jenis"], r["tingkat"], r["x"], r["y"], r["detail"], r["perbaikan"]])
    if dxf_path:
        import ezdxf
        from ezdxf import bbox as eb, zoom as ez
        doc = ezdxf.new("R2010", setup=True); msp = doc.modelspace(); col = {"tinggi": 1, "sedang": 30, "rendah": 8}
        for lay, c in (("CEK_TINGGI", 1), ("CEK_SEDANG", 30), ("CEK_RENDAH", 8)): doc.layers.add(lay, color=c)
        for r in iss:
            if r["x"] == 0 and r["y"] == 0: continue
            lay = {"tinggi": "CEK_TINGGI", "sedang": "CEK_SEDANG", "rendah": "CEK_RENDAH"}[r["tingkat"]]
            msp.add_circle((r["x"], r["y"]), 6, dxfattribs={"layer": lay}); msp.add_mtext(f"#{r['id']} {r['jenis']}", dxfattribs={"layer": lay, "char_height": 3, "insert": (r["x"] + 8, r["y"] + 8)})
        if len(msp):
            e = eb.extents(msp); doc.header["$EXTMIN"] = (e.extmin.x, e.extmin.y, 0); doc.header["$EXTMAX"] = (e.extmax.x, e.extmax.y, 0); ez.extents(msp)
        doc.saveas(dxf_path)


def summary(iss):
    from collections import Counter
    return dict(Counter((r["jenis"], r["tingkat"]) for r in iss))


def snap_layout(lines, nodes: dict, tol=5.0, node_tol=3.0, cross_node_r=6.0):
    """Luruskan layout: ujung yang meleset <= tol disambung persis (end-to-end atau T dengan vertex baru),
    perpotongan di dekat node di-noding, node dipindah tepat ke garis/vertex. -> (lines_baru, nodes_baru, log)"""
    from shapely.geometry import LineString, Point
    L = [list(map(tuple, P)) for P in lines if len(P) > 1]; log = []
    closed = lambda P: math.dist(P[0], P[-1]) < 1e-6
    def nearest_other(i, e):
        best = None
        for j, Q in enumerate(L):
            if j == i: continue
            ls = LineString(Q); d = ls.distance(Point(e))
            if best is None or d < best[0]: best = (d, j, ls.interpolate(ls.project(Point(e))), ls.project(Point(e)))
        return best
    # 1. ujung -> garis lain
    for i in range(len(L)):
        if closed(L[i]): continue
        for end in (0, -1):
            e = L[i][end]; b = nearest_other(i, e)
            if not b or b[0] <= 0.02 or b[0] > tol: continue
            d, j, q, s = b; Q = L[j]; qx, qy = q.x, q.y
            ends = [Q[0], Q[-1]]; ee = min(ends, key=lambda p: math.dist(p, (qx, qy)))
            if not closed(Q) and math.dist(ee, (qx, qy)) <= 1.5: tgt = ee; kind = "ujung-ke-ujung"
            else:
                # sisipkan vertex T pada garis j
                cum = 0.0; ins = None
                for k in range(len(Q) - 1):
                    seg = math.dist(Q[k], Q[k + 1])
                    if cum + seg >= s - 1e-9: ins = k + 1; break
                    cum += seg
                if ins is None: continue
                tgt = (qx, qy)
                if math.dist(Q[ins - 1], tgt) > 0.02 and math.dist(Q[ins], tgt) > 0.02: Q.insert(ins, tgt)
                else: tgt = Q[ins - 1] if math.dist(Q[ins - 1], tgt) <= 0.02 else Q[ins]
                kind = "T-sambung"
            L[i][end] = tgt; log.append(dict(jenis=kind, x=round(e[0], 2), y=round(e[1], 2), geser_m=round(math.dist(e, tgt), 2)))
    # 2. perpotongan dekat node -> noding
    for i in range(len(L)):
        for j in range(i + 1, len(L)):
            a, b = LineString(L[i]), LineString(L[j])
            if not a.crosses(b): continue
            x = a.intersection(b)
            for p in ([x] if x.geom_type == "Point" else list(getattr(x, "geoms", []))):
                if p.geom_type != "Point": continue
                if not any(math.dist((p.x, p.y), n) <= cross_node_r for n in nodes.values()): continue
                for k in (i, j):
                    Q = L[k]; s = LineString(Q).project(p); cum = 0.0
                    for m in range(len(Q) - 1):
                        seg = math.dist(Q[m], Q[m + 1])
                        if cum + seg >= s - 1e-9:
                            if min(math.dist(Q[m], (p.x, p.y)), math.dist(Q[m + 1], (p.x, p.y))) > 0.02: Q.insert(m + 1, (p.x, p.y))
                            break
                        cum += seg
                log.append(dict(jenis="noding-silang", x=round(p.x, 2), y=round(p.y, 2), geser_m=0.0))
    # 3. node -> tepat di garis / vertex
    N = {}
    for k, (x, y) in nodes.items():
        if k.startswith(("RES", "RO_")): N[k] = (x, y); continue
        best = None
        for Q in L:
            ls = LineString(Q); d = ls.distance(Point(x, y))
            if best is None or d < best[0]: best = (d, Q, ls)
        if best is None or best[0] > node_tol: N[k] = (x, y); continue
        d, Q, ls = best; pr = ls.interpolate(ls.project(Point(x, y))); tgt = (pr.x, pr.y)
        v = min(Q, key=lambda p: math.dist(p, tgt))
        if math.dist(v, tgt) <= 1.0: tgt = v
        N[k] = tgt
        if math.dist(tgt, (x, y)) > 0.02: log.append(dict(jenis="node-ke-garis", x=round(x, 2), y=round(y, 2), geser_m=round(math.dist(tgt, (x, y)), 2), node=k))
    return L, N, log


def write_snap_dxf(lines, path, layer="SALURAN U 80"):
    import ezdxf
    from ezdxf import bbox as eb, zoom as ez
    doc = ezdxf.new("R2010", setup=True); doc.layers.add(layer, color=5); msp = doc.modelspace()
    for P in lines: msp.add_lwpolyline(P, dxfattribs={"layer": layer})
    e = eb.extents(msp); doc.header["$EXTMIN"] = (e.extmin.x, e.extmin.y, 0); doc.header["$EXTMAX"] = (e.extmax.x, e.extmax.y, 0); ez.extents(msp); doc.saveas(path)
