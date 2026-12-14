"""Backdrop (latar peta) dari DXF/DWG terskala, gambar (PNG/JPG/TIF/BMP) dan PDF.  Tanpa Qt.

Semua jenis backdrop dipetakan ke koordinat dunia (koordinat model, meter) dengan transformasi similaritas
(skala + rotasi + geser) yang ditulis sebagai bilangan kompleks:   world = a * p + b
  * DXF    : p = x + i*y (satuan gambar)      -> a = faktor satuan -> meter (mis. mm = 0.001), b = geser
  * raster : p = u - i*v (piksel, v ke bawah) -> a = meter/piksel * e^{i*rotasi}
Kalibrasi 2 titik = cari a, b dari dua pasangan (titik di gambar, koordinat nyata).
"""
from __future__ import annotations
import json
import math
import os
from dataclasses import dataclass, field

import numpy as np

UNIT_NAMES = {"auto": 0.0, "mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "inch": 0.0254, "ft": 0.3048}
INSUNITS = {0: 1.0, 1: 0.0254, 2: 0.3048, 3: 1609.344, 4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0, 10: 0.9144, 14: 0.1, 15: 10.0, 16: 100.0}
RASTER_EXT = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp")


class BackdropError(Exception):
    pass


def kind_of(path: str) -> str:
    e = os.path.splitext(path)[1].lower()
    if e in (".dxf", ".dwg"): return "dxf"
    if e == ".pdf": return "pdf"
    if e in RASTER_EXT: return "image"
    raise BackdropError(f"Unsupported backdrop file type: {e or path}")


# ------------------------------------------------------------------ transformasi
def solve_two_point(p1: complex, p2: complex, w1: complex, w2: complex):
    """Similaritas yang memetakan p1->w1, p2->w2.  Mengembalikan (a, b)."""
    d = p2 - p1
    if abs(d) < 1e-12: raise BackdropError("The two calibration points are identical.")
    if abs(w2 - w1) < 1e-12: raise BackdropError("The two real-world points are identical.")
    a = (w2 - w1) / d
    return a, w1 - a * p1


def solve_scale_only(p1: complex, p2: complex, w1: complex, a_old: complex, real_dist: float):
    """Hanya jarak nyata diketahui: skala diubah (arah/rotasi tetap), titik 1 tetap pada tempatnya."""
    d = abs(p2 - p1) * abs(a_old)
    if d < 1e-12 or real_dist <= 0: raise BackdropError("Invalid distance.")
    a = a_old * (real_dist / d)
    return a, w1 - a * p1


def place_raster(w_px: int, h_px: int, x0: float, y0: float, m_per_px: float, rot_deg: float = 0.0):
    """(x0, y0) = koordinat dunia sudut KIRI-BAWAH gambar."""
    a = m_per_px * complex(math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg)))
    return a, complex(x0, y0) - a * complex(0, -h_px)


def read_world_file(img_path: str, w_px: int, h_px: int):
    """Cari world file (.pgw/.jgw/.tfw/.wld ...). Mengembalikan (a, b) atau None."""
    base, ext = os.path.splitext(img_path); e = ext.lower().lstrip(".")
    short = {"png": "pgw", "jpg": "jgw", "jpeg": "jgw", "tif": "tfw", "tiff": "tfw", "bmp": "bpw", "gif": "gfw"}.get(e, "")
    for cand in ([base + "." + short] if short else []) + [base + "." + e + "w", base + ".wld"]:
        if not os.path.exists(cand): continue
        try:
            v = [float(x) for x in open(cand).read().split()[:6]]
            if len(v) < 6: continue
            A, D, B, E, C, F = v
            a = complex((A - E) / 2, (B + D) / 2)
            if abs(a) < 1e-12: continue
            return a, complex(C - 0.5 * (A + B), F - 0.5 * (D + E))
        except Exception:
            continue
    return None


# ------------------------------------------------------------------ kelas utama
@dataclass
class Backdrop:
    name: str
    kind: str                       # dxf | image | pdf
    path: str
    visible: bool = True
    opacity: float = 0.65
    locked: bool = False
    a: complex = 1 + 0j
    b: complex = 0j
    page: int = 0
    dpi: float = 150.0
    plot_scale: float = 0.0         # 1:N untuk PDF (0 = belum diketahui)
    unit_mode: str = "auto"         # dxf: auto|mm|cm|m|ft|inch
    layers_off: set = field(default_factory=set)
    georef: bool = True             # False = posisi sementara, belum dikalibrasi
    # --- runtime (tidak disimpan)
    img: object = None              # PIL.Image (raster)
    img_size: tuple = (0, 0)        # (w, h) piksel pada img
    pdf_pt: tuple = (0.0, 0.0)
    xy: np.ndarray = None          # (M,2) vertex mentah DXF
    offs: np.ndarray = None        # (K+1,) indeks awal polyline
    pl_layer: list = field(default_factory=list)
    pl_rgb: list = field(default_factory=list)
    texts: list = field(default_factory=list)      # (x, y, tinggi, teks, rgb, layer)
    layers: dict = field(default_factory=dict)     # nama -> rgb
    note: str = ""
    _qimg: object = None
    _qsmall: object = None
    _cache_key: object = None
    _wxy: np.ndarray = None
    _bbox: np.ndarray = None
    ver: int = 0

    # --- transformasi
    def to_world(self, p: complex) -> complex: return self.a * p + self.b
    def to_pixel(self, w: complex) -> complex: return (w - self.b) / self.a

    def set_transform(self, a: complex, b: complex, georef: bool = True):
        self.a, self.b, self.georef = a, b, georef; self._wxy = None; self.ver += 1

    def scale_m_per_unit(self) -> float: return abs(self.a)
    def rotation_deg(self) -> float: return math.degrees(math.atan2(self.a.imag, self.a.real))

    def raster_corners(self):
        """4 sudut gambar (kiri-atas, kanan-atas, kanan-bawah, kiri-bawah) dalam koordinat dunia."""
        w, h = self.img_size
        return [self.to_world(complex(u, -v)) for u, v in ((0, 0), (w, 0), (w, h), (0, h))]

    # --- DXF
    def _build_world(self):
        if self.xy is None or len(self.xy) == 0:
            self._wxy = np.zeros((0, 2)); self._bbox = np.zeros((0, 4)); return
        ar, ai, br, bi = self.a.real, self.a.imag, self.b.real, self.b.imag
        x, y = self.xy[:, 0], self.xy[:, 1]
        self._wxy = np.stack([ar * x - ai * y + br, ai * x + ar * y + bi], axis=1)
        k = len(self.offs) - 1
        bb = np.zeros((k, 4))
        for i in range(k):
            seg = self._wxy[self.offs[i]:self.offs[i + 1]]
            bb[i] = (seg[:, 0].min(), seg[:, 1].min(), seg[:, 0].max(), seg[:, 1].max())
        self._bbox = bb

    def world_xy(self) -> np.ndarray:
        if self._wxy is None: self._build_world()
        return self._wxy

    def world_bbox(self) -> np.ndarray:
        if self._wxy is None: self._build_world()
        return self._bbox

    def polylines_world(self, max_vertices: int = 60000):
        """Daftar polyline dunia (untuk snap), hanya layer yang aktif."""
        if self.kind != "dxf" or self.xy is None: return []
        W = self.world_xy(); out = []; n = 0
        for i in range(len(self.offs) - 1):
            if self.pl_layer[i] in self.layers_off: continue
            seg = W[self.offs[i]:self.offs[i + 1]]; n += len(seg)
            if n > max_vertices: break
            out.append([(float(x), float(y)) for x, y in seg])
        return out

    def extent(self):
        """(xmin, ymin, xmax, ymax) dunia, atau None."""
        if self.kind == "dxf":
            bb = self.world_bbox()
            if len(bb) == 0: return None
            return float(bb[:, 0].min()), float(bb[:, 1].min()), float(bb[:, 2].max()), float(bb[:, 3].max())
        if self.img is None: return None
        c = self.raster_corners(); xs = [z.real for z in c]; ys = [z.imag for z in c]
        return min(xs), min(ys), max(xs), max(ys)

    # --- serialisasi
    def to_dict(self, base_dir: str = "") -> dict:
        path = self.path
        try:
            if base_dir and os.path.splitdrive(path)[0] == os.path.splitdrive(base_dir)[0]: path = os.path.relpath(path, base_dir)
        except Exception: pass
        return dict(name=self.name, kind=self.kind, path=path, abspath=self.path, visible=self.visible, opacity=self.opacity, locked=self.locked,
                    a=[self.a.real, self.a.imag], b=[self.b.real, self.b.imag], page=self.page, dpi=self.dpi, plot_scale=self.plot_scale,
                    unit_mode=self.unit_mode, layers_off=sorted(self.layers_off), georef=self.georef)


def from_dict(d: dict, base_dir: str = "") -> Backdrop:
    path = d.get("path", "")
    cands = [os.path.join(base_dir, path) if base_dir and not os.path.isabs(path) else path, d.get("abspath", "")]
    path = next((c for c in cands if c and os.path.exists(c)), cands[0])
    bd = load_file(path, d.get("name"), page=d.get("page", 0), dpi=d.get("dpi", 150.0), unit_mode=d.get("unit_mode", "auto"), plot_scale=d.get("plot_scale", 0.0))
    bd.visible, bd.opacity, bd.locked = d.get("visible", True), d.get("opacity", 0.65), d.get("locked", False)
    bd.layers_off = set(d.get("layers_off", []))
    if "a" in d: bd.set_transform(complex(*d["a"]), complex(*d["b"]), d.get("georef", True))
    return bd


def save_list(path: str, items: list[Backdrop]):
    base = os.path.dirname(os.path.abspath(path))
    json.dump({"backdrops": [b.to_dict(base) for b in items]}, open(path, "w", encoding="utf-8"), indent=1)


def load_list(path: str) -> tuple[list[Backdrop], list[str]]:
    base = os.path.dirname(os.path.abspath(path)); out, errs = [], []
    for d in json.load(open(path, encoding="utf-8")).get("backdrops", []):
        try: out.append(from_dict(d, base))
        except Exception as e: errs.append(f"{d.get('name', '?')}: {e}")
    return out, errs


# ------------------------------------------------------------------ pemuat
def load_file(path: str, name: str | None = None, *, page: int = 0, dpi: float = 150.0, unit_mode: str = "auto", plot_scale: float = 0.0,
              max_px: int = 7000) -> Backdrop:
    if not os.path.exists(path): raise BackdropError(f"File not found: {path}")
    k = kind_of(path); bd = Backdrop(name or os.path.basename(path), k, path, page=page, dpi=dpi, unit_mode=unit_mode, plot_scale=plot_scale)
    if k == "dxf": _load_dxf(bd)
    elif k == "image": _load_image(bd, max_px)
    else: _load_pdf(bd, max_px)
    return bd


def _aci_rgb(aci: int):
    try:
        from ezdxf import colors
        return tuple(colors.aci2rgb(aci))
    except Exception:
        return (120, 120, 120)


def _load_dxf(bd: Backdrop):
    import ezdxf
    from .cad import open_cad as _open_cad
    doc = _open_cad(bd.path)
    ins = int(doc.header.get("$INSUNITS", 0) or 0)
    f_auto = INSUNITS.get(ins, 1.0)
    f = UNIT_NAMES[bd.unit_mode] if bd.unit_mode != "auto" else f_auto
    bd.note = f"INSUNITS={ins} -> x{f_auto:g} m" if bd.unit_mode == "auto" else f"unit: {bd.unit_mode}"
    lay_rgb = {}
    for L in doc.layers:
        try: lay_rgb[L.dxf.name] = _aci_rgb(abs(L.color)) if not L.has_dxf_attrib("true_color") else tuple(ezdxf.colors.int2rgb(L.dxf.true_color))
        except Exception: lay_rgb[L.dxf.name] = (120, 120, 120)
    chunks, offs, lays, rgbs, texts = [], [0], [], [], []

    def col(e, layer):
        try:
            if e.dxf.hasattr("true_color"): return tuple(ezdxf.colors.int2rgb(e.dxf.true_color))
            c = e.dxf.get("color", 256)
            if 1 <= c <= 255: return _aci_rgb(c)
        except Exception: pass
        return lay_rgb.get(layer, (120, 120, 120))

    def add(pts, layer, rgb):
        if len(pts) >= 2:
            chunks.append(np.asarray(pts, dtype=float)[:, :2]); offs.append(offs[-1] + len(pts)); lays.append(layer); rgbs.append(rgb)

    def walk(entities, depth=0):
        for e in entities:
            t = e.dxftype(); layer = e.dxf.get("layer", "0"); rgb = col(e, layer)
            try:
                if t == "LINE": add([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)], layer, rgb)
                elif t == "LWPOLYLINE":
                    pts = [(q[0], q[1]) for q in e.get_points("xy")]
                    if e.has_arc: pts = [(v.x, v.y) for v in e.flattening(0.05 / max(f, 1e-9))]
                    if e.closed and pts: pts.append(pts[0])
                    add(pts, layer, rgb)
                elif t == "POLYLINE":
                    pts = [(v.x, v.y) for v in e.points()]
                    if e.is_closed and pts: pts.append(pts[0])
                    add(pts, layer, rgb)
                elif t in ("ARC", "CIRCLE", "ELLIPSE", "SPLINE"): add([(v.x, v.y) for v in e.flattening(0.05 / max(f, 1e-9))], layer, rgb)
                elif t in ("TEXT", "MTEXT"):
                    s = e.dxf.text if t == "TEXT" else e.plain_text()
                    p = e.dxf.insert; h = float(e.dxf.get("height", e.dxf.get("char_height", 0)) or 0)
                    if s and len(texts) < 4000: texts.append((p.x, p.y, h, s.replace("\n", " ")[:80], rgb, layer))
                elif t == "INSERT" and depth < 3:
                    walk(e.virtual_entities(), depth + 1)
            except Exception:
                continue

    walk(doc.modelspace())
    bd.xy = np.vstack(chunks) if chunks else np.zeros((0, 2)); bd.offs = np.asarray(offs, dtype=np.int64)
    bd.pl_layer, bd.pl_rgb, bd.texts = lays, rgbs, texts
    bd.layers = {n: lay_rgb.get(n, (120, 120, 120)) for n in sorted(set(lays) | {t[5] for t in texts})}
    bd.set_transform(complex(f, 0), 0j, True)


def _load_image(bd: Backdrop, max_px: int):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(bd.path)
    try: im.seek(0)
    except Exception: pass
    full = im.size
    im = im.convert("RGB")
    if max(im.size) > max_px:
        s = max_px / max(im.size); im = im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))), Image.LANCZOS)
    bd.img, bd.img_size = im, im.size
    wf = read_world_file(bd.path, *full)
    if wf:
        a, b = wf; s = im.size[0] / full[0]   # setelah downsample, 1 px baru = 1/s px lama
        # world = a*p_old + b, p_old = p_new / s
        bd.set_transform(a / s, b, True); bd.note = "world file found: georeferenced"
    else:
        bd.set_transform(*place_raster(bd.img_size[0], bd.img_size[1], 0.0, 0.0, 1.0), False); bd.note = "no georeference: calibrate it"


def _load_pdf(bd: Backdrop, max_px: int):
    try:
        import pypdfium2 as pdfium
    except ImportError as e:
        raise BackdropError("PDF backdrop needs the 'pypdfium2' package (pip install pypdfium2).") from e
    pdf = pdfium.PdfDocument(bd.path); n = len(pdf)
    bd.page = max(0, min(bd.page, n - 1)); pg = pdf[bd.page]
    wpt, hpt = pg.get_size(); bd.pdf_pt = (wpt, hpt)
    sc = min(bd.dpi / 72.0, max_px / max(wpt, hpt))
    im = pg.render(scale=sc).to_pil().convert("RGB")
    bd.img, bd.img_size = im, im.size; bd.dpi = sc * 72.0
    if bd.plot_scale > 0:
        mpp = bd.plot_scale * 0.0254 / bd.dpi      # meter dunia per piksel (1 pt = 1/72 in di kertas)
        bd.set_transform(*place_raster(im.size[0], im.size[1], 0.0, 0.0, mpp), False)
        bd.note = f"{n} page(s); plotted 1:{bd.plot_scale:g} - place/calibrate to georeference"
    else:
        bd.set_transform(*place_raster(im.size[0], im.size[1], 0.0, 0.0, 1.0), False); bd.note = f"{n} page(s); scale unknown - calibrate it"
    bd._pdf_pages = n


def pdf_page_count(path: str) -> int:
    import pypdfium2 as pdfium
    return len(pdfium.PdfDocument(path))


def fit_to_extent(bd: Backdrop, ext, margin: float = 1.1):
    """Taruh gambar raster sementara di tengah ekstensi model dan skalakan agar selebar ekstensi (georef=False)."""
    if bd.kind == "dxf" or bd.img is None or not ext: return
    x0, y0, x1, y1 = ext; w, h = bd.img_size
    mpp = max((x1 - x0) * margin / w, (y1 - y0) * margin / h) if (x1 > x0 or y1 > y0) else 1.0
    bd.set_transform(*place_raster(w, h, (x0 + x1) / 2 - w * mpp / 2, (y0 + y1) / 2 - h * mpp / 2, mpp), False)


def place_by_scale(bd: Backdrop, plot_scale: float, x0: float, y0: float, rot_deg: float = 0.0):
    """PDF/gambar hasil plot 1:N: m/piksel = N * 0.0254 / dpi.  (x0,y0) = koordinat sudut kiri-bawah."""
    mpp = plot_scale * 0.0254 / bd.dpi
    bd.plot_scale = plot_scale; bd.set_transform(*place_raster(bd.img_size[0], bd.img_size[1], x0, y0, mpp, rot_deg), True)
