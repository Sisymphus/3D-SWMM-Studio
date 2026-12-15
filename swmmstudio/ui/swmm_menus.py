"""Menu ala EPA SWMM 5.2 (File, Edit, View, Project, Report, Tools, Window, Help) + status bar (Auto-Length, Flow Units, Offsets).

Struktur menu mengikuti epaswmm5.exe resmi. Mixin ini dipakai MainWindow.
"""
from __future__ import annotations
import os, sys, json, shlex, shutil, subprocess
from PySide6.QtCore import Qt, QSettings, QUrl, QProcess
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QPainter
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QMessageBox, QFileDialog, QDialog, QToolButton, QMenu, QLabel, QApplication, QTextBrowser, QVBoxLayout)
from ..core import edit
from ..core.rpt import read_rpt, TABLES, errors_and_warnings
from .plots import PlotWidget, ReportWindow, make_table, make_text
from . import swmm_dialogs as D

_APP = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _roots():
    r = [os.path.join(_APP, "help"), _APP]
    mei = getattr(sys, "_MEIPASS", None)
    if mei: r = [os.path.join(mei, "help"), mei] + r
    return r


class SwmmMenus:
    # ------------------------------------------------------------------ pengaturan
    def _init_cfg(self):
        self.qs = QSettings("SWMMStudio", "SWMMStudio")
        self.cfg = dict(aperture=int(self.qs.value("aperture", 12)), auto_length=str(self.qs.value("auto_length", "true")).lower() == "true",
                        help_dir=str(self.qs.value("help_dir", "")))
        try: self.tools = json.loads(str(self.qs.value("tools", "[]")))
        except Exception: self.tools = []
        try: self.recent = json.loads(str(self.qs.value("recent", "[]")))
        except Exception: self.recent = []
        self.report_windows, self.printer = [], None
        self.legend_links = self.legend_nodes = "none"
        self.net_view.aperture_px = self.cfg["aperture"]

    def _save_cfg(self):
        for k, v in self.cfg.items(): self.qs.setValue(k, v)
        self.qs.setValue("tools", json.dumps(self.tools)); self.qs.setValue("recent", json.dumps(self.recent[:8]))

    def _add_recent(self, path):
        if not path: return
        path = os.path.abspath(path); self.recent = [path] + [p for p in self.recent if p != path]; self.recent = self.recent[:8]; self._save_cfg(); self._fill_recent()

    def _fill_recent(self):
        m = self.m_recent; m.clear()
        for p in self.recent:
            a = QAction(p, self); a.triggered.connect(lambda _=False, p=p: os.path.exists(p) and self.open_inp(p)); m.addAction(a)
        m.setEnabled(bool(self.recent))

    # ------------------------------------------------------------------ bangun menu
    def build_swmm_menus(self):
        self._init_cfg()
        mb = self.menuBar(); mb.clear()
        def act(menu, text, fn, key=None, checkable=False, checked=False):
            a = QAction(text, self); a.triggered.connect(fn)
            if key: a.setShortcut(key)
            if checkable: a.setCheckable(True); a.setChecked(checked)
            menu.addAction(a); return a
        # ---- File
        m = mb.addMenu("&File")
        act(m, "New", self.new_model, "Ctrl+N"); act(m, "Open…", self.open_inp, "Ctrl+O")
        self.m_recent = m.addMenu("Reopen"); self._fill_recent()
        act(m, "Save", self.save_current, "Ctrl+S"); act(m, "Save As…", self.save_inp, "Ctrl+Shift+S"); m.addSeparator()
        act(m, "Import CAD (DXF)…", self.import_cad, "Ctrl+I")
        ex = m.addMenu("Export"); act(ex, "Map as DXF (scaled channels)…", self.export_dxf_action, "Ctrl+E"); act(ex, "Map as image (PNG)…", self.export_map_png)
        act(ex, "Status report (.rpt)…", self.export_status); act(ex, "Road data…", self.save_road)
        act(m, "Reload .inp from disk", self.reload_inp, "Ctrl+R"); act(m, "Open road data (.road.json)…", self.open_road); m.addSeparator()
        act(m, "Page Setup…", self.page_setup); act(m, "Print Preview…", self.print_preview); act(m, "Print…", self.print_map, "Ctrl+P"); m.addSeparator()
        act(m, "Exit", self.close, "Alt+F4")
        # ---- Edit
        m = mb.addMenu("&Edit")
        act(m, "Undo", self.undo, "Ctrl+Z"); act(m, "Redo", self.redo, "Ctrl+Y"); act(m, "Redo (alt)", self.redo, "Ctrl+Shift+Z"); act(m, "Undo history…", self.history_menu); m.addSeparator()
        act(m, "Copy map to clipboard", self.copy_map, "Ctrl+C"); m.addSeparator()
        act(m, "Select Object", lambda: self._tool("select")); act(m, "Select Region", lambda: self._tool("region")); act(m, "Select All", self.select_all, "Ctrl+A")
        act(m, "Find Object…", self.find_object, "Ctrl+F"); m.addSeparator()
        act(m, "Edit Object…", self.props_selected, "F2"); act(m, "Delete Object\tDel", self.delete_selected); act(m, "Reverse selected channel", self.reverse_selected); act(m, "Orient all channels downhill", self.orient_downhill); act(m, "Connect channel beds to junction inverts", self.connect_beds_all); m.addSeparator()
        act(m, "Group Edit…", self.group_edit); act(m, "Group Delete", self.group_delete)
        # ---- View
        m = mb.addMenu("&View")
        act(m, "Dimensions…", self.view_dimensions)
        bd = m.addMenu("Backdrop"); act(bd, "Add Backdrop (AutoCAD / PDF / Image)…", self.backdrop_load); act(bd, "Manage Backdrops…", self.backdrop_manager); bd.addSeparator()
        act(bd, "Calibrate (2 points)…", self.backdrop_calibrate); act(bd, "Place / Scale…", self.backdrop_place); act(bd, "DXF Layers…", self.backdrop_layers); bd.addSeparator()
        act(bd, "Unload All", self.backdrop_unload); m.addSeparator()
        act(m, "Pan", lambda: self._tool("pan")); act(m, "Zoom In", lambda: self.net_view.zoom_by(1.25), "Ctrl++"); act(m, "Zoom Out", lambda: self.net_view.zoom_by(0.8), "Ctrl+-")
        act(m, "Full Extent", self._full_extent, "Ctrl+0"); m.addSeparator()
        act(m, "Query…", self.query_map); m.addSeparator()
        ob = m.addMenu("Objects")
        for k, lab in (("subcatch", "Subcatchments"), ("nodes", "Nodes"), ("links", "Links"), ("labels", "Labels"), ("qlabels", "Peak flow labels (m³/s)"), ("backdrop", "Backdrop"), ("roads", "Road centerlines")):
            act(ob, lab, lambda on, k=k: (self.net_view.show.__setitem__(k, on), self.net_view.update()), checkable=True, checked=True)
        lg = m.addMenu("Legends")
        self._legend_actions = {}
        for scope, title, items in (("links", "Color links by", (("none", "None"), ("problems", "Capacity check (OK / near / over / flooding)"), ("qfull", "Max Q / full flow"), ("vel", "Max velocity"))),
                                    ("nodes", "Color nodes by", (("none", "None"), ("problems", "Flooded nodes (red)"), ("depth", "Max depth / max allowed"), ("flood", "Max overflow")))):
            sub = lg.addMenu(title); g = QActionGroup(self); g.setExclusive(True)
            for key, lab in items:
                a = act(sub, lab, lambda _=False, s=scope, k=key: self._set_legend(s, k), checkable=True, checked=(key == "none")); g.addAction(a)
        tb = m.addMenu("Toolbars")
        act(tb, "Map toolbar (scale, snap)", lambda on: self.net_panel.box_view.setVisible(on), checkable=True, checked=True)
        act(tb, "Edit toolbar", lambda on: self.net_panel.box_edit.setVisible(on), checkable=True, checked=True)
        # ---- Project
        m = mb.addMenu("&Project")
        act(m, "Catchment discharge points / split…", self.catchment_connect)
        act(m, "Catchment outlets (CO_ junctions)…", self.catchment_outlets_dialog); act(m, "Reservoir water balance…", self.reservoir_report)
        act(m, "Mark selected node: outlet to reservoir", lambda: self.set_role_selected("RES_IN")); act(m, "Mark selected node: ordinary outlet", lambda: self.set_role_selected("OUTFALL")); m.addSeparator()
        act(m, "Summary…", self.project_summary); act(m, "Details…", self.project_details)
        act(m, "Defaults…", self.defaults_dialog); act(m, "Simulation Options…", self.sim_options); act(m, "Design Rainfall…", self.rain_dialog)
        ao = m.addMenu("Add Object")
        for key, lab in (("junction", "Junction"), ("outfall", "Outfall"), ("storage", "Storage Unit (reservoir)"), ("link", "Conduit (draw channels)"), ("catchment", "Subcatchment"), ("catchlink", "Link catchment to node / channel"), ("catchsplit", "Split catchment (cut line)")):
            act(ao, lab, lambda _=False, k=key: self._tool(k))
        m.addSeparator(); act(m, "Run Simulation", self.run, "F5")
        # ---- Report
        m = mb.addMenu("&Report")
        act(m, "Capacity / flooding map", self.problems_map); act(m, "Problems list (flooded nodes, over-capacity channels)", self.show_problems); m.addSeparator()
        act(m, "Status", self.report_status)
        sm = m.addMenu("Summary")
        for lab, key in (("Node depths", "Node Depth Summary"), ("Node flooding", "Node Flooding Summary"), ("Link flows", "Link Flow Summary"), ("Conduit surcharge", "Conduit Surcharge Summary")):
            act(sm, lab, lambda _=False, k=key: self.report_summary(k))
        gm = m.addMenu("Graph"); act(gm, "Time Series…", self.graph_series); act(gm, "Scatter…", self.graph_scatter); act(gm, "Profile…", self.graph_profile)
        tm = m.addMenu("Table"); act(tm, "By Object…", self.table_by_object); act(tm, "By Variable…", self.table_by_variable)
        act(m, "Statistics…", self.report_stats)
        # ---- Tools
        self.m_tools = m = mb.addMenu("&Tools")
        act(m, "Program Preferences…", self.program_options); act(m, "Map Display Options…", self.map_options); act(m, "Configure Tools…", self.configure_tools)
        self._fill_tools()
        # ---- Window
        self.m_window = m = mb.addMenu("&Window")
        act(m, "Tile", self.win_tile); act(m, "Cascade", self.win_cascade); act(m, "Close All", self.win_close_all)
        self._win_sep = m.addSeparator(); self._win_actions = []; m.aboutToShow.connect(self._fill_windows)
        # ---- Help
        m = mb.addMenu("&Help")
        act(m, "Help Topics", lambda: self.open_help("UserGuide.chm"), "F1"); act(m, "How Do I…", self.how_do_i); act(m, "Units of Measurement", self.help_units)
        act(m, "Error Messages", lambda: self.open_help("UserGuide.chm"))
        tu = m.addMenu("Tutorials"); act(tu, "Introductory Tutorial", lambda: self.open_help("BasicTutorial.chm")); act(tu, "Inlets Tutorial", lambda: self.open_help("InletsTutorial.chm"))
        m.addSeparator(); act(m, "About SWMM Studio", self.about)
        self._build_statusbar()

    def _build_statusbar(self):
        sb = self.statusBar()
        def tbtn(text, items, fn):
            b = QToolButton(); b.setText(text); b.setPopupMode(QToolButton.InstantPopup); mm = QMenu(b)
            for it in items:
                a = QAction(it, self); a.triggered.connect(lambda _=False, it=it: fn(it)); mm.addAction(a)
            b.setMenu(mm); sb.addPermanentWidget(b); return b
        self.b_auto = tbtn("Auto-Length: On", ["On", "Off"], self._set_auto_length)
        self.b_flow = tbtn("CMS", D.SimOptionsDialog.FLOW, self._set_flow_units)
        self.b_offs = tbtn("Offsets: Depth", ["Depth", "Elevation"], self._set_offsets)
        self.lbl_run = QLabel("No results"); sb.addPermanentWidget(self.lbl_run)
        self._refresh_status_buttons()

    def _refresh_status_buttons(self):
        self.b_auto.setText(f"Auto-Length: {'On' if self.cfg['auto_length'] else 'Off'}")
        if self.inp is not None:
            self.b_flow.setText(str(self.inp.option("FLOW_UNITS", "CMS")).upper()); self.b_offs.setText("Offsets: " + str(self.inp.option("LINK_OFFSETS", "DEPTH")).title())
        self.lbl_run.setText("Results available" if self.result else "No results")

    def _set_auto_length(self, v): self.cfg["auto_length"] = v == "On"; self._save_cfg(); self._refresh_status_buttons()
    def _set_flow_units(self, v):
        if self.inp is None: return
        self._edit(lambda: edit.set_option(self.inp, "FLOW_UNITS", v), f"Flow units = {v} (existing values are not converted)"); self._refresh_status_buttons()
    def _set_offsets(self, v):
        if self.inp is None: return
        self._edit(lambda: edit.set_option(self.inp, "LINK_OFFSETS", v.upper()), f"Link offsets = {v}"); self._refresh_status_buttons()

    # ------------------------------------------------------------------ File
    def _tool(self, key):
        self.tabs.setCurrentWidget(self.net_panel); self.net_panel.tool_btn[key].setChecked(True)

    def save_current(self):
        if self.inp is None: return
        if not self.inp_path: self.save_inp(); return
        self.inp.save(self.inp_path); self.bd_save(); self._save_road_sidecar(); self.dirty = False; self._title(); self.statusBar().showMessage(f"Saved {self.inp_path}"); self._add_recent(self.inp_path)

    def _save_road_sidecar(self):
        try:
            if self.road.roads or self.road.top_rules or self.road.components: self.road.save(self.inp_path.rsplit(".", 1)[0] + ".road.json")
        except Exception as e: self.statusBar().showMessage(f"Road sidecar not saved: {e}")

    def export_map_png(self):
        p = QFileDialog.getSaveFileName(self, "Save map image", "", "PNG (*.png)")[0]
        if p: self.net_view.grab().save(p)

    def export_status(self):
        rpt = (os.path.splitext(self.inp_path)[0] + ".rpt") if self.inp_path else ""
        if not rpt or not os.path.exists(rpt): QMessageBox.information(self, "Status report", "Run a simulation first."); return
        p = QFileDialog.getSaveFileName(self, "Save status report", "", "Text (*.rpt *.txt)")[0]
        if p: shutil.copyfile(rpt, p)

    def _printer(self):
        from PySide6.QtPrintSupport import QPrinter
        if self.printer is None: self.printer = QPrinter(QPrinter.HighResolution)
        return self.printer

    def _render_map(self, printer):
        p = QPainter(printer); r = printer.pageRect(printer.Unit.DevicePixel); pm = self.net_view.grab()
        sc = min(r.width() / pm.width(), r.height() / pm.height()); p.scale(sc, sc); p.drawPixmap(0, 0, pm); p.end()

    def page_setup(self):
        from PySide6.QtPrintSupport import QPageSetupDialog
        QPageSetupDialog(self._printer(), self).exec()

    def print_preview(self):
        from PySide6.QtPrintSupport import QPrintPreviewDialog
        d = QPrintPreviewDialog(self._printer(), self); d.paintRequested.connect(self._render_map); __import__("swmmstudio.ui.theme",fromlist=["x"]).fit_dialog(d, 900, 700); d.exec()

    def print_map(self):
        from PySide6.QtPrintSupport import QPrintDialog
        if QPrintDialog(self._printer(), self).exec() == QDialog.Accepted: self._render_map(self.printer)

    # ------------------------------------------------------------------ Edit
    def copy_map(self): QApplication.clipboard().setPixmap(self.net_view.grab())

    def select_all(self):
        self._tool("select"); v = self.net_view; v.sel_nodes, v.sel_links = set(v.nodes), set(v.links); v.update()
        self.statusBar().showMessage(f"Selected {len(v.sel_nodes)} nodes and {len(v.sel_links)} links")

    def _sel_sets(self):
        v = self.net_view; nn, ll = set(v.sel_nodes), set(v.sel_links)
        if v.sel_node in self.nodes: nn.add(v.sel_node)
        if v.sel in self.conduits or v.sel in v.links: ll.add(v.sel)
        return nn, ll

    def find_object(self):
        if self.inp is None: return
        subs = [r[0] for r in self.inp.rows("SUBCATCHMENTS")]
        d = D.FindDialog(self, list(self.nodes), list(self.net_view.links), subs)
        if d.exec() != QDialog.Accepted: return
        k, n = d.result_; v = self.net_view; self.tabs.setCurrentWidget(self.net_panel)
        if k == "Node": v.sel_node = n; v.set_selected(None); v.goto(*v.nodes[n][:2])
        elif k == "Link":
            v.sel_node = None; v.set_selected(n); pts = v.links[n]; v.goto(*pts[len(pts) // 2])
            if n in self.conduits: self.cb_link.setCurrentText(n)
        else:
            poly = v.polys.get(n)
            if poly: v.goto(sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
        self.statusBar().showMessage(f"{k} {n}")

    def group_edit(self):
        if self.inp is None: return
        nn, ll = self._sel_sets(); d = D.GroupEditDialog(self, len(nn), len(ll), len(self.nodes), len(self.conduits))
        if d.exec() != QDialog.Accepted: return
        allobj, lv, nv = d.values()
        names_l = list(self.conduits) if allobj else [l for l in ll if l in self.conduits]; names_n = list(self.nodes) if allobj else list(nn)
        def go():
            a = edit.group_edit_links(self.inp, names_l, **lv) if lv else 0
            b = edit.group_edit_nodes(self.inp, names_n, **nv) if nv else 0
            return a, b
        r = self._edit(go)
        if isinstance(r, tuple): self.statusBar().showMessage(f"Group edit: {r[0]} channels, {r[1]} nodes changed")

    def group_delete(self):
        nn, ll = self._sel_sets()
        if not (nn or ll): self.statusBar().showMessage("Nothing selected — use Select Region or Select All first"); return
        if QMessageBox.question(self, "Group Delete", f"Delete {len(nn)} nodes and {len(ll)} links? (Ctrl+Z undoes)") != QMessageBox.Yes: return
        self._edit(lambda: edit.group_delete(self.inp, nn, ll), "Deleted selection (Ctrl+Z to undo)")
        self.net_view.sel_nodes, self.net_view.sel_links = set(), set(); self.net_view.sel_node = None; self.net_view.set_selected(None)

    # ------------------------------------------------------------------ View
    def _full_extent(self): self.net_view._moved = False; self.net_view.fit(); self.net_view.update(); self.net_view._emit_scale()

    def view_dimensions(self):
        from PySide6.QtWidgets import QFormLayout
        v = self.net_view; pts = v._all_pts()
        if not pts: return
        d = QDialog(self); d.setWindowTitle("Map Dimensions"); f = QFormLayout(d)
        x0, y0 = v.screen_to_world(0, v.height()); x1, y1 = v.screen_to_world(v.width(), 0)
        w = [D._spin(val, -1e9, 1e9, 3, 10) for val in (x0, y0, x1, y1)]
        for lab, s in zip(("Lower-left X", "Lower-left Y", "Upper-right X", "Upper-right Y"), w): f.addRow(lab, s)
        D._ok(d, f)
        if d.exec() == QDialog.Accepted: v.fit_rect(*(s.value() for s in w))

    def query_map(self):
        if self.inp is None: return
        d = D.QueryDialog(self)
        if d.exec() != QDialog.Accepted: return
        links, prop, cmp, val = d.kind.currentText() == "Links", d.prop.currentText(), d.cmp.currentText(), d.val.value()
        ok = lambda x: x > val if cmp == "Above" else x < val if cmp == "Below" else abs(x - val) < 1e-9
        hit = set()
        if links:
            r = self.result
            for c in self.conduits.values():
                up, dn = self.nodes.get(c.from_node), self.nodes.get(c.to_node)
                if prop.startswith("Slope"): x = ((up.invert + c.in_offset) - (dn.invert + c.out_offset)) / c.length * 100 if up and dn and c.length else 0.0
                elif prop == "Length": x = c.length
                elif prop == "Height": x = c.depth
                elif prop == "Width": x = c.width
                elif prop == "Manning n": x = c.roughness
                elif r is None: continue
                elif prop.startswith("Max Q"): i = r.link_names.index(c.name); x = r.max_flow(c.name) / r.link_fullflow[i] if r.link_fullflow[i] else 0
                else: x = r.max_velocity(c.name)
                if ok(x): hit.add(c.name)
            self.net_view.sel_links, self.net_view.sel_nodes = hit, set()
        else:
            for n in self.nodes.values():
                x = n.invert if prop.startswith("Invert elev") else n.max_depth if prop == "Max depth" else n.invert + n.max_depth
                if ok(x): hit.add(n.name)
            self.net_view.sel_nodes, self.net_view.sel_links = hit, set()
        self.tabs.setCurrentWidget(self.net_panel); self.net_view.update()
        self.statusBar().showMessage(f"Query: {len(hit)} {'links' if links else 'nodes'} match (selected — use Group Edit / Group Delete)")

    def _set_legend(self, scope, key):
        if hasattr(self, "anim_panel"):                       # pilih peta puncak -> animasi kembali ke tampilan statis
            P = self.anim_panel; P.cn.blockSignals(True); P.cl.blockSignals(True); P.cn.setCurrentIndex(0); P.cl.setCurrentIndex(0); P.cn.blockSignals(False); P.cl.blockSignals(False)
            self.net_view.flow_on = False; self.net_view.link_flow_dir, self.net_view.link_wscale = {}, {}
        if scope == "links": self.legend_links = key
        else: self.legend_nodes = key
        self._apply_legends()

    def _apply_legends(self):
        v, r = self.net_view, self.result; v.link_color, v.node_color, v.legend = {}, {}, None
        v.link_rgb, v.node_flood, v.legend_box = {}, {}, None
        v.link_q = {n: r.max_flow(n) for n in r.link_names} if r is not None else {}
        if r is not None and (self.legend_links == "problems" or self.legend_nodes == "problems") and getattr(self, "problems", None):
            from ..core import problems as PR
            npr, lpr = self.problems
            if self.legend_links == "problems":
                v.link_rgb = {p.name: (*PR.CLASS_RGB[p.cls], p.cls) for p in lpr}
                v.legend_box = ("Channel capacity / flooding", [(QColor(*PR.CLASS_RGB[k]), PR.CLASS_NAME[k] + f"  [{sum(1 for p in lpr if p.cls == k)}]") for k in range(4)]
                                + [(QColor(210, 30, 40), f"● red circle = flooded node  [{len(npr)}]")])
            if self.legend_nodes == "problems":
                mx = max([p.overflow for p in npr] or [1.0]) or 1.0; v.node_flood = {p.name: p.overflow / mx for p in npr}
            self.statusBar().showMessage(PR.summary(npr, lpr))
        if r is not None:
            if self.legend_links in ("qfull", "vel"):
                vals = {n: (r.max_flow(n) / r.link_fullflow[i] if (self.legend_links == "qfull" and r.link_fullflow[i]) else r.max_velocity(n) if self.legend_links == "vel" else 0.0) for i, n in enumerate(r.link_names)}
                hi = 1.2 if self.legend_links == "qfull" else max(vals.values() or [1.0]) or 1.0
                v.link_color = {k: x / hi for k, x in vals.items()}; v.legend = ("Q/Qfull" if self.legend_links == "qfull" else "Velocity m/s", 0.0, hi)
            if self.legend_nodes in ("depth", "flood"):
                if self.legend_nodes == "depth": vals = {n.name: (r.max_depth(n.name) / n.max_depth if n.max_depth else 0.0) for n in self.nodes.values() if n.name in r.node_names}; hi = 1.0
                else: vals = {n: r.node_overflow_max[i] for i, n in enumerate(r.node_names)}; hi = max(vals.values() or [0]) or 1.0
                v.node_color = {k: x / hi for k, x in vals.items()}
                if v.legend is None: v.legend = ("Depth ratio" if self.legend_nodes == "depth" else "Overflow", 0.0, hi)
        elif "none" not in (self.legend_links, self.legend_nodes): self.statusBar().showMessage("Run a simulation first to color the map by results")
        v.update()

    # ------------------------------------------------------------------ Project
    def project_summary(self):
        if self.inp is None: return
        c = edit.summary_counts(self.inp); txt = "\n".join(f"{k:<16}{v:>6}" for k, v in c.items())
        QMessageBox.information(self, "Project Summary", txt)

    def project_details(self):
        if self.inp is None: return
        i = self.inp; c = edit.summary_counts(i); L = ["PROJECT DETAILS", "=" * 40, "Title: " + " ".join(" ".join(r) for r in i.rows("TITLE")), ""]
        L += [f"{k}: {v}" for k, v in c.items()]
        L += ["", f"Total channel length: {sum(x.length for x in self.conduits.values()):,.1f} m",
              f"Total subcatchment area: {sum(float(r[3]) for r in i.rows('SUBCATCHMENTS')):,.3f} ha"]
        if self.nodes: L.append(f"Invert range: {min(n.invert for n in self.nodes.values()):.3f} to {max(n.invert for n in self.nodes.values()):.3f} m")
        L += ["", "OPTIONS", "-" * 40] + [f"{r[0]:<22}{' '.join(r[1:])}" for r in i.rows("OPTIONS")]
        self._show_window("Project Details", make_text("\n".join(L)))

    def sim_options(self):
        self._ensure_model(); d = D.SimOptionsDialog(self, self.inp)
        if d.exec() == QDialog.Accepted:
            v = d.values(); self._edit(lambda: [edit.set_option(self.inp, k, x) for k, x in v.items()], "Simulation options updated"); self._refresh_status_buttons()

    # ------------------------------------------------------------------ Report
    def _rpt_path(self): return (os.path.splitext(self.inp_path)[0] + ".rpt") if self.inp_path else ""

    def _need_results(self):
        if self.result is None or not os.path.exists(self._rpt_path()):
            QMessageBox.information(self, "Report", "Run a simulation first (Project → Run Simulation, F5)."); return False
        return True

    def _show_window(self, title, content, csv_fn=None):
        w = ReportWindow(self, title, content, csv_fn); self.report_windows.append(w)
        w.destroyed.connect(lambda _=None, w=w: self.report_windows.remove(w) if w in self.report_windows else None); w.show(); return w

    def report_status(self):
        if not self._need_results(): return
        txt = open(self._rpt_path(), encoding="utf-8", errors="replace").read(); cut = txt.find("Node Depth Summary")
        head = txt[:cut].rsplit("\n", 4)[0] if cut > 0 else txt[:6000]; ew = errors_and_warnings(self._rpt_path())
        self._show_window("Run Status", make_text(head + ("\n\nERRORS / WARNINGS\n" + "\n".join(ew) if ew else "\n\nNo errors or warnings.")))

    def report_summary(self, key):
        if not self._need_results(): return
        rows = read_rpt(self._rpt_path()).get(key, []); hdr = TABLES[key]; n = max([len(hdr)] + [len(r) for r in rows])
        self._show_window(key, make_table(hdr + [""] * (n - len(hdr)), [r + [""] * (n - len(r)) for r in rows]))

    def _hours(self): t0 = self.result.times[0] if self.result.times else 0.0; return [(t - t0) * 24 for t in self.result.times]

    def _vals(self, kind, name, var):
        r = self.result
        if kind == "Nodes": i = r.node_names.index(name); return [f[i] for f in (r.node_depth if var.startswith("Depth") else r.node_head)]
        i = r.link_names.index(name)
        if var.startswith("Flow /"): full = r.link_fullflow[i]; return [abs(f[i]) / full if full else 0.0 for f in r.link_flow]
        return [f[i] for f in (r.link_flow if var.startswith("Flow") else r.link_velocity)]

    def _flow_unit(self): return str(self.inp.option("FLOW_UNITS", "CMS")).upper()

    def _ylabel(self, var): return f"Flow ({self._flow_unit()})" if var == "Flow" else var

    def graph_series(self):
        if not self._need_results(): return
        d = D.SeriesDialog(self, self.result, "graph")
        if d.exec() != QDialog.Accepted: return
        kind, names, var = d.a.pick(); h = self._hours()
        ser = [(f"{n}", h, self._vals(kind, n, var)) for n in names[:12]]
        self._show_window(f"Time Series — {var}", PlotWidget(ser, f"{var}", "Elapsed time (hours)", self._ylabel(var)))

    def graph_scatter(self):
        if not self._need_results(): return
        d = D.SeriesDialog(self, self.result, "scatter")
        if d.exec() != QDialog.Accepted: return
        (k1, n1, v1), (k2, n2, v2) = d.a.pick(), d.b.pick()
        xs, ys = self._vals(k1, n1[0], v1), self._vals(k2, n2[0], v2)
        self._show_window("Scatter Plot", PlotWidget([(f"{n2[0]} vs {n1[0]}", xs, ys)], f"{n2[0]} {v2}  vs  {n1[0]} {v1}", f"{n1[0]} {v1}", f"{n2[0]} {v2}", kind="scatter"))

    def _path(self, a, b):
        from collections import deque
        adj = {}
        for c in self.conduits.values(): adj.setdefault(c.from_node, []).append((c.to_node, c)); adj.setdefault(c.to_node, []).append((c.from_node, c))
        prev, q = {a: None}, deque([a])
        while q:
            u = q.popleft()
            if u == b: break
            for w, c in adj.get(u, []):
                if w not in prev: prev[w] = (u, c); q.append(w)
        if b not in prev: return None
        out, u = [], b
        while prev[u]: out.append((prev[u][0], u, prev[u][1])); u = prev[u][0]
        return list(reversed(out))

    def graph_profile(self):
        if self.inp is None or len(self.nodes) < 2: return
        d = D.ProfileDialog(self, list(self.nodes))
        if d.exec() != QDialog.Accepted: return
        a, b = d.a.currentText(), d.b.currentText(); path = self._path(a, b)
        if not path: QMessageBox.information(self, "Profile", f"No connection between {a} and {b}."); return
        xs, ids, x = [0.0], [a], 0.0
        for u, v, c in path: x += c.length; xs.append(x); ids.append(v)
        inv = [self.nodes[n].invert for n in ids]; gr = [self.nodes[n].invert + self.nodes[n].max_depth for n in ids]
        ser = [("Ground / rim", xs, gr), ("Invert", xs, inv)]
        if self.result is not None: ser.append(("Max HGL", xs, [self.result.max_head(n) if n in self.result.node_names else self.nodes[n].invert for n in ids]))
        self._show_window(f"Profile {a} → {b}", PlotWidget(ser, f"HGL profile  {a} → {b}", "Distance (m)", "Elevation (m)", kind="profile", marks=list(zip(xs, ids))))

    def table_by_object(self):
        if not self._need_results(): return
        d = D.SeriesDialog(self, self.result, "object")
        if d.exec() != QDialog.Accepted: return
        kind, names, _ = d.a.pick(); n = names[0]; h = self._hours()
        vars_ = ["Depth (m)", "Head / HGL (m)"] if kind == "Nodes" else ["Flow", "Velocity (m/s)", "Flow / full flow"]
        cols = [self._vals(kind, n, v) for v in vars_]
        self._show_window(f"Table — {n}", make_table(["Hours"] + [self._ylabel(v) for v in vars_], [[h[i]] + [c[i] for c in cols] for i in range(len(h))]))

    def table_by_variable(self):
        if not self._need_results(): return
        d = D.SeriesDialog(self, self.result, "variable")
        if d.exec() != QDialog.Accepted: return
        kind, _, var = d.a.pick(); names = self.result.node_names if kind == "Nodes" else self.result.link_names; h = self._hours()
        cols = [self._vals(kind, n, var) for n in names]
        self._show_window(f"Table — {var}", make_table(["Hours"] + list(names), [[h[i]] + [c[i] for c in cols] for i in range(len(h))]))

    def report_stats(self):
        if not self._need_results(): return
        d = D.SeriesDialog(self, self.result, "stats")
        if d.exec() != QDialog.Accepted: return
        kind, names, var = d.a.pick(); h = self._hours(); rows = []
        for n in names:
            y = self._vals(kind, n, var); imax = max(range(len(y)), key=lambda i: y[i])
            vol = sum((abs(y[i]) + abs(y[i + 1])) / 2 * (h[i + 1] - h[i]) * 3600 for i in range(len(y) - 1)) if var == "Flow" and self._flow_unit() == "CMS" else ""
            rows.append([n, max(y), h[imax], min(y), sum(y) / len(y), vol])
        self._show_window(f"Statistics — {var}", make_table(["Object", "Max", "Time of max (h)", "Min", "Mean", "Volume (m³)"], rows))

    # ------------------------------------------------------------------ Tools
    def program_options(self):
        d = D.ProgramOptionsDialog(self, self.cfg)
        if d.exec() == QDialog.Accepted:
            self.cfg.update(d.values()); self.net_view.aperture_px = self.cfg["aperture"]; self._save_cfg(); self._refresh_status_buttons()

    def map_options(self):
        d = D.MapOptionsDialog(self, self.net_view)
        if d.exec() == QDialog.Accepted: d.apply()

    def configure_tools(self):
        d = D.ConfigureToolsDialog(self, self.tools)
        if d.exec() == QDialog.Accepted: self.tools = d.values(); self._save_cfg(); self._fill_tools()

    def _fill_tools(self):
        m = self.m_tools
        for a in getattr(self, "_tool_actions", []): m.removeAction(a)
        self._tool_actions = []
        for name, cmd in self.tools:
            a = QAction(name, self); a.triggered.connect(lambda _=False, c=cmd: self.run_tool(c)); m.addAction(a); self._tool_actions.append(a)

    def run_tool(self, cmd):
        if self.inp is not None and (self.dirty or not self.inp_path) and not self._ensure_saved(): return
        parts = [x.replace("{inp}", self.inp_path).replace("{rpt}", self._rpt_path()) for x in shlex.split(cmd, posix=(os.name != "nt"))]
        if not QProcess.startDetached(parts[0], parts[1:]): QMessageBox.warning(self, "Tool", f"Could not start: {cmd}")

    # ------------------------------------------------------------------ Window
    def win_tile(self):
        ws = [w for w in self.report_windows if w.isVisible()]
        if not ws: return
        scr = self.screen().availableGeometry(); n = len(ws); cols = 2 if n > 1 else 1; rows = (n + cols - 1) // cols
        for i, w in enumerate(ws): w.setGeometry(scr.x() + (i % cols) * scr.width() // cols, scr.y() + (i // cols) * scr.height() // rows, scr.width() // cols - 8, scr.height() // rows - 30)

    def win_cascade(self):
        scr = self.screen().availableGeometry()
        for i, w in enumerate([w for w in self.report_windows if w.isVisible()]): w.setGeometry(scr.x() + 40 + 30 * i, scr.y() + 60 + 30 * i, 760, 500); w.raise_()

    def win_close_all(self):
        for w in list(self.report_windows): w.close()

    def _fill_windows(self):
        for a in self._win_actions: self.m_window.removeAction(a)
        self._win_actions = []
        for w in self.report_windows:
            a = QAction(w.windowTitle(), self); a.triggered.connect(lambda _=False, w=w: (w.show(), w.raise_())); self.m_window.addAction(a); self._win_actions.append(a)

    # ------------------------------------------------------------------ Help
    def open_help(self, name):
        cands = ([self.cfg.get("help_dir", "")] if self.cfg.get("help_dir") else []) + _roots() + [r"C:\Program Files\EPA SWMM 5.2.4 (64-bit)", r"C:\Program Files (x86)\EPA SWMM 5.2.4"]
        for d in cands:
            p = os.path.join(d, name)
            if d and os.path.exists(p):
                if sys.platform == "win32": os.startfile(p)  # noqa
                else: QDesktopServices.openUrl(QUrl.fromLocalFile(p))
                return
        QMessageBox.information(self, "Help", f"{name} not found. Set the help folder in Tools → Program Preferences (copy the EPA SWMM help files there).")

    def how_do_i(self):
        QMessageBox.information(self, "How Do I…", (
            "Draw a network:  2D Network tab → Edit toolbar → + Channel, click points. Esc/right-click stops.\n"
            "Edit properties:  Select tool, double-click a node/channel (or double-click a row in the Node/Link tables).\n"
            "Move / delete:  Move and Delete tools; Ctrl+Z undoes.\n"
            "Group changes:  Edit → Select Region (drag) or Select All → Edit → Group Edit.\n"
            "Rainfall:  Project → Design Rainfall.   Options:  Project → Simulation Options.\n"
            "Run:  F5 (saves the .inp first).   Results:  Report menu, or View → Legends to color the map.\n"
            "Backdrop:  View → Backdrop → Load DXF (snap works on it).   Scale/snap:  Map toolbar, F3 toggles snap."))

    def help_units(self): self._show_window("Units of Measurement", make_text(D.UNITS_TEXT))

    def about(self):
        QMessageBox.about(self, "About SWMM Studio", "SWMM Studio — drainage design front-end.\nSolver: EPA SWMM 5.2.4 (public domain, US EPA).\nMenu layout follows the EPA SWMM 5.2 user interface.")
