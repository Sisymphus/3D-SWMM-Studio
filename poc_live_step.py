"""PoC: jalanin SWMM step-by-step via libswmm5 dan ambil state tiap step (basis animasi aktual)."""
import ctypes, sys, os
lib = ctypes.CDLL(sys.argv[1] if len(sys.argv) > 1 else "./libswmm5.so")
lib.swmm_getValue.restype = ctypes.c_double
lib.swmm_getValue.argtypes = [ctypes.c_int, ctypes.c_int]
lib.swmm_getCount.argtypes = [ctypes.c_int]
NODE, LINK = 2, 3
NODE_DEPTH, NODE_OVERFLOW, LINK_FLOW, LINK_DEPTH, LINK_VELOCITY = 303, 308, 410, 411, 412

assert lib.swmm_open(b"test.inp", b"test.rpt", b"test.out") == 0
assert lib.swmm_start(1) == 0
t = ctypes.c_double(0); frames = []
while True:
    assert lib.swmm_step(ctypes.byref(t)) == 0
    if t.value == 0: break
    if len(frames) == 0 or t.value - frames[-1][0] >= 1/24/6:   # snapshot tiap ~10 menit
        frames.append((t.value,
            [lib.swmm_getValue(LINK_FLOW, i) for i in range(lib.swmm_getCount(LINK))],
            [lib.swmm_getValue(NODE_DEPTH, i) for i in range(lib.swmm_getCount(NODE))]))
lib.swmm_end(); lib.swmm_report(); lib.swmm_close()
print(f"{len(frames)} frame; puncak Q C1 = {max(f[1][0] for f in frames):.3f} m3/s; "
      f"max depth J1 = {max(f[2][0] for f in frames):.3f} m")
