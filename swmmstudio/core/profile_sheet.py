"""Profil memanjang (lembar gambar): dari satu node ke hilir sampai outfall / reservoir.
Garis: tanah / jalan, top saluran (tanah + lebihan), dasar (invert), dinding terpasang (precast: tambah / potong / menonjol), muka air maksimum (bila ada hasil run).
Keluaran: PDF / PNG (matplotlib), DXF (ezdxf, layer terpisah), CSV tabel node."""
from __future__ import annotations
import csv, math


def trace(inp, start, res=None):
    """Urutan link dari 'start' ke hilir. Di percabangan ikut link dengan debit puncak terbesar (tanpa hasil run: kapasitas terbesar)."""
    from .reservoir import virtual_links
    nodes, cond = inp.nodes(), inp.conduits(); virt = virtual_links(inp)
    out_of = {}
    for l, c in cond.items():
        if l not in virt: out_of.setdefault(c.from_node, []).append(l)
    def score(l):
        if res is not None and l in res.link_names: return res.max_flow(l)
        c = cond[l]; return c.width * c.depth
    path, seen, n = [], {start}, start
    while n in out_of and nodes[n].kind == "JUNCTION":
        l = max(out_of[n], key=score); c = cond[l]
        if c.to_node in seen: break
        path.append(l); seen.add(c.to_node); n = c.to_node
    return path


def data(inp, road, path, res=None, extra=0.15):
    from . import precast as PC
    from .quantities import ground_at_ends
    nodes, cond = inp.nodes(), inp.conduits(); sta = 0.0; rows, links = [], []
    for i, l in enumerate(path):
        c = cond[l]; H, top, gu, gd, mode = PC.required_height(inp, road, c, nodes, extra)
        a, b = nodes[c.from_node], nodes[c.to_node]
        from .quantities import _inverts
        za, zb = _inverts(inp, c, nodes); wall = max(c.depth, H)
        links.append(dict(name=l, s0=sta, s1=sta + c.length, za=za, zb=zb, top=top, gu=gu, gd=gd, wall=wall, w=c.width, depth=c.depth, mode=mode,
                          slope=(za - zb) / max(c.length, 1e-9) * 100, label=f"{l}  {c.width:g}x{c.depth:g}"))
        for nn, z, g, st in ((c.from_node, za, gu, sta), (c.to_node, zb, gd, sta + c.length)):
            if i == 0 or nn == c.to_node:
                hg = None
                if res is not None and nn in res.node_names: hg = res.max_head(nn)
                rows.append(dict(node=nn, sta=st, invert=z, ground=g, top=top, hgl=hg))
        sta += c.length
    return rows, links


def to_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["node", "station_m", "ground_m", "top_m", "invert_m", "depth_to_top_m", "max_HGL_m"])
        for r in rows: w.writerow([r["node"], round(r["sta"], 2), round(r["ground"], 3), round(r["top"], 3), round(r["invert"], 3), round(r["top"] - r["invert"], 3), "" if r["hgl"] is None else round(r["hgl"], 3)])


def plot(rows, links, path, title="Longitudinal profile", vex=10.0):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(16.5, 8.3))
    for k in links:
        ax.plot([k["s0"], k["s1"]], [k["gu"], k["gd"]], color="#7a5c2e", lw=1.4, label="Ground / road" if k is links[0] else None)
        ax.plot([k["s0"], k["s1"]], [k["top"], k["top"]], color="#c62828", lw=1.2, ls="--", label="Top (ground + margin)" if k is links[0] else None)
        ax.plot([k["s0"], k["s1"]], [k["za"], k["zb"]], color="#0d47a1", lw=2.0, label="Invert" if k is links[0] else None)
        ax.plot([k["s0"], k["s1"]], [k["za"] + k["wall"], k["zb"] + k["wall"]], color="#455a64", lw=1.0, label="Wall top (precast)" if k is links[0] else None)
        ax.text((k["s0"] + k["s1"]) / 2, min(k["za"], k["zb"]) - 0.25, f'{k["label"]}\n{k["slope"]:.2f}%', ha="center", va="top", fontsize=6, rotation=90 if k["s1"] - k["s0"] < 40 else 0)
    if rows and rows[0]["hgl"] is not None:
        ax.plot([r["sta"] for r in rows], [r["hgl"] for r in rows], color="#00acc1", lw=1.2, label="Max HGL")
    for r in rows:
        ax.axvline(r["sta"], color="#bbb", lw=0.4); ax.text(r["sta"], r["top"] + 0.1, r["node"], rotation=90, fontsize=6, va="bottom", ha="center")
    ax.set_xlabel("Station (m)"); ax.set_ylabel("Elevation (m)"); ax.set_title(title); ax.grid(alpha=0.25); ax.legend(loc="upper right", fontsize=7)
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def to_dxf(rows, links, path, vex=10.0):
    import ezdxf
    doc = ezdxf.new("R2010"); msp = doc.modelspace()
    for nm, col in (("PROFILE-GROUND", 30), ("PROFILE-TOP", 1), ("PROFILE-INVERT", 5), ("PROFILE-WALL", 8), ("PROFILE-TEXT", 7)): doc.layers.add(nm, color=col)
    z0 = min(k["za"] for k in links) - 1.0
    Y = lambda z: (z - z0) * vex            # skala vertikal
    for k in links:
        msp.add_lwpolyline([(k["s0"], Y(k["gu"])), (k["s1"], Y(k["gd"]))], dxfattribs={"layer": "PROFILE-GROUND"})
        msp.add_lwpolyline([(k["s0"], Y(k["top"])), (k["s1"], Y(k["top"]))], dxfattribs={"layer": "PROFILE-TOP"})
        msp.add_lwpolyline([(k["s0"], Y(k["za"])), (k["s1"], Y(k["zb"]))], dxfattribs={"layer": "PROFILE-INVERT"})
        msp.add_lwpolyline([(k["s0"], Y(k["za"] + k["wall"])), (k["s1"], Y(k["zb"] + k["wall"]))], dxfattribs={"layer": "PROFILE-WALL"})
        msp.add_text(f'{k["label"]}  {k["slope"]:.2f}%', height=1.2, dxfattribs={"layer": "PROFILE-TEXT", "insert": ((k["s0"] + k["s1"]) / 2, Y(min(k["za"], k["zb"])) - 6), "rotation": 90})
    for r in rows:
        msp.add_line((r["sta"], Y(r["invert"]) - 3), (r["sta"], Y(r["top"]) + 3), dxfattribs={"layer": "PROFILE-TEXT"})
        msp.add_text(f'{r["node"]}  inv {r["invert"]:.2f}  gr {r["ground"]:.2f}', height=1.0, dxfattribs={"layer": "PROFILE-TEXT", "insert": (r["sta"], Y(r["top"]) + 4), "rotation": 90})
    doc.saveas(path)


def export(inp, road, start, path_pdf, res=None, extra=0.15):
    """PDF + DXF + CSV (nama sama). -> ringkasan."""
    p = trace(inp, start, res)
    if not p: raise ValueError(f"{start} has no downstream channel.")
    rows, links = data(inp, road, p, res, extra); base = path_pdf.rsplit(".", 1)[0]
    plot(rows, links, path_pdf, title=f"Longitudinal profile {start} to {rows[-1]['node']}"); to_dxf(rows, links, base + ".dxf"); to_csv(rows, base + ".csv")
    return dict(links=len(p), length=round(links[-1]["s1"], 1), end=rows[-1]["node"], files=[path_pdf, base + ".dxf", base + ".csv"])
