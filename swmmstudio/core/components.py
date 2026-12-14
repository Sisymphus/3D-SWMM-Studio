"""Komponen desain drainase yang bisa ditaruh / diubah manual oleh engineer (tanpa Qt).

Jenis:
  bak      Bak kontrol (control box / manhole)  - pada node ATAU pada saluran di stasiun tertentu (bak antara)
  drop     Terjunan (drop structure)            - pada saluran: dasar hilir diturunkan `height` (offset hilir = height)
  steps    Tangga saluran (stepped channel)     - pada saluran: n anak tangga x riser; beda tinggi total = n x riser
  culvert  Gorong-gorong (di bawah jalan)       - pada saluran: penampang jadi tertutup + kepala gorong-gorong (headwall)
  inlet    Inlet / grating (street inlet)       - pada node: kotak penerima dengan kisi

Efek hidrolik (terjunan, tangga, gorong-gorong) langsung ditulis ke model SWMM (offset / penampang).  Bak & inlet bersifat
data desain (gambar 3D, tabel, volume).  Disimpan di <model>.road.json bersama data jalan (kunci "components").
Volume = perhitungan awal (bukan BQ final).
"""
from __future__ import annotations
import copy
import math
from dataclasses import dataclass, field, asdict

KINDS = {"bak": "Control box (bak kontrol)", "drop": "Drop (terjunan)", "steps": "Stepped channel (tangga saluran)",
         "culvert": "Culvert (gorong-gorong)", "inlet": "Inlet / grating"}
HOSTS = {"bak": ("node", "link"), "drop": ("link",), "steps": ("link",), "culvert": ("link",), "inlet": ("node",)}

DEFAULTS = {
    "bak": dict(L=1.0, W=1.0, wall=0.15, base=0.15, cover=0.15, sump=0.0, depth=0.0, lean=0.10, work=0.30),     # depth 0 = otomatis
    "drop": dict(height=0.5, length=1.0, wall=0.15, base=0.15, lean=0.10, work=0.30),
    "steps": dict(n=3, riser=0.30, wall=0.15, base=0.15, lean=0.10, work=0.30),
    "culvert": dict(shape="CIRCULAR", dia=0.8, width=1.0, height=0.8, headwall=True, headwall_t=0.25, headwall_h=1.2, wing=0.0, lean=0.10),
    "inlet": dict(L=0.6, W=0.4, depth=0.6, wall=0.12, base=0.12, lean=0.0, work=0.20, grate=True),
}
PARAM_LABEL = {"L": "Inner length (m)", "W": "Inner width (m)", "wall": "Wall t (m)", "base": "Base t (m)", "cover": "Cover slab t (m)", "sump": "Sump below invert (m)",
               "depth": "Inner depth (m, 0 = auto)", "lean": "Lean concrete (m)", "work": "Working space / side (m)", "height": "Drop height (m)", "length": "Structure length (m)",
               "n": "Number of steps", "riser": "Riser height (m)", "shape": "Section", "dia": "Diameter (m)", "width": "Width (m)", "headwall": "Headwalls at both ends",
               "headwall_t": "Headwall t (m)", "headwall_h": "Headwall height (m)", "wing": "Wing wall length (m)", "grate": "Grating on top"}


@dataclass
class Component:
    id: str
    kind: str
    host: str                    # "node" | "link"
    name: str                    # nama node / saluran
    station: float = 0.0         # m dari hulu saluran (hanya host link; bak antara)
    params: dict = field(default_factory=dict)
    note: str = ""

    def p(self, k):
        return self.params.get(k, DEFAULTS[self.kind].get(k))


class ComponentError(ValueError):
    pass


def new_id(comps: dict, kind: str) -> str:
    pre = {"bak": "BK", "drop": "TJ", "steps": "TG", "culvert": "GG", "inlet": "IN"}[kind]
    i = 1
    while f"{pre}-{i:02d}" in comps: i += 1
    return f"{pre}-{i:02d}"


def snapshot(comps: dict):
    return copy.deepcopy(comps)


def to_json(comps: dict) -> list:
    return [asdict(c) for c in comps.values()]


def from_json(rows) -> dict:
    out = {}
    for r in rows or []:
        try:
            c = Component(**r); out[c.id] = c
        except TypeError:
            continue
    return out


# ------------------------------------------------------------------ validasi & efek ke model
def validate(inp, c: Component):
    from . import edit
    if c.kind not in KINDS: raise ComponentError(f"unknown component kind {c.kind}")
    if c.host not in HOSTS[c.kind]: raise ComponentError(f"{KINDS[c.kind]} must be placed on a {' or '.join(HOSTS[c.kind])}")
    if c.host == "node":
        if c.name not in inp.nodes(): raise ComponentError(f"node {c.name} not found")
    else:
        k = inp.conduits().get(c.name)
        if k is None: raise ComponentError(f"channel {c.name} not found")
        if c.station < 0 or c.station > k.length + 1e-6: raise ComponentError(f"station must be between 0 and {k.length:.2f} m")
    for key in ("L", "W", "dia", "width", "height", "height", "riser"):
        v = c.params.get(key)
        if isinstance(v, (int, float)) and v <= 0: raise ComponentError(f"{PARAM_LABEL.get(key, key)} must be > 0")
    if c.kind == "steps" and int(c.p("n")) < 1: raise ComponentError("number of steps must be >= 1")


def apply_to_model(inp, comps: dict, c: Component):
    """Tulis efek hidrolik komponen ke model.  Idempotent (selalu 'set', bukan 'tambah')."""
    from . import edit
    validate(inp, c)
    if c.kind == "drop": edit.set_link(inp, c.name, out_offset=round(float(c.p("height")), 3))
    elif c.kind == "steps": edit.set_link(inp, c.name, out_offset=round(int(c.p("n")) * float(c.p("riser")), 3))
    elif c.kind == "culvert":
        k = inp.conduits()[c.name]
        if "_prev" not in c.params: c.params["_prev"] = [k.shape, k.depth, k.width]
        if c.p("shape") == "CIRCULAR": edit.set_link(inp, c.name, shape="CIRCULAR", depth=float(c.p("dia")), width=float(c.p("dia")))
        else: edit.set_link(inp, c.name, shape="RECT_CLOSED", depth=float(c.p("height")), width=float(c.p("width")))
    elif c.kind == "bak" and c.host == "node" and float(c.p("depth") or 0) > 0:
        n = inp.nodes()[c.name]
        if n.kind == "JUNCTION": edit.set_node(inp, c.name, max_depth=float(c.p("depth")) + float(c.p("base")) * 0 + 0.0)


def add(inp, comps: dict, kind: str, host: str, name: str, station: float = 0.0, params: dict | None = None, note: str = "", cid: str | None = None) -> Component:
    p = dict(DEFAULTS[kind]); p.update(params or {})
    c = Component(cid or new_id(comps, kind), kind, host, name, float(station), p, note)
    apply_to_model(inp, comps, c); comps[c.id] = c; return c


def update(inp, comps: dict, cid: str, **kw):
    c = comps[cid]; old = copy.deepcopy(c)
    for k in ("host", "name", "station", "note"):
        if k in kw: setattr(c, k, kw.pop(k))
    c.params.update(kw.pop("params", {}))
    try: apply_to_model(inp, comps, c)
    except Exception:
        comps[cid] = old; raise


def remove(inp, comps: dict, cid: str, restore_model=True):
    from . import edit
    c = comps.pop(cid)
    if not restore_model: return c
    k = inp.conduits().get(c.name) if c.host == "link" else None
    if k is not None:
        if c.kind in ("drop", "steps"): edit.set_link(inp, c.name, out_offset=0.0)
        elif c.kind == "culvert" and "_prev" in c.params:
            sh, d, w = c.params["_prev"]; edit.set_link(inp, c.name, shape=sh, depth=d, width=w)
    return c


def of_element(comps: dict, name: str):
    return [c for c in comps.values() if c.name == name]


def prune(inp, comps: dict) -> int:
    """Buang komponen yang inangnya sudah dihapus."""
    nn, ll = inp.nodes(), inp.conduits(); dead = [i for i, c in comps.items() if (c.host == "node" and c.name not in nn) or (c.host == "link" and c.name not in ll)]
    for i in dead: comps.pop(i)
    return len(dead)


def reconcile(inp, comps: dict, R: dict) -> list:
    """Sesudah auto-design: komponen MANUAL ditegakkan lagi (offset/penampang ditulis ulang) kecuali terjunan/tangga manual pada saluran
    yang diatur ulang oleh auto-design (otomatis menang, komponen manual itu dibuang).  -> daftar id yang dibuang."""
    auto_links = {s["link"] for s in R.get("steps", [])}; dropped = []
    for i, c in list(comps.items()):
        if c.note.startswith("auto"): continue
        if c.kind in ("drop", "steps") and c.name in auto_links: comps.pop(i); dropped.append(i); continue
        try: apply_to_model(inp, comps, c)
        except Exception: pass
    return dropped


# ------------------------------------------------------------------ dari hasil auto-design
def from_design(inp, comps: dict, R: dict, replace_auto=True) -> dict:
    """Ubah hasil network_design (bak, terjunan, tangga, bak antara) menjadi komponen yang bisa diedit manual."""
    if replace_auto:
        for i in [i for i, c in comps.items() if c.note.startswith("auto")]: comps.pop(i)
    cnt = dict(bak=0, drop=0, steps=0)
    stepped = {s["link"]: s for s in R.get("steps", [])}
    for s in stepped.values():
        if s["tipe"] == "terjun":
            cid = new_id(comps, "drop"); comps[cid] = Component(cid, "drop", "link", s["link"], 0.0, {**DEFAULTS["drop"], "height": round(s["tinggi"], 3)}, "auto-design"); cnt["drop"] += 1
        else:
            cid = new_id(comps, "steps"); comps[cid] = Component(cid, "steps", "link", s["link"], 0.0, {**DEFAULTS["steps"], "n": int(s["n_anak_tangga"]), "riser": round(s["tinggi"] / s["n_anak_tangga"], 3)}, "auto-design"); cnt["steps"] += 1
    for b in R.get("bak", []):
        try: dim = float(str(b["dim_dalam_PxL"]).split("x")[0])
        except ValueError: dim = 1.0
        cid = new_id(comps, "bak"); comps[cid] = Component(cid, "bak", "node", b["node"], 0.0, {**DEFAULTS["bak"], "L": dim, "W": dim}, f"auto-design: {b['tipe']}"); cnt["bak"] += 1
    cond = inp.conduits()
    for l, n in R.get("bak_antara", []):
        k = cond.get(l)
        if not k: continue
        for i in range(1, n + 1):
            cid = new_id(comps, "bak"); comps[cid] = Component(cid, "bak", "link", l, round(k.length * i / (n + 1), 2), dict(DEFAULTS["bak"]), "auto-design: bak antara"); cnt["bak"] += 1
    return cnt


# ------------------------------------------------------------------ volume
def _box(Lin, Win, depth, t, base, cover, lean, work, holes=0.0):
    """Beton kotak tertutup/terbuka: dinding + pelat dasar + pelat atas. -> dict volume."""
    Lo, Wo = Lin + 2 * t, Win + 2 * t
    walls = (Lo * Wo - Lin * Win) * depth
    conc = walls + Lo * Wo * base + max(Lo * Wo - holes, 0.0) * cover
    exc = (Lo + 2 * work) * (Wo + 2 * work) * (depth + base + lean + cover)
    env = Lo * Wo * (depth + base + cover) + Lo * Wo * lean
    form = 2 * (Lin + Win) * depth + 2 * (Lo + Wo) * depth + Lo * Wo * 0   # bekisting dinding dalam + luar
    return dict(concrete=conc, lean=Lo * Wo * lean, excavation=exc, backfill=max(exc - env, 0.0), formwork=form)


def _ground_depth(inp, road, k, nodes, station):
    """Kedalaman dari invert ke muka tanah/jalan pada stasiun tertentu."""
    from . import quantities as Q
    inv = Q._inverts(inp, k, nodes)
    if inv is None: return k.depth + 0.3, 0.0
    gu, gd, _ = Q.ground_at_ends(inp, road, k, nodes, "road"); t = station / k.length if k.length else 0.0
    z = inv[0] + (inv[1] - inv[0]) * t; g = gu + (gd - gu) * t
    return max(g - z, k.depth), z


def component_quantities(inp, road, comps: dict | None = None) -> list[dict]:
    comps = comps if comps is not None else getattr(road, "components", {}); nodes = inp.nodes(); conds = inp.conduits(); out = []
    z0 = dict(concrete=0.0, lean=0.0, excavation=0.0, backfill=0.0, formwork=0.0)
    for c in comps.values():
        v = dict(z0); desc = ""; qty = 1
        try:
            if c.kind == "bak":
                if c.host == "node":
                    n = nodes[c.name]; H = float(c.p("depth") or 0) or max(n.max_depth, 0.3)
                else:
                    k = conds[c.name]; H, _ = _ground_depth(inp, road, k, nodes, c.station)
                H += float(c.p("sump")); desc = f"{c.p('L'):.2f} x {c.p('W'):.2f} x {H:.2f} m"
                v = _box(c.p("L"), c.p("W"), H, c.p("wall"), c.p("base"), c.p("cover"), c.p("lean"), c.p("work"))
            elif c.kind == "drop":
                k = conds[c.name]; B = k.width if k.shape != "CIRCULAR" else k.depth; H = k.depth + float(c.p("height")) + 0.1
                desc = f"drop {c.p('height'):.2f} m, box {c.p('length'):.2f} x {B:.2f}"
                v = _box(c.p("length"), B, H, c.p("wall"), c.p("base"), 0.0, c.p("lean"), c.p("work"))
                for key in v: v[key] *= 1.0
            elif c.kind == "steps":
                k = conds[c.name]; n = int(c.p("n")); r = float(c.p("riser")); B = (k.width if k.shape != "CIRCULAR" else k.depth) + 2 * float(c.p("wall")); tread = k.length / max(n, 1)
                conc = n * (B * tread * float(c.p("base")) + B * r * float(c.p("wall")))
                exc = n * (B + 2 * float(c.p("work"))) * tread * (float(c.p("base")) + float(c.p("lean")) + r / 2)
                v = dict(concrete=conc, lean=n * B * tread * float(c.p("lean")), excavation=exc, backfill=0.0, formwork=n * (2 * r * B + 2 * r * tread)); desc = f"{n} steps x {r:.2f} m (total {n * r:.2f} m)"
            elif c.kind == "culvert":
                k = conds[c.name]; Bh = (c.p("dia") if c.p("shape") == "CIRCULAR" else c.p("width")) + 2 * 0.15 + 0.4
                if c.p("headwall"):
                    ht, hh = float(c.p("headwall_t")), float(c.p("headwall_h")); conc = 2 * (Bh * hh * ht + 2 * float(c.p("wing")) * hh * ht * 0.6)
                    v = dict(concrete=conc, lean=2 * Bh * ht * float(c.p("lean")), excavation=2 * (Bh + 0.6) * (ht + 0.6) * hh, backfill=0.0, formwork=2 * (2 * Bh * hh + 2 * hh * ht))
                desc = f"{c.p('shape')} {c.p('dia') if c.p('shape') == 'CIRCULAR' else str(c.p('width')) + 'x' + str(c.p('height'))} m, L={k.length:.1f} m" + (", headwalls" if c.p("headwall") else "")
            elif c.kind == "inlet":
                v = _box(c.p("L"), c.p("W"), c.p("depth"), c.p("wall"), c.p("base"), 0.05 if c.p("grate") else 0.0, c.p("lean"), c.p("work"), holes=(c.p("L") * c.p("W") if c.p("grate") else 0.0))
                desc = f"{c.p('L'):.2f} x {c.p('W'):.2f} x {c.p('depth'):.2f} m" + (" + grating" if c.p("grate") else "")
        except Exception as e:
            desc = f"(not computed: {e})"
        out.append(dict(id=c.id, kind=KINDS[c.kind], host=c.host, name=c.name, station=c.station if c.host == "link" else None, desc=desc, qty=qty, note=c.note, **v))
    return out


def totals(rows):
    return {k: sum(r[k] for r in rows) for k in ("concrete", "lean", "excavation", "backfill", "formwork")}


def to_csv(rows, path):
    import csv
    cols = ["id", "kind", "host", "name", "station", "desc", "concrete", "lean", "excavation", "backfill", "formwork", "note"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in rows: w.writerow([("" if r[k] is None else (f"{r[k]:.3f}" if isinstance(r[k], float) else r[k])) for k in cols])
        t = totals(rows); w.writerow(["TOTAL", "", "", "", "", "", f"{t['concrete']:.3f}", f"{t['lean']:.3f}", f"{t['excavation']:.3f}", f"{t['backfill']:.3f}", f"{t['formwork']:.3f}", ""])
