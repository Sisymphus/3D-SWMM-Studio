"""Aksi BIM (tab BIM di ribbon): export IFC4 / JSON / CSV, baca parameter IFC balik, footprint IFC sebagai backdrop."""
from __future__ import annotations
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox, QApplication
from ..core import bim_ifc, edit
from .plots import make_text


class BimActions:
    def _bim_ok(self):
        if self.inp is None or not self.nodes:
            QMessageBox.information(self, "BIM", "Open or create a model first."); return False
        return True

    def _bim_call(self, fn, *a, **k):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: return fn(*a, **k)
        except bim_ifc.BimError as e: QMessageBox.warning(self, "BIM", str(e))
        except Exception as e: QMessageBox.critical(self, "BIM error", f"{type(e).__name__}: {e}")
        finally: QApplication.restoreOverrideCursor()
        return None

    def _bim_default(self, ext):
        return (os.path.splitext(self.inp_path)[0] if self.inp_path else "drainage") + ext

    def bim_export_ifc(self):
        if not self._bim_ok(): return
        p = QFileDialog.getSaveFileName(self, "Export IFC4", self._bim_default(".ifc"), "IFC (*.ifc)")[0]
        if not p: return
        r = self._bim_call(bim_ifc.export_ifc, self.inp, p, self.site, self.result, os.path.splitext(os.path.basename(p))[0])
        if r:
            ox, oy = r["origin_shift"]
            QMessageBox.information(self, "IFC exported", f"{r['nodes']} nodes, {r['channels']} channels, {r['catchments']} catchments → {os.path.basename(p)}\n\n"
                f"Coordinates were shifted by ({ox:g}, {oy:g}) m toward the origin and recorded in IfcMapConversion (Revit handles large coordinates badly).\n\n"
                "In Revit: Insert → Link IFC (or File → Open → IFC). Each element carries a 'SWMMStudio_*' property set (elevations, sizes, results).\n"
                "Edit those values in the BIM tool, export IFC again, then use BIM → Read IFC parameters here.")
            self.statusBar().showMessage(f"IFC exported: {p}")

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
