"""Ekspor model SWMM -> DXF denah saluran TERSKALA (dimensi sebenarnya, skala 1:1).

Berbeda dengan DXF masukan (saluran = garis as), di sini tiap saluran digambar selebar penampang sebenarnya:
  * RECT_OPEN / RECT_CLOSED : dinding dalam (lebar bersih B) + dinding luar (B + 2t)
  * TRAPEZOIDAL             : tepi dasar (B), tepi atas (B + 2zH), dan dinding luar
  * CIRCULAR                : pipa digambar selebar diameter (+ tebal dinding)
Reservoir = poligon sesuai luas aslinya, pelimpah selebar mercu, orifice berupa lingkaran Ø sebenarnya.
Lembar tambahan di bawah denah: potongan tipikal tiap ukuran saluran (1:1) lengkap dimensi.

Satuan keluaran: m (default), cm, atau mm (= nilai gambar dikalikan 1 / 100 / 1000).
Tinggi teks mengikuti skala cetak 1:N (teks 2.5 mm di kertas).
"""
from __future__ import annotations
import math
from collections import defaultdict
from dataclasses import dataclass

from .inp import InpModel, Conduit
from .cad import _pip

_UNIT = {"m": (1.0, 6), "cm": (100.0, 5), "mm": (1000.0, 4)}


@dataclass
class ExportOptions:
    unit: str = "m"
    plot_scale: int = 500        # skala cetak 1:N (hanya menentukan tinggi teks & simbol)
    wall: float = 0.15           # tebal dinding saluran (m)
    labels: bool = True
    sections_sheet: bool = True


# ------------------------------------------------------------------ geometri
def _offset(pts, d):
    """Offset polyline ke KIRI sejauh d (negatif = kanan), sambungan miter. pts = [(x,y)...]."""
    q = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - q[-1][0], p[1] - q[-1][1]) > 1e-9:
            q.append(p)
    if len(q) < 2:
        return q
    nrm = []
    for i in range(len(q) - 1):
        dx, dy = q[i + 1][0] - q[i][0], q[i + 1][1] - q[i][1]
        L = math.hypot(dx, dy)
        nrm.append((-dy / L, dx / L))
    out = []
    for i, p in enumerate(q):
        if i == 0:
            mx, my = nrm[0]
        elif i == len(q) - 1:
            mx, my = nrm[-1]
        else:
            n1, n2 = nrm[i - 1], nrm[i]
            den = 1 + n1[0] * n2[0] + n1[1] * n2[1]
            if den < 0.2:
                mx, my = n1
            else:
                mx, my = (n1[0] + n2[0]) / den, (n1[1] + n2[1]) / den
        out.append((p[0] + mx * d, p[1] + my * d))
    return out


def _seg_int(a, b, c, d):
    r = (b[0] - a[0], b[1] - a[1]); s = (d[0] - c[0], d[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12:
        return None
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    if 0 <= t <= 1 and 0 <= u <= 1:
        return (a[0] + t * r[0], a[1] + t * r[1])
    return None


def _clip_start(pts, poly):
    """Potong bagian awal polyline yang ada di dalam poligon (mulai dari titik potong dengan batas)."""
    if not poly or not _pip(pts[0], poly):
        return pts
    for i in range(len(pts) - 1):
        for j in range(len(poly)):
            q = _seg_int(pts[i], pts[i + 1], poly[j], poly[(j + 1) % len(poly)])
            if q:
                return [q] + pts[i + 1:]
    return pts


def _half_widths(c: Conduit, wall: float):
    """-> (setengah lebar dasar/dalam, setengah lebar atas bersih, setengah lebar luar termasuk dinding)."""
    if c.shape == "TRAPEZOIDAL":
        z = sum(c.side_slopes) / 2
        top = c.width / 2 + z * c.depth
        return c.width / 2, top, top + wall
    if c.shape == "CIRCULAR":
        r = c.depth / 2
        return r, r, r + wall
    return c.width / 2, c.width / 2, c.width / 2 + wall


def _read_links(inp: InpModel):
    """Semua link (conduit, orifice, weir) -> list of dict(name,type,frm,to)."""
    out = []
    for r in inp.rows("CONDUITS"):
        out.append(dict(name=r[0], type="CONDUIT", frm=r[1], to=r[2]))
    for r in inp.rows("ORIFICES"):
        out.append(dict(name=r[0], type="ORIFICE", frm=r[1], to=r[2]))
    for r in inp.rows("WEIRS"):
        out.append(dict(name=r[0], type="WEIR", frm=r[1], to=r[2]))
    for r in inp.rows("OUTLETS"):
        out.append(dict(name=r[0], type="OUTLET", frm=r[1], to=r[2]))
    for r in inp.rows("PUMPS"):
        out.append(dict(name=r[0], type="PUMP", frm=r[1], to=r[2]))
    return out


# ------------------------------------------------------------------ ekspor
def export_dxf(inp: InpModel, path: str, site: dict | None = None, road=None,
               opts: ExportOptions | None = None) -> dict:
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    opts = opts or ExportOptions()
    f, insunits = _UNIT[opts.unit]
    th = 0.0025 * opts.plot_scale                  # tinggi teks (m) agar 2.5 mm di kertas
    nodes = inp.nodes(); conduits = inp.conduits()
    links = _read_links(inp)
    xs_rows = {r[0]: r for r in inp.rows("XSECTIONS")}
    verts = defaultdict(list)
    for r in inp.rows("VERTICES"):
        verts[r[0]].append((float(r[1]), float(r[2])))
    polys = defaultdict(list)
    for r in inp.rows("POLYGONS"):
        polys[r[0]].append((float(r[1]), float(r[2])))
    storage_area = {}
    for r in inp.rows("STORAGE"):
        if len(r) > 7 and r[4].upper() == "FUNCTIONAL":
            storage_area[r[0]] = float(r[7])
    res_poly = {n: [tuple(p) for p in d["poly"]] for n, d in (site or {}).get("reservoirs", {}).items()}

    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = insunits
    doc.header["$MEASUREMENT"] = 1
    L = {  # layer: (warna, linetype)
        "SAL_AS": (5, "CENTER"), "SAL_DASAR": (5, "DASHED"), "SAL_DALAM": (5, "Continuous"),
        "SAL_LUAR": (4, "Continuous"), "NODE": (1, "Continuous"), "OUTFALL": (1, "Continuous"),
        "RESERVOIR": (3, "Continuous"), "PELIMPAH": (6, "Continuous"), "ORIFICE": (6, "Continuous"),
        "DAS": (2, "DASHED"), "JALAN_AS": (8, "CENTER"), "JALAN_TEPI": (8, "Continuous"),
        "ARAH_ALIRAN": (5, "Continuous"), "TEKS": (7, "Continuous"), "POTONGAN": (7, "Continuous"),
    }
    for n, (c, lt) in L.items():
        doc.layers.add(n, color=c, linetype=lt)
    msp = doc.modelspace()

    def U(p):
        return (p[0] * f, p[1] * f)

    def pl(pts, layer, closed=False):
        if len(pts) >= 2:
            msp.add_lwpolyline([U(p) for p in pts], close=closed, dxfattribs={"layer": layer})

    def text(s, pos, h=th, layer="TEKS", rot=0.0, align=TextEntityAlignment.MIDDLE_CENTER):
        t = msp.add_text(s, height=h * f, rotation=rot, dxfattribs={"layer": layer})
        t.set_placement(U(pos), align=align)

    stats = defaultdict(int)
    node_half = defaultdict(float)
    sections = {}            # key -> (Conduit, [nama])

    # --- link
    for lk in links:
        a, b = nodes.get(lk["frm"]), nodes.get(lk["to"])
        if not a or not b:
            continue
        pts = [(a.x, a.y)] + verts.get(lk["name"], []) + [(b.x, b.y)]
        if a.kind == "STORAGE" and a.name in res_poly:
            pts = _clip_start(pts, res_poly[a.name])
        if b.kind == "STORAGE" and b.name in res_poly:
            pts = list(reversed(_clip_start(list(reversed(pts)), res_poly[b.name])))
        if len(pts) < 2:
            continue
        nm, typ = lk["name"], lk["type"]
        if typ == "CONDUIT" and nm in conduits:
            c = conduits[nm]
            inner, top, outer = _half_widths(c, opts.wall)
            pl(pts, "SAL_AS")
            for sgn in (1, -1):
                if c.shape == "TRAPEZOIDAL":
                    pl(_offset(pts, sgn * inner), "SAL_DASAR")
                pl(_offset(pts, sgn * top), "SAL_DALAM")
                pl(_offset(pts, sgn * outer), "SAL_LUAR")
            for nn in (lk["frm"], lk["to"]):
                node_half[nn] = max(node_half[nn], outer)
            key = (c.shape, round(c.depth, 3), round(c.width, 3), tuple(round(x, 3) for x in c.side_slopes))
            sections.setdefault(key, (c, []))[1].append(nm)
            mid_i = (len(pts) - 1) // 2
            p0, p1 = pts[mid_i], pts[mid_i + 1]
            mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
            ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            if opts.labels:
                Lc = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
                up, dn = nodes[c.from_node], nodes[c.to_node]
                sl = ((up.invert + c.in_offset) - (dn.invert + c.out_offset)) / c.length * 100 if c.length else 0.0
                dim = f"Ø{c.depth * 1000:.0f}" if c.shape == "CIRCULAR" else f"{c.width * 1000:.0f}x{c.depth * 1000:.0f}"
                deg = math.degrees(ang)
                if deg > 90 or deg < -90:
                    deg += 180
                nx, ny = -math.sin(ang), math.cos(ang)
                off = outer + th * 0.9
                lab = f"{nm}  {dim} mm  L={Lc:.1f} m  i={sl:.2f}%"
                for short in (f"{nm}  {dim} mm", nm):          # ringkas bila saluran lebih pendek dari teksnya
                    if Lc < len(lab) * th * 0.62:
                        lab = short
                text(lab, (mid[0] + nx * off, mid[1] + ny * off), rot=deg)
            s = max(th * 0.9, 2 * inner * 0.6)       # panah arah aliran
            tri = [(mid[0] + s * math.cos(ang), mid[1] + s * math.sin(ang)),
                   (mid[0] + s * 0.5 * math.cos(ang + 2.5), mid[1] + s * 0.5 * math.sin(ang + 2.5)),
                   (mid[0] + s * 0.5 * math.cos(ang - 2.5), mid[1] + s * 0.5 * math.sin(ang - 2.5))]
            pl(tri, "ARAH_ALIRAN", closed=True)
            stats["saluran"] += 1
        elif typ == "WEIR":
            g = xs_rows.get(nm)
            wl = float(g[3]) if g and len(g) > 3 else 3.0
            pl(pts, "PELIMPAH")
            pl(_offset(pts, wl / 2), "PELIMPAH"); pl(_offset(pts, -wl / 2), "PELIMPAH")
            p0 = pts[0]; p1 = pts[1]; ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            nx, ny = -math.sin(ang), math.cos(ang)
            pl([(p0[0] + nx * wl / 2, p0[1] + ny * wl / 2), (p0[0] - nx * wl / 2, p0[1] - ny * wl / 2)], "PELIMPAH")  # mercu
            if opts.labels:
                text(f"{nm} pelimpah  lebar mercu {wl:g} m", (p0[0] + (p1[0] - p0[0]) * 0.5 + nx * (wl / 2 + th),
                                                              p0[1] + (p1[1] - p0[1]) * 0.5 + ny * (wl / 2 + th)))
            node_half[lk["to"]] = max(node_half[lk["to"]], wl / 2)
            stats["pelimpah"] += 1
        elif typ == "ORIFICE":
            g = xs_rows.get(nm)
            d = float(g[2]) if g and len(g) > 2 else 0.3
            pl(pts, "ORIFICE")
            msp.add_circle(U(pts[0]), d / 2 * f, dxfattribs={"layer": "ORIFICE"})
            if opts.labels:
                text(f"{nm} orifice Ø{d * 1000:.0f} mm", (pts[0][0], pts[0][1] + d / 2 + th))
            stats["orifice"] += 1
        else:
            pl(pts, "SAL_AS")

    # --- node
    for n in nodes.values():
        if n.kind == "STORAGE":
            continue
        r = max(0.5, node_half.get(n.name, 0.5))
        if n.kind == "OUTFALL":
            msp.add_lwpolyline([U((n.x - r, n.y - r)), U((n.x + r, n.y - r)), U((n.x + r, n.y + r)), U((n.x - r, n.y + r))],
                               close=True, dxfattribs={"layer": "OUTFALL"})
        else:
            msp.add_circle(U((n.x, n.y)), r * f, dxfattribs={"layer": "NODE"})
        if opts.labels:
            text(f"{n.name}  EL {n.invert:.2f}", (n.x, n.y - r - th), h=th * 0.9)
        stats["node"] += 1

    # --- reservoir
    for n in nodes.values():
        if n.kind != "STORAGE":
            continue
        poly = res_poly.get(n.name)
        area = storage_area.get(n.name, 0.0)
        if poly is None and area > 0:                      # tanpa poligon: gambar bujur sangkar berluas sama
            h = math.sqrt(area) / 2
            poly = [(n.x - h, n.y - h), (n.x + h, n.y - h), (n.x + h, n.y + h), (n.x - h, n.y + h)]
        if poly:
            pl(poly, "RESERVOIR", closed=True)
            hatch = msp.add_hatch(color=3, dxfattribs={"layer": "RESERVOIR"})
            hatch.set_pattern_fill("ANSI31", scale=max(f * th * 2, 1e-6))
            hatch.paths.add_polyline_path([U(p) for p in poly], is_closed=True)
        if opts.labels:
            mt = msp.add_mtext(f"{n.name}  RESERVOIR\\PA = {area:,.0f} m2   H = {n.max_depth:.2f} m   V = {area * n.max_depth:,.0f} m3"
                               f"\\PEL dasar {n.invert:.2f}", dxfattribs={"layer": "TEKS", "char_height": th * 1.1 * f})
            mt.set_location(U((n.x, n.y)), attachment_point=5)
        stats["reservoir"] += 1

    # --- catchment
    for nm, poly in polys.items():
        if len(poly) >= 3:
            pl(poly, "DAS", closed=True)
            if opts.labels:
                a = abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                            for i in range(len(poly)))) / 2
                cx = sum(p[0] for p in poly) / len(poly); cy = sum(p[1] for p in poly) / len(poly)
                text(f"{nm}  {a / 10000:.2f} ha", (cx, cy), h=th * 1.1)
            stats["catchment"] += 1

    # --- jalan
    if road:
        for r in road.roads.values():
            cl = [tuple(p) for p in r.centerline]
            if len(cl) < 2:
                continue
            pl(cl, "JALAN_AS")
            for sgn in (1, -1):
                w = r.half_width_left if sgn > 0 else r.half_width_right
                pl(_offset(cl, sgn * w), "JALAN_TEPI")
                pl(_offset(cl, sgn * (w + r.shoulder_width)), "JALAN_TEPI")
            if opts.labels:
                text(r.name, (cl[0][0], cl[0][1] + th * 2))
            stats["jalan"] += 1

    # --- lembar potongan tipikal (di bawah denah)
    if opts.sections_sheet and sections:
        allp = [(n.x, n.y) for n in nodes.values()] + [p for v in res_poly.values() for p in v] + \
               [p for v in polys.values() for p in v]
        minx = min(p[0] for p in allp); miny = min(p[1] for p in allp)
        y0 = miny - 25 * th - 6.0
        text("POTONGAN TIPIKAL SALURAN (skala 1:1, satuan sesuai gambar)", (minx, y0 + 4.5), h=th * 1.3,
             align=TextEntityAlignment.MIDDLE_LEFT)
        x = minx + 2.0
        t = opts.wall
        for (shape, H, B, sl), (c, names) in sections.items():
            z = sum(sl) / 2
            if shape == "CIRCULAR":
                R = H / 2
                msp.add_circle(U((x + R + t, y0 + R)), R * f, dxfattribs={"layer": "POTONGAN"})
                msp.add_circle(U((x + R + t, y0 + R)), (R + t) * f, dxfattribs={"layer": "POTONGAN"})
                w_out = 2 * (R + t)
            else:
                if shape == "TRAPEZOIDAL":
                    cx = x + z * H + B / 2 + t
                    inner = [(cx - B / 2 - z * H, y0 + H), (cx - B / 2, y0), (cx + B / 2, y0), (cx + B / 2 + z * H, y0 + H)]
                    w_out = B + 2 * z * H + 2 * t
                else:
                    cx = x + B / 2 + t
                    inner = [(cx - B / 2, y0 + H), (cx - B / 2, y0), (cx + B / 2, y0), (cx + B / 2, y0 + H)]
                    w_out = B + 2 * t
                    if shape == "RECT_CLOSED":
                        pl(inner + [(cx - B / 2, y0 + H)], "POTONGAN")
                        pl(_offset(inner + [(cx - B / 2, y0 + H)], -t), "POTONGAN")
                        inner = None
                if inner:
                    pl(inner, "POTONGAN"); pl(_offset(inner, -t), "POTONGAN")
            cxm = x + w_out / 2
            dims = f"B = {B:g} m   H = {H:g} m" if shape != "CIRCULAR" else f"D = {H:g} m"
            if shape == "TRAPEZOIDAL":
                dims += f"   talud 1:{z:g}"
            text(dims, (cxm, y0 - 1.6 * th), h=th)
            text(f"{shape}  t dinding = {t * 1000:.0f} mm", (cxm, y0 - 3 * th), h=th)
            text(", ".join(names[:8]) + (" ..." if len(names) > 8 else ""), (cxm, y0 - 4.4 * th), h=th * 0.9)
            x += max(w_out, 6 * th) + 3.0
            stats["potongan"] += 1

    if opts.labels:
        allp = [(n.x, n.y) for n in nodes.values()]
        if allp:
            text(f"DENAH SALURAN TERSKALA - skala cetak 1:{opts.plot_scale} - satuan gambar: {opts.unit} - dibuat dari SWMM Studio",
                 (min(p[0] for p in allp), max(p[1] for p in allp) + 6 * th), h=th * 1.3,
                 align=TextEntityAlignment.MIDDLE_LEFT)
    doc.saveas(path)
    return dict(stats)


def main(argv=None):
    """python -m swmmstudio.core.dxf_export model.inp keluaran.dxf [--unit m|cm|mm] [--scale 500]"""
    import argparse, os
    from .cad import load_site
    from .road import RoadProject
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("inp"); ap.add_argument("out_dxf")
    ap.add_argument("--unit", default="m", choices=list(_UNIT)); ap.add_argument("--scale", type=int, default=500)
    a = ap.parse_args(argv)
    stem = a.inp.rsplit(".", 1)[0]
    road = RoadProject.load(stem + ".road.json") if os.path.exists(stem + ".road.json") else None
    st = export_dxf(InpModel.load(a.inp), a.out_dxf, load_site(stem + ".site.json"), road,
                    ExportOptions(unit=a.unit, plot_scale=a.scale))
    print("DXF ditulis:", a.out_dxf, dict(st))


if __name__ == "__main__":
    main()
