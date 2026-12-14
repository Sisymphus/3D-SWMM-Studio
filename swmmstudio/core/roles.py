"""Peran node & buangan catchment tanpa saluran bantu.

Konsep:
  * Buangan catchment  -> junction khusus `CO_<catchment>` (Catchment Outlet) yang DISISIPKAN pada saluran
    terdekat (saluran dipecah jadi dua). Subcatchment langsung membuang ke junction itu -- tidak ada
    saluran/pipa penghubung tambahan. Fungsinya menampung seluruh debit catchment tsb.
  * Catchment yang berada di dalam reservoir / membuang langsung ke reservoir -> outlet = node reservoir (tanpa junction).
  * Peran node disimpan di [TAGS] (`Node <nama> ROLE_xxx`) supaya ikut tersimpan di .inp dan terbaca EPA SWMM.

Peran:
  CATCH_OUT   junction buangan catchment (CO_*)
  RES_IN      titik masuk ke reservoir (junction hulu saluran inlet / titik catchment membuang ke reservoir)
  RES         reservoir (STORAGE)
  RES_OUT     titik keluar reservoir (RO_*)
  OUTFALL     outlet biasa (outfall ke badan air / laut)
  NODE        junction biasa
"""
from __future__ import annotations
import math
from . import edit as E
from .inp import InpModel

PREFIX = {"CATCH_OUT": "CO_", "RES_OUT": "RO_", "RES_IN": "RI_"}
LABEL = {"CATCH_OUT": "Catchment outlet (collector junction)", "RES_IN": "Outlet to reservoir (inflow point)",
         "RES": "Reservoir", "RES_OUT": "Reservoir release point", "OUTFALL": "Ordinary outlet (outfall)",
         "NODE": "Junction"}
TAG_PREFIX = "ROLE_"


# ------------------------------------------------------------------ baca/tulis peran
def _tags(inp: InpModel) -> dict:
    d = {}
    for r in inp.rows("TAGS"):
        if len(r) >= 3 and r[0].upper() == "NODE":
            d[r[1]] = r[2]
    return d


def set_role(inp: InpModel, name: str, role: str | None) -> None:
    E._remove(inp, "TAGS", lambda r: len(r) >= 3 and r[0].upper() == "NODE" and r[1] == name and r[2].startswith(TAG_PREFIX))
    if role and role not in ("NODE",):
        E._append(inp, "TAGS", ["Node", name, TAG_PREFIX + role])


def node_role(inp: InpModel, name: str) -> str:
    """Peran node: dari tag bila ada, kalau tidak dari awalan nama & tipe node."""
    t = _tags(inp).get(name)
    if t and t.startswith(TAG_PREFIX):
        return t[len(TAG_PREFIX):]
    kind = E.node_kind(inp, name)
    if kind == "STORAGE": return "RES"
    if name.startswith("CO_"): return "CATCH_OUT"
    if name.startswith("RO_"): return "RES_OUT"
    if name.startswith("RI_"): return "RES_IN"
    if kind == "OUTFALL": return "OUTFALL"
    return "NODE"


def all_roles(inp: InpModel) -> dict:
    tags = _tags(inp)
    out = {}
    for n, nd in inp.nodes().items():
        t = tags.get(n)
        out[n] = t[len(TAG_PREFIX):] if t and t.startswith(TAG_PREFIX) else node_role(inp, n)
    return out


# ------------------------------------------------------------------ geometri saluran
def _verts(inp: InpModel, link: str, a, b) -> list:
    vs = [(float(r[1]), float(r[2])) for r in inp.rows("VERTICES") if r[0] == link]
    return [(a.x, a.y)] + vs + [(b.x, b.y)]


def _proj(p, a, b):
    ax, ay = a; bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    q = (ax + t * dx, ay + t * dy)
    return t, math.hypot(p[0] - q[0], p[1] - q[1]), q


def nearest_on_channel(inp: InpModel, pt, exclude_kinds=("STORAGE",)):
    """Titik terdekat pada saluran mana pun. -> (link, jarak, titik, arc_dari_awal, panjang_total_polyline)."""
    nodes = inp.nodes(); best = None
    for c in inp.conduits().values():
        a, b = nodes.get(c.from_node), nodes.get(c.to_node)
        if a is None or b is None: continue
        v = _verts(inp, c.name, a, b); acc = 0.0
        total = sum(math.hypot(v[i + 1][0] - v[i][0], v[i + 1][1] - v[i][1]) for i in range(len(v) - 1))
        for i in range(len(v) - 1):
            seg = math.hypot(v[i + 1][0] - v[i][0], v[i + 1][1] - v[i][1])
            t, d, q = _proj(pt, v[i], v[i + 1])
            if best is None or d < best[1]:
                best = (c.name, d, q, acc + t * seg, total, i)
            acc += seg
    return best


def split_conduit(inp: InpModel, link: str, pt, node_name: str, max_depth=None) -> str:
    """Pecah saluran `link` di titik `pt` (di atas polyline-nya) dengan junction `node_name`. Invert diinterpolasi.
    Penampang/n/offset sama; dua saluran baru bernama <link> (hulu) dan <link>b (hilir)."""
    nodes = inp.nodes(); c = inp.conduits()[link]
    a, b = nodes[c.from_node], nodes[c.to_node]
    v = _verts(inp, link, a, b)
    best = None; acc = 0.0
    for i in range(len(v) - 1):
        seg = math.hypot(v[i + 1][0] - v[i][0], v[i + 1][1] - v[i][1])
        t, d, q = _proj(pt, v[i], v[i + 1])
        if best is None or d < best[0]: best = (d, q, acc + t * seg, i)
        acc += seg
    d, q, arc, i = best; total = acc or 1e-9
    f = min(max(arc / total, 0.05), 0.95)
    inv_a = a.invert + c.in_offset; inv_b = b.invert + c.out_offset
    inv = inv_a + f * (inv_b - inv_a)
    md = max_depth if max_depth is not None else max(c.depth, 0.5) + 0.3
    if node_name in E.all_names(inp): raise E.EditError(f"name {node_name} already exists")
    E._append(inp, "JUNCTIONS", [node_name, f"{inv:.3f}", f"{md:.3f}", 0, 0, 0])
    E._append(inp, "COORDINATES", [node_name, f"{q[0]:.3f}", f"{q[1]:.3f}"])
    new = link + "b"
    while new in E.all_names(inp): new += "b"
    # baris asli
    row = next(r for r in inp.rows("CONDUITS") if r[0] == link) + ["0"] * 9
    xs = next((r for r in inp.rows("XSECTIONS") if r[0] == link), None)
    L1, L2 = total * f, total * (1 - f)
    def fn(r):
        if r[0] != link: return None
        r = r + ["0"] * (9 - len(r)); r[2] = node_name; r[3] = f"{L1:.3f}"; r[6] = "0"; return r
    inp.update_rows("CONDUITS", fn)
    E._append(inp, "CONDUITS", [new, node_name, c.to_node, f"{L2:.3f}", row[4], "0", row[6] if len(row) > 6 else "0", 0, 0])
    # offset hilir lama tetap di ujung hilir saluran baru; hulu-nya di junction -> offset 0
    if xs: E._append(inp, "XSECTIONS", [new] + xs[1:])
    # vertex dibagi dua
    vs = v[1:-1]
    first = [p for k, p in enumerate(v[:-1]) if 0 < k <= i]
    second = [p for k, p in enumerate(v[:-1]) if k > i]
    E._remove(inp, "VERTICES", lambda r: r[0] == link)
    for p in first: E._append(inp, "VERTICES", [link, f"{p[0]:.3f}", f"{p[1]:.3f}"])
    for p in second: E._append(inp, "VERTICES", [new, f"{p[0]:.3f}", f"{p[1]:.3f}"])
    return new


# ------------------------------------------------------------------ buangan catchment
def centroid(poly):
    a2 = cx = cy = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]; x1, y1 = poly[(i + 1) % len(poly)]
        w = x0 * y1 - x1 * y0; a2 += w; cx += (x0 + x1) * w; cy += (y0 + y1) * w
    if abs(a2) < 1e-9:
        return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
    return (cx / (3 * a2), cy / (3 * a2))


def catchment_polys(inp: InpModel) -> dict:
    d = {}
    for r in inp.rows("POLYGONS"):
        d.setdefault(r[0], []).append((float(r[1]), float(r[2])))
    return d


def _pip(p, poly):
    x, y = p; ins = False
    for i in range(len(poly)):
        x0, y0 = poly[i]; x1, y1 = poly[(i + 1) % len(poly)]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0: ins = not ins
    return ins


def make_catchment_outlet(inp: InpModel, catch: str, max_snap=None, min_end=1.0) -> dict:
    """Buat junction `CO_<catchment>` pada saluran terdekat dari centroid catchment, lalu arahkan outlet catchment ke sana.
    - Bila titik terdekat berada <= min_end m dari ujung saluran -> pakai node ujung itu (tanpa memecah) dan hanya diberi nama/peran.
    - Bila catchment sudah membuang ke reservoir (STORAGE) -> tidak dibuat junction; node itu diberi peran RES_IN.
    Mengembalikan dict(node, link, split, dist)."""
    row = next((r for r in inp.rows("SUBCATCHMENTS") if r[0] == catch), None)
    if row is None: raise E.EditError(f"catchment {catch} not found")
    cur = row[2]
    if E.node_kind(inp, cur) == "STORAGE":
        set_role(inp, cur, "RES"); return dict(node=cur, link=None, split=False, dist=0.0, to_reservoir=True)
    poly = catchment_polys(inp).get(catch)
    if not poly: raise E.EditError(f"catchment {catch} has no polygon")
    cen = centroid(poly)
    nodes = inp.nodes()
    # catchment berpusat di dalam reservoir (poligon reservoir tidak ada di .inp) -> pakai node storage terdekat bila < 1 m
    hit = nearest_on_channel(inp, cen)
    if hit is None: raise E.EditError("model has no channels")
    link, d, q, arc, total, _ = hit
    if max_snap is not None and d > max_snap: raise E.EditError(f"nearest channel is {d:.0f} m away (> {max_snap:g} m)")
    c = inp.conduits()[link]
    name = f"CO_{catch}"
    if name in E.all_names(inp): name = E.unique_name(inp, name + "_")
    to_end = None
    if arc <= min_end: to_end = c.from_node
    elif total - arc <= min_end: to_end = c.to_node
    if to_end is not None and E.node_kind(inp, to_end) == "JUNCTION":
        node = to_end; split = False
        if not node.startswith("CO_"): set_role(inp, node, "CATCH_OUT")
    else:
        split_conduit(inp, link, q, name)
        node = name; split = True
        set_role(inp, node, "CATCH_OUT")
    inp.update_rows("SUBCATCHMENTS", lambda r: (r.__setitem__(2, node) or r) if r[0] == catch else None)
    return dict(node=node, link=link, split=split, dist=d, to_reservoir=False)


def make_all_catchment_outlets(inp: InpModel, only_unnamed=True, **kw) -> list:
    """Jalankan make_catchment_outlet untuk semua catchment. Catchment yang sudah punya junction CO_* dilewati."""
    out = []
    for r in list(inp.rows("SUBCATCHMENTS")):
        if only_unnamed and (r[2].startswith("CO_") or node_role(inp, r[2]) in ("CATCH_OUT",)):
            continue
        try:
            out.append((r[0], make_catchment_outlet(inp, r[0], **kw)))
        except E.EditError as e:
            out.append((r[0], dict(error=str(e))))
    return out


def classify_nodes(inp: InpModel) -> None:
    """Tulis tag peran untuk semua node (outfall biasa, reservoir, titik masuk reservoir) berdasarkan topologi."""
    nodes = inp.nodes(); res = {n for n, v in nodes.items() if v.kind == "STORAGE"}
    into_res, from_res = set(), set()
    for c in inp.conduits().values():
        if c.to_node in res: into_res.add(c.from_node)
        if c.from_node in res: from_res.add(c.to_node)
    for sec in ("ORIFICES", "WEIRS", "OUTLETS", "PUMPS"):
        for r in inp.rows(sec):
            if r[2] in res: into_res.add(r[1])
            if r[1] in res: from_res.add(r[2])
    tags = _tags(inp)
    for n, v in nodes.items():
        if tags.get(n, "").startswith(TAG_PREFIX): continue
        if v.kind == "STORAGE": set_role(inp, n, "RES")
        elif v.kind == "OUTFALL": set_role(inp, n, "OUTFALL")
        elif n in into_res and v.kind == "JUNCTION": set_role(inp, n, "RES_IN")
        elif n in from_res and v.kind == "JUNCTION": set_role(inp, n, "RES_OUT")
        elif n.startswith("CO_"): set_role(inp, n, "CATCH_OUT")


# ================================================================== arah masuk catchment (satu atau banyak titik)
SPLIT_TAG = "SPLIT_"


def _sub_rows(inp, sec, name): return [r for r in inp.rows(sec) if r and r[0] == name]


def split_root(inp, catch: str) -> str:
    for r in inp.rows("TAGS"):
        if len(r) >= 3 and r[0].lower() == "subcatch" and r[1] == catch and r[2].startswith(SPLIT_TAG):
            return r[2][len(SPLIT_TAG):]
    return catch


def catch_group(inp, root: str) -> list:
    """[root] + semua anak hasil pembagian."""
    kids = [r[1] for r in inp.rows("TAGS") if len(r) >= 3 and r[0].lower() == "subcatch" and r[2] == SPLIT_TAG + root]
    return [root] + sorted(kids)


def catch_targets(inp, catch: str) -> list:
    """Daftar tujuan catchment (root dari `catch`): [(sub, outlet_node, fraksi_luas)]."""
    root = split_root(inp, catch); rows = {r[0]: r for r in inp.rows("SUBCATCHMENTS")}
    mem = [m for m in catch_group(inp, root) if m in rows]
    tot = sum(float(rows[m][3]) for m in mem) or 1.0
    return [(m, rows[m][2], float(rows[m][3]) / tot) for m in mem]


def catch_connections(inp) -> dict:
    """{root: (centroid, [(outlet_node, fraksi)])} -- untuk digambar di peta."""
    polys = catchment_polys(inp); out = {}
    for r in inp.rows("SUBCATCHMENTS"):
        root = split_root(inp, r[0])
        if root != r[0] or root not in polys: continue
        out[root] = (centroid(polys[root]), [(o, f) for _, o, f in catch_targets(inp, root)])
    return out


def point_at_station(inp, link: str, station: float):
    nodes = inp.nodes(); c = inp.conduits()[link]
    v = _verts(inp, link, nodes[c.from_node], nodes[c.to_node]); tot = sum(math.hypot(v[i + 1][0] - v[i][0], v[i + 1][1] - v[i][1]) for i in range(len(v) - 1))
    s = min(max(station, 0.0), tot); acc = 0.0
    for i in range(len(v) - 1):
        seg = math.hypot(v[i + 1][0] - v[i][0], v[i + 1][1] - v[i][1])
        if acc + seg >= s and seg > 0:
            t = (s - acc) / seg; return (v[i][0] + t * (v[i + 1][0] - v[i][0]), v[i][1] + t * (v[i + 1][1] - v[i][1])), tot
        acc += seg
    return v[-1], tot


def set_catch_targets(inp, catch: str, targets: list) -> list:
    """Arahkan seluruh debit catchment ke satu atau beberapa titik masuk.
    targets = [(spec, persen)], spec = "NamaNode"  atau  ("link", "C5", station_m) = titik di saluran (dibuat junction CO_*, saluran dipecah).
    Pembagian debit dilakukan dengan membagi luas + lebar aliran catchment sesuai persen -> tiap bagian jadi sub-catchment sendiri
    (<nama>, <nama>_B, <nama>_C, ...) dengan parameter lain identik. Mengembalikan daftar (sub, node, fraksi)."""
    if not targets: raise E.EditError("no target given")
    root = split_root(inp, catch); rows = {r[0]: r for r in inp.rows("SUBCATCHMENTS")}
    if root not in rows: raise E.EditError(f"catchment {root} not found")
    pct = [max(float(p), 0.0) for _, p in targets]; s = sum(pct)
    if s <= 0: raise E.EditError("percentages must be > 0")
    fr = [p / s for p in pct]
    mem = [m for m in catch_group(inp, root) if m in rows]
    A0 = sum(float(rows[m][3]) for m in mem); W0 = sum(float(rows[m][5]) for m in mem)
    base = list(rows[root]); sub_a = _sub_rows(inp, "SUBAREAS", root); inf = _sub_rows(inp, "INFILTRATION", root)
    poly = [r for r in inp.rows("POLYGONS") if r[0] == root]
    # titik di saluran -> buat junction (pecah dari hilir ke hulu supaya station tetap valid)
    resolved = [None] * len(targets); lk = {}
    for i, (spec, _) in enumerate(targets):
        if isinstance(spec, (tuple, list)) and spec and spec[0] == "link": lk.setdefault(spec[1], []).append((float(spec[2]), i))
        else:
            if E.node_kind(inp, spec) is None: raise E.EditError(f"node {spec} does not exist")
            resolved[i] = spec
    for link, lst in lk.items():
        if link not in inp.conduits(): raise E.EditError(f"channel {link} does not exist")
        for st, i in sorted(lst, reverse=True):
            pt, tot = point_at_station(inp, link, st)
            nm = f"CO_{root}" if f"CO_{root}" not in E.all_names(inp) else E.unique_name(inp, f"CO_{root}_")
            split_conduit(inp, link, pt, nm); set_role(inp, nm, "CATCH_OUT"); resolved[i] = nm
    # bersihkan anak lama
    for m in mem[1:]:
        for sec in ("SUBCATCHMENTS", "SUBAREAS", "INFILTRATION", "POLYGONS", "COVERAGES", "LOADINGS"):
            E._remove(inp, sec, lambda r, m=m: r and r[0] == m)
        E._remove(inp, "TAGS", lambda r, m=m: len(r) >= 3 and r[0].lower() == "subcatch" and r[1] == m)
    out = []
    for k, (node, f) in enumerate(zip(resolved, fr)):
        name = root if k == 0 else f"{root}_{chr(65 + k)}"
        area, width = A0 * f, W0 * f
        if k == 0:
            inp.update_rows("SUBCATCHMENTS", lambda r: (r.__setitem__(2, node) or r.__setitem__(3, f"{area:.4f}") or r.__setitem__(5, f"{width:.2f}") or r) if r[0] == root else None)
        else:
            nr = list(base); nr[0] = name; nr[2] = node; nr[3] = f"{area:.4f}"; nr[5] = f"{width:.2f}"
            E._append(inp, "SUBCATCHMENTS", nr)
            for r in sub_a: E._append(inp, "SUBAREAS", [name] + r[1:])
            for r in inf: E._append(inp, "INFILTRATION", [name] + r[1:])
            for r in poly: E._append(inp, "POLYGONS", [name] + r[1:])
            E._append(inp, "TAGS", ["Subcatch", name, SPLIT_TAG + root])
        out.append((name, node, f))
    return out
