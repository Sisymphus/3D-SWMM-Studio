"""Aksi BIM (tab BIM di ribbon): export IFC4 / JSON / CSV, baca parameter IFC balik, footprint IFC sebagai backdrop."""
from __future__ import annotations
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox, QApplication
from ..core import bim_ifc, edit
from ..core.solids import SolidError
from .plots import make_text


class BimActions:
    def _bim_ok(self):
        if self.inp is None or not self.nodes:
            QMessageBox.information(self, "BIM", "Open or create a model first."); return False
        return True

    def _bim_call(self, fn, *a, **k):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: return fn(*a, **k)
        except (bim_ifc.BimError, SolidError) as e: QMessageBox.warning(self, "BIM", str(e))
        except Exception as e: QMessageBox.critical(self, "BIM error", f"{type(e).__name__}: {e}")
        finally: QApplication.restoreOverrideCursor()
        return None

    def _bim_default(self, ext):
        return (os.path.splitext(self.inp_path)[0] if self.inp_path else "drainage") + ext

    def bim_export_ifc(self):
        if not self._bim_ok(): return
        p = QFileDialog.getSaveFileName(self, "Export IFC4", self._bim_default(".ifc"), "IFC (*.ifc)")[0]
        if not p: return
        r = self._bim_call(bim_ifc.export_ifc, self.inp, p, self.site, self.result, os.path.splitext(os.path.basename(p))[0], road=self.road)
        if r:
            ox, oy = r["origin_shift"]
            QMessageBox.information(self, "IFC exported", f"{r['nodes']} nodes, {r['channels']} channels, {r['catchments']} catchments → {os.path.basename(p)}\n\n"
                f"Coordinates were shifted by ({ox:g}, {oy:g}) m toward the origin and recorded in IfcMapConversion (Revit handles large coordinates badly).\n\n"
                "In Revit: Insert → Link IFC (or File → Open → IFC). Each element carries a 'SWMMStudio_*' property set (elevations, sizes, results).\n"
                "Edit those values in the BIM tool, export IFC again, then use BIM → Read IFC parameters here.")
            self.statusBar().showMessage(f"IFC exported: {p}")

    def bim_export_step(self):
        """STEP berwarna (OpenCASCADE): solid precast U80-U300 (unit paralel, tinggi dinding sampai top), bak, outfall, reservoir. Warna = hasil run terakhir."""
        if not self._bim_ok(): return
        from ..core import solids
        p = QFileDialog.getSaveFileName(self, "Export STEP solids", self._bim_default(".step"), "STEP (*.step *.stp)")[0]
        if not p: return
        r = self._bim_call(solids.export_step, self.inp, p, self.road, self.result)
        if r:
            k = r["by_kind"]; QMessageBox.information(self, "STEP exported", f"{r['solids']} solids ({k.get('channel', 0)} channel segments, {k.get('chamber', 0)} chambers, {k.get('outfall', 0)} outfalls, {k.get('reservoir', 0)} reservoirs) -> {os.path.basename(p)}\n\n"
                f"Coordinates shifted by {r['origin_shift']} m. Colours: grey = no run yet; after a run green < 0.8, orange 0.8-1.0 (near capacity), red = over capacity / flooded. Opens in FreeCAD, Fusion, SolidWorks, Rhino.")
            self.statusBar().showMessage(f"STEP exported: {p}")

    def takeoff_csv(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from PySide6.QtWidgets import QFileDialog
        from ..core import section as SC
        p, _ = QFileDialog.getSaveFileName(self, "Concrete take-off", "takeoff_channels.csv", "CSV (*.csv)")
        if not p: return
        rows = SC.table(self.inp, self.road); SC.to_csv(rows, p, SC.chamber_quantities(self.inp, self.road)); T = SC.totals(rows)
        self.statusBar().showMessage(f"Take-off saved: concrete {T['concrete_m3']:.0f} m³ (cast in place {T['concrete_cast_m3']:.0f}), {T['joints']:.0f} joints, rebar {(T['rebar_precast_kg'] + T['rebar_site_kg']) / 1000:.0f} t - {p}")

    def profile_sheet(self):
        """Profil memanjang dari satu node ke hilir sampai outfall: PDF + DXF + CSV."""
        if not self._bim_ok(): return
        from PySide6.QtWidgets import QInputDialog
        from ..core import profile_sheet as PS
        k, sel = self._selected()
        names = sorted(n for n, v in self.nodes.items() if v.kind == "JUNCTION")
        start, ok = QInputDialog.getItem(self, "Profile sheet", "Start node (the profile runs downstream to the outfall):", names, names.index(sel) if k == "node" and sel in names else 0, True)
        if not ok or start not in self.nodes: return
        p = QFileDialog.getSaveFileName(self, "Save profile (PDF; DXF and CSV are written next to it)", self._bim_default(f"_profile_{start}.pdf"), "PDF (*.pdf)")[0]
        if not p: return
        r = self._bim_call(PS.export, self.inp, self.road, start, p, self.result)
        if r:
            QMessageBox.information(self, "Profile sheet", f"{r['links']} channels, {r['length']} m, ends at {r['end']}.\nFiles: " + ", ".join(os.path.basename(f) for f in r["files"]))
            self.statusBar().showMessage("Profile sheet saved: " + p)

    def bim_export_json(self):
        if not self._bim_ok(): return
        p = QFileDialog.getSaveFileName(self, "Export JSON for Dynamo / scripts", self._bim_default(".json"), "JSON (*.json)")[0]
        if p:
            r = self._bim_call(bim_ifc.export_json, self.inp, p, self.result, self.site)
            if r: self.statusBar().showMessage(f"JSON: {r['nodes']} nodes, {r['channels']} channels → {p}")

    def bim_export_csv(self):
        if not self._bim_ok(): return
        d = QFileDialog.getExistingDirectory(self, "Folder for schedule CSV files")
        if d:
            r = self._bim_call(bim_ifc.export_schedules_csv, self.inp, d, self.result)
            if r: self.statusBar().showMessage("Schedules saved: " + ", ".join(os.path.basename(x) for x in r))

    def bim_update_from_ifc(self):
        if not self._bim_ok(): return
        p = QFileDialog.getOpenFileName(self, "IFC exported by SWMM Studio (edited in BIM)", "", "IFC (*.ifc)")[0]
        if not p: return
        params = self._bim_call(bim_ifc.read_ifc_params, p)
        if params is None: return
        if not params: QMessageBox.information(self, "BIM", "No SWMMStudio_* property sets found in this IFC."); return
        log = []
        r = self._edit(lambda: log.extend(bim_ifc.apply_ifc_params(self.inp, params)))
        txt = f"{len(params)} elements with SWMMStudio data read from {os.path.basename(p)}\n\n" + ("\n".join(log) if log else "No differences: the model already matches the IFC.")
        self._show_window("IFC → model update", make_text(txt)); self.statusBar().showMessage(f"IFC update: {len(log)} changes (Ctrl+Z to undo)")

    def bim_link_footprints(self):
        p = QFileDialog.getOpenFileName(self, "IFC model to use as backdrop", "", "IFC (*.ifc)")[0]
        if not p: return
        fp = self._bim_call(bim_ifc.ifc_footprints, p)
        if fp is None: return
        self.net_view.backdrop = list(self.net_view.backdrop) + fp; self.net_view._rebuild_snap(); self._full_extent()
        self.statusBar().showMessage(f"IFC linked: {len(fp)} element outlines as backdrop (snap works on them). Check that the IFC uses the same coordinates as the model.")
