"""Diagnosa hasil simulasi: node banjir dan saluran yang tidak sanggup menampung debit.

Kelas saluran (berdasarkan Qmax/Qfull dan banjir di ujung-ujungnya):
  0 OK          Q/Qfull < 0.80
  1 NEAR        0.80 <= Q/Qfull < 1.00   (hampir penuh)
  2 OVER        Q/Qfull >= 1.00          (kapasitas terlampaui / tertekan)
  3 FLOODING    salah satu ujung node banjir (overflow > 0)  -> air keluar dari saluran
Catatan: Qfull = debit penuh SWMM untuk penampang itu (tanpa tekanan balik); pada dynamic wave Q/Qfull sedikit > 1 bisa terjadi
tanpa banjir, karena itu kelas 3 (banjir nyata) dipisah dari kelas 2.
"""
from __future__ import annotations
from dataclasses import dataclass

CLASS_NAME = ["OK (< 80% of full flow)", "Near capacity (80-100%)", "Over capacity (Q > Qfull)", "Flooding at an end node"]
CLASS_RGB = [(46, 160, 80), (235, 190, 30), (240, 120, 20), (210, 30, 40)]


@dataclass
class LinkProblem:
    name: str; ratio: float; qmax: float; qfull: float; vmax: float; cls: int; flood_nodes: tuple; width: float; depth: float


@dataclass
class NodeProblem:
    name: str; overflow: float; depth_max: float; rim_depth: float; kind: str


def analyze(inp, res, nodes, conduits, tol=1e-6):
    over = {n: res.node_overflow_max[i] for i, n in enumerate(res.node_names)}
    flooded = {n for n, q in over.items() if q > tol}
    nprob = []
    for n in flooded:
        nd = nodes.get(n)
        nprob.append(NodeProblem(n, over[n], res.max_depth(n), nd.max_depth if nd else 0.0, nd.kind if nd else "?"))
    nprob.sort(key=lambda p: -p.overflow)
    lprob = []
    from .reservoir import virtual_links
    virt = virtual_links(inp)       # port reservoir bukan saluran
    for i, n in enumerate(res.link_names):
        c = conduits.get(n)
        if c is None or n in virt: continue
        qf = res.link_fullflow[i]; q = res.max_flow(n); ratio = q / qf if qf else 0.0
        fl = tuple(x for x in (c.from_node, c.to_node) if x in flooded)
        cls = 3 if fl else 2 if ratio >= 1.0 else 1 if ratio >= 0.8 else 0
        lprob.append(LinkProblem(n, ratio, q, qf, res.max_velocity(n), cls, fl, c.width, c.depth))
    lprob.sort(key=lambda p: (-p.cls, -p.ratio))
    return nprob, lprob


def summary(nprob, lprob) -> str:
    cnt = [sum(1 for p in lprob if p.cls == k) for k in range(4)]
    return (f"{len(nprob)} flooded nodes | channels: {cnt[3]} flooding, {cnt[2]} over capacity, {cnt[1]} near capacity, {cnt[0]} OK")
