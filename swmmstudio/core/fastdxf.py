"""Jalur cepat untuk DXF besar (opsional): modul Rust `swmm_rs` membaca DXF secara streaming dan membuang BLOCKS / OBJECTS yang tidak dipakai importer.
Tanpa modul itu (atau bila gagal) semua fungsi mengembalikan None dan pemanggil memakai ezdxf biasa."""
from __future__ import annotations
import os, tempfile
from collections import Counter, defaultdict

BIG = 20_000_000          # byte; di bawah ini ezdxf cukup cepat


def _rs():
    try:
        import swmm_rs
        return swmm_rs
    except Exception:
        return None


def available() -> bool: return _rs() is not None


def _big(path): return path.lower().endswith(".dxf") and os.path.getsize(path) > BIG


def scan_layers(path):
    """layer -> Counter(jenis) atau None bila jalur cepat tidak berlaku."""
    rs = _rs()
    if rs is None or not _big(path): return None
    try:
        out = defaultdict(Counter)
        for l, t, n in rs.scan_layers(path): out[l][t] += n
        return dict(out)
    except Exception:
        return None


def open_slim(path, layers):
    """ezdxf Drawing dari salinan DXF yang hanya berisi `layers`; None bila tidak berlaku."""
    rs = _rs()
    if rs is None or not _big(path) or not layers: return None
    import ezdxf
    fd, tmp = tempfile.mkstemp(suffix=".dxf"); os.close(fd)
    try:
        rs.slim_dxf(path, tmp, list(layers))
        return ezdxf.readfile(tmp)
    except Exception:
        return None
    finally:
        try: os.remove(tmp)
        except OSError: pass
