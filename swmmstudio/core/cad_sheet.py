"""Gambar CAD (DXF) lengkap: saluran terskala, bak kontrol, IL (invert level), tag koordinat, panjang center line,
kemiringan, panah arah aliran, ukuran saluran. Jarak sisi saluran terdekat jalan = 2 m dari tepi aspal (trotoar);
pertemuan saluran beda ukuran dibuat rata pada sisi dekat jalan.
"""
from __future__ import annotations
import math
from collections import defaultdict
from .inp import InpModel
from .dxf_export import _offset

SETBACK = 2.0


def _d(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def _plen(P): return sum(_d(P[i], P[i + 1]) for i in range(len(P) - 1))


def _seg_near(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    q = (a[0] + t * dx, a[1] + t * dy); return _d(p, q), q


def _inside(p, P):
    c = False; j = len(P) - 1
    for i in range(len(P)):
        if (P[i][1] > p[1]) != (P[j][1] > p[1]) and p[0] < (P[j][0] - P[i][0]) * (p[1] - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]: c = not c
        j = i
    return c


def _nearest_road(p, asphalt):
    best = (1e18, None, False)
    for cl, P in asphalt:
        for i in range(len(P) - 1):
            d, q = _seg_near(p, P[i], P[i + 1])
            if d < best[0]: best = (d, q, False)
    inside = any(cl and _inside(p, P) for cl, P in asphalt)
    return best[0], best[1], inside


def _along(P, f):
    tot = _plen(P); t = f * tot
    for i in range(len(P) - 1):
        d = _d(P[i], P[i + 1])
        if t <= d or i == len(P) - 2:
            u = 0 if d == 0 else t / d; dx, dy = P[i + 1][0] - P[i][0], P[i + 1][1] - P[i][1]
            return (P[i][0] + u * dx, P[i][1] + u * dy), math.atan2(dy, dx)
        t -= d


def reposition(inp: InpModel, asphalt: list, setback: float = SETBACK, max_d: float = 8.0) -> dict:
    """Geser node ke garis acuan: muka luar dinding saluran sisi jalan = setback dari tepi aspal.
    Node di dalam aspal atau > max_d dari jalan tidak digeser. Mengubah COORDINATES & VERTICES di inp."""
    nodes = inp.nodes(); cond = inp.conduits(); shift = {}; road_u = {}
    for k, nd in nodes.items():
        d, q, ins = _nearest_road((nd.x, nd.y), asphalt)
        if ins or d > max_d or d < 1e-6: continue
        u = ((q[0] - nd.x) / d, (q[1] - nd.y) / d); road_u[k] = u
        sb = setback(nd.x, nd.y) if callable(setback) else setback        # setback bisa fungsi (per kelas ROW)
        shift[k] = (u[0] * (d - sb), u[1] * (d - sb))
    verts = defaultdict(list)
    for r in inp.rows("VERTICES"): verts[r[0]].append((float(r[1]), float(r[2])))
    newv = []
    for l, c in cond.items():
        P = [(nodes[c.from_node].x, nodes[c.from_node].y)] + verts.get(l, []) + [(nodes[c.to_node].x, nodes[c.to_node].y)]
        sa, sb = shift.get(c.from_node, (0, 0)), shift.get(c.to_node, (0, 0)); tot = _plen(P) or 1; acc = 0
        for i, p in enumerate(P[1:-1], 1):
            acc = _plen(P[:i + 1]); f = acc / tot
            newv.append([l, f"{p[0] + sa[0] + (sb[0] - sa[0]) * f:.3f}", f"{p[1] + sa[1] + (sb[1] - sa[1]) * f:.3f}"])
    inp.set_rows("COORDINATES", [[r[0], f"{float(r[1]) + shift.get(r[0], (0, 0))[0]:.3f}", f"{float(r[2]) + shift.get(r[0], (0, 0))[1]:.3f}"] for r in inp.rows("COORDINATES")])
    inp.set_rows("VERTICES", newv)
    return {"digeser": len(shift), "maks_geser_m": max([math.hypot(*v) for v in shift.values()] + [0])}


def _seg_int(a, b, c, d):
    r = (b[0] - a[0], b[1] - a[1]); s = (d[0] - c[0], d[1] - c[1]); den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12: return None
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den; u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    return (a[0] + t * r[0], a[1] + t * r[1]) if 0 <= t <= 1 and 0 <= u <= 1 else None


def _clip_at_poly(P, poly):
    """Potong polyline (mulai di luar poligon) pada titik pertama menembus batas poligon."""
    for i in range(len(P) - 1):
        for j in range(len(poly)):
            q = _seg_int(P[i], P[i + 1], poly[j], poly[(j + 1) % len(poly)])
            if q: return P[:i + 1] + [q]
    return P


def _link_geometry(inp, asphalt, wall=0.15):
    nodes, cond = inp.nodes(), inp.conduits(); verts = defaultdict(list)
    spoly = {}
    _pl = defaultdict(list)
    for r in inp.rows("POLYGONS"): _pl[r[0]].append((float(r[1]), float(r[2])))
    for r in inp.rows("SUBCATCHMENTS"):
        if r[2] in nodes and nodes[r[2]].kind == "STORAGE" and _pl.get(r[0]): spoly[r[2]] = _pl[r[0]]
    for r in inp.rows("VERTICES"): verts[r[0]].append((float(r[1]), float(r[2])))
    G = {}
    for l, c in cond.items():
        a, b = nodes[c.from_node], nodes[c.to_node]
        F = [(a.x, a.y)] + verts.get(l, []) + [(b.x, b.y)]
        touch = c.to_node in spoly or c.from_node in spoly
        if c.to_node in spoly: F = _clip_at_poly(F, spoly[c.to_node])
        elif c.from_node in spoly: F = _clip_at_poly(F[::-1], spoly[c.from_node])[::-1]
        if c.shape == "TRAPEZOIDAL": z = sum(c.side_slopes) / 2; hi = c.width / 2 + z * c.depth
        elif c.shape == "CIRCULAR": hi = c.depth / 2
        else: hi = c.width / 2
        ho = hi + wall; mid, ang = _along(F, 0.5)
        dm, q, ins = _nearest_road(mid, asphalt); side = 0
        if not ins and dm <= 12.0 and dm > 1e-6:
            u = ((q[0] - mid[0]) / dm, (q[1] - mid[1]) / dm); t = (math.cos(ang), math.sin(ang))
            if abs(t[0] * u[0] + t[1] * u[1]) < 0.5:        # sejajar jalan
                side = 1 if (t[0] * u[1] - t[1] * u[0]) > 0 else -1   # jalan di kiri(+1)/kanan(-1) arah aliran
        if side:   # muka luar sisi jalan = F; badan ke arah menjauhi jalan
            away = -side
            C = _offset(F, away * ho); far = _offset(F, away * 2 * ho)
            o_in1, o_in2 = _offset(F, away * wall), _offset(F, away * (wall + 2 * hi))
            outer = (F, far); inner = (o_in1, o_in2)
        else:
            C = F; outer = (_offset(F, ho), _offset(F, -ho)); inner = (_offset(F, hi), _offset(F, -hi))
        G[l] = dict(stub=touch, F=F, C=C, outer=outer, inner=inner, side=side, hi=hi, ho=ho, L=_plen(C))
    return G


def update_lengths(inp: InpModel, G: dict) -> int:
    """Panjang model = panjang center line gambar (link yang menempel ke reservoir/storage tetap)."""
    return inp.update_rows("CONDUITS", lambda r: (r.__setitem__(3, f"{G[r[0]]['L']:.2f}") or r) if r[0] in G and not G[r[0]]["stub"] else None)


def build_sheet(inp: InpModel, path: str, mp, plot_scale: int = 1000, steps: list | None = None, wall: float = 0.15, hook=None, setback_note: str = "2.00 m dari tepi aspal (trotoar)") -> dict:
    import ezdxf
    from ezdxf import bbox as ebbox, zoom as ezoom
    asphalt = mp.asphalt if mp is not None else []
    G = _link_geometry(inp, asphalt, wall)
    nodes, cond = inp.nodes(), inp.conduits()
    th = 2.5e-3 * plot_scale; lh = 0.65 * th
    doc = ezdxf.new("R2010", setup=True); doc.header["$INSUNITS"] = 6; doc.header["$MEASUREMENT"] = 1
    doc.styles.add("ARIAL", font="arial.ttf") if "ARIAL" not in doc.styles else None
    L = {"JALAN_ASPAL": 8, "JALAN_AS": 9, "SAL_AS": 1, "SAL_LUAR": 7, "SAL_DALAM": 4, "BAK_KONTROL": 6, "ARAH_ALIRAN": 3, "TEKS_IL": 2,
         "TEKS_KOORD": 5, "TEKS_SALURAN": 7, "RESERVOIR": 140, "ORIFICE": 6, "KETERANGAN": 7}
    for n, col in L.items(): doc.layers.add(n, color=col)
    doc.layers.get("SAL_AS").dxf.linetype = "CENTER"
    msp = doc.modelspace(); at = lambda lay, **k: dict(layer=lay, **k)
    txt = lambda s, p, h, lay, rot=0, ap=5: msp.add_mtext(s, dxfattribs={"layer": lay, "char_height": h, "insert": p, "attachment_point": ap, "rotation": rot, "style": "ARIAL"})
    for cl, P in asphalt: msp.add_lwpolyline(P, close=cl, dxfattribs=at("JALAN_ASPAL"))
    for P in (mp.road_cl if mp else []): msp.add_lwpolyline(P, dxfattribs=at("JALAN_AS", linetype="CENTER"))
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
    node_il = defaultdict(list); node_dirs = defaultdict(list); stats = defaultdict(int)
    for l, c in cond.items():
        g = G[l]; msp.add_lwpolyline(g["C"], dxfattribs=at("SAL_AS", linetype="CENTER"))
        for side in g["outer"]: msp.add_lwpolyline(side, dxfattribs=at("SAL_LUAR"))
        for side in g["inner"]: msp.add_lwpolyline(side, dxfattribs=at("SAL_DALAM"))
        for e0, e1 in ((g["outer"][0][0], g["outer"][1][0]), (g["outer"][0][-1], g["outer"][1][-1])): msp.add_line(e0, e1, dxfattribs=at("SAL_LUAR"))
        up, dn = il_up(c), il_dn(c); slope = (up - dn) / g["L"] if g["L"] > 0 else 0
        node_il[c.from_node].append(up); node_il[c.to_node].append(dn)
        (a, ta), (b, tb) = _along(g["C"], 0.0001), _along(g["C"], 0.9999)
        node_dirs[c.from_node].append(ta); node_dirs[c.to_node].append(tb + math.pi)
        size = f"{c.width:.2f}x{c.depth:.2f}" if c.shape != "CIRCULAR" else f"Ø{c.depth * 1000:.0f}"
        extra = ""
        if c.out_offset > 0.05:
            s = stepinfo.get(l); extra = f"\\PTANGGA {s['n_anak_tangga']}x{s['riser']:.2f}" if s and s["tipe"] == "tangga" else f"\\PTERJUN {c.out_offset:.2f} m"
        n = max(1, round(g["L"] / 150.0))
        for i in range(n):
            pt, ang = _along(g["C"], (i + 0.5) / n)
            ux, uy = math.cos(ang), math.sin(ang)
            # panah arah aliran di center line
            s0 = lh * 1.6
            tail = (pt[0] - ux * s0, pt[1] - uy * s0); head = (pt[0] + ux * s0, pt[1] + uy * s0)
            msp.add_line(tail, head, dxfattribs=at("ARAH_ALIRAN"))
            wx, wy = -uy * s0 * 0.45, ux * s0 * 0.45; bx, by = head[0] - ux * s0 * 0.8, head[1] - uy * s0 * 0.8
            msp.add_solid([head, (bx + wx, by + wy), (bx - wx, by - wy), (bx - wx, by - wy)], dxfattribs=at("ARAH_ALIRAN"))
            left = (-uy, ux); sg = -g["side"] if g["side"] else 1       # label di sisi menjauhi jalan
            away = (left[0] * sg, left[1] * sg)
            off = (g["ho"] * 2 if g["side"] else g["ho"]) + lh * 2.6
            tp = (pt[0] + away[0] * off, pt[1] + away[1] * off)
            rot = math.degrees(ang); rot = rot + 180 if (rot > 90 or rot <= -90) else rot
            txt(f"i={slope * 100:.2f}%\\P{g['L']:.2f} m\\P{size}{extra}", tp, lh, "TEKS_SALURAN", rot)
    # bak kontrol, IL, koordinat
    inc = defaultdict(list)
    for l, c in cond.items(): inc[c.from_node].append((l, True)); inc[c.to_node].append((l, False))
    for k, nd in nodes.items():
        if nd.kind == "STORAGE" or not inc[k]: continue
        wid, cen = 0.0, (nd.x, nd.y)
        for l, isfrom in inc[k]:
            if G[l]["ho"] > wid: wid = G[l]["ho"]; cen = G[l]["C"][0] if isfrom else G[l]["C"][-1]
        h = wid + 0.3; msp.add_lwpolyline([(cen[0] - h, cen[1] - h), (cen[0] + h, cen[1] - h), (cen[0] + h, cen[1] + h), (cen[0] - h, cen[1] + h)], close=True, dxfattribs=at("BAK_KONTROL", lineweight=35))
        used = list(node_dirs[k]); R0 = max(h * 1.2, th * 2.0)
        def place(label_w, label_h, extra_r=0.0):
            cands = [math.radians(a) for a in range(0, 360, 20)]
            def score(a): return min([abs(math.atan2(math.sin(a - u), math.cos(a - u))) for u in used] + [3.0])
            a = max(cands, key=score); used.append(a); return a
        vals = []
        for v in node_il[k]:
            if all(abs(v - w) > 0.004 for w in vals): vals.append(v)
        for v in vals:
            s = f"IL{v:+.2f}"; w = 0.62 * th * len(s) + th * 0.6; hh = th * 1.5
            a = place(w, hh); cx, cy = cen[0] + math.cos(a) * (R0 + w / 2 * abs(math.cos(a)) + 2 * th * 0.2), cen[1] + math.sin(a) * (R0 + hh / 2 + th * 0.3 + w / 2 * abs(math.cos(a)) * 0.0)
            x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - hh / 2, cy + hh / 2
            msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=at("TEKS_IL"))
            txt(s, (cx, cy), th, "TEKS_IL")
            px, py = min(max(cen[0], x0), x1), min(max(cen[1], y0), y1); msp.add_line((cen[0], cen[1]), (px, py), dxfattribs=at("TEKS_IL"))
        a = place(0, 0); w = 0.62 * lh * 15
        tx, ty = cen[0] + math.cos(a) * (R0 + w * 0.5), cen[1] + math.sin(a) * (R0 + lh * 2)
        kind = "OUTFALL " if nd.kind == "OUTFALL" else ""
        txt(f"{kind}{k}\\PX= {nd.x:.3f}\\PY= {nd.y:.3f}\\PIL dasar bak {nd.invert:+.2f}", (tx, ty), lh * 0.9, "TEKS_KOORD")
        stats["bak"] += 1
    # orifice outlet reservoir (bukan konduit)
    for r in inp.rows("ORIFICES"):
        a, b = nodes.get(r[1]), nodes.get(r[2])
        if a and b:
            msp.add_line((a.x, a.y), (b.x, b.y), dxfattribs=at("ORIFICE", linetype="DASHED")); mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
            txt(f"ORIFICE {r[0]}", (mx, my + lh * 2), lh, "ORIFICE")
    if hook: hook(doc, msp)
    # keterangan
    ext = ebbox.extents(msp); x0, y0 = ext.extmin.x, ext.extmin.y
    note = ("KETERANGAN\\P- Garis putus-putus tengah = center line saluran (panjang diukur pada center line)\\P"
            "- Panah = arah aliran | i = kemiringan dasar | ukuran = lebar x tinggi bersih (m)\\P"
            "- IL = invert level dasar saluran pada ujung saluran | tag bak: X,Y koordinat dan IL dasar bak\\P"
            "- Muka luar dinding saluran terdekat jalan berjarak " + setback_note + ";\\P  pertemuan saluran beda ukuran rata pada sisi jalan\\P"
            f"- Tebal dinding {wall * 100:.0f} cm | skala cetak 1:{plot_scale} | satuan meter")
    txt(note, (x0, y0 - th * 6), th * 0.8, "KETERANGAN", 0, 7)
    ext = ebbox.extents(msp)
    doc.header["$EXTMIN"] = (ext.extmin.x, ext.extmin.y, 0); doc.header["$EXTMAX"] = (ext.extmax.x, ext.extmax.y, 0)
    ezoom.extents(msp)
    errs = len(doc.audit().errors)
    doc.header["$EXTMIN"] = (ext.extmin.x, ext.extmin.y, 0.0); doc.header["$EXTMAX"] = (ext.extmax.x, ext.extmax.y, 0.0)
    doc.header["$LIMMIN"] = (ext.extmin.x, ext.extmin.y); doc.header["$LIMMAX"] = (ext.extmax.x, ext.extmax.y)
    doc.saveas(path)
    t = open(path, encoding="utf-8", errors="replace").read()           # pastikan EXTMIN/EXTMAX tertulis (viewer CAD membaca ini)
    if "1e+20" in t[:3000] or "1E+20" in t[:3000]:
        import re
        for var, (x, y) in (("$EXTMIN", (ext.extmin.x, ext.extmin.y)), ("$EXTMAX", (ext.extmax.x, ext.extmax.y))):
            t = re.sub(r"(\n\s*9\n%s\n\s*10\n)[^\n]*(\n\s*20\n)[^\n]*(\n\s*30\n)[^\n]*" % re.escape(var), lambda m: f"{m.group(1)}{x:.6f}{m.group(2)}{y:.6f}{m.group(3)}0.0", t, count=1)
        open(path, "w", encoding="utf-8", newline="\n").write(t)
    return {"link": len(cond), "bak": stats["bak"], "audit_error": errs, "G": G}
