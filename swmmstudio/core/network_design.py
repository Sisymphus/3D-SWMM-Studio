"""Desain jaringan: sambungkan node buntu, outlet reservoir, perbaiki kemiringan (min/maks),
terjunan & tangga saluran untuk beda elevasi ekstrem, ukur penampang, tabel bak kontrol.

ASUMSI KUNCI: elevasi node di model = elevasi DASAR saluran (invert) hasil bacaan CAD/asumsi.
Perbaikan kemiringan datar dilakukan dengan menaikkan dasar hulu (dihitung dari outfall ke hulu).
Cek elevasi muka tanah nyata sebelum dipakai untuk gambar kerja.
"""
from __future__ import annotations
import csv, json, math, os
from collections import defaultdict, deque
from dataclasses import dataclass, field
from .inp import InpModel
from . import design


@dataclass
class DesignOpts:
    smin: float = 0.002          # kemiringan minimum (self-cleansing)
    smax: float = 0.003          # kemiringan maks di dalam saluran; kelebihan jatuh ke terjunan/tangga
    drop_single_max: float = 1.0 # beda tinggi <= ini -> 1 bak terjun
    step_height: float = 0.6     # tinggi anak tangga (riser) maks pada tangga saluran
    dead_end_radius: float = 150.0
    outlet_orifice_dia: float = 0.6
    orifice_cd: float = 0.65
    bak_spacing: float = 50.0    # jarak maks bak kontrol pada saluran lurus (m)
    iterations: int = 2
    max_fill: float = 0.8
    vmax: float = 3.0
    h_min: float = 0.6           # kedalaman galian minimum (tinggi saluran) di bawah muka tanah referensi
    size_min_slope: float = 0.0002
    split_steps: bool = False    # True = tiap anak tangga jadi node+konduit sendiri (model jadi sangat besar)
    ground: dict | None = None   # {node: elevasi tanah} dari masterplan
    inlet_width: float = 2.0     # ukuran tetap sambungan inlet ke reservoir (tidak ikut sizing saluran)
    inlet_depth: float = 1.0


def _dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])


def _graph(inp):
    c = inp.conduits(); out = defaultdict(list); inn = defaultdict(list)
    for n, k in c.items():
        out[k.from_node].append(n); inn[k.to_node].append(n)
    return c, out, inn


def _upstream(inp, start):
    c, out, inn = _graph(inp); seen = {start}; q = deque([start])
    while q:
        x = q.popleft()
        for l in inn[x]:
            f = c[l].from_node
            if f not in seen: seen.add(f); q.append(f)
    return seen


def _reaches_outfall(inp):
    nodes = inp.nodes(); c, out, inn = _graph(inp)
    ok = {n for n, v in nodes.items() if v.kind == "OUTFALL"}; q = deque(ok)
    while q:
        x = q.popleft()
        for l in inn[x]:
            f = c[l].from_node
            if f not in ok: ok.add(f); q.append(f)
    return ok


def _add_conduit(inp, name, a, b, length, like, in_off=0.0, out_off=0.0):
    r = inp.rows("CONDUITS"); x = inp.rows("XSECTIONS")
    rough = float(next(q for q in r if q[0] == like)[4])
    xs = next(q for q in x if q[0] == like)
    r.append([name, a, b, f"{length:.2f}", rough, in_off, out_off, 0, 0]); inp.set_rows("CONDUITS", r)
    x.append([name] + xs[1:]); inp.set_rows("XSECTIONS", x)


def _add_junction(inp, name, elev, maxd, xy):
    inp.set_rows("JUNCTIONS", inp.rows("JUNCTIONS") + [[name, f"{elev:.3f}", f"{maxd:.3f}", 0, 0, 0]])
    inp.set_rows("COORDINATES", inp.rows("COORDINATES") + [[name, f"{xy[0]:.3f}", f"{xy[1]:.3f}"]])


# ------------------------------------------------------------------ 1. node buntu & outlet reservoir
def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return _dist(p, (a[0] + t * dx, a[1] + t * dy))


def _storage_polys(inp, nodes):
    """Poligon catchment yang outlet-nya STORAGE = tapak reservoir."""
    polys = defaultdict(list)
    for r in inp.rows("POLYGONS"): polys[r[0]].append((float(r[1]), float(r[2])))
    return {r[2]: polys[r[0]] for r in inp.rows("SUBCATCHMENTS") if r[2] in nodes and nodes[r[2]].kind == "STORAGE" and polys.get(r[0])}


def connect_dead_ends(inp, o: DesignOpts, log: list):
    nodes = inp.nodes(); c, out, inn = _graph(inp)
    cnt = max([int(k[1:]) for k in c if k[1:].isdigit()] + [0])
    sp = _storage_polys(inp, nodes)
    for nn, nd in list(nodes.items()):
        if nd.kind != "JUNCTION" or out[nn]:
            continue
        near = [(min(_seg_dist((nd.x, nd.y), P[i], P[(i + 1) % len(P)]) for i in range(len(P))), st) for st, P in sp.items()]
        near = [x for x in near if x[0] <= 25.0]
        if near:   # ujung buntu di tepi reservoir = inlet reservoir yang belum tersambung
            dd, st = min(near); cnt += 1; like = (inn[nn] or [next(iter(c))])[0]
            _add_conduit(inp, f"C{cnt}", nn, st, 5.0, like); design.set_sections(inp, [f"C{cnt}"], depth=o.inlet_depth, width=o.inlet_width); c, out, inn = _graph(inp)
            log.append({"jenis": "node_buntu", "node": nn, "status": f"{dd:.0f} m dari tepi {st} -> disambung C{cnt} sebagai inlet reservoir [ASUMSI — verifikasi]"}); continue
        ups = _upstream(inp, nn); good = _reaches_outfall(inp)
        cand = [(_dist((nd.x, nd.y), (m.x, m.y)), k) for k, m in nodes.items()
                if k not in ups and k in good and k != nn and m.invert <= nd.invert + 1e-6
                and m.kind != "STORAGE" and _dist((nd.x, nd.y), (m.x, m.y)) <= o.dead_end_radius]
        if not cand:
            log.append({"jenis": "node_buntu", "node": nn, "status": "TIDAK ADA kandidat hilir <= %.0f m — perlu keputusan manual" % o.dead_end_radius}); continue
        d, tgt = min(cand); cnt += 1; like = next(iter(c))
        # penampang mengikuti saluran masuk terbesar
        like = (inn[nn] or [like])[0]
        _add_conduit(inp, f"C{cnt}", nn, tgt, d, like); c = inp.conduits(); c, out, inn = _graph(inp)
        log.append({"jenis": "node_buntu", "node": nn, "status": f"disambung C{cnt} -> {tgt} ({d:.0f} m) [ASUMSI — verifikasi di gambar]"})


def add_storage_outlets(inp, o: DesignOpts, log: list):
    nodes = inp.nodes(); c, out, inn = _graph(inp)
    for nn, nd in list(nodes.items()):
        if nd.kind != "STORAGE" or out[nn]:
            continue
        ups = _upstream(inp, nn); good = _reaches_outfall(inp)
        cand = [(_dist((nd.x, nd.y), (m.x, m.y)), k) for k, m in nodes.items()
                if k not in ups and k in good and m.kind == "JUNCTION" and m.invert < nd.invert - 0.2]
        if not cand:
            log.append({"jenis": "outlet_reservoir", "node": nn, "status": "tidak ada tujuan lebih rendah"}); continue
        d, tgt = min(cand); t = nodes[tgt]
        ux, uy = (t.x - nd.x) / d, (t.y - nd.y) / d
        ro = f"RO_{nn}"; z = nd.invert - 0.1
        _add_junction(inp, ro, z, 1.5, (nd.x + 12 * ux, nd.y + 12 * uy))
        area = math.pi * o.outlet_orifice_dia ** 2 / 4
        inp.set_rows("ORIFICES", inp.rows("ORIFICES") + [[f"OR_{nn}", nn, ro, "SIDE", 0, o.orifice_cd, "NO", 0]])
        inp.set_rows("XSECTIONS", inp.rows("XSECTIONS") + [[f"OR_{nn}", "CIRCULAR", o.outlet_orifice_dia, 0, 0, 0, 1]])
        cnt = max(int(k[1:]) for k in inp.conduits() if k[1:].isdigit()) + 1
        like = next(iter(inp.conduits()))
        _add_conduit(inp, f"C{cnt}", ro, tgt, d - 12, like)
        log.append({"jenis": "outlet_reservoir", "node": nn, "status": f"orifice OR_{nn} Ø{o.outlet_orifice_dia} m -> {ro} -> C{cnt} ke {tgt} ({d:.0f} m) [ASUMSI tujuan = node lebih rendah terdekat]"})


# ------------------------------------------------------------------ 2. kemiringan, terjunan, tangga
def _polyline(inp, link, nodes, cond):
    pts = [(nodes[cond[link].from_node].x, nodes[cond[link].from_node].y)]
    pts += [(float(r[1]), float(r[2])) for r in inp.rows("VERTICES") if r[0] == link]
    pts.append((nodes[cond[link].to_node].x, nodes[cond[link].to_node].y)); return pts


def _point_at(pts, f):
    tot = sum(_dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) or 1.0
    t = f * tot
    for i in range(len(pts) - 1):
        d = _dist(pts[i], pts[i + 1])
        if t <= d or i == len(pts) - 2:
            u = t / d if d else 0; return (pts[i][0] + u * (pts[i + 1][0] - pts[i][0]), pts[i][1] + u * (pts[i + 1][1] - pts[i][1]))
        t -= d


def fix_slopes(inp, o: DesignOpts, log: list):
    """Naikkan dasar hulu bila kemiringan < smin (dihitung dari outfall ke hulu). Node STORAGE & RO_* tetap."""
    nodes, c = inp.nodes(), inp.conduits(); fixed = {k for k, v in nodes.items() if v.kind in ("STORAGE", "OUTFALL") or k.startswith("RO_")}
    req = {k: v.invert for k, v in nodes.items()}
    g = o.ground or {}
    capped = set()
    for _ in range(len(nodes) + 2):
        ch = False
        for l, k in c.items():
            need = req[k.to_node] + o.smin * k.length
            if k.from_node in g:                      # tidak boleh melewati muka tanah - h_min
                lim = max(nodes[k.from_node].invert, g[k.from_node] - o.h_min)
                if need > lim + 1e-6: need = lim; capped.add(l)
            if need > req[k.from_node] + 1e-6 and k.from_node not in fixed:
                req[k.from_node] = need; ch = True
        if not ch: break
    else:
        log.append({"jenis": "siklus", "status": "jaringan punya loop; kenaikan invert tidak konvergen"})
    raised = {k: (nodes[k].invert, req[k]) for k in req if req[k] > nodes[k].invert + 1e-6}
    def fn(r):
        if r[0] in raised: r[1] = f"{raised[r[0]][1]:.3f}"; return r
    inp.update_rows("JUNCTIONS", fn)
    for l, k in c.items():
        sl = (req[k.from_node] - req[k.to_node]) / k.length
        if sl < o.smin - 1e-6:
            why = "terbatas muka tanah masterplan (galian min %.1f m)" % o.h_min if l in capped else "node tetap (reservoir/outlet)"
            log.append({"jenis": "slope_tak_terpenuhi", "link": l, "status": "slope tersedia %.5f < smin %.4f — %s" % (sl, o.smin, why)})
    return raised


def apply_drops_and_steps(inp, o: DesignOpts, log: list) -> list:
    """Kelebihan beda tinggi terhadap smax -> terjunan (1 bak) atau tangga saluran (banyak anak tangga).
    Mengembalikan daftar tangga/terjunan."""
    nodes, c = inp.nodes(), inp.conduits(); res = []
    conds = list(c.items()); vert = inp.rows("VERTICES")
    new_vert = [r for r in vert]; new_c = []; new_x = []; new_j = []; new_xy = []
    xs = {r[0]: r for r in inp.rows("XSECTIONS")}
    out_off_new: dict[str, tuple] = {}
    for l, k in conds:
        a, b = nodes[k.from_node], nodes[k.to_node]
        F = a.invert - b.invert; E = F - o.smax * k.length
        if E <= 0.05: continue
        if E <= o.drop_single_max:
            out_off_new[l] = (0.0, E); res.append({"link": l, "tipe": "terjun", "tinggi": E, "n_anak_tangga": 1, "slope_tanah": F / k.length}); continue
        n = math.ceil(E / o.step_height - 1e-9); riser = E / n
        if not o.split_steps:   # 1 link = 1 konduit; beda tinggi ditampung sumur terjun di ujung hilir
            out_off_new[l] = (0.0, E)
            res.append({"link": l, "tipe": "tangga", "tinggi": E, "n_anak_tangga": n, "riser": riser, "tread": k.length / n, "slope_tanah": F / k.length, "to_node": k.to_node}); continue
        pts = _polyline(inp, l, nodes, c)
        # ganti link asli menjadi n segmen
        seg_nodes = [k.from_node]
        for i in range(1, n):
            nm = f"{l}T{i}"; z = a.invert - F * i / n; xy = _point_at(pts, i / n)
            new_j.append([nm, f"{z:.3f}", f"{riser + 0.6 + k.depth:.3f}", 0, 0, 0]); new_xy.append([nm, f"{xy[0]:.3f}", f"{xy[1]:.3f}"]); seg_nodes.append(nm)
        seg_nodes.append(k.to_node)
        new_vert = [r for r in new_vert if r[0] != l]
        for i in range(n):
            nm = l if i == 0 else f"{l}S{i}"
            new_c.append([nm, seg_nodes[i], seg_nodes[i + 1], f"{k.length / n:.2f}", k.roughness, 0, f"{riser:.3f}", 0, 0])
            new_x.append([nm] + xs[l][1:])
        out_off_new[l] = None
        res.append({"link": l, "tipe": "tangga", "tinggi": E, "n_anak_tangga": n, "riser": riser, "tread": k.length / n, "slope_tanah": F / k.length})
    # tulis
    rows = []
    for r in inp.rows("CONDUITS"):
        l = r[0]
        if l in out_off_new:
            if out_off_new[l] is None: continue  # diganti segmen
            r = r + ["0"] * (9 - len(r)); r[5], r[6] = str(out_off_new[l][0]), f"{out_off_new[l][1]:.3f}"
        rows.append(r)
    xr = [r for r in inp.rows("XSECTIONS") if not (r[0] in out_off_new and out_off_new[r[0]] is None)]
    inp.set_rows("CONDUITS", rows + new_c); inp.set_rows("XSECTIONS", xr + new_x)
    inp.set_rows("JUNCTIONS", inp.rows("JUNCTIONS") + new_j); inp.set_rows("COORDINATES", inp.rows("COORDINATES") + new_xy)
    inp.set_rows("VERTICES", new_vert)
    design.sync_node_depths(inp)
    return res


# ------------------------------------------------------------------ 3. bak kontrol
def bak_kontrol(inp, o: DesignOpts, steps: list) -> list[dict]:
    nodes, c = inp.nodes(), inp.conduits(); _, out, inn = _graph(inp)
    stepset = {s["link"] for s in steps if s["tipe"] == "tangga"}
    rows = []
    for nn, nd in nodes.items():
        if nd.kind == "STORAGE": continue
        ls = [c[l] for l in out[nn] + inn[nn]]
        if not ls: continue
        W = max(k.width for k in ls); H = max(k.depth for k in ls)
        drop_in = max([k.out_offset for l in inn[nn] for k in [c[l]]] + [0.0])
        base = nn.split("T")[0]
        if nd.kind == "OUTFALL": tipe = "kepala outlet / headwall"
        elif "T" in nn and nn[1:].replace("T", "").isdigit(): tipe = "bak anak tangga (tangga saluran)"
        elif any(c[l].to_node == nn for l in inn[nn] if l in stepset): tipe = "bak ujung tangga saluran"
        elif drop_in > 0.05: tipe = "bak terjun"
        elif len(ls) >= 3: tipe = "bak pertemuan"
        elif len(inn[nn]) == 0: tipe = "bak awal"
        else: tipe = "bak kontrol"
        dim = max(0.8, round((W + 0.6) * 10 / 10, 1))
        rows.append({"bak": f"BK-{nn}", "node": nn, "tipe": tipe, "x": nd.x, "y": nd.y, "invert": nd.invert,
                     "kedalaman_total": round(nd.max_depth + (0.3 if nd.kind == "JUNCTION" else 0), 2),
                     "dim_dalam_PxL": f"{dim:.1f} x {dim:.1f}", "n_saluran": len(ls), "tinggi_terjun": round(drop_in, 2),
                     "catatan": ""})
    # bak antara pada saluran panjang
    extra = []
    for l, k in c.items():
        if l.startswith("OR_"): continue
        n = max(0, math.ceil(k.length / o.bak_spacing) - 1)
        if n: extra.append((l, n))
    return rows, extra


def write_schedule(path, rows, extra, steps, raised, log):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["BAK KONTROL"]); w.writerow(list(rows[0].keys()))
        for r in rows: w.writerow(list(r.values()))
        w.writerow([]); w.writerow(["BAK ANTARA (saluran lebih panjang dari spasi maks)"]); w.writerow(["saluran", "jumlah_bak_antara"])
        for l, n in extra: w.writerow([l, n])
        w.writerow([]); w.writerow(["TERJUNAN & TANGGA SALURAN"]); w.writerow(["saluran", "tipe", "beda_tinggi_m", "jumlah_anak_tangga", "riser_m", "tread_m", "slope_tanah"])
        for s in steps: w.writerow([s["link"], s["tipe"], f"{s['tinggi']:.2f}", s["n_anak_tangga"], f"{s.get('riser', s['tinggi']):.2f}", f"{s.get('tread', 0):.1f}", f"{s['slope_tanah']:.4f}"])
        w.writerow([]); w.writerow(["DASAR DINAIKKAN (perbaikan slope datar)"]); w.writerow(["node", "invert_lama", "invert_baru"])
        for k, (a, b) in raised.items(): w.writerow([k, f"{a:.3f}", f"{b:.3f}"])
        w.writerow([]); w.writerow(["ASUMSI / PERLU KEPUTUSAN"]); 
        for x in log: w.writerow([x.get("jenis"), x.get("node", x.get("link", "")), x.get("status")])


def design_network(inp: InpModel, workdir: str, o: DesignOpts | None = None) -> dict:
    o = o or DesignOpts(); log: list = []
    connect_dead_ends(inp, o, log)
    add_storage_outlets(inp, o, log)
    inl = sorted(design.fixed_links(inp))
    if inl:
        design.set_sections(inp, inl, depth=o.inlet_depth, width=o.inlet_width)
        log.append({"jenis": "inlet_reservoir", "link": ",".join(inl), "status": f"ukuran inlet dikunci {o.inlet_width:g} x {o.inlet_depth:g} m (tidak ikut sizing saluran) [ASUMSI — ganti sesuai desain inlet]"})
    raised = fix_slopes(inp, o, log)
    steps = apply_drops_and_steps(inp, o, log)
    rows, res = design.auto_size(inp, workdir, iterations=o.iterations, max_fill=o.max_fill, vmax=o.vmax, min_slope=o.size_min_slope, skip=design.fixed_links(inp))
    inlets = []
    if design.fixed_links(inp):
        for _ in range(2):                         # inlet reservoir dihitung dari debit, lalu saluran hulu disesuaikan ulang
            inlets = design.size_inlets(inp, res, depth=o.inlet_depth, b_max=o.inlet_width * 1.5)
            rows, res = design.auto_size(inp, workdir, iterations=1, max_fill=o.max_fill, vmax=o.vmax, min_slope=o.size_min_slope, skip=design.fixed_links(inp))
        log.append({"jenis": "inlet_reservoir_ukuran", "link": ";".join(f"{i['link']}:{i['barrels']}x{i['B_per_barrel']}" for i in inlets), "status": "dihitung dari debit (v=1.5 m/s, barrel paralel)"})
    sizing = res
    bak, extra = bak_kontrol(inp, o, steps)
    return {"inlets": inlets, "log": log, "raised": raised, "steps": steps, "bak": bak, "bak_antara": extra, "size_rows": rows, "result": res}


def append_bak_to_dxf(dxf_path: str, bak: list[dict], plot_scale: int = 500):
    """Tambahkan simbol bak kontrol (persegi ukuran dalam sesungguhnya + dinding 0.15) ke DXF terskala (satuan mengikuti INSUNITS)."""
    import ezdxf
    doc = ezdxf.readfile(dxf_path); u = {4: 1000.0, 5: 100.0, 6: 1.0}.get(doc.header.get("$INSUNITS", 6), 1.0)
    if "BAK_KONTROL" not in doc.layers: doc.layers.add("BAK_KONTROL", color=1)
    if "BAK_TEKS" not in doc.layers: doc.layers.add("BAK_TEKS", color=7)
    msp = doc.modelspace(); th = 2.5e-3 * plot_scale * u
    for b in bak:
        s = float(b["dim_dalam_PxL"].split("x")[0]) + 0.3
        h = s / 2 * u; x, y = b["x"] * u, b["y"] * u
        msp.add_lwpolyline([(x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)], close=True, dxfattribs={"layer": "BAK_KONTROL"})
        msp.add_text(b["bak"], height=th * 0.8, dxfattribs={"layer": "BAK_TEKS"}).set_placement((x + h * 1.2, y + h * 1.2))
    doc.saveas(dxf_path)


def write_ground_csv(path, ref):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(list(ref[0].keys()))
        for r in ref: w.writerow(list(r.values()))
