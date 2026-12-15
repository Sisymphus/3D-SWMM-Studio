"""Alat desain: cek model, ubah penampang/invert, ukur saluran otomatis (Manning), hujan rencana.

Dipakai oleh MCP server (Claude) dan bisa dipakai dari GUI/skrip. Satuan SI (CMS, m).
"""
from __future__ import annotations
import csv, math, os
from dataclasses import dataclass
from .inp import InpModel
from .runner import Swmm, SimResult

# ukuran standar saluran persegi (B lebar, H tinggi) dari kecil ke besar
STANDARD_SIZES = [(0.4, 0.4), (0.5, 0.5), (0.6, 0.6), (0.8, 0.8), (1.0, 1.0), (1.2, 1.2),
                  (1.5, 1.5), (2.0, 1.5), (2.0, 2.0), (2.5, 2.0), (3.0, 2.0), (3.0, 2.5),
                  (4.0, 2.5), (4.0, 3.0), (5.0, 3.0), (6.0, 3.0)]
RECT = ("RECT_OPEN", "RECT_CLOSED")


# ---------------------------------------------------------------- geometri dasar
def link_barrels(inp: InpModel) -> dict[str, int]:
    """Jumlah barrel (saluran paralel) tiap konduit dari XSECTIONS kolom ke-7. SWMM melaporkan Qfull per barrel, debit total semua barrel."""
    out = {}
    for r in inp.rows("XSECTIONS"):
        try: out[r[0]] = max(1, int(float(r[6]))) if len(r) > 6 else 1
        except ValueError: out[r[0]] = 1
    return out


def link_slopes(inp: InpModel) -> dict[str, float]:
    """Kemiringan dasar tiap konduit (m/m) dari invert node + offset (LINK_OFFSETS DEPTH/ELEVATION)."""
    nodes, cond = inp.nodes(), inp.conduits()
    elev = (inp.option("LINK_OFFSETS", "DEPTH") or "DEPTH").upper() == "ELEVATION"
    out = {}
    for n, c in cond.items():
        a, b = nodes.get(c.from_node), nodes.get(c.to_node)
        if not a or not b or c.length <= 0:
            out[n] = 0.0; continue
        up = c.in_offset if elev else a.invert + c.in_offset
        dn = c.out_offset if elev else b.invert + c.out_offset
        out[n] = (up - dn) / c.length
    return out


def manning_rect(B: float, y: float, S: float, n: float) -> float:
    A = B * y
    R = A / (B + 2 * y)
    return A * R ** (2 / 3) * math.sqrt(S) / n


def normal_depth_rect(Q: float, B: float, S: float, n: float, ymax: float = 50.0) -> float:
    lo, hi = 1e-4, ymax
    if manning_rect(B, hi, S, n) < Q:
        return ymax
    for _ in range(60):
        mid = (lo + hi) / 2
        (hi, lo) = (mid, lo) if manning_rect(B, mid, S, n) >= Q else (hi, mid)
    return hi


# ---------------------------------------------------------------- cek model
def check_model(inp: InpModel, res: SimResult | None = None, min_slope: float = 0.0002,
                max_fill: float = 1.0) -> dict:
    """Daftar masalah desain. Tanpa hasil simulasi hanya cek geometri."""
    nodes, cond = inp.nodes(), inp.conduits()
    slopes = link_slopes(inp)
    issues = {"datar_atau_negatif": [], "node_dangkal": [], "node_terputus": [],
              "banjir": [], "kapasitas_kurang": [], "kecepatan_tinggi": [], "kecepatan_rendah": []}
    used = set()
    for n, c in cond.items():
        used.update((c.from_node, c.to_node))
        s = slopes[n]
        if s < min_slope:
            issues["datar_atau_negatif"].append({"link": n, "slope": round(s, 5), "panjang_m": round(c.length, 1)})
        for nn in (c.from_node, c.to_node):
            nd = nodes.get(nn)
            if nd and nd.kind == "JUNCTION" and c.geom and nd.max_depth + 1e-6 < c.depth:
                issues["node_dangkal"].append({"node": nn, "max_depth": nd.max_depth, "link": n, "tinggi_saluran": c.depth})
    for nn in nodes:
        if nn not in used:
            issues["node_terputus"].append(nn)
    seen = set(); issues["node_dangkal"] = [i for i in issues["node_dangkal"] if not (i["node"] in seen or seen.add(i["node"]))]
    if res is not None:
        for i, nn in enumerate(res.node_names):
            if res.node_overflow_max[i] > 1e-4:
                issues["banjir"].append({"node": nn, "q_banjir_max_cms": round(res.node_overflow_max[i], 3)})
        for i, ln in enumerate(res.link_names):
            c = cond.get(ln)
            q, v = res.max_flow(ln), res.max_velocity(ln)
            qf = res.link_fullflow[i] if i < len(res.link_fullflow) else 0
            if qf > 0 and q / qf > max_fill and slopes.get(ln, 0) >= min_slope:
                issues["kapasitas_kurang"].append({"link": ln, "q_cms": round(q, 3), "q_penuh_cms": round(qf, 3), "q_per_qpenuh": round(q / qf, 2)})
            if v > 3.0:
                issues["kecepatan_tinggi"].append({"link": ln, "v": round(v, 2)})
            elif 0 < v < 0.6 and q > 0.01:
                issues["kecepatan_rendah"].append({"link": ln, "v": round(v, 2)})
    summary = {k: len(v) for k, v in issues.items()}
    if res is not None:
        summary["continuity_runoff_%"], summary["continuity_flow_%"] = res.continuity[0], res.continuity[1]
    issues["ringkasan"] = summary
    return issues


# ---------------------------------------------------------------- ubah model
def _targets(inp: InpModel, links) -> set[str]:
    names = list(inp.conduits())
    if links in (None, "ALL", "all", ["ALL"]):
        return set(names)
    if isinstance(links, str):
        links = [links]
    bad = [l for l in links if l not in names]
    if bad:
        raise ValueError(f"konduit tidak ada: {bad}")
    return set(links)


def sync_node_depths(inp: InpModel) -> int:
    """Naikkan MaxDepth junction agar >= tinggi saluran terbesar yang tersambung."""
    cond = inp.conduits(); need: dict[str, float] = {}
    for c in cond.values():
        if c.geom:
            for nn in (c.from_node, c.to_node):
                need[nn] = max(need.get(nn, 0.0), c.depth + (c.in_offset if nn == c.from_node else c.out_offset))
    def fn(r):
        if r[0] in need and len(r) > 2 and float(r[2]) + 1e-9 < need[r[0]]:
            r[2] = f"{need[r[0]]:.3f}"; return r
    return inp.update_rows("JUNCTIONS", fn)


def set_sections(inp: InpModel, links, shape: str | None = None, depth: float | None = None,
                 width: float | None = None, talud: float | None = None) -> int:
    """Ubah penampang konduit. depth = tinggi saluran, width = lebar dasar (atau diameter utk CIRCULAR)."""
    tg = _targets(inp, links)
    def fn(r):
        if r[0] not in tg: return None
        r = r + ["0"] * (7 - len(r))
        if shape: r[1] = shape.upper()
        sh = r[1].upper()
        if sh == "CIRCULAR":
            if width is not None or depth is not None: r[2] = str(width if width is not None else depth)
            r[3] = r[4] = r[5] = "0"
        else:
            if depth is not None: r[2] = str(depth)
            if width is not None: r[3] = str(width)
            if sh == "TRAPEZOIDAL":
                t = talud if talud is not None else (float(r[4]) if float(r[4]) else 1.0)
                r[4] = r[5] = str(t)
            elif shape: r[4] = r[5] = "0"
        return r
    n = inp.update_rows("XSECTIONS", fn)
    sync_node_depths(inp)
    return n


def set_invert(inp: InpModel, node: str, invert: float, keep_depth_total: bool = False) -> None:
    hit = []
    def fn(r):
        if r[0] == node:
            hit.append(1); r[1] = f"{invert:.3f}"; return r
    for sec in ("JUNCTIONS", "OUTFALLS", "STORAGE"):
        inp.update_rows(sec, fn)
        if hit: return
    raise ValueError(f"node {node} tidak ada")


def set_constant_storm(inp: InpModel, intensity_mm_h: float, duration_min: float = 60, step_min: int = 10,
                       extra_hours: float = 3) -> dict:
    """Hujan intensitas konstan (mm/jam) selama duration_min lalu berhenti; END_TIME diperpanjang."""
    rg = inp.rows("RAINGAGES")
    if not rg: raise ValueError("model tidak punya RAINGAGES")
    ts = rg[0][-1]; n = max(1, int(round(duration_min / step_min)))
    fmt = lambda m: f"{m // 60}:{m % 60:02d}"
    rows = [[ts, fmt(i * step_min), f"{intensity_mm_h:g}"] for i in range(n)] + [[ts, fmt(n * step_min), "0"], [ts, fmt(n * step_min + step_min), "0"]]
    inp.set_rows("TIMESERIES", [r for r in inp.rows("TIMESERIES") if r[0] != ts] + rows)
    hrs = duration_min / 60 + extra_hours
    inp.set_rows("OPTIONS", [r for r in inp.rows("OPTIONS") if r[0].upper() not in ("END_DATE", "END_TIME")] +
                 [["END_DATE", inp.option("START_DATE", "01/01/2026")], ["END_TIME", f"{int(hrs):02d}:{int((hrs % 1) * 60):02d}:00"]])
    inp.update_rows("RAINGAGES", lambda r: [r[0], r[1], fmt(step_min)] + r[3:] if r[0] == rg[0][0] else None)
    return {"series": ts, "intensitas_mm_jam": intensity_mm_h, "durasi_menit": duration_min, "total_mm": round(intensity_mm_h * duration_min / 60, 1)}


def set_design_storm(inp: InpModel, total_mm: float, duration_min: float = 120,
                     peak_at: float = 0.4, step_min: int = 10, series: str | None = None,
                     extra_hours: float = 4) -> dict:
    """Hujan segitiga (intensitas mm/jam) dengan total tinggi hujan total_mm. Menimpa TIMESERIES pertama
    yang dipakai raingage. END_TIME diperpanjang agar aliran sempat surut."""
    rg = inp.rows("RAINGAGES")
    if not rg: raise ValueError("model tidak punya RAINGAGES")
    ts = series or rg[0][-1]
    n = max(2, int(round(duration_min / step_min)))
    tp = peak_at * n
    shape = [(i + 0.5) / tp if i + 0.5 <= tp else (n - i - 0.5) / (n - tp) for i in range(n)]
    shape = [max(0.0, s) for s in shape]
    tot = sum(shape) * step_min / 60.0                       # mm per satuan intensitas puncak
    ipk = total_mm / tot
    rows = [[ts, f"{(i * step_min) // 60}:{(i * step_min) % 60:02d}", f"{ipk * s:.2f}"] for i, s in enumerate(shape)]
    end = (n * step_min) // 60 * 60 + (n * step_min) % 60
    rows.append([ts, f"{(n * step_min) // 60}:{(n * step_min) % 60:02d}", "0"])
    old = [r for r in inp.rows("TIMESERIES") if r[0] != ts]
    inp.set_rows("TIMESERIES", old + rows)
    hrs = duration_min / 60 + extra_hours
    inp.set_rows("OPTIONS", [r for r in inp.rows("OPTIONS") if r[0].upper() not in ("END_DATE", "END_TIME")] +
                 [["END_DATE", inp.option("START_DATE", "01/01/2026")], ["END_TIME", f"{int(hrs):02d}:{int((hrs % 1) * 60):02d}:00"]])
    # interval raingage = step
    inp.update_rows("RAINGAGES", lambda r: [r[0], r[1], f"{step_min // 60}:{step_min % 60:02d}"] + r[3:] if r[0] == rg[0][0] else None)
    return {"series": ts, "intensitas_puncak_mm_jam": round(ipk, 1), "total_mm": total_mm, "durasi_menit": duration_min}


# ---------------------------------------------------------------- ukur otomatis
@dataclass
class SizeRow:
    link: str
    q_design: float
    slope: float
    n: float
    old: tuple
    new: tuple | None
    y_over_h: float
    v: float
    note: str = ""


def suggest_sizes(inp: InpModel, res: SimResult, max_fill: float = 0.8, vmax: float = 3.0,
                  min_slope: float = 0.0002, safety: float = 1.0, shape: str = "RECT_OPEN",
                  min_size=(0.4, 0.4), hmax: dict | None = None, skip: set | None = None) -> list[SizeRow]:
    cond, slopes = inp.conduits(), link_slopes(inp)
    rows: list[SizeRow] = []
    for ln, c in cond.items():
        if c.shape not in RECT + ("TRAPEZOIDAL",) or ln not in res.link_names or (skip and ln in skip):
            continue
        q = res.max_flow(ln) * safety
        s = slopes[ln]
        old = (c.width, c.depth)
        if s < min_slope:
            rows.append(SizeRow(ln, q, s, c.roughness, old, None, 0, 0, "slope datar/negatif — perbaiki invert dulu")); continue
        pick = None
        cands = STANDARD_SIZES
        hm = (hmax or {}).get(ln)
        if hm is not None and hm >= min_size[1]:           # galian terbatas -> saluran dangkal & lebar
            Hc = math.floor(hm * 10) / 10
            cands = [(round(0.4 * i, 1), min(Hc, 3.0)) for i in range(1, 41)]
        for B, H in cands:
            if B < min_size[0] or H < min_size[1]: continue
            y = normal_depth_rect(q, B, s, c.roughness, ymax=H * 2)
            v = q / (B * y) if y > 0 and q > 0 else 0
            if y <= max_fill * H and v <= vmax:
                pick = (B, H, y, v); break
        if pick is None:                                   # kecepatan terlalu tinggi -> ambil yg y/H lolos saja
            for B, H in cands:
                y = normal_depth_rect(q, B, s, c.roughness, ymax=H * 2)
                if y <= max_fill * H:
                    pick = (B, H, y, q / (B * y) if y > 0 else 0); break
        if pick is None and hm is None:                     # lebih besar dari tabel standar -> dangkal & lebar (H=3 m)
            for B, H in [(round(0.4 * i, 1), 3.0) for i in range(1, 41)]:
                y = normal_depth_rect(q, B, s, c.roughness, ymax=H * 2)
                if y <= max_fill * H: pick = (B, H, y, q / (B * y) if y > 0 else 0); break
        if pick is None:
            rows.append(SizeRow(ln, q, s, c.roughness, old, None, 0, 0, "melebihi ukuran maksimum (16 m lebar)" if hm is None else "galian terbatas: lebar 16 m pun tak cukup")); continue
        B, H, y, v = pick
        note = "v > vmax (curam, perlu terjunan/peredam)" if v > vmax else ""
        rows.append(SizeRow(ln, q, s, c.roughness, old, (B, H), y / H, v, note))
    # ukuran tidak boleh mengecil ke hilir
    idx = {r.link: r for r in rows if r.new}
    for _ in range(len(cond)):                         # lebar tidak boleh mengecil ke hilir
        ch = False
        for ln, r in idx.items():
            c = cond[ln]
            for ln2, r2 in idx.items():
                if cond[ln2].from_node == c.to_node and r2.new[0] < r.new[0] - 1e-9:
                    r2.new = (r.new[0], r2.new[1]); r2.note = (r2.note + " lebar mengikuti hulu").strip(); ch = True
        if not ch: break
    return rows


def apply_sizes(inp: InpModel, rows: list[SizeRow], grow_only: bool = False) -> int:
    m = {r.link: r.new for r in rows if r.new}
    def fn(r):
        if r[0] in m and r[1].upper() in RECT:
            B, H = m[r[0]]
            if grow_only and B * H <= float(r[3]) * float(r[2]) + 1e-9: return None   # jangan mengecil (anti-osilasi)
            r = r + ["0"] * (7 - len(r)); r[2], r[3] = str(H), str(B); return r
    n = inp.update_rows("XSECTIONS", fn)
    sync_node_depths(inp)
    return n


def auto_size(inp: InpModel, workdir: str, iterations: int = 2, **kw) -> tuple[list[SizeRow], SimResult]:
    """Loop: simulasi -> ukur -> terapkan. Mengubah inp di tempat. Mengembalikan baris terakhir + hasil terakhir."""
    sw = Swmm(); tmp = os.path.join(workdir, "_auto.inp")
    rows, res = [], None
    for _ in range(max(1, iterations)):
        inp.save(tmp)
        res = sw.run(tmp, tmp[:-4] + ".rpt", tmp[:-4] + ".out")
        rows = suggest_sizes(inp, res, **kw)
        if apply_sizes(inp, rows) == 0:
            break
    inp.save(tmp)
    res = sw.run(tmp, tmp[:-4] + ".rpt", tmp[:-4] + ".out")
    return rows, res


def write_size_csv(path: str, rows: list[SizeRow]):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["link", "Q_desain_cms", "slope", "n", "B_lama", "H_lama", "B_baru", "H_baru", "y/H", "V_m/s", "catatan"])
        for r in rows:
            w.writerow([r.link, f"{r.q_design:.3f}", f"{r.slope:.5f}", r.n, r.old[0], r.old[1],
                        r.new[0] if r.new else "", r.new[1] if r.new else "", f"{r.y_over_h:.2f}", f"{r.v:.2f}", r.note])


def fixed_links(inp: InpModel) -> set:
    """Link yang ukurannya TIDAK boleh di-sizing otomatis: sambungan inlet ke reservoir (ukuran = bukaan inlet, bukan saluran)."""
    nodes, cond = inp.nodes(), inp.conduits()
    return {l for l, c in cond.items() if any(n in nodes and nodes[n].kind == "STORAGE" for n in (c.from_node, c.to_node))}


def size_inlets(inp: InpModel, res: SimResult, depth: float = 1.0, v_in: float = 1.5, fill: float = 0.8, b_max: float = 3.0, b_min: float = 1.0) -> list[dict]:
    """Ukuran inlet reservoir dari debit hasil simulasi: B_total = Q/(fill*depth*v_in); dibagi barrel paralel (tiap barrel <= b_max)."""
    fx = fixed_links(inp); out = []
    def fn(r):
        if r[0] not in fx or r[0] not in res.link_names: return None
        q = res.max_flow(r[0]); btot = max(b_min, q / (fill * depth * v_in)); n = max(1, math.ceil(btot / b_max - 1e-9)); b = round(btot / n + 0.04, 1)
        r = r + ["0"] * (7 - len(r)); r[1] = "RECT_OPEN" if r[1].upper() not in RECT else r[1]; r[2] = str(depth); r[3] = str(b); r[6] = str(n)
        out.append(dict(link=r[0], Q=round(q, 2), B_per_barrel=b, barrels=n, B_total=round(b * n, 1))); return r
    inp.update_rows("XSECTIONS", fn); return out
