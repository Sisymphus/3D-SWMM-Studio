"""Package project: satu zip berisi model + data jalan + backdrop (+ hasil), supaya mudah dikirim / dipindah.
Backdrop disalin ke folder backdrops/ di dalam paket dan path-nya ditulis relatif, jadi paket jalan di komputer lain."""
from __future__ import annotations
import json, os, shutil, zipfile

SIDE = (".road.json", ".site.json")
RESULT = (".out", ".rpt")
WORLD = (".jgw", ".pgw", ".tfw", ".wld", ".jpgw", ".pngw", ".tifw")


class PackageError(Exception): pass


def pack(inp_path: str, out_zip: str, results: bool = False, backdrops: bool = True) -> list[str]:
    """Mengembalikan daftar nama berkas di dalam paket."""
    if not inp_path or not os.path.exists(inp_path): raise PackageError("Save the model first")
    base = os.path.splitext(inp_path)[0]; stem = os.path.basename(base); names = []
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        def add(src, arc): z.write(src, arc); names.append(arc)
        add(inp_path, stem + ".inp")
        for e in SIDE + (RESULT if results else ()):
            if os.path.exists(base + e): add(base + e, stem + e)
        bp = base + ".backdrops.json"
        if backdrops and os.path.exists(bp):
            d = json.load(open(bp, encoding="utf-8")); where = os.path.dirname(os.path.abspath(bp)); used = set()
            for b in d.get("backdrops", []):
                cands = [b.get("abspath", ""), os.path.join(where, b.get("path", ""))]
                src = next((c for c in cands if c and os.path.isfile(c)), None)
                if src is None: b["missing"] = True; continue
                nm = os.path.basename(src); i = 1
                while nm in used: nm = f"{i}_{os.path.basename(src)}"; i += 1
                used.add(nm); add(src, "backdrops/" + nm); sb = os.path.splitext(src)[0]
                for w in WORLD:
                    if os.path.exists(sb + w): add(sb + w, "backdrops/" + os.path.splitext(nm)[0] + w)
                b["path"] = "backdrops/" + nm; b.pop("abspath", None)
            z.writestr(stem + ".backdrops.json", json.dumps(d, indent=1)); names.append(stem + ".backdrops.json")
    return names


def unpack(zip_path: str, dest: str) -> str:
    """Ekstrak ke dest dan kembalikan path .inp. Menolak path berbahaya di dalam zip."""
    os.makedirs(dest, exist_ok=True); root = os.path.realpath(dest)
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if not os.path.realpath(os.path.join(root, n)).startswith(root + os.sep): raise PackageError(f"Unsafe path in package: {n}")
        z.extractall(dest); inps = [n for n in z.namelist() if n.lower().endswith(".inp") and "/" not in n]
    if not inps: raise PackageError("No .inp in the package")
    return os.path.join(dest, inps[0])
