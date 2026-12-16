"""Profil saluran (potongan melintang + sambungan + tulangan) dan volume / berat / bekisting.

Dua cara bangun, bisa beda per saluran (disimpan di road.sections, sidecar .road.json):
  precast : unit U / box katalog (U80..U300) sepanjang `unit_len`, sambungan antar unit + ke bak; tambahan tinggi di atas unit = cor di tempat (extension)
  cast    : cor konvensional seluruh saluran (beton + bekisting + tulangan di tempat), opsional lantai kerja

PENTING: tebal default, jarak / diameter tulangan, panjang unit dan celah sambungan adalah ASUMSI AWAL untuk takeoff, bukan hasil desain struktur.
Ganti dengan data pabrikan precast / hitungan struktur proyek."""
from __future__ import annotations
import math, csv
from dataclasses import dataclass, asdict, fields

KINDS = ("precast", "cast")
JOINTS = ("tongue & groove + sealant", "butt joint + grout", "bell & spigot + gasket", "rebate (half-lap) + grout")
_T_DEFAULT = ((1.0, 0.10), (1.5, 0.12), (2.0, 0.15), (2.5, 0.18), (3.0, 0.20))      # (lebar <=, tebal dinding) asumsi


@dataclass
class Section:
    kind: str = "precast"
    t_wall: float = 0.15          # tebal dinding di DASAR (m)
    t_top: float = 0.0            # tebal dinding di ATAS (m), 0 = sama dengan dasar (dinding lurus); precast U katalog biasanya tirus ~0.08 -> 0.14
    t_base: float = 0.15          # tebal pelat dasar (m)
    haunch: float = 0.0           # siku (fillet) dalam sudut bawah, sisi segitiga (m)
    t_ext: float = 0.10           # tebal dinding peninggian cor di tempat di atas unit precast (m)
    bedding: float = 0.10         # tebal pasir urug di bawah unit (m); volumenya dihitung terpisah dari beton
    unit_len: float = 1.0         # panjang tiap unit precast (m)
    joint: str = JOINTS[0]
    joint_gap: float = 0.01       # celah / tebal sambungan (m)
    bar_main: float = 13.0        # diameter tulangan utama U (mm), melintang tiap sp_main
    sp_main: float = 0.15
    bar_dist: float = 10.0        # diameter tulangan bagi / memanjang (mm)
    sp_dist: float = 0.20
    layers: int = 2               # lapis tulangan (1 = tengah, 2 = dalam + luar)
    cover: float = 0.04           # selimut beton (m)
    lean: float = 0.05            # tebal lantai kerja (m), 0 = tanpa
    top_up: float | None = None   # elevasi top hulu (m), None = otomatis (tanah + lebihan)
    top_dn: float | None = None


def default(kind: str, width: float) -> Section:
    t = next((tt for w, tt in _T_DEFAULT if width <= w + 1e-9), 0.20)
    if kind == "cast": t = max(t, 0.20 if width > 1.5 else 0.15)
    if kind == "precast": return Section(kind=kind, t_wall=max(t, 0.14), t_top=0.08, t_base=max(t, 0.13), haunch=0.10 if width <= 1.5 else 0.15, bar_main=13.0 if width <= 1.5 else 16.0, bar_dist=10.0 if width <= 1.5 else 12.0)
    return Section(kind=kind, t_wall=t, t_base=t, lean=0.05 if kind == "cast" else 0.0, bar_main=13.0 if width <= 1.5 else 16.0, sp_main=0.15, bar_dist=10.0 if width <= 1.5 else 12.0)


def get(road, name, width: float) -> Section:
    d = (road.sections.get(name) if road is not None else None) or {}
    base = default(d.get("kind", "precast"), width); ok = {f.name for f in fields(Section)}
    for k, v in d.items():
        if k in ok: setattr(base, k, v)
    return base


def put(road, name, sec: Section):
    road.sections[name] = asdict(sec)


def _w(d_mm): return 0.00617 * d_mm * d_mm          # kg/m


def rebar_per_m(B, H, s: Section):
    """kg per meter saluran (satu lajur): tulangan U melintang + tulangan bagi memanjang, +10% lewatan / limbah."""
    c = s.cover; ctr = lambda x: max(x, 0.0)
    lb = ctr(B + s.t_wall - 2 * c) + 2 * ctr(H + s.t_base - 2 * c)
    main = s.layers * (lb / s.sp_main) * _w(s.bar_main)
    dev = ctr(B + s.t_wall) + 2 * (H + s.t_base)
    dist = s.layers * math.ceil(dev / s.sp_dist) * _w(s.bar_dist)
    return 1.10 * (main + dist)


def channel_quantities(inp, road, name, extra=0.15, ov=None, sec=None) -> dict:
    """ov = {length,width,depth} dan sec = Section untuk pratinjau tanpa mengubah model."""
    from . import precast as PC
    from .design import link_barrels
    from .edit import link_tops
    c = inp.conduits()[name]; nodes = inp.nodes(); nb = link_barrels(inp).get(name, 1); ov = ov or {}; B = ov.get('width', c.width); L = ov.get('length', c.length); cd = ov.get('depth', c.depth)
    s = sec or get(road, name, B)
    try: H_req = PC.required_height(inp, road, c, nodes, extra)[0]
    except Exception: H_req = cd
    bu, bd, _, _ = link_tops(inp, name)
    hu = (s.top_up - bu) if s.top_up is not None else None; hd = (s.top_dn - bd) if s.top_dn is not None else None
    if hu is not None or hd is not None:
        Hi = ((hu if hu is not None else hd) + (hd if hd is not None else hu)) / 2          # tinggi dinding rata-rata (dasar miring, top bebas)
    else: Hi = max(cd, H_req)
    Hi = max(Hi, 0.1)
    m = PC.match(B); Hp = m[2] if m else cd
    if s.kind == "precast":
        Hu = min(Hi, Hp); ext = max(0.0, Hi - Hu)
    else: Hu, ext = Hi, 0.0
    tb = s.t_base; tt = s.t_top if s.t_top > 0 else s.t_wall; t = (s.t_wall + tt) / 2       # tebal dinding rata-rata (tirus)
    A = lambda h: (B + 2 * s.t_wall) * tb + 2 * t * h + s.haunch ** 2
    L_all = L * nb; v_main = A(Hu) * L_all; v_ext = 2 * s.t_ext * ext * L_all
    r = dict(channel=name, kind=s.kind, width=B, barrels=nb, length=L, wall_height=Hi, precast_height=Hu if s.kind == "precast" else 0.0, extension_height=ext,
             t_wall=s.t_wall, t_top=tt, t_base=tb, bedding_m3=(B + 2 * s.t_wall + 0.2) * s.bedding * L_all if s.bedding > 0 else 0.0, concrete_m3=v_main + v_ext, concrete_precast_m3=v_main if s.kind == "precast" else 0.0,
             concrete_cast_m3=(v_main if s.kind == "cast" else 0.0) + v_ext, units=0, joints=0, joint_length_m=0.0, grout_m3=0.0, unit_weight_t=0.0,
             lean_m3=0.0, formwork_m2=0.0, rebar_site_kg=0.0, rebar_precast_kg=0.0, note="")
    if s.kind == "precast":
        n = max(1, math.ceil(L / s.unit_len - 1e-9)); r["units"] = n * nb
        r["joints"] = (n - 1 + 2) * nb          # antar unit + satu di tiap ujung (sambungan ke bak / saluran lain)
        r["joint_length_m"] = r["joints"] * (B + 2 * Hu); r["grout_m3"] = r["joints"] * s.joint_gap * A(Hu)
        r["unit_weight_t"] = A(Hu) * s.unit_len * 2.4
        r["rebar_precast_kg"] = rebar_per_m(B, Hu, s) * L_all
        if ext > 1e-6:
            r["rebar_site_kg"] = (2 * s.layers * (1 / s.sp_main) * (ext + 0.4) * _w(s.bar_main) + 2 * s.layers * math.ceil(ext / s.sp_dist) * _w(s.bar_dist)) * 1.10 * L_all
            r["formwork_m2"] = 4 * ext * L_all
    else:
        r["formwork_m2"] = (2 * Hu + 2 * (Hu + tb)) * L_all
        r["lean_m3"] = (B + 2 * t + 0.2) * s.lean * L_all if s.lean > 0 else 0.0
        r["rebar_site_kg"] = rebar_per_m(B, Hu, s) * L_all
    if hu is not None and hd is not None and abs(hu - hd) > 0.05: r["note"] = f"wall height {hu:.2f} (up) / {hd:.2f} (down): average used"
    return r


def chamber_quantities(inp, road, ratio_kg_m3=100.0, t=0.20):
    """Bak (junction): kotak persegi berongga, dinding + dasar t; bukaan pipa / saluran tidak dikurangkan. Tulangan = rasio asumsi kg/m3."""
    from .design import link_barrels
    nodes, cond = inp.nodes(), inp.conduits(); bar = link_barrels(inp); out = []
    from .reservoir import virtual_links
    virt = virtual_links(inp); maxw = {}
    for l, c in cond.items():
        if l in virt: continue
        w = bar.get(l, 1) * (c.width + 2 * 0.15)
        for e in (c.from_node, c.to_node): maxw[e] = max(maxw.get(e, 0.0), w)
    for n, v in nodes.items():
        if v.kind != "JUNCTION": continue
        w = max(maxw.get(n, 0.0) + 2 * t, 1.0); h = max(v.max_depth, 0.3); vol = w * w * (h + t) - (w - 2 * t) ** 2 * h
        out.append(dict(node=n, outer_w=w, depth=h, concrete_m3=vol, formwork_m2=4 * (w * (h + t)) + 4 * ((w - 2 * t) * h), rebar_kg=vol * ratio_kg_m3))
    return out


def table(inp, road, extra=0.15):
    from .reservoir import virtual_links
    virt = virtual_links(inp)
    return [channel_quantities(inp, road, n, extra) for n in inp.conduits() if n not in virt]


COLS = ["channel", "kind", "width", "barrels", "length", "wall_height", "precast_height", "extension_height", "t_wall", "t_top", "t_base", "bedding_m3", "units", "joints", "joint_length_m", "grout_m3",
        "unit_weight_t", "concrete_m3", "concrete_precast_m3", "concrete_cast_m3", "lean_m3", "formwork_m2", "rebar_site_kg", "rebar_precast_kg", "note"]


def totals(rows):
    keys = ("concrete_m3", "concrete_precast_m3", "concrete_cast_m3", "lean_m3", "formwork_m2", "rebar_site_kg", "rebar_precast_kg", "units", "joints", "joint_length_m", "grout_m3", "bedding_m3")
    return {k: sum(r[k] for r in rows) for k in keys}


def to_csv(rows, path, chambers=None):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(COLS)
        for r in rows: w.writerow([round(r[k], 3) if isinstance(r[k], float) else r[k] for k in COLS])
        T = totals(rows); w.writerow(["TOTAL"] + [""] * (COLS.index("units") - 2) + [round(T["bedding_m3"], 2), round(T["units"]), round(T["joints"]), round(T["joint_length_m"], 1), round(T["grout_m3"], 3), "", round(T["concrete_m3"], 2),
                                                                                 round(T["concrete_precast_m3"], 2), round(T["concrete_cast_m3"], 2), round(T["lean_m3"], 2), round(T["formwork_m2"], 1), round(T["rebar_site_kg"]), round(T["rebar_precast_kg"]), ""])
        if chambers:
            w.writerow([]); w.writerow(["CHAMBERS (assumed rebar ratio)", "node", "outer_w_m", "depth_m", "concrete_m3", "formwork_m2", "rebar_kg"])
            for c in chambers: w.writerow(["", c["node"], round(c["outer_w"], 2), round(c["depth"], 2), round(c["concrete_m3"], 3), round(c["formwork_m2"], 2), round(c["rebar_kg"], 1)])
