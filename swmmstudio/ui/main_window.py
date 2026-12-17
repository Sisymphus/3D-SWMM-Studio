from __future__ import annotations
import os, tempfile
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QMainWindow, QTabWidget, QTableWidget, QTableWidgetItem, QPlainTextEdit,
                               QFileDialog, QMessageBox, QDialog, QWidget, QVBoxLayout, QHBoxLayout, QComboBox,
                               QLabel, QSlider, QApplication, QSplitter, QHeaderView, QDialog)
from ..core.inp import InpModel
from ..core.runner import Swmm, SwmmError, SimResult
from ..core.rpt import read_rpt, errors_and_warnings
from ..core.road import RoadProject, evaluate_section, longitudinal_profile
from ..core.cad import read_cad, to_inp, to_road_project, CadError, save_site, load_site
from ..core.dxf_export import export_dxf
from ..core import model_audit, cad_check, plan_inf
from .views import SectionView, ProfileView, NetworkView, NetworkPanel
from .cad_dialog import ImportCadDialog, ExportDxfDialog
from .edit_dialogs import NodeDialog, LinkDialog, CatchmentDialog, RainDialog, DefaultsDialog
from ..core import edit
from .swmm_menus import SwmmMenus
from .revit_ui import RevitUI
from .backdrops import BackdropActions
from .anim import AnimActions
from .bim_actions import BimActions


STAT_EN = {"saluran": "channels", "pelimpah": "spillways", "orifice": "orifices", "node": "nodes", "reservoir": "reservoirs", "catchment": "catchments", "jalan": "roads", "potongan": "sections"}
LEVEL_EN = {"tinggi": "High", "sedang": "Medium", "rendah": "Low"}


def _table(headers):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QTableWidget.NoEditTriggers); t.setAlternatingRowColors(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); return t


def _fill(t: QTableWidget, rows):
    t.setRowCount(len(rows))
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            it = QTableWidgetItem(f"{v:.3f}" if isinstance(v, float) else str(v))
            if j: it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(i, j, it)


from .cad_actions import CadActions


class MainWindow(QMainWindow, AnimActions, BackdropActions, CadActions, SwmmMenus, RevitUI, BimActions):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SWMM Studio")
        self.inp: InpModel | None = None; self.inp_path = ""
        self.nodes = {}; self.conduits = {}
        self.road = RoadProject(); self.result: SimResult | None = None; self.site: dict = {}
        self.swmm = None
        self.undo_stack, self.redo_stack, self.dirty = [], [], False
        self.defaults = dict(shape="RECT_OPEN", depth=0.8, width=0.8, n=0.015, jdepth=1.0, slope=0.003, sdepth=2.0, sarea=500.0)
        self.pending_node = None

        self.tabs = QTabWidget(); self.setCentralWidget(self.tabs)
        self.t_nodes = _table(["Node", "Type", "Invert / bed (m)", "Max depth (m)", "Top / TWL (m)", "X", "Y"])
        self.t_links = _table(["Conduit", "From", "To", "Length (m)", "n", "Shape", "Height (m)", "Width (m)", "Slope (%)"])
        self.t_res_n = _table(["Node", "Max depth (m)", "Max HGL (m)", "Max overflow"])
        self.t_res_l = _table(["Link", "Q max", "Q full", "Q/Qfull", "Max V (m/s)"])
        res = QSplitter(Qt.Vertical); res.addWidget(self.t_res_n); res.addWidget(self.t_res_l)
        self.rpt_text = QPlainTextEdit(); self.rpt_text.setReadOnly(True)
        self.rpt_text.setStyleSheet("font-family: monospace;")
        self.net_view = NetworkView(); self.net_panel = NetworkPanel(self.net_view)
        self.lbl_xy = QLabel("X=—  Y=—"); self.statusBar().addPermanentWidget(self.lbl_xy)
        self.net_view.tool_click.connect(self._tool_click); self.net_view.tool_finish.connect(self._tool_finish)
        self.net_view.tool_cancel.connect(self._tool_cancel); self.net_view.item_open.connect(self._open_item)
        self.net_view.delete_key.connect(self.delete_selected)
        from .view3d import View3D
        self.view3d = View3D(self)
        self.net_view.set_model(InpModel(), None, None)  # blank canvas
        self.net_view.cursor_moved.connect(lambda x, y, s: self.lbl_xy.setText(f"X={x:.3f}  Y={y:.3f}" + (f"  [{s}]" if s else "")))
        for w, n in ((self.net_panel, "2D Network"), (self.t_nodes, "Node"), (self.t_links, "Link"), (res, "Results"), (self.rpt_text, "Report (.rpt)")):
            self.tabs.addTab(w, n)
        self._build_road_tab(); self._build_audit_tab(); self.tabs.addTab(self.view3d, "3D View"); self.build_cad_tab()
        self.t_nodes.cellDoubleClicked.connect(lambda r, c: self._open_item("node", self.t_nodes.item(r, 0).text()))
        self.t_links.cellDoubleClicked.connect(lambda r, c: self._open_item("link", self.t_links.item(r, 0).text()))
        self.statusBar().showMessage("New model (Ctrl+N), open an .inp (Ctrl+O), or import CAD (Ctrl+I). Use the Edit toolbar on the 2D Network tab to draw.")
        self.build_swmm_menus(); self.build_revit_ui()

    # ------------------------------------------------------------------ cek model
    def _build_audit_tab(self):
        w = QWidget(); lay = QVBoxLayout(w); bar = QHBoxLayout()
        from PySide6.QtWidgets import QPushButton, QCheckBox
        b1 = QPushButton("Check model (Ctrl+K)"); b2 = QPushButton("Check CAD input (DXF)…"); b3 = QPushButton("Export list (.csv)…")
        self.chk_res = QCheckBox("include simulation results"); self.chk_res.setChecked(True)
        b1.clicked.connect(self.run_audit); b2.clicked.connect(self.run_cad_check); b3.clicked.connect(self.export_audit)
        for x in (b1, b2, b3, self.chk_res): bar.addWidget(x)
        bar.addStretch(); lay.addLayout(bar)
        self.t_audit = _table(["Severity", "Code", "Object", "X", "Y", "Detail", "Suggestion"]); self.t_audit.cellDoubleClicked.connect(self._audit_focus)
        lay.addWidget(self.t_audit); self.audit_rows = []; self.tabs.addTab(w, "Model check")
        a = QAction("Check model", self); a.setShortcut("Ctrl+K"); a.triggered.connect(self.run_audit); self.addAction(a)

    def _show_audit(self, items, label):
        self.audit_rows = items
        _fill(self.t_audit, [(LEVEL_EN.get(r["tingkat"], r["tingkat"]), r["kode"], r["objek"], r["x"], r["y"], r["detail"], r["saran"]) for r in items])
        from collections import Counter
        c = Counter(r["tingkat"] for r in items)
        self.statusBar().showMessage(f"{label}: {len(items)} findings (high {c['tinggi']}, medium {c['sedang']}, low {c['rendah']})")
        self.tabs.setCurrentWidget(self.t_audit.parentWidget())

    def run_audit(self):
        if not self.inp: QMessageBox.information(self, "SWMM Studio", "Open an .inp file first."); return
        res = self.result if self.chk_res.isChecked() else None
        self._show_audit(model_audit.audit(self.inp, res), "Model check")

    def run_cad_check(self):
        if not self.inp: QMessageBox.information(self, "SWMM Studio", "Open an .inp file first."); return
        p = QFileDialog.getOpenFileName(self, "Channel layout CAD file", "", "DXF (*.dxf)")[0]
        if not p: return
        from PySide6.QtWidgets import QInputDialog
        layer, ok = QInputDialog.getText(self, "Channel layer", "Name of the channel line layer:", text="SALURAN U 80")
        if not ok: return
        from ..core.masterplan import model_bbox
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            lines = plan_inf.read_inf_lines(p, model_bbox(self.inp, 300), None, layer)
            iss = cad_check.check_layout(lines, {k: (v.x, v.y) for k, v in self.nodes.items()})
        finally: QApplication.restoreOverrideCursor()
        self._show_audit([dict(tingkat=r["tingkat"], kode=r["jenis"], objek=f"#{r['id']}", x=r["x"], y=r["y"], detail=r["detail"], saran=r["perbaikan"]) for r in iss], "CAD input check")

    def _audit_focus(self, row, _col):
        r = self.audit_rows[row]
        if r["objek"] in self.conduits: self.net_view.set_selected(r["objek"])
        self.tabs.setCurrentWidget(self.net_panel)
        if r.get("x") is not None: self.net_view.goto(r["x"], r["y"])

    def export_audit(self):
        if not self.audit_rows: return
        p = QFileDialog.getSaveFileName(self, "Save findings list", "", "CSV (*.csv)")[0]
        if not p: return
        import csv
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["severity", "code", "object", "x", "y", "detail", "suggestion"])
            for r in self.audit_rows: w.writerow([r["tingkat"], r["kode"], r["objek"], r["x"], r["y"], r["detail"], r["saran"]])

    # ------------------------------------------------------------------ road tab
    def _build_road_tab(self):
        w = QWidget(); lay = QVBoxLayout(w)
        top = QHBoxLayout(); self.cb_link = QComboBox(); self.cb_link.currentTextChanged.connect(self._refresh_road)
        self.cb_link.currentTextChanged.connect(lambda t: self.net_view.set_selected(t))
        self.sl = QSlider(Qt.Horizontal); self.sl.setRange(0, 100); self.sl.valueChanged.connect(self._refresh_road)
        self.lb_pos = QLabel("position 0%")
        top.addWidget(QLabel("Channel:")); top.addWidget(self.cb_link, 1)
        top.addWidget(QLabel("Position upstream→downstream:")); top.addWidget(self.sl, 2); top.addWidget(self.lb_pos)
        self.sec_view, self.prof_view = SectionView(), ProfileView()
        lay.addLayout(top); lay.addWidget(self.sec_view, 3); lay.addWidget(self.prof_view, 2)
        self.tabs.addTab(w, "Road && Section")

    def _refresh_road(self, *_):
        link = self.cb_link.currentText(); self.lb_pos.setText(f"position {self.sl.value()}%")
        if not link or link not in self.road.placements or link not in self.conduits:
            self.sec_view.set_section(None); self.prof_view.set_profile([]); return
        mh = {n: self.result.max_head(n) for n in self.result.node_names} if self.result else None
        try:
            self.sec_view.set_section(evaluate_section(self.road, link, self.conduits, self.nodes, self.sl.value() / 100, mh))
            self.prof_view.set_profile(longitudinal_profile(self.road, link, self.conduits, self.nodes, 21, mh))
        except KeyError as e:
            self.statusBar().showMessage(f"Incomplete road data: {e}")

    # ------------------------------------------------------------------ file ops
    def open_inp(self, path: str | None = None):
        path = path or QFileDialog.getOpenFileName(self, "Open .inp", "", "SWMM input (*.inp)")[0]
        if not path: return
        self._adopt(InpModel.load(path), path); self._add_recent(path)
        side = path.rsplit(".", 1)[0] + ".road.json"
        if os.path.exists(side): self.open_road(side)
        self.net_view.set_model(self.inp, self.road, self.site)

    def _adopt(self, inp: InpModel, path: str):
        """Make `inp` the active model: fill tables and channel list, reset results and road data."""
        self.inp, self.inp_path = inp, path
        self.undo_stack, self.redo_stack, self.dirty, self.pending_node = [], [], False, None
        self.nodes, self.conduits = inp.nodes(), inp.conduits()
        self.road, self.result, self.terrain = RoadProject(), None, None
        self.site = load_site(path.rsplit(".", 1)[0] + ".site.json")
        _fill(self.t_nodes, [(n.name, n.kind, n.invert, n.max_depth, n.invert + n.max_depth, n.x, n.y) for n in self.nodes.values()])
        rows = []
        for c in self.conduits.values():
            up, dn = self.nodes.get(c.from_node), self.nodes.get(c.to_node)
            sl = ((up.invert + c.in_offset) - (dn.invert + c.out_offset)) / c.length * 100 if up and dn and c.length else 0.0
            rows.append((c.name, c.from_node, c.to_node, c.length, c.roughness, c.shape, c.depth, c.width, sl))
        _fill(self.t_links, rows)
        self.cb_link.clear(); self.cb_link.addItems(list(self.conduits))
        self._title(); self._refresh_status_buttons()
        self.statusBar().showMessage(f"{len(self.nodes)} nodes, {len(self.conduits)} conduits loaded")
        self.net_view.set_model(inp, self.road, self.site)
        self.bd_restore()

    # ------------------------------------------------------------------ CAD
    def do_import(self, path, roles, opts, replace=False):
        """Read CAD -> SWMM model + road data; save next to the CAD file (or over the active .inp when replacing)."""
        res = read_cad(path, roles, opts)
        base = self.inp if (replace and self.inp) else None
        pre = self._snap() if base is not None else None
        inp = to_inp(res, base, title="Imported from " + os.path.basename(path))
        out = self.inp_path if (base is not None and self.inp_path) else path.rsplit(".", 1)[0] + ".inp"
        inp.save(out)
        site_path = out.rsplit(".", 1)[0] + ".site.json"
        if res.reservoirs:
            save_site(site_path, res)
        elif os.path.exists(site_path):
            os.remove(site_path)
        road = to_road_project(res)
        if road.roads:
            road.save(out.rsplit(".", 1)[0] + ".road.json")
        self._adopt(inp, out)
        self.road = road
        if pre is not None:   # impor yang menimpa model aktif bisa di-undo
            self.undo_stack.append(("CAD import (replace)", pre))
        self.net_view.set_model(inp, road, self.site)
        self._refresh_road()
        self.tabs.setCurrentIndex(0)
        self.statusBar().showMessage("CAD import: " + res.summary() + f" → saved: {os.path.basename(out)}")
        return res

    def reload_inp(self):
        """Re-read the .inp from disk (e.g. after Claude/MCP changed the design in the same file)."""
        if not self.inp_path or not os.path.exists(self.inp_path):
            QMessageBox.information(self, "Reload", "No .inp file is open."); return
        cur = self.cb_link.currentText()
        self.open_inp(self.inp_path)
        if cur in self.conduits: self.cb_link.setCurrentText(cur)
        self.statusBar().showMessage("Reloaded: " + os.path.basename(self.inp_path) + " — run the simulation (F5) again")

    def export_dxf_action(self):
        if not self.inp:
            QMessageBox.information(self, "Export DXF", "Open an .inp or import CAD first."); return
        dlg = ExportDxfDialog(self)
        if dlg.exec() != QDialog.Accepted: return
        default = (self.inp_path.rsplit(".", 1)[0] if self.inp_path else "channels") + "_scaled.dxf"
        path = QFileDialog.getSaveFileName(self, "Save DXF", default, "DXF (*.dxf)")[0]
        if not path: return
        try:
            st = export_dxf(self.inp, path, self.site, self.road, dlg.options())
        except Exception as e:
            QMessageBox.critical(self, "DXF export failed", str(e)); return
        self.statusBar().showMessage("Scaled DXF: " + ", ".join(f"{v} {STAT_EN.get(k, k)}" for k, v in st.items()) + f" → {os.path.basename(path)}")

    def import_cad(self):
        dlg = ImportCadDialog(self, have_model=self.inp is not None)
        if dlg.exec() != QDialog.Accepted: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = self.do_import(dlg.path(), dlg.roles(), dlg.options(), dlg.replace())
        except (CadError, Exception) as e:
            QApplication.restoreOverrideCursor(); QMessageBox.critical(self, "CAD import failed", str(e)); return
        QApplication.restoreOverrideCursor()
        box = QMessageBox(self); box.setWindowTitle("CAD import finished"); box.setIcon(QMessageBox.Information)
        box.setText(res.summary() + "\n\nReview the notes below ('Show Details') before using this for design.")
        box.setDetailedText("\n".join("• " + w for w in res.warnings) or "(no notes)")
        box.exec()

    def save_inp(self):
        if not self.inp: return
        p = QFileDialog.getSaveFileName(self, "Save .inp", self.inp_path, "SWMM input (*.inp)")[0]
        if p: self.inp.save(p); self.inp_path = p; self.dirty = False; self._title(); self._add_recent(p)

    def open_road(self, path: str | None = None):
        path = path if isinstance(path, str) else QFileDialog.getOpenFileName(self, "Open road data", "", "Road JSON (*.json)")[0]
        if not path: return
        self.road = RoadProject.load(path); self._refresh_road(); self._load_terrain()
        self.statusBar().showMessage(f"{len(self.road.roads)} roads, {len(self.road.placements)} channel placements loaded")

    def save_road(self):
        p = QFileDialog.getSaveFileName(self, "Save road data", "", "Road JSON (*.json)")[0]
        if p: self.road.save(p)


    # ------------------------------------------------------------------ manual editing
    def new_model(self):
        if self.dirty and QMessageBox.question(self, "New model", "Discard unsaved changes to the current model?") != QMessageBox.Yes: return
        self._adopt(edit.new_model(), ""); self.dirty = False; self._title()
        self.tabs.setCurrentWidget(self.net_panel)
        self.statusBar().showMessage("New empty model. Pick a tool in the Edit toolbar (+ Junction, + Outfall, + Channel …). Set rainfall in Edit → Design rainfall.")

    def _title(self):
        self.setWindowTitle("SWMM Studio — " + (os.path.basename(self.inp_path) if self.inp_path else "untitled") + (" *" if self.dirty else "")); self.refresh_ui()

    def _ensure_model(self):
        if self.inp is None:
            self._adopt(edit.new_model(), ""); self.dirty = False
        return True

    def closeEvent(self, e):
        try: self.save_geometry()
        except Exception: pass
        super().closeEvent(e)

    def _edit(self, fn, msg=""):
        """Jalankan perubahan model dengan snapshot undo; rollback bila gagal."""
        self._ensure_model()
        snap = self._snap()
        try:
            out = fn()
        except (edit.EditError, ValueError, KeyError) as e:
            self._unsnap(snap); self.statusBar().showMessage(f"Edit failed: {e}"); return None
        self.undo_stack.append((msg or "edit", snap)); self.undo_stack = self.undo_stack[-100:]; self.redo_stack.clear()
        self.dirty = True; self._after_edit()
        if msg: self.statusBar().showMessage(msg)
        return out if out is not None else True

    def _snap(self):
        """Snapshot undo = model SWMM + daftar komponen desain."""
        from ..core import components as CP
        import copy
        r = self.road
        return (edit.snapshot(self.inp), CP.snapshot(r.components), copy.deepcopy((r.roads, r.placements, r.top_rules, r.ground, r.sections)))

    def _unsnap(self, s):
        import copy
        edit.restore(self.inp, s[0]); self.road.components = s[1]
        if len(s) > 2: self.road.roads, self.road.placements, self.road.top_rules, *_g = copy.deepcopy(s[2]); self.road.ground = _g[0] if _g else self.road.ground; self.road.sections = _g[1] if len(_g) > 1 else self.road.sections

    def _after_edit(self):
        from ..core import components as _CP
        _CP.prune(self.inp, self.road.components)
        keep_sel = self.cb_link.currentText()
        self.nodes, self.conduits = self.inp.nodes(), self.inp.conduits()
        self.result = None; self.anim_reset()
        _fill(self.t_nodes, [(n.name, n.kind, n.invert, n.max_depth, n.invert + n.max_depth, n.x, n.y) for n in self.nodes.values()])
        rows = []
        for c in self.conduits.values():
            up, dn = self.nodes.get(c.from_node), self.nodes.get(c.to_node)
            sl = ((up.invert + c.in_offset) - (dn.invert + c.out_offset)) / c.length * 100 if up and dn and c.length else 0.0
            rows.append((c.name, c.from_node, c.to_node, c.length, c.roughness, c.shape, c.depth, c.width, sl))
        _fill(self.t_links, rows)
        self.cb_link.blockSignals(True); self.cb_link.clear(); self.cb_link.addItems(list(self.conduits)); self.cb_link.blockSignals(False)
        if keep_sel in self.conduits: self.cb_link.setCurrentText(keep_sel)
        self.net_view.set_model(self.inp, self.road, self.site, keep_view=True)
        self.net_view.sel_node = self.net_view.sel_node if self.net_view.sel_node in self.nodes else None
        self.net_view.sel_nodes &= set(self.nodes); self.net_view.sel_links &= set(self.net_view.links); self._apply_legends()
        self._title(); self._refresh_status_buttons()

    def undo(self):
        if self.inp is None or not self.undo_stack:
            self.statusBar().showMessage("Nothing to undo"); return
        label, snap = self.undo_stack.pop()
        self.redo_stack.append((label, self._snap())); self._unsnap(snap)
        self.dirty = True; self._after_edit(); self.statusBar().showMessage(f"Undo: {label}   ({len(self.undo_stack)} more)")

    def redo(self):
        if self.inp is None or not self.redo_stack:
            self.statusBar().showMessage("Nothing to redo"); return
        label, snap = self.redo_stack.pop()
        self.undo_stack.append((label, self._snap())); self._unsnap(snap)
        self.dirty = True; self._after_edit(); self.statusBar().showMessage(f"Redo: {label}   ({len(self.redo_stack)} more)")

    def undo_label(self): return self.undo_stack[-1][0] if self.undo_stack else ""
    def redo_label(self): return self.redo_stack[-1][0] if self.redo_stack else ""

    def history_menu(self):
        """Popup riwayat: klik satu entri = undo sampai titik itu."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QCursor
        if not self.undo_stack: self.statusBar().showMessage("History is empty"); return
        m = QMenu(self)
        n = len(self.undo_stack)
        for k in range(n - 1, max(n - 25, -1), -1):
            a = m.addAction(f"{k + 1}. {self.undo_stack[k][0]}"); a.setData(n - k)
        a = m.exec(QCursor.pos())
        if a:
            for _ in range(int(a.data())): self.undo()

    def _guess_invert(self, x, y):
        """Invert awal node baru = invert node terdekat (supaya tidak melompat jauh)."""
        if not self.nodes: return 10.0
        n = min(self.nodes.values(), key=lambda n: (n.x - x) ** 2 + (n.y - y) ** 2)
        return n.invert

    def _tool_click(self, x, y, node, link):
        tool, d = self.net_view.tool, self.defaults
        if tool != "catchlink": self._cl_pick = None
        if tool != "catchsplit": self._cs_a = None
        if tool == "calib": self._calib_click(x, y); return
        if tool == "select":
            cn = None if (node or link) else self.net_view.catch_pick(x, y)
            if cn:
                nv_ = self.net_view; nv_.sel_nodes = set(); nv_.sel_links = set(); nv_.sel_node = None; nv_.set_selected(None)
                nv_.sel_catch = cn; nv_.update(); self._catch_status(cn)
            elif self.net_view.sel_catch:
                self.net_view.sel_catch = None
                if hasattr(self, "props"): self.props.refresh()
            self.net_view.sel_node = node or None
            if link and not node:
                self.net_view.set_selected(link); self.cb_link.setCurrentText(link)
                if self.result is not None and link in self.result.link_names:
                    i = self.result.link_names.index(link); qf = self.result.link_fullflow[i]
                    self.statusBar().showMessage(f"Channel {link}: peak flow {self.result.max_flow(link):.3f} m³/s" + (f", Q/Qfull {self.result.max_flow(link) / qf:.2f}" if qf else "") + f", max velocity {self.result.max_velocity(link):.2f} m/s")
            elif node: self.net_view.set_selected(None)
            self.net_view.update(); return
        if tool in ("junction", "outfall", "storage"):
            if node: self.statusBar().showMessage(f"{node} is already here"); return
            inv = self._guess_invert(x, y)
            fn = {"junction": lambda: edit.add_junction(self.inp, x, y, inv, d["jdepth"]),
                  "outfall": lambda: edit.add_outfall(self.inp, x, y, inv),
                  "storage": lambda: edit.add_storage(self.inp, x, y, inv, d["sdepth"], d["sarea"])}[tool]
            name = self._edit(fn)
            if name and name is not True:
                self.statusBar().showMessage(f"Added {name}. Double-click it (Select tool) to set invert/depth.")
                self.net_view.sel_node = name
                if tool == "storage": self._open_item("node", name)   # langsung isi dasar, TWL, luas
            return
        if tool == "link":
            self._ensure_model()
            def endpoint(prev):
                if node: return node
                inv = self._guess_invert(x, y)
                if prev and prev in self.nodes:
                    p = self.nodes[prev]; inv = p.invert - d["slope"] * max(((p.x - x) ** 2 + (p.y - y) ** 2) ** 0.5, 0.1)
                return edit.add_junction(self.inp, x, y, inv, d["jdepth"])
            if self.pending_node is None:
                name = self._edit(lambda: endpoint(None))
                if name and name is not True: self.pending_node = name
                elif node: self.pending_node = node
                if self.pending_node in self.nodes: self.net_view.pending = (self.nodes[self.pending_node].x, self.nodes[self.pending_node].y)
            else:
                a = self.pending_node
                def go():
                    b = endpoint(a)
                    edit.add_conduit(self.inp, a, b, d["shape"], d["depth"], d["width"], d["n"], length=None if self.cfg["auto_length"] else 100.0)
                    return b
                b = self._edit(go)
                if b and b is not True:
                    self.pending_node = b; nb = self.nodes[b]; self.net_view.pending = (nb.x, nb.y)
            return
        if tool == "move":
            if self.pending_node is None:
                if node: self.pending_node = node; self.net_view.pending = (self.nodes[node].x, self.nodes[node].y); self.net_view.sel_node = node
            else:
                nm = self.pending_node; self.pending_node = None; self.net_view.pending = None; self.net_view.sel_node = None
                self._edit(lambda: edit.move_node(self.inp, nm, x, y, self.cfg["auto_length"]), f"Moved {nm}")
            return
        if tool == "delete":
            if node:
                r = self._edit(lambda: edit.delete_node(self.inp, node))
                if isinstance(r, dict):
                    extra = (f"; removed channels {', '.join(r['links'])}" if r["links"] else "") + (f"; catchments {', '.join(r['catchments'])} lost their outlet" if r["catchments"] else "")
                    self.statusBar().showMessage(f"Deleted {node}{extra} (Ctrl+Z to undo)")
            elif link:
                self._edit(lambda: edit.delete_link(self.inp, link), f"Deleted {link} (Ctrl+Z to undo)")
            elif (rd := self._road_at(x, y)) and not self.net_view.catch_pick(x, y):
                if QMessageBox.question(self, "Delete road", f"Delete road '{rd}' and its ROW strips?") == QMessageBox.Yes:
                    from .road_dialog import delete_road; delete_road(self, rd)
            elif (cn := self.net_view.catch_pick(x, y)):
                self.net_view.sel_catch = None; self._edit(lambda: edit.delete_subcatchment(self.inp, cn), f"Deleted catchment {cn} (Ctrl+Z to undo)")
            return
        if tool in ("catchment", "road"):
            self._ensure_model(); self.net_view.poly.append((x, y)); self.net_view.update()
        if tool == "catchlink": self._catchlink_click(x, y, node, link)
        if tool == "catchsplit": self._catchsplit_click(x, y)

    def _catch_status(self, cn):
        from ..core import catchinfo as CI
        d = CI.info(self.inp, self.rpt_text.toPlainText() if self.result is not None else None, cn)
        if not d: return
        R = d["results"]
        self.statusBar().showMessage(f"Catchment {cn}: area {d['area_ha']:.2f} ha, {d['imperv']:g}% impervious"
                                     + (f", peak {R['peak']:.2f} m³/s, volume {R['vol_m3']:,.0f} m³ (C = {R['coeff']:.2f})" if R else " (run F5 for discharge)") + "   |   double-click = discharge points")
        if hasattr(self, "props"): self.props.refresh()

    def _catchlink_click(self, x, y, node, link):
        """Alat 'Link catchment': klik catchment, lalu klik node / titik saluran tempat air masuk (tanpa dialog)."""
        from PySide6.QtWidgets import QApplication
        from ..core import roles as RL
        nv = self.net_view
        if getattr(self, "_cl_pick", None) is None:             # langkah 1: pilih catchment
            c = nv.catch_pick(x, y)
            if not c: self.statusBar().showMessage("Click a catchment first (inside it or its green dot)"); return
            self._cl_pick = c; nv.sel_catch = c; nv.pending = nv.catch_conn[c][0]
            self.statusBar().showMessage(f"{c}: now click the node or channel where its water enters (Shift+click = add another direction)"); nv.update(); return
        c = self._cl_pick
        if node: spec = node; what = node
        elif link:
            r = RL.nearest_on_channel(self.inp, (x, y))
            if r is None: return
            spec = ("link", r[0], float(r[3])); what = f"{r[0]} @ {r[3]:.1f} m"
        else: self.statusBar().showMessage("Click on a node or on a channel"); return
        shift = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
        old = [o for _, o, _f in RL.catch_targets(self.inp, c)] if shift else []
        targets = [(o, 1.0) for o in old if o != spec] + [(spec, 1.0)]
        ok = self._edit(lambda: RL.set_catch_targets(self.inp, c, targets), f"{c} -> {what}" + (f" (+{len(old)} other direction)" if old else ""))
        if ok:
            self.statusBar().showMessage(f"{c} now drains to {what}" + (f" and {len(old)} other point(s), equal split" if old else "") + ".  Click the next catchment, or Esc.  Ctrl+Z = undo")
        self._cl_pick = None; nv.pending = None; nv.sel_catch = c; nv.update()

    def _catchsplit_click(self, x, y):
        """Alat 'Split catchment': titik A lalu titik B -> garis potong membagi catchment yang terkena jadi dua bagian."""
        from ..core import roles as RL
        nv = self.net_view; a = getattr(self, "_cs_a", None)
        if a is None:
            self._cs_a = (x, y); nv.pending = (x, y); self.statusBar().showMessage("Cut line: now click point B"); nv.update(); return
        self._cs_a = None; nv.pending = None; b = (x, y)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); polys = RL.catchment_polys(self.inp)
        hit = [n for n in nv.catch_conn if n in polys and any(len(q) >= 3 for q in RL.cut_by_line(polys[n], a, b)) and len(RL.cut_by_line(polys[n], a, b)) == 2]
        cand = [n for n in hit if RL._pip(mid, polys[n])] or hit
        if not cand: self.statusBar().showMessage("The cut line does not cross any catchment"); nv.update(); return
        c = cand[0]
        res = self._edit(lambda: RL.split_catchment_line(self.inp, c, a, b), f"Split {c}")
        if res and res is not True: self.statusBar().showMessage(f"{c} split into " + ", ".join(f"{n} ({ar:.2f} ha)" for n, ar in res) + ".  Now link each part with Link catchment.  Ctrl+Z = undo")
        nv.update()

    def catchment_divide_n(self):
        """Bagi catchment terpilih jadi N bagian luas sama (garis potong tegak lurus sumbu terpanjang)."""
        if not self._need_model(): return
        from PySide6.QtWidgets import QInputDialog
        from ..core import roles as RL
        roots = [n for n in self.net_view.catch_conn]
        if not roots: QMessageBox.information(self, "Catchment", "The model has no catchment."); return
        cur = self.net_view.sel_catch if self.net_view.sel_catch in roots else roots[0]
        c, ok = QInputDialog.getItem(self, "Divide catchment", "Catchment:", roots, roots.index(cur), False)
        if not ok: return
        n, ok = QInputDialog.getInt(self, "Divide catchment", "Number of equal-area parts:", 2, 2, 20)
        if not ok: return
        res = self._edit(lambda: RL.split_catchment_n(self.inp, c, n), f"Divided {c} into {n}")
        if res and res is not True: self.statusBar().showMessage(f"{c} divided into {len(res)} parts of {res[0][1]:.2f} ha. Now link each part with Link catchment.")

    def reservoir_rain(self):
        """Tambahkan hujan di permukaan semua reservoir yang belum punya."""
        if not self._need_model(): return
        from ..core import reservoir as RV
        names = [n for n, v in self.nodes.items() if v.kind == "STORAGE" and RV.surface_rain(self.inp, n) is None]
        if not names: self.statusBar().showMessage("All reservoirs already have rain on their surface"); return
        done = []
        def go():
            for n in names: done.append(RV.add_surface_rain(self.inp, n))
        self._edit(go, "Rain on reservoir surface added")
        if done: self.statusBar().showMessage("Added surface-rain subcatchment(s): " + ", ".join(done) + ". Run the simulation again.")

    def _tool_finish(self):
        tool = self.net_view.tool
        if tool == "catchsplit": self._cs_a = None; self.net_view.pending = None; self.net_view.update(); return
        if tool == "catchlink": self._cl_pick = None; self.net_view.pending = None; self.net_view.update(); return
        if tool in ("link", "move"):
            self.pending_node = None; self.net_view.pending = None; self.net_view.update(); return
        if tool == "road" and self.net_view.poly:
            pts = list(self.net_view.poly); self.net_view.poly = []; self.net_view.update()
            if len(pts) < 2: self.statusBar().showMessage("A road needs at least 2 points"); return
            from .road_dialog import create_road; create_road(self, pts); return
        if tool == "catchment" and self.net_view.poly:
            pts = list(self.net_view.poly); self.net_view.poly = []; self.net_view.update()
            if len(pts) < 3: self.statusBar().showMessage("A catchment needs at least 3 corners"); return
            if not self.nodes: QMessageBox.information(self, "Catchment", "Add a node first: the catchment drains to a node."); return
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            near = min(self.nodes.values(), key=lambda n: (n.x - cx) ** 2 + (n.y - cy) ** 2).name
            dlg = CatchmentDialog(self, list(self.nodes), near, edit.polygon_area_m2(pts) / 10000)
            if dlg.exec() != QDialog.Accepted: return
            v = dlg.values()
            self._edit(lambda: edit.add_subcatchment(self.inp, pts, v["outlet"], v["imperv"], v["slope"]), "Catchment added")

    def _tool_cancel(self):
        if getattr(self, "_cal", None): self._calib_cancel(); return
        self.pending_node = None; self._cl_pick = None; self._cs_a = None; self.net_view.pending = None; self.net_view.poly = []; self.net_view.update()

    def _open_item(self, kind, name):
        if self.inp is None: return
        if kind == "catch": self.catchment_connect(name); return
        if kind == "node":
            n = self.nodes.get(name)
            if not n: return
            dlg = NodeDialog(self, n)
            if dlg.exec() == QDialog.Accepted:
                self._apply_node_values(name, dlg.values())
        else:
            c = self.conduits.get(name)
            if not c:
                QMessageBox.information(self, name, "This link (orifice/weir/pump) has no property dialog yet — edit it in the .inp."); return
            dlg = LinkDialog(self, c)
            if dlg.exec() == QDialog.Accepted:
                self._apply_link_values(name, dlg.values())

    def _apply_node_values(self, name, v):
        kinds = {"Junction": "JUNCTION", "Outfall": "OUTFALL", "Reservoir": "STORAGE"}
        def go():
            cur = edit.node_kind(self.inp, name); want = kinds.get(v.get("kind"), cur)
            if want != cur:                        # ganti tipe dulu; sisa kolom milik tipe lama diabaikan, pengguna lanjut edit di palet tipe baru
                info = edit.convert_node(self.inp, name, want)
                if want == "OUTFALL" and info["links"] != 1: self._pending_msg = f"{name}: an outfall needs exactly 1 channel (now {info['links']}) — fix before running"
                edit.set_node(self.inp, name, x=v["x"], y=v["y"])
            else:
                if "bed" in v:
                    edit.set_storage(self.inp, name, v["bed"], v["twl"], v["area"]); edit.set_node(self.inp, name, x=v["x"], y=v["y"])
                else: edit.set_node(self.inp, name, v.get("invert"), v.get("max_depth"), v["x"], v["y"])
                if cur == "JUNCTION" and "init_depth" in v: edit.set_junction(self.inp, name, v["init_depth"], v["surcharge"], v["ponded"])
                if cur == "OUTFALL" and "ot_type" in v: edit.set_outfall(self.inp, name, v["ot_type"], v["ot_stage"], v["ot_gated"])
            if "inflow" in v: edit.set_inflow(self.inp, name, v["inflow"], v.get("inflow_ts", ""))
        self._pending_msg = ""
        self._edit(go, f"Updated {name}")
        if getattr(self, "_pending_msg", ""): self.statusBar().showMessage(self._pending_msg)

    def fit_top_dialog_apply(self, name, mode, extra, value):
        from ..core import quantities as Q
        res = self._edit(lambda: Q.fit_top(self.inp, self.road, name, mode, extra, value), f"{name}: wall height set to reach the requested top")
        if res and isinstance(res, dict): self.statusBar().showMessage(f"{name}: height {res['depth']:.3f} m, wall top {res['top_up']:.3f} / {res['top_dn']:.3f} m (reference: {res['mode']})")

    def top_table_dialog(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .top_table_dialog import TopTableDialog
        TopTableDialog(self).exec()

    def _load_terrain(self):
        self.terrain = None
        if self.road.dem and os.path.isfile(self.road.dem):
            try:
                from ..core import dem as _D
                self.terrain = _D.load(self.road.dem)
            except Exception as e: self.statusBar().showMessage(f"Terrain not loaded: {e}")

    def dem_dialog(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .study_dialogs import DemDialog
        DemDialog(self).exec()

    def scenario_dialog(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .study_dialogs import ScenarioDialog
        ScenarioDialog(self).exec()

    def calib_dialog(self):
        if self.inp is None or not self.nodes: self.statusBar().showMessage("No model open"); return
        from .study_dialogs import CalibDialog
        CalibDialog(self).exec()

    def family_manager(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .family_dialog import FamilyDialog
        FamilyDialog(self).exec()

    def family_schedule(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .revit_extras import ScheduleDialog
        ScheduleDialog(self).exec()

    def color_by_dialog(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .revit_extras import ColorByDialog
        d = ColorByDialog(self); d.setModal(False); d.show(); self._colorby = d

    def callout_dialog(self):
        if self.inp is None or not self.road.roads: self.statusBar().showMessage("Needs a model with roads"); return
        from .revit_extras import CalloutDialog
        CalloutDialog(self).exec()

    def package_project(self):
        if self.inp is None or not self._ensure_saved(): return
        from ..core import package as PK
        p = QFileDialog.getSaveFileName(self, "Package project", os.path.splitext(self.inp_path)[0] + ".swmmpkg.zip", "Zip (*.zip)")[0]
        if not p: return
        res = QMessageBox.question(self, "Package", "Include the last results (.rpt / .out)?") == QMessageBox.Yes
        try: n = PK.pack(self.inp_path, p, results=res, backdrops=True)
        except Exception as e: QMessageBox.critical(self, "Package", str(e)); return
        self.statusBar().showMessage(f"Packaged {len(n)} files: {p}")

    def open_package(self):
        from ..core import package as PK
        p = QFileDialog.getOpenFileName(self, "Open package", "", "Zip (*.zip)")[0]
        if not p: return
        d = QFileDialog.getExistingDirectory(self, "Extract to folder")
        if not d: return
        try: inp = PK.unpack(p, d)
        except Exception as e: QMessageBox.critical(self, "Package", str(e)); return
        self.open_inp(inp)

    def road_designer(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .road_dialog import RoadDialog
        RoadDialog(self).exec()

    def precast_dialog(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .precast_dialog import PrecastDialog
        PrecastDialog(self).exec()

    def precast_autosize(self, extra=0.15, wmax=None, nmax=2, hmax=3.5):
        """Pilih unit precast (jumlah paling sedikit, Q/Qfull <= 0.99) dari debit puncak hasil run terakhir; tinggi terpasang mengikuti top (tambah / potong)."""
        from ..core import precast as PC
        if self.inp is None: return
        if self.result is None: self.statusBar().showMessage("Run the simulation first: the units are chosen from the peak discharge"); return
        sz = PC.auto_size(self.inp, self.road, self.result, extra, 0.95 if wmax else 0.99, skip={c for c in self.conduits if c.startswith("CIN_")}, wmax=wmax, nmax=nmax, hmax=hmax)
        def go():
            PC.apply_sizes(self.inp, {l: (v["B"], v["Hh"], v["nb"]) for l, v in sz.items()}); PC.set_node_rims(self.inp, self.road, extra)
        if self._edit(go, f"Precast units set on {len(sz)} channels (Ctrl+Z to undo). Run again to check."):
            self.result = None

    def design_inverts_dialog(self):
        """Desain ulang invert dari outfall ke hulu: outfall dikunci, kemiringan 0,2-0,3 % mengikuti tanah."""
        from PySide6.QtWidgets import QDialog, QFormLayout, QDoubleSpinBox, QDialogButtonBox
        from ..core import invdesign as ID, precast as PC
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        d = QDialog(self); d.setWindowTitle("Design inverts from the outfalls"); f = QFormLayout(d)
        sp = lambda v, lo, hi, dec, st: (lambda w: (w.setRange(lo, hi), w.setDecimals(dec), w.setSingleStep(st), w.setValue(v), w)[-1])(QDoubleSpinBox())
        of, s0, s1 = sp(3.1, -100, 1000, 3, 0.1), sp(0.2, 0.001, 50, 3, 0.05), sp(0.3, 0.001, 50, 3, 0.05)
        f.addRow("Outfall invert (m)", of); f.addRow("Min slope (%)", s0); f.addRow("Max slope (%)", s1)
        f.addRow(QLabel("Slopes follow the ground inside this range. Stairs keep the ground drop. Ground per node comes from the project; without it the node rim is used."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() != QDialog.Accepted: return
        N = self.inp.nodes(); g = {n: self.road.ground.get(n, v.invert + v.max_depth) for n, v in N.items()}
        out = {}
        def go():
            inv, flags, ch = ID.design_inverts(self.inp, g, of.value(), s0.value() / 100, s1.value() / 100); ID.apply_inverts(self.inp, inv); PC.set_node_rims(self.inp, self.road); out["f"] = flags
        if self._edit(go, "Inverts redesigned (Ctrl+Z to undo)"):
            self.result = None; fl = out.get("f", [])
            self.statusBar().showMessage(f"Inverts redesigned from the outfalls ({of.value():g} m, {s0.value():g}-{s1.value():g} %)." + (f" {len(fl)} node(s) need a look (steeper branch / no outlet)." if fl else ""))

    def renumber_junctions(self):
        """Penomoran junction rapi (J1, J2, ... dari outfall ke hulu; RI_n / RO_n). Ground, komponen desain ikut diganti nama."""
        from ..core import roles as RL
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        out = {}
        def go():
            mp = RL.renumber_junctions(self.inp); out["m"] = mp
            g0 = dict(self.road.ground)
            self.road.ground = {mp.get(k, k): v for k, v in g0.items()}
            for c in self.road.components.values():
                if c.host == "node": c.name = mp.get(c.name, c.name)
        if self._edit(go, "Junctions renumbered (Ctrl+Z to undo)"):
            self._last_rename = out.get("m", {}); self.statusBar().showMessage(f"{len(self._last_rename)} junctions renumbered: J1, J2, ... from the outfalls upstream (Ctrl+Z to undo)")

    def set_node_ground(self, name, z):
        self.road.ground[name] = float(z); self.dirty = True; self.statusBar().showMessage(f"{name}: ground elevation {z:.3f} m")

    def quantities_dialog(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .quantities_dialog import QuantitiesDialog
        QuantitiesDialog(self).exec()

    # ---- komponen desain manual (bak kontrol, terjunan, tangga, gorong-gorong, inlet)
    def _need_model(self):
        if self.inp is None: self.statusBar().showMessage("No model open"); return False
        return True

    def component_add(self, kind, parent=None, host=None, name=None):
        if not self._need_model(): return
        from .components_dialog import ComponentDialog
        from ..core import components as CP
        nn, ll = self._sel_sets()
        if name is None:
            if "link" in CP.HOSTS[kind] and ll: host, name = "link", next(iter(ll))
            elif "node" in CP.HOSTS[kind] and nn: host, name = "node", next(iter(nn))
        dlg = ComponentDialog(self, kind, host=host, name=name)
        if dlg.exec() != QDialog.Accepted: return
        v = dlg.values()
        r = self._edit(lambda: CP.add(self.inp, self.road.components, kind, v["host"], v["name"], v["station"], v["params"], v["note"]), f"{CP.KINDS[kind]} added")
        if r is None: QMessageBox.warning(self, "Component not added", self.statusBar().currentMessage())
        else: self.view3d.mark_dirty() if hasattr(self.view3d, "mark_dirty") else None

    def component_edit(self, cid, parent=None):
        from .components_dialog import ComponentDialog
        from ..core import components as CP
        c = self.road.components.get(cid)
        if c is None: return
        dlg = ComponentDialog(self, c.kind, comp=c)
        if dlg.exec() != QDialog.Accepted: return
        v = dlg.values()
        r = self._edit(lambda: CP.update(self.inp, self.road.components, cid, host=v["host"], name=v["name"], station=v["station"], params=v["params"], note=v["note"]), f"{cid} updated")
        if r is None: QMessageBox.warning(self, "Component not changed", self.statusBar().currentMessage())
        else: self.view3d.mark_dirty() if hasattr(self.view3d, "mark_dirty") else None

    def component_delete(self, cid):
        from ..core import components as CP
        self._edit(lambda: CP.remove(self.inp, self.road.components, cid), f"{cid} deleted")

    def components_manager(self, focus=None):
        if not self._need_model(): return
        from .components_dialog import ComponentManager
        ComponentManager(self, focus).exec()

    def catchment_connect(self, catch=None):
        if not self._need_model(): return
        if not self.inp.rows("SUBCATCHMENTS"): QMessageBox.information(self, "Catchment", "The model has no catchment yet. Draw one with the Catchment tool."); return
        from .outlets_dialog import CatchmentConnectDialog
        CatchmentConnectDialog(self, catch or self.net_view.sel_catch).exec()

    def problems_map(self):
        """Warnai peta: saluran per kelas kapasitas + node banjir (merah)."""
        if self.result is None: self.run()
        if self.result is None: return
        self._set_legend("links", "problems"); self._set_legend("nodes", "problems"); self.tabs.setCurrentWidget(self.net_panel)

    def show_problems(self):
        if self.result is None: self.run()
        if self.result is None: return
        self.dock_problems.show(); self.dock_problems.raise_()

    def catchment_outlets_dialog(self):
        if not self._need_model(): return
        from .outlets_dialog import CatchmentOutletDialog
        CatchmentOutletDialog(self).exec()

    def reservoir_report(self):
        if not self._need_model(): return
        if not any(n.kind == "STORAGE" for n in self.nodes.values()):
            QMessageBox.information(self, "Reservoir", "The model has no reservoir (storage node)."); return
        if self.result is None:
            self.run()
            if self.result is None: return
        from .outlets_dialog import ReservoirReport
        ReservoirReport(self).exec()

    def set_role_selected(self, role):
        from ..core import roles as RL
        k, n = self._selected()
        if k != "node": self.statusBar().showMessage("Select a node first"); return
        def go():
            if role == "OUTFALL" and edit.node_kind(self.inp, n) != "OUTFALL": edit.convert_node(self.inp, n, "OUTFALL")
            if role == "RES_IN" and edit.node_kind(self.inp, n) != "JUNCTION": raise edit.EditError("only a junction can be an inflow point")
            RL.set_role(self.inp, n, role)
            if role == "RES_IN":
                from ..core import reservoir as RV; RV.ensure_inlets(self.inp)   # port ke reservoir otomatis
        self._edit(go, f"{n}: {RL.LABEL.get(role, role)}")

    def auto_design_dialog(self):
        if not self._need_model(): return
        from .components_dialog import AutoDesignDialog
        AutoDesignDialog(self).exec()

    def _apply_link_values(self, name, v):
        self._edit(lambda: edit.set_link(self.inp, name, v["length"], v["n"], v["in_offset"], v["out_offset"], v["shape"], v["depth"], v["width"], v["talud"]), f"Updated {name}")

    def select_node(self, name):
        v = self.net_view; self.tabs.setCurrentWidget(self.net_panel); v.sel_nodes, v.sel_links = set(), set(); v.sel_node = name; v.set_selected(None)
        if name in v.nodes: v.goto(*v.nodes[name][:2])

    def select_link(self, name):
        v = self.net_view; self.tabs.setCurrentWidget(self.net_panel); v.sel_nodes, v.sel_links = set(), set(); v.sel_node = None; v.set_selected(name)
        if name in v.links: pts = v.links[name]; v.goto(*pts[len(pts) // 2])
        if name in self.conduits: self.cb_link.setCurrentText(name)

    def _selected(self):
        if self.net_view.sel_node in self.nodes: return "node", self.net_view.sel_node
        if self.net_view.sel in self.conduits: return "link", self.net_view.sel
        if self.net_view.sel_catch in {r[0] for r in self.inp.rows("SUBCATCHMENTS")}: return "catch", self.net_view.sel_catch
        return None, None

    def props_selected(self):
        k, n = self._selected()
        if k: self._open_item(k, n)
        else: self.statusBar().showMessage("Nothing selected: click a node or channel with the Select tool first")

    def _road_at(self, x, y):
        """Nama road yang ROW-nya (setengah lebar sisi terluas) melingkupi titik (x, y); None bila tidak ada."""
        from shapely.geometry import LineString, Point
        from ..core import xs as XSM
        from ..core.row_sections import TEMPLATES
        best = None
        for n, r in self.road.roads.items():
            if len(r.centerline) < 2: continue
            c = r.row_runs[0][2] if r.row_runs else None; xd = self.road.xs.get(c)
            xx = XSM.XS.from_dict(xd) if xd else (XSM.from_template(c) if c in TEMPLATES else None)
            hw = max(xx.half_width("R"), xx.half_width("L")) if xx else max(r.half_width_left, r.half_width_right) + r.shoulder_width
            d = LineString([tuple(p) for p in r.centerline]).distance(Point(x, y))
            if d <= max(hw, 2.0) and (best is None or d < best[0]): best = (d, n)
        return best[1] if best else None

    def _pick_road_name(self, title):
        if not self.road.roads: self.statusBar().showMessage("There is no road yet"); return None
        from PySide6.QtWidgets import QInputDialog
        r, ok = QInputDialog.getItem(self, title, "Road:", list(self.road.roads), 0, False); return r if ok else None

    def road_edit_widths(self):
        r = self._pick_road_name("Edit road widths")
        if r:
            from .road_dialog import edit_road; edit_road(self, r)

    def road_delete_pick(self):
        r = self._pick_road_name("Delete road")
        if r and QMessageBox.question(self, "Delete road", f"Delete road '{r}' and its ROW strips?") == QMessageBox.Yes:
            from .road_dialog import delete_road; delete_road(self, r)

    def delete_selected(self):
        k, n = self._selected()
        if not k: return
        if k == "node": self._edit(lambda: edit.delete_node(self.inp, n), f"Deleted {n} (Ctrl+Z to undo)"); self.net_view.sel_node = None
        elif k == "catch": self.net_view.sel_catch = None; self._edit(lambda: edit.delete_subcatchment(self.inp, n), f"Deleted catchment {n} (Ctrl+Z to undo)")
        else: self._edit(lambda: edit.delete_link(self.inp, n), f"Deleted {n} (Ctrl+Z to undo)"); self.net_view.set_selected(None)

    def reverse_selected(self):
        k, n = self._selected()
        if k == "link": self._edit(lambda: edit.reverse_link(self.inp, n), f"Reversed {n}")

    def connect_beds_all(self):
        self._ensure_model()
        if not self.inp: return
        n = sum(1 for c in self.conduits.values() if abs(c.in_offset) + abs(c.out_offset) > 1e-9)
        if not n: self.statusBar().showMessage("All channel beds already equal the junction inverts."); return
        self._edit(lambda: edit.connect_beds(self.inp), f"Connected {n} channel bed(s) to the junction inverts (Ctrl+Z to undo)")

    def connect_bed_one(self, name):
        self._edit(lambda: edit.connect_beds(self.inp, [name]), f"{name}: bed now equals the junction inverts")

    def set_top_elev(self, name, top_up, top_dn):
        try:
            res = {}
            def go(): res["r"] = edit.set_link_top(self.inp, name, top_up, top_dn)
            self._edit(go, f"{name}: top set")
            if "r" in res:
                h, tu, td = res["r"]; self.statusBar().showMessage(f"{name}: height {h:.3f} m  →  top {tu:.3f} (up) / {td:.3f} (down). Bed stays at the junction inverts (Ctrl+Z to undo).")
        except Exception as e:
            self.statusBar().showMessage(f"Cannot set top: {e}")

    def node_set_top(self, node, link, z):
        self._edit(lambda: edit.set_top_at_node(self.inp, node, link, z), f"{link}: top at {node} = {z:.3f}")

    def node_match_tops(self, node, mode):
        self._edit(lambda: edit.match_tops(self.inp, node, mode), f"{node}: channel tops matched ({mode})")

    def node_match_bed(self, src, dst):
        if src and src != dst: self._edit(lambda: edit.match_bed(self.inp, src, dst), f"{dst}: bed matched to {src}")

    def node_slope_to(self, node, other, pct):
        if other and other != node: self._edit(lambda: edit.set_slope_to(self.inp, node, other, pct / 100.0), f"{other}: bed set for {pct:g}% from {node}")

    def section_editor(self, link):
        if self.inp is None: self.statusBar().showMessage("No model open"); return
        from .section_dialog import SectionDialog
        SectionDialog(self, link).exec()

    def orient_downhill(self):
        self._ensure_model()
        if not self.inp: return
        n = sum(1 for v in self.net_view.link_bed.values() if v < 0)
        if not n: self.statusBar().showMessage("All channels already point downhill (bed elevation)."); return
        self._edit(lambda: edit.orient_downhill(self.inp), f"Flipped {n} channel(s) to flow downhill (Ctrl+Z to undo)")

    def rain_dialog(self):
        self._ensure_model()
        dlg = RainDialog(self)
        if dlg.exec() == QDialog.Accepted:
            i, dmin = dlg.values()
            r = self._edit(lambda: edit.set_rain(self.inp, i, dmin))
            if isinstance(r, dict): self.statusBar().showMessage(f"Rainfall set: {i:g} mm/h for {dmin:g} min = {r['total_mm']} mm")

    def defaults_dialog(self):
        dlg = DefaultsDialog(self, self.defaults)
        if dlg.exec() == QDialog.Accepted: self.defaults = dlg.values()

    def _ensure_saved(self) -> bool:
        """Simulasi butuh file di disk; simpan perubahan (minta nama bila model baru)."""
        if not self.inp_path:
            p = QFileDialog.getSaveFileName(self, "Save model before running", "model.inp", "SWMM input (*.inp)")[0]
            if not p: return False
            self.inp_path = p
        if self.dirty or not os.path.exists(self.inp_path):
            self.inp.save(self.inp_path); self.dirty = False; self._title()
        return True

    # ------------------------------------------------------------------ run
    def run(self):
        if self.inp is None or not self.nodes:
            QMessageBox.information(self, "SWMM Studio", "Open or create a model first."); return
        try:
            from ..core import reservoir as RV
            if RV.ensure_inlets(self.inp): self.dirty = True
        except Exception: pass
        if not self._ensure_saved(): return
        base = os.path.splitext(self.inp_path)[0]
        rpt, out = base + ".rpt", base + ".out"
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.swmm = self.swmm or Swmm()
            self.result = self.swmm.run(self.inp_path, rpt, out)
        except (SwmmError, FileNotFoundError) as e:
            QApplication.restoreOverrideCursor(); QMessageBox.critical(self, "Simulation failed", str(e)); return
        QApplication.restoreOverrideCursor()
        r = self.result
        _fill(self.t_res_n, [(n, r.max_depth(n), r.max_head(n), r.node_overflow_max[i]) for i, n in enumerate(r.node_names)])
        _fill(self.t_res_l, [(n, r.max_flow(n), r.link_fullflow[i],
                              r.max_flow(n) / r.link_fullflow[i] if r.link_fullflow[i] else 0.0,
                              r.max_velocity(n)) for i, n in enumerate(r.link_names)])
        self.rpt_text.setPlainText(open(rpt, encoding="utf-8", errors="replace").read())
        self._refresh_road()
        cr, cf, _ = r.continuity
        from ..core import problems as PR
        self.problems = PR.analyze(self.inp, r, self.nodes, self.conduits)
        self.dock_problems.widget().set_data(*self.problems)
        if self.legend_links == "none" and self.legend_nodes == "none": self.legend_links = self.legend_nodes = "problems"
        self._apply_legends(); self._refresh_status_buttons(); self.anim_reset(); self.anim_show()
        if any(p.cls >= 2 for p in self.problems[1]) or self.problems[0]: self.dock_problems.show()
        self.statusBar().showMessage(f"Done — {len(r.times)} frames | continuity runoff {cr:.2f}%  routing {cf:.2f}% | warnings: {r.warnings}")
