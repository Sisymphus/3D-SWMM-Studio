"""Parser/writer file .inp SWMM. Menjaga urutan & komentar; akses terketik untuk node/link."""
from __future__ import annotations
import re
from dataclasses import dataclass


class InpModel:
    def __init__(self):
        self.sections: dict[str, list[str]] = {}   # nama section -> baris mentah
        self.preamble: list[str] = []

    # ---------- IO ----------
    @classmethod
    def load(cls, path: str) -> "InpModel":
        m = cls()
        cur = None
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f.read().splitlines():
                s = line.strip()
                mt = re.match(r"^\[(\w+)\]", s)
                if mt:
                    cur = mt.group(1).upper()
                    m.sections.setdefault(cur, [])
                elif cur is None:
                    m.preamble.append(line)
                else:
                    m.sections[cur].append(line)
        return m

    ORDER = ["TITLE", "OPTIONS", "REPORT", "FILES", "RAINGAGES", "EVAPORATION", "TEMPERATURE", "ADJUSTMENTS",
             "SUBCATCHMENTS", "SUBAREAS", "INFILTRATION", "AQUIFERS", "GROUNDWATER", "SNOWPACKS", "JUNCTIONS",
             "OUTFALLS", "DIVIDERS", "STORAGE", "CONDUITS", "PUMPS", "ORIFICES", "WEIRS", "OUTLETS", "XSECTIONS",
             "TRANSECTS", "STREETS", "INLETS", "LOSSES", "CONTROLS", "POLLUTANTS", "LANDUSES", "COVERAGES", "LOADINGS",
             "BUILDUP", "WASHOFF", "TREATMENT", "INFLOWS", "DWF", "RDII", "HYDROGRAPHS", "CURVES", "TIMESERIES",
             "PATTERNS", "TAGS", "MAP", "COORDINATES", "VERTICES", "POLYGONS", "SYMBOLS", "LABELS", "BACKDROP", "PROFILES"]

    def save(self, path: str):
        """Urutan section dinormalkan ke urutan standar SWMM (link harus didefinisikan sebelum XSECTIONS dst.)."""
        rank = {n: i for i, n in enumerate(self.ORDER)}
        names = sorted(self.sections, key=lambda n: (rank.get(n, len(rank)), list(self.sections).index(n)))
        out = list(self.preamble)
        for name in names:
            lines = self.sections[name]
            out.append(f"[{name}]")
            out.extend(lines)
            if not lines or lines[-1].strip():
                out.append("")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(out) + "\n")

    # ---------- util ----------
    def rows(self, section: str) -> list[list[str]]:
        """Baris data (tanpa komentar/baris kosong), dipecah per token."""
        res = []
        for ln in self.sections.get(section.upper(), []):
            s = ln.split(";")[0].strip()
            if s:
                res.append(s.split())
        return res

    def set_rows(self, section: str, rows: list[list]):
        self.sections[section.upper()] = [" ".join(str(c) for c in r) for r in rows]

    def option(self, key: str, default=None):
        for r in self.rows("OPTIONS"):
            if r[0].upper() == key.upper() and len(r) > 1:
                return r[1]
        return default

    def update_rows(self, section: str, fn) -> int:
        """Ubah baris data satu section: fn(tokens) -> token baru atau None (tak diubah).
        Komentar & baris lain dipertahankan. Mengembalikan jumlah baris yang diubah."""
        out, n = [], 0
        for ln in self.sections.get(section.upper(), []):
            body = ln.split(";")[0].strip()
            if body:
                new = fn(body.split())
                if new is not None:
                    ln = " ".join(str(x) for x in new)
                    n += 1
            out.append(ln)
        if section.upper() in self.sections:
            self.sections[section.upper()] = out
        return n

    # ---------- objek terketik ----------
    def nodes(self) -> dict[str, "Node"]:
        d: dict[str, Node] = {}
        for r in self.rows("JUNCTIONS"):
            d[r[0]] = Node(r[0], "JUNCTION", float(r[1]), float(r[2]) if len(r) > 2 else 0.0)
        for r in self.rows("OUTFALLS"):
            d[r[0]] = Node(r[0], "OUTFALL", float(r[1]), 0.0)
        for r in self.rows("STORAGE"):
            d[r[0]] = Node(r[0], "STORAGE", float(r[1]), float(r[2]))
        for r in self.rows("COORDINATES"):
            if r[0] in d:
                d[r[0]].x, d[r[0]].y = float(r[1]), float(r[2])
        return d

    def conduits(self) -> dict[str, "Conduit"]:
        d: dict[str, Conduit] = {}
        for r in self.rows("CONDUITS"):
            d[r[0]] = Conduit(r[0], r[1], r[2], float(r[3]), float(r[4]),
                              float(r[5]) if len(r) > 5 else 0.0,
                              float(r[6]) if len(r) > 6 else 0.0)
        for r in self.rows("XSECTIONS"):
            if r[0] in d:
                d[r[0]].shape = r[1].upper()
                g = [float(v) if _isnum(v) else 0.0 for v in r[2:6]]
                d[r[0]].geom = g + [0.0] * (4 - len(g))
        return d


@dataclass
class Node:
    name: str
    kind: str
    invert: float
    max_depth: float
    x: float = 0.0
    y: float = 0.0


@dataclass
class Conduit:
    name: str
    from_node: str
    to_node: str
    length: float
    roughness: float
    in_offset: float = 0.0
    out_offset: float = 0.0
    shape: str = "CIRCULAR"
    geom: list = None

    @property
    def depth(self) -> float:
        """Tinggi penuh penampang (m)."""
        return self.geom[0] if self.geom else 0.0

    @property
    def width(self) -> float:
        """Lebar dasar (m); untuk CIRCULAR = diameter."""
        if self.shape in ("RECT_OPEN", "RECT_CLOSED", "TRAPEZOIDAL"):
            return self.geom[1]
        return self.geom[0]

    @property
    def side_slopes(self) -> tuple[float, float]:
        """Kemiringan talud kiri/kanan (H:V) — hanya TRAPEZOIDAL."""
        return (self.geom[2], self.geom[3]) if self.shape == "TRAPEZOIDAL" else (0.0, 0.0)


def _isnum(v: str) -> bool:
    try:
        float(v); return True
    except ValueError:
        return False
