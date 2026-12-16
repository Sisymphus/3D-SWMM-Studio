"""Saluran precast U-ditch: katalog, pemilihan unit, dan laporan 'tambah tinggi / dipotong'.
Lebar x tinggi (m) per unit.  Tinggi kebutuhan = elevasi top saluran (tanah/jalan + lebihan) - dasar saluran (invert node).
 - kebutuhan > tinggi unit  -> TAMBAH tinggi (dinding sambungan cor di atas precast) = kebutuhan - tinggi unit.

 - kebutuhan < tinggi unit  -> DIPOTONG = tinggi unit - kebutuhan, tetapi sisa tinggi minimal MIN_H (1,0 m = tinggi unit terkecil). Bila kebutuhan < MIN_H, invert hampir/di atas tanah:
   dinding tetap MIN_H sehingga top MENONJOL di atas tanah+lebihan sebesar 'proud'."""
from __future__ import annotations
import math, csv
CATALOG = [("U80", 0.8, 1.0), ("U100", 1.0, 1.5), ("U150", 1.5, 1.5), ("U200", 2.0, 2.0), ("U250", 2.5, 2.0), ("U300", 3.0, 2.0)]   # nama, lebar, tinggi
MIN_H = 1.0      # tinggi dinding terpasang minimum (m): precast tidak dipotong lebih pendek dari ini
MAX_UNITS = 4


def match(width: float):
    for nm, b, h in CATALOG:
        if abs(b - width) < 0.011: return nm, b, h
    return None


def qfull(B, H, n, s, nb=1):
    A = B * H; R = A / (B + 2 * H)
    return nb * A * R ** (2 / 3) * math.sqrt(s) / n


def built_height(Hp, H_req):
    """tinggi precast yang terpasang (dipotong bila kebutuhan lebih pendek, min MIN_H)."""
    return min(Hp, max(H_req, MIN_H))


def choose(q, n, s, H_req, tgt=0.99, max_units=MAX_UNITS):
    """Unit paling sedikit yang kapasitasnya cukup (Q/Qfull <= tgt) dihitung pada tinggi precast yang terpasang; seri: koreksi tinggi terkecil, lalu luas terkecil."""
    best = None
    for nm, B, Hp in CATALOG:
        Hh = built_height(Hp, H_req); add = max(0.0, H_req - Hp); cut = Hp - Hh
        for nb in range(1, max_units + 1):
            r = q / qfull(B, Hh, n, s, nb) if s > 0 else 9e9
            key = (r > tgt, nb if r <= tgt else r, add + 2 * cut, B * Hh * nb)
            if best is None or key < best[0]: best = (key, dict(name=nm, B=B, Hp=Hp, nb=nb, Hh=Hh, add=add, cut=cut, ratio=r))
    return best[1]


def choose_limited(q, n, s, H_req, tgt=0.95, wmax=3.0, nmax=2, hmax=3.5, hstep=0.25):
    """Pilih saluran dengan lebar tiap unit <= wmax (mis. 3 m di tepi jalan) dan paling banyak nmax saluran (mis. 2 = kiri + kanan jalan).
    Kapasitas dinaikkan dengan TINGGI dinding (tambahan di atas tinggi katalog, sampai hmax), bukan lebar. Urutan: jumlah saluran paling sedikit,
    lalu tinggi terendah, lalu lebar terkecil. Bila tidak ada yang cukup -> hasil dengan rasio terkecil (flag fits=False)."""
    best = None; fb = None
    for nm, B, Hp in CATALOG:
        if B > wmax + 1e-9: continue
        Hh = built_height(Hp, H_req)
        hcap = min(hmax, max(H_req, MIN_H)); hs = [Hh]; h = Hp      # dinding tidak boleh melebihi top (tanah/jalan + lebihan) kecuali saluran menonjol; tinggi paling banyak hmax
        while h < hcap - 1e-9:
            h = round(min(h + hstep, hcap), 3); hs.append(h)
        for nb in range(1, nmax + 1):
            for Hx in hs:
                r = q / qfull(B, Hx, n, s, nb) if s > 0 else 9e9
                d = dict(name=nm, B=B, Hp=Hp, nb=nb, Hh=Hx, add=max(0.0, H_req - Hp, Hx - Hp), cut=max(0.0, Hp - Hx), ratio=r, fits=r <= tgt)
                if r <= tgt:
                    key = (nb, Hx, B)
                    if best is None or key < best[0]: best = (key, d)
                if fb is None or r < fb["ratio"]: fb = d
    return best[1] if best else fb


def required_height(inp, road, c, nodes, extra=0.15):
    """(H_req, top_el, g_up, g_dn, mode): top datar = tanah tertinggi di dua ujung + lebihan; H = top - dasar terendah (hilir)."""
    from .quantities import _inverts, ground_at_ends
    inv = _inverts(inp, c, nodes)
    gu, gd, mode = ground_at_ends(inp, road, c, nodes, "road")
    top = max(gu, gd) + extra
    return top - min(inv), top, gu, gd, mode


def fit_table(inp, road, extra=0.15):
    from .design import link_barrels
    from .reservoir import virtual_links
    nodes = inp.nodes(); bar = link_barrels(inp); out = []; virt = virtual_links(inp)
    for c in inp.conduits().values():
        if c.name in virt: continue
        if c.from_node not in nodes or c.to_node not in nodes or c.shape.upper() != "RECT_OPEN": continue
        H, top, gu, gd, mode = required_height(inp, road, c, nodes, extra)
        m = match(c.width); nb = bar.get(c.name, 1)
        if m:
            nm, B, Hp = m; Hh = built_height(Hp, H); add = max(0.0, H - Hp); cut = Hp - Hh
            if c.depth > Hp + 0.02: Hh = c.depth; add = max(add, c.depth - Hp); cut = 0.0     # dinaikkan untuk kapasitas (lebar dibatasi)
        else:
            nm, B, Hp, Hh, add, cut = "custom", c.width, c.depth, c.depth, 0.0, 0.0
        from .quantities import _inverts
        iu, idn = _inverts(inp, c, nodes)
        note = "invert at/above ground: wall stands proud" if H < MIN_H else ""
        if m and abs(c.depth - Hh) > 0.02: note = (note + "; " if note else "") + f"model height {c.depth:.2f} <> {Hh:.2f}"
        proud = max(0.0, min(iu, idn) + Hh + add - top)
        out.append(dict(name=c.name, type=nm, units=nb, width=B, hp=Hp, h_req=H, built=Hh, add=add, cut=cut, proud=proud, top=top, g_up=gu, g_dn=gd, inv_up=iu, inv_dn=idn,
                        length=c.length, slope=(iu - idn) / c.length * 100 if c.length else 0.0, mode=mode, model_h=c.depth, note=note))
    return out


FIT_COLS = ["name", "type", "units", "width", "hp", "h_req", "built", "add", "cut", "proud", "top", "g_up", "g_dn", "inv_up", "inv_dn", "length", "slope", "mode", "model_h", "note"]


def fit_to_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(FIT_COLS)
        for r in rows: w.writerow([f"{r[k]:.3f}" if isinstance(r[k], float) else r[k] for k in FIT_COLS])


def summary(rows):
    a = [r for r in rows if r["add"] > 1e-6]; k = [r for r in rows if r["cut"] > 1e-6]
    return dict(n=len(rows), n_add=len(a), len_add=sum(r["length"] * r["units"] for r in a), max_add=max((r["add"] for r in a), default=0.0),
                n_cut=len(k), len_cut=sum(r["length"] * r["units"] for r in k), max_cut=max((r["cut"] for r in k), default=0.0),
                n_proud=sum(1 for r in rows if r["proud"] > 0.01), max_proud=max((r["proud"] for r in rows), default=0.0))


def apply_sizes(inp, sizes: dict):
    """sizes {saluran: (lebar unit, tinggi terpasang, jumlah unit)} -> XSECTIONS; lalu naikkan max depth node."""
    from .design import sync_node_depths
    def fn(r):
        if r[0] in sizes:
            B, H, nb = sizes[r[0]]; r = list(r) + ["0"] * (7 - len(r)); r[2], r[3], r[6] = f"{H:g}", f"{B:g}", str(nb); return r
    inp.update_rows("XSECTIONS", fn); sync_node_depths(inp)


def auto_size(inp, road, res, extra=0.15, tgt=0.99, skip=(), wmax=None, nmax=2, hmax=3.5):
    """Pilih unit precast untuk semua saluran persegi terbuka dari debit puncak hasil simulasi. -> {saluran: dict hasil choose}."""
    from .design import link_slopes
    from .reservoir import virtual_links
    nodes = inp.nodes(); sl = link_slopes(inp); out = {}; skip = set(skip) | virtual_links(inp)
    for c in inp.conduits().values():
        if c.name in skip or c.shape.upper() != "RECT_OPEN" or c.name not in res.link_names or sl.get(c.name, 0) <= 1e-6: continue
        H = required_height(inp, road, c, nodes, extra)[0]
        q = res.max_flow(c.name)
        out[c.name] = choose_limited(q, c.roughness, sl[c.name], H, tgt, wmax, nmax, hmax) if wmax else choose(q, c.roughness, sl[c.name], H, tgt)
    return out


def set_node_rims(inp, road, extra=0.15):
    """Max depth tiap junction = puncak dinding tertinggi saluran yang tersambung (top datar atau tinggi terpasang, mana yang lebih besar)."""
    nodes = inp.nodes(); need = {}
    for c in inp.conduits().values():
        if c.from_node not in nodes or c.to_node not in nodes: continue
        H, top, *_ = required_height(inp, road, c, nodes, extra)
        for nn in (c.from_node, c.to_node):
            need[nn] = max(need.get(nn, 0.0), max(c.depth, top - nodes[nn].invert))
    def fn(r):
        if r and r[0] in need and len(r) > 2:
            r = list(r); r[2] = f"{max(need[r[0]], 0.1):.3f}"; return r
    return inp.update_rows("JUNCTIONS", fn)
