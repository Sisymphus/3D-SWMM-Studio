"""Wrapper ctypes untuk libswmm5: jalanin simulasi + snapshot state tiap interval (basis animasi)."""
from __future__ import annotations
import ctypes, os, sys
from dataclasses import dataclass, field

OBJ_NODE, OBJ_LINK = 2, 3
NODE_ELEV, NODE_DEPTH, NODE_HEAD, NODE_OVERFLOW = 301, 303, 304, 308
LINK_FLOW, LINK_DEPTH, LINK_VELOCITY, LINK_FULLFLOW = 410, 411, 412, 406


def find_lib() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, "..", ".."))
    names = ["swmm5.dll"] if sys.platform == "win32" else (
        ["libswmm5.dylib"] if sys.platform == "darwin" else ["libswmm5.so"])
    dirs = [os.path.join(root, "lib"), root, os.getcwd()]
    mei = getattr(sys, "_MEIPASS", None)          # hasil build PyInstaller
    if mei:
        dirs.insert(0, os.path.join(mei, "lib"))
        dirs.insert(1, mei)
    for d in dirs:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return p
    raise FileNotFoundError(f"{names[0]} not found (put it in the lib/ folder)")


@dataclass
class SimResult:
    node_names: list[str] = field(default_factory=list)
    link_names: list[str] = field(default_factory=list)
    times: list[float] = field(default_factory=list)            # hari sejak start (SWMM date)
    node_depth: list[list[float]] = field(default_factory=list)  # [frame][node]
    node_head: list[list[float]] = field(default_factory=list)
    link_flow: list[list[float]] = field(default_factory=list)   # [frame][link]
    link_velocity: list[list[float]] = field(default_factory=list)
    link_fullflow: list[float] = field(default_factory=list)
    node_overflow_max: list[float] = field(default_factory=list)
    # maksimum dari SETIAP langkah hitung (bukan hanya snapshot) -> akurat untuk puncak debit / muka air
    link_flow_max: list[float] = field(default_factory=list)
    link_vel_max: list[float] = field(default_factory=list)
    node_depth_max: list[float] = field(default_factory=list)
    node_head_max: list[float] = field(default_factory=list)
    warnings: int = 0
    continuity: tuple = (0.0, 0.0, 0.0)  # runoff, flow, quality (%)

    def max_head(self, node: str) -> float:
        i = self.node_names.index(node)
        return self.node_head_max[i] if self.node_head_max else max(f[i] for f in self.node_head)

    def max_depth(self, node: str) -> float:
        i = self.node_names.index(node)
        return self.node_depth_max[i] if self.node_depth_max else max(f[i] for f in self.node_depth)

    def max_flow(self, link: str) -> float:
        i = self.link_names.index(link)
        return self.link_flow_max[i] if self.link_flow_max else max(abs(f[i]) for f in self.link_flow)

    def max_velocity(self, link: str) -> float:
        i = self.link_names.index(link)
        return self.link_vel_max[i] if self.link_vel_max else max(abs(f[i]) for f in self.link_velocity)


def _barrels(path: str) -> dict:
    out, sec = {}, ""
    try:
        for ln in open(path, encoding="utf-8", errors="replace"):
            t = ln.strip()
            if t.startswith("["): sec = t.upper(); continue
            if sec == "[XSECTIONS]" and t and not t.startswith(";"):
                p = t.split()
                if len(p) > 6:
                    try: out[p[0]] = max(1, int(float(p[6])))
                    except ValueError: pass
    except OSError:
        pass
    return out


class SwmmError(RuntimeError):
    pass


class Swmm:
    def __init__(self, lib_path: str | None = None):
        self.lib = ctypes.CDLL(lib_path or find_lib())
        L = self.lib
        L.swmm_getValue.restype = ctypes.c_double
        L.swmm_getValue.argtypes = [ctypes.c_int, ctypes.c_int]
        L.swmm_getCount.argtypes = [ctypes.c_int]
        L.swmm_getName.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        L.swmm_getVersion.restype = ctypes.c_int

    def version(self) -> int:
        return self.lib.swmm_getVersion()

    def _check(self, code: int):
        if code:
            buf = ctypes.create_string_buffer(256)
            self.lib.swmm_getError(buf, 256)
            raise SwmmError(f"SWMM error {code}: {buf.value.decode(errors='replace').strip()}")

    def _names(self, obj: int) -> list[str]:
        out = []
        for i in range(self.lib.swmm_getCount(obj)):
            b = ctypes.create_string_buffer(128)
            self.lib.swmm_getName(obj, i, b, 128)
            out.append(b.value.decode())
        return out

    def run(self, inp: str, rpt: str, out: str, snapshot_every_days: float = 1 / 144,
            progress=None) -> SimResult:
        L, res = self.lib, SimResult()
        self._check(L.swmm_open(inp.encode(), rpt.encode(), out.encode()))
        try:
            self._check(L.swmm_start(1))
            res.node_names, res.link_names = self._names(OBJ_NODE), self._names(OBJ_LINK)
            nn, nl = len(res.node_names), len(res.link_names)
            bar = _barrels(inp)     # SWMM memberi Qfull per barrel, sedangkan debit hasil = total semua barrel
            res.link_fullflow = [L.swmm_getValue(LINK_FULLFLOW, i) * bar.get(res.link_names[i], 1) for i in range(nl)]
            res.node_overflow_max = [0.0] * nn
            res.link_flow_max, res.link_vel_max = [0.0] * nl, [0.0] * nl
            res.node_depth_max, res.node_head_max = [0.0] * nn, [-1e18] * nn
            t, last = ctypes.c_double(0), -1.0
            while True:
                self._check(L.swmm_step(ctypes.byref(t)))
                if t.value == 0:
                    break
                for i in range(nn):
                    res.node_overflow_max[i] = max(res.node_overflow_max[i],
                                                   L.swmm_getValue(NODE_OVERFLOW, i))
                    d = L.swmm_getValue(NODE_DEPTH, i)
                    if d > res.node_depth_max[i]:
                        res.node_depth_max[i] = d
                    h = L.swmm_getValue(NODE_HEAD, i)
                    if h > res.node_head_max[i]:
                        res.node_head_max[i] = h
                for i in range(nl):
                    q = abs(L.swmm_getValue(LINK_FLOW, i))
                    if q > res.link_flow_max[i]:
                        res.link_flow_max[i] = q
                    v = abs(L.swmm_getValue(LINK_VELOCITY, i))
                    if v > res.link_vel_max[i]:
                        res.link_vel_max[i] = v
                if last < 0 or t.value - last >= snapshot_every_days:
                    last = t.value
                    res.times.append(t.value)
                    res.node_depth.append([L.swmm_getValue(NODE_DEPTH, i) for i in range(nn)])
                    res.node_head.append([L.swmm_getValue(NODE_HEAD, i) for i in range(nn)])
                    res.link_flow.append([L.swmm_getValue(LINK_FLOW, i) for i in range(nl)])
                    res.link_velocity.append([L.swmm_getValue(LINK_VELOCITY, i) for i in range(nl)])
                    if progress:
                        progress(t.value)
            self._check(L.swmm_end())
            r, f, q = ctypes.c_float(), ctypes.c_float(), ctypes.c_float()
            L.swmm_getMassBalErr(ctypes.byref(r), ctypes.byref(f), ctypes.byref(q))
            res.continuity = (r.value, f.value, q.value)
            res.warnings = L.swmm_getWarnings()
            self._check(L.swmm_report())
        finally:
            L.swmm_close()
        return res
