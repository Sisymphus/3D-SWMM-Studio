"""Solid 3D precast (OpenCASCADE, paket `cadquery-ocp`) + ekspor STEP berwarna.
Geometri: tiap unit precast = U terbuka (dinding t) di sepanjang polyline saluran, dasar mengikuti invert, tinggi dinding = max(tinggi model, tinggi kebutuhan sampai top).
Unit paralel (nb) disusun berdampingan. Node = bak (kotak berongga), outfall = blok, reservoir = tangki dari poligonnya.
Warna STEP: abu-abu beton, atau hasil run (hijau < 0.8, oranye 0.8-1.0, merah >= 1.0 / banjir). Opsional: tanpa OCP fungsi ini memberi pesan jelas."""
from __future__ import annotations
import math

WALL = 0.15


class SolidError(RuntimeError):
    pass


def _ocp():
    try:
        import OCP
        return OCP
    except ImportError as e:
        raise SolidError("STEP / solid export needs the 'cadquery-ocp' package (pip install cadquery-ocp).") from e


def channel_specs(inp, road=None, extra=0.15):
    """Data geometri per saluran (tanpa OCP, bisa diuji): polyline 3D dasar, jumlah unit, lebar unit, tinggi dinding."""
    from .reservoir import virtual_links
    from . import precast as PC
    from .design import link_barrels
    nodes, cond = inp.nodes(), inp.conduits(); bar = link_barrels(inp); virt = virtual_links(inp)
    verts = {}
    for r in inp.rows("VERTICES"): verts.setdefault(r[0], []).append((float(r[1]), float(r[2])))
    elev = str(inp.option("LINK_OFFSETS", "DEPTH")).upper() == "ELEVATION"
    out = []
    for name, c in cond.items():
        if name in virt or c.from_node not in nodes or c.to_node not in nodes: continue
        a, b = nodes[c.from_node], nodes[c.to_node]
        za = c.in_offset if elev and c.in_offset else a.invert + c.in_offset; zb = c.out_offset if elev and c.out_offset else b.invert + c.out_offset
        pts = [(a.x, a.y)] + verts.get(name, []) + [(b.x, b.y)]
        seg = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]; L = sum(seg) or 1.0
        cum = [0.0]
        for s_ in seg: cum.append(cum[-1] + s_)
        P3 = [(x, y, za + (zb - za) * cum[i] / L) for i, (x, y) in enumerate(pts)]
        H_req = None
        if road is not None and c.shape.upper() == "RECT_OPEN":
            try: H_req = PC.required_height(inp, road, c, nodes, extra)[0]
            except Exception: H_req = None
        hw = max(c.depth, H_req) if H_req is not None else c.depth
        m = PC.match(c.width)
        out.append(dict(name=name, shape=c.shape, P3=P3, nb=bar.get(name, 1), B=c.width, H_model=c.depth, H_wall=hw, type=m[0] if m else "custom", t=_wall_t(road, name, c.width), up=c.from_node, dn=c.to_node))
    return out


def _lat(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; d = math.hypot(dx, dy) or 1.0
    return (-dy / d, dx / d)


def _ring(O, p, lat, u0, u1, v0, v1):
    from OCP.gp import gp_Pnt
    pts = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return [gp_Pnt(p[0] + lat[0] * u, p[1] + lat[1] * u, p[2] + v) for u, v in pts]


def _loft(O, ring_a, ring_b):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    ts = BRepOffsetAPI_ThruSections(True, True)
    for ring in (ring_a, ring_b):
        mp = BRepBuilderAPI_MakePolygon()
        for q in ring: mp.Add(q)
        mp.Close(); ts.AddWire(mp.Wire())
    ts.Build(); return ts.Shape()


def _wall_t(road, name, width):
    """Tebal dinding model 3D = rata-rata tirus dari profil saluran (core.section), default WALL."""
    if road is None or name not in getattr(road, 'sections', {}): return WALL
    from . import section as SC
    x = SC.get(road, name, width); return (x.t_wall + (x.t_top or x.t_wall)) / 2


def _u_segment(O, A, Bp, off, B, H, t=WALL):
    """Satu ruas U terbuka dari A ke Bp (titik dasar 3D, di sumbu), digeser lateral 'off'."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    lat = _lat(A, Bp); d = math.hypot(Bp[0] - A[0], Bp[1] - A[1])
    if d < 1e-6: return None
    ext = 0.02; ux, uy = (Bp[0] - A[0]) / d, (Bp[1] - A[1]) / d; sl = (Bp[2] - A[2]) / d
    A2 = (A[0] - ux * ext, A[1] - uy * ext, A[2] - sl * ext); B2 = (Bp[0] + ux * ext, Bp[1] + uy * ext, Bp[2] + sl * ext)
    hw = B / 2 + t
    outer = _loft(O, _ring(O, A, lat, off - hw, off + hw, -t, H), _ring(O, Bp, lat, off - hw, off + hw, -t, H))
    inner = _loft(O, _ring(O, A2, lat, off - B / 2, off + B / 2, 0.0, H + 1.0), _ring(O, B2, lat, off - B / 2, off + B / 2, 0.0, H + 1.0))
    return BRepAlgoAPI_Cut(outer, inner).Shape()


def _prism(O, poly, z0, z1):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec
    mp = BRepBuilderAPI_MakePolygon()
    for x, y in poly: mp.Add(gp_Pnt(x, y, z0))
    mp.Close(); return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(mp.Wire()).Face(), gp_Vec(0, 0, z1 - z0)).Shape()


def _box_open(O, cx, cy, w, z0, z1, t=WALL):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    sq = lambda ww: [(cx - ww / 2, cy - ww / 2), (cx + ww / 2, cy - ww / 2), (cx + ww / 2, cy + ww / 2), (cx - ww / 2, cy + ww / 2)]
    return BRepAlgoAPI_Cut(_prism(O, sq(w), z0 - t, z1), _prism(O, sq(max(w - 2 * t, 0.1)), z0, z1 + 1.0)).Shape()


def _tank(O, poly, z0, z1, t=0.3):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffset
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec
    outer = _prism(O, poly, z0 - t, z1)
    try:
        mp = BRepBuilderAPI_MakePolygon()
        for x, y in poly: mp.Add(gp_Pnt(x, y, z0))
        mp.Close(); mo = BRepOffsetAPI_MakeOffset(BRepBuilderAPI_MakeFace(mp.Wire()).Face(), -t) if False else None
        from OCP.GeomAbs import GeomAbs_Intersection
        mo = BRepOffsetAPI_MakeOffset(mp.Wire(), GeomAbs_Intersection); mo.Perform(-t)
        face = BRepBuilderAPI_MakeFace(mo.Shape()).Face()
        inner = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, z1 - z0 + 1.0)).Shape()
        return BRepAlgoAPI_Cut(outer, inner).Shape()
    except Exception:
        return outer


def build(inp, road=None, res=None, extra=0.15, shift=True, progress=None):
    """-> (list[(name, kind, class_or_None, shape)], origin). class: 0 OK, 1 near, 2 over, 3 banjir."""
    O = _ocp(); nodes = inp.nodes()
    if not nodes: raise SolidError("The model has no nodes.")
    xs = [n.x for n in nodes.values()]; ys = [n.y for n in nodes.values()]
    ox, oy = (math.floor(min(xs) / 100) * 100, math.floor(min(ys) / 100) * 100) if shift else (0.0, 0.0)
    cls, flooded = {}, set()
    if res is not None:
        from . import problems as PR
        npb, lpb = PR.analyze(inp, res, nodes, inp.conduits()); flooded = {p.name for p in npb}; cls = {p.name: p.cls for p in lpb}
    items = []; specs = channel_specs(inp, road, extra); maxw = {}
    for s in specs:
        tw = s["nb"] * (s["B"] + 2 * s["t"])
        for e in (s["up"], s["dn"]): maxw[e] = max(maxw.get(e, 0.0), tw)
    polys = {}
    for r in inp.rows("POLYGONS"): polys.setdefault(r[0], []).append((float(r[1]) - ox, float(r[2]) - oy))
    for i, s in enumerate(specs):
        P = [(x - ox, y - oy, z) for x, y, z in s["P3"]]; nb, B, H, tw_ = s["nb"], s["B"], s["H_wall"], s["t"]; parts = []
        if s["shape"].upper() == "RECT_OPEN":
            for k in range(nb):
                off = (k - (nb - 1) / 2) * (B + 2 * tw_)
                for j in range(len(P) - 1):
                    sh = _u_segment(O, P[j], P[j + 1], off, B, H, tw_)
                    if sh is not None: parts.append(sh)
        else:        # bentuk lain: sebagai U persegi dengan lebar efektif (tidak ada precast katalognya)
            W = B if s["shape"].upper() != "CIRCULAR" else H
            for j in range(len(P) - 1):
                sh = _u_segment(O, P[j], P[j + 1], 0.0, W, H, tw_)
                if sh is not None: parts.append(sh)
        for sh in parts: items.append((s["name"], "channel", cls.get(s["name"]), sh))
        if progress and i % 25 == 0: progress(i, len(specs))
    for name, n in nodes.items():
        z = n.invert; h = max(n.max_depth, 0.3)
        if n.kind == "STORAGE":
            poly = polys.get("S_" + name) or polys.get(name)
            if not poly:
                from .edit import storage_info
                a = (storage_info(inp, name) or {}).get("area") or 400.0; hh = math.sqrt(a) / 2; poly = [(n.x - ox - hh, n.y - oy - hh), (n.x - ox + hh, n.y - oy - hh), (n.x - ox + hh, n.y - oy + hh), (n.x - ox - hh, n.y - oy + hh)]
            items.append((name, "reservoir", None, _tank(O, poly, z, z + h)))
        elif n.kind == "OUTFALL":
            items.append((name, "outfall", None, _box_open(O, n.x - ox, n.y - oy, max(maxw.get(name, 1.0), 1.0), z, z + 0.8)))
        else:
            items.append((name, "chamber", 3 if name in flooded else None, _box_open(O, n.x - ox, n.y - oy, max(maxw.get(name, 0.0), 1.0), z, z + h)))
    return items, (ox, oy)


_COL = {None: (0.69, 0.71, 0.73), 0: (0.37, 0.67, 0.41), 1: (0.94, 0.67, 0.20), 2: (0.84, 0.24, 0.22), 3: (0.84, 0.24, 0.22)}
_KCOL = {"reservoir": (0.45, 0.62, 0.80), "outfall": (0.80, 0.30, 0.25)}


def export_step(inp, path, road=None, res=None, extra=0.15, progress=None) -> dict:
    """Tulis STEP (AP214, berwarna + nama per elemen). -> ringkasan."""
    O = _ocp(); items, org = build(inp, road, res, extra, progress=progress)
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.TDataStd import TDataStd_Name
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.XCAFDoc import XCAFDoc_ColorGen
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    app = XCAFApp_Application.GetApplication_s(); doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf")); app.NewDocument(TCollection_ExtendedString("MDTV-XCAF"), doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()); ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    for name, kind, c, sh in items:
        lab = st.AddShape(sh, False); TDataStd_Name.Set_s(lab, TCollection_ExtendedString(f"{kind}:{name}"))
        r, g, b = _COL.get(c) if c is not None or kind in ("channel", "chamber") else _KCOL.get(kind, _COL[None])
        ct.SetColor(lab, Quantity_Color(r, g, b, Quantity_TOC_RGB), XCAFDoc_ColorGen)
    w = STEPCAFControl_Writer(); w.SetColorMode(True); w.SetNameMode(True); w.Transfer(doc, STEPControl_AsIs); ok = w.Write(path)
    if not ok: raise SolidError("STEP write failed.")
    from collections import Counter
    return dict(path=path, solids=len(items), by_kind=dict(Counter(k for _, k, _, _ in items)), origin_shift=org)
