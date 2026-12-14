"""MCP server: menghubungkan SWMM Studio ke Claude (Claude Desktop / Claude Code) lewat stdio.

Jalankan:  python -m swmmstudio.mcp_server
PENTING: stdout dipakai protokol MCP -> jangan print() apa pun ke stdout; log ke stderr.
Model dipegang di memori. Hasil edit TIDAK menimpa file asli kecuali path yang sama diminta eksplisit.
"""
from __future__ import annotations
import os, sys, json, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from mcp.server.mcpserver import MCPServer as _Server      # mcp >= 2
except ImportError:                                               # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from swmmstudio.core.inp import InpModel
from swmmstudio.core.runner import Swmm
from swmmstudio.core.road import RoadProject
from swmmstudio.core import design, cad, network_design, masterplan, cad_sheet
from swmmstudio.core.dxf_export import export_dxf, ExportOptions

server = _Server("swmm-studio")
S = {"inp": None, "path": None, "res": None, "site": None, "road": None, "work": tempfile.mkdtemp(prefix="swmmstudio_")}


def _need():
    if S["inp"] is None:
        raise ValueError("Belum ada model. Panggil open_model dulu.")
    return S["inp"]


def _default_out(suffix):
    base = os.path.splitext(S["path"] or os.path.join(S["work"], "model.inp"))[0]
    return base + suffix


@server.tool()
def open_model(path: str) -> dict:
    """Buka file SWMM .inp (path absolut). Sidecar <nama>.site.json (reservoir) dan <nama>.road.json (jalan) ikut dimuat bila ada."""
    path = os.path.abspath(os.path.expanduser(path))
    S["inp"], S["path"], S["res"] = InpModel.load(path), path, None
    stem = os.path.splitext(path)[0]
    S["site"] = cad.load_site(stem + ".site.json") if os.path.exists(stem + ".site.json") else None
    S["road"] = RoadProject.load(stem + ".road.json") if os.path.exists(stem + ".road.json") else None
    return model_summary()


@server.tool()
def model_summary() -> dict:
    """Ringkasan model: jumlah objek, opsi routing, satuan, penampang yang dipakai."""
    inp = _need(); nodes, cond = inp.nodes(), inp.conduits()
    kinds: dict = {}
    for n in nodes.values(): kinds[n.kind] = kinds.get(n.kind, 0) + 1
    shapes: dict = {}
    for c in cond.values():
        k = f"{c.shape} {c.width:g}x{c.depth:g}"; shapes[k] = shapes.get(k, 0) + 1
    return {"file": S["path"], "node": kinds, "konduit": len(cond), "penampang": shapes,
            "subcatchment": len(inp.rows("SUBCATCHMENTS")), "flow_units": inp.option("FLOW_UNITS"),
            "routing": inp.option("FLOW_ROUTING"), "end_time": inp.option("END_TIME"),
            "ada_data_reservoir": S["site"] is not None, "ada_data_jalan": S["road"] is not None,
            "sudah_disimulasi": S["res"] is not None}


@server.tool()
def list_conduits(limit: int = 200, only_problem: bool = False) -> list:
    """Daftar saluran: from/to, panjang, slope, penampang; plus Qmax, V, Q/Qpenuh bila sudah disimulasi."""
    inp = _need(); cond, sl, res = inp.conduits(), design.link_slopes(inp), S["res"]
    out = []
    for n, c in cond.items():
        d = {"link": n, "from": c.from_node, "to": c.to_node, "L_m": round(c.length, 1), "slope": round(sl[n], 5),
             "shape": c.shape, "B": c.width, "H": c.depth}
        if res and n in res.link_names:
            i = res.link_names.index(n); qf = res.link_fullflow[i]
            d.update(q_max=round(res.max_flow(n), 3), v_max=round(res.max_velocity(n), 2),
                     q_per_qfull=round(res.max_flow(n) / qf, 2) if qf else None)
        if only_problem and not (sl[n] < 0.0002 or (d.get("q_per_qfull") or 0) > 1):
            continue
        out.append(d)
    return out[:limit]


@server.tool()
def run_simulation() -> dict:
    """Jalankan SWMM pada model di memori. Mengembalikan continuity error, jumlah warning, node banjir, 10 saluran paling terbebani."""
    inp = _need(); tmp = os.path.join(S["work"], "run.inp"); inp.save(tmp)
    S["res"] = r = Swmm().run(tmp, tmp[:-4] + ".rpt", tmp[:-4] + ".out")
    flooded = sorted(((r.node_overflow_max[i], n) for i, n in enumerate(r.node_names) if r.node_overflow_max[i] > 1e-4), reverse=True)
    load = sorted(((r.max_flow(n) / r.link_fullflow[i], n) for i, n in enumerate(r.link_names) if r.link_fullflow[i] > 0), reverse=True)[:10]
    return {"continuity_runoff_%": round(r.continuity[0], 3), "continuity_flow_%": round(r.continuity[1], 3),
            "warnings": r.warnings, "jumlah_node_banjir": len(flooded),
            "node_banjir_terburuk": [{"node": n, "q_cms": round(q, 2)} for q, n in flooded[:10]],
            "saluran_terbebani": [{"link": n, "q_per_qpenuh": round(x, 2), "q_max": round(r.max_flow(n), 3)} for x, n in load]}


@server.tool()
def check_model(min_slope: float = 0.0002) -> dict:
    """Cek desain: saluran datar/negatif, node dangkal, node terputus, banjir, kapasitas kurang, kecepatan >3 atau <0.6 m/s.
    Hasil simulasi dipakai bila sudah run_simulation."""
    return design.check_model(_need(), S["res"], min_slope=min_slope)


@server.tool()
def set_section(links: list[str] | str, shape: str | None = None, depth: float | None = None,
                width: float | None = None, talud: float | None = None) -> dict:
    """Ubah penampang saluran. links = daftar nama atau "ALL". shape: RECT_OPEN/RECT_CLOSED/TRAPEZOIDAL/CIRCULAR.
    depth = tinggi (m), width = lebar dasar (m; diameter utk CIRCULAR), talud = H:V. MaxDepth node ikut disesuaikan."""
    n = design.set_sections(_need(), links, shape, depth, width, talud); S["res"] = None
    return {"konduit_diubah": n}


@server.tool()
def set_invert(node: str, invert: float) -> dict:
    """Ubah elevasi dasar (invert) satu node (m)."""
    design.set_invert(_need(), node, invert); S["res"] = None
    return {"node": node, "invert": invert, "slope_link_terhubung": {k: round(v, 5) for k, v in design.link_slopes(S["inp"]).items()
            if S["inp"].conduits()[k].from_node == node or S["inp"].conduits()[k].to_node == node}}


@server.tool()
def set_design_storm(total_mm: float, duration_min: float = 120, peak_at: float = 0.4) -> dict:
    """Ganti hujan rencana dengan hyetograph segitiga: total tinggi hujan (mm), durasi (menit), posisi puncak (0-1)."""
    r = design.set_design_storm(_need(), total_mm, duration_min, peak_at); S["res"] = None
    return r


@server.tool()
def auto_size(iterations: int = 2, max_fill: float = 0.8, vmax: float = 3.0, min_slope: float = 0.0002,
              save_csv: bool = True) -> dict:
    """Ukur ulang saluran persegi otomatis (Manning, ukuran standar): y/H <= max_fill, V <= vmax. Iterasi simulasi->ukur->terapkan.
    Saluran dengan slope datar/negatif TIDAK diubah (perbaiki invert dulu). Ukuran tidak mengecil ke hilir."""
    inp = _need()
    rows, S["res"] = design.auto_size(inp, S["work"], iterations=iterations, max_fill=max_fill, vmax=vmax, min_slope=min_slope)
    csv_path = None
    if save_csv:
        csv_path = _default_out("_ukuran.csv"); design.write_size_csv(csv_path, rows)
    r = S["res"]
    return {"diubah": sum(1 for x in rows if x.new and x.new != x.old[::-1]),
            "dilewati": [{"link": x.link, "alasan": x.note} for x in rows if not x.new],
            "peringatan_kecepatan": [x.link for x in rows if "v > vmax" in x.note],
            "csv": csv_path, "node_banjir_setelah": sum(1 for v in r.node_overflow_max if v > 1e-4),
            "continuity_flow_%": round(r.continuity[1], 3)}


@server.tool()
def design_network(smin: float = 0.002, smax: float = 0.005, drop_single_max: float = 1.0, step_height: float = 0.6,
                   bak_spacing: float = 50.0, dead_end_radius: float = 150.0, export: bool = True,
                   masterplan_dxf: str | None = None, h_min: float = 0.6, built_imperv: float = 80.0,
                   rain_mm_h: float | None = None, rain_minutes: float = 60, split_steps: bool = False) -> dict:
    """Desain jaringan lengkap: sambung node buntu (inlet reservoir / saluran terdekat), outlet reservoir (orifice),
    naikkan dasar yang datar (min slope), terjunan (<= drop_single_max) & TANGGA SALURAN (anak tangga <= step_height) utk beda tinggi
    ekstrem, ukur penampang, tabel bak kontrol. Tulis <nama>_design.inp, CSV tabel, dan DXF terskala + simbol bak."""
    inp = _need(); o = network_design.DesignOpts(smin=smin, smax=smax, drop_single_max=drop_single_max, step_height=step_height,
                                                  bak_spacing=bak_spacing, dead_end_radius=dead_end_radius, split_steps=split_steps)
    if rain_mm_h: design.set_constant_storm(inp, rain_mm_h, rain_minutes)
    ref, lu = None, []
    if masterplan_dxf:   # elevasi tanah referensi + % kedap air dari masterplan
        mdxf = os.path.abspath(os.path.expanduser(masterplan_dxf))
        mp = masterplan.read_masterplan(mdxf, masterplan.model_bbox(inp), os.path.splitext(mdxf)[0] + ".mpcache.json")
        ref = masterplan.ground_report(inp, mp); lu = masterplan.apply_landuse(inp, mp, built_imperv)
        o.h_min = h_min; o.ground = {r["node"]: r["ground_ref"] for r in ref if r["ground_ref"] is not None and r["jarak_label_m"] <= 120 and r["kind"] != "STORAGE"}
    R = network_design.design_network(inp, S["work"], o); S["res"] = R["result"]
    out = {"asumsi_perlu_verifikasi": [f"{x.get('node', x.get('link'))}: {x['status']}" for x in R["log"]],
           "dasar_dinaikkan": len(R["raised"]), "terjunan": sum(s["tipe"] == "terjun" for s in R["steps"]),
           "tangga_saluran": [{"link": s["link"], "tinggi": round(s["tinggi"], 1), "anak_tangga": s["n_anak_tangga"]} for s in R["steps"] if s["tipe"] == "tangga"],
           "bak_kontrol": len(R["bak"]), "bak_antara": sum(n for _, n in R["bak_antara"]),
           "node_banjir_setelah": sum(1 for v in S["res"].node_overflow_max if v > 1e-4),
           "slope_tak_terpenuhi": [x["link"] for x in R["log"] if x["jenis"] == "slope_tak_terpenuhi"], "catchment_diubah_imperv": len(lu)}
    if export:
        base = os.path.splitext(S["path"])[0] + "_design"; inp.save(base + ".inp")
        network_design.write_schedule(base + "_bak_dan_tangga.csv", R["bak"], R["bak_antara"], R["steps"], R["raised"], R["log"])
        design.write_size_csv(base + "_ukuran.csv", R["size_rows"])
        if ref: network_design.write_ground_csv(base + "_cek_elevasi_tanah.csv", ref)
        export_dxf(inp, base + "_terskala.dxf", S["site"], S["road"], ExportOptions(plot_scale=2000))
        network_design.append_bak_to_dxf(base + "_terskala.dxf", R["bak"], 2000); out["file"] = base + ".inp"
    return out


@server.tool()
def export_cad_sheet(masterplan_dxf: str, path: str | None = None, plot_scale: int = 1000, setback: float = 2.0) -> dict:
    """Gambar CAD lengkap: saluran terskala (rata di sisi jalan, jarak setback dari tepi aspal), bak kontrol, IL, tag koordinat,
    panjang center line, i, panah aliran, ukuran. Node digeser ke garis acuan & panjang model diperbarui dari center line."""
    inp = _need(); mdxf = os.path.abspath(os.path.expanduser(masterplan_dxf))
    mp = masterplan.read_masterplan(mdxf, masterplan.model_bbox(inp), os.path.splitext(mdxf)[0] + ".mpcache.json")
    mv = cad_sheet.reposition(inp, mp.asphalt, setback); G = cad_sheet._link_geometry(inp, mp.asphalt); cad_sheet.update_lengths(inp, G)
    out = os.path.abspath(os.path.expanduser(path)) if path else _default_out("_gambar.dxf")
    st = cad_sheet.build_sheet(inp, out, mp, plot_scale); S["res"] = None
    return {"file": out, "node_digeser": mv["digeser"], "link": st["link"], "bak": st["bak"], "audit_error": st["audit_error"],
            "catatan": "jalankan run_simulation & save_model lagi karena koordinat dan panjang saluran berubah"}


@server.tool()
def export_row_sheet(masterplan_dxf: str, path: str | None = None, csv_path: str | None = None, plot_scale: int = 1000) -> dict:
    """Generate penampang SEMUA ROW (60/50/32/23) dari as jalan masterplan: median, aspal, kanstin K7, paving, taman, strip saluran,
    slope taman utility, batas ROW (layer RD_*) + gambar saluran. Saluran digeser sesuai kelas ROW; CSV cek lebar saluran vs strip."""
    from .core import row_sections
    inp = _need(); mdxf = os.path.abspath(os.path.expanduser(masterplan_dxf))
    out = os.path.abspath(os.path.expanduser(path)) if path else _default_out("_penampang_row.dxf")
    csvp = os.path.abspath(os.path.expanduser(csv_path)) if csv_path else os.path.splitext(out)[0] + "_cek_lebar.csv"
    r = row_sections.export_row_sheet(inp, mdxf, out, csvp, plot_scale); S["res"] = None
    r.update({"file": out, "csv": csvp, "catatan": "koordinat/panjang saluran berubah: run_simulation & save_model lagi"}); return r


@server.tool()
def export_plan_inf(inf_dxf: str, masterplan_dxf: str, path: str | None = None, steps_csv: str | None = None, plot_scale: int = 1000) -> dict:
    """Gambar saluran yang mengikuti LAYOUT file CAD saluran (layer SALURAN U 80 = muka luar sisi jalan) + penampang ROW masterplan.
    SWMM hanya untuk ukuran, IL, dan data bak. Pertemuan saluran = union footprint; bak kontrol = persegi di irisan strip saluran."""
    from .core import plan_inf
    inp = _need(); out = os.path.abspath(os.path.expanduser(path)) if path else _default_out("_layout_inf.dxf")
    r = plan_inf.export_plan(inp, os.path.abspath(os.path.expanduser(inf_dxf)), os.path.abspath(os.path.expanduser(masterplan_dxf)), out,
                             os.path.abspath(os.path.expanduser(steps_csv)) if steps_csv else None, plot_scale); S["res"] = None
    return {"file": out, "jalur": r["kinds"], "bak": r["st"]["bak"], "audit_error": r["st"]["audit_error"],
            "perlu_dicek": [l for l, f in r["FL"].items() if f["kind"] in ("lurus", "stub_dalam")], "perapian_layout": len(r["snaplog"]), "catatan": "panjang saluran = center line; run_simulation & save_model lagi"}


@server.tool()
def check_cad_layout(inf_dxf: str, out_dir: str | None = None) -> dict:
    """Periksa file CAD layout saluran sebelum dipakai: celah/ujung tak tersambung, silang tanpa titik, garis dobel, node tak tepat di garis,
    node dempet, link tanpa garis. Tulis cek_input_cad.csv + penanda DXF (lingkaran di lokasi masalah)."""
    from .core import cad_check, plan_inf
    inp = _need(); nd = inp.nodes(); d = os.path.abspath(os.path.expanduser(out_dir)) if out_dir else os.path.dirname(_default_out(".x"))
    os.makedirs(d, exist_ok=True); dxf = os.path.abspath(os.path.expanduser(inf_dxf))
    lines = plan_inf.read_inf_lines(dxf, masterplan.model_bbox(inp, 300), os.path.splitext(dxf)[0] + ".salcache.json")
    iss = cad_check.check_layout(lines, {k: (v.x, v.y) for k, v in nd.items()})
    cad_check.write_issues(iss, os.path.join(d, "cek_input_cad.csv"), os.path.join(d, "cek_input_cad_penanda.dxf"))
    return {"jumlah_masalah": len(iss), "ringkasan": {f"{a}/{b}": n for (a, b), n in cad_check.summary(iss).items()}, "folder": d}


@server.tool()
def audit_model(tide: float = 3.0, inlet_max: float = 3.0, w_max: float = 8.0, with_result: bool = True) -> dict:
    """Audit model: ujung buntu, reservoir tanpa outlet, inlet reservoir terlalu besar, lebar ekstrem, saluran pendek-lebar, slope datar,
    node di dalam reservoir, outfall di bawah pasang, + hasil simulasi (banjir, kapasitas). Tiap temuan ada saran."""
    from .core import model_audit
    inp = _need(); res = S.get("res") if with_result else None
    it = model_audit.audit(inp, res, tide=tide, inlet_max=inlet_max, w_max=w_max)
    return {"jumlah": len(it), "ringkasan": model_audit.summary(it), "temuan": it[:80]}


@server.tool()
def scan_cad_layers(path: str) -> dict:
    """Pindai layer DXF dan tebak perannya (pipe/node/catchment/road/elev/reservoir/inlet/outlet/overflow/ignore)."""
    p = os.path.abspath(os.path.expanduser(path))
    return {"layer": {k: dict(v) if hasattr(v, "items") else v for k, v in cad.scan_layers(p).items()}, "tebakan_peran": cad.guess_roles(p)}


@server.tool()
def import_cad(path: str, roles: dict | None = None, tol: float = 0.5, depth: float = 0.8, width: float = 0.8,
               slope: float = 0.003, shape: str = "RECT_OPEN", scale: float | None = None) -> dict:
    """Impor DXF jadi model SWMM (menggantikan model di memori). roles = {layer: peran}; kosong = tebakan otomatis."""
    p = os.path.abspath(os.path.expanduser(path)); roles = roles or cad.guess_roles(p)
    res = cad.read_cad(p, roles, cad.CadOptions(tol=tol, depth=depth, width=width, slope=slope, shape=shape, scale=scale))
    S["inp"], S["res"], S["path"] = cad.to_inp(res), None, os.path.splitext(p)[0] + ".inp"
    S["site"] = ({"reservoirs": {n: dict(poly=[list(q) for q in r["poly"]], area_m2=r["area_m2"], depth=r["depth"])
                         for n, r in res.reservoirs.items()}} if res.reservoirs else None)
    S["road"] = cad.to_road_project(res)
    return {"ringkasan": res.summary(), "warnings": res.warnings[:20], "peran_dipakai": roles, "akan_disimpan_ke": S["path"]}


@server.tool()
def export_dxf_scaled(path: str | None = None, plot_scale: int = 500, unit: str = "m", wall: float = 0.15) -> dict:
    """Ekspor DXF saluran berskala (lebar/tinggi asli, dinding, reservoir, catchment, jalan, potongan tipikal)."""
    inp = _need(); out = os.path.abspath(os.path.expanduser(path)) if path else _default_out("_terskala.dxf")
    st = export_dxf(inp, out, S["site"], S["road"], ExportOptions(unit=unit, plot_scale=plot_scale, wall=wall))
    return {"file": out, "isi": st}


@server.tool()
def save_model(path: str | None = None) -> dict:
    """Simpan model. Default <nama>_design.inp di sebelah file asli (file asli tidak ditimpa). Buka lagi di GUI dengan Ctrl+R / Buka."""
    inp = _need(); out = os.path.abspath(os.path.expanduser(path)) if path else _default_out("_design.inp")
    inp.save(out)
    stem_src, stem_out = (os.path.splitext(S["path"] or "")[0], os.path.splitext(out)[0])
    if stem_src != stem_out:
        if S["site"]: json.dump(S["site"], open(stem_out + ".site.json", "w", encoding="utf-8"), indent=1)
        if S["road"]: S["road"].save(stem_out + ".road.json")
    return {"file": out}


def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
