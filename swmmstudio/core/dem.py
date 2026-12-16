"""Elevasi tanah dari DEM / titik survei: GeoTIFF (satu band, tidak terkompresi atau deflate), ASCII grid (.asc), titik XYZ (.csv/.txt) atau titik elevasi di DXF
(POINT 3D, polyline berelevasi, teks angka). Dipakai untuk mengisi road.ground (top saluran = tanah + lebihan) dan untuk terrain di tampilan 3D."""
from __future__ import annotations
import os, re, math
import numpy as np


class DemError(Exception): pass


class Terrain:
    """z(x, y) dari grid beraturan (bilinear) atau titik acak (linear Delaunay, di luar hull = titik terdekat)."""
    def __init__(self, source: str, grid=None, pts=None):
        self.source = source; self.grid = grid; self.pts = pts; self._lin = self._nn = None
        if pts is not None:
            if len(pts) < 3: raise DemError("need at least 3 elevation points")
            self.bbox = (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())
        else:
            x0, y0, dx, dy, Z = grid; h, w = Z.shape; self.bbox = (x0, y0 - dy * (h - 1), x0 + dx * (w - 1), y0)

    def z(self, x, y):
        x = np.atleast_1d(np.asarray(x, float)); y = np.atleast_1d(np.asarray(y, float))
        if self.grid is not None:
            x0, y0, dx, dy, Z = self.grid; h, w = Z.shape
            fx = np.clip((x - x0) / dx, 0, w - 1.000001); fy = np.clip((y0 - y) / dy, 0, h - 1.000001); ix, iy = fx.astype(int), fy.astype(int); tx, ty = fx - ix, fy - iy
            z00, z10, z01, z11 = Z[iy, ix], Z[iy, ix + 1], Z[iy + 1, ix], Z[iy + 1, ix + 1]
            out = (z00 * (1 - tx) + z10 * tx) * (1 - ty) + (z01 * (1 - tx) + z11 * tx) * ty
            return np.where(np.isnan(out), np.nan, out)
        from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
        if self._lin is None: self._lin = LinearNDInterpolator(self.pts[:, :2], self.pts[:, 2]); self._nn = NearestNDInterpolator(self.pts[:, :2], self.pts[:, 2])
        out = self._lin(x, y); bad = np.isnan(out)
        if bad.any(): out[bad] = self._nn(x[bad], y[bad])
        return out

    def mesh(self, extent=None, n=70):
        """(X, Y, Z) grid n x n di atas extent (xmin, ymin, xmax, ymax) atau seluruh terrain."""
        xa, ya, xb, yb = extent or self.bbox; X, Y = np.meshgrid(np.linspace(xa, xb, n), np.linspace(ya, yb, n)); return X, Y, self.z(X.ravel(), Y.ravel()).reshape(X.shape)


def _grid_tiff(path):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(path); tg = im.tag_v2
    if 33550 not in tg or 33922 not in tg: raise DemError("TIFF has no georeferencing tags (ModelPixelScale / ModelTiepoint): use an .asc grid or XYZ points")
    sx, sy = tg[33550][:2]; tp = tg[33922]; i, j, _, X, Y, _ = tp[:6]
    Z = np.array(im, dtype=float)
    if Z.ndim == 3: Z = Z[..., 0]
    nd = tg.get(42113)
    if nd is not None:
        try: Z[Z == float(str(nd).strip("\x00 "))] = np.nan
        except ValueError: pass
    Z[Z < -1e30] = np.nan
    return Terrain(path, grid=(X - i * sx, Y + j * sy, sx, sy, Z))


def _grid_asc(path):
    hdr = {}; rows = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            t = ln.split()
            if len(t) == 2 and re.match(r"[A-Za-z_]+$", t[0]): hdr[t[0].lower()] = float(t[1])
            elif t: rows.append(t)
    nc, nr = int(hdr["ncols"]), int(hdr["nrows"]); cs = hdr["cellsize"]; Z = np.array(rows, dtype=float).reshape(nr, nc)
    Z[Z == hdr.get("nodata_value", -9999)] = np.nan
    x0 = hdr.get("xllcorner", hdr.get("xllcenter", 0.0) - cs / 2) + cs / 2; yl = hdr.get("yllcorner", hdr.get("yllcenter", 0.0) - cs / 2)
    return Terrain(path, grid=(x0, yl + (nr - 0.5) * cs, cs, cs, Z))


def _points_xyz(path):
    pts = []
    for ln in open(path, encoding="utf-8-sig", errors="replace"):
        t = re.split(r"[,;\s]+", ln.strip())
        try: v = [float(a) for a in t[:3]]
        except ValueError: continue
        if len(v) == 3: pts.append(v)
    return Terrain(path, pts=np.array(pts, float))


def points_from_dxf(path, layers=None):
    """Titik (x, y, z) dari POINT, polyline berelevasi / 3D, dan teks angka di layer terpilih (layers=None = semua)."""
    from . import cad, fastdxf
    doc = (fastdxf.open_slim(path, layers) if layers else None) or cad.open_cad(path); pts = []
    for e in doc.modelspace():
        if layers and e.dxf.layer not in layers: continue
        t = e.dxftype()
        if t == "POINT":
            p = e.dxf.location
            if abs(p.z) > 1e-9: pts.append((p.x, p.y, p.z))
        elif t == "LWPOLYLINE":
            z = float(e.dxf.get("elevation", 0.0) or 0.0)
            if abs(z) > 1e-9: pts += [(a, b, z) for a, b, *_ in e.get_points("xy")]
        elif t == "POLYLINE":
            for v in e.vertices:
                p = v.dxf.location
                if abs(p.z) > 1e-9: pts.append((p.x, p.y, p.z))
        elif t in ("TEXT", "MTEXT"):
            s = e.dxf.text if t == "TEXT" else e.plain_text(); m = re.fullmatch(r"\s*[+-]?\d+(?:[.,]\d+)?\s*", s or "")
            if m: p = e.dxf.insert; pts.append((p.x, p.y, float(s.replace(",", "."))))
    return np.array(pts, float)


def load(path: str, layers=None) -> Terrain:
    e = os.path.splitext(path)[1].lower()
    if e in (".tif", ".tiff"): return _grid_tiff(path)
    if e == ".asc": return _grid_asc(path)
    if e in (".csv", ".txt", ".xyz"): return _points_xyz(path)
    if e == ".dxf":
        p = points_from_dxf(path, layers)
        if len(p) < 3: raise DemError("no 3D points / elevated polylines / numeric texts with elevation found in the DXF (choose the layers)")
        return Terrain(path, pts=p)
    raise DemError(f"unsupported terrain file: {e}")


def from_nodes(road, nodes):
    """Terrain dari elevasi tanah node yang sudah diisi (road.ground) atau, bila kosong, rim node."""
    pts = [(n.x, n.y, road.ground.get(k, n.invert + n.max_depth)) for k, n in nodes.items() if n.kind != "OUTFALL" or k in road.ground]
    return Terrain("nodes", pts=np.array(pts, float)) if len(pts) >= 3 else None


def apply_to_nodes(inp, road, terr: Terrain, only_missing=False, kinds=("JUNCTION", "STORAGE", "OUTFALL")) -> dict:
    nodes = inp.nodes(); names = [k for k, n in nodes.items() if n.kind in kinds and not (only_missing and k in road.ground)]
    if not names: return {}
    z = terr.z([nodes[k].x for k in names], [nodes[k].y for k in names]); out = {}
    for k, v in zip(names, z):
        if not math.isnan(v): road.ground[k] = round(float(v), 3); out[k] = round(float(v), 3)
    return out
