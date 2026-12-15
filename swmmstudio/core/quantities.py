"""Volume pekerjaan saluran (beton, galian, urugan, bekisting) dan penyetelan tinggi dinding terhadap jalan.  Tanpa Qt.

Pendekatan: penampang di-slice sepanjang saluran (N irisan); invert dan muka tanah/jalan diinterpolasi linear antara ujung hulu dan hilir.
Ini perhitungan kuantitas awal (bukan BQ final): galian dinding tegak, ruang kerja tetap, kemiringan galian tidak dihitung.
"""
from __future__ import annotations
import math
from dataclasses import dataclass

MODES = {"road": "Road surface (needs road placement)", "rim": "Node rim (invert + max depth)", "abs": "Absolute elevation"}


@dataclass
class QParams:
    wall: float = 0.15        # tebal dinding (m)
    base: float = 0.15        # tebal pelat dasar (m)
    top: float = 0.15         # tebal pelat atas, hanya penampang tertutup (m)
    lean: float = 0.10        # lantai kerja / beton tumbuk (m); 0 = tanpa
    work: float = 0.30        # ruang kerja tiap sisi galian (m)
    slices: int = 20


def _inverts(inp, c, nodes):
    up, dn = nodes.get(c.from_node), nodes.get(c.to_node)
    if up is None or dn is None: return None
    if str(inp.option("LINK_OFFSETS", "DEPTH")).upper() == "ELEVATION": return c.in_offset, c.out_offset
    return up.invert + c.in_offset, dn.invert + c.out_offset


def ground_at_ends(inp, road, c, nodes, mode="road", value=0.0):
    """-> (ref_up, ref_dn, mode_dipakai).  Mode 'road' jatuh ke 'rim' bila saluran belum ditempatkan pada jalan."""
    up, dn = nodes[c.from_node], nodes[c.to_node]
    if mode == "abs": return value, value, "abs"
    pl = road.placements.get(c.name) if road is not None else None
    if mode == "road" and pl is not None and pl.road in road.roads:
        rd = road.roads[pl.road]; x = pl.offset if pl.side == "R" else -pl.offset
        return rd.surface(pl.sta_up, x), rd.surface(pl.sta_down, x), "road"
    g = getattr(road, "ground", None) if road is not None else None
    if mode == "road" and g and c.from_node in g and c.to_node in g: return g[c.from_node], g[c.to_node], "ground"
    return up.invert + up.max_depth, dn.invert + dn.max_depth, "rim"


def fit_top(inp, road, name, mode="road", extra=0.15, value=0.0):
    """Atur tinggi penampang agar bibir dinding = referensi + lebihan di KEDUA ujung (diambil yang terbesar).  -> dict(depth, top_up, top_dn, mode)."""
    from . import edit
    nodes = inp.nodes(); c = inp.conduits().get(name)
    if c is None: raise edit.EditError(f"conduit {name} not found")
    inv = _inverts(inp, c, nodes)
    if inv is None: raise edit.EditError("channel end nodes not found")
    ru, rd_, used = ground_at_ends(inp, road, c, nodes, mode, value)
    top_up, top_dn = ru + extra, rd_ + extra
    depth = max(top_up - inv[0], top_dn - inv[1])
    if depth <= 0.05: raise edit.EditError(f"{name}: required height {depth:.3f} m is too small (invert is above the requested top)")
    edit.set_link(inp, name, depth=round(depth, 3))
    if road is not None: road.top_rules[name] = (mode, float(extra), float(value))
    return dict(depth=round(depth, 3), top_up=top_up, top_dn=top_dn, mode=used, inv_up=inv[0], inv_dn=inv[1])


def top_report(inp, road, c, nodes):
    """Posisi bibir dinding saat ini vs jalan/rim: -> dict(top_up, top_dn, above_up, above_dn, mode)"""
    inv = _inverts(inp, c, nodes)
    if inv is None: return None
    ru, rd_, used = ground_at_ends(inp, road, c, nodes, "road")
    h = c.depth
    return dict(top_up=inv[0] + h, top_dn=inv[1] + h, above_up=inv[0] + h - ru, above_dn=inv[1] + h - rd_, mode=used)


def top_options(inp, road, c, nodes, extra=0.15, flat_ref=None):
    """Elevasi top saluran untuk DUA kasus jalan:
      flat   = jalan rata: satu elevasi top untuk seluruh saluran (ref + lebihan); tinggi dinding hulu/hilir berbeda karena dasar saluran miring.
      sloped = jalan miring: top mengikuti profil jalan di ujung hulu & hilir (ref_up/ref_dn + lebihan).
    flat_ref None -> elevasi jalan tertinggi di kedua ujung (agar top tidak di bawah jalan).  Tinggi penampang (konstan di SWMM) = yang terbesar di kedua ujung."""
    inv = _inverts(inp, c, nodes)
    if inv is None: return None
    ru, rd_, used = ground_at_ends(inp, road, c, nodes, "road")
    ref = max(ru, rd_) if flat_ref is None else float(flat_ref)
    ft = ref + extra; su, sd = ru + extra, rd_ + extra
    return dict(name=c.name, mode=used, inv_up=inv[0], inv_dn=inv[1], ref_up=ru, ref_dn=rd_, cur_h=c.depth, cur_top_up=inv[0] + c.depth, cur_top_dn=inv[1] + c.depth,
                flat_ref=ref, flat_top=ft, flat_h_up=ft - inv[0], flat_h_dn=ft - inv[1], flat_h=max(ft - inv[0], ft - inv[1]),
                sloped_top_up=su, sloped_top_dn=sd, sloped_h_up=su - inv[0], sloped_h_dn=sd - inv[1], sloped_h=max(su - inv[0], sd - inv[1]))


def top_table(inp, road, extra=0.15, flat_ref=None) -> list[dict]:
    nodes = inp.nodes(); out = []
    for c in inp.conduits().values():
        r = top_options(inp, road, c, nodes, extra, flat_ref)
        if r: out.append(r)
    return out


TOP_COLS = ["name", "mode", "inv_up", "inv_dn", "ref_up", "ref_dn", "cur_h", "cur_top_up", "cur_top_dn", "flat_top", "flat_h_up", "flat_h_dn", "flat_h",
            "sloped_top_up", "sloped_top_dn", "sloped_h_up", "sloped_h_dn", "sloped_h"]


def top_to_csv(rows, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(TOP_COLS)
        for r in rows: w.writerow([f"{r[k]:.3f}" if isinstance(r[k], float) else r[k] for k in TOP_COLS])


def link_quantities(inp, road, params: QParams | None = None) -> list[dict]:
    P = params or QParams(); nodes = inp.nodes(); out = []
    for name, c in inp.conduits().items():
        inv = _inverts(inp, c, nodes)
        if inv is None: continue
        gu, gd, used = ground_at_ends(inp, road, c, nodes, "road")
        L = max(c.length, 0.0); n = max(P.slices, 1); h = c.depth; b = c.width; sh = c.shape.upper()
        m = (c.side_slopes[0] or 1.0) if sh == "TRAPEZOIDAL" else 0.0
        conc = exc = env = form = lean_v = 0.0; dl = L / n
        for i in range(n):
            t = (i + 0.5) / n; z = inv[0] + (inv[1] - inv[0]) * t; g = gu + (gd - gu) * t; T = z + h
            lean = P.lean
            if sh == "CIRCULAR":
                r = h / 2; ro = r + P.wall; area_c = math.pi * (ro ** 2 - r ** 2); B = 2 * ro; W = B + 2 * P.work
                e = max(g - (z - P.wall - lean), 0.0)
                frac = min(1.0, max(0.0, (g - (z - P.wall)) / B)); env_a = math.pi * ro ** 2 * frac + B * lean; form_a = 2 * math.pi * ro + 2 * math.pi * r
            elif sh == "RECT_CLOSED":
                B = b + 2 * P.wall; area_c = B * P.base + 2 * P.wall * h + B * P.top; W = B + 2 * P.work
                e = max(g - (z - P.base - lean), 0.0); env_a = B * max(min(g, T + P.top) - (z - P.base - lean), 0.0); form_a = 2 * h + 2 * (h + P.base + P.top) + b + B
            elif sh == "TRAPEZOIDAL":
                sl = math.sqrt(1 + m * m); area_c = b * P.base + 2 * P.wall * h * sl; Wtop = b + 2 * m * h + 2 * P.wall * sl; B = Wtop; W = Wtop + 2 * P.work
                e = max(g - (z - P.base - lean), 0.0); env_a = (b + m * h) * (min(max(g - z, 0.0), h) if g < T else h) + Wtop * lean + b * P.base; form_a = 2 * h * sl * 2
            else:     # RECT_OPEN (U-ditch) dan lain-lain diperlakukan sebagai U
                B = b + 2 * P.wall; area_c = B * P.base + 2 * P.wall * h; W = B + 2 * P.work
                e = max(g - (z - P.base - lean), 0.0); env_a = B * max(min(g, T) - (z - P.base - lean), 0.0); form_a = 2 * h + 2 * (h + P.base)
            conc += area_c * dl; exc += W * e * dl; env += env_a * dl; lean_v += (B * lean) * dl if lean > 0 else 0.0; form += form_a * dl
        back = max(exc - env, 0.0)
        out.append(dict(name=name, shape=sh, length=L, width=b, height=h, wall_top_up=inv[0] + h, wall_top_dn=inv[1] + h, ground_up=gu, ground_dn=gd, ground_ref=used,
                        concrete=conc, lean=lean_v, excavation=exc, backfill=back, formwork=form))
    return out


def totals(rows):
    keys = ("length", "concrete", "lean", "excavation", "backfill", "formwork")
    return {k: sum(r[k] for r in rows) for k in keys}


def to_csv(rows, path):
    import csv
    cols = ["name", "shape", "length", "width", "height", "wall_top_up", "wall_top_dn", "ground_up", "ground_dn", "ground_ref", "concrete", "lean", "excavation", "backfill", "formwork"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in rows: w.writerow([f"{r[k]:.3f}" if isinstance(r[k], float) else r[k] for k in cols])
        t = totals(rows); w.writerow(["TOTAL", "", f"{t['length']:.3f}", "", "", "", "", "", "", "", f"{t['concrete']:.3f}", f"{t['lean']:.3f}", f"{t['excavation']:.3f}", f"{t['backfill']:.3f}", f"{t['formwork']:.3f}"])
