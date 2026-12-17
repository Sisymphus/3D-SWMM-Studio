"""Potongan melintang jalan (ROW) yang bisa dibangun sendiri, diimpor dari CAD (DXF) atau PDF, plus posisi saluran terhadap jalan.
Juga membaca angka dimensi dari gambar detail precast (DXF / PDF) untuk mengisi profil saluran (core.section)."""
from __future__ import annotations
import re, math
from dataclasses import dataclass, field, asdict

KINDS = ["MEDIAN", "ASPAL", "KANSTIN", "PAVING BLOCK", "TAMAN", "SALURAN", "SLOPE TAMAN UTILITY", "BAHU", "TROTOAR", "UTILITY", "LAIN"]
COLORS = {"MEDIAN": "#3f8f4f", "ASPAL": "#5d6066", "KANSTIN": "#b8b8b8", "PAVING BLOCK": "#b97a3e", "TAMAN": "#5fae5f", "SALURAN": "#3d7fd1",
          "SLOPE TAMAN UTILITY": "#a8a35c", "BAHU": "#8c8575", "TROTOAR": "#c9a27a", "UTILITY": "#a98fd0", "LAIN": "#999999"}


@dataclass
class XS:
    name: str
    right: list = field(default_factory=list)     # [[jenis, lebar_m, kemiringan_%]] dari as ke luar
    left: list | None = None                      # None = cermin dari kanan
    unit: str = ""                                # tipe saluran di strip SALURAN (mis. U150), info saja
    channel_depth: float = 0.0                    # kedalaman saluran dari muka tanah di strip SALURAN (m), 0 = ikut model

    def half(self, side="R"): return self.right if (side == "R" or self.left is None) else self.left
    def half_width(self, side="R"): return sum(float(s[1]) for s in self.half(side))
    def row(self): return self.half_width("R") + self.half_width("L")

    def zone(self, kind, side="R"):
        """(offset_dalam, offset_luar) dari as untuk strip pertama berjenis `kind`; None bila tidak ada."""
        a = 0.0
        for k, w, *_ in self.half(side):
            if k == kind: return a, a + float(w)
            a += float(w)
        return None

    def asphalt_edge(self, side="R"):
        z = self.zone("ASPAL", side); return z[1] if z else 0.0

    def to_dict(self): return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(name=d["name"], right=[list(x) for x in d.get("right", [])], left=[list(x) for x in d["left"]] if d.get("left") else None, unit=d.get("unit", ""), channel_depth=d.get("channel_depth", 0.0))


def from_template(cls_name: str) -> XS:
    """Template ROW bawaan (core.row_sections) menjadi XS yang bisa diedit."""
    from .row_sections import TEMPLATES
    slope = {"ASPAL": 2.0, "KANSTIN": 0.0, "PAVING BLOCK": 1.0, "TAMAN": 0.0, "SALURAN": 0.0, "SLOPE TAMAN UTILITY": 0.0, "MEDIAN": 0.0}
    return XS(cls_name, [[k, float(w), slope.get(k, 0.0)] for k, w, _ in TEMPLATES[cls_name]])


FORM_KINDS = [("MEDIAN", "Median"), ("ASPAL", "Road (asphalt)"), ("KANSTIN", "Kerb"), ("PAVING BLOCK", "Sidewalk (trotoar)"),
              ("TAMAN", "Landscape"), ("SALURAN", "Drain strip"), ("SLOPE TAMAN UTILITY", "Utility / slope")]


def xs_from_widths(name, right: dict, left: dict, slopes: dict | None = None) -> XS:
    """Section dari lebar per jenis (kiri & kanan boleh beda, 0 = tidak ada), urut as -> luar."""
    sl = {"ASPAL": 2.0, "PAVING BLOCK": 1.0, **(slopes or {})}
    side = lambda d: [[k, float(d[k]), sl.get(k, 0.0)] for k, _ in FORM_KINDS if float(d.get(k, 0) or 0) > 0]
    r, l = side(right), side(left)
    return XS(name, r, None if r == l else l)


def register(xs: XS):
    """Daftarkan section buatan sendiri ke TEMPLATES (fungsi tabel/ekspor lama mencari kelas ROW di sana). shortcut: sisi kanan saja, kiri tidak dibedakan di tabel lama."""
    from .row_sections import TEMPLATES, _KIND_LAYER
    TEMPLATES[xs.name] = [(k, float(w), _KIND_LAYER.get(k, "RD_TAMAN")) for k, w, *_ in xs.right]


def apply_to_road(xs: XS, road):
    """Isi parameter Road dari XS: lebar perkerasan, kemiringan melintang, bahu = kanstin + paving + taman."""
    road.half_width_right, road.half_width_left = xs.asphalt_edge("R"), xs.asphalt_edge("L")
    a = next((s for s in xs.right if s[0] == "ASPAL"), None)
    if a and a[2]: road.cross_slope = abs(float(a[2])) / 100.0
    sh = [s for s in xs.right if s[0] in ("KANSTIN", "PAVING BLOCK", "TAMAN", "BAHU", "TROTOAR")]
    if sh: road.shoulder_width = sum(float(s[1]) for s in sh)


def place_channels(road_project, xs: XS, links, road_name: str, side="R"):
    """Offset TEPI DALAM saluran dari as = tepi dalam strip SALURAN. Mengembalikan jumlah placement yang diubah."""
    z = xs.zone("SALURAN", side)
    if z is None: raise ValueError("The section has no SALURAN strip")
    n = 0
    for l in links:
        p = road_project.placements.get(l)
        if p is not None and p.road == road_name: p.offset, p.side = z[0], side; n += 1
    return n


def road_from_polyline(name, pts, z0=0.0, z1=None, xs: XS | None = None):
    """Road baru dari polyline (x, y) hasil gambar / CAD: station = panjang kumulatif, elevasi as linear z0 -> z1."""
    from .road import Road
    if len(pts) < 2: raise ValueError("a road needs at least two points")
    st = [0.0]
    for a, b in zip(pts, pts[1:]): st.append(st[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    z1 = z0 if z1 is None else z1; L = st[-1] or 1.0
    r = Road(name=name, profile=[(0.0, z0), (L, z1)], centerline=[(float(x), float(y)) for x, y in pts])
    if xs: apply_to_road(xs, r)
    return r


# ------------------------------------------------------------------------------------------------ angka dimensi dari DXF / PDF
_NUM = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*$")


def _val(t):
    m = _NUM.match(t or "")
    return float(m.group(1).replace(",", ".")) if m else None


def numbers_from_dxf(path):
    """[{v, x, y, vert, src}] dari TEXT / MTEXT numerik dan DIMENSION. vert = teks / dimensi vertikal."""
    import ezdxf
    doc = ezdxf.readfile(path); out = []
    for e in doc.modelspace():
        t = e.dxftype()
        if t in ("TEXT", "MTEXT"):
            v = _val(e.dxf.text if t == "TEXT" else e.plain_text())
            if v is None: continue
            p = e.dxf.insert; rot = e.dxf.get("rotation", 0.0) or 0.0
            out.append(dict(v=v, x=p.x, y=p.y, vert=abs(math.sin(math.radians(rot))) > 0.7, src=t))
        elif t == "DIMENSION":
            try: m = float(e.get_measurement())
            except Exception: continue
            tm = e.dxf.get("text_midpoint", None) or e.dxf.defpoint
            ang = e.dxf.get("angle", 0.0) or 0.0
            out.append(dict(v=round(m, 3), x=tm.x, y=tm.y, vert=abs(math.sin(math.radians(ang))) > 0.7, src="DIM"))
    return out


def numbers_from_pdf(path, page=0):
    """Sama seperti numbers_from_dxf, dari teks PDF (teks harus teks asli, bukan huruf yang sudah diubah jadi garis). Koordinat: y ke atas."""
    import pdfplumber
    out = []
    with pdfplumber.open(path) as pdf:
        pg = pdf.pages[page]; H = float(pg.height)
        ch = pg.chars
        up = [c for c in ch if c.get("upright", True)]; rot = [c for c in ch if not c.get("upright", True)]
        for w in pg.extract_words(keep_blank_chars=False, use_text_flow=False, extra_attrs=["upright"]):
            if not w.get("upright", True): continue
            v = _val(w["text"])
            if v is not None: out.append(dict(v=v, x=(w["x0"] + w["x1"]) / 2, y=H - (w["top"] + w["bottom"]) / 2, vert=False, src="PDF"))
        cols = {}
        for c in rot: cols.setdefault(round(c["x0"] / 2), []).append(c)
        for cs in cols.values():
            cs.sort(key=lambda c: -c["top"]); buf = []; last = None
            for c in cs + [None]:
                if c is not None and last is not None and abs(c["top"] - last["top"]) < 1.6 * (last["bottom"] - last["top"]) and c["text"].strip(): buf.append(c); last = c; continue
                if buf:
                    v = _val("".join(b["text"] for b in buf))
                    if v is not None: out.append(dict(v=v, x=sum(b["x0"] + b["x1"] for b in buf) / (2 * len(buf)), y=H - sum(b["top"] + b["bottom"] for b in buf) / (2 * len(buf)), vert=True, src="PDF"))
                buf = [c] if (c is not None and c["text"].strip()) else []; last = c
    return out


def strips_from_numbers(nums, tol=0.02):
    """Baris dimensi horizontal terbaik -> strip [(x, lebar)] terurut dari kiri. Baris = angka horizontal dengan y hampir sama, minimal 3 angka;
    dipilih baris yang jumlahnya paling cocok dengan satu angka total di baris lain. Mengembalikan (strips, total_terbaca)."""
    hz = sorted((n for n in nums if not n["vert"]), key=lambda n: -n["y"])
    if not hz: return [], None
    span = (max(n["y"] for n in hz) - min(n["y"] for n in hz)) or 1.0; rows = []
    for n in hz:
        for r in rows:
            if abs(r[0]["y"] - n["y"]) <= max(span * 0.004, 1e-6): r.append(n); break
        else: rows.append([n])
    best = None
    for r in rows:
        if len(r) < 3: continue
        s = sum(n["v"] for n in r); others = [n["v"] for q in rows if q is not r for n in q]
        hit = min((abs(s - o) / max(o, 1e-9) for o in others), default=1.0)
        if best is None or hit < best[0] - 1e-9 or (abs(hit - best[0]) < 1e-9 and len(r) > len(best[1])): best = (hit, r)
    if best is None: return [], None
    r = sorted(best[1], key=lambda n: n["x"]); tot = sum(n["v"] for n in r)
    return [(n["x"], n["v"]) for n in r], tot


def profile_from_numbers(nums):
    """Tebak ukuran U-ditch dari angka dimensi sebuah detail precast (satuan mm). Mengembalikan dict (m) yang bisa dikoreksi di editor:
    B (lebar dalam), t_top, t_wall (dasar), H (tinggi dalam), t_base, bedding. Hanya tebakan; hasilnya harus dicek terhadap gambar."""
    hz = [n["v"] for n in nums if not n["vert"] and n["v"] > 0]; vt = [n["v"] for n in nums if n["vert"] and n["v"] > 0]
    if not hz: return {}
    unit = 1000.0 if max(hz + vt) > 30 else 1.0
    r = {}
    ws = sorted(set(hz), reverse=True)
    for out_ in ws:                                  # lebar luar = angka terbesar yang sama dengan dalam + 2 tebal kecil
        for inn in ws:
            if inn >= out_: continue
            t = (out_ - inn) / 2
            if 0.02 * out_ <= t <= 0.25 * out_ and hz.count(t) >= 1: r["B"] = inn / unit; r["t_top"] = t / unit; break
        if "B" in r: break
    if "B" not in r: r["B"] = ws[0] / unit
    if r.get("t_top") is not None:
        bigger = sorted({v for v in hz if v > r["t_top"] * unit and v < r["B"] * unit * 0.5 and hz.count(v) >= 2})   # tebal muncul berpasangan (kiri + kanan)
        if bigger: r["t_wall"] = bigger[0] / unit            # tebal di dasar (angka tebal berikutnya, sering 140 vs 80)
    vs = sorted(set(vt), reverse=True)
    if vs:
        r["H_total"] = vs[0] / unit
        if len(vs) > 1: r["H"] = vs[1] / unit
        small = [v for v in vs if 60 <= v <= 300]
        if small: r["t_base"] = small[-1] / unit if small[-1] >= 100 else small[0] / unit
        if "H" in r and "t_base" in r and abs(r["H_total"] - r["H"] - r["t_base"]) > 0.02: r["note"] = "heights do not add up (total != inner + base): check the vertical dimensions"
    if 100 in hz or 100 in vt: r["bedding"] = 0.10
    return r
