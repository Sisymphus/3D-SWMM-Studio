"""Bikin contoh DXF kawasan kecil untuk ngetes converter (unit meter, atau mm dengan --mm)."""
import sys, ezdxf
mm = "--mm" in sys.argv
k = 1000 if mm else 1
doc = ezdxf.new("R2018", setup=True)
doc.header["$INSUNITS"] = 4 if mm else 6
for n, c in (("DRAIN_PIPE", 5), ("DRAIN_NODE", 1), ("DRAIN_ELEV", 3), ("CATCHMENT", 2), ("ROAD_CL", 8), ("ROAD_EDGE", 8),
                 ("RESERVOIR", 4), ("RES_INLET", 5), ("RES_OUTLET", 5), ("RES_OVERFLOW", 6)):
    doc.layers.add(n, color=c)
msp = doc.modelspace()
P = lambda x, y, z=None: (x * k, y * k) if z is None else (x * k, y * k, z * k)
# saluran utama (vertex di x=100) + cabang yg masuk di vertex + cabang T di tengah segmen (x=150, tanpa vertex)
msp.add_lwpolyline([P(0, 0), P(100, 0), P(200, 0)], dxfattribs={"layer": "DRAIN_PIPE"})
msp.add_lwpolyline([P(100, 60), P(100, 0.2)], dxfattribs={"layer": "DRAIN_PIPE"})
msp.add_line(P(150, -50), P(150, -0.1), dxfattribs={"layer": "DRAIN_PIPE"})
# node: circle + blok INSERT
for x, y in ((0, 0), (100, 0), (100, 60), (150, -50)):
    msp.add_circle(P(x, y), 1.0 * k, dxfattribs={"layer": "DRAIN_NODE"})
blk = doc.blocks.new("MH"); blk.add_circle((0, 0), 1.0 * k)
msp.add_blockref("MH", P(200, 0), dxfattribs={"layer": "DRAIN_NODE"})
# elevasi dasar (m) -- hanya sebagian node
for x, y, v in ((0, 0, 10.0), (100, 0, 9.5), (200, 0, 9.0), (150, -50, 9.9)):
    msp.add_text(f"{v:.2f}", dxfattribs={"layer": "DRAIN_ELEV", "height": 1.5 * k, "insert": P(x + 1.5, y + 1.5)})
# catchment
for x0 in (0, 100):
    msp.add_lwpolyline([P(x0, 5), P(x0 + 100, 5), P(x0 + 100, 60), P(x0, 60)], close=True, dxfattribs={"layer": "CATCHMENT"})
# as jalan 3D (y=-5) + tepi (harus diabaikan)
msp.add_polyline3d([P(0, -5, 10.9), P(100, -5, 10.3), P(200, -5, 9.7)], dxfattribs={"layer": "ROAD_CL"})
msp.add_line(P(0, -8.5), P(200, -8.5), dxfattribs={"layer": "ROAD_EDGE"})
# reservoir 40x30 m di ujung hilir + inlet / outlet / pelimpah (ujung dalam poligon akan di-snap ke pusat reservoir)
msp.add_lwpolyline([P(205, -15), P(245, -15), P(245, 15), P(205, 15)], close=True, dxfattribs={"layer": "RESERVOIR"})
msp.add_lwpolyline([P(200, 0), P(215, 0)], dxfattribs={"layer": "RES_INLET"})
msp.add_lwpolyline([P(235, -10), P(275, -10)], dxfattribs={"layer": "RES_OUTLET"})
msp.add_lwpolyline([P(235, 10), P(275, 10)], dxfattribs={"layer": "RES_OVERFLOW"})
msp.add_text("8.50", dxfattribs={"layer": "DRAIN_ELEV", "height": 1.5 * k, "insert": P(210, 8)})
doc.saveas("contoh_kawasan_mm.dxf" if mm else "contoh_kawasan.dxf")
