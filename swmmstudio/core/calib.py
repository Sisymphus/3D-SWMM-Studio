"""Kalibrasi: bandingkan hasil simulasi dengan data observasi (statistik NSE / RMSE / PBIAS / R2 / KGE) dan skala parameter model, lalu jalankan ulang.
Faktor skala dikenakan pada SALINAN model (tidak mengubah berkas aktif) sampai pengguna menerapkannya."""
from __future__ import annotations
import csv, re, os, tempfile
from datetime import datetime
import numpy as np

# (kunci, judul, bagian .inp, indeks kolom, batas atas nilai)
PARAMS = [("width", "Subcatchment width", "SUBCATCHMENTS", 5, None), ("imperv", "Imperviousness %", "SUBCATCHMENTS", 4, 100.0), ("slope", "Subcatchment slope", "SUBCATCHMENTS", 6, None),
          ("n_imp", "Manning n impervious", "SUBAREAS", 1, None), ("s_imp", "Depression storage impervious", "SUBAREAS", 3, None), ("s_per", "Depression storage pervious", "SUBAREAS", 4, None),
          ("infil", "Infiltration max rate", "INFILTRATION", 1, None), ("n_conduit", "Conduit Manning n", "CONDUITS", 4, None), ("rain", "Rainfall depth/intensity (timeseries)", "TIMESERIES", -1, None)]


class CalibError(Exception): pass


def read_observed(path: str, start: datetime | None = None):
    """CSV dua kolom: waktu, nilai. Waktu = tanggal-jam (dd/mm/yyyy HH:MM, yyyy-mm-dd HH:MM) atau jam sejak awal simulasi (angka). -> (jam[], nilai[])"""
    rows = [r for r in csv.reader(open(path, encoding="utf-8-sig")) if r and any(c.strip() for c in r)]
    fmts = ("%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S")
    t, v = [], []
    for r in rows:
        try: val = float(r[-1].replace(",", ".")); ts = r[0].strip() if len(r) == 2 else " ".join(c.strip() for c in r[:-1])
        except ValueError: continue
        try: t.append(float(ts.replace(",", "."))); v.append(val); continue
        except ValueError: pass
        for f in fmts:
            try: dt = datetime.strptime(ts, f); break
            except ValueError: dt = None
        if dt is None: continue
        if start is None: start = dt
        t.append((dt - start).total_seconds() / 3600.0); v.append(val)
    if len(t) < 3: raise CalibError("The observed file needs at least 3 rows: time, value (header optional)")
    o = np.argsort(t); return np.array(t)[o], np.array(v)[o]


def simulated(res, kind: str, name: str):
    """(jam[], nilai[]) dari SimResult: kind = link_flow | node_depth | node_head."""
    t = np.array(res.times) * 24.0
    if kind == "link_flow": i = res.link_names.index(name); y = [abs(f[i]) for f in res.link_flow]
    elif kind == "node_depth": i = res.node_names.index(name); y = [f[i] for f in res.node_depth]
    elif kind == "node_head": i = res.node_names.index(name); y = [f[i] for f in res.node_head]
    else: raise CalibError(f"unknown series {kind}")
    return t, np.array(y)


def stats(t_obs, y_obs, t_sim, y_sim) -> dict:
    """Simulasi di-interpolasi ke waktu observasi (hanya yang berada dalam rentang simulasi)."""
    m = (t_obs >= t_sim[0]) & (t_obs <= t_sim[-1]); o = np.asarray(y_obs)[m]; s = np.interp(np.asarray(t_obs)[m], t_sim, y_sim)
    if len(o) < 3: raise CalibError("Observed times do not overlap the simulation period")
    e = s - o; so = float(np.sum((o - o.mean()) ** 2)) or 1e-12
    r = float(np.corrcoef(o, s)[0, 1]) if o.std() > 0 and s.std() > 0 else 0.0
    kge = 1 - float(np.sqrt((r - 1) ** 2 + (s.std() / (o.std() or 1e-12) - 1) ** 2 + (s.mean() / (o.mean() or 1e-12) - 1) ** 2))
    to, ts = np.asarray(t_obs)[m][int(np.argmax(o))], np.asarray(t_obs)[m][int(np.argmax(s))]
    out = dict(n=len(o), NSE=1 - float(np.sum(e ** 2)) / so, RMSE=float(np.sqrt(np.mean(e ** 2))), PBIAS=100 * float(e.sum()) / (float(o.sum()) or 1e-12), R2=r * r, KGE=kge,
               peak_err_pct=100 * (float(s.max()) - float(o.max())) / (float(o.max()) or 1e-12), peak_shift_h=float(ts - to))
    out["rating"] = "Very good" if out["NSE"] > 0.75 else "Good" if out["NSE"] > 0.65 else "Satisfactory" if out["NSE"] > 0.5 else "Unsatisfactory"      # Moriasi et al. (2007), debit bulanan: pedoman kasar
    return out


def scaled_copy(inp_path: str, factors: dict, out_path: str):
    """Tulis salinan .inp dengan parameter dikali `factors` {kunci: faktor}; faktor 1 diabaikan."""
    from .inp import InpModel
    inp = InpModel.load(inp_path)
    # SCF pada RAINGAGES hanya koreksi salju di SWMM, jadi hujan diskalakan lewat nilai TIMESERIES milik raingage (format "nama [tanggal] jam nilai ...").
    gage_ts = {r[-1].upper() for r in inp.rows("RAINGAGES") if len(r) > 5 and r[4].upper() == "TIMESERIES"}
    for key, title, sec, col, cap in PARAMS:
        f = float(factors.get(key, 1.0))
        if abs(f - 1.0) < 1e-9: continue
        if key == "rain":
            def fr(r, f=f):
                if r[0].upper() not in gage_ts or len(r) < 3 or r[1].upper() == "FILE": return None
                r = list(r)
                for i in range(len(r) - 1, 1, -2):          # pasangan (jam, nilai) dari belakang; tanggal di depan tak tersentuh
                    try: r[i] = f"{float(r[i]) * f:g}"
                    except ValueError: break
                return r
            inp.update_rows(sec, fr); continue
        def fn(r, col=col, f=f, cap=cap):
            if len(r) <= col: return None
            try: v = float(r[col])
            except ValueError: return None
            nv = v * f
            if cap is not None: nv = min(nv, cap)
            r = list(r); r[col] = f"{nv:g}"; return r
        inp.update_rows(sec, fn)
    inp.save(out_path)


def run_scaled(inp_path: str, factors: dict, swmm):
    d = tempfile.mkdtemp(prefix="calib_"); p = os.path.join(d, "c.inp"); scaled_copy(inp_path, factors, p)
    return swmm.run(p, os.path.join(d, "c.rpt"), os.path.join(d, "c.out"))
