"""Jembatan BIM: export model drainase ke IFC4 (Revit/Navisworks/BIMcollab), baca balik parameter IFC, footprint IFC -> backdrop, JSON/CSV.

Pemetaan elemen
  Junction      -> IfcDistributionChamberElement (MANHOLE)   kotak bak kontrol, alas = invert - tebal dasar
  Outfall       -> IfcFlowTerminal (ObjectType OUTFALL)
  Reservoir     -> IfcTank (BASIN)                           poligon S_RES, dasar = elevasi dasar, tinggi = TWL - dasar
  Saluran       -> IfcPipeSegment (GUTTER = terbuka, CULVERT = tertutup/bulat)  profil U / hollow, disapu dari invert hulu ke hilir (3D, ikut slope)
  Catchment     -> IfcGeographicElement                      poligon tipis
Tiap elemen membawa pset 'SWMMStudio_*' (ID, elevasi, ukuran, hasil simulasi bila ada) + material beton.
Koordinat digeser ke dekat origin (praktik Revit) dan dicatat di IfcMapConversion.
Butuh paket `ifcopenshell` (opsional; hanya fitur BIM yang butuh).
"""
from __future__ import annotations
import csv, json, math
import numpy as np

WALL = 0.15


class BimError(RuntimeError):
    pass


class _Api:
    """api.<modul>.<fungsi>(...) -> ifcopenshell.api.<modul>.<fungsi> (impor submodul malas; kompatibel 0.7-0.9)."""
    def __getattr__(self, mod):
        import importlib
        m = importlib.import_module(f"ifcopenshell.api.{mod}")
        return m


def _ifc():
    try:
        import ifcopenshell  # noqa
        return ifcopenshell
    except ImportError as e:
        raise BimError("The BIM features need the 'ifcopenshell' package (pip install ifcopenshell).") from e


# ------------------------------------------------------------------ util model
def _bed(inp, c, nodes, end):
    """Elevasi dasar saluran di ujung 'up'/'dn' (mendukung LINK_OFFSETS DEPTH/ELEVATION)."""
    n = nodes[c.from_node if end == "up" else c.to_node]; off = c.in_offset if end == "up" else c.out_offset
    return (off if str(inp.option("LINK_OFFSETS", "DEPTH")).upper() == "ELEVATION" and off else n.invert + off)


def _clear_w(c):
    if c.shape == "TRAPEZOIDAL": return c.width + sum(c.side_slopes) * c.depth
    return c.width if c.shape != "CIRCULAR" else c.depth


def _frame(d):
    """Matriks 3x3 kolom (X,Y,Z): Z = arah d, X horizontal, Y 'atas'."""
    z = np.array(d, float); z /= np.linalg.norm(z)
    x = np.cross([0, 0, 1.0], z)
    if np.linalg.norm(x) < 1e-9: x = np.array([1.0, 0, 0])
    x /= np.linalg.norm(x); y = np.cross(z, x)
    return np.column_stack([x, y, z])


def _mat(R, p):
    M = np.eye(4); M[:3, :3] = R; M[:3, 3] = p; return M


def hull(pts):
    pts = sorted(set(map(tuple, pts)))
    if len(pts) < 3: return pts
    cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


# ------------------------------------------------------------------ EXPORT IFC
def export_ifc(inp, path, site=None, res=None, project="Drainage network", shift=True, wall=WALL, chamber_min=1.0, road=None) -> dict:
    ifc = _ifc(); api = _Api()
    nodes, cond = inp.nodes(), inp.conduits()
    if not nodes: raise BimError("The model has no nodes to export.")
    f = api.project.create_file(version="IFC4")
    proj = api.root.create_entity(f, ifc_class="IfcProject", name=project)
    api.unit.assign_unit(f, length={"is_metric": True, "raw": "METERS"}, area={"is_metric": True, "raw": "SQUARE_METERS"}, volume={"is_metric": True, "raw": "CUBIC_METERS"})
    model = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=model)
    st = api.root.create_entity(f, ifc_class="IfcSite", name="Site"); bld = api.root.create_entity(f, ifc_class="IfcBuilding", name="Drainage")
    lvl = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="Level 0")
    api.aggregate.assign_object(f, products=[st], relating_object=proj); api.aggregate.assign_object(f, products=[bld], relating_object=st)
    api.aggregate.assign_object(f, products=[lvl], relating_object=bld)
    xs = [n.x for n in nodes.values()]; ys = [n.y for n in nodes.values()]
    ox, oy = (math.floor(min(xs) / 100) * 100, math.floor(min(ys) / 100) * 100) if shift else (0.0, 0.0)
    if shift:
        try:
            api.georeference.add_georeferencing(f)
            api.georeference.edit_georeferencing(f, projected_crs={"Name": "LOCAL", "MapUnit": f.by_type("IfcSIUnit")[0] if False else None} if False else {"Name": "LOCAL"},
                                                 coordinate_operation={"Eastings": ox, "Northings": oy, "OrthogonalHeight": 0.0, "XAxisAbscissa": 1.0, "XAxisOrdinate": 0.0, "Scale": 1.0})
        except Exception:
            pass
    concrete = api.material.add_material(f, name="Concrete")
    made = []

    def place(el, M, rep):
        api.geometry.edit_object_placement(f, el, matrix=M, is_si=True)
        api.geometry.assign_representation(f, el, rep); made.append(el)

    def solid(profile, depth, pos=None):
        pos = pos or f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
        s = f.createIfcExtrudedAreaSolid(profile, pos, f.createIfcDirection((0.0, 0.0, 1.0)), float(depth))
        return f.createIfcShapeRepresentation(body, "Body", "SweptSolid", [s])

    def poly_profile(pts, name=None):
        pl = f.createIfcPolyline([f.createIfcCartesianPoint((float(a), float(b))) for a, b in pts + [pts[0]]])
        return f.createIfcArbitraryClosedProfileDef("AREA", name, pl)

    def props(el, setname, d):
        ps = api.pset.add_pset(f, product=el, name=setname)
        api.pset.edit_pset(f, pset=ps, properties={k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items() if v is not None})

    def mat(el): api.material.assign_material(f, products=[el], material=concrete)

    # ---- hasil simulasi (opsional)
    def nres(n):
        if res is None or n not in res.node_names: return {}
        i = res.node_names.index(n); return {"Result_MaxDepth_m": res.node_depth_max[i], "Result_MaxHGL_m": res.node_head_max[i], "Result_MaxOverflow": res.node_overflow_max[i]}

    def lres(n):
        if res is None or n not in res.link_names: return {}
        i = res.link_names.index(n); qf = res.link_fullflow[i]
        return {"Result_MaxFlow": res.link_flow_max[i], "Result_MaxVelocity_ms": res.link_vel_max[i], "Result_FullFlow": qf, "Result_MaxQoverQfull": (res.link_flow_max[i] / qf if qf else None)}

    # ---- node
    maxw = {k: 0.0 for k in nodes}
    for c in cond.values():
        for e in (c.from_node, c.to_node):
            if e in maxw: maxw[e] = max(maxw[e], _clear_w(c))
    ports, elem = {}, {}
    polys = (site or {}).get("reservoirs", {})
    for name, n in nodes.items():
        P = np.array([n.x - ox, n.y - oy, n.invert])
        if n.kind == "STORAGE":
            from .edit import storage_info
            si = storage_info(inp, name) or {}
            pts = [(p[0] - ox - P[0], p[1] - oy - P[1]) for p in polys[name]["poly"]] if name in polys else None
            if not pts:
                a = si.get("area") or 400.0; h = math.sqrt(a) / 2; pts = [(-h, -h), (h, -h), (h, h), (-h, h)]
            el = api.root.create_entity(f, ifc_class="IfcTank", name=name, predefined_type="BASIN")
            place(el, _mat(np.eye(3), P), solid(poly_profile(pts), max(n.max_depth, 0.1)))
            props(el, "SWMMStudio_Reservoir", {"BedElevation_m": n.invert, "DesignTopWaterLevel_m": n.invert + n.max_depth, "Depth_m": n.max_depth,
                                              "SurfaceArea_m2": si.get("area"), "StorageVolume_m3": si.get("volume"), **nres(name)})
        elif n.kind == "OUTFALL":
            w = max(maxw[name] + 2 * wall, 1.0)
            el = api.root.create_entity(f, ifc_class="IfcFlowTerminal", name=name); el.ObjectType = "OUTFALL"
            place(el, _mat(np.eye(3), P + [0, 0, -wall]), solid(poly_profile([(-w / 2, -w / 2), (w / 2, -w / 2), (w / 2, w / 2), (-w / 2, w / 2)]), 1.0))
            props(el, "SWMMStudio_Node", {"Kind": "OUTFALL", "InvertElevation_m": n.invert, **nres(name)})
        else:
            w = max(maxw[name] + 2 * wall, chamber_min)
            el = api.root.create_entity(f, ifc_class="IfcDistributionChamberElement", name=name, predefined_type="MANHOLE")
            place(el, _mat(np.eye(3), P + [0, 0, -wall]), solid(poly_profile([(-w / 2, -w / 2), (w / 2, -w / 2), (w / 2, w / 2), (-w / 2, w / 2)]), max(n.max_depth, 0.3) + wall))
            props(el, "SWMMStudio_Node", {"Kind": "JUNCTION", "InvertElevation_m": n.invert, "MaxDepth_m": n.max_depth, "RimElevation_m": n.invert + n.max_depth, **nres(name)})
        mat(el); elem[name] = el
    # ---- saluran (unit precast paralel + tinggi dinding sampai top; link port reservoir tidak diekspor)
    from .reservoir import virtual_links
    from . import precast as PC
    virt = virtual_links(inp); spec = {}
    try:
        from .solids import channel_specs
        spec = {sp["name"]: sp for sp in channel_specs(inp, road)}
    except Exception:
        pass
    for name, c in cond.items():
        if name in virt: continue
        a, b = nodes.get(c.from_node), nodes.get(c.to_node)
        if not a or not b: continue
        za, zb = _bed(inp, c, nodes, "up"), _bed(inp, c, nodes, "dn")
        pa0 = np.array([a.x - ox, a.y - oy, za]); pb0 = np.array([b.x - ox, b.y - oy, zb]); d = pb0 - pa0; L = float(np.linalg.norm(d))
        if L < 1e-6: continue
        sp = spec.get(name, {}); nb = int(sp.get("nb", 1)); H = max(float(sp.get("H_wall", c.depth)), c.depth); W = c.width; m = PC.match(W)
        if road is not None and name in getattr(road, 'sections', {}):
            from . import section as SC; _x = SC.get(road, name, W); t = (_x.t_wall + (_x.t_top or _x.t_wall)) / 2
        else: t = wall
        hor = np.array([-(pb0[1] - pa0[1]), pb0[0] - pa0[0], 0.0]); hor = hor / (np.linalg.norm(hor) or 1.0)
        for k in range(nb):
            off = (k - (nb - 1) / 2) * (W + 2 * t); pa = pa0 + hor * off; pb = pb0 + hor * off
            if c.shape == "CIRCULAR":
                prof = f.createIfcCircleHollowProfileDef("AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, H / 2))), float(H / 2 + t), float(t)); ifc_t = "CULVERT"
            elif c.shape == "RECT_CLOSED":
                prof = f.createIfcRectangleHollowProfileDef("AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, H / 2))), float(W + 2 * t), float(H + 2 * t), float(t)); ifc_t = "CULVERT"
            else:
                z = (c.side_slopes[0] if c.shape == "TRAPEZOIDAL" else 0.0); B = W; T = B / 2 + z * H
                prof = poly_profile([(-(B / 2 + t), -t), (B / 2 + t, -t), (T + t, H), (T, H), (B / 2, 0), (-B / 2, 0), (-T, H), (-(T + t), H)]); ifc_t = "GUTTER"
            nm_ = name if nb == 1 else f"{name}-{k + 1}"
            el = api.root.create_entity(f, ifc_class="IfcPipeSegment", name=nm_, predefined_type=ifc_t)
            place(el, _mat(_frame(d), pa), solid(prof, L))
            props(el, "SWMMStudio_Link", {"Channel": name, "From": c.from_node, "To": c.to_node, "Shape": c.shape, "Height_m": c.depth, "Width_m": W, "SideSlope_HV": (c.side_slopes[0] if c.shape == "TRAPEZOIDAL" else None),
                                           "Length_m": c.length, "Manning_n": c.roughness, "InvertUp_m": za, "InvertDown_m": zb, "Slope_pct": (za - zb) / max(c.length, 1e-6) * 100,
                                           "OffsetUp_m": c.in_offset, "OffsetDown_m": c.out_offset, **lres(name)})
            if c.shape == "RECT_OPEN":
                props(el, "SWMMStudio_Precast", {"Type": m[0] if m else "custom", "ParallelUnits": nb, "UnitIndex": k + 1, "UnitWidth_m": W, "ModelHeight_m": c.depth, "WallHeight_m": H,
                                                 "AddedHeight_m": max(0.0, H - (m[2] if m else c.depth)), "CutHeight_m": max(0.0, (m[2] - c.depth) if m else 0.0)})
            mat(el); elem.setdefault(name, el)
            try:    # konektivitas: port di tiap ujung ke elemen node
                for node_name in (c.from_node, c.to_node):
                    p1 = api.system.add_port(f, element=el); p2 = api.system.add_port(f, element=elem[node_name])
                    api.system.connect_port(f, port1=p1, port2=p2, direction="SOURCE" if node_name == c.from_node else "SINK")
            except Exception:
                pass
    # ---- catchment
    ncatch = 0
    pl = {}
    for r in inp.rows("POLYGONS"): pl.setdefault(r[0], []).append((float(r[1]), float(r[2])))
    for r in inp.rows("SUBCATCHMENTS"):
        pts = pl.get(r[0]); out = nodes.get(r[2])
        if not pts or len(pts) < 3 or not out: continue
        c0 = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)); z0 = out.invert + out.max_depth
        el = api.root.create_entity(f, ifc_class="IfcGeographicElement", name=r[0], predefined_type="TERRAIN")
        place(el, _mat(np.eye(3), np.array([c0[0] - ox, c0[1] - oy, z0])), solid(poly_profile([(p[0] - c0[0], p[1] - c0[1]) for p in pts]), 0.05))
        props(el, "SWMMStudio_Catchment", {"Outlet": r[2], "Area_ha": float(r[3]), "Impervious_pct": float(r[4]), "Width_m": float(r[5]), "Slope_pct": float(r[6])}); ncatch += 1
    api.spatial.assign_container(f, products=made, relating_structure=lvl)
    f.write(path)
    return {"nodes": len(nodes), "channels": len(cond), "catchments": ncatch, "origin_shift": (ox, oy), "path": path}


# ------------------------------------------------------------------ BACA PARAMETER BALIK
def read_ifc_params(path) -> dict:
    """{nama: {pset-key: nilai}} untuk semua elemen yang membawa pset SWMMStudio_* (hasil export kita, mungkin sudah diedit di Revit)."""
    ifc = _ifc(); import ifcopenshell.util.element as ue
    f = ifc.open(path); out = {}
    for el in f.by_type("IfcElement"):
        for sn, d in ue.get_psets(el).items():
            if sn.startswith("SWMMStudio_"): out[el.Name] = {**d, "_class": el.is_a(), "_pset": sn}
    return out


def apply_ifc_params(inp, params: dict) -> list[str]:
    """Terapkan nilai dari IFC ke model (invert, kedalaman, ukuran, n, ...). Mengembalikan daftar perubahan."""
    from . import edit
    log = []; nodes, cond = inp.nodes(), inp.conduits(); g = lambda d, k: (float(d[k]) if d.get(k) is not None else None)
    for name, d in params.items():
        try:
            if name in nodes:
                n = nodes[name]
                if d["_pset"] == "SWMMStudio_Reservoir":
                    bed, twl, area = g(d, "BedElevation_m"), g(d, "DesignTopWaterLevel_m"), g(d, "SurfaceArea_m2")
                    if (bed, twl) != (None, None) and (abs((bed or n.invert) - n.invert) > 1e-3 or abs((twl or n.invert + n.max_depth) - (n.invert + n.max_depth)) > 1e-3):
                        edit.set_storage(inp, name, bed, twl, area); log.append(f"{name}: bed/TWL -> {bed}/{twl}")
                else:
                    inv, md = g(d, "InvertElevation_m"), g(d, "MaxDepth_m")
                    if inv is not None and abs(inv - n.invert) > 1e-3 or (md is not None and abs(md - n.max_depth) > 1e-3 and n.kind != "OUTFALL"):
                        edit.set_node(inp, name, inv, md); log.append(f"{name}: invert {n.invert:.3f}->{inv}, depth {n.max_depth:.3f}->{md}")
            elif name in cond:
                c = cond[name]; kw = dict(shape=d.get("Shape"), depth=g(d, "Height_m"), width=g(d, "Width_m"), n=g(d, "Manning_n"), length=g(d, "Length_m"),
                                          in_offset=g(d, "OffsetUp_m"), out_offset=g(d, "OffsetDown_m"))
                diff = (kw["depth"] is not None and abs(kw["depth"] - c.depth) > 1e-3) or (kw["width"] is not None and abs(kw["width"] - c.width) > 1e-3) or \
                       (kw["n"] is not None and abs(kw["n"] - c.roughness) > 1e-6) or (kw["length"] is not None and abs(kw["length"] - c.length) > 1e-3) or \
                       (kw["shape"] and kw["shape"] != c.shape) or (kw["in_offset"] is not None and abs(kw["in_offset"] - c.in_offset) > 1e-3) or (kw["out_offset"] is not None and abs(kw["out_offset"] - c.out_offset) > 1e-3)
                if diff: edit.set_link(inp, name, **kw); log.append(f"{name}: section/length/n/offsets updated from IFC")
        except Exception as e:
            log.append(f"{name}: skipped ({e})")
    return log


# ------------------------------------------------------------------ FOOTPRINT IFC -> BACKDROP
def ifc_footprints(path, max_elems=4000, classes=("IfcBuilding", "IfcSlab", "IfcWall", "IfcFooting", "IfcColumn", "IfcBeam", "IfcPile", "IfcRoof", "IfcCovering")) -> list[list[tuple]]:
    ifc = _ifc(); import ifcopenshell.geom as geom
    f = ifc.open(path); st = geom.settings(); st.set("use-world-coords", True)
    ox = oy = 0.0
    for mc in f.by_type("IfcMapConversion"): ox, oy = float(mc.Eastings or 0), float(mc.Northings or 0)
    out, k = [], 0
    for cl in classes:
        for el in f.by_type(cl):
            if k >= max_elems: return out
            try:
                sh = geom.create_shape(st, el); v = np.array(sh.geometry.verts).reshape(-1, 3)
            except Exception:
                continue
            if len(v) < 3: continue
            h = hull([(round(a + ox, 3), round(b + oy, 3)) for a, b, _ in v])
            if len(h) >= 3: out.append([(float(a), float(b)) for a, b in h + [h[0]]]); k += 1
    return out


# ------------------------------------------------------------------ JSON / CSV (Dynamo, Excel)
def export_json(inp, path, res=None, site=None) -> dict:
    nodes, cond = inp.nodes(), inp.conduits()
    from .edit import storage_info
    data = {"schema": "swmmstudio-network/1", "units": {"length": "m", "elevation": "m", "flow": str(inp.option("FLOW_UNITS", "CMS"))},
            "nodes": [{"name": n.name, "kind": n.kind, "x": n.x, "y": n.y, "invert": n.invert, "max_depth": n.max_depth, "rim": n.invert + n.max_depth,
                       **({"reservoir": storage_info(inp, n.name)} if n.kind == "STORAGE" else {}),
                       **({"max_depth_result": res.node_depth_max[res.node_names.index(n.name)]} if res and n.name in res.node_names else {})} for n in nodes.values()],
            "channels": [{"name": c.name, "from": c.from_node, "to": c.to_node, "shape": c.shape, "height": c.depth, "width": c.width, "side_slope": c.side_slopes[0],
                          "length": c.length, "n": c.roughness, "invert_up": _bed(inp, c, nodes, "up") if c.from_node in nodes else None,
                          "invert_down": _bed(inp, c, nodes, "dn") if c.to_node in nodes else None,
                          **({"max_flow": res.link_flow_max[res.link_names.index(c.name)], "max_velocity": res.link_vel_max[res.link_names.index(c.name)]} if res and c.name in res.link_names else {})} for c in cond.values()]}
    with open(path, "w", encoding="utf-8") as fh: json.dump(data, fh, indent=1)
    return {"nodes": len(data["nodes"]), "channels": len(data["channels"])}


def export_schedules_csv(inp, folder, res=None) -> list[str]:
    import os
    nodes, cond = inp.nodes(), inp.conduits(); out = []
    p = os.path.join(folder, "schedule_nodes.csv")
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["Name", "Kind", "X", "Y", "Invert/Bed", "MaxDepth", "Top/TWL", "MaxDepthResult"])
        for n in nodes.values(): w.writerow([n.name, n.kind, n.x, n.y, n.invert, n.max_depth, n.invert + n.max_depth, (res.node_depth_max[res.node_names.index(n.name)] if res and n.name in res.node_names else "")])
    out.append(p); p = os.path.join(folder, "schedule_channels.csv")
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["Name", "From", "To", "Shape", "Height", "Width", "Length", "n", "InvertUp", "InvertDown", "Slope%", "MaxQ", "MaxV"])
        for c in cond.values():
            if c.from_node not in nodes or c.to_node not in nodes: continue
            za, zb = _bed(inp, c, nodes, "up"), _bed(inp, c, nodes, "dn"); i = res.link_names.index(c.name) if res and c.name in res.link_names else None
            w.writerow([c.name, c.from_node, c.to_node, c.shape, c.depth, c.width, c.length, c.roughness, za, zb, round((za - zb) / max(c.length, 1e-6) * 100, 4), (res.link_flow_max[i] if i is not None else ""), (res.link_vel_max[i] if i is not None else "")])
    out.append(p); return out
