"""Audit model SWMM (pra-simulasi + pasca-simulasi) - dirangkum dari masalah nyata proyek drainase kawasan industri.

Tiap temuan: kode, tingkat (tinggi/sedang/rendah), objek (node/link), lokasi (x,y), detail, saran.
Tidak membuat file CAD; murni pemeriksaan model.
"""
from __future__ import annotations
import math
from collections import defaultdict
from .inp import InpModel
from . import design

LEVEL_ORDER = {"tinggi": 0, "sedang": 1, "rendah": 2}


def _clear_width(c):
    if c.shape == "TRAPEZOIDAL": return c.width + sum(c.side_slopes) * c.depth
    if c.shape == "CIRCULAR": return c.depth
    return c.width


def audit(inp: InpModel, res=None, *, tide: float = 3.0, smin: float = 0.0005, inlet_max: float = 3.0, w_max: float = 8.0,
          ground: dict | None = None, h_min: float = 0.6, min_node_gap: float = 3.0) -> list[dict]:
    nodes, cond = inp.nodes(), inp.conduits(); out = []
    def add(kode, tingkat, objek, detail, saran, xy=None):
        if xy is None and objek in nodes: xy = (nodes[objek].x, nodes[objek].y)
        if xy is None and objek in cond:
            a, b = nodes.get(cond[objek].from_node), nodes.get(cond[objek].to_node)
            if a and b: xy = ((a.x + b.x) / 2, (a.y + b.y) / 2)
        out.append(dict(kode=kode, tingkat=tingkat, objek=objek, x=round(xy[0], 2) if xy else None, y=round(xy[1], 2) if xy else None, detail=detail, saran=saran))
    outl, inn = defaultdict(list), defaultdict(list)
    for l, c in cond.items(): outl[c.from_node].append(l); inn[c.to_node].append(l)
    orif = [(r[0], r[1], r[2]) for r in inp.rows("ORIFICES")] + [(r[0], r[1], r[2]) for r in inp.rows("WEIRS")] + [(r[0], r[1], r[2]) for r in inp.rows("PUMPS")]
    for o_, a, b in orif: outl[a].append(o_); inn[b].append(o_)
    spoly = {}
    pl = defaultdict(list)
    for r in inp.rows("POLYGONS"): pl[r[0]].append((float(r[1]), float(r[2])))
    for r in inp.rows("SUBCATCHMENTS"):
        if r[2] in nodes and nodes[r[2]].kind == "STORAGE" and len(pl.get(r[0], [])) >= 3: spoly[r[2]] = pl[r[0]]
    slopes = design.link_slopes(inp)
    # --- topologi
    for k, n in nodes.items():
        if not outl[k] and not inn[k]: add("ORPHAN_NODE", "sedang", k, "node has no links", "delete the node or connect it")
        elif n.kind == "JUNCTION" and not outl[k]: add("DEAD_END", "tinggi", k, "junction with no outgoing link (water is trapped)", "connect downstream, make it an outfall, or add an outlet")
        if n.kind == "STORAGE" and not outl[k]: add("RESERVOIR_NO_OUTLET", "tinggi", k, "reservoir without outlet", "add an orifice/weir/pump to the downstream channel")
        if n.kind == "OUTFALL" and n.invert <= tide + 0.05: add("OUTFALL_BELOW_TIDE", "sedang", k, f"invert {n.invert:+.2f} <= high-tide level {tide:+.2f}: backflow/backwater", "raise the invert, install a tide gate, or model the tide as a boundary condition")
    # --- node berdempetan
    ks = [k for k in nodes if nodes[k].kind != "STORAGE" and not k.startswith("RO_")]
    pts = sorted((nodes[k].x, k) for k in ks)
    for i, (x, k) in enumerate(pts):
        for x2, k2 in pts[i + 1:]:
            if x2 - x > min_node_gap: break
            d = math.hypot(nodes[k].x - nodes[k2].x, nodes[k].y - nodes[k2].y)
            if d < min_node_gap: add("NODES_TOO_CLOSE", "sedang", k, f"{k} & {k2} are {d:.1f} m apart", "merge into one chamber/node")
    # --- link
    stor_links = set()
    for l, c in cond.items():
        a, b = nodes.get(c.from_node), nodes.get(c.to_node)
        if not a or not b: add("BROKEN_LINK", "tinggi", l, "end node missing", "fix the node reference"); continue
        B = _clear_width(c); touches = a.kind == "STORAGE" or b.kind == "STORAGE"
        if touches: stor_links.add(l)
        s = slopes.get(l, 0)
        if s <= 0 and not touches: add("ZERO_OR_REVERSE_SLOPE", "tinggi", l, f"slope {s * 100:.3f}%", "raise the upstream invert / lower the downstream one")
        elif s < smin and not touches: add("FLAT_SLOPE", "sedang", l, f"slope {s * 100:.3f}% < {smin * 100:.2f}%", "raise the upstream invert, or accept and check for sedimentation")
        if B > w_max: add("EXTREME_WIDTH", "tinggi" if B > 12 else "sedang", l, f"clear width {B:.1f} m (> {w_max:g} m)", "deepen the channel, split into 2 barrels/box culverts, or add upstream retention")
        if touches and B > inlet_max: add("OVERSIZED_RESERVOIR_INLET", "tinggi", l, f"reservoir connection is {B:.1f} m wide (> {inlet_max:g} m)", "set a fixed inlet size (do not use the channel sizing result)")
        ch = math.hypot(a.x - b.x, a.y - b.y)
        if not touches and not c.name.startswith("C_") and ch > 1 and (c.length / ch > 1.6 or c.length / ch < 0.6) and not (a.kind == "STORAGE"):
            add("LENGTH_MISMATCH", "rendah", l, f"model length {c.length:.0f} m vs node distance {ch:.0f} m", "check node coordinates or use the centerline length")
        if not touches and B > 0 and c.length < 2.5 * B and B > 4: add("SHORT_WIDE_CHANNEL", "sedang", l, f"length {c.length:.1f} m for width {B:.1f} m (slab-shaped, not a channel)", "merge with the neighbouring channel or make it one large chamber")
        if c.out_offset > 1.0: add("LARGE_DROP", "sedang", l, f"drop of {c.out_offset:.2f} m at the downstream end", "use a stepped channel / multi-stage drop chamber")
        # lompatan lebar ke hilir
        for l2 in outl[c.to_node]:
            if l2 in cond:
                B2 = _clear_width(cond[l2])
                if B2 < B * 0.7 - 1e-6 and not touches: add("WIDTH_NARROWS_DOWNSTREAM", "sedang", l2, f"{l} {B:.1f} m -> {l2} {B2:.1f} m", "downstream width should be at least the upstream width (unless there is a branch)")
    # --- elevasi tanah
    for k, z in (ground or {}).items():
        n = nodes.get(k)
        if not n or z is None: continue
        if n.invert > z: add("INVERT_ABOVE_GROUND", "tinggi", k, f"invert {n.invert:+.2f} > ground {z:+.2f}", "check the reference elevation / invert")
        elif z - n.invert < h_min: add("SHALLOW_EXCAVATION", "sedang", k, f"excavation depth {z - n.invert:.2f} m < {h_min:g} m", "raise the ground (fill) or widen the channel")
    # --- node di dalam poligon reservoir (menimpa area reservoir)
    try:
        from shapely.geometry import Polygon, Point
        for st, P in spoly.items():
            poly = Polygon(P)
            for k, n in nodes.items():
                if n.kind == "JUNCTION" and poly.contains(Point(n.x, n.y)): add("NODE_INSIDE_RESERVOIR", "sedang", k, f"{poly.exterior.distance(Point(n.x, n.y)):.1f} m inside polygon {st}", "move the node/channel or the reservoir wall")
    except Exception: pass
    # --- pasca simulasi
    if res is not None:
        c = design.check_model(inp, res)
        for x in c["banjir"]: add("FLOODING", "tinggi", x["node"], f"max overflow {x['q_banjir_max_cms']:.2f} m3/s", "enlarge the downstream channel, raise the invert, or add retention/pumps")
        for x in c["kapasitas_kurang"]: add("UNDER_CAPACITY", "tinggi", x["link"], f"Q/Qpenuh {x['q_per_qpenuh']:.2f}", "enlarge the section")
        for x in c["kecepatan_tinggi"]: add("HIGH_VELOCITY", "rendah", x["link"], f"V {x['v']:.1f} m/s", "add an energy dissipator/drop or flatten the grade")
        for x in c["kecepatan_rendah"]: add("LOW_VELOCITY", "rendah", x["link"], f"V {x['v']:.2f} m/s (< 0.6 m/s)", "steepen the slope / add inspection chambers and clean regularly")
    out.sort(key=lambda r: (LEVEL_ORDER[r["tingkat"]], r["kode"], str(r["objek"])))
    return out


def summary(items) -> dict:
    from collections import Counter
    c = Counter((r["tingkat"], r["kode"]) for r in items)
    return {f"{t}/{k}": n for (t, k), n in sorted(c.items(), key=lambda kv: (LEVEL_ORDER[kv[0][0]], kv[0][1]))}
