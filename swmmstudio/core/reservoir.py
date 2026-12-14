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


# ================================================================== hujan di atas reservoir + rincian sumber air
def surface_rain(inp: InpModel, name: str):
    """Subcatchment yang mewakili hujan di permukaan reservoir (outlet = reservoir, ~100% impervious, luas ~ luas permukaan). None bila tidak ada."""
    st = next((r for r in inp.rows("STORAGE") if r[0] == name), None)
    if st is None: return None
    try: area_ha = float(st[7]) / 10000.0 if st[4].upper() == "FUNCTIONAL" else None
    except (ValueError, IndexError): area_ha = None
    for r in inp.rows("SUBCATCHMENTS"):
        if r[2] == name and float(r[4]) >= 95.0 and (area_ha is None or abs(float(r[3]) - area_ha) <= 0.1 * area_ha): return r[0]
    return None


def add_surface_rain(inp: InpModel, name: str) -> str:
    """Tambahkan subcatchment hujan-di-permukaan untuk reservoir `name` (luas = luas permukaan reservoir, 100% impervious, tanpa infiltrasi/penyimpanan cekungan).
    SWMM TIDAK otomatis menghitung hujan yang jatuh di atas node storage; tanpa subcatchment ini hujan di atas reservoir diabaikan."""
    if surface_rain(inp, name): raise E.EditError(f"{name} already has a surface-rain subcatchment")
    st = next((r for r in inp.rows("STORAGE") if r[0] == name), None)
    if st is None: raise E.EditError(f"reservoir {name} not found")
    if st[4].upper() != "FUNCTIONAL": raise E.EditError("only reservoirs with a constant/functional area are supported (surface area is read from it)")
    area = float(st[7])
    gage = (inp.rows("RAINGAGES") or [[None]])[0][0]
    if gage is None: raise E.EditError("model has no rain gage")
    sn = f"S_{name}"; k = 2
    while sn in E.all_names(inp): sn = f"S_{name}_{k}"; k += 1
    E._append(inp, "SUBCATCHMENTS", [sn, gage, name, f"{area / 10000.0:.4f}", "100", f"{area ** 0.5:.2f}", "0.5", "0"])
    E._append(inp, "SUBAREAS", [sn, "0.010", "0.15", "0", "0", "100", "OUTLET"])
    E._append(inp, "INFILTRATION", [sn, "0", "0", "4", "7", "0"])
    return sn


def sources_from_rpt(rpt_text: str, inp: InpModel, name: str) -> dict:
    """Rincian air masuk reservoir dari laporan SWMM (Node Inflow Summary + Subcatchment Runoff Summary):
    lateral = limpasan subcatchment yang langsung membuang ke reservoir (termasuk hujan di permukaannya), sisanya = dari saluran."""
    out = dict(lateral_peak=None, total_peak=None, lateral_vol=None, total_vol=None, direct=[])
    lines = rpt_text.splitlines(); sec = None
    direct = {r[0] for r in inp.rows("SUBCATCHMENTS") if r[2] == name}
    for ln in lines:
        s = ln.strip()
        if s.startswith("Node Inflow Summary"): sec = "n"; continue
        if s.startswith("Subcatchment Runoff Summary"): sec = "s"; continue
        if s.startswith("Node Depth Summary") or s.startswith("Node Flooding Summary") or s.startswith("Storage Volume Summary") or s.startswith("Outfall Loading") or s.startswith("Link Flow Summary") or s.startswith("LID Performance"): sec = None
        t = s.split()
        if sec == "n" and t and t[0] == name and len(t) >= 9:
            try: out.update(lateral_peak=float(t[2]), total_peak=float(t[3]), lateral_vol=float(t[6]) * 1000.0, total_vol=float(t[7]) * 1000.0)
            except ValueError: pass
        if sec == "s" and t and t[0] in direct and len(t) >= 11:
            try: out["direct"].append((t[0], float(t[8]) * 1000.0, float(t[9])))
            except ValueError: pass
    if out["total_vol"] is not None: out["channel_vol"] = out["total_vol"] - out["lateral_vol"]
    return out
