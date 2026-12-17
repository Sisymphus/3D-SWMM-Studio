"""Converter CAD (DXF / DWG via ODA) -> komponen SWMM (node, conduit, subcatchment, as jalan).

Alur:  scan_layers() -> user/auto menentukan peran tiap layer -> read_cad() -> CadResult
       -> to_inp() (InpModel) + to_road_project() (data jalan)

Aturan geometri:
  * Polyline/LINE/ARC/SPLINE pada layer 'pipe'  -> conduit (panjang = panjang lintasan sebenarnya).
  * Ujung saluran yang menempel di tengah saluran lain (T-junction) otomatis dipecah & disambung.
  * CIRCLE/POINT/INSERT pada layer 'node' -> node eksplisit; ujung saluran yang berdekatan (<= tol) digabung.
  * Polyline tertutup pada layer 'catchment' -> subcatchment (luas, outlet = node terdekat dari centroid).
  * Polyline pada layer 'road' -> as jalan (station dari panjang lintasan, elevasi dari Z vertex 3D).
  * TEXT/MTEXT angka pada layer 'elev' -> elevasi dasar (invert, satuan meter) node terdekat.
"""
from __future__ import annotations
import math, re, statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .inp import InpModel
from .road import Road, Placement, RoadProject

ROLES = {
    "ignore": "Ignore",
    "pipe": "Channel / pipe",
    "node": "Node (manhole, inlet, outfall)",
    "catchment": "Catchment (drainage area)",
    "road": "Road centerline",
    "elev": "Bed elevation text (m)",
    "reservoir": "Reservoir / pond (closed area)",
    "inlet": "Reservoir inlet channel",
    "outlet": "Reservoir outlet channel",
    "overflow": "Reservoir spillway (overflow)",
}
_LINE_ROLES = ("pipe", "inlet", "outlet", "overflow")

_INSUNITS = {1: 0.0254, 2: 0.3048, 3: 1609.344, 4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0, 10: 0.9144}


class CadError(RuntimeError):
    pass


# ---------------------------------------------------------------------------------------------
@dataclass
class CadOptions:
    scale: float | None = None       # satuan gambar -> meter; None = otomatis
    tol: float = 0.5                 # toleransi snapping (m)
    shape: str = "RECT_OPEN"         # penampang default: RECT_OPEN / RECT_CLOSED / TRAPEZOIDAL / CIRCULAR
    depth: float = 0.8               # tinggi (atau diameter utk CIRCULAR) (m)
    width: float = 0.8               # lebar dasar (m)
    talud: float = 1.0               # kemiringan talud H:V (TRAPEZOIDAL)
    roughness: float = 0.015
    slope: float = 0.003             # kemiringan dasar default bila elevasi tidak ada (m/m)
    outfall_invert: float = 0.0      # invert outfall bila tidak ada data elevasi sama sekali
    elev_radius: float = 3.0         # jarak maks teks elevasi ke node (m)
    node_extra_depth: float = 0.0    # tambahan kedalaman maks node di atas tinggi saluran (m)
    imperv: float = 70.0             # % kedap air catchment
    catch_slope: float = 1.0         # kemiringan catchment (%)
    road_half_width: float = 3.5     # setengah lebar perkerasan (m)
    road_max_dist: float = 30.0      # jarak maks saluran ke as jalan agar dianggap sejajar jalan (m)
    flow_down_by_elevation: bool = True
    res_depth: float = 2.0           # kedalaman maks reservoir (m)
    overflow_freeboard: float = 0.3  # puncak pelimpah = kedalaman maks - jagaan ini (m)
    weir_length: float = 3.0         # lebar mercu pelimpah (m)
    weir_cd: float = 1.84            # koefisien debit pelimpah (SI)
    outlet_mode: str = "CONDUIT"     # outlet reservoir: "CONDUIT" (pipa langsung) atau "ORIFICE" (lubang pengatur)
    orifice_dia: float = 0.3         # diameter orifice outlet (m)
    orifice_cd: float = 0.65
    catch_collectors: bool = True    # buangan catchment -> junction CO_<catchment> yang disisipkan di saluran terdekat (tanpa pipa bantu)


@dataclass
class CadResult:
    nodes: dict = field(default_factory=dict)       # nama -> {x,y,kind,invert,max_depth,assumed}
    conduits: dict = field(default_factory=dict)    # nama -> {frm,to,length,verts,layer}
    reservoirs: dict = field(default_factory=dict)  # nama node STORAGE -> {poly,area_m2,depth,x,y}
    structures: dict = field(default_factory=dict)  # nama -> {type: ORIFICE|WEIR, frm,to,length,verts}
    catchments: dict = field(default_factory=dict)  # nama -> {poly,area_ha,outlet,width,slope,imperv,dist}
    roads: list = field(default_factory=list)       # {name,cl,profile,z_assumed}
    placements: list = field(default_factory=list)  # Placement
    warnings: list = field(default_factory=list)
    scale_used: float = 1.0
    scale_note: str = ""
    opts: CadOptions = None

    def summary(self) -> str:
        return (f"{len(self.nodes)} nodes, {len(self.conduits)} channels, {len(self.reservoirs)} reservoirs, "
                f"{len(self.structures)} orifices/spillways, {len(self.catchments)} catchments, "
                f"{len(self.roads)} road centerlines | scale {self.scale_used:g} m/unit ({self.scale_note})")


# ---------------------------------------------------------------------------------------------
# Membaca file
def open_cad(path: str):
    import ezdxf
    low = path.lower()
    if low.endswith(".dwg"):
        from ezdxf.addons import odafc
        if not odafc.is_installed():
            raise CadError("DWG files cannot be read directly yet. In AutoCAD: SAVEAS -> 'AutoCAD 2018 DXF', "
                           "then import the .dxf (or install ODA File Converter so .dwg can be read directly).")
        return odafc.readfile(path)
    try:
        return ezdxf.readfile(path)
    except (ezdxf.DXFStructureError, UnicodeDecodeError):
        from ezdxf import recover
        doc, _ = recover.readfile(path)
        return doc


def _flatten(e, dist):
    from ezdxf import path as ezpath
    pts = [(v.x, v.y, v.z) for v in ezpath.make_path(e).flattening(dist)]
    return pts


def lw_xy(e, dist=0.05):
    """Titik (x, y) LWPOLYLINE; segmen bulge (busur) diratakan -> lengkung tetap halus, bukan jadi garis lurus antar vertex."""
    pl = e.get_points("xyb")
    if not any(abs(b) > 1e-9 for _, _, b in pl): return [(p[0], p[1]) for p in pl]
    pts = [(v[0], v[1]) for v in _flatten(e, dist)]
    if e.closed and len(pts) > 1 and pts[0] == pts[-1]: pts.pop()
    return pts


def _geom(e, flat_dist):
    """-> (list[(x,y,z)], closed) atau None untuk entitas non-kurva."""
    t = e.dxftype()
    if t == "LINE":
        s, en = e.dxf.start, e.dxf.end
        return [(s.x, s.y, s.z), (en.x, en.y, en.z)], False
    if t == "LWPOLYLINE":
        z = float(e.dxf.get("elevation", 0.0) or 0.0)
        pl = e.get_points("xyb")
        if any(abs(b) > 1e-9 for _, _, b in pl):
            return _flatten(e, flat_dist), bool(e.closed)
        pts = [(x, y, z) for x, y, _ in pl]
        return pts, bool(e.closed)
    if t == "POLYLINE":
        if e.is_polygon_mesh or e.is_poly_face_mesh:
            return None
        pts = [(v.dxf.location.x, v.dxf.location.y, v.dxf.location.z) for v in e.vertices]
        return pts, bool(e.is_closed)
    if t in ("ARC", "SPLINE", "ELLIPSE"):
        return _flatten(e, flat_dist), False
    return None


def _iter_entities(entities, roles, depth=0):
    """Ratakan INSERT (blok) kecuali INSERT pada layer 'node' (dipakai sebagai titik node)."""
    for e in entities:
        if e.dxftype() == "INSERT":
            if roles.get(e.dxf.layer) == "node" or depth > 4:
                yield e
            else:
                try:
                    sub = list(e.virtual_entities())
                except Exception:
                    sub = []
                yield from _iter_entities(sub, roles, depth + 1)
        else:
            yield e


def scan_layers(path: str) -> dict:
    """layer -> Counter(jenis entitas) di model space (blok dihitung sebagai INSERT)."""
    from . import fastdxf
    fast = fastdxf.scan_layers(path)
    if fast is not None: return fast
    doc = open_cad(path)
    out: dict = defaultdict(Counter)
    for e in doc.modelspace():
        out[e.dxf.layer][e.dxftype()] += 1
    return dict(out)


def guess_role(layer: str, types: Counter) -> str:
    n = layer.lower()
    kinds = set(types)
    if re.search(r"edge|tepi|kerb|curb|hatch|dim|border|frame|grid|title", n):
        return "ignore"
    if kinds <= {"TEXT", "MTEXT"}:
        return "elev" if re.search(r"elev|invert|\binv|level|\bel\b|\brl\b", n) else "ignore"
    if re.search(r"node|manhole|\bmh\b|junction|outfall|sump|titik|\bbak\b", n):
        return "node"
    if re.search(r"reservoir|waduk|kolam|pond|retention|retensi|embung|storage|tampung", n):
        return "reservoir"
    if re.search(r"overflow|limpas|spillway|pelimpah", n):
        return "overflow"
    if re.search(r"outlet|keluar", n):
        return "outlet"
    if re.search(r"inlet|masuk|intake", n):
        return "inlet"
    if re.search(r"catch|\bdas\b|basin|lahan|kavling|area|zona|zone", n):
        return "catchment"
    if re.search(r"road|jalan|street|centerline|center_line|\bcl\b|\bas[_ ]", n):
        return "road"
    if re.search(r"drain|saluran|pipe|pipa|channel|culvert|gorong|sewer|ditch|parit|\bsal\b|box", n):
        return "pipe"
    return "ignore"


def guess_roles(path: str) -> dict:
    return {lay: guess_role(lay, t) for lay, t in scan_layers(path).items()}


# ---------------------------------------------------------------------------------------------
def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _proj(p, a, b):
    ax, ay = a[0], a[1]
    dx, dy = b[0] - ax, b[1] - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return 0.0, math.hypot(p[0] - ax, p[1] - ay), (ax, ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    q = (ax + t * dx, ay + t * dy)
    return t, math.hypot(p[0] - q[0], p[1] - q[1]), q


def _plen(pts):
    return sum(_dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _dedupe(pts, eps=1e-9):
    out = [pts[0]]
    for p in pts[1:]:
        if _dist(p, out[-1]) > eps:
            out.append(p)
    return out


class _UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, i):
        while self.p[i] != i:
            self.p[i] = self.p[self.p[i]]
            i = self.p[i]
        return i

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def _poly_area_centroid(poly):
    a = cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        c = x0 * y1 - x1 * y0
        a += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
    a *= 0.5
    if abs(a) < 1e-12:
        return 0.0, (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return abs(a), (cx / (6 * a), cy / (6 * a))


def _pip(p, poly):
    """Titik di dalam poligon (ray casting)."""
    x, y, inside = p[0], p[1], False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]; x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            inside = not inside
    return inside


_NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


# ---------------------------------------------------------------------------------------------
def read_cad(path: str, roles: dict, opts: CadOptions | None = None) -> CadResult:
    opts = opts or CadOptions()
    res = CadResult(opts=opts)
    from . import fastdxf
    doc = fastdxf.open_slim(path, [l for l, r in roles.items() if r != "ignore"]) or open_cad(path)
    msp = doc.modelspace()

    # --- ekstrak mentah (satuan gambar)
    try:
        from ezdxf import bbox
        ext = bbox.extents(msp, fast=True)
        diag = float(ext.size.magnitude) if ext.has_data else 1000.0
    except Exception:
        diag = 1000.0
    flat = max(diag / 4000.0, 1e-9)

    pipes, node_pts, catch, roads, texts, resv_raw = [], [], [], [], [], []
    skipped = Counter()
    for e in _iter_entities(list(msp), roles):
        role = roles.get(e.dxf.layer, "ignore")
        if role == "ignore":
            continue
        t = e.dxftype()
        if role in _LINE_ROLES + ("catchment", "road", "reservoir"):
            g = _geom(e, flat)
            if g is None or len(g[0]) < 2:
                skipped[f"{t}@{e.dxf.layer}"] += 1
                continue
            pts, closed = g
            if role in _LINE_ROLES:
                pipes.append((e.dxf.layer, pts, closed, role))
            else:
                {"catchment": catch, "road": roads, "reservoir": resv_raw}[role].append((e.dxf.layer, pts, closed))
        elif role == "node":
            if t == "CIRCLE":
                c = e.dxf.center
            elif t == "POINT":
                c = e.dxf.location
            elif t == "INSERT":
                c = e.dxf.insert
            else:
                skipped[f"{t}@{e.dxf.layer}"] += 1
                continue
            node_pts.append((c.x, c.y, c.z))
        elif role == "elev" and t in ("TEXT", "MTEXT"):
            raw = e.dxf.text if t == "TEXT" else e.plain_text()
            m = _NUM.search(raw or "")
            if m:
                ins = e.dxf.insert
                texts.append((ins.x, ins.y, float(m.group().replace(",", "."))))
    for k, n in skipped.items():
        res.warnings.append(f"{n} {k} entities skipped (type not supported for that layer role)")
    if not pipes:
        raise CadError("No geometry on layers with the 'Channel' role. Check the layer mapping.")

    # --- skala
    if opts.scale:
        sc, note = opts.scale, "manual"
    else:
        ins = int(doc.header.get("$INSUNITS", 0) or 0)
        if ins in _INSUNITS:
            sc, note = _INSUNITS[ins], f"INSUNITS={ins}"
        else:
            seg = [_dist(p[i], p[i + 1]) for _, p, _, _ in pipes for i in range(len(p) - 1)]
            med = statistics.median(seg) if seg else 1.0
            if med > 300:
                sc, note = 0.001, "no INSUNITS; median segment %.0f -> assumed mm" % med
                res.warnings.append("Drawing units not recorded; assumed MILLIMETERS. Set the scale manually if wrong.")
            else:
                sc, note = 1.0, "no INSUNITS; assumed meters"
                res.warnings.append("Drawing units not recorded; assumed METERS. Set the scale manually if wrong.")
    res.scale_used, res.scale_note = sc, note

    def S(p):
        return (p[0] * sc, p[1] * sc, p[2] * sc)

    pipes = [(l, [S(p) for p in pts], k) for l, pts, _, k in pipes]
    pipes = [(l, _dedupe(p), k) for l, p, k in pipes]
    pipes = [(l, [list(q) for q in p], k) for l, p, k in pipes if len(p) >= 2 and _plen(p) > 1e-6]
    node_pts = [S(p) for p in node_pts]
    texts = [(x * sc, y * sc, v) for x, y, v in texts]   # nilai elevasi teks dianggap sudah meter
    tol = opts.tol

    # --- reservoir: poligon tertutup -> node STORAGE; ujung saluran yang menyentuh poligon dipindah ke titik pusat reservoir
    resv = []
    for lay, pts, closed in resv_raw:
        poly = _dedupe([(S(q)[0], S(q)[1]) for q in pts])
        if not closed and not (len(poly) > 2 and _dist(poly[0], poly[-1]) <= tol):
            res.warnings.append(f"Open polyline on reservoir layer {lay} skipped (must be closed)")
            continue
        if len(poly) > 1 and _dist(poly[0], poly[-1]) < 1e-9:
            poly = poly[:-1]
        if len(poly) < 3:
            continue
        area, cen = _poly_area_centroid(poly)
        if area > 0:
            resv.append(dict(poly=poly, area=area, anchor=cen, layer=lay, ci=None))

    def _near_poly(pt, poly):
        return _pip(pt, poly) or any(_proj(pt, poly[i], poly[(i + 1) % len(poly)])[1] <= tol for i in range(len(poly)))

    for _, pts, _k in pipes:
        for end in (0, -1):
            for r in resv:
                if _near_poly(pts[end], r["poly"]):
                    pts[end][0], pts[end][1] = r["anchor"]
                    break
    node_pts = node_pts + [(r["anchor"][0], r["anchor"][1], 0.0) for r in resv]

    # --- T-junction: titik ujung / node eksplisit yang menyentuh bagian tengah saluran lain -> sisipkan vertex
    def _insert_on(pipe_idx_skip, point):
        for pj, (_, pts, _k) in enumerate(pipes):
            if pj == pipe_idx_skip:
                continue
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            if point[0] < min(xs) - tol or point[0] > max(xs) + tol or point[1] < min(ys) - tol or point[1] > max(ys) + tol:
                continue
            for k in range(len(pts) - 1):
                t, d, q = _proj(point, pts[k], pts[k + 1])
                if d <= tol and _dist(q, pts[k]) > tol and _dist(q, pts[k + 1]) > tol:
                    z = pts[k][2] + t * (pts[k + 1][2] - pts[k][2])
                    pts.insert(k + 1, [q[0], q[1], z])
                    return q
        return None

    for pi, (_, pts, _k) in enumerate(pipes):
        for end in (0, -1):
            q = _insert_on(pi, pts[end])
            if q is not None:
                pts[end][0], pts[end][1] = q
    for p in node_pts:
        _insert_on(-1, p)

    # --- cluster titik kunci (ujung saluran + node eksplisit)
    keys = []   # (x,y,explicit)
    for _, pts, _k in pipes:
        keys.append((pts[0][0], pts[0][1], False)); keys.append((pts[-1][0], pts[-1][1], False))
    for p in node_pts:
        keys.append((p[0], p[1], True))
    uf = _UF(len(keys))
    grid = defaultdict(list)
    for i, (x, y, _) in enumerate(keys):
        gx, gy = int(math.floor(x / tol)), int(math.floor(y / tol))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    if _dist(keys[i], keys[j]) <= tol:
                        uf.union(i, j)
        grid[(gx, gy)].append(i)
    groups = defaultdict(list)
    for i in range(len(keys)):
        groups[uf.find(i)].append(i)
    centers = []
    for mem in groups.values():
        ex = [keys[i] for i in mem if keys[i][2]]
        src = ex or [keys[i] for i in mem]
        centers.append((sum(k[0] for k in src) / len(src), sum(k[1] for k in src) / len(src)))
    centers.sort(key=lambda c: (round(c[0], 3), round(c[1], 3)))
    cgrid = defaultdict(list)
    for ci, c in enumerate(centers):
        cgrid[(int(math.floor(c[0] / tol)), int(math.floor(c[1] / tol)))].append(ci)

    def cluster_at(p):
        gx, gy = int(math.floor(p[0] / tol)), int(math.floor(p[1] / tol))
        best, bd = None, tol * 1.0001
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for ci in cgrid.get((gx + dx, gy + dy), ()):
                    d = _dist(p, centers[ci])
                    if d <= bd:
                        best, bd = ci, d
        return best

    for r in resv:
        r["ci"] = cluster_at(r["anchor"])

    # --- pecah saluran di titik kunci -> conduit
    raw_links = []   # (a, b, verts, layer, z_a, z_b)
    loops = 0
    for lay, pts, pkind in pipes:
        idx = [0]
        for k in range(1, len(pts) - 1):
            if cluster_at(pts[k]) is not None:
                idx.append(k)
        idx.append(len(pts) - 1)
        for i0, i1 in zip(idx, idx[1:]):
            chain = pts[i0:i1 + 1]
            a, b = cluster_at(chain[0]), cluster_at(chain[-1])
            if a is None or b is None:
                continue
            verts = [(centers[a][0], centers[a][1])] + [(q[0], q[1]) for q in chain[1:-1]] + [(centers[b][0], centers[b][1])]
            verts = _dedupe(verts)
            if a == b:
                loops += 1
                continue
            raw_links.append([a, b, verts, lay, chain[0][2], chain[-1][2], pkind])
    if loops:
        res.warnings.append(f"{loops} channel segments with start = end (loop/too short) skipped")
    if not raw_links:
        raise CadError("No channels connected to nodes after snapping. Try a larger tolerance.")

    used = sorted({x for l in raw_links for x in l[:2]} | {r["ci"] for r in resv if r["ci"] is not None})
    cmap = {ci: i + 1 for i, ci in enumerate(used)}

    # --- invert awal: teks elevasi > Z pada geometri 3D
    hint: dict[int, float] = {}
    for a, b, verts, lay, za, zb, _k in raw_links:
        for c, z in ((a, za), (b, zb)):
            if abs(z) > 1e-9:
                hint[c] = min(hint.get(c, z), z)
    txt_best: dict[int, tuple[float, float]] = {}
    unmatched = 0
    for x, y, v in texts:
        inres = next((r for r in resv if r["ci"] is not None and _pip((x, y), r["poly"])), None)
        if inres is not None:          # teks elevasi di dalam poligon reservoir = elevasi dasar reservoir
            txt_best[inres["ci"]] = (0.0, v)
            continue
        best, bd = None, opts.elev_radius
        for ci in used:
            d = _dist((x, y), centers[ci])
            if d <= bd:
                best, bd = ci, d
        if best is None:
            unmatched += 1
        elif best not in txt_best or bd < txt_best[best][0]:
            txt_best[best] = (bd, v)
    known = {c: z for c, z in hint.items()}
    known.update({c: v for c, (_, v) in txt_best.items()})
    if unmatched:
        res.warnings.append(f"{unmatched} elevation texts have no node within {opts.elev_radius:g} m (ignored)")

    # --- orientasi: inlet masuk ke reservoir, outlet/pelimpah keluar dari reservoir
    rc = {r["ci"] for r in resv if r["ci"] is not None}
    for l in raw_links:
        kind = l[6]
        if kind == "pipe":
            continue
        a, b = l[0], l[1]
        if not (a in rc or b in rc):
            res.warnings.append(f"Channel on layer '{l[3]}' has role {kind} but does not touch a reservoir -> treated as a normal channel")
            l[6] = "pipe"
            continue
        if (kind == "inlet" and a in rc and b not in rc) or (kind in ("outlet", "overflow") and b in rc and a not in rc):
            l[0], l[1] = b, a
            l[2] = list(reversed(l[2]))
            l[4], l[5] = l[5], l[4]

    # --- orientasi arah aliran (turun ke elevasi lebih rendah)
    swapped = 0
    for l in raw_links:
        a, b = l[0], l[1]
        if l[6] == "pipe" and opts.flow_down_by_elevation and a in known and b in known and known[a] < known[b] - 1e-9:
            l[0], l[1] = b, a
            l[2] = list(reversed(l[2]))
            swapped += 1
    if swapped:
        res.warnings.append(f"{swapped} channels reversed so they flow downhill (based on elevation)")

    outdeg, indeg = Counter(), Counter()
    for l in raw_links:
        outdeg[l[0]] += 1; indeg[l[1]] += 1

    # --- isi invert yang kosong dari kemiringan default
    def lens(l):
        return _plen(l[2])
    assumed = set()
    changed = True
    while changed:
        changed = False
        for l in raw_links:
            a, b, drop = l[0], l[1], opts.slope * lens(l)
            if b in known and a not in known:
                known[a] = known[b] + drop; assumed.add(a); changed = True
        for l in raw_links:
            a, b, drop = l[0], l[1], opts.slope * lens(l)
            if a in known and b not in known:
                known[b] = known[a] - drop; assumed.add(b); changed = True
    changed = True
    while changed:   # komponen tanpa data sama sekali: outfall pakai invert default lalu naik ke hulu
        changed = False
        for ci in used:
            if ci not in known and outdeg[ci] == 0:
                known[ci] = opts.outfall_invert; assumed.add(ci); changed = True
        for l in raw_links:
            a, b = l[0], l[1]
            if b in known and a not in known:
                known[a] = known[b] + opts.slope * lens(l); assumed.add(a); changed = True
    for ci in used:
        if ci not in known:
            known[ci] = opts.outfall_invert; assumed.add(ci)
    if assumed:
        res.warnings.append(f"Elevation of {len(assumed)} of {len(used)} nodes is NOT in the CAD -> assumed from a slope of "
                            f"{opts.slope * 100:g}% (marked 'assumed'). Replace with survey data before using for design.")

    # --- bangun node, conduit, dan struktur (orifice / pelimpah)
    resv_ci = {r["ci"]: r for r in resv if r["ci"] is not None}
    for ci in used:
        n_conn = outdeg[ci] + indeg[ci]
        if ci in resv_ci:
            kind, name, md = "STORAGE", f"R{cmap[ci]}", opts.res_depth
        else:
            kind = "OUTFALL" if (outdeg[ci] == 0 and indeg[ci] > 0) else "JUNCTION"
            name = f"OF{cmap[ci]}" if kind == "OUTFALL" else f"J{cmap[ci]}"
            md = opts.depth + opts.node_extra_depth
        res.nodes[ci] = dict(name=name, x=centers[ci][0], y=centers[ci][1], kind=kind, invert=known[ci],
                             max_depth=md, assumed=ci in assumed, links=n_conn)
        if ci in resv_ci:
            r = resv_ci[ci]
            res.reservoirs[name] = dict(poly=r["poly"], area_m2=r["area"], depth=opts.res_depth,
                                        x=centers[ci][0], y=centers[ci][1])
            if indeg[ci] == 0:
                res.warnings.append(f"Reservoir {name}: no INLET channel touches the polygon")
            if outdeg[ci] == 0:
                res.warnings.append(f"Reservoir {name}: no outlet/spillway -> water only accumulates (floods when full)")
    names = {ci: v["name"] for ci, v in res.nodes.items()}
    nc = nor = nw = 0
    for l in raw_links:
        a, b, verts, lay, kind = l[0], l[1], l[2], l[3], l[6]
        L = _plen(verts)
        if kind == "overflow":
            nw += 1
            res.structures[f"W{nw}"] = dict(type="WEIR", frm=names[a], to=names[b], length=L, verts=verts, layer=lay)
        elif kind == "outlet" and opts.outlet_mode == "ORIFICE":
            nor += 1
            res.structures[f"OR{nor}"] = dict(type="ORIFICE", frm=names[a], to=names[b], length=L, verts=verts, layer=lay)
        else:
            nc += 1
            res.conduits[f"C{nc}"] = dict(frm=names[a], to=names[b], length=L, verts=verts, layer=lay, kind=kind,
                                          slope=(known[a] - known[b]) / L if L else 0.0)
            if L and (known[a] - known[b]) / L < 1e-4:
                res.warnings.append(f"C{nc}: slope {(known[a] - known[b]) / L * 100:.3f}% (flat/negative) -> check elevations")
    if res.structures:
        crest = max(opts.res_depth - opts.overflow_freeboard, 0.0)
        res.warnings.append(f"Spillway: crest {crest:.2f} m above the reservoir bed, width {opts.weir_length:g} m, Cd {opts.weir_cd:g}; "
                            f"orifice Ø{opts.orifice_dia:g} m -> adjust to the outlet design.")
    res.nodes = {v["name"]: v for v in res.nodes.values()}

    # --- catchment
    k = 0
    for lay, pts, closed in catch:
        poly = [(S(p)[0], S(p)[1]) for p in pts]
        poly = _dedupe(poly)
        if not closed and not (len(poly) > 2 and _dist(poly[0], poly[-1]) <= tol):
            res.warnings.append(f"Open polyline on catchment layer {lay} skipped (must be closed)")
            continue
        if _dist(poly[0], poly[-1]) < 1e-9:
            poly = poly[:-1]
        if len(poly) < 3:
            continue
        area, cen = _poly_area_centroid(poly)
        if area <= 0:
            continue
        k += 1
        outlet = min(res.nodes.values(), key=lambda n: _dist(cen, (n["x"], n["y"])))
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        width = max(max(xs) - min(xs), max(ys) - min(ys))
        res.catchments[f"S{k}"] = dict(poly=poly, area_ha=area / 10000.0, outlet=outlet["name"], width=width,
                                       slope=opts.catch_slope, imperv=opts.imperv,
                                       dist=_dist(cen, (outlet["x"], outlet["y"])))
    if res.catchments:
        res.warnings.append("Catchment: outlet = node nearest to centroid, width = longest bbox side, "
                            f"%impervious {opts.imperv:g}, slope {opts.catch_slope:g}% -> adjust.")

    # --- jalan
    zmax = max(n["invert"] for n in res.nodes.values()) + opts.depth + 0.5
    for j, (lay, pts, closed) in enumerate(roads, 1):
        pts = [S(p) for p in pts]
        xy = _dedupe([(p[0], p[1]) for p in pts])
        if len(xy) < 2:
            continue
        has_z = any(abs(p[2]) > 1e-9 for p in pts)
        prof, sta = [], 0.0
        for i, p in enumerate(pts):
            if i:
                sta += _dist(pts[i - 1], p)
            if i == 0 or sta > prof[-1][0] + 1e-9:
                prof.append((sta, p[2] if has_z else zmax))
        res.roads.append(dict(name=f"Jalan {j}" if len(roads) > 1 else "Jalan", cl=xy, profile=prof, z_assumed=not has_z))
        if not has_z:
            res.warnings.append(f"Road centerline '{lay}' has no elevation (Z=0): flat EL {zmax:.2f} m used as a placeholder "
                                "-> fill in road elevations before evaluating cover/freeboard.")

    # --- penempatan saluran terhadap jalan
    if res.roads:
        cums = []
        for r in res.roads:
            c = [0.0]
            for i in range(1, len(r["cl"])):
                c.append(c[-1] + _dist(r["cl"][i - 1], r["cl"][i]))
            cums.append(c)

        def locate(p, ri):
            cl, cum = res.roads[ri]["cl"], cums[ri]
            best = None
            for i in range(len(cl) - 1):
                t, d, q = _proj(p, cl[i], cl[i + 1])
                if best is None or d < best[1]:
                    seg = (cl[i + 1][0] - cl[i][0], cl[i + 1][1] - cl[i][1])
                    cross = seg[0] * (p[1] - q[1]) - seg[1] * (p[0] - q[0])
                    best = (cum[i] + t * _dist(cl[i], cl[i + 1]), d, "L" if cross > 0 else "R", seg)
            return best

        crossing = 0
        for cname, c in res.conduits.items():
            mid = c["verts"][len(c["verts"]) // 2] if len(c["verts"]) % 2 else (
                (c["verts"][len(c["verts"]) // 2 - 1][0] + c["verts"][len(c["verts"]) // 2][0]) / 2,
                (c["verts"][len(c["verts"]) // 2 - 1][1] + c["verts"][len(c["verts"]) // 2][1]) / 2)
            cand = [(locate(mid, ri), ri) for ri in range(len(res.roads))]
            (sm, dm, side, seg), ri = min(cand, key=lambda x: x[0][1])
            if dm > opts.road_max_dist:
                continue
            cv = c["verts"]
            vx, vy = cv[-1][0] - cv[0][0], cv[-1][1] - cv[0][1]
            nv, ns = math.hypot(vx, vy), math.hypot(*seg)
            if nv > 0 and ns > 0 and abs(vx * seg[0] + vy * seg[1]) / (nv * ns) < 0.82:   # > ~35 derajat
                crossing += 1
                continue
            su = locate(c["verts"][0], ri)[0]
            sd = locate(c["verts"][-1], ri)[0]
            half = opts.width / 2 + (opts.talud * opts.depth if opts.shape == "TRAPEZOIDAL" else 0)
            res.placements.append(Placement(link=cname, road=res.roads[ri]["name"], sta_up=su, sta_down=sd,
                                            side=side, offset=max(dm - half, 0.0)))
        if crossing:
            res.warnings.append(f"{crossing} channels near a road but not parallel (crossing) -> no section placement "
                                "created; treat as a crossing culvert.")
    return res


# ---------------------------------------------------------------------------------------------
_CLEAR = ["JUNCTIONS", "OUTFALLS", "DIVIDERS", "STORAGE", "CONDUITS", "PUMPS", "ORIFICES", "WEIRS", "OUTLETS",
          "XSECTIONS", "LOSSES", "SUBCATCHMENTS", "SUBAREAS", "INFILTRATION", "COORDINATES", "VERTICES",
          "POLYGONS", "INFLOWS", "DWF", "TAGS"]
_ORDER = ["TITLE", "OPTIONS", "RAINGAGES", "SUBCATCHMENTS", "SUBAREAS", "INFILTRATION", "JUNCTIONS", "OUTFALLS",
          "STORAGE", "CONDUITS", "ORIFICES", "WEIRS", "XSECTIONS", "TIMESERIES", "REPORT", "COORDINATES", "VERTICES", "POLYGONS"]


def _xsection_row(name, o: CadOptions):
    if o.shape == "TRAPEZOIDAL":
        return [name, "TRAPEZOIDAL", f"{o.depth:g}", f"{o.width:g}", f"{o.talud:g}", f"{o.talud:g}", 1]
    if o.shape == "CIRCULAR":
        return [name, "CIRCULAR", f"{o.depth:g}", 0, 0, 0, 1]
    return [name, o.shape, f"{o.depth:g}", f"{o.width:g}", 0, 0, 1]


def to_inp(res: CadResult, base: InpModel | None = None, title: str = "Diimpor dari CAD") -> InpModel:
    o = res.opts
    if base is None:
        m = InpModel()
        m.set_rows("TITLE", [[title]])
        m.set_rows("OPTIONS", [
            ["FLOW_UNITS", "CMS"], ["INFILTRATION", "HORTON"], ["FLOW_ROUTING", "DYNWAVE"], ["LINK_OFFSETS", "DEPTH"],
            ["START_DATE", "01/01/2026"], ["START_TIME", "00:00:00"], ["END_DATE", "01/01/2026"], ["END_TIME", "06:00:00"],
            ["REPORT_START_DATE", "01/01/2026"], ["REPORT_START_TIME", "00:00:00"],
            ["SWEEP_START", "01/01"], ["SWEEP_END", "12/31"], ["WET_STEP", "00:01:00"], ["DRY_STEP", "00:05:00"],
            ["ROUTING_STEP", "0:00:05"], ["REPORT_STEP", "00:05:00"], ["ALLOW_PONDING", "YES"]])
        m.sections["REPORT"] = ["SUBCATCHMENTS ALL", "NODES ALL", "LINKS ALL"]
    else:
        m = base
        for s in _CLEAR:
            m.sections.pop(s, None)

    gages = m.rows("RAINGAGES")
    if gages:
        gage = gages[0][0]
    else:
        gage = "RG1"
        m.set_rows("RAINGAGES", [["RG1", "INTENSITY", "0:05", "1.0", "TIMESERIES", "TS1"]])
        if "TS1" not in {r[0] for r in m.rows("TIMESERIES")}:
            m.sections.setdefault("TIMESERIES", []).extend(["TS1 0:00 0 6:00 0"])
        res.warnings.append("Rainfall: PLACEHOLDER raingage RG1/TS1 created (rain = 0). Enter the design hyetograph in [TIMESERIES].")

    junc = [n for n in res.nodes.values() if n["kind"] == "JUNCTION"]
    outf = [n for n in res.nodes.values() if n["kind"] == "OUTFALL"]
    stor = [n for n in res.nodes.values() if n["kind"] == "STORAGE"]
    m.set_rows("JUNCTIONS", [[n["name"], f"{n['invert']:.3f}", f"{n['max_depth']:.3f}", 0, 0, 0] for n in junc])
    m.set_rows("OUTFALLS", [[n["name"], f"{n['invert']:.3f}", "FREE", "NO"] for n in outf])
    if stor:   # reservoir: luas konstan (FUNCTIONAL A1=A2=0, A0=luas m2)
        m.set_rows("STORAGE", [[n["name"], f"{n['invert']:.3f}", f"{n['max_depth']:.3f}", 0, "FUNCTIONAL", 0, 0,
                                f"{res.reservoirs[n['name']]['area_m2']:.2f}", 0, 0] for n in stor])
    m.set_rows("CONDUITS", [[c, d["frm"], d["to"], f"{d['length']:.3f}", f"{o.roughness:g}", 0, 0, 0, 0]
                            for c, d in res.conduits.items()])
    xs = [_xsection_row(c, o) for c in res.conduits]
    crest = max(o.res_depth - o.overflow_freeboard, 0.0)
    ors = [(n, d) for n, d in res.structures.items() if d["type"] == "ORIFICE"]
    wrs = [(n, d) for n, d in res.structures.items() if d["type"] == "WEIR"]
    if ors:
        m.set_rows("ORIFICES", [[n, d["frm"], d["to"], "SIDE", 0, f"{o.orifice_cd:g}", "NO", 0] for n, d in ors])
        xs += [[n, "CIRCULAR", f"{o.orifice_dia:g}", 0, 0, 0] for n, _ in ors]
    if wrs:
        m.set_rows("WEIRS", [[n, d["frm"], d["to"], "TRANSVERSE", f"{crest:.3f}", f"{o.weir_cd:g}", "NO", 0, 0, "YES"]
                             for n, d in wrs])
        xs += [[n, "RECT_OPEN", f"{max(o.res_depth - crest, 0.3) + 0.5:.2f}", f"{o.weir_length:g}", 0, 0] for n, _ in wrs]
    m.set_rows("XSECTIONS", xs)
    m.set_rows("COORDINATES", [[n["name"], f"{n['x']:.3f}", f"{n['y']:.3f}"] for n in res.nodes.values()])
    vert = []
    for c, d in {**res.conduits, **res.structures}.items():
        for x, y in d["verts"][1:-1]:
            vert.append([c, f"{x:.3f}", f"{y:.3f}"])
    if vert:
        m.set_rows("VERTICES", vert)
    if res.catchments:
        m.set_rows("SUBCATCHMENTS", [[s, gage, d["outlet"], f"{d['area_ha']:.4f}", f"{d['imperv']:g}",
                                      f"{d['width']:.2f}", f"{d['slope']:g}", 0] for s, d in res.catchments.items()])
        m.set_rows("SUBAREAS", [[s, 0.013, 0.15, 1.5, 5, 25, "OUTLET"] for s in res.catchments])
        m.set_rows("INFILTRATION", [[s, 50, 5, 4, 7, 0] for s in res.catchments])
        m.set_rows("POLYGONS", [[s, f"{x:.3f}", f"{y:.3f}"] for s, d in res.catchments.items() for x, y in d["poly"]])
    if res.catchments and getattr(o, "catch_collectors", True):
        from . import roles as _RL
        out = _RL.make_all_catchment_outlets(m)
        bad = [f"{s}: {d['error']}" for s, d in out if "error" in d]
        res.warnings.append(f"{len(out) - len(bad)} catchments discharge into CO_ collector junctions on the nearest channel (no extra pipes)."
                            + (" Not connected: " + "; ".join(bad) if bad else ""))
    if m.nodes():
        from . import roles as _RL
        _RL.classify_nodes(m)
    # urutan section kanonik (yang tak dikenal tetap di belakang)
    ordered = {k: m.sections[k] for k in _ORDER if k in m.sections}
    ordered.update({k: v for k, v in m.sections.items() if k not in ordered})
    m.sections = ordered
    return m


def to_road_project(res: CadResult, old: RoadProject | None = None) -> RoadProject:
    p = RoadProject()
    if old:
        p.min_cover, p.min_freeboard = old.min_cover, old.min_freeboard
    for r in res.roads:
        p.roads[r["name"]] = Road(name=r["name"], profile=r["profile"], half_width_left=res.opts.road_half_width,
                                  half_width_right=res.opts.road_half_width, centerline=[list(q) for q in r["cl"]])
    for pl in res.placements:
        p.placements[pl.link] = pl
    return p


# ---------------------------------------------------------------------------------------------
def save_site(path: str, res: "CadResult"):
    """Geometri tambahan yang tidak punya tempat di .inp (poligon reservoir) -> <nama>.site.json."""
    import json
    json.dump({"reservoirs": {n: dict(poly=[list(p) for p in r["poly"]], area_m2=r["area_m2"], depth=r["depth"])
                              for n, r in res.reservoirs.items()}}, open(path, "w", encoding="utf-8"), indent=1)


def load_site(path: str) -> dict:
    import json, os
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}


def main(argv=None):
    """CLI: python -m swmmstudio.core.cad gambar.dxf keluaran.inp [--tol 0.5] [--slope 0.003]"""
    import argparse
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("cad"); ap.add_argument("out_inp")
    ap.add_argument("--tol", type=float, default=0.5); ap.add_argument("--slope", type=float, default=0.003)
    ap.add_argument("--scale", type=float, default=None)
    a = ap.parse_args(argv)
    roles = guess_roles(a.cad)
    print("Peran layer:", roles)
    res = read_cad(a.cad, roles, CadOptions(tol=a.tol, slope=a.slope, scale=a.scale))
    m = to_inp(res)
    m.save(a.out_inp)
    if res.reservoirs:
        save_site(a.out_inp.rsplit(".", 1)[0] + ".site.json", res)
    rp = to_road_project(res)
    if rp.roads:
        rp.save(a.out_inp.rsplit(".", 1)[0] + ".road.json")
    print(res.summary())
    for w in res.warnings:
        print(" !", w)


if __name__ == "__main__":
    main()
