"""Scenario manager: simpan beberapa versi model (mis. lebar saluran dibatasi 3 m vs ada saluran tambahan), jalankan semuanya, bandingkan hasilnya.
Skenario = salinan .inp + .road.json di <model>.scenarios/. Metrik diambil dari hasil simulasi dan laporan .rpt."""
from __future__ import annotations
import os, re, json, shutil

METRICS = [  # (kunci, judul, lebih_kecil_lebih_baik)
    ("outfall_peak", "Outfall peak (m3/s)", None), ("outfall_vol", "Outfall volume (10^6 L)", None), ("flood_vol", "Flooding volume (10^6 L)", True),
    ("nodes_flooded", "Flooded nodes", True), ("over", "Channels OVER (Q/Qf>=1) or flooded", True), ("near", "Channels NEAR (0.8-1)", None),
    ("max_ratio", "Max Q/Qfull", None), ("channels", "Channels", None), ("length_m", "Total length (m)", None),
    ("concrete_m3", "Concrete (m3)", True), ("joints", "Joints", None), ("continuity", "Continuity error (%)", None)]


class ScenarioError(Exception): pass


def store_dir(inp_path: str) -> str: return os.path.splitext(inp_path)[0] + ".scenarios"


def _safe(name: str) -> str:
    n = re.sub(r"[^\w\- .]", "_", name).strip()
    if not n: raise ScenarioError("Scenario name is empty")
    return n


def names(inp_path: str) -> list[str]:
    d = store_dir(inp_path)
    return sorted(f[:-4] for f in os.listdir(d) if f.endswith(".inp")) if os.path.isdir(d) else []


def save(inp_path: str, name: str, overwrite: bool = False) -> str:
    """Salin model aktif (yang sudah disimpan di disk) + .road.json sebagai skenario."""
    if not inp_path or not os.path.exists(inp_path): raise ScenarioError("Save the model first")
    d = store_dir(inp_path); os.makedirs(d, exist_ok=True); n = _safe(name); dst = os.path.join(d, n + ".inp")
    if os.path.exists(dst) and not overwrite: raise ScenarioError(f"Scenario '{n}' already exists")
    shutil.copy(inp_path, dst); side = os.path.splitext(inp_path)[0] + ".road.json"
    if os.path.exists(side): shutil.copy(side, os.path.join(d, n + ".road.json"))
    return dst


def remove(inp_path: str, name: str):
    d = store_dir(inp_path)
    for e in (".inp", ".road.json", ".rpt", ".out", ".metrics.json"):
        p = os.path.join(d, name + e)
        if os.path.exists(p): os.remove(p)


def restore(inp_path: str, name: str):
    """Tulis skenario ke model aktif (menimpa .inp dan .road.json)."""
    d = store_dir(inp_path); src = os.path.join(d, name + ".inp")
    if not os.path.exists(src): raise ScenarioError(f"Scenario '{name}' not found")
    shutil.copy(src, inp_path); side = os.path.join(d, name + ".road.json"); dst = os.path.splitext(inp_path)[0] + ".road.json"
    if os.path.exists(side): shutil.copy(side, dst)


def _rpt_numbers(rpt_text: str) -> dict:
    out = {}
    i = rpt_text.find("Outfall Loading Summary")
    if i >= 0:
        m = re.search(r"^\s*System\s+[\d.]+\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", rpt_text[i:], re.M)
        if m: out["outfall_peak"], out["outfall_vol"] = float(m.group(2)), float(m.group(3))
    m = re.search(r"Flooding Loss\s*\.*\s+([\d.]+)\s+([\d.]+)", rpt_text)
    out["flood_vol"] = float(m.group(2)) if m else 0.0
    return out


def metrics(inp, road, res, rpt_path: str) -> dict:
    from . import problems as PR, section as SC
    from .reservoir import virtual_links
    nodes, cond = inp.nodes(), inp.conduits(); virt = virtual_links(inp)
    npb, lpb = PR.analyze(inp, res, nodes, cond); lpb = [p for p in lpb if p.name not in virt]
    m = _rpt_numbers(open(rpt_path, encoding="utf-8", errors="replace").read()) if os.path.exists(rpt_path) else {}
    rat = [res.max_flow(p) / res.link_fullflow[res.link_names.index(p)] for p in res.link_names if p not in virt and res.link_fullflow[res.link_names.index(p)] > 0]
    real = [c for n, c in cond.items() if n not in virt]
    tot = SC.totals(SC.table(inp, road))
    m.update(nodes_flooded=len(npb), over=sum(1 for p in lpb if p.cls >= 2), near=sum(1 for p in lpb if p.cls == 1), max_ratio=round(max(rat), 3) if rat else 0.0,
             channels=len(real), length_m=round(sum(c.length for c in real), 1), concrete_m3=round(tot["concrete_m3"], 1), joints=int(tot["joints"]), continuity=round(res.continuity[1], 3))
    for k, _, _ in METRICS: m.setdefault(k, 0.0)
    return m


def run(inp_path: str, name: str, swmm) -> dict:
    """Jalankan skenario tersimpan; hasil metrik disimpan di <skenario>.metrics.json."""
    from .inp import InpModel
    from .road import RoadProject
    d = store_dir(inp_path); p = os.path.join(d, name + ".inp")
    if not os.path.exists(p): raise ScenarioError(f"Scenario '{name}' not found")
    inp = InpModel.load(p); side = os.path.join(d, name + ".road.json"); road = RoadProject.load(side) if os.path.exists(side) else RoadProject()
    rpt, out = os.path.join(d, name + ".rpt"), os.path.join(d, name + ".out")
    res = swmm.run(p, rpt, out); m = metrics(inp, road, res, rpt)
    json.dump(m, open(os.path.join(d, name + ".metrics.json"), "w")); return m


def cached(inp_path: str, name: str):
    p = os.path.join(store_dir(inp_path), name + ".metrics.json")
    return json.load(open(p)) if os.path.exists(p) else None
