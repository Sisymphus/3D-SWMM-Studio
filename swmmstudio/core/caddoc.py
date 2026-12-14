"""Dokumen gambar 2D ala AutoCAD di atas ezdxf (round-trip DXF tanpa kehilangan entity).  Tanpa Qt.

CadDoc = dokumen + pengaturan "current" (layer/warna/linetype/lineweight) + undo/redo (snapshot DXF terkompresi) + operasi edit.
`geometry(e)` mengubah entity apa pun menjadi primitif gambar (garis, busur, lingkaran, isian, teks, titik) yang dipakai kanvas.
"""
from __future__ import annotations
import io
import math
import zlib
from dataclasses import dataclass, field

import numpy as np
import ezdxf
from ezdxf import colors as ezcolors
from ezdxf.math import Matrix44, Vec3

from . import cadgeom as G

DRAWABLE = {"LINE", "LWPOLYLINE", "POLYLINE", "CIRCLE", "ARC", "ELLIPSE", "SPLINE", "POINT", "TEXT", "MTEXT", "HATCH", "INSERT", "DIMENSION",
            "LEADER", "MLEADER", "SOLID", "TRACE", "3DFACE", "XLINE", "RAY", "ATTRIB", "ATTDEF", "MPOLYGON"}
STD_LAYERS = [("0", 7), ("Defpoints", 7)]
ACI_NAMES = {1: "Red", 2: "Yellow", 3: "Green", 4: "Cyan", 5: "Blue", 6: "Magenta", 7: "White"}
LWEIGHTS = [-3, -2, -1, 0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100, 106, 120, 140, 158, 200, 211]


class CadError(Exception):
    pass


@dataclass
class Geo:
    """Primitif gambar satu entity (koordinat dunia)."""
    lines: list = field(default_factory=list)    # [(ndarray Nx2, closed)]
    arcs: list = field(default_factory=list)     # [(cx, cy, r, a0, sweep)]  (radian, CCW +)
    circles: list = field(default_factory=list)  # [(cx, cy, r)]
    fills: list = field(default_factory=list)    # [[ndarray Nx2 ring, ...]] satu isian = daftar ring (even-odd)
    texts: list = field(default_factory=list)    # [(x, y, h, rot, str, halign)]
    points: list = field(default_factory=list)
    xlines: list = field(default_factory=list)   # [(x, y, dx, dy, infinite_both)]
    hatch_lines: list = field(default_factory=list)  # [ndarray 2x2]
    inh_color: object = None                     # warna turunan dari INSERT (ByBlock)
    parts: list = field(default_factory=list)    # sub-geo (INSERT/DIMENSION) : [(Geo, aci/true color override)]

    def sample_lines(self, seg=72):
        """Semua garis (termasuk busur/lingkaran) sebagai polyline untuk hit-test/osnap/bbox."""
        out = list(self.lines)
        for cx, cy, r, a0, sw in self.arcs:
            n = max(6, int(abs(sw) / (2 * math.pi) * seg)); t = a0 + sw * np.linspace(0, 1, n + 1); out.append((np.column_stack([cx + r * np.cos(t), cy + r * np.sin(t)]), False))
        for cx, cy, r in self.circles:
            t = np.linspace(0, 2 * math.pi, seg + 1); out.append((np.column_stack([cx + r * np.cos(t), cy + r * np.sin(t)]), True))
        for part, _c in self.parts: out += part.sample_lines(seg)
        return out

    def all_texts(self):
        out = list(self.texts)
        for part, _c in self.parts: out += part.all_texts()
        return out

    def all_fills(self):
        out = list(self.fills)
        for part, _c in self.parts: out += part.all_fills()
        return out


def _aci_rgb(aci):
    try: return tuple(ezcolors.aci2rgb(int(aci)))
    except Exception: return (200, 200, 200)


class CadDoc:
    def __init__(self, path: str | None = None):
        self.path = None; self.dirty = False
        self.cur = dict(layer="0", color=256, linetype="BYLAYER", lineweight=-1)
        self.ltscale_view = 1.0
        if path: self.open(path)
        else: self.new()
        self._states: list[bytes] = []; self._idx = -1; self._snap()

    # ------------------------------------------------------------------ dokumen
    def new(self):
        self.doc = ezdxf.new("R2018", setup=True); self.doc.units = 6; self.msp = self.doc.modelspace(); self._setup(); self.path = None

    def open(self, path: str):
        from .cad import open_cad
        self.doc = open_cad(path); self.msp = self.doc.modelspace(); self._setup(); self.path = path if path.lower().endswith(".dxf") else None

    def _setup(self):
        d = self.doc
        for n, c in STD_LAYERS:
            if n not in d.layers: d.layers.add(n, color=c)
        try: d.header["$LTSCALE"] = d.header.get("$LTSCALE", 1.0) or 1.0
        except Exception: pass
        if "Standard" not in d.dimstyles: d.dimstyles.new("Standard")
        ds = d.dimstyles.get("Standard")
        if not getattr(self, "_ds_done", False) or True:
            for k, v in (("dimtxt", 2.5), ("dimasz", 2.5), ("dimexe", 1.25), ("dimexo", 0.625), ("dimdec", 2), ("dimgap", 0.625), ("dimtad", 1), ("dimscale", 1.0), ("dimzin", 8)):
                if ds.dxf.get(k, None) is None or k in ("dimzin",): ds.dxf.set(k, v)
        self.cur["layer"] = self.cur.get("layer", "0") if self.cur.get("layer", "0") in d.layers else "0"

    def save(self, path: str | None = None):
        path = path or self.path
        if not path: raise CadError("No file name")
        self.doc.saveas(path); self.path = path; self.dirty = False

    # ------------------------------------------------------------------ undo / redo (snapshot)
    def _dump(self) -> bytes:
        s = io.StringIO(); self.doc.write(s); return zlib.compress(s.getvalue().encode("utf-8"), 1)

    def _snap(self):
        self._states = self._states[:self._idx + 1]; self._states.append(self._dump()); self._idx = len(self._states) - 1
        if len(self._states) > 80: self._states.pop(0); self._idx -= 1

    def commit(self):
        """Dipanggil setelah satu perintah mengubah dokumen."""
        self._snap(); self.dirty = True

    def _restore(self, i):
        text = zlib.decompress(self._states[i]).decode("utf-8"); self.doc = ezdxf.read(io.StringIO(text)); self.msp = self.doc.modelspace(); self._setup(); self.dirty = True
        if self.cur["layer"] not in self.doc.layers: self.cur["layer"] = "0"

    def undo(self, n=1) -> int:
        k = 0
        while n > 0 and self._idx > 0: self._idx -= 1; n -= 1; k += 1
        if k: self._restore(self._idx)
        return k

    def redo(self, n=1) -> int:
        k = 0
        while n > 0 and self._idx < len(self._states) - 1: self._idx += 1; n -= 1; k += 1
        if k: self._restore(self._idx)
        return k

    # ------------------------------------------------------------------ entity
    def get(self, handle):
        e = self.doc.entitydb.get(handle)
        return e if e is not None and e.is_alive else None

    def entities(self):
        return [e for e in self.msp if e.dxftype() in DRAWABLE]

    def layer_visible(self, name) -> bool:
        try:
            L = self.doc.layers.get(name); return not (L.is_off() or L.is_frozen())
        except Exception: return True

    def layer_locked(self, name) -> bool:
        try: return self.doc.layers.get(name).is_locked()
        except Exception: return False

    def visible(self, e) -> bool: return self.layer_visible(e.dxf.layer)

    def attribs(self, **kw):
        a = dict(layer=self.cur["layer"])
        if self.cur["color"] != 256: a["color"] = self.cur["color"]
        if self.cur["linetype"].upper() != "BYLAYER": a["linetype"] = self.cur["linetype"]
        if self.cur["lineweight"] != -1: a["lineweight"] = self.cur["lineweight"]
        a.update(kw); return a

    # warna
    def layer_rgb(self, name):
        try:
            L = self.doc.layers.get(name)
            if L.has_dxf_attrib("true_color") and L.dxf.true_color is not None: return tuple(ezcolors.int2rgb(L.dxf.true_color))
            return _aci_rgb(abs(L.color))
        except Exception: return (200, 200, 200)

    def entity_rgb(self, e, inherit=None):
        try:
            if e.dxf.hasattr("true_color") and e.dxf.true_color is not None: return tuple(ezcolors.int2rgb(e.dxf.true_color))
            c = e.dxf.get("color", 256)
        except Exception: c = 256
        if c == 256: return self.layer_rgb(e.dxf.get("layer", "0"))
        if c == 0: return inherit or self.layer_rgb(e.dxf.get("layer", "0"))
        return _aci_rgb(c)

    def entity_linetype(self, e):
        lt = (e.dxf.get("linetype", "BYLAYER") or "BYLAYER").upper()
        if lt == "BYLAYER":
            try: lt = self.doc.layers.get(e.dxf.layer).dxf.linetype.upper()
            except Exception: lt = "CONTINUOUS"
        return lt

    def entity_lineweight(self, e):
        lw = e.dxf.get("lineweight", -1)
        if lw == -1:
            try: lw = self.doc.layers.get(e.dxf.layer).dxf.lineweight
            except Exception: lw = 25
        return 25 if lw in (-3, -1, None) else max(lw, 0)

    # ------------------------------------------------------------------ geometri entity -> primitif
    def geometry(self, e, depth=0, inherit=None) -> Geo:
        g = Geo(); t = e.dxftype()
        try:
            if t == "LINE": g.lines.append((np.array([[e.dxf.start.x, e.dxf.start.y], [e.dxf.end.x, e.dxf.end.y]]), False))
            elif t == "LWPOLYLINE":
                P = self.poly_of(e)
                for p in P.parts():
                    if p.is_arc: c, r, a0, th = p.arc(); g.arcs.append((c[0], c[1], r, a0, th))
                    else: g.lines.append((np.array([p.p, p.q]), False))
                try:      # lebar polyline (segmen lurus) -> isian
                    pts = list(e.get_points("xyseb")); n = len(pts); cw = e.dxf.get("const_width", 0.0) or 0.0
                    for i in range(n if e.closed else n - 1):
                        x0, y0, sw, ew, b = pts[i]; x1, y1 = pts[(i + 1) % n][:2]; w0 = sw or cw; w1 = ew or cw
                        if (w0 > 0 or w1 > 0) and abs(b) < 1e-12:
                            L = math.hypot(x1 - x0, y1 - y0)
                            if L > 1e-12:
                                nx, ny = -(y1 - y0) / L, (x1 - x0) / L
                                g.fills.append([np.array([[x0 + nx * w0 / 2, y0 + ny * w0 / 2], [x1 + nx * w1 / 2, y1 + ny * w1 / 2], [x1 - nx * w1 / 2, y1 - ny * w1 / 2], [x0 - nx * w0 / 2, y0 - ny * w0 / 2]])])
                except Exception: pass
            elif t == "POLYLINE":
                pts = [(v.x, v.y) for v in e.points()]
                if len(pts) >= 2: g.lines.append((np.array(pts + ([pts[0]] if e.is_closed else [])), False))
            elif t == "CIRCLE": g.circles.append((e.dxf.center.x, e.dxf.center.y, e.dxf.radius))
            elif t == "ARC":
                a0 = math.radians(e.dxf.start_angle); sw = (math.radians(e.dxf.end_angle) - a0) % (2 * math.pi) or 2 * math.pi
                g.arcs.append((e.dxf.center.x, e.dxf.center.y, e.dxf.radius, a0, sw))
            elif t in ("ELLIPSE", "SPLINE"):
                pts = [(v.x, v.y) for v in e.flattening(0.02 if t == "SPLINE" else 0.01 * max(Vec3(e.dxf.major_axis).magnitude, 1e-6))]
                if len(pts) >= 2: g.lines.append((np.array(pts), t == "ELLIPSE" and abs((e.dxf.end_param - e.dxf.start_param) - 2 * math.pi) < 1e-6))
            elif t == "POINT": g.points.append((e.dxf.location.x, e.dxf.location.y))
            elif t == "TEXT":
                ins = e.dxf.insert; g.texts.append((ins.x, ins.y, e.dxf.get("height", 2.5), math.radians(e.dxf.get("rotation", 0.0)), e.dxf.text, e.dxf.get("halign", 0)))
            elif t in ("MTEXT", "ATTRIB", "ATTDEF"):
                if t == "MTEXT":
                    ins = e.dxf.insert; txt = e.plain_text(); h = e.dxf.get("char_height", 2.5); rot = math.radians(e.dxf.get("rotation", 0.0))
                    g.texts.append((ins.x, ins.y, h, rot, txt, 100 + e.dxf.get("attachment_point", 1)))
                else:
                    ins = e.dxf.insert; g.texts.append((ins.x, ins.y, e.dxf.get("height", 2.5), math.radians(e.dxf.get("rotation", 0.0)), e.dxf.get("text", ""), 0))
            elif t == "HATCH": self._hatch_geo(e, g)
            elif t in ("SOLID", "TRACE", "3DFACE"):
                v = [e.dxf.get(k) for k in ("vtx0", "vtx1", "vtx2", "vtx3")]; v = [x for x in v if x is not None]
                if t != "3DFACE" and len(v) == 4: v = [v[0], v[1], v[3], v[2]]
                ring = np.array([[p.x, p.y] for p in v])
                if t == "3DFACE": g.lines.append((ring, True))
                else: g.fills.append([ring])
            elif t in ("XLINE", "RAY"):
                s, d = e.dxf.start, e.dxf.unit_vector; g.xlines.append((s.x, s.y, d.x, d.y, t == "XLINE"))
            elif t == "LEADER":
                pts = [(v.x, v.y) for v in e.vertices]
                if len(pts) >= 2: g.lines.append((np.array(pts), False))
            elif t in ("INSERT", "DIMENSION", "MLEADER", "MULTILEADER") and depth < 4:
                col = self.entity_rgb(e, inherit)
                for ve in e.virtual_entities():
                    if ve.dxftype() in DRAWABLE | {"SOLID"}:
                        sub = self.geometry(ve, depth + 1, col)
                        sub.inh_color = self.entity_rgb(ve, col)
                        g.parts.append((sub, sub.inh_color))
        except Exception:
            pass
        return g

    def _hatch_geo(self, e, g):
        try:
            from ezdxf import path as ezpath
            rings = []
            for pth in ezpath.from_hatch(e):
                pts = [(v.x, v.y) for v in pth.flattening(0.05)]
                if len(pts) >= 3: rings.append(np.array(pts))
            if not rings: return
            if e.dxf.solid_fill: g.fills.append(rings)
            else:
                g.lines += [(r, True) for r in rings]
                g.hatch_lines += hatch_pattern_lines(rings, e.dxf.get("pattern_name", "ANSI31"), e.dxf.get("pattern_scale", 1.0), e.dxf.get("pattern_angle", 0.0))
        except Exception:
            pass

    # ------------------------------------------------------------------ konversi Poly
    def poly_of(self, e) -> G.Poly | None:
        t = e.dxftype()
        if t == "LINE": return G.Poly([(e.dxf.start.x, e.dxf.start.y, 0.0), (e.dxf.end.x, e.dxf.end.y, 0.0)], False)
        if t == "LWPOLYLINE": return G.Poly([(p[0], p[1], p[4]) for p in e.get_points("xyseb")], bool(e.closed))
        if t == "ARC":
            c = (e.dxf.center.x, e.dxf.center.y); r = e.dxf.radius; a0 = math.radians(e.dxf.start_angle); sw = (math.radians(e.dxf.end_angle) - a0) % (2 * math.pi) or 2 * math.pi
            if sw > math.pi + 1e-9:     # busur > 180 deg: pecah dua agar bulge terdefinisi
                m = a0 + sw / 2
                return G.Poly([(*G.polar(c, a0, r), G.bulge_of(sw / 2)), (*G.polar(c, m, r), G.bulge_of(sw / 2)), (*G.polar(c, a0 + sw, r), 0.0)], False)
            return G.Poly([(*G.polar(c, a0, r), G.bulge_of(sw)), (*G.polar(c, a0 + sw, r), 0.0)], False)
        if t == "CIRCLE":
            c = (e.dxf.center.x, e.dxf.center.y); r = e.dxf.radius
            return G.Poly([(c[0] + r, c[1], 1.0), (c[0] - r, c[1], 1.0)], True)
        return None

    def add_poly_like(self, P: G.Poly, like=None, kind=None):
        """Buat entity dari Poly: 1 garis -> LINE, 1 busur -> ARC, selain itu LWPOLYLINE (atribut meniru `like`)."""
        att = self.attribs()
        if like is not None:
            att = dict(layer=like.dxf.layer)
            for k in ("color", "linetype", "lineweight", "true_color", "ltscale"):
                if like.dxf.hasattr(k): att[k] = like.dxf.get(k)
        parts = P.parts()
        if kind in (None, "auto") and len(parts) == 1 and not P.closed:
            pa = parts[0]
            if not pa.is_arc: return self.msp.add_line((*pa.p, 0), (*pa.q, 0), dxfattribs=att)
            c, r, a0, th = pa.arc()
            s, eang = (a0, a0 + th) if th > 0 else (a0 + th, a0)
            return self.msp.add_arc(c, r, math.degrees(s) % 360, math.degrees(eang) % 360, dxfattribs=att)
        if like is not None and like.dxftype() == "CIRCLE" and P.closed:
            xs = [v[0] for v in P.v]; ys = [v[1] for v in P.v]
        pl = self.msp.add_lwpolyline([(x, y, 0, 0, b) for x, y, b in P.v], format="xyseb", close=P.closed, dxfattribs=att)
        return pl

    # ------------------------------------------------------------------ operasi umum
    def erase(self, handles):
        n = 0
        for h in handles:
            e = self.get(h)
            if e is not None and not self.layer_locked(e.dxf.layer): self.msp.delete_entity(e); n += 1
        return n

    def _editable(self, handles):
        out = []
        for h in handles:
            e = self.get(h)
            if e is not None and not self.layer_locked(e.dxf.layer): out.append(e)
        return out

    def _post(self, e):
        if e.dxftype() == "DIMENSION":
            try:
                from ezdxf.entities import DimStyleOverride
                DimStyleOverride(e).render()
            except Exception: pass

    def transform(self, handles, m: Matrix44, copy=False, keep_text=False):
        new = []
        for e in self._editable(handles):
            tgt = e
            if copy:
                tgt = e.copy(); self.msp.add_entity(tgt)
            if keep_text and tgt.dxftype() in ("TEXT", "MTEXT"):
                tgt.dxf.insert = m.transform(Vec3(tgt.dxf.insert))
            else:
                try: tgt.transform(m)
                except Exception:
                    if copy: self.msp.delete_entity(tgt)
                    continue
            self._post(tgt); new.append(tgt.dxf.handle)
        return new

    def move(self, handles, dx, dy, copy=False): return self.transform(handles, Matrix44.translate(dx, dy, 0), copy)

    def rotate(self, handles, base, angle, copy=False):
        m = Matrix44.chain(Matrix44.translate(-base[0], -base[1], 0), Matrix44.z_rotate(angle), Matrix44.translate(base[0], base[1], 0)); return self.transform(handles, m, copy)

    def scale(self, handles, base, k, copy=False):
        m = Matrix44.chain(Matrix44.translate(-base[0], -base[1], 0), Matrix44.scale(k, k, k), Matrix44.translate(base[0], base[1], 0)); return self.transform(handles, m, copy)

    def mirror(self, handles, p1, p2, delete=False):
        a = G.ang(p1, p2)
        m = Matrix44.chain(Matrix44.translate(-p1[0], -p1[1], 0), Matrix44.z_rotate(-a), Matrix44.scale(1, -1, 1), Matrix44.z_rotate(a), Matrix44.translate(p1[0], p1[1], 0))
        new = self.transform(handles, m, copy=True, keep_text=True)
        if delete: self.erase(handles)
        return new

    def array_rect(self, handles, rows, cols, dr, dc, dang=0.0):
        new = []
        for i in range(rows):
            for j in range(cols):
                if i == 0 and j == 0: continue
                ca, sa = math.cos(dang), math.sin(dang); x = j * dc * ca - i * dr * sa; y = j * dc * sa + i * dr * ca
                new += self.move(handles, x, y, copy=True)
        return new

    def array_polar(self, handles, center, n, fill_angle, rotate_items=True):
        new = []; step = fill_angle / (n if abs(abs(fill_angle) - 2 * math.pi) < 1e-9 else max(n - 1, 1))
        for i in range(1, n):
            a = step * i
            m = Matrix44.chain(Matrix44.translate(-center[0], -center[1], 0), Matrix44.z_rotate(a), Matrix44.translate(center[0], center[1], 0)) if rotate_items else None
            if m is not None: new += self.transform(handles, m, copy=True)
            else:
                # tanpa rotasi benda: geser saja
                for e in self._editable(handles):
                    c = e.copy(); self.msp.add_entity(c); bb = self.bbox([e.dxf.handle]);
                    if bb:
                        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2; r = G.d2((cx, cy), center); a0 = G.ang(center, (cx, cy)); tx, ty = G.polar(center, a0 + a, r)
                        c.transform(Matrix44.translate(tx - cx, ty - cy, 0)); new.append(c.dxf.handle)
        return new

    def explode(self, handles):
        new = []
        for e in self._editable(handles):
            t = e.dxftype()
            try:
                if t == "LWPOLYLINE":
                    for p in self.poly_of(e).parts():
                        n = self.add_poly_like(G.Poly([(p.p[0], p.p[1], p.b), (p.q[0], p.q[1], 0.0)], False), like=e); new.append(n.dxf.handle)
                    self.msp.delete_entity(e)
                elif t in ("INSERT", "DIMENSION", "LEADER", "MLEADER"):
                    ents = e.explode() if t == "INSERT" else [self.msp.add_entity(x) for x in e.virtual_entities()]
                    new += [x.dxf.handle for x in ents]
                    if t != "INSERT": self.msp.delete_entity(e)
                elif t == "POLYLINE": ents = e.explode(); new += [x.dxf.handle for x in ents]
            except Exception: continue
        return new

    def bbox(self, handles=None):
        xs0, ys0, xs1, ys1 = 1e300, 1e300, -1e300, -1e300; ok = False
        for e in ([self.get(h) for h in handles] if handles else self.entities()):
            if e is None: continue
            g = self.geometry(e)
            for pts, _c in g.sample_lines():
                if len(pts): xs0, ys0, xs1, ys1 = min(xs0, pts[:, 0].min()), min(ys0, pts[:, 1].min()), max(xs1, pts[:, 0].max()), max(ys1, pts[:, 1].max()); ok = True
            for x, y in g.points: xs0, ys0, xs1, ys1 = min(xs0, x), min(ys0, y), max(xs1, x), max(ys1, y); ok = True
            for (x, y, h, rot, s, _ha) in g.all_texts():
                w = 0.6 * h * max(len(s), 1); xs0, ys0, xs1, ys1 = min(xs0, x), min(ys0, y), max(xs1, x + w), max(ys1, y + h); ok = True
        return (xs0, ys0, xs1, ys1) if ok else None

    # ------------------------------------------------------------------ layer
    def layers(self):
        out = []
        for L in self.doc.layers:
            out.append(dict(name=L.dxf.name, on=not L.is_off(), freeze=L.is_frozen(), lock=L.is_locked(), color=abs(L.color), rgb=self.layer_rgb(L.dxf.name),
                            linetype=L.dxf.linetype, lineweight=L.dxf.lineweight))
        return out

    def add_layer(self, name, color=7, linetype="Continuous", lineweight=25):
        if name in self.doc.layers: return self.doc.layers.get(name)
        return self.doc.layers.add(name, color=color, linetype=linetype, lineweight=lineweight)

    def set_layer(self, name, **kw):
        L = self.doc.layers.get(name)
        if "on" in kw: (L.on() if kw["on"] else L.off())
        if "freeze" in kw: (L.freeze() if kw["freeze"] else L.thaw())
        if "lock" in kw: (L.lock() if kw["lock"] else L.unlock())
        if "color" in kw: L.color = kw["color"]
        if "linetype" in kw: L.dxf.linetype = kw["linetype"]
        if "lineweight" in kw: L.dxf.lineweight = kw["lineweight"]
        if "newname" in kw and kw["newname"] != name: L.dxf.name = kw["newname"]

    def delete_layer(self, name):
        if name in ("0", "Defpoints"): raise CadError("Layer 0 and Defpoints cannot be deleted")
        if any(e.dxf.layer == name for e in self.msp): raise CadError(f"Layer {name} contains objects")
        self.doc.layers.remove(name)

    def purge(self):
        n = 0
        used = {e.dxf.layer for e in self.msp}
        for L in list(self.doc.layers):
            if L.dxf.name not in used and L.dxf.name not in ("0", "Defpoints") and L.dxf.name != self.cur["layer"]: self.doc.layers.remove(L.dxf.name); n += 1
        ins = {e.dxf.name for e in self.msp if e.dxftype() == "INSERT"}
        for b in list(self.doc.blocks):
            if not b.name.startswith("*") and b.name not in ins and not b.name.startswith("_"): self.doc.blocks.delete_block(b.name, safe=False); n += 1
        return n

    def linetypes(self): return [lt.dxf.name for lt in self.doc.linetypes if not lt.dxf.name.startswith("*")]

    # ------------------------------------------------------------------ clipboard
    def to_clip(self, handles) -> bytes:
        from ezdxf.addons.importer import Importer
        tmp = ezdxf.new("R2018", setup=True); imp = Importer(self.doc, tmp); ents = [e for e in self._editable(handles)]
        imp.import_entities(ents, tmp.modelspace()); imp.finalize(); s = io.StringIO(); tmp.write(s); return s.getvalue().encode("utf-8")

    def from_clip(self, data: bytes, dx=0.0, dy=0.0):
        from ezdxf.addons.importer import Importer
        src = ezdxf.read(io.StringIO(data.decode("utf-8"))); imp = Importer(src, self.doc); ents = list(src.modelspace())
        imp.import_entities(ents, self.msp); imp.finalize()
        new = [e for e in self.msp if e.dxf.handle not in getattr(self, "_known", set())]
        return ents


# ------------------------------------------------------------------ pola hatch
def hatch_pattern_lines(rings, name, scale=1.0, angle_deg=0.0):
    """Garis-garis pola hatch (kontinu) dipotong oleh batas. rings: [ndarray]. -> [ndarray 2x2]."""
    from ezdxf.tools import pattern as ezp
    from shapely.geometry import Polygon, LineString, MultiPolygon
    from shapely.ops import unary_union
    pats = ezp.load()
    pat = pats.get((name or "ANSI31").upper()) or pats.get("ANSI31")
    if not pat: return []
    polys = [Polygon(r) for r in rings if len(r) >= 3]
    if not polys: return []
    # even-odd: simetris-beda berurutan
    shape = polys[0]
    for p in polys[1:]: shape = shape.symmetric_difference(p)
    if shape.is_empty: return []
    minx, miny, maxx, maxy = shape.bounds; diag = math.hypot(maxx - minx, maxy - miny); cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    out = []; rot = math.radians(angle_deg)
    for fam in pat[:6]:
        a_deg, base, offset, dashes = fam; a = math.radians(a_deg) + rot; ca, sa = math.cos(a), math.sin(a)
        ox, oy = offset[0] * scale, offset[1] * scale
        # jarak antar garis tegak lurus arah a
        sp = abs(-sa * ox + ca * oy) if True else 0
        along_shift = ca * ox + sa * oy
        if sp < 1e-9: continue
        # indeks garis yang menutupi bounding: proyeksi pusat ke normal
        nrm = (-sa, ca); b0 = (base[0] * scale, base[1] * scale); bcx, bcy = b0[0] * math.cos(rot) - b0[1] * math.sin(rot), b0[0] * math.sin(rot) + b0[1] * math.cos(rot)
        d_center = (cx - bcx) * nrm[0] + (cy - bcy) * nrm[1]; k0 = int(math.floor((d_center - diag) / sp)); k1 = int(math.ceil((d_center + diag) / sp))
        if k1 - k0 > 4000: continue
        for k in range(k0, k1 + 1):
            px, py = bcx + k * (-sa * sp), bcy + k * (ca * sp)
            # titik pada garis ke-k: pindahkan sepanjang normal sejauh k*sp
            px, py = bcx + nrm[0] * k * sp, bcy + nrm[1] * k * sp
            t0 = (cx - px) * ca + (cy - py) * sa
            seg = LineString([(px + ca * (t0 - diag), py + sa * (t0 - diag)), (px + ca * (t0 + diag), py + sa * (t0 + diag))]).intersection(shape)
            geoms = [seg] if seg.geom_type == "LineString" else list(getattr(seg, "geoms", []))
            for gm in geoms:
                if gm.geom_type == "LineString" and gm.length > 1e-9: out.append(np.array(gm.coords)[[0, -1]])
    return out
