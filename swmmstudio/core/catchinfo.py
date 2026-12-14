"""Informasi satu catchment: luas, parameter, tujuan air, dan hasil limpasan (debit puncak, volume, koefisien) dari laporan SWMM."""
from __future__ import annotations
from . import roles as RL
from .reservoir import _volume_fn  # noqa: F401  (hanya agar modul reservoir termuat bersama)


def runoff_summary(rpt_text: str) -> dict:
    """{sub: dict(precip_mm, runoff_mm, vol_m3, peak, coeff)} dari 'Subcatchment Runoff Summary'."""
    out, on = {}, False
    for ln in (rpt_text or "").splitlines():
        s = ln.strip()
        if s.startswith("Subcatchment Runoff Summary"): on = True; continue
        if on and (s.startswith("Node Depth Summary") or s.startswith("Node Inflow Summary") or s.startswith("Subcatchment Washoff")): break
        t = s.split()
        if on and len(t) >= 11:
            try: out[t[0]] = dict(precip_mm=float(t[1]), runoff_mm=float(t[7]), vol_m3=float(t[8]) * 1000.0, peak=float(t[9]), coeff=float(t[10]))
            except ValueError: pass
    return out


def info(inp, rpt_text: str | None, root: str) -> dict:
    """Ringkasan catchment `root` (termasuk anak hasil pembagian debit). results=None bila belum ada hasil simulasi."""
    root = RL.split_root(inp, root); rows = {r[0]: r for r in inp.rows("SUBCATCHMENTS")}
    mem = [m for m in RL.catch_group(inp, root) if m in rows]
    if not mem: return {}
    A = sum(float(rows[m][3]) for m in mem); r0 = rows[root]
    poly = RL.catchment_polys(inp).get(root)
    d = dict(name=root, members=mem, area_ha=A, imperv=float(r0[4]), width=sum(float(rows[m][5]) for m in mem), slope=float(r0[6]), gage=r0[1],
             poly_ha=(RL.poly_area(poly) / 10000.0 if poly else None), targets=[(m, rows[m][2], float(rows[m][3]) / A if A else 1.0) for m in mem], results=None)
    rs = runoff_summary(rpt_text) if rpt_text else {}
    if rs and all(m in rs for m in mem):
        vol = sum(rs[m]["vol_m3"] for m in mem); peak = sum(rs[m]["peak"] for m in mem)
        d["results"] = dict(precip_mm=rs[mem[0]]["precip_mm"], runoff_mm=(vol / (A * 10000.0) * 1000.0 if A else 0.0), vol_m3=vol, peak=peak,
                            coeff=(vol / (A * 10000.0) / (rs[mem[0]]["precip_mm"] / 1000.0) if A and rs[mem[0]]["precip_mm"] else 0.0), parts={m: rs[m] for m in mem})
    return d
