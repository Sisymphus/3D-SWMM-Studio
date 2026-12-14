"""Referensi masterplan kawasan (DXF besar): elevasi rencana jalan/grading, area hijau, as jalan.

Hanya mengambil data dalam bbox model, lalu di-cache ke JSON supaya DXF 100+ MB tidak dibaca ulang.
Elevasi ground = interpolasi IDW dari label elevasi jalan (AR-JALAN ASPAL ELEVASI) dan grading
(00-GRADING ELEVASI 2). Label di layer SLOPE EL.1 adalah elevasi kaki/puncak lereng (bukan muka tanah
di titik itu) sehingga TIDAK dipakai untuk elevasi tanah; hanya disimpan sebagai referensi.
"""
from __future__ import annotations
import json, math, os, re
from dataclasses import dataclass, field

ROAD_LAYERS = ["AR-JALAN ASPAL ELEVASI"]
GRADE_LAYERS = ["00-GRADING ELEVASI 2"]
GREEN_LAYERS = ["1_PENGHIJAUAN"]


@dataclass
class MasterPlan:
    road_pts: list = field(default_factory=list)    # [x, y, z]
    grade_pts: list = field(default_factory=list)
    slope_pts: list = field(default_factory=list)
    green: list = field(default_factory=list)       # [[(x,y)...], ...]
    road_cl: list = field(default_factory=list)     # as jalan
    asphalt: list = field(default_factory=list)     # [[closed, [(x,y)...]], ...] tepi perkerasan aspal
    bbox: tuple = ()

    def ground_at(self, x: float, y: float, radius: float = 120.0, k: int = 3, use_grade: bool = True):
        """(z, jarak_label_terdekat) atau (None, jarak) bila tak ada label dalam radius."""
        pts = self.road_pts + (self.grade_pts if use_grade else [])
        ds = sorted((math.hypot(x - p[0], y - p[1]), p[2]) for p in pts)
        near = [d for d in ds[:k] if d[0] <= radius]
        if not near:
            return None, (ds[0][0] if ds else float("inf"))
        if near[0][0] < 1.0:
            return near[0][1], near[0][0]
        w = [1 / d ** 2 for d, _ in near]
        return sum(wi * z for wi, (_, z) in zip(w, near)) / sum(w), near[0][0]

    def save(self, path):
        json.dump(self.__dict__, open(path, "w"))

    @classmethod
    def load_cache(cls, path):
        d = json.load(open(path)); d["bbox"] = tuple(d.get("bbox", ())); return cls(**d)


def _num(t):
    m = re.search(r"[-+]?\d+(\.\d+)?", t); return float(m.group()) if m else None


def read_masterplan(dxf_path: str, bbox: tuple, cache: str | None = None) -> MasterPlan:
    if cache and os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(dxf_path):
        return MasterPlan.load_cache(cache)
    import ezdxf
    doc = ezdxf.readfile(dxf_path); ms = doc.modelspace(); mp = MasterPlan(bbox=bbox)
    inb = lambda x, y: bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]
    def texts(layers):
        out = []
        for l in layers:
            for e in ms.query(f'*[layer=="{l}"]'):
                if e.dxftype() in ("TEXT", "MTEXT"):
                    t = e.dxf.text if e.dxftype() == "TEXT" else e.plain_text(); v = _num(t); p = e.dxf.insert
                    if v is not None and inb(p.x, p.y) and abs(v) < 1000: out.append([p.x, p.y, v])
        return out
    mp.road_pts = [p for p in texts(ROAD_LAYERS) if p[2] > 1.0]       # buang label non-elevasi (mis. 0.62)
    mp.grade_pts = texts(GRADE_LAYERS); mp.slope_pts = texts(["SLOPE EL.1"])
    for l in GREEN_LAYERS:
        for e in ms.query(f'LWPOLYLINE[layer=="{l}"]'):
            P = [tuple(p) for p in e.get_points("xy")]
            if e.closed and len(P) > 2 and any(inb(*q) for q in P): mp.green.append(P)
    for e in ms.query('LWPOLYLINE[layer=="Jalan As 1"]'):
        P = [tuple(p) for p in e.get_points("xy")]
        if any(inb(*q) for q in P): mp.road_cl.append(P)
    for e in ms.query('*[layer=="AR-JALAN ASPAL"]'):
        try:
            if e.dxftype() == "LWPOLYLINE": P = [tuple(q) for q in e.get_points("xy")]; cl = bool(e.closed)
            elif e.dxftype() == "LINE": P = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]; cl = False
            elif e.dxftype() == "ARC": P = [(v.x, v.y) for v in e.flattening(0.3)]; cl = False
            else: continue
        except Exception:
            continue
        if len(P) > 1 and any(inb(*q) for q in P): mp.asphalt.append([cl, P])
    if cache: mp.save(cache)
    return mp


def model_bbox(inp, margin=400.0):
    n = inp.nodes().values()
    return (min(v.x for v in n) - margin, min(v.y for v in n) - margin, max(v.x for v in n) + margin, max(v.y for v in n) + margin)


def ground_report(inp, mp: MasterPlan, h_min: float = 0.6):
    """Bandingkan invert node dengan elevasi tanah referensi masterplan."""
    rows = []
    for k, n in inp.nodes().items():
        z, d = mp.ground_at(n.x, n.y)
        rows.append({"node": k, "kind": n.kind, "invert": round(n.invert, 3), "ground_ref": None if z is None else round(z, 2),
                     "jarak_label_m": round(d), "galian_tersedia": None if z is None else round(z - n.invert, 2),
                     "max_depth": n.max_depth, "status": "tak ada label" if z is None else
                     ("INVERT DI ATAS TANAH" if z - n.invert < 0 else "dangkal (< %.1f m)" % h_min if z - n.invert < h_min else "ok")})
    return rows


def apply_landuse(inp, mp: MasterPlan, built_imperv: float = 80.0, keep_storage_catch: bool = True) -> list:
    """%Imperv tiap subcatchment = built_imperv x (1 - fraksi hijau dari layer 1_PENGHIJAUAN). Catchment reservoir tetap."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    green = unary_union([Polygon(P).buffer(0) for P in mp.green if len(P) > 2]) if mp.green else None
    polys = {}
    for r in inp.rows("POLYGONS"): polys.setdefault(r[0], []).append((float(r[1]), float(r[2])))
    nodes = inp.nodes(); out = []
    def fn(r):
        P = polys.get(r[0])
        if not P or len(P) < 3 or (keep_storage_catch and nodes.get(r[2]) and nodes[r[2]].kind == "STORAGE"): return None
        poly = Polygon(P).buffer(0)
        if poly.area <= 0: return None
        g = poly.intersection(green).area / poly.area if green is not None else 0.0
        new = round(built_imperv * (1 - g), 1); out.append({"subcatchment": r[0], "hijau_%": round(100 * g, 1), "imperv_lama": r[4], "imperv_baru": new})
        r[4] = str(new); return r
    inp.update_rows("SUBCATCHMENTS", fn)
    return out
