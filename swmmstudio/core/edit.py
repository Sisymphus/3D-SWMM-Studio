"""Editing model SWMM tanpa CAD: tambah/hapus/geser node & saluran, ubah properti, catchment, model baru.

Semua fungsi mengubah `InpModel` di tempat (Qt-free, bisa dites). Undo = `snapshot()` / `restore()`.
"""
from __future__ import annotations
import copy
import math
from .inp import InpModel

NODE_SECTIONS = ("JUNCTIONS", "OUTFALLS", "STORAGE")
LINK_SECTIONS = ("CONDUITS", "ORIFICES", "WEIRS", "PUMPS", "OUTLETS")
SHAPES = ("RECT_OPEN", "RECT_CLOSED", "TRAPEZOIDAL", "CIRCULAR")


class EditError(ValueError):
    pass


# ------------------------------------------------------------------ undo
def snapshot(inp: InpModel):
    return (copy.deepcopy(inp.sections), list(inp.preamble))


def restore(inp: InpModel, snap) -> None:
    inp.sections = copy.deepcopy(snap[0]); inp.preamble = list(snap[1])


# ------------------------------------------------------------------ helper section
def _append(inp: InpModel, section: str, line) -> None:
    line = line if isinstance(line, str) else " ".join(str(c) for c in line)
    inp.sections.setdefault(section.upper(), []).append(line)


def _remove(inp: InpModel, section: str, pred) -> int:
    """Hapus baris data yang tokennya memenuhi pred(tokens); komentar & baris lain dipertahankan."""
    sec = section.upper()
    if sec not in inp.sections: return 0
    keep, n = [], 0
    for ln in inp.sections[sec]:
        body = ln.split(";")[0].strip()
        if body and pred(body.split()):
            n += 1; continue
        keep.append(ln)
    inp.sections[sec] = keep
    return n


def all_names(inp: InpModel) -> set[str]:
    s = set()
    for sec in NODE_SECTIONS + LINK_SECTIONS + ("SUBCATCHMENTS",):
        s |= {r[0] for r in inp.rows(sec)}
    return s


def unique_name(inp: InpModel, prefix: str) -> str:
    used = all_names(inp); i = 1
    while f"{prefix}{i}" in used: i += 1
    return f"{prefix}{i}"


def node_kind(inp: InpModel, name: str) -> str | None:
    for sec, k in (("JUNCTIONS", "JUNCTION"), ("OUTFALLS", "OUTFALL"), ("STORAGE", "STORAGE")):
        if any(r[0] == name for r in inp.rows(sec)): return k
    return None


# ------------------------------------------------------------------ model baru
def new_model(title: str = "New model") -> InpModel:
    m = InpModel()
    m.set_rows("TITLE", [[title]])
    m.set_rows("OPTIONS", [
        ["FLOW_UNITS", "CMS"], ["INFILTRATION", "HORTON"], ["FLOW_ROUTING", "DYNWAVE"], ["LINK_OFFSETS", "DEPTH"],
        ["START_DATE", "01/01/2026"], ["START_TIME", "00:00:00"], ["END_DATE", "01/01/2026"], ["END_TIME", "03:00:00"],
        ["REPORT_START_DATE", "01/01/2026"], ["REPORT_START_TIME", "00:00:00"],
        ["SWEEP_START", "01/01"], ["SWEEP_END", "12/31"], ["WET_STEP", "00:01:00"], ["DRY_STEP", "00:05:00"],
        ["ROUTING_STEP", "0:00:05"], ["REPORT_STEP", "00:05:00"], ["ALLOW_PONDING", "YES"]])
    m.set_rows("RAINGAGES", [["RG1", "INTENSITY", "0:10", "1.0", "TIMESERIES", "TS1"]])
    m.set_rows("TIMESERIES", [["TS1", "0:00", "0"], ["TS1", "3:00", "0"]])
    m.sections["REPORT"] = ["SUBCATCHMENTS ALL", "NODES ALL", "LINKS ALL"]
    for s in ("JUNCTIONS", "OUTFALLS", "CONDUITS", "XSECTIONS", "COORDINATES"):
        m.sections[s] = []
    return m


# ------------------------------------------------------------------ tambah
def add_junction(inp, x, y, invert, max_depth=1.0, name=None) -> str:
    name = name or unique_name(inp, "J")
    if name in all_names(inp): raise EditError(f"name {name} already exists")
    _append(inp, "JUNCTIONS", [name, f"{invert:.3f}", f"{max_depth:.3f}", 0, 0, 0])
    _append(inp, "COORDINATES", [name, f"{x:.3f}", f"{y:.3f}"])
    return name


def add_outfall(inp, x, y, invert, name=None) -> str:
    name = name or unique_name(inp, "OF")
    if name in all_names(inp): raise EditError(f"name {name} already exists")
    _append(inp, "OUTFALLS", [name, f"{invert:.3f}", "FREE", "NO"])
    _append(inp, "COORDINATES", [name, f"{x:.3f}", f"{y:.3f}"])
    return name


def add_storage(inp, x, y, invert, max_depth=2.0, area=500.0, name=None) -> str:
    name = name or unique_name(inp, "R")
    if name in all_names(inp): raise EditError(f"name {name} already exists")
    _append(inp, "STORAGE", [name, f"{invert:.3f}", f"{max_depth:.3f}", 0, "FUNCTIONAL", 0, 0, f"{area:.2f}", 0, 0])
    _append(inp, "COORDINATES", [name, f"{x:.3f}", f"{y:.3f}"])
    return name


def _xsection_row(name, shape, depth, width, talud=1.0):
    shape = shape.upper()
    if shape not in SHAPES: raise EditError(f"unknown shape {shape}")
    if shape == "CIRCULAR": return [name, shape, f"{depth:g}", 0, 0, 0, 1]
    if shape == "TRAPEZOIDAL": return [name, shape, f"{depth:g}", f"{width:g}", f"{talud:g}", f"{talud:g}", 1]
    return [name, shape, f"{depth:g}", f"{width:g}", 0, 0, 1]


def add_conduit(inp, frm, to, shape="RECT_OPEN", depth=0.8, width=0.8, n=0.015, length=None,
                in_offset=0.0, out_offset=0.0, name=None) -> str:
    nodes = inp.nodes()
    if frm not in nodes or to not in nodes: raise EditError("both end nodes must exist")
    if frm == to: raise EditError("a link cannot start and end at the same node")
    if any(c.from_node == frm and c.to_node == to or c.from_node == to and c.to_node == frm for c in inp.conduits().values()):
        raise EditError(f"{frm} and {to} are already connected")
    a, b = nodes[frm], nodes[to]
    if length is None: length = max(math.hypot(a.x - b.x, a.y - b.y), 0.1)
    name = name or unique_name(inp, "C")
    if name in all_names(inp): raise EditError(f"name {name} already exists")
    _append(inp, "CONDUITS", [name, frm, to, f"{length:.3f}", f"{n:g}", f"{in_offset:g}", f"{out_offset:g}", 0, 0])
    _append(inp, "XSECTIONS", _xsection_row(name, shape, depth, width))
    return name


def polygon_area_m2(pts) -> float:
    return abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) / 2


def add_subcatchment(inp, pts, outlet, imperv=70.0, slope=1.0, name=None) -> str:
    if len(pts) < 3: raise EditError("a catchment needs at least 3 points")
    if node_kind(inp, outlet) is None: raise EditError(f"outlet node {outlet} does not exist")
    gages = inp.rows("RAINGAGES")
    if not gages: raise EditError("model has no raingage")
    name = name or unique_name(inp, "S")
    area = polygon_area_m2(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    width = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    _append(inp, "SUBCATCHMENTS", [name, gages[0][0], outlet, f"{area / 10000:.4f}", f"{imperv:g}", f"{width:.2f}", f"{slope:g}", 0])
    _append(inp, "SUBAREAS", [name, 0.013, 0.15, 1.5, 5, 25, "OUTLET"])
    _append(inp, "INFILTRATION", [name, 50, 5, 4, 7, 0])
    for x, y in pts: _append(inp, "POLYGONS", [name, f"{x:.3f}", f"{y:.3f}"])
    return name


# ------------------------------------------------------------------ hapus
def delete_link(inp, name) -> None:
    n = sum(_remove(inp, s, lambda r: r[0] == name) for s in LINK_SECTIONS)
    if not n: raise EditError(f"link {name} not found")
    for s in ("XSECTIONS", "VERTICES", "LOSSES", "TAGS"):
        _remove(inp, s, lambda r: r[0] == name or (s == "TAGS" and len(r) > 1 and r[1] == name))


def delete_node(inp, name) -> dict:
    """Hapus node + semua link yang menyentuhnya. Mengembalikan {'links': [...], 'catchments': [...yang outletnya node ini]}."""
    if node_kind(inp, name) is None: raise EditError(f"node {name} not found")
    links = [c.name for c in inp.conduits().values() if name in (c.from_node, c.to_node)]
    for sec in ("ORIFICES", "WEIRS", "PUMPS", "OUTLETS"):
        links += [r[0] for r in inp.rows(sec) if name in r[1:3]]
    for l in links: delete_link(inp, l)
    for s in NODE_SECTIONS + ("COORDINATES", "INFLOWS", "DWF", "RDII"):
        _remove(inp, s, lambda r: r[0] == name)
    orphan = [r[0] for r in inp.rows("SUBCATCHMENTS") if r[2] == name]
    return {"links": links, "catchments": orphan}


def delete_subcatchment(inp, name) -> None:
    n = _remove(inp, "SUBCATCHMENTS", lambda r: r[0] == name)
    if not n: raise EditError(f"catchment {name} not found")
    for s in ("SUBAREAS", "INFILTRATION", "POLYGONS", "COVERAGES", "LOADINGS", "GROUNDWATER"):
        _remove(inp, s, lambda r: r[0] == name)


# ------------------------------------------------------------------ ubah
def _fix_lengths(inp, node: str) -> None:
    nodes = inp.nodes()
    verts = {r[0] for r in inp.rows("VERTICES")}
    def fn(r):
        if node in (r[1], r[2]) and r[0] not in verts and r[1] in nodes and r[2] in nodes:
            a, b = nodes[r[1]], nodes[r[2]]
            r[3] = f"{max(math.hypot(a.x - b.x, a.y - b.y), 0.1):.3f}"; return r
    inp.update_rows("CONDUITS", fn)


def move_node(inp, name, x, y, update_lengths=True) -> None:
    if not inp.update_rows("COORDINATES", lambda r: [r[0], f"{x:.3f}", f"{y:.3f}"] if r[0] == name else None):
        if node_kind(inp, name) is None: raise EditError(f"node {name} not found")
        _append(inp, "COORDINATES", [name, f"{x:.3f}", f"{y:.3f}"])
    if update_lengths: _fix_lengths(inp, name)


def set_node(inp, name, invert=None, max_depth=None, x=None, y=None) -> None:
    kind = node_kind(inp, name)
    if kind is None: raise EditError(f"node {name} not found")
    sec = {"JUNCTION": "JUNCTIONS", "OUTFALL": "OUTFALLS", "STORAGE": "STORAGE"}[kind]
    def fn(r):
        if r[0] != name: return None
        if invert is not None: r[1] = f"{invert:.3f}"
        if max_depth is not None and kind != "OUTFALL": r[2] = f"{max_depth:.3f}"
        return r
    inp.update_rows(sec, fn)
    if x is not None or y is not None:
        cur = inp.nodes()[name]
        move_node(inp, name, cur.x if x is None else x, cur.y if y is None else y)


def set_link(inp, name, length=None, n=None, in_offset=None, out_offset=None,
             shape=None, depth=None, width=None, talud=None) -> None:
    c = inp.conduits().get(name)
    if c is None: raise EditError(f"conduit {name} not found")
    def fn(r):
        if r[0] != name: return None
        r = r + ["0"] * (9 - len(r))
        if length is not None: r[3] = f"{length:.3f}"
        if n is not None: r[4] = f"{n:g}"
        if in_offset is not None: r[5] = f"{in_offset:g}"
        if out_offset is not None: r[6] = f"{out_offset:g}"
        return r
    inp.update_rows("CONDUITS", fn)
    if any(v is not None for v in (shape, depth, width, talud)):
        sh = (shape or c.shape).upper()
        d = depth if depth is not None else c.depth
        w = width if width is not None else c.width
        t = talud if talud is not None else (c.side_slopes[0] or 1.0)
        row = _xsection_row(name, sh, d, w, t)
        if not inp.update_rows("XSECTIONS", lambda r: row if r[0] == name else None):
            _append(inp, "XSECTIONS", row)


def reverse_link(inp, name) -> None:
    def fn(r):
        if r[0] != name: return None
        r = r + ["0"] * (9 - len(r))
        r[1], r[2] = r[2], r[1]; r[5], r[6] = r[6], r[5]
        return r
    if not inp.update_rows("CONDUITS", fn): raise EditError(f"conduit {name} not found")
    vr = [r for r in inp.rows("VERTICES") if r and r[0] == name]       # urutan vertex ikut dibalik
    if len(vr) > 1:
        coords = [r[1:3] for r in vr][::-1]; it = iter(coords)
        inp.update_rows("VERTICES", lambda r: [r[0]] + next(it) + r[3:] if r and r[0] == name else None)


def connect_beds(inp, names=None) -> list:
    """Dasar saluran = invert junction di kedua ujung (offset 0), jadi kemiringan murni dari selisih invert junction / panjang.
    Mengembalikan nama saluran yang offset-nya diubah."""
    elev = (inp.option("LINK_OFFSETS", "DEPTH") or "DEPTH").upper() == "ELEVATION"
    nodes, cond = inp.nodes(), inp.conduits(); tg = set(names) if names else set(cond); done = []
    def fn(r):
        c = cond.get(r[0])
        if r[0] not in tg or c is None or c.from_node not in nodes or c.to_node not in nodes: return None
        up, dn = (nodes[c.from_node].invert, nodes[c.to_node].invert) if elev else (0.0, 0.0)
        if abs(c.in_offset - up) < 1e-9 and abs(c.out_offset - dn) < 1e-9: return None
        r = r + ["0"] * (9 - len(r)); r[5], r[6] = f"{up:g}", f"{dn:g}"; done.append(r[0]); return r
    inp.update_rows("CONDUITS", fn)
    return done


def link_tops(inp, name):
    """(bed_up, bed_dn, top_up, top_dn): elevasi dasar & puncak dinding di ujung hulu/hilir."""
    c = inp.conduits().get(name); nodes = inp.nodes()
    if c is None or c.from_node not in nodes or c.to_node not in nodes: raise EditError(f"conduit {name} not found")
    elev = (inp.option("LINK_OFFSETS", "DEPTH") or "DEPTH").upper() == "ELEVATION"
    bu = c.in_offset if elev else nodes[c.from_node].invert + c.in_offset
    bd = c.out_offset if elev else nodes[c.to_node].invert + c.out_offset
    return bu, bd, bu + c.depth, bd + c.depth


def set_link_top(inp, name, top_up=None, top_dn=None) -> tuple:
    """Isi elevasi top saluran langsung. Dasar tetap di invert junction; tinggi penampang = top - dasar (di SWMM satu nilai per saluran,
    jadi bila kedua ujung diisi dipakai yang terbesar). Mengembalikan (tinggi, top_up_hasil, top_dn_hasil)."""
    connect_beds(inp, [name])
    bu, bd, _, _ = link_tops(inp, name)
    hs = [t - b for t, b in ((top_up, bu), (top_dn, bd)) if t is not None]
    if not hs: raise EditError("enter at least one top elevation")
    h = max(hs)
    if h < 0.05: raise EditError(f"top elevation is only {h:.3f} m above the channel bed (min 0.05 m)")
    set_link(inp, name, depth=h)
    from .design import sync_node_depths
    sync_node_depths(inp)
    return h, bu + h, bd + h


def orient_downhill(inp, tol: float = 1e-9) -> list:
    """Balik semua saluran yang dasarnya turun dari node 'to' ke node 'from' sehingga arah model = arah elevasi dasar."""
    from .design import link_slopes
    bad = [n for n, sl in link_slopes(inp).items() if sl < -tol]
    for n in bad: reverse_link(inp, n)
    return bad


def set_rain(inp, intensity_mm_h: float, duration_min: float = 60) -> dict:
    from .design import set_constant_storm
    return set_constant_storm(inp, intensity_mm_h, duration_min)


# ------------------------------------------------------------------ opsi & edit grup
def set_option(inp, key: str, value) -> None:
    key = key.upper(); done = []
    def fn(r):
        if r[0].upper() == key: done.append(1); return [r[0], str(value)]
    inp.update_rows("OPTIONS", fn)
    if not done: _append(inp, "OPTIONS", [key, value])


def group_edit_links(inp, names, shape=None, depth=None, width=None, talud=None, n=None, in_offset=None, out_offset=None) -> int:
    k = 0
    for nm in names:
        if nm in inp.conduits():
            set_link(inp, nm, n=n, in_offset=in_offset, out_offset=out_offset, shape=shape, depth=depth, width=width, talud=talud); k += 1
    return k


def group_edit_nodes(inp, names, set_invert=None, shift_invert=0.0, max_depth=None) -> int:
    nodes = inp.nodes(); k = 0
    for nm in names:
        nd = nodes.get(nm)
        if nd is None: continue
        inv = set_invert if set_invert is not None else nd.invert + shift_invert
        set_node(inp, nm, invert=inv, max_depth=max_depth); k += 1
    return k


def group_delete(inp, nodes=(), links=()) -> int:
    k = 0
    for l in links:
        try: delete_link(inp, l); k += 1
        except EditError: pass
    for n in nodes:
        if node_kind(inp, n): delete_node(inp, n); k += 1
    return k


def summary_counts(inp) -> dict:
    n = inp.nodes()
    return {"Subcatchments": len(inp.rows("SUBCATCHMENTS")), "Rain gages": len(inp.rows("RAINGAGES")),
            "Junctions": sum(1 for v in n.values() if v.kind == "JUNCTION"), "Outfalls": sum(1 for v in n.values() if v.kind == "OUTFALL"),
            "Storage units": sum(1 for v in n.values() if v.kind == "STORAGE"), "Conduits": len(inp.rows("CONDUITS")),
            "Orifices": len(inp.rows("ORIFICES")), "Weirs": len(inp.rows("WEIRS")), "Pumps": len(inp.rows("PUMPS")),
            "Time series": len({r[0] for r in inp.rows("TIMESERIES")})}


# ------------------------------------------------------------------ reservoir: elevasi dasar & top rencana muka air
def storage_info(inp, name) -> dict | None:
    """bed = elevasi dasar; twl = elevasi top rencana muka air (= dasar + kedalaman maks); area = luas muka konstan (m2)."""
    for r in inp.rows("STORAGE"):
        if r[0] != name: continue
        bed, depth = float(r[1]), float(r[2])
        area = float(r[7]) if len(r) > 7 and r[4].upper() == "FUNCTIONAL" and float(r[5]) == 0 and float(r[6]) == 0 else None
        return dict(bed=bed, depth=depth, twl=bed + depth, area=area, volume=(area * depth if area else None), curve=r[4].upper())
    return None


def set_storage(inp, name, bed=None, twl=None, area=None) -> None:
    """Ubah reservoir lewat elevasi: bed (dasar) & twl (top rencana muka air). Kedalaman maks = twl - bed."""
    cur = storage_info(inp, name)
    if cur is None: raise EditError(f"reservoir {name} not found")
    b = cur["bed"] if bed is None else bed; t = cur["twl"] if twl is None else twl
    if t <= b: raise EditError("design top water level must be above the bed elevation")
    def fn(r):
        if r[0] != name: return None
        r = r + ["0"] * (10 - len(r)); r[1] = f"{b:.3f}"; r[2] = f"{t - b:.3f}"
        if area is not None and r[4].upper() == "FUNCTIONAL": r[5] = r[6] = "0"; r[7] = f"{area:.2f}"
        return r
    inp.update_rows("STORAGE", fn)


# ------------------------------------------------------------------ profil node: tipe, outfall, junction, inflow
OUTFALL_TYPES = ("FREE", "NORMAL", "FIXED")
KIND_SECTION = {"JUNCTION": "JUNCTIONS", "OUTFALL": "OUTFALLS", "STORAGE": "STORAGE"}


def junction_info(inp, name) -> dict | None:
    for r in inp.rows("JUNCTIONS"):
        if r[0] == name:
            g = lambda i: float(r[i]) if len(r) > i and _num(r[i]) else 0.0
            return dict(init_depth=g(3), surcharge=g(4), ponded=g(5))
    return None


def _num(s):
    try: float(s); return True
    except (TypeError, ValueError): return False


def set_junction(inp, name, init_depth=None, surcharge=None, ponded=None) -> None:
    if junction_info(inp, name) is None: raise EditError(f"junction {name} not found")
    def fn(r):
        if r[0] != name: return None
        r = r + ["0"] * (6 - len(r))
        if init_depth is not None: r[3] = f"{init_depth:.3f}"
        if surcharge is not None: r[4] = f"{surcharge:.3f}"
        if ponded is not None: r[5] = f"{ponded:.2f}"
        return r
    inp.update_rows("JUNCTIONS", fn)


def outfall_info(inp, name) -> dict | None:
    """type: FREE|NORMAL|FIXED|TIDAL|TIMESERIES ; stage: elevasi muka air tetap (FIXED) atau nama kurva ; gated: YES/NO."""
    for r in inp.rows("OUTFALLS"):
        if r[0] != name: continue
        t = r[2].upper() if len(r) > 2 else "FREE"
        if t in ("FIXED", "TIDAL", "TIMESERIES"):
            stage = r[3] if len(r) > 3 else "0"; gated = r[4].upper() if len(r) > 4 else "NO"
        else:
            stage = ""; gated = r[3].upper() if len(r) > 3 else "NO"
        return dict(type=t, stage=stage, gated=gated, route_to=(r[5] if len(r) > 5 else ""))
    return None


def set_outfall(inp, name, type=None, stage=None, gated=None) -> None:
    """Ubah profil outfall. stage (m) dipakai bila type=FIXED; TIDAL/TIMESERIES hanya dipertahankan (data kurva tidak diubah)."""
    cur = outfall_info(inp, name)
    if cur is None: raise EditError(f"outfall {name} not found")
    t = (type or cur["type"]).upper(); g = (gated or cur["gated"]).upper()
    if t not in ("FREE", "NORMAL", "FIXED", "TIDAL", "TIMESERIES"): raise EditError(f"unknown outfall type {t}")
    if t in ("TIDAL", "TIMESERIES"):
        st = cur["stage"] if cur["type"] == t else None
        if st is None: raise EditError(f"{t} outfall needs a curve/time series: define it in the .inp first")
    elif t == "FIXED":
        try: st = f"{float(stage if stage is not None else cur['stage']):.3f}"
        except (TypeError, ValueError): raise EditError("FIXED outfall needs a stage elevation (m)")
    else: st = None
    def fn(r):
        if r[0] != name: return None
        row = [r[0], r[1], t] + ([st] if st is not None else []) + [g]
        if cur["route_to"]: row.append(cur["route_to"])
        return row
    inp.update_rows("OUTFALLS", fn)


def inflow_info(inp, name) -> dict:
    """Inflow eksternal tipe FLOW pada node: baseline konstan (satuan aliran model) dan/atau time series."""
    for r in inp.rows("INFLOWS"):
        if r[0] == name and len(r) > 1 and r[1].upper() == "FLOW":
            ts = r[2].strip('"') if len(r) > 2 else ""
            base = float(r[6]) if len(r) > 6 and _num(r[6]) else 0.0
            sf = float(r[5]) if len(r) > 5 and _num(r[5]) else 1.0
            return dict(baseline=base, tseries=ts, sfactor=sf)
    return dict(baseline=0.0, tseries="", sfactor=1.0)


def set_inflow(inp, name, baseline=None, tseries=None, sfactor=None) -> None:
    """Atur inflow eksternal FLOW pada node.  baseline=0 dan tseries kosong -> inflow dihapus."""
    if node_kind(inp, name) is None: raise EditError(f"node {name} not found")
    cur = inflow_info(inp, name)
    b = cur["baseline"] if baseline is None else baseline; ts = cur["tseries"] if tseries is None else tseries
    sf = cur["sfactor"] if sfactor is None else sfactor
    if ts and ts not in {r[0] for r in inp.rows("TIMESERIES")}: raise EditError(f"time series {ts} not found")
    _remove(inp, "INFLOWS", lambda r: r[0] == name and len(r) > 1 and r[1].upper() == "FLOW")
    if b or ts:
        _append(inp, "INFLOWS", [name, "FLOW", f'"{ts}"', "FLOW", "1.0", f"{sf:g}", f"{b:g}"])


def timeseries_names(inp) -> list[str]:
    seen = []
    for r in inp.rows("TIMESERIES"):
        if r[0] not in seen: seen.append(r[0])
    return seen


def convert_node(inp, name, new_kind: str, max_depth=None, area=None) -> dict:
    """Ubah tipe node (JUNCTION / OUTFALL / STORAGE) dengan nama, koordinat, invert, dan link yang sama.
    Mengembalikan {'links': jumlah link tersambung} -- SWMM mensyaratkan outfall punya tepat 1 link."""
    new_kind = new_kind.upper(); old = node_kind(inp, name)
    if old is None: raise EditError(f"node {name} not found")
    if new_kind not in KIND_SECTION: raise EditError(f"unknown node type {new_kind}")
    if old == new_kind: return dict(links=_n_links(inp, name))
    node = inp.nodes()[name]; inv, depth = node.invert, node.max_depth
    _remove(inp, KIND_SECTION[old], lambda r: r[0] == name)
    if new_kind == "JUNCTION": _append(inp, "JUNCTIONS", [name, f"{inv:.3f}", f"{(max_depth or depth or 1.0):.3f}", 0, 0, 0])
    elif new_kind == "OUTFALL": _append(inp, "OUTFALLS", [name, f"{inv:.3f}", "FREE", "NO"])
    else: _append(inp, "STORAGE", [name, f"{inv:.3f}", f"{(max_depth or depth or 2.0):.3f}", 0, "FUNCTIONAL", 0, 0, f"{(area or 500.0):.2f}", 0, 0])
    return dict(links=_n_links(inp, name))


def _n_links(inp, name) -> int:
    n = sum(1 for c in inp.conduits().values() if name in (c.from_node, c.to_node))
    for sec in ("ORIFICES", "WEIRS", "PUMPS", "OUTLETS"): n += sum(1 for r in inp.rows(sec) if name in r[1:3])
    return n


# ---------- elevasi di node (ala Revit "match") ----------
def node_channels(inp, node):
    """[(link, 'up'|'dn', bed, top)] untuk tiap saluran yang menempel di node: 'up' = ujung hulu saluran ada di node ini."""
    out = []
    for n, c in inp.conduits().items():
        if node not in (c.from_node, c.to_node): continue
        bu, bd, tu, td = link_tops(inp, n)
        out.append((n, "up", bu, tu) if c.from_node == node else (n, "dn", bd, td))
    return out


def set_top_at_node(inp, node, link, z):
    """Elevasi top saluran `link` di ujung node = z. Dasar tetap di invert node."""
    c = inp.conduits().get(link)
    if c is None or node not in (c.from_node, c.to_node): raise EditError(f"{link} is not connected to {node}")
    return set_link_top(inp, link, top_up=z if c.from_node == node else None, top_dn=z if c.to_node == node else None)


def match_tops(inp, node, mode="max") -> float:
    """Samakan top semua saluran di node: mode 'max' | 'min' | nama saluran acuan."""
    ch = node_channels(inp, node)
    if len(ch) < 2: raise EditError("need at least two channels at the node")
    tops = {n: t for n, _, _, t in ch}
    z = max(tops.values()) if mode == "max" else min(tops.values()) if mode == "min" else tops.get(mode)
    if z is None: raise EditError(f"{mode} is not connected to {node}")
    for n, _, _, _ in ch: set_top_at_node(inp, node, n, z)
    return z


def match_bed(inp, src, dst) -> float:
    """Dasar di node dst = dasar (invert) node src. Seluruh saluran di dst ikut karena dasar = invert node."""
    nodes = inp.nodes()
    if src not in nodes or dst not in nodes: raise EditError("node not found")
    z = nodes[src].invert; set_node(inp, dst, invert=z); connect_beds(inp); return z


def set_slope_to(inp, node, other, slope) -> float:
    """Dasar di `other` = dasar di `node` - slope x panjang saluran yang menghubungkan keduanya (slope m/m, + = turun menuju other)."""
    ls = [c for c in inp.conduits().values() if {c.from_node, c.to_node} == {node, other}]
    if not ls: raise EditError(f"no channel between {node} and {other}")
    z = inp.nodes()[node].invert - slope * ls[0].length; set_node(inp, other, invert=z); connect_beds(inp); return z
