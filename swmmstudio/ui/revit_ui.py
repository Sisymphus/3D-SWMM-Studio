"""Tampilan ala Autodesk Revit: Ribbon bertab, Quick Access Toolbar, Project Browser (kiri), Properties palette (kanan), status/view bar."""
from __future__ import annotations
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QAction
from PySide6.QtWidgets import (QWidget, QTabWidget, QToolButton, QHBoxLayout, QVBoxLayout, QGridLayout, QLabel, QFrame, QTreeWidget, QTreeWidgetItem,
                               QDockWidget, QScrollArea, QFormLayout, QDoubleSpinBox, QComboBox, QPushButton, QLineEdit, QMenu, QSizePolicy, QApplication)
from ..core import edit

ACCENT = "#1f6fb4"
QSS = f"""
QMainWindow, QDialog {{ background: #f3f4f6; }}
QWidget {{ font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 9pt; color: #1f2328; }}
QToolTip {{ background: #ffffe1; color: #000000; border: 1px solid #888; }}
QMenuBar, QMenu {{ background: #ffffff; color: #1f2328; }}
QMenu::item:selected, QMenuBar::item:selected {{ background: #cfe2f6; color: #000000; }}
QMenu::item:disabled {{ color: #9aa0a8; }}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QListWidget, QTableWidget, QTreeWidget {{ background: #ffffff; color: #1f2328; selection-background-color: #1f6fb4; selection-color: #ffffff; }}
QComboBox QAbstractItemView {{ background: #ffffff; color: #1f2328; selection-background-color: #1f6fb4; selection-color: #ffffff; }}
QHeaderView::section {{ background: #e9ebef; color: #1f2328; padding: 3px 6px; border: 1px solid #d0d3d8; }}
QPushButton {{ background: #eceef1; color: #1f2328; border: 1px solid #b9bec6; border-radius: 2px; padding: 4px 12px; }}
QPushButton:hover {{ background: #e0ecf8; border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #9aa0a8; }}
QCheckBox, QRadioButton, QLabel, QGroupBox {{ color: #1f2328; }}
QToolButton {{ color: #1f2328; }}
QTabBar::tab {{ color: #1f2328; }}
QScrollArea {{ background: transparent; border: none; }}
#quick {{ background: #ffffff; border-bottom: 1px solid #d0d3d8; }}
#quick QToolButton {{ border: none; padding: 3px 5px; background: transparent; }}
#quick QToolButton:hover {{ background: #e5eef8; }}
#appBtn {{ background: {ACCENT}; color: white; font-weight: bold; padding: 4px 18px; border: none; }}
#appBtn:hover {{ background: #2a80cc; }}
#ribbonTabs::pane {{ border: none; border-top: 1px solid #c9ccd1; background: #f7f8fa; }}
#ribbonTabs QTabBar::tab {{ padding: 5px 14px; background: transparent; color: #333; border: none; border-top: 2px solid transparent; }}
#ribbonTabs QTabBar::tab:selected {{ background: #f7f8fa; border-top: 2px solid {ACCENT}; color: #000; }}
#ribbonTabs QScrollArea, #ribbonTabs QScrollArea > QWidget > QWidget {{ background: #f7f8fa; }}
#ribbonTabs QTabBar::tab:hover:!selected {{ background: #e5eef8; }}
#panelTitle {{ color: #555; font-size: 8pt; padding: 1px 0 2px 0; }}
#panelSep {{ background: #d0d3d8; max-width: 1px; min-width: 1px; }}
#ribbonTabs QToolButton {{ border: 1px solid transparent; border-radius: 2px; padding: 2px 4px; background: transparent; }}
#ribbonTabs QToolButton:hover {{ background: #e5eef8; border: 1px solid #b7cbe0; }}
#ribbonTabs QToolButton:checked {{ background: #cfe2f6; border: 1px solid {ACCENT}; }}
#ribbonTabs QToolButton::menu-indicator {{ image: none; }}
QDockWidget::title {{ background: #e9ebef; padding: 4px 6px; border-bottom: 1px solid #c9ccd1; font-weight: bold; }}
QTreeWidget {{ background: white; border: none; }}
QTabWidget#views::pane {{ border-top: 1px solid #c9ccd1; }}
QTabWidget#views QTabBar::tab {{ padding: 4px 12px; background: #e9ebef; border: 1px solid #c9ccd1; border-bottom: none; margin-right: 1px; }}
QTabWidget#views QTabBar::tab:selected {{ background: white; border-top: 2px solid {ACCENT}; }}
QStatusBar {{ background: #e9ebef; }}
"""


def make_icon(glyph: str, color: str = ACCENT, size: int = 32) -> QIcon:
    pm = QPixmap(size, size); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawRoundedRect(2, 2, size - 4, size - 4, 6, 6)
    p.setPen(QColor("white")); f = QFont("Sans", int(size * (0.30 if len(glyph) > 2 else 0.38 if len(glyph) > 1 else 0.48)), QFont.Bold); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, glyph); p.end(); return QIcon(pm)


REG = []     # semua tombol besar ribbon: dict(tab, panel, text, btn, key) -> dipakai shortcut & command palette


class Panel(QWidget):
    """Satu panel ribbon: grid tombol + judul di bawah."""
    def __init__(self, title):
        super().__init__(); self.title = title; self.items = []; v = QVBoxLayout(self); v.setContentsMargins(6, 4, 6, 0); v.setSpacing(0)
        self.row = QHBoxLayout(); self.row.setSpacing(2); v.addLayout(self.row, 1)
        t = QLabel(title); t.setObjectName("panelTitle"); t.setAlignment(Qt.AlignHCenter); v.addWidget(t)

    def big(self, text, glyph, fn, color=ACCENT, tip="", checkable=False, group=None):
        b = QToolButton(); b.setText(text); b.setIcon(make_icon(glyph, color)); b.setIconSize(QSize(32, 32)); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setMinimumWidth(max(58, max(b.fontMetrics().horizontalAdvance(t) for t in (text.split(chr(10)) or [text])) + 18)); b.setToolTip(tip or text); b.setCheckable(checkable)
        if callable(fn): (b.toggled if checkable else b.clicked).connect(lambda *a, fn=fn: fn(*(a[:1] if checkable else ())))
        if group is not None: group.addButton(b)
        e = dict(tab=None, panel=self.title, text=text.replace("\n", " "), btn=b, key=None, tip=tip or text.replace("\n", " ")); self.items.append(e); REG.append(e)
        self.row.addWidget(b); return b

    def stack(self, items):
        """kolom tombol kecil (ikon + teks di samping)."""
        col = QVBoxLayout(); col.setSpacing(0); w = QWidget(); w.setLayout(col); col.setContentsMargins(0, 0, 0, 0)
        for text, glyph, fn, color in items:
            b = QToolButton(); b.setText(text); b.setIcon(make_icon(glyph, color, 20)); b.setIconSize(QSize(16, 16)); b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); b.clicked.connect(lambda *_, fn=fn: fn()); col.addWidget(b)
        col.addStretch(); self.row.addWidget(w); return w


class Ribbon(QTabWidget):
    def __init__(self):
        super().__init__(); self.setObjectName("ribbonTabs"); self.setFixedHeight(136); self.pages = {}
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed); self.setMinimumWidth(0)
        self.collapsed = False; self.auto = False       # auto: ribbon terlipat otomatis, membuka sementara saat tab diklik lalu menutup lagi
        self.tabBarDoubleClicked.connect(lambda _i: self.set_collapsed(not self.collapsed, auto=False)); self.tabBarClicked.connect(self._tab_click)

    def set_collapsed(self, on: bool, auto=None):
        """Lipat ribbon jadi satu baris tab (klik 2x tab / tombol Ribbon / F11) supaya canvas lebih besar."""
        if auto is not None: self.auto = auto
        self.collapsed = on; self.setFixedHeight(self.tabBar().sizeHint().height() + 4 if on else 136)

    def _tab_click(self, _i):
        if self.collapsed: self.set_collapsed(False, auto=self.auto)

    def leaveEvent(self, e):
        if self.auto and not self.collapsed:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(700, lambda: self.set_collapsed(True) if (self.auto and not self.underMouse()) else None)
        super().leaveEvent(e)

    def add_tab(self, name, panels):
        page = QWidget(); h = QHBoxLayout(page); h.setContentsMargins(4, 2, 4, 0); h.setSpacing(0)
        for i, p in enumerate(panels):
            for e in getattr(p, "items", []): e["tab"] = name
            if i: s = QFrame(); s.setObjectName("panelSep"); h.addWidget(s)
            h.addWidget(p)
        h.addStretch()
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame); sa.setWidget(page)
        sa.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded); sa.setMinimumWidth(0)
        self.addTab(sa, name); self.pages[name] = page


# ------------------------------------------------------------------ Project Browser
class ProjectBrowser(QTreeWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; self.setHeaderHidden(True); self.setIndentation(14); self.setMinimumWidth(120)
        self.itemClicked.connect(self._click); self.itemDoubleClicked.connect(self._dbl)

    def refresh(self):
        w = self.win; exp = {self.topLevelItem(i).text(0): self.topLevelItem(i).isExpanded() for i in range(self.topLevelItemCount())}
        self.clear()
        def top(text, children=(), open_=True):
            it = QTreeWidgetItem([text]); f = it.font(0); f.setBold(True); it.setFont(0, f); self.addTopLevelItem(it)
            for c in children: it.addChild(c)
            it.setExpanded(exp.get(text, open_)); return it
        def leaf(text, kind, key=None):
            it = QTreeWidgetItem([text]); it.setData(0, Qt.UserRole, (kind, key if key is not None else text)); return it
        top("Views", [leaf("2D Network", "tab", w.net_panel), leaf("Road && Section".replace("&&", "&"), "tab", w.tabs.widget(5) if w.tabs.count() > 5 else None),
                      leaf("Results", "tab", w.t_res_n.parentWidget()), leaf("Report (.rpt)", "tab", w.rpt_text), leaf("Model check", "tab", w.t_audit.parentWidget())])
        top("Schedules", [leaf("Node schedule", "tab", w.t_nodes), leaf("Channel schedule", "tab", w.t_links)])
        if w.inp is not None:
            nodes = w.nodes
            for kind, label in (("JUNCTION", "Junctions"), ("OUTFALL", "Outfalls"), ("STORAGE", "Reservoirs")):
                names = [n for n, v in nodes.items() if v.kind == kind]
                top(f"{label} ({len(names)})", [leaf(n, "node") for n in names], open_=kind != "JUNCTION")
            byshape = {}
            for c in w.conduits.values(): byshape.setdefault(c.shape, []).append(c.name)
            top(f"Channels ({len(w.conduits)})", [self._grp(s, [leaf(n, "link") for n in ns]) for s, ns in sorted(byshape.items())], open_=False)
            subs = [r[0] for r in w.inp.rows("SUBCATCHMENTS")]
            top(f"Catchments ({len(subs)})", [leaf(n, "sub") for n in subs], open_=False)
        top("Reports", [leaf(x.windowTitle(), "win", x) for x in w.report_windows], open_=False)

    def _grp(self, text, kids):
        it = QTreeWidgetItem([f"{text} ({len(kids)})"])
        for k in kids: it.addChild(k)
        return it

    def _click(self, it, _c=0):
        d = it.data(0, Qt.UserRole)
        if not d: return
        kind, key = d; w = self.win
        if kind == "tab" and key is not None: w.tabs.setCurrentWidget(key)
        elif kind == "node": w.select_node(key)
        elif kind == "link": w.select_link(key)
        elif kind == "sub":
            poly = w.net_view.polys.get(key)
            if poly: w.tabs.setCurrentWidget(w.net_panel); w.net_view.goto(sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
        elif kind == "win": key.show(); key.raise_()

    def _dbl(self, it, _c=0):
        d = it.data(0, Qt.UserRole)
        if d and d[0] in ("node", "link"): self.win._open_item(d[0], d[1])


# ------------------------------------------------------------------ Properties palette
class PropertiesPalette(QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel(); self.head.setStyleSheet("background:#dfe3e8; padding:6px; font-weight:bold;"); v.addWidget(self.head)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded); self.body = QWidget(); self.body.setMinimumWidth(0); self.form = QVBoxLayout(self.body); self.form.setAlignment(Qt.AlignTop); self.form.setContentsMargins(0, 0, 6, 0)
        sc.setWidget(self.body); v.addWidget(sc, 1); self.btn = QPushButton("Apply"); self.btn.setStyleSheet(f"background:{ACCENT}; color:white; padding:5px; border:none;"); self.btn.clicked.connect(self._apply)
        v.addWidget(self.btn); self.setMinimumWidth(260); self.fields = {}; self.target = (None, None); self.refresh()

    def _group(self, title, rows):
        lab = QLabel(title); lab.setStyleSheet("background:#eef0f3; padding:3px 6px; font-weight:bold; color:#333;"); self.form.addWidget(lab)
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(8, 2, 4, 6); f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow); f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        w.setMinimumWidth(0); w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        for text, wd in rows:
            if isinstance(wd, QComboBox): wd.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); wd.setMinimumContentsLength(8)
            if isinstance(wd, QWidget): wd.setMinimumWidth(0)
            if isinstance(wd, QPushButton): wd.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            if not text: f.addRow(wd)
            else: f.addRow(text, wd)
        self.form.addWidget(w)

    @staticmethod
    def _ro(text):
        l = QLabel(str(text)); l.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if len(str(text)) > 34: l.setWordWrap(True); l.setMinimumHeight(l.fontMetrics().height() * (1 + len(str(text)) // 30) + 4)
        return l

    @staticmethod
    def _sp(v, lo=-1e6, hi=1e6, dec=3, step=0.1):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(step); s.setValue(v); s.setButtonSymbols(QDoubleSpinBox.NoButtons); s.setMinimumWidth(90); s.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); s.setAlignment(Qt.AlignRight); return s

    def refresh(self):
        while self.form.count():
            it = self.form.takeAt(0)
            wd = it.widget()
            if wd is not None: wd.hide(); wd.setParent(None); wd.deleteLater()
        self.fields = {}; w = self.win; self.target = (None, None); nn, ll = w._sel_sets() if hasattr(w, "_sel_sets") else (set(), set())
        r = w.result; self.btn.setVisible(False)
        if w.inp is not None and not nn and not ll and getattr(w.net_view, "sel_catch", None):
            self._catch_group(w.net_view.sel_catch); return
        if w.inp is None or (not nn and not ll):
            self.head.setText("Properties — Project")
            if w.inp is not None:
                self._group("Project", [("Flow units", self._ro(str(w.inp.option("FLOW_UNITS", "CMS")))), ("Routing", self._ro(str(w.inp.option("FLOW_ROUTING", "DYNWAVE")))),
                                       ("Offsets", self._ro(str(w.inp.option("LINK_OFFSETS", "DEPTH")))), ("Nodes", self._ro(len(w.nodes))), ("Channels", self._ro(len(w.conduits)))])
            else: self.form.addWidget(QLabel("No model.\nFile → New, Open, or Import CAD."))
            return
        if len(nn) + len(ll) > 1:
            self.head.setText(f"Properties — {len(nn)} nodes, {len(ll)} channels"); self.form.addWidget(QLabel("Several elements selected.\nUse Modify → Group Edit to change them together.")); return
        if nn:
            n = w.nodes[next(iter(nn))]; self.target = ("node", n.name); self.btn.setVisible(True)
            self.head.setText(f"{ {'JUNCTION': 'Junction', 'OUTFALL': 'Outfall', 'STORAGE': 'Reservoir'}[n.kind] }: {n.name}")
            si = edit.storage_info(w.inp, n.name) if n.kind == "STORAGE" else None
            f = self.fields; self._kind0 = n.kind; f["kind"] = QComboBox(); f["kind"].addItems(["Junction", "Outfall", "Reservoir"])
            f["kind"].setCurrentText({"JUNCTION": "Junction", "OUTFALL": "Outfall", "STORAGE": "Reservoir"}[n.kind])
            nl = edit._n_links(w.inp, n.name); self._group("Type", [("Node type", f["kind"]), ("Connected channels", self._ro(nl))])
            if si:
                f = self.fields; f["bed"], f["twl"] = self._sp(si["bed"]), self._sp(si["twl"]); f["area"] = self._sp(si["area"] or 0, 0, 1e8, 1, 50); f["area"].setEnabled(si["area"] is not None)
                self._group("Elevations", [("Bed elevation (m)", f["bed"]), ("Design TWL (m)", f["twl"])]); self._group("Dimensions", [("Surface area (m²)", f["area"]), ("Depth at TWL (m)", self._ro(f"{si['depth']:.3f}")), ("Volume (m³)", self._ro(f"{si['volume']:,.0f}" if si["volume"] else "—"))])
            else:
                f = self.fields; f["invert"], f["max_depth"] = self._sp(n.invert), self._sp(n.max_depth, 0, 100)
                self._group("Elevations", [("Invert (m)", f["invert"]), ("Rim = invert + depth (m)", self._ro(f"{n.invert + n.max_depth:.3f}"))])
                if n.kind != "OUTFALL": self._group("Dimensions", [("Max depth (m)", f["max_depth"])])
            if n.kind == "JUNCTION":
                ji = edit.junction_info(w.inp, n.name) or dict(init_depth=0, surcharge=0, ponded=0)
                f["init_depth"], f["surcharge"], f["ponded"] = self._sp(ji["init_depth"], 0, 100), self._sp(ji["surcharge"], 0, 100), self._sp(ji["ponded"], 0, 1e7, 1, 10)
                self._group("Junction profile", [("Initial depth (m)", f["init_depth"]), ("Surcharge depth (m)", f["surcharge"]), ("Ponded area (m²)", f["ponded"])])
            elif n.kind == "OUTFALL":
                oi = edit.outfall_info(w.inp, n.name) or dict(type="FREE", stage="", gated="NO")
                f["ot_type"] = QComboBox(); items = list(edit.OUTFALL_TYPES) + ([oi["type"]] if oi["type"] not in edit.OUTFALL_TYPES else []); f["ot_type"].addItems(items); f["ot_type"].setCurrentText(oi["type"])
                try: stg = float(oi["stage"])
                except ValueError: stg = n.invert
                f["ot_stage"] = self._sp(stg); f["ot_stage"].setEnabled(oi["type"] == "FIXED")
                f["ot_type"].currentTextChanged.connect(lambda t, sp=f["ot_stage"]: sp.setEnabled(t == "FIXED"))
                f["ot_gated"] = QComboBox(); f["ot_gated"].addItems(["NO", "YES"]); f["ot_gated"].setCurrentText(oi["gated"] if oi["gated"] in ("NO", "YES") else "NO")
                self._group("Outfall profile", [("Boundary type", f["ot_type"]), ("Fixed stage (m)", f["ot_stage"]), ("Flap gate", f["ot_gated"])])
                if nl != 1: self.form.addWidget(QLabel(f"⚠ an outfall must have exactly 1 channel (now {nl})"))
            ii = edit.inflow_info(w.inp, n.name); f["inflow"] = self._sp(ii["baseline"], -1e6, 1e6, 4, 0.1)
            f["inflow_ts"] = QComboBox(); f["inflow_ts"].addItems([""] + edit.timeseries_names(w.inp)); f["inflow_ts"].setCurrentText(ii["tseries"])
            self._group("Inflow (external)", [(f"Constant ({w.inp.option('FLOW_UNITS', 'CMS')})", f["inflow"]), ("Time series", f["inflow_ts"])])
            self._comp_group(n.name)
            gz = w.road.ground.get(n.name, n.invert + n.max_depth); f["ground"] = self._sp(gz, -1e5, 1e5, 3, 0.1)
            bg = QPushButton("Set ground elevation"); bg.clicked.connect(lambda: w.set_node_ground(n.name, f["ground"].value()))
            self._group("Ground (top reference)", [("Ground / road EL (m)", f["ground"]), ("", bg), ("", self._ro("Used for the channel top and precast ADD / CUT"))])
            self._node_channels_group(n.name)
            f["x"], f["y"] = self._sp(n.x, dec=3, step=1), self._sp(n.y, dec=3, step=1); self._group("Location", [("X (m)", f["x"]), ("Y (m)", f["y"])])
            if r is not None and n.name in r.node_names:
                i = r.node_names.index(n.name); self._group("Results", [("Max depth (m)", self._ro(f"{r.node_depth_max[i]:.3f}")), ("Max HGL (m)", self._ro(f"{r.node_head_max[i]:.3f}")), ("Max overflow", self._ro(f"{r.node_overflow_max[i]:.4f}"))])
        else:
            c = w.conduits.get(next(iter(ll)))
            if c is None: self.head.setText(f"Properties — {next(iter(ll))}"); self.form.addWidget(QLabel("Orifice/weir/pump: edit in the .inp.")); return
            self.target = ("link", c.name); self.btn.setVisible(True); self.head.setText(f"Channel: {c.name}   ({c.from_node} → {c.to_node})")
            f = self.fields; f["shape"] = QComboBox(); f["shape"].addItems(edit.SHAPES); f["shape"].setCurrentText(c.shape if c.shape in edit.SHAPES else "RECT_OPEN")
            for k, val, lo in (("depth", c.depth, .05), ("width", c.width, .05), ("talud", c.side_slopes[0] or 1.0, 0), ("length", c.length, .1), ("n", c.roughness, .005), ("in_offset", c.in_offset, 0), ("out_offset", c.out_offset, 0)):
                f[k] = self._sp(val, lo, 1e6, 4 if k == "n" else 3)
            up, dn = w.nodes.get(c.from_node), w.nodes.get(c.to_node)
            sl = ((up.invert + c.in_offset) - (dn.invert + c.out_offset)) / c.length * 100 if up and dn and c.length else 0.0
            self._group("Section", [("Shape", f["shape"]), ("Height / diameter (m)", f["depth"]), ("Bottom width (m)", f["width"]), ("Side slope H:V", f["talud"])])
            bu, bd, tu, td = edit.link_tops(w.inp, c.name)
            rows = [("Length (m)", f["length"]), ("Bed EL upstream (m)", self._ro(f"{bu:.3f}   = junction {c.from_node}")), ("Bed EL downstream (m)", self._ro(f"{bd:.3f}   = junction {c.to_node}")), ("Slope (%)", self._ro(f"{sl:.3f}"))]
            if abs(c.in_offset) + abs(c.out_offset) > 1e-9:
                bc = QPushButton(f"Bed is {c.in_offset:.2f} / {c.out_offset:.2f} m off the junctions — connect"); bc.setStyleSheet("color:#b00020;"); bc.clicked.connect(lambda: w.connect_bed_one(c.name)); rows.append(("", bc))
            self._group("Constraints", rows)
            self._group("Material", [("Manning n", f["n"])])
            self._family_group(c); self._top_group(c); self._precast_group(c); self._comp_group(c.name)
            if r is not None and c.name in r.link_names:
                i = r.link_names.index(c.name); qf = r.link_fullflow[i]
                self._group("Results", [("Max flow", self._ro(f"{r.link_flow_max[i]:.4f}")), ("Full flow", self._ro(f"{qf:.4f}")), ("Q / Qfull", self._ro(f"{r.link_flow_max[i] / qf:.2f}" if qf else "—")), ("Max velocity (m/s)", self._ro(f"{r.link_vel_max[i]:.2f}"))])

    def _comp_group(self, name):
        """Komponen desain yang menempel pada node / saluran terpilih + tombol tambah."""
        from ..core import components as CP
        w = self.win; isl = name in w.conduits; here = CP.of_element(w.road.components, name); rows = []
        for c in here:
            b = QPushButton(f"{c.id}  {CP.KINDS[c.kind].split(' (')[0]}" + (f" @ {c.station:.1f} m" if c.host == "link" and c.kind == "bak" else "")); b.setStyleSheet("text-align:left; padding:3px;"); b.clicked.connect(lambda _=False, cid=c.id: w.component_edit(cid)); rows.append(("", b))
        if not here: rows.append(("", QLabel("none")))
        kinds = [k for k in CP.KINDS if ("link" if isl else "node") in CP.HOSTS[k]]
        for k in kinds:
            b = QPushButton("+ " + CP.KINDS[k].split(" (")[0]); b.clicked.connect(lambda _=False, k=k: w.component_add(k, host="link" if isl else "node", name=name)); rows.append(("", b))
        self._group("Design components", rows)

    def _catch_group(self, name):
        """Properties of a clicked catchment: area, parameters, where it drains, and simulated discharge/volume."""
        from ..core import catchinfo as CI
        w = self.win; d = CI.info(w.inp, w.rpt_text.toPlainText() if w.result is not None else None, name)
        if not d: self.head.setText("Properties — Catchment"); return
        self.head.setText(f"Catchment: {d['name']}")
        rows = [("Area (ha)", self._ro(f"{d['area_ha']:.4f}  ({d['area_ha'] * 10000:,.0f} m²)"))]
        if d["poly_ha"] is not None: rows.append(("Polygon area (ha)", self._ro(f"{d['poly_ha']:.4f}")))
        rows += [("Impervious (%)", self._ro(f"{d['imperv']:g}")), ("Flow width (m)", self._ro(f"{d['width']:.1f}")), ("Slope (%)", self._ro(f"{d['slope']:g}")), ("Rain gage", self._ro(d["gage"]))]
        self._group("Catchment", rows)
        self._group("Drains to", [(f"{sub}", self._ro(f"{node}  ({f * 100:.0f}%)")) for sub, node, f in d["targets"]])
        res = w.result
        if res is not None:
            fl = []
            for sub, node, f in d["targets"]:
                for lk, c in w.conduits.items():
                    if (c.from_node == node or c.to_node == node) and lk in res.link_names: fl.append((f"{lk}  ({'out of' if c.from_node == node else 'into'} {node})", self._ro(f"{res.max_flow(lk):.3f} m³/s")))
            if fl: self._group("Peak flow in the channels at the entry point", fl[:12])
        R = d["results"]
        if R:
            rr = [("Rain (mm)", self._ro(f"{R['precip_mm']:.1f}")), ("Runoff depth (mm)", self._ro(f"{R['runoff_mm']:.1f}")), ("Runoff coefficient", self._ro(f"{R['coeff']:.2f}")),
                  ("Peak discharge (m³/s)", self._ro(f"{R['peak']:.3f}")), ("Runoff volume (m³)", self._ro(f"{R['vol_m3']:,.0f}"))]
            if len(d["members"]) > 1: rr += [(f"  {m}", self._ro(f"{p['peak']:.3f} m³/s, {p['vol_m3']:,.0f} m³")) for m, p in R["parts"].items()]
            self._group("Results (last run)", rr)
        else: self._group("Results", [("", self._ro("Run the simulation (F5) to see discharge and volume."))])
        b1 = QPushButton("Link to node / channel…"); b1.clicked.connect(lambda: w._tool("catchlink"))
        b2 = QPushButton("Split flow by percent…"); b2.clicked.connect(lambda: w.catchment_connect(d["name"]))
        b3 = QPushButton("Split polygon (cut line)"); b3.clicked.connect(lambda: w._tool("catchsplit"))
        self._group("Edit", [("", b1), ("", b2), ("", b3)])

    def _node_channels_group(self, node):
        """Revit-style: bed + top EL tiap saluran di node ini; edit top langsung, match elevasi."""
        w = self.win; ch = edit.node_channels(w.inp, node)
        if not ch: return
        rows = []
        for n_, end, bed, top in ch:
            sp = self._sp(top, -1e5, 1e5, 3, 0.05); sp.setToolTip(f"Top EL of {n_} at {node}")
            sp.editingFinished.connect(lambda n_=n_, sp=sp: w.node_set_top(node, n_, sp.value()))
            rows.append((f"{n_} ({'start' if end == 'up' else 'end'}) top", sp)); rows.append(("   bed EL (m)", self._ro(f"{bed:.3f}   h = {top - bed:.3f}")))
        mt = QComboBox(); mt.addItem("Highest top", "max"); mt.addItem("Lowest top", "min"); [mt.addItem(f"Same as {n_}", n_) for n_, *_ in ch]
        b1 = QPushButton("Match tops at this node"); b1.clicked.connect(lambda: w.node_match_tops(node, mt.currentData()))
        others = QComboBox(); others.addItem("(choose node)", ""); [others.addItem(k, k) for k in sorted(w.inp.nodes()) if k != node]
        b2 = QPushButton("Match bed to the node above"); b2.clicked.connect(lambda: w.node_match_bed(others.currentData(), node))
        sl = self._sp(0.2, -100, 100, 3, 0.05); b3 = QPushButton("Set that node's bed by slope (%) from here"); b3.clicked.connect(lambda: w.node_slope_to(node, others.currentData(), sl.value()))
        rows += [("Match to", mt), ("", b1), ("Other node", others), ("", b2), ("Slope (%)", sl), ("", b3)]
        self._group("Channels at this node (bed / top EL)", rows)

    def _family_group(self, c):
        """Type Selector ala Revit: pilih type Channel / Raise / Phase untuk saluran ini."""
        from ..core import families as FM
        w = self.win; fo = w.road.fam_of.get(c.name, {}); cbs = {}
        for cat in ("Channel", "Raise"):
            cb = QComboBox(); cb.addItem("(none)", ""); [cb.addItem(n, n) for n in FM.names(w.road, cat)]; cb.setCurrentIndex(max(0, cb.findData(fo.get(cat, "")))); cbs[cat] = cb
        ph = QComboBox(); [ph.addItem(x) for x in ("New", "Existing", "Demolished")]; ph.setCurrentText(fo.get("Phase", "New"))
        def go():
            from .family_dialog import FamilyDialog
            d = FamilyDialog.__new__(FamilyDialog); d.win = w; w.road.fam_of.setdefault(c.name, {})["Phase"] = ph.currentText()
            if cbs["Channel"].currentData(): FM.assign(w.road, "Channel", cbs["Channel"].currentData(), [c.name])
            if cbs["Raise"].currentData(): FM.assign(w.road, "Raise", cbs["Raise"].currentData(), [c.name]); FamilyDialog._raise(d, [c.name], cbs["Raise"].currentData())
            w.dirty = True; self.refresh()
        b = QPushButton("Apply types"); b.clicked.connect(go)
        self._group("Family types (Type Selector)", [("Channel type", cbs["Channel"]), ("Raise type", cbs["Raise"]), ("Phase", ph), ("", b)])

    def _top_group(self, c):
        """Seperti 'top constraint' di Revit: tinggi bibir dinding = referensi (jalan / rim node / absolut) + lebihan."""
        from ..core import quantities as Q
        w = self.win; f = self.fields; rule = w.road.top_rules.get(c.name, ("road", 0.15, 0.0)); rep = Q.top_report(w.inp, w.road, c, w.nodes)
        f["top_mode"] = QComboBox(); [f["top_mode"].addItem(t, k) for k, t in Q.MODES.items()]; f["top_mode"].setCurrentIndex(max(0, list(Q.MODES).index(rule[0]) if rule[0] in Q.MODES else 0))
        f["top_extra"] = self._sp(rule[1], -50, 50, 3, 0.05); f["top_abs"] = self._sp(rule[2], -1e5, 1e5, 3, 0.1)
        bu, bd, tu, td = edit.link_tops(w.inp, c.name)
        f["top_up"], f["top_dn"] = self._sp(tu, -1e5, 1e5, 3, 0.05), self._sp(td, -1e5, 1e5, 3, 0.05)
        bt = QPushButton("Set top to these elevations"); bt.clicked.connect(lambda: w.set_top_elev(c.name, f["top_up"].value(), f["top_dn"].value()))
        be = QPushButton("Edit profile (size, wall, rebar, joints)…"); be.clicked.connect(lambda: w.section_editor(c.name))
        self._group("Elevations", [("Bed EL up / down (m)", self._ro(f"{bu:.3f} / {bd:.3f}")), ("Top EL upstream (m)", f["top_up"]), ("Top EL downstream (m)", f["top_dn"]), ("", bt),
                                   ("", self._ro("Bed = junction invert. Type the top EL, or edit bed and top for every channel at the node (select the node).")), ("", be)])
        rows = [("Reference", f["top_mode"]), ("Top above reference (m)", f["top_extra"]), ("Absolute elevation (m)", f["top_abs"])]
        if rep:
            rows += [("Wall top up / down (m)", self._ro(f"{rep['top_up']:.3f} / {rep['top_dn']:.3f}")),
                     (f"Above {'road' if rep['mode'] == 'road' else 'node rim'} up / down (m)", self._ro(f"{rep['above_up']:+.3f} / {rep['above_dn']:+.3f}"))]
            if rep["mode"] != "road": rows.append(("", self._ro("(no road placement: node rim used)")))
        opt = Q.top_options(w.inp, w.road, c, w.nodes, rule[1], rule[2] if rule[0] == "abs" else None)
        if opt:
            rows += [("FLAT road: top (m)", self._ro(f"{opt['flat_top']:.3f}")), ("   wall height up / down (m)", self._ro(f"{opt['flat_h_up']:.3f} / {opt['flat_h_dn']:.3f}")),
                     ("SLOPED road: top up / down (m)", self._ro(f"{opt['sloped_top_up']:.3f} / {opt['sloped_top_dn']:.3f}")), ("   wall height up / down (m)", self._ro(f"{opt['sloped_h_up']:.3f} / {opt['sloped_h_dn']:.3f}"))]
            b1 = QPushButton("Apply FLAT-road top"); b1.clicked.connect(lambda: w.fit_top_dialog_apply(c.name, "abs", f["top_extra"].value(), opt["flat_ref"]))
            b2 = QPushButton("Apply SLOPED-road top"); b2.clicked.connect(lambda: w.fit_top_dialog_apply(c.name, "road", f["top_extra"].value(), 0.0)); rows += [("", b1), ("", b2)]
        b = QPushButton("Set wall height to this top"); b.clicked.connect(lambda: w.fit_top_dialog_apply(c.name, f["top_mode"].currentData(), f["top_extra"].value(), f["top_abs"].value())); rows.append(("", b))
        self._group("Auto top from road / ground (optional)", rows)
        for k in ("top_mode", "top_extra", "top_abs"): f.pop(k, None) if False else None

    def _precast_group(self, c):
        """Precast unit, tinggi kebutuhan, TAMBAH dan DIPOTONG untuk saluran terpilih."""
        from ..core import precast as PC
        w = self.win
        try: r = next((x for x in PC.fit_table(w.inp, w.road, 0.15) if x["name"] == c.name), None)
        except Exception: r = None
        if r is None: return
        rows = [("Unit", self._ro(f"{r['units']} x {r['type']}  ({r['width']:g} x {r['hp']:g} m)")), ("Required height (m)", self._ro(f"{r['h_req']:.3f}"))]
        rows.append(("ADD above the unit (m)", self._ro(f"{r['add']:.3f}"))); rows.append(("CUT from the unit (m)", self._ro(f"{r['cut']:.3f}")))
        if r["proud"] > 0.01: rows.append(("Wall proud of ground (m)", self._ro(f"{r['proud']:.3f}")))
        rows.append(("Top EL (m)", self._ro(f"{r['top']:.3f}   ({r['mode']})")))
        if r["note"]: rows.append(("", self._ro(r["note"])))
        self._group("Precast (top = ground + 0.15 m)", rows)

    def _apply(self):
        kind, name = self.target; v = {k: (wd.currentText() if isinstance(wd, QComboBox) else wd.value()) for k, wd in self.fields.items()}
        if kind == "node": self.win._apply_node_values(name, v)
        elif kind == "link": self.win._apply_link_values(name, v)


# ------------------------------------------------------------------ rakit semua ke MainWindow
class RevitUI:
    def build_revit_ui(self):
        from .theme import apply_theme
        apply_theme(); QApplication.instance().setStyleSheet(QSS)
        self.setMinimumSize(820, 520); self.setWindowFlag(Qt.WindowMinMaxButtonsHint, True); self.setWindowFlag(Qt.WindowCloseButtonHint, True)
        # ----- quick access toolbar
        q = QWidget(); q.setObjectName("quick"); h = QHBoxLayout(q); h.setContentsMargins(4, 2, 8, 2)
        app = QToolButton(); app.setObjectName("appBtn"); app.setText("File"); app.setPopupMode(QToolButton.InstantPopup); app.setStyleSheet(f"background:{ACCENT}; color:white; font-weight:bold; padding:4px 16px;")
        app.setMenu(self.menuBar().actions()[0].menu()); h.addWidget(app)
        for glyph, tip, fn in (("💾", "Save (Ctrl+S)", self.save_current), ("↶", "Undo (Ctrl+Z)", self.undo), ("↷", "Redo (Ctrl+Y)", self.redo), ("▶", "Run simulation (F5)", self.run)):
            b = QToolButton(); b.setText(glyph); b.setToolTip(tip); b.clicked.connect(lambda *_, fn=fn: fn()); h.addWidget(b)
        self.lbl_title = QLabel(); self.lbl_title.setStyleSheet("color:#444; padding-left:14px;"); h.addWidget(self.lbl_title); h.addStretch()
        # ----- ribbon
        R = Ribbon(); self.ribbon = R; tg = self.net_panel.grp   # tombol alat gambar ikut grup radio panel peta
        def P(title): return Panel(title)
        T = lambda key: (lambda *_: self._tool(key))
        # Modify
        p1 = P("Select"); p1.big("Select", "↖", T("select"), tip="Select / double-click to edit"); p1.big("Region", "▭", T("region"), tip="Drag a rectangle to select"); p1.big("Pan", "✋", T("pan"))
        p2 = P("Modify"); p2.big("Properties", "P", self.props_selected, "#5b6b7c"); p2.big("Move", "✥", T("move"), "#2e7d32"); p2.big("Delete", "✕", T("delete"), "#c62828"); p2.big("Reverse", "⇄", self.reverse_selected, "#5b6b7c"); p2.big("Orient downhill", "↘", self.orient_downhill, "#c62828"); p2.big("Connect beds", "⎯", self.connect_beds_all, "#2e7d32")
        p3 = P("Group"); p3.big("Select all", "∀", self.select_all, "#5b6b7c"); p3.big("Group edit", "GE", self.group_edit, "#2e7d32"); p3.big("Group delete", "GD", self.group_delete, "#c62828")
        p4 = P("History"); p4.stack([("Undo", "↶", self.undo, "#5b6b7c"), ("Redo", "↷", self.redo, "#5b6b7c"), ("History", "≡", self.history_menu, "#5b6b7c"), ("Copy map", "C", self.copy_map, "#5b6b7c")])
        R.add_tab("Modify", [p1, p2, p3, p4])
        # Drainage
        d1 = P("Nodes"); d1.big("Junction", "J", T("junction"), "#1565c0"); d1.big("Outfall", "OF", T("outfall"), "#c62828"); d1.big("Reservoir", "R", T("storage"), "#00838f")
        d2 = P("Conveyance"); d2.big("Channel", "→", T("link"), "#1565c0", "Draw channels: click start, then end points")
        d3 = P("Catchment"); d3.big("Catchment", "▱", T("catchment"), "#2e7d32"); d3.big("Link\ncatchment", "→●", T("catchlink"), "#2e7d32", "Click a catchment, then click the node or channel point where its water enters the network (no dialog). Shift+click = add another direction (equal split)"); d3.big("Split\ncatchment", "✂", T("catchsplit"), "#2e7d32", "Cut a catchment polygon into parts: click point A then point B (cut line)"); d3.big("Divide\ninto N…", "÷", lambda *_: self.catchment_divide_n(), "#2e7d32", "Divide a catchment into N equal-area parts"); d3.big("Split flow…", "%", lambda *_: self.catchment_connect(), "#2e7d32", "Dialog: choose targets and the percentage of each direction (also: double-click the green dot on the map)")
        d4 = P("Settings"); d4.big("Defaults", "⚙", self.defaults_dialog, "#5b6b7c"); d4.big("Rainfall", "☂", self.rain_dialog, "#1565c0")
        d5 = P("Structures (manual)"); K_ = lambda k: (lambda *_: self.component_add(k))
        d5.big("Control\nbox", "BK", K_("bak"), "#37474f", "Add a control box (bak kontrol) on a node or on a channel at a station"); d5.big("Drop", "TJ", K_("drop"), "#ef6c00", "Drop structure (terjunan) at the downstream end of a channel")
        d5.big("Stepped\nchannel", "TG", K_("steps"), "#ef6c00", "Stepped channel (tangga saluran): n steps x riser"); d5.big("Culvert", "GG", K_("culvert"), "#6a1b9a", "Culvert (gorong-gorong) with headwalls")
        d5.big("Inlet /\ngrating", "IN", K_("inlet"), "#00838f", "Street inlet with grating on a node"); d5.big("Manage\ncomponents", "≣", lambda *_: self.components_manager(), "#5b6b7c", "List / edit / delete all components, schedule + quantities")
        d6 = P("Automatic design"); d6.big("Auto-\ndesign", "AD", self.auto_design_dialog, "#2e7d32", "Connect dead ends, fix slopes, size sections, add drops/steps/control boxes; the result stays editable")
        d6.big("Auto-build\nfrom CAD", "CAD", self.import_cad, "#6a1b9a", "Import a DXF: nodes, channels and catchments are built automatically")
        d6.big("Renumber\njunctions", "123", self.renumber_junctions, "#5b6b7c", "Tidy junction numbers: J1, J2, ... from the outfalls upstream; RI_n / RO_n for reservoir in/out"); d6.big("Design\ninverts", "IL", self.design_inverts_dialog, "#2e7d32", "Redesign all inverts from the outfalls (locked) with slopes of 0.2-0.3 %"); d6.big("Precast\nauto-size", "U", self.precast_autosize, "#2e7d32", "Choose precast units (U80-U300, parallel if needed) from the last run; wall height follows the top")
        d7 = P("Outlets & reservoir")
        d7.big("Catchment\noutlets", "CO", self.catchment_outlets_dialog, "#2e7d32", "Create a CO_ collector junction on the nearest channel for each catchment (no extra pipe)")
        d7.big("Outlet to\nreservoir", "RI", lambda *_: self.set_role_selected("RES_IN"), "#00838f", "Mark the selected junction as an outlet INTO a reservoir (cyan triangle)")
        d7.big("Ordinary\noutlet", "OF", lambda *_: self.set_role_selected("OUTFALL"), "#c62828", "Mark the selected node as an ordinary outlet (outfall)")
        d7.big("Reservoir\nrain", "☔", lambda *_: self.reservoir_rain(), "#00838f", "Add the rain falling on the reservoir surface (SWMM does not count it unless a surface-rain subcatchment exists)"); d7.big("Reservoir\nreport", "RV", self.reservoir_report, "#6a1b9a", "Storage, inflow and outflow of each reservoir from the last run")
        dr = P("Road"); dr.big("Road\ncentreline", "═", T("road"), "#5b6b7c", "Click the centreline points on the 2D map, Enter / right-click to finish; then set widths for road, median, sidewalk, utility ... (left and right can differ, 0 = absent)"); dr.big("Edit road\nwidths", "↔", self.road_edit_widths, "#5b6b7c"); dr.big("Delete\nroad", "✕", self.road_delete_pick, "#c62828")
        R.add_tab("Drainage", [d1, d2, dr, d3, d5, d7, d6, d4])
        # Draw (AutoCAD-style 2D drafting) -- tombol memanggil perintah yang sama dengan command line
        C = lambda name: (lambda *_: self.cad_cmd(name))
        def S(items): return [(t, g, C(cmd), col) for (t, g, cmd, col) in items]
        K = "#37474f"; BL = "#1565c0"; GR = "#2e7d32"; RD = "#c62828"; OR = "#ef6c00"; PU = "#6a1b9a"
        w1 = P("Draw"); w1.big("Line", "L", C("LINE"), BL, "LINE (L)"); w1.big("Polyline", "PL", C("PLINE"), BL, "PLINE (PL)"); w1.big("Circle", "C", C("CIRCLE"), BL, "CIRCLE (C): center/radius, 2P, 3P, Ttr"); w1.big("Arc", "A", C("ARC"), BL, "ARC (A)")
        w1.stack(S([("Rectangle", "REC", "RECTANG", BL), ("Polygon", "POL", "POLYGON", BL), ("Ellipse", "EL", "ELLIPSE", BL)]))
        w1.stack(S([("Spline", "SPL", "SPLINE", BL), ("Hatch", "H", "HATCH", PU), ("Boundary", "BO", "BOUNDARY", PU)]))
        w1.stack(S([("Construction line", "XL", "XLINE", K), ("Ray", "RAY", "RAY", K), ("Point", "PO", "POINT", K)]))
        w1.stack(S([("Donut", "DO", "DONUT", K), ("Divide", "DIV", "DIVIDE", K), ("Measure", "ME", "MEASURE", K)]))
        w1.stack(S([("Make block", "B", "BLOCK", PU), ("Insert block", "I", "INSERT", PU)]))
        w2 = P("Modify"); w2.big("Move", "M", C("MOVE"), GR, "MOVE (M)"); w2.big("Copy", "CO", C("COPY"), GR, "COPY (CO)"); w2.big("Erase", "E", C("ERASE"), RD, "ERASE (E)")
        w2.stack(S([("Rotate", "RO", "ROTATE", GR), ("Mirror", "MI", "MIRROR", GR), ("Scale", "SC", "SCALE", GR)]))
        w2.stack(S([("Trim", "TR", "TRIM", OR), ("Extend", "EX", "EXTEND", OR), ("Offset", "O", "OFFSET", OR)]))
        w2.stack(S([("Fillet", "F", "FILLET", OR), ("Chamfer", "CHA", "CHAMFER", OR), ("Stretch", "S", "STRETCH", GR)]))
        w2.stack(S([("Array", "AR", "ARRAY", GR), ("Explode", "X", "EXPLODE", OR), ("Join", "J", "JOIN", OR)]))
        w2.stack(S([("Break", "BR", "BREAK", OR), ("Break at point", "BP", "BREAKATPOINT", OR), ("Lengthen", "LEN", "LENGTHEN", OR)]))
        w2.stack(S([("Edit polyline", "PE", "PEDIT", OR), ("Align", "AL", "ALIGN", GR), ("Delete duplicates", "OK", "OVERKILL", K)]))
        w3 = P("Annotation"); w3.big("Text", "A", C("MTEXT"), K, "MTEXT (MT / T)"); w3.big("Single-line\ntext", "T", C("TEXT"), K, "TEXT (DT)")
        w3.stack(S([("Linear", "DLI", "DIMLINEAR", PU), ("Aligned", "DAL", "DIMALIGNED", PU), ("Radius", "DRA", "DIMRADIUS", PU)]))
        w3.stack(S([("Diameter", "DDI", "DIMDIAMETER", PU), ("Angular", "DAN", "DIMANGULAR", PU), ("Leader", "LE", "LEADER", PU)]))
        w3.stack(S([("Continue", "DCO", "DIMCONTINUE", PU), ("Baseline", "DBA", "DIMBASELINE", PU), ("Dim style…", "D", "DIMSTYLE", K)]))
        w4 = P("Layers"); w4.big("Layer\nproperties", "LA", C("LAYER"), BL, "LAYER (LA)")
        w4.stack(S([("Make current", "MC", "LAYMCUR", BL), ("Layer off", "OFF", "LAYOFF", K), ("Freeze", "FZ", "LAYFRZ", K)]))
        w4.stack(S([("Lock", "LK", "LAYLCK", K), ("Isolate", "ISO", "LAYISO", K), ("Unisolate", "UN", "LAYUNISO", K)]))
        w4.stack(S([("All on", "ON", "LAYON", K), ("Thaw all", "TH", "LAYTHW", K), ("Unlock all", "UL", "LAYULK", K)]))
        w5 = P("Properties"); w5.big("Properties", "PR", C("PROPERTIES"), K, "PROPERTIES (PR / CH)"); w5.big("Match\nproperties", "MA", C("MATCHPROP"), K, "MATCHPROP (MA)")
        w5.stack(S([("Color", "COL", "COLOR", K), ("Linetype", "LT", "LINETYPE", K), ("Lineweight", "LW", "LWEIGHT", K)]))
        w6 = P("Inquiry"); w6.stack(S([("Distance", "DI", "DIST", GR), ("Area", "AA", "AREA", GR), ("List", "LI", "LIST", GR)])); w6.stack(S([("ID point", "ID", "ID", GR), ("Purge", "PU", "PURGE", K), ("Regen", "RE", "REGEN", K)]))
        w7 = P("View"); w7.big("Zoom\nextents", "ZE", lambda *_: (self.cad_cmd("ZOOM"), self.cad.cv.eng.on_text("E")), K); w7.big("Zoom\nwindow", "ZW", lambda *_: (self.cad_cmd("ZOOM"), self.cad.cv.eng.on_text("W")), K)
        w7.big("Zoom\nprevious", "ZP", lambda *_: (self.cad_cmd("ZOOM"), self.cad.cv.eng.on_text("P")), K); w7.big("Pan", "P", C("PAN"), K, "PAN (P) - or hold the middle mouse button")
        w8 = P("Drawing file"); w8.stack(S([("New", "N", "NEW", K), ("Open…", "O", "OPEN", K), ("Save", "S", "QSAVE", K)])); w8.stack(S([("Save as…", "SA", "SAVEAS", K), ("Plot / PDF / PNG", "PL", "PLOT", K), ("Settings…", "DS", "DSETTINGS", K)]))
        w8.stack(S([("Undo", "U", "UNDO", K), ("Redo", "R", "REDO", K), ("Help / commands", "?", "HELP", K)]))
        w9 = P("SWMM link"); w9.big("Network →\ndrawing", "FM", C("FROMMODEL"), BL, "FROMMODEL: copy the open SWMM network (nodes, channels, catchments) into this drawing")
        w9.big("Drawing →\nSWMM", "TM", C("TOMODEL"), GR, "TOMODEL: import this drawing as SWMM input (layer roles dialog)"); w9.big("Drawing as\nbackdrop", "BD", C("BACKDROP"), PU, "Use this drawing as scaled backdrop under the network")
        R.add_tab("Draw", [w1, w2, w3, w4, w5, w6, w7, w8, w9])
        # Insert
        i1 = P("Import"); i1.big("CAD (DXF)", "CAD", self.import_cad, "#6a1b9a")
        ib = P("Backdrop"); ib.big("Add\nbackdrop", "BD", self.backdrop_load, "#6a1b9a", "AutoCAD DXF (scaled), PDF or image as a background under the network"); ib.big("Calibrate\n(2 points)", "⌖", self.backdrop_calibrate, "#c62828", "Click two known points on the picture and enter their real coordinates")
        ib.big("Manage", "≣", self.backdrop_manager, "#5b6b7c"); ib.big("Place /\nscale", "⤢", self.backdrop_place, "#5b6b7c"); ib.big("DXF\nlayers", "L", self.backdrop_layers, "#5b6b7c"); ib.big("Unload\nall", "✕", self.backdrop_unload, "#5b6b7c")
        i2 = P("Link BIM"); i2.big("IFC\nfootprints", "IFC", self.bim_link_footprints, "#ef6c00", "Link an IFC model as a 2D backdrop (building outlines)")
        i3 = P("Road"); i3.big("Road\ndesign", "RD", self.road_designer, "#00838f", "Road cross-section (ROW) and channel position. Build your own, or import from CAD (DXF) / PDF; create roads from XY or a CAD centreline")
        i4 = P("Terrain"); i4.big("Ground\nfrom DEM", "DEM", self.dem_dialog, "#2e7d32", "Load a DEM (GeoTIFF, ASCII grid, XYZ, DXF) for the 3D terrain and to set node ground elevations")
        i5 = P("Families"); i5.big("Family\nManager", "FM", self.family_manager, "#00838f", "Road (ROW), Channel and Raise types: edit a type once, every instance follows. Apply a type to selected channels or a road")
        R.add_tab("Insert", [i1, ib, i2, i3, i4, i5])
        # Analyze
        a1 = P("Simulation"); a1.big("Run", "▶", self.run, "#2e7d32"); a1.big("Options", "⚙", self.sim_options, "#5b6b7c"); a1.big("Check\nmodel", "✓", self.run_audit, "#ef6c00"); a1.big("Check\nCAD input", "CK", self.run_cad_check, "#ef6c00")
        a2 = P("Results on map"); a2.big("Links\nQ/Qfull", "Q", lambda: self._set_legend("links", "qfull"), "#c62828"); a2.big("Nodes\ndepth", "D", lambda: self._set_legend("nodes", "depth"), "#c62828")
        a2.big("Capacity /\nflooding", "!", self.problems_map, "#c62828", "Colour channels by capacity (green OK, yellow near, orange over, red flooding) and mark flooded nodes"); a2.big("Problems\nlist", "≣", self.show_problems, "#c62828", "List of flooded nodes and channels that cannot carry the discharge")
        a2.big("Clear\ncolors", "✕", lambda: (self._set_legend("links", "none"), self._set_legend("nodes", "none")), "#5b6b7c")
        a3 = P("Reports"); a3.big("Status", "i", self.report_status, "#00838f"); a3.big("Time\nseries", "∿", self.graph_series, "#00838f"); a3.big("Profile", "⌒", self.graph_profile, "#00838f"); a3.big("Table", "▦", self.table_by_variable, "#00838f"); a3.big("Statistics", "Σ", self.report_stats, "#00838f")
        a4 = P("Quantities"); a4.big("Volumes /\ntop of ditch", "m³", self.quantities_dialog, "#ef6c00", "Concrete, excavation, backfill, formwork per channel + set wall top above road for all channels")
        a4.big("Top elevation\nflat / sloped", "⇅", self.top_table_dialog, "#ef6c00", "Top elevation of every channel: flat road (one level) and sloped road (follows the road); apply to all channels")
        a4.big("Precast fit\nadd / cut", "U", self.precast_dialog, "#ef6c00", "Per channel: precast unit, height to ADD above the unit, amount CUT from it, and walls standing proud of the ground")
        a5 = P("Studies"); a5.big("Scenario\nmanager", "SC", self.scenario_dialog, "#6a1b9a", "Save model versions, run them all and compare peak flow, flooding, capacity and concrete side by side")
        a5.big("Calibration", "CAL", self.calib_dialog, "#6a1b9a", "Observed vs simulated with NSE / RMSE / PBIAS / R² / KGE; multipliers on subcatchment, channel and rain parameters")
        R.add_tab("Analyze", [a1, a2, a3, a4, a5])
        # Animate
        n1 = P("Player"); n1.big("Play /\nPause", "▶", self.anim_toggle, "#2e7d32", "F6"); n1.big("Step\nback", "◀", lambda: self.anim_step(-1), "#5b6b7c"); n1.big("Step\nforward", "▶|", lambda: self.anim_step(1), "#5b6b7c"); n1.big("Rewind", "⏮", lambda: self.anim_goto(0), "#5b6b7c")
        n2 = P("Display"); n2.big("Animation\npanel", "AP", lambda on: self.dock_anim.setVisible(on), "#00838f", checkable=True)
        n2.big("Depth +\nQ/Qfull", "D", lambda: self._anim_preset(1, 1), "#c62828"); n2.big("Flow", "Q", lambda: self._anim_preset(2, 2), "#c62828"); n2.big("Head +\nvelocity", "H", lambda: self._anim_preset(3, 3), "#c62828")
        n3 = P("Export"); n3.big("Animation\nGIF / MP4", "GIF", self.anim_export, "#ef6c00"); n3.big("Save\nframe", "PNG", self.anim_save_frame, "#ef6c00")
        R.add_tab("Animate", [n1, n2, n3])
        # 3D
        t1 = P("Views"); t1.big("3D view", "3D", lambda: self.tabs.setCurrentWidget(self.view3d), "#1565c0")
        for lab, g, key in (("Iso", "I", "iso"), ("Top", "T", "top"), ("Front", "F", "front"), ("Side", "S", "side")): t1.big(lab, g, lambda k=key: (self.tabs.setCurrentWidget(self.view3d), self.view3d.view(k)), "#5b6b7c")
        t1.big("Fit", "▣", lambda: (self.tabs.setCurrentWidget(self.view3d), self.view3d.fit()), "#5b6b7c")
        t2 = P("Display"); t2.big("Ortho", "O", lambda on: self.view3d.chk_toggle("ortho", on), "#5b6b7c", checkable=True); t2.big("Water", "W", lambda on: self.view3d.chk_toggle("show_water", on), "#1565c0", checkable=True).setChecked(True)
        t2.big("Wire-\nframe", "#", lambda on: self.view3d.chk_toggle("wire", on), "#5b6b7c", checkable=True)
        t3 = P("Export"); t3.big("Save\nimage", "PNG", lambda: self.anim_save_frame(), "#ef6c00"); t3.big("IFC\nmodel", "IFC", self.bim_export_ifc, "#ef6c00"); t3.big("STEP\nsolids", "STP", self.bim_export_step, "#ef6c00")
        R.add_tab("3D", [t1, t2, t3])
        # BIM
        b1 = P("Export"); b1.big("IFC4\nmodel", "IFC", self.bim_export_ifc, "#ef6c00", "Export the network as IFC4 for Revit / Navisworks"); b1.big("STEP\nsolids", "STP", self.bim_export_step, "#ef6c00", "3D precast solids with colours from the last run (OpenCASCADE)"); b1.big("Profile\nsheet", "PF", self.profile_sheet, "#ef6c00", "Longitudinal profile PDF + DXF + CSV from a node downstream"); b1.big("JSON\n(Dynamo)", "{ }", self.bim_export_json, "#ef6c00"); b1.big("Schedules\n(CSV)", "▦", self.bim_export_csv, "#ef6c00"); b1.big("Concrete\ntake-off", "m³", self.takeoff_csv, "#ef6c00", "Concrete, joints, formwork, rebar and bedding per channel + chambers (CSV)")
        b2 = P("Update from BIM"); b2.big("Read IFC\nparameters", "⟲", self.bim_update_from_ifc, "#2e7d32", "Apply edited SWMMStudio_* parameters from an IFC back into this model"); b2.big("IFC\nfootprints", "IFC", self.bim_link_footprints, "#ef6c00")
        R.add_tab("BIM", [b1, b2])
        # View
        v1 = P("Zoom"); v1.big("Zoom in", "+", lambda: self.net_view.zoom_by(1.25), "#5b6b7c"); v1.big("Zoom out", "−", lambda: self.net_view.zoom_by(0.8), "#5b6b7c"); v1.big("Full\nextent", "▣", self._full_extent, "#5b6b7c")
        v2 = P("Windows"); v2.big("Tile", "▦", self.win_tile, "#5b6b7c"); v2.big("Cascade", "❐", self.win_cascade, "#5b6b7c"); v2.big("Close\nall", "✕", self.win_close_all, "#c62828")
        v3 = P("Interface"); v3.big("Project\nBrowser", "PB", lambda on: hasattr(self, "dock_browser") and self.dock_browser.setVisible(on), "#5b6b7c", checkable=True).setChecked(True)
        v3.big("Properties", "Pr", lambda on: hasattr(self, "dock_props") and self.dock_props.setVisible(on), "#5b6b7c", checkable=True).setChecked(True)
        v3.big("Focus\ncanvas", "⛶", lambda: self.toggle_focus(), "#2e7d32")
        v3.big("Collapse\nribbon", "▭", lambda: self.ribbon.set_collapsed(not self.ribbon.collapsed), "#5b6b7c")
        v3.big("Edit\ntoolbar", "Ed", lambda on: self.net_panel.box_edit.setVisible(on), "#5b6b7c", checkable=True).setChecked(True)
        v3.big("Classic\nmenus", "☰", lambda on: self.menuBar().setVisible(on), "#5b6b7c", checkable=True)
        v3.big("Map\ndisplay", "M", self.map_options, "#5b6b7c")
        R.add_tab("View", [v1, v2, v3])
        # Manage
        m1 = P("Project"); m1.big("Summary", "Σ", self.project_summary, "#5b6b7c"); m1.big("Details", "i", self.project_details, "#5b6b7c")
        m2 = P("Settings"); m2.big("Preferences", "⚙", self.program_options, "#5b6b7c"); m2.big("Tools", "T", self.configure_tools, "#5b6b7c")
        m3 = P("Help"); m3.big("User\nguide", "?", lambda: self.open_help("UserGuide.chm"), "#5b6b7c"); m3.big("Units", "u", self.help_units, "#5b6b7c")
        m4 = P("Package"); m4.big("Package\nproject", "ZIP", self.package_project, "#ef6c00", "Zip the model, road data, backdrops (and optionally results) into one file to send"); m4.big("Open\npackage", "OPN", self.open_package, "#ef6c00", "Extract a package and open it")
        m5 = P("Views"); m5.big("Family\nschedule", "SCH", self.family_schedule, "#00838f", "Table of channels with family types, phase, size, ROW class and clashes: sort, filter, save CSV")
        m5.big("Color by\nparameter", "CLR", self.color_by_dialog, "#00838f", "Color channels by type, phase, size, ROW class or clash; tick values to filter; set Phase (New / Existing / Demolished)")
        m5.big("Section\ncallout", "SEC", self.callout_dialog, "#00838f", "Cross-section of the ROW (true widths) with the channels cut at a road station")
        R.add_tab("Manage", [m1, m2, m3, m4, m5])
        # ----- susun pusat: quick bar + ribbon + view tabs
        self.tabs.setObjectName("views"); self.tabs.setDocumentMode(True)
        c = QWidget(); v = QVBoxLayout(c); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); v.addWidget(q); v.addWidget(R); v.addWidget(self.tabs, 1)
        self.setCentralWidget(c)
        # ----- docks
        self.browser = ProjectBrowser(self); self.props = PropertiesPalette(self)
        self.dock_browser = QDockWidget("Project Browser", self); self.dock_browser.setWidget(self.browser); self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_browser)
        self.dock_props = QDockWidget("Properties", self); self.dock_props.setWidget(self.props); self.dock_props.setMinimumWidth(240); self.addDockWidget(Qt.RightDockWidgetArea, self.dock_props)
        from .problems_panel import ProblemsPanel
        self.dock_problems = QDockWidget("Problems (flooding / capacity)", self); self.dock_problems.setWidget(ProblemsPanel(self)); self.net_view.row_clash_changed.connect(self.dock_problems.widget().set_clash); self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_problems); self.dock_problems.hide()
        self.resizeDocks([self.dock_props, self.dock_browser], [280, 160], Qt.Horizontal)
        self.menuBar().setVisible(False)   # tampilan Revit: tanpa menu klasik (bisa dinyalakan di View → Classic menus)
        self.anim_setup(); self._init_geometry(); self._ui_last = None; self.refresh_ui()
        from PySide6.QtGui import QShortcut, QKeySequence
        QShortcut(QKeySequence("F6"), self, activated=self.anim_toggle)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_focus)
        from .keys import KeyManager
        self.keys = KeyManager(self)
        from PySide6.QtCore import QTimer
        self._ui_timer = QTimer(self); self._ui_timer.timeout.connect(self._ui_poll); self._ui_timer.start(300)

    def _init_geometry(self):
        """Ukuran awal proporsional ke layar; ingat posisi/ukuran terakhir; bisa maximize/minimize/resize bebas."""
        from PySide6.QtCore import QSettings
        g = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        self.resize(min(1500, int(g.width() * 0.92)), min(900, int(g.height() * 0.92)))
        qs = QSettings("SWMMStudio", "SWMMStudio"); geo = qs.value("window/geometry"); st = qs.value("window/state")
        fresh = qs.value("ui/layout", 0, type=int) < 3          # layout baru (canvas lebih besar): abaikan state lama sekali
        if fresh: geo = st = None
        if geo is not None: self.restoreGeometry(geo)
        if st is not None: self.restoreState(st)
        if qs.value("window/maximized", True, type=bool) or geo is None: self.setWindowState(self.windowState() | Qt.WindowMaximized)
        qs.setValue("ui/layout", 3)
        if fresh and g.height() < 900: self.ribbon.set_collapsed(True, auto=True); self.statusBar().showMessage("Ribbon auto-hides to give the canvas more room: click a tab to open it, double-click a tab to pin it. F11 = focus mode.", 12000)
        self.dock_browser.setMinimumWidth(120); self.dock_props.setMinimumWidth(240)
        if fresh and g.width() < 1700:      # layar laptop: Project Browser jadi tab di samping Properties -> satu kolom saja
            self.addDockWidget(Qt.RightDockWidgetArea, self.dock_browser); self.tabifyDockWidget(self.dock_browser, self.dock_props); self.dock_props.raise_()
        self.dock_browser.setObjectName('dockBrowser'); self.dock_props.setObjectName('dockProps')
        if geo is None or st is None: self.resizeDocks([self.dock_props if g.width() < 1700 else self.dock_browser, self.dock_props], [270, 270], Qt.Horizontal)
        self.dock_browser.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        self.dock_props.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)

    def toggle_focus(self, on=None):
        """Mode fokus (F11): sembunyikan panel samping, bawah, ribbon dan toolbar; canvas memenuhi jendela. Panggil lagi untuk kembali."""
        on = (not getattr(self, "_focus", False)) if on is None else on
        if on == getattr(self, "_focus", False): return
        docks = [d for d in self.findChildren(QDockWidget)]
        if on:
            self._focus_state = ([d for d in docks if d.isVisible()], self.ribbon.collapsed, self.net_panel_bars_visible())
            for d in self._focus_state[0]: d.hide()
            self.ribbon.set_collapsed(True); self.net_panel_bars(False)
        else:
            vis, col, bars = self._focus_state
            for d in vis: d.show()
            self.ribbon.set_collapsed(col); self.net_panel_bars(bars)
        self._focus = on; self.statusBar().showMessage("Focus mode ON - F11 to return" if on else "Focus mode off", 4000)

    def net_panel_bars(self, on: bool):
        v = self.net_panel
        for n in ("box_edit", "box_view"):
            if hasattr(v, n): getattr(v, n).setVisible(on)

    def net_panel_bars_visible(self) -> bool:
        return not hasattr(self.net_panel, "box_edit") or self.net_panel.box_edit.isVisible()

    def save_geometry(self):
        from PySide6.QtCore import QSettings
        qs = QSettings("SWMMStudio", "SWMMStudio"); qs.setValue("window/maximized", self.isMaximized())
        if not self.isMaximized(): qs.setValue("window/geometry", self.saveGeometry())
        qs.setValue("window/state", self.saveState())

    def _anim_preset(self, nm, lm):
        P = self.anim_panel; P.cn.blockSignals(True); P.cl.blockSignals(True); P.cn.setCurrentIndex(nm); P.cl.setCurrentIndex(lm if lm < 4 else 3); P.cn.blockSignals(False); P.cl.blockSignals(False)
        self.dock_anim.show(); self.anim_apply(force=True)

    def _ui_sig(self):
        v = self.net_view
        return (id(self.inp), len(self.nodes), len(self.conduits), len(self.undo_stack), len(self.redo_stack), id(self.result), len(self.report_windows),
                v.sel_node, v.sel, frozenset(v.sel_nodes), frozenset(v.sel_links))

    def _ui_poll(self):
        s = self._ui_sig()
        if s != self._ui_last:
            self._ui_last = s; self.browser.refresh(); self.props.refresh(); self._anim_series()
        ms = (id(self.inp), len(self.nodes), len(self.conduits), len(self.undo_stack), len(self.redo_stack))
        if ms != getattr(self, "_ui_msig", None):
            if getattr(self, "_ui_msig", None) is None or ms[0] != self._ui_msig[0]: self.view3d._fit_pending = True
            self._ui_msig = ms; self.view3d.mark_dirty()

    def refresh_ui(self):
        if hasattr(self, "browser"): self.browser.refresh(); self.props.refresh()
        if hasattr(self, "lbl_title"):
            import os
            self.lbl_title.setText("SWMM Studio — " + (os.path.basename(self.inp_path) if self.inp_path else "untitled") + (" *" if self.dirty else ""))
