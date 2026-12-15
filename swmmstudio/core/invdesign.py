"""Desain ulang invert node dari outfall ke hulu dengan kemiringan 0,2-0,3 % (bisa diubah).
 - outfall dikunci (default +3,1 m); node storage: invert = max(invert lama, hilir + slope min x panjang) agar outlet tidak menanjak.
 - kemiringan tiap saluran dipilih di dalam rentang yang paling mengikuti tanah (kedalaman node relatif konstan), dijepit ke [smin, smax].
 - tangga saluran (node bernama C<n>T<m>): turunan bebas >= smin; dibuat mengikuti beda elevasi tanah.
 - node bercabang: invert = satu nilai bersama; bila rentang cabang tidak beririsan dipakai batas bawah terbesar (cabang lain lebih curam) dan node dilaporkan."""
from __future__ import annotations
import re, sys
SMIN, SMAX = 0.002, 0.003


def stair_chains(C):
    """{saluran_kepala: (U, D, [anggota], [panjang])} untuk rantai tangga U -> ..T1..Tk -> D."""
    isT = lambda n: re.fullmatch(r"C\d+T\d+", n) is not None
    out_of = {}
    for l, c in C.items(): out_of.setdefault(c.from_node, []).append(l)
    ch = {}
    for l, c in C.items():
        if isT(c.to_node) and not isT(c.from_node):
            mem = [l]; cur = c.to_node
            while isT(cur):
                nxt = out_of[cur][0]; mem.append(nxt); cur = C[nxt].to_node
            ch[l] = (c.from_node, cur, mem, [C[m].length for m in mem])
    return ch


def design_inverts(inp, ground: dict, outfall: float = 3.1, smin: float = SMIN, smax: float = SMAX):
    """-> (invert{node: m}, flags[(node, teks)], chains).  Tidak mengubah inp."""
    N, C = inp.nodes(), inp.conduits(); fixed = {n: outfall for n, v in N.items() if v.kind == "OUTFALL"}
    ch = stair_chains(C); inchain = {m for h, (u, d, mem, ls) in ch.items() for m in mem}
    isT = lambda n: re.fullmatch(r"C\d+T\d+", n) is not None
    edges = {}
    for l, c in C.items():
        if l in ch:
            u, d, mem, ls = ch[l]; edges.setdefault(u, []).append(("stair", d, sum(ls), l))
        elif l not in inchain:
            edges.setdefault(c.from_node, []).append(("reg", c.to_node, c.length, l))
    inv, flags = {}, []
    sys.setrecursionlimit(10000)

    def get(u):
        if u in inv: return inv[u]
        if u in fixed: inv[u] = fixed[u]; return inv[u]
        es = edges.get(u)
        if not es:
            inv[u] = N[u].invert; flags.append((u, "no outgoing channel: invert unchanged")); return inv[u]
        lows, highs, tg = [], [], []
        for kind, v, L, l in es:
            iv = get(v); gu, gv = ground.get(u), ground.get(v); gd = (gu - gv) if gu is not None and gv is not None else None
            if kind == "stair":
                lows.append(iv + smin * L); tg.append(iv + max(gd if gd is not None else 0.0, smin * L))
            else:
                lo, hi = iv + smin * L, iv + smax * L; lows.append(lo); highs.append(hi)
                tg.append(min(max(iv + gd, lo), hi) if gd is not None else lo)
        lo = max(lows); hi = min(highs) if highs else 1e9
        if lo <= hi + 1e-9: val = min(max(sum(tg) / len(tg), lo), hi)
        else: val = lo; flags.append((u, "branch slope ranges do not overlap: steeper branch"))
        if N[u].kind == "STORAGE": val = max(N[u].invert, lo)
        inv[u] = val; return val

    for n in N:
        if n not in inv and not isT(n): get(n)
    for h, (u, d, mem, ls) in ch.items():
        tot = sum(ls); cum = 0.0
        for m, L in zip(mem[:-1], ls[:-1]):
            cum += L; inv[C[m].to_node] = inv[u] - (inv[u] - inv[d]) * cum / tot
    return inv, flags, ch


def apply_inverts(inp, inv: dict) -> int:
    """Tulis invert ke JUNCTIONS/OUTFALLS/STORAGE dan sambungkan dasar saluran ke invert node (offset 0)."""
    from . import edit
    n = 0
    for sec in ("JUNCTIONS", "OUTFALLS", "STORAGE"):
        def fn(r, sec=sec):
            nonlocal n
            if r and r[0] in inv:
                r = list(r); r[1] = f"{inv[r[0]]:.3f}"; n += 1; return r
        inp.update_rows(sec, fn)
    edit.connect_beds(inp)
    return n
