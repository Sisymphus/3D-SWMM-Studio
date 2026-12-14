"""Neraca air reservoir dari hasil simulasi SWMM: debit masuk, debit keluar, tampungan.

Dihitung dari hasil per-langkah (snapshot) SimResult:
  keluar(t)  = jumlah debit link yang berawal di reservoir (orifice / pelimpah / saluran keluar)
  tampung(t) = V(depth) -- FUNCTIONAL: A0 + A1*d^A2 diintegralkan
  masuk(t)   = keluar + dV/dt  (neraca massa: sudah termasuk limpasan catchment yang membuang langsung ke reservoir)
  masuk_link(t) = jumlah debit link yang berakhir di reservoir (dari saluran inlet) -> selisihnya = langsung dari catchment
"""
from __future__ import annotations
from dataclasses import dataclass, field
from .inp import InpModel
from . import edit as E

DAY = 86400.0


@dataclass
class ReservoirBalance:
    name: str
    t_h: list = field(default_factory=list)       # jam sejak awal
    inflow: list = field(default_factory=list)    # m3/s
    inflow_links: list = field(default_factory=list)
    outflow: list = field(default_factory=list)
    volume: list = field(default_factory=list)    # m3
    depth: list = field(default_factory=list)     # m
    bed: float = 0.0
    twl: float = 0.0
    capacity: float = 0.0
    in_links: list = field(default_factory=list)
    out_links: list = field(default_factory=list)

    @property
    def qin_peak(self): return max(self.inflow) if self.inflow else 0.0
    @property
    def qout_peak(self): return max(self.outflow) if self.outflow else 0.0
    @property
    def vmax(self): return max(self.volume) if self.volume else 0.0
    @property
    def dmax(self): return max(self.depth) if self.depth else 0.0
    @property
    def attenuation(self): return 1.0 - self.qout_peak / self.qin_peak if self.qin_peak > 1e-9 else 0.0
    @property
    def full(self): return self.dmax >= (self.twl - self.bed) - 1e-3

    def summary(self) -> str:
        return (f"{self.name}: Qin peak {self.qin_peak:.2f} m3/s, Qout peak {self.qout_peak:.2f} m3/s "
                f"(attenuation {self.attenuation * 100:.0f}%), max storage {self.vmax:,.0f} m3 of {self.capacity:,.0f} m3 "
                f"({(self.vmax / self.capacity * 100 if self.capacity else 0):.0f}%), max depth {self.dmax:.2f} of {self.twl - self.bed:.2f} m"
                + ("  ** FULL -> spills/floods **" if self.full else ""))


def _volume_fn(inp: InpModel, name: str):
    r = next((r for r in inp.rows("STORAGE") if r[0] == name), None)
    if r is None: raise E.EditError(f"reservoir {name} not found")
    kind = r[4].upper(); depth = float(r[2])
    if kind == "FUNCTIONAL":
        a0, a1, a2 = float(r[7]), float(r[5]), float(r[6])
        def vol(d):   # integral A(d) = a0 + a1*d^a2
            return a0 * d + (a1 * d ** (a2 + 1) / (a2 + 1) if a2 > -1 else 0.0)
    elif kind == "TABULAR":
        curve = r[5]
        pts = [(float(x[1]), float(x[2])) for x in inp.rows("CURVES") if x[0] == curve and len(x) >= 3]
        pts.sort()
        def vol(d):
            v = 0.0
            for (d0, a0), (d1, a1) in zip(pts, pts[1:]):
                if d <= d0: break
                dd = min(d, d1) - d0; am = a0 + (a1 - a0) * dd / (d1 - d0) if d1 > d0 else a0
                v += (a0 + am) / 2 * dd
            return v
    else:   # CYLINDRICAL dst
        a0 = float(r[5]) if len(r) > 5 else 0.0
        vol = lambda d: a0 * d
    return vol, depth


def balance(inp: InpModel, res, name: str) -> ReservoirBalance:
    """res = SimResult dari runner.Swmm().run. Satu reservoir."""
    vol, depth = _volume_fn(inp, name)
    nodes = inp.nodes(); bed = nodes[name].invert
    li = {n: i for i, n in enumerate(res.link_names)}
    in_l, out_l = [], []
    for c in inp.conduits().values():
        if c.to_node == name: in_l.append(c.name)
        if c.from_node == name: out_l.append(c.name)
    for sec in ("ORIFICES", "WEIRS", "OUTLETS", "PUMPS"):
        for r in inp.rows(sec):
            if r[2] == name: in_l.append(r[0])
            if r[1] == name: out_l.append(r[0])
    ni = res.node_names.index(name)
    b = ReservoirBalance(name, bed=bed, twl=bed + depth, capacity=vol(depth), in_links=in_l, out_links=out_l)
    t0 = res.times[0] if res.times else 0.0
    prev_v = prev_t = None
    for k, t in enumerate(res.times):
        d = res.node_depth[k][ni]; v = vol(d)
        qout = sum(max(res.link_flow[k][li[l]], 0.0) for l in out_l if l in li) - sum(min(res.link_flow[k][li[l]], 0.0) for l in out_l if l in li)
        qinl = sum(max(res.link_flow[k][li[l]], 0.0) for l in in_l if l in li)
        if prev_t is None: dvdt = 0.0
        else: dvdt = (v - prev_v) / max((t - prev_t) * DAY, 1e-9)
        b.t_h.append((t - t0) * 24.0); b.depth.append(d); b.volume.append(v); b.outflow.append(qout)
        b.inflow_links.append(qinl); b.inflow.append(max(qout + dvdt, 0.0))
        prev_v, prev_t = v, t
    return b


def all_balances(inp: InpModel, res) -> list:
    return [balance(inp, res, n) for n, v in inp.nodes().items() if v.kind == "STORAGE"]


def to_csv(b: ReservoirBalance, path: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("t_jam,Qmasuk_m3s,Qmasuk_dari_saluran_m3s,Qkeluar_m3s,Volume_m3,Kedalaman_m\n")
        for i in range(len(b.t_h)):
            f.write(f"{b.t_h[i]:.3f},{b.inflow[i]:.4f},{b.inflow_links[i]:.4f},{b.outflow[i]:.4f},{b.volume[i]:.1f},{b.depth[i]:.3f}\n")
