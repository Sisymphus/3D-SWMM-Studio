"""Data jalan + hubungan potongan melintang saluran terhadap jalan.

Konvensi: x = jarak lateral dari as (crown) jalan, + ke kanan, - ke kiri (satuan m).
          z = elevasi (m, datum sama dengan invert node SWMM).
Satuan SI. Model ini sidecar (file *.road.json), karena .inp SWMM tidak punya konsep alinemen jalan.
"""
from __future__ import annotations
import json, csv, bisect
from dataclasses import dataclass, field, asdict
from .inp import Conduit, Node

CLOSED_SHAPES = ("CIRCULAR", "RECT_CLOSED", "EGG", "HORSESHOE", "ARCH")


@dataclass
class Road:
    name: str
    profile: list[tuple[float, float]]          # (station, elevasi crown/as jalan), urut station
    half_width_left: float = 3.5                # lebar perkerasan dari as ke tepi kiri
    half_width_right: float = 3.5
    cross_slope: float = 0.02                   # kemiringan melintang perkerasan (m/m), turun ke tepi
    shoulder_width: float = 1.0                 # bahu
    shoulder_slope: float = 0.04
    outer_slope: float = 0.0                    # kemiringan tanah di luar bahu (0 = datar)
    curb_height: float = 0.0
    centerline: list = field(default_factory=list)   # geometri as jalan (x,y) dari CAD, untuk peta 2D
    row_runs: list = field(default_factory=list)     # [[jarak_awal, jarak_akhir, "ROW 50"]] sepanjang as -> peta 2D digambar penuh sesuai skala (core.row_sections.TEMPLATES)

    def __post_init__(self):
        self.profile = sorted((float(s), float(z)) for s, z in self.profile)

    def crown(self, sta: float) -> float:
        p = self.profile
        if len(p) == 1:
            return p[0][1]
        xs = [a for a, _ in p]
        if sta <= xs[0]:
            i = 1
        elif sta >= xs[-1]:
            i = len(p) - 1
        else:
            i = bisect.bisect_right(xs, sta)
        (s0, z0), (s1, z1) = p[i - 1], p[i]
        return z0 + (z1 - z0) * (sta - s0) / (s1 - s0) if s1 != s0 else z0

    def long_slope(self, s0: float, s1: float) -> float:
        return (self.crown(s1) - self.crown(s0)) / (s1 - s0) if s1 != s0 else 0.0

    def surface(self, sta: float, x: float) -> float:
        """Elevasi permukaan (perkerasan -> bahu -> tanah luar) pada offset x."""
        zc = self.crown(sta)
        w = self.half_width_right if x >= 0 else self.half_width_left
        a = abs(x)
        z_edge = zc - self.cross_slope * w
        if a <= w:
            return zc - self.cross_slope * a
        if a <= w + self.shoulder_width:
            return z_edge - self.shoulder_slope * (a - w)
        z_sh = z_edge - self.shoulder_slope * self.shoulder_width
        return z_sh - self.outer_slope * (a - w - self.shoulder_width)

    def edge_x(self, side: str) -> float:
        return self.half_width_right if side == "R" else -self.half_width_left


@dataclass
class Placement:
    """Posisi satu conduit terhadap jalan."""
    link: str
    road: str
    sta_up: float            # station jalan di ujung hulu saluran
    sta_down: float          # station jalan di ujung hilir
    side: str = "R"          # sisi jalan: L / R
    offset: float = 4.5      # jarak dari as jalan ke TEPI DALAM saluran (m)


@dataclass
class RoadProject:
    roads: dict[str, Road] = field(default_factory=dict)
    placements: dict[str, Placement] = field(default_factory=dict)  # key = nama link
    min_cover: float = 0.6        # tebal tutup min. gorong-gorong di bawah permukaan jalan (m)
    min_freeboard: float = 0.15   # jagaan min. muka air thd tepi jalan (m)
    top_rules: dict = field(default_factory=dict)   # link -> (mode, lebihan, nilai_abs): aturan tinggi bibir dinding
    ground: dict = field(default_factory=dict)      # node -> elevasi tanah/jalan (m), dipakai utk top saluran & precast fit
    xs: dict = field(default_factory=dict)          # nama -> core.xs.XS sebagai dict: potongan melintang jalan (ROW) buatan sendiri / hasil impor
    sections: dict = field(default_factory=dict)    # link -> parameter profil (core.section.Section sebagai dict): tebal, tulangan, unit precast / cor konvensional
    families: dict = field(default_factory=dict)    # kategori -> {nama type: parameter}: lihat core.families
    fam_of: dict = field(default_factory=dict)      # link -> {"Channel": nama type, "Raise": nama type}
    dem: str = ""                                   # berkas DEM / terrain untuk tampilan 3D dan elevasi tanah node
    components: dict = field(default_factory=dict)  # id -> components.Component (bak, terjunan, tangga, gorong-gorong, inlet)

    # ---------- IO ----------
    @classmethod
    def load(cls, path: str) -> "RoadProject":
        d = json.load(open(path, encoding="utf-8"))
        p = cls(min_cover=d.get("min_cover", 0.6), min_freeboard=d.get("min_freeboard", 0.15))
        p.top_rules = {k: tuple(v) for k, v in d.get("top_rules", {}).items()}
        p.ground = {k: float(v) for k, v in d.get("ground", {}).items()}
        p.sections = {k: dict(v) for k, v in d.get("sections", {}).items()}
        p.xs = {k: dict(v) for k, v in d.get("xs", {}).items()}
        from . import xs as _xs
        for k, v in p.xs.items():
            try: _xs.register(_xs.XS.from_dict(v))
            except Exception: pass
        p.dem = d.get("dem", ""); p.families = d.get("families", {}); p.fam_of = d.get("fam_of", {})
        from .components import from_json
        p.components = from_json(d.get("components"))
        for r in d.get("roads", []):
            p.roads[r["name"]] = Road(**r)
        for pl in d.get("placements", []):
            p.placements[pl["link"]] = Placement(**pl)
        return p

    def save(self, path: str):
        d = {"min_cover": self.min_cover, "min_freeboard": self.min_freeboard, "top_rules": {k: list(v) for k, v in self.top_rules.items()}, "families": self.families, "fam_of": self.fam_of, "ground": self.ground, "sections": self.sections, "xs": self.xs, "dem": self.dem,
             "components": __import__("swmmstudio.core.components", fromlist=["x"]).to_json(self.components),
             "roads": [asdict(r) for r in self.roads.values()],
             "placements": [asdict(x) for x in self.placements.values()]}
        json.dump(d, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    @staticmethod
    def read_profile_csv(path: str) -> list[tuple[float, float]]:
        """CSV dua kolom: station, elevasi (header opsional)."""
        out = []
        for row in csv.reader(open(path, encoding="utf-8-sig")):
            try:
                out.append((float(row[0]), float(row[1])))
            except (ValueError, IndexError):
                continue
        return out


# ---------------------------------------------------------------------------
@dataclass
class SectionResult:
    link: str
    sta: float
    road_name: str
    side: str
    shape: str
    # geometri untuk gambar (x, z)
    road_line: list[tuple[float, float]]
    channel_poly: list[tuple[float, float]]
    invert: float
    top: float
    wse: float | None
    road_edge_z: float           # permukaan jalan di tepi dalam saluran
    # hasil cek
    depth_below_road: float      # permukaan jalan - dasar saluran
    cover: float | None          # tutup (hanya saluran tertutup)
    freeboard: float | None      # permukaan jalan - muka air maks
    flags: list[str]


def channel_outline(c: Conduit, invert: float, x_in: float, side: str):
    """Poligon penampang saluran (x,z). x_in = tepi dalam (terdekat as jalan); melebar menjauhi jalan."""
    s = 1.0 if side == "R" else -1.0
    d, w = c.depth, c.width
    if c.shape == "TRAPEZOIDAL":
        zl, zr = c.side_slopes
        # talud sisi dekat jalan = sisi dalam
        z_in, z_out = (zl, zr) if side == "R" else (zr, zl)
        top_w = z_in * d + w + z_out * d
        x0 = x_in
        pts = [(x0, invert + d), (x0 + s * z_in * d, invert),
               (x0 + s * (z_in * d + w), invert), (x0 + s * top_w, invert + d)]
    elif c.shape == "CIRCULAR":
        import math
        r = d / 2
        cx = x_in + s * r
        pts = [(cx + r * math.cos(a), invert + r + r * math.sin(a))
               for a in [i * 2 * math.pi / 48 for i in range(48)]]
    else:  # RECT_OPEN / RECT_CLOSED / lainnya -> persegi
        pts = [(x_in, invert + d), (x_in, invert), (x_in + s * w, invert), (x_in + s * w, invert + d)]
    return pts


def evaluate_section(proj: RoadProject, link: str, conduits: dict[str, Conduit],
                     nodes: dict[str, Node], frac: float = 0.0,
                     max_head: dict[str, float] | None = None) -> SectionResult:
    """Potongan melintang di posisi `frac` (0=hulu, 1=hilir) sepanjang conduit."""
    pl = proj.placements[link]
    road = proj.roads[pl.road]
    c = conduits[link]
    inv_up = nodes[c.from_node].invert + c.in_offset
    inv_dn = nodes[c.to_node].invert + c.out_offset
    invert = inv_up + (inv_dn - inv_up) * frac
    sta = pl.sta_up + (pl.sta_down - pl.sta_up) * frac
    s = 1.0 if pl.side == "R" else -1.0
    x_in = s * abs(pl.offset)

    # garis permukaan jalan sepanjang lebar tampilan
    xe = road.edge_x(pl.side)
    reach = abs(pl.offset) + (c.width + (sum(c.side_slopes) * c.depth if c.shape == "TRAPEZOIDAL" else 0)) + 2.0
    xs = [-(road.half_width_left + road.shoulder_width + 2.0), 0.0, road.half_width_right + road.shoulder_width + 2.0]
    xs += [xe, s * reach, -xe]
    xs = sorted(set(xs + [-road.half_width_left, road.half_width_right,
                          -(road.half_width_left + road.shoulder_width),
                          road.half_width_right + road.shoulder_width]))
    road_line = [(x, road.surface(sta, x)) for x in xs]

    poly = channel_outline(c, invert, x_in, pl.side)
    top = invert + c.depth
    z_road = road.surface(sta, x_in)

    wse = None
    if max_head:
        h_up, h_dn = max_head.get(c.from_node), max_head.get(c.to_node)
        if h_up is not None and h_dn is not None:
            wse = h_up + (h_dn - h_up) * frac

    closed = c.shape in CLOSED_SHAPES
    cover = (z_road - top) if closed else None
    free = (z_road - wse) if wse is not None else None
    flags = []
    if closed and cover < proj.min_cover:
        flags.append(f"Cover {cover:.2f} m < min {proj.min_cover:.2f} m")
    if not closed and top > z_road + 1e-6:
        flags.append("Channel top edge above road surface")
    if free is not None:
        if free < 0:
            flags.append(f"Max water level {-free:.2f} m ABOVE the road surface (overtopping onto the road)")
        elif free < proj.min_freeboard:
            flags.append(f"Freeboard {free:.2f} m < min {proj.min_freeboard:.2f} m")
    if invert > z_road:
        flags.append("Channel bed above road surface")
    return SectionResult(link, sta, road.name, pl.side, c.shape, road_line, poly, invert, top,
                         wse, z_road, z_road - invert, cover, free, flags)


def longitudinal_profile(proj: RoadProject, link: str, conduits, nodes, n: int = 21,
                         max_head=None) -> list[SectionResult]:
    return [evaluate_section(proj, link, conduits, nodes, i / (n - 1), max_head) for i in range(n)]
