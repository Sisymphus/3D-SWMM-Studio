"""Hyetograph dari model SWMM (gage hujan pertama) untuk animasi hujan: intensitas (mm/h atau in/h) pada jam ke-t sejak awal simulasi."""
from __future__ import annotations
import re
from datetime import datetime

_US = ("CFS", "GPM", "MGD")


def _hours(tok: str) -> float | None:
    m = re.fullmatch(r"(\d+):(\d+)(?::(\d+))?", tok)
    if m: return int(m.group(1)) + int(m.group(2)) / 60 + int(m.group(3) or 0) / 3600
    try: return float(tok)
    except ValueError: return None


def _start(inp):
    try:
        d = str(inp.option("START_DATE") or "01/01/2000"); t = str(inp.option("START_TIME") or "00:00:00")
        return datetime.strptime(d + " " + t.split(".")[0], "%m/%d/%Y %H:%M:%S")
    except Exception: return None


def series(inp):
    """(jam[], nilai[], interval_jam, satuan) atau None bila model tidak punya hujan berbasis time series."""
    gages = inp.rows("RAINGAGES")
    if not gages: return None
    g = gages[0]; fmt = g[1].upper(); interval = _hours(g[2]) or 1.0
    try: src = [t.upper() for t in g[4:]]; name = g[5] if src and src[0] == "TIMESERIES" else None
    except IndexError: name = None
    if not name: return None
    st = _start(inp); ts = []
    for r in inp.rows("TIMESERIES"):
        if r[0].upper() != name.upper() or len(r) < 3: continue
        if len(r) >= 4 and "/" in r[1]:
            try: dt = datetime.strptime(r[1] + " " + r[2], "%m/%d/%Y %H:%M") if r[2].count(":") == 1 else datetime.strptime(r[1] + " " + r[2], "%m/%d/%Y %H:%M:%S")
            except ValueError: continue
            ts.append(((dt - st).total_seconds() / 3600 if st else 0.0, float(r[3])))
        else:
            h = _hours(r[1])
            if h is not None: ts.append((h, float(r[2])))
    if not ts: return None
    ts.sort(); t = [a for a, _ in ts]; v = [b for _, b in ts]
    if fmt == "VOLUME": v = [x / interval for x in v]                          # mm per interval -> mm/h
    elif fmt == "CUMULATIVE": v = [max(0.0, (v[i] - (v[i - 1] if i else 0.0)) / interval) for i in range(len(v))]
    unit = "in/h" if str(inp.option("FLOW_UNITS") or "CMS").upper() in _US else "mm/h"
    return t, v, interval, unit


def intensity_at(s, t_h: float) -> float:
    """Nilai bertahan (step) dari entri terakhir; setelah entri terakhir + interval hujan = 0."""
    t, v, dt, _ = s
    if t_h < t[0] or t_h >= t[-1] + dt: return 0.0
    i = max(0, __import__("bisect").bisect_right(t, t_h + 1e-9) - 1)
    return v[i]
