"""Object snap ala AutoCAD (tanpa Qt, bisa diuji): node, endpoint/vertex, intersection, midpoint, nearest.

Geometri = polyline saluran, poligon catchment/reservoir, as jalan, + titik node SWMM. Semua dalam koordinat dunia (m).
"""
from __future__ import annotations
import math

MODES = ("node", "end", "int", "mid", "near")
MODE_LABEL = {"node": "Node", "end": "Endpoint/vertex", "int": "Intersection", "mid": "Midpoint", "near": "Nearest"}
PRIORITY = ("node", "end", "int", "mid", "near")           # urutan prioritas seperti AutoCAD


def _seg_closest(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1; L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L))
    return x1 + t * dx, y1 + t * dy


def _seg_inter(a, b):
    (x1, y1, x2, y2), (x3, y3, x4, y4) = a[:4], b[:4]
    d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(d) < 1e-12: return None
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d; u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
    if 0 <= t <= 1 and 0 <= u <= 1: return x1 + t * (x2 - x1), y1 + t * (y2 - y1)
    return None


class SnapEngine:
    def __init__(self):
        self.nodes: list[tuple[float, float, str]] = []; self.verts: list[tuple[float, float, str]] = []; self.segs: list[tuple] = []

    def set_geometry(self, nodes: dict | None = None, lines: dict | None = None, polygons: dict | None = None, roads: list | None = None):
        """nodes {nama:(x,y,...)}, lines {nama:[(x,y)..]}, polygons {nama:[(x,y)..]} (tertutup), roads [[(x,y)..]]."""
        self.nodes = [(v[0], v[1], k) for k, v in (nodes or {}).items()]; self.verts = []; self.segs = []
        def add(pts, label, closed=False):
            P = list(pts) + ([pts[0]] if closed and pts else [])
            for x, y in pts: self.verts.append((x, y, label))
            for a, b in zip(P[:-1], P[1:]):
                if a != b: self.segs.append((a[0], a[1], b[0], b[1], label))
        for k, P in (lines or {}).items(): add(P, k)
        for k, P in (polygons or {}).items(): add(P, k, True)
        for i, P in enumerate(roads or []): add(P, f"as jalan {i + 1}")

    def snap(self, x, y, aperture, modes=("node", "end", "mid", "int", "near")):
        """-> (mode, label, sx, sy) atau None. `aperture` dalam meter dunia."""
        ap2 = aperture * aperture; modes = set(modes)
        d2 = lambda a, b: (a - x) ** 2 + (b - y) ** 2
        near_segs = [s for s in self.segs if min(s[0], s[2]) - aperture <= x <= max(s[0], s[2]) + aperture and min(s[1], s[3]) - aperture <= y <= max(s[1], s[3]) + aperture]
        for m in PRIORITY:
            if m not in modes: continue
            best = None
            if m == "node":
                for nx, ny, lb in self.nodes:
                    d = d2(nx, ny)
                    if d <= ap2 and (best is None or d < best[0]): best = (d, lb, nx, ny)
            elif m == "end":
                for vx, vy, lb in self.verts:
                    d = d2(vx, vy)
                    if d <= ap2 and (best is None or d < best[0]): best = (d, lb, vx, vy)
            elif m == "int":
                for i in range(len(near_segs)):
                    for j in range(i + 1, len(near_segs)):
                        if near_segs[i][4] == near_segs[j][4]: continue
                        p = _seg_inter(near_segs[i], near_segs[j])
                        if p and d2(*p) <= ap2 and (best is None or d2(*p) < best[0]): best = (d2(*p), f"{near_segs[i][4]} × {near_segs[j][4]}", p[0], p[1])
            elif m == "mid":
                for s in near_segs:
                    mx, my = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2; d = d2(mx, my)
                    if d <= ap2 and (best is None or d < best[0]): best = (d, s[4], mx, my)
            elif m == "near":
                for s in near_segs:
                    cx, cy = _seg_closest(x, y, *s[:4]); d = d2(cx, cy)
                    if d <= ap2 and (best is None or d < best[0]): best = (d, s[4], cx, cy)
            if best: return (m, best[1], best[2], best[3])
        return None


def distance_info(p, q):
    dx, dy = q[0] - p[0], q[1] - p[1]
    return dict(dx=dx, dy=dy, dist=math.hypot(dx, dy), angle=(math.degrees(math.atan2(dy, dx)) + 360) % 360)


def nice_bar_length(meters_per_px: float, target_px: float = 110.0) -> float:
    """Panjang scale bar 'bulat' (1,2,5 x 10^n m) yang mendekati target_px."""
    raw = meters_per_px * target_px; e = 10 ** math.floor(math.log10(raw))
    for k in (1, 2, 5, 10):
        if raw <= k * e: return k * e
    return 10 * e


def px_per_m_for_scale(scale: float, dpi: float) -> float:
    """Skala cetak 1:scale -> piksel layar per meter dunia (1 m dunia = 1000/scale mm di kertas)."""
    return dpi / 25.4 * 1000.0 / scale


def scale_for_px_per_m(s: float, dpi: float) -> float:
    return dpi / 25.4 * 1000.0 / s


def parse_scale(txt: str) -> float | None:
    t = txt.strip().replace(" ", "")
    if ":" in t: t = t.split(":")[-1]
    try:
        v = float(t); return v if v > 0 else None
    except ValueError: return None


def parse_xy(txt: str):
    import re
    nums = re.findall(r"-?\d+(?:[.,]\d+)?", txt.replace(";", ",").replace(" ", ","))
    nums = [n.replace(",", ".") for n in re.split(r"[,\s;]+", txt.strip()) if n]
    try:
        v = [float(n) for n in nums]
        return (v[0], v[1]) if len(v) >= 2 else None
    except ValueError: return None
