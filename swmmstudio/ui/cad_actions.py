"""Integrasi modul Drawing ke MainWindow: tab "Drawing", tab ribbon "Draw", jembatan ke model SWMM."""
from __future__ import annotations
import os
import tempfile
from PySide6.QtWidgets import QDialog, QMessageBox, QApplication
from PySide6.QtCore import Qt


class CadActions:
    def build_cad_tab(self):
        from .cad_panel import CadPanel
        self.cad = CadPanel(); self.tabs.addTab(self.cad, "Drawing")
        cv = self.cad.cv
        cv.model_provider = self._cad_model_geo; cv.to_model_hook = self._cad_to_model; cv.backdrop_hook = self._cad_as_backdrop

    def cad_cmd(self, name):
        """Tombol ribbon -> jalankan perintah (sama seperti mengetik di command line)."""
        self.tabs.setCurrentWidget(self.cad); cv = self.cad.cv
        if cv.eng.active(): cv.eng.cancel(silent=True)
        cv.setFocus(); cv.run_command(name)

    def _cad_model_geo(self):
        if not self.inp: return None
        nodes = self.inp.nodes(); cond = self.inp.conduits(); links = []
        for n, c in cond.items():
            a, b = nodes.get(c.from_node), nodes.get(c.to_node)
            if a and b: links.append((n, a.x, a.y, b.x, b.y))
        polys = {}
        for r in self.inp.rows("POLYGONS"): polys.setdefault(r[0], []).append((float(r[1]), float(r[2])))
        return dict(nodes=[(n.name, n.x, n.y, n.kind) for n in nodes.values()], links=links, catch=list(polys.items()))

    def _tmp_dxf(self):
        cd = self.cad.cv.cd; path = os.path.join(tempfile.gettempdir(), "swmmstudio_drawing.dxf"); cd.doc.saveas(path); return path

    def _cad_to_model(self):
        from .cad_dialog import ImportCadDialog
        path = self._tmp_dxf(); dlg = ImportCadDialog(self, have_model=self.inp is not None); dlg.browse(path)
        if dlg.exec() != QDialog.Accepted: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: res = self.do_import(dlg.path(), dlg.roles(), dlg.options(), dlg.replace())
        except Exception as e:
            QApplication.restoreOverrideCursor(); QMessageBox.critical(self, "CAD import failed", str(e)); return
        QApplication.restoreOverrideCursor(); QMessageBox.information(self, "CAD import finished", res.summary()); self.tabs.setCurrentWidget(self.net_panel)

    def _cad_as_backdrop(self):
        self.backdrop_load(self._tmp_dxf())
