"""Generator penampang jalan per kelas ROW (60/50/32/23) dari as jalan masterplan.

Tiap polyline layer `Jalan As 1` dipetakan ke kelas ROW lewat polyline layer `ROW 60/50/32/23/26`
(salinan as jalan yang digeser +30000 di sumbu Y). Dari as + template penampang dibentuk strip:
median, aspal, kanstin K7, paving block (trotoar), taman, saluran, slope taman utility, batas ROW.

Template (m, dari as ke luar, satu sisi). Lebar blok kanstin+paving+taman = angka dari gambar;
PEMBAGIAN di dalam blok itu (KERB/PAVING/TAMAN) adalah ASUMSI dan bisa diubah di TEMPLATES.
"""
from __future__ import annotations
import json, math, os
from collections import defaultdict

# (kunci, lebar_m, layer)  -- urut dari as ke luar
def _tpl(median, aspal, kerb, paving, taman, saluran, slope):
    return [("MEDIAN", median, "RD_MEDIAN"), ("ASPAL", aspal, "RD_ASPAL"), ("KANSTIN", kerb, "RD_KANSTIN"),
            ("PAVING BLOCK", paving, "RD_PAVING"), ("TAMAN", taman, "RD_TAMAN"), ("SALURAN", saluran, "RD_SALURAN"),
            ("SLOPE TAMAN UTILITY", slope, "RD_UTILITY")]

TEMPLATES = {      # dari gambar DENAH JALAN ROW (setengah lebar, m). Total tiap blok sesuai dimensi gambar; pembagian kanstin/paving/taman di dalam blok diukur dari piksel gambar (perkiraan) -> edit lewat Family Manager
    "ROW 60": _tpl(12.5, 10.0, 0.2, 1.1, 0.5, 4.0, 1.7),     # 12.5+10+1.8+4+1.7 = 30
    "ROW 50": _tpl(4.5, 10.8, 0.2, 1.3, 1.5, 4.0, 2.7),      # = 25
    "ROW 32": _tpl(2.25, 9.0, 0.2, 1.0, 0.3, 2.0, 1.25),     # = 16
    "ROW 23": _tpl(0.0, 7.0, 0.2, 1.0, 0.3, 1.0, 2.0),       # = 11.5 (tanpa median, cat marka)
    "ROW 26": _tpl(0.0, 8.0, 0.2, 0.9, 0.4, 1.5, 2.0),       # ASUMSI (gambar tidak diberikan)
}
LAYER_COLOR = {"RD_MEDIAN": 3, "RD_ASPAL": 8, "RD_KANSTIN": 7, "RD_PAVING": 30, "RD_TAMAN": 82,
               "RD_SALURAN": 5, "RD_UTILITY": 52, "RD_ROW_BATAS": 1, "RD_AS": 9, "RD_TEKS": 2}


def half_width(cls):
    return sum(w for _, w, _ in TEMPLATES[cls])


def zone_edges(cls, key):
    """(offset_dalam, offset_luar) dari as untuk komponen `key`."""
    a = 0.0
    for k, w, _ in TEMPLATES[cls]:
        if k == key: return a, a + w
        a += w
    raise KeyError(key)


def aspal_outer(cls): return zone_edges(cls, "ASPAL")[1]
def kerb_block(cls): return sum(w for k, w, _ in TEMPLATES[cls] if k in ("KANSTIN", "PAVING BLOCK", "TAMAN"))


def extract_raw(dxf_path: str, out_json: str) -> dict:
    import ezdxf
    from . import cad
    ms = ezdxf.readfile(dxf_path).modelspace(); out = {}
    for l in ["Jalan As 1", "ROW 60", "ROW 50", "ROW 32", "ROW 23", "ROW 26"]:
        out[l] = [cad.lw_xy(e) for e in ms.query(f'LWPOLYLINE[layer=="{l}"]')]
    json.dump(out, open(out_json, "w")); return out


def classify(raw: dict, bbox=None, y_shift=30000.0, step=5.0):
    """-> list of roads: {pts, runs:[(d0,d1,cls)]}  (jarak sepanjang as)."""
    from shapely.geometry import LineString, Point
    rows = [(k, LineString([(x, y - y_shift) for x, y in P])) for k in ["ROW 60", "ROW 50", "ROW 32", "ROW 23", "ROW 26"] for P in raw.get(k, []) if len(P) > 1]
    roads = []
    for P in raw["Jalan As 1"]:
        if bbox and not any(bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3] for x, y in P): continue
        ls = LineString(P); L = ls.length; n = max(int(L // step), 1); lab = []
        for k in range(n):
            p = ls.interpolate((k + .5) * L / n); b = min(rows, key=lambda r: r[1].distance(p))
            lab.append(b[0] if b[1].distance(p) < 1.5 else None)
        last = next((x for x in lab if x), "ROW 32")                  # isi None dengan tetangga
        for i in range(n):
            if lab[i] is None: lab[i] = last
            else: last = lab[i]
        runs = []; s = 0
        for i in range(1, n + 1):
            if i == n or lab[i] != lab[s]: runs.append((s * L / n, i * L / n, lab[s])); s = i
        # run sangat pendek (<15 m) digabung ke tetangga
        merged = []
        for r in runs:
            if merged and (r[1] - r[0] < 15 or merged[-1][1] - merged[-1][0] < 15) and False: pass
            merged.append(list(r))
        roads.append({"pts": P, "len": L, "runs": [tuple(r) for r in merged]})
    return roads


FILLET_R = 11.1      # radius sudut simpang (asphalt) ala CAD; lapis luar ikut konsentris (radius + lebar lapis di dalamnya)
_FILLET_ORDER = ["RD_KANSTIN", "RD_PAVING", "RD_TAMAN", "RD_SALURAN", "RD_UTILITY"]


def round_corners(out, r0=None):
    """Sudut cekung di simpang/tikungan tajam dibulatkan seperti fillet CAD: gabungan tiap lapis (aspal+median, +kanstin, +paving, ...)
    di-'closing' (buffer +r lalu -r). shortcut: lebar lapis untuk radius = rata-rata TEMPLATES (bukan lebar kelas aktual); celah antar jalan < 2r ikut terisi."""
    from shapely.ops import unary_union
    r = FILLET_R if r0 is None else r0
    if r <= 0 or not out.get("RD_ASPAL"): return out
    polys = lambda g: [x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon" and x.area > 0.05]
    clo = lambda g, rr: g.buffer(rr, 16).buffer(-rr, 16)
    med = unary_union(out.get("RD_MEDIAN", [])) if out.get("RD_MEDIAN") else None
    raw = unary_union(out["RD_ASPAL"] + out.get("RD_MEDIAN", [])); prev = clo(raw, r)
    out["RD_ASPAL"] = polys(prev.difference(med) if med is not None else prev)
    for lay in _FILLET_ORDER:
        if not out.get(lay): continue
        ws = [w for t in TEMPLATES.values() for _, w, l in t if l == lay and w > 0] or [0.0]
        r += sum(ws) / len(ws); lay_raw = unary_union(out[lay]); raw = raw.union(lay_raw)
        fill = clo(raw, r).difference(prev).difference(lay_raw).intersection(prev.buffer(max(ws), 16))   # isian sudut dibatasi selebar lapisnya
        new = lay_raw.union(fill).difference(prev); out[lay] = polys(new); prev = prev.union(new)
    return out


def _band(sub, a, b, side):
    """Poligon strip antara offset a..b di sisi `side` (+1 kiri / -1 kanan) dari polyline."""
    kw = dict(cap_style=2, join_style=2, mitre_limit=3.0, single_sided=True)
    big = sub.buffer(side * b, **kw)
    return big.difference(sub.buffer(side * a, **kw)) if a > 1e-9 else big


def build_zones(roads):
    """-> {layer: [shapely geom]} (sudah dipotong aspal jalan lain), plus aspal union & garis tepi aspal luar."""
    from shapely.geometry import LineString
    from shapely.ops import substring, unary_union
    zones = defaultdict(list); edges = []; row_edges = []
    for rd in roads:
        ls = LineString(rd["pts"])
        for d0, d1, cls in rd["runs"]:
            if d1 - d0 < 1: continue
            sub = substring(ls, d0, d1)
            if sub.length < 1 or sub.geom_type != "LineString": continue
            a = 0.0
            for key, w, lay in TEMPLATES[cls]:
                if w <= 0: continue
                if key == "MEDIAN":
                    zones[lay].append(_band(sub, 0, w, 1).union(_band(sub, 0, w, -1)))
                else:
                    for s in (1, -1): zones[lay].append(_band(sub, a, a + w, s))
                a += w
            ao = aspal_outer(cls)
            for s in (1, -1):
                try:
                    oc = sub.offset_curve(s * ao, join_style=2, mitre_limit=3.0); edges.append((cls, oc))
                    row_edges.append(sub.offset_curve(s * half_width(cls), join_style=2, mitre_limit=3.0))
                except Exception: pass
    asp = unary_union(zones["RD_ASPAL"] + zones["RD_MEDIAN"][:0]) if zones["RD_ASPAL"] else None
    out = defaultdict(list)
    for lay, gs in zones.items():
        u = unary_union([g for g in gs if not g.is_empty])
        if lay != "RD_ASPAL" and asp is not None: u = u.difference(asp)
        out[lay] = [g for g in (getattr(u, "geoms", [u])) if g.geom_type == "Polygon" and g.area > 0.05]
    return round_corners(out), asp, edges, row_edges


_KIND_LAYER = {"MEDIAN": "RD_MEDIAN", "ASPAL": "RD_ASPAL", "KANSTIN": "RD_KANSTIN", "BAHU": "RD_KANSTIN", "PAVING BLOCK": "RD_PAVING",
               "TROTOAR": "RD_PAVING", "TAMAN": "RD_TAMAN", "SALURAN": "RD_SALURAN", "SLOPE TAMAN UTILITY": "RD_UTILITY", "UTILITY": "RD_UTILITY", "LAIN": "RD_TAMAN"}


def project_zones(road):
    """Strip ROW penuh semua jalan di RoadProject yang punya row_runs. Lebar tiap strip diambil dari road.xs[kelas] (bisa diedit,
    kiri/kanan boleh beda, lebar 0 = tidak ada), bila belum diedit dari TEMPLATES. -> ({layer: [Polygon]}, [garis batas ROW])."""
    from shapely.geometry import LineString
    from shapely.ops import substring, unary_union
    from . import xs as XSM
    zones = defaultdict(list); rowe = []; xsc = {}
    def xs_of(cls):
        if cls not in xsc: xsc[cls] = XSM.XS.from_dict(road.xs[cls]) if cls in road.xs else XSM.from_template(cls)
        return xsc[cls]
    for r in road.roads.values():
        if len(r.centerline) < 2 or not r.row_runs: continue
        ls = LineString([tuple(p) for p in r.centerline])
        for d0, d1, cls in r.row_runs:
            if d1 - d0 < 1: continue
            sub = substring(ls, d0, d1)
            if sub.length < 1 or sub.geom_type != "LineString": continue
            x = xs_of(cls)
            for side, sg in (("L", 1), ("R", -1)):
                a = 0.0
                for k, w, *_ in x.half(side):
                    w = float(w)
                    if w <= 0: continue
                    zones[_KIND_LAYER.get(k, "RD_TAMAN")].append(_band(sub, a, a + w, sg)); a += w
                try: rowe.append(sub.offset_curve(sg * a, join_style=2, mitre_limit=3.0))
                except Exception: pass
    asp = unary_union(zones["RD_ASPAL"]) if zones["RD_ASPAL"] else None
    out = {}
    for lay, gs in zones.items():
        u = unary_union([g for g in gs if not g.is_empty])
        if lay not in ("RD_ASPAL", "RD_MEDIAN") and asp is not None: u = u.difference(asp)
        out[lay] = [g for g in getattr(u, "geoms", [u]) if g.geom_type == "Polygon" and g.area > 0.05]
    return round_corners(out), [list(l.coords) for g in rowe for l in _lines(g)]


def clashes(zones, inp, wall=0.15, min_area=0.05):
    """Saluran yang menabrak trotoar (kanstin/paving) atau utility. -> (tabel [(link, 'TROTOAR'|'UTILITY', m2)], {jenis: [Polygon]})."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from .reservoir import virtual_links
    kinds = {"TROTOAR": unary_union(zones.get("RD_PAVING", []) + zones.get("RD_KANSTIN", [])), "UTILITY": unary_union(zones.get("RD_UTILITY", []))}
    nodes, cond = inp.nodes(), inp.conduits(); xs = {r[0]: r for r in inp.rows("XSECTIONS")}; virt = virtual_links(inp); rows = []; geoms = {k: [] for k in kinds}
    for l, c in cond.items():
        if l in virt or c.from_node not in nodes or c.to_node not in nodes: continue
        try: b = float(xs[l][3]) * max(int(float(xs[l][6])), 1) if len(xs[l]) > 6 else float(xs[l][3])
        except Exception: continue
        a, z = nodes[c.from_node], nodes[c.to_node]
        fp = LineString([(a.x, a.y), (z.x, z.y)]).buffer(b / 2 + wall, cap_style=2)
        for k, g in kinds.items():
            if g.is_empty: continue
            i = fp.intersection(g)
            if i.area > min_area: rows.append((l, k, round(i.area, 2))); geoms[k] += [q for q in getattr(i, "geoms", [i]) if q.geom_type == "Polygon"]
    return rows, geoms


def _lines(g):
    from shapely.geometry import MultiLineString
    if g.is_empty: return []
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def road_class_at(roads, x, y, max_d=60.0):
    """(kelas, offset bertanda, jarak_as) untuk titik; offset + = kiri arah as."""
    from shapely.geometry import LineString, Point
    p = Point(x, y); best = None
    for rd in roads:
        ls = LineString(rd["pts"]); d = ls.distance(p)
        if best is None or d < best[0]: best = (d, rd, ls)
    if best is None or best[0] > max_d: return None
    d, rd, ls = best; s = ls.project(p); q = ls.interpolate(s); q2 = ls.interpolate(min(s + 0.5, ls.length)) if s + 0.5 <= ls.length else ls.interpolate(s - 0.5)
    sgn = 1 if s + 0.5 <= ls.length else -1
    tx, ty = (q2.x - q.x) * sgn, (q2.y - q.y) * sgn
    cr = tx * (y - q.y) - ty * (x - q.x)
    cls = next((c for d0, d1, c in rd["runs"] if d0 <= s <= d1), rd["runs"][-1][2])
    return cls, (d if cr >= 0 else -d), d


def setback_fn(roads):
    """Jarak muka luar saluran dari tepi aspal = lebar blok kanstin+paving+taman kelas ROW di titik itu."""
    def f(x, y):
        r = road_class_at(roads, x, y)
        return kerb_block(r[0]) if r else 2.0
    return f


def conflict_table(inp, roads, wall=0.15):
    """Bandingkan lebar luar saluran terhadap strip saluran template."""
    nodes, cond = inp.nodes(), inp.conduits(); xs = {r[0]: r for r in inp.rows("XSECTIONS")}; rows = []
    for l, c in cond.items():
        a, b = nodes[c.from_node], nodes[c.to_node]; mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
        r = road_class_at(roads, mx, my, 40.0); x = xs.get(l)
        try: B = float(x[3]); H = float(x[2])
        except Exception: B = H = float("nan")
        if c.from_node.startswith("RES") or c.to_node.startswith("RES") or B != B: continue
        outer = B + 2 * wall
        if r is None:
            rows.append([l, "-", "", "", "", round(B, 2), round(H, 2), round(outer, 2), "", "", "di luar ROW / tak dekat as"]); continue
        cls, off, d = r; s0, s1 = zone_edges(cls, "SALURAN"); u0, u1 = zone_edges(cls, "SLOPE TAMAN UTILITY")
        strip = s1 - s0; avail = u1 - s0
        st = "muat" if outer <= strip + 1e-6 else ("muat jika slope utility dipakai" if outer <= avail + 1e-6 else "TIDAK MUAT")
        rows.append([l, cls, round(abs(off), 1), round(strip, 2), round(avail, 2), round(B, 2), round(H, 2), round(outer, 2),
                     round(max(outer - strip, 0), 2), round(max(outer - avail, 0), 2), st])
    return rows


CONFLICT_HDR = ["saluran", "kelas_ROW", "jarak_as_m", "strip_saluran_m", "strip_+_slope_utility_m", "B_m", "H_m",
                "lebar_luar_m", "kelebihan_vs_strip_m", "kelebihan_vs_strip+slope_m", "status"]


def add_row_layers(doc, msp, zones, edges, row_edges, roads, with_hatch=True, text_h=3.0):
    for lay, col in LAYER_COLOR.items():
        if lay not in doc.layers: doc.layers.add(lay, color=col)
    for lay, gs in zones.items():
        for g in gs:
            paths = [list(g.exterior.coords)] + [list(i.coords) for i in g.interiors]
            for P in paths: msp.add_lwpolyline([(x, y) for x, y in P], close=True, dxfattribs={"layer": lay})
            if with_hatch:
                h = msp.add_hatch(color=LAYER_COLOR[lay], dxfattribs={"layer": lay})
                for i, P in enumerate(paths): h.paths.add_polyline_path([(x, y) for x, y in P], is_closed=True, flags=1 if i == 0 else 16)
                if lay in ("RD_UTILITY", "RD_TAMAN"): h.set_pattern_fill("ANSI31", scale=2.0)
    for g in row_edges:
        for ln in _lines(g): msp.add_lwpolyline(list(ln.coords), dxfattribs={"layer": "RD_ROW_BATAS", "linetype": "DASHED"} if "DASHED" in doc.linetypes else {"layer": "RD_ROW_BATAS"})
    for rd in roads:
        msp.add_lwpolyline(rd["pts"], dxfattribs={"layer": "RD_AS", "linetype": "CENTER"} if "CENTER" in doc.linetypes else {"layer": "RD_AS"})
        from shapely.geometry import LineString
        from shapely.ops import substring
        ls = LineString(rd["pts"])
        for d0, d1, cls in rd["runs"]:
            if d1 - d0 < 40: continue
            n = max(int((d1 - d0) // 400), 1)
            for k in range(n):
                s = d0 + (k + .5) * (d1 - d0) / n; p = ls.interpolate(s); q = ls.interpolate(min(s + 2, ls.length)); p0 = ls.interpolate(max(s - 2, 0))
                ang = math.degrees(math.atan2(q.y - p0.y, q.x - p0.x)); ang = ang - 180 if ang > 90 or ang < -90 else ang
                msp.add_mtext(f"{cls}  (RW {2 * half_width(cls):.0f} m)", dxfattribs={"layer": "RD_TEKS", "char_height": text_h, "insert": (p.x, p.y), "attachment_point": 5, "rotation": ang})


def add_typical_sections(doc, msp, x0, y0, text_h=1.0, gap=8.0):
    """Potongan tipikal skala 1:1 (m) di sisi gambar: urut ROW 60, 50, 32, 23."""
    for lay, col in LAYER_COLOR.items():
        if lay not in doc.layers: doc.layers.add(lay, color=col)
    y = y0
    for cls in ["ROW 60", "ROW 50", "ROW 32", "ROW 23"]:
        hw = half_width(cls); H = 1.2
        msp.add_mtext(f"POTONGAN TIPIKAL {cls}  (total {2 * hw:.1f} m)", dxfattribs={"layer": "RD_TEKS", "char_height": text_h * 1.4, "insert": (x0, y + H + 3.0), "attachment_point": 7})
        for side in (-1, 1):
            a = 0.0
            for key, w, lay in TEMPLATES[cls]:
                if w <= 0: continue
                if key == "MEDIAN" and side == 1: a += w; continue
                lo, hi = (a, a + w) if side == 1 else (-(a + w), -a)
                if key == "MEDIAN": lo, hi = -w, w
                P = [(x0 + hw + lo, y), (x0 + hw + hi, y), (x0 + hw + hi, y + H), (x0 + hw + lo, y + H)]
                msp.add_lwpolyline(P, close=True, dxfattribs={"layer": lay})
                h = msp.add_hatch(color=LAYER_COLOR[lay], dxfattribs={"layer": lay}); h.paths.add_polyline_path(P, is_closed=True)
                if w >= 0.9:
                    cx = x0 + hw + (lo + hi) / 2
                    msp.add_mtext(f"{key}\\P{w * 1000 if key != 'MEDIAN' else 2 * w * 1000:.0f}", dxfattribs={"layer": "RD_TEKS", "char_height": text_h * 0.9, "insert": (cx, y - 0.6), "attachment_point": 8})
                a += w
        if cls == "ROW 23": msp.add_mtext("CAT MARKA JALAN", dxfattribs={"layer": "RD_TEKS", "char_height": text_h * 0.9, "insert": (x0 + hw, y + H + 0.4), "attachment_point": 8})
        y -= (H + gap)
    return y


def add_to_doc(doc, msp, roads, with_hatch=True):
    zones, asp, edges, row_edges = build_zones(roads)
    add_row_layers(doc, msp, zones, edges, row_edges, roads, with_hatch)
    return zones, edges


def export_row_sheet(inp, masterplan_dxf: str, out_dxf: str, out_csv: str | None = None, plot_scale: int = 1000, reposition_nodes: bool = True) -> dict:
    """Pipeline lengkap: as jalan masterplan -> kelas ROW -> penampang (layer RD_*) + gambar saluran, saluran
    digeser mengikuti setback per kelas ROW, tabel kecocokan lebar saluran vs strip saluran."""
    import csv
    from types import SimpleNamespace
    from . import cad_sheet as cs
    from .masterplan import model_bbox
    cache = os.path.splitext(masterplan_dxf)[0] + ".rowcache.json"
    if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(masterplan_dxf): raw = {k: [[tuple(p) for p in P] for P in v] for k, v in json.load(open(cache)).items()}
    else: raw = extract_raw(masterplan_dxf, cache)
    roads = classify(raw, model_bbox(inp, 300))
    zones, asp, edges, rowe = build_zones(roads)
    asphalt = [[False, list(g.coords)] for c, g in edges if g.geom_type == "LineString"]
    mv = cs.reposition(inp, asphalt, setback_fn(roads), max_d=12.0) if reposition_nodes else {"digeser": 0}
    cs.update_lengths(inp, cs._link_geometry(inp, asphalt))
    mp = SimpleNamespace(asphalt=asphalt, road_cl=[r["pts"] for r in roads])
    def hook(doc, msp):
        from ezdxf import bbox as eb
        add_row_layers(doc, msp, zones, edges, rowe, roads, True)
        e = eb.extents(msp); add_typical_sections(doc, msp, e.extmin.x, e.extmin.y - 60)
    st = cs.build_sheet(inp, out_dxf, mp, plot_scale, hook=hook,
                        setback_note="sesuai kelas ROW (ROW60 1.8 | ROW50 3.0 | ROW32 1.5 | ROW23 1.5 m dari tepi aspal)")
    rows = conflict_table(inp, roads)
    if out_csv:
        with open(out_csv, "w", newline="") as f: w = csv.writer(f); w.writerow(CONFLICT_HDR); w.writerows(rows)
    from collections import Counter
    return {"jalan": len(roads), "kelas": dict(Counter(c for r in roads for _, _, c in r["runs"])), "node_digeser": mv["digeser"],
            "audit_error": st["audit_error"], "status_lebar": dict(Counter(r[-1] for r in rows))}
