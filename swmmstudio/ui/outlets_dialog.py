"""Buangan catchment (junction CO_*) dan laporan reservoir (tampungan, debit masuk/keluar)."""
from __future__ import annotations
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QDoubleSpinBox, QTabWidget, QWidget
from PySide6.QtCore import Qt
from ..core import roles as RL, reservoir as RV, edit
from .plots import PlotWidget, make_table, ReportWindow


class CatchmentOutletDialog(QDialog):
    """Pasang junction pengumpul `CO_<catchment>` pada saluran terdekat -- tanpa saluran bantu."""
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Catchment outlets (collector junctions)"); self.resize(760, 460)
        lay = QVBoxLayout(self)
        _t = QLabel("Each catchment discharges into its own junction (CO_<catchment>) inserted ON the nearest channel — "
                             "the channel is split in two, no extra pipe is created. The junction collects the whole catchment discharge.\n"
                             "Catchments that drain straight into a reservoir keep the reservoir as outlet (marked 'to reservoir')."); _t.setWordWrap(True); lay.addWidget(_t)
        self.lab = lab = QLabel(""); lay.addWidget(lab)
        h = QHBoxLayout(); h.addWidget(QLabel("Max distance catchment → channel (m, 0 = unlimited):"))
        self.sp = QDoubleSpinBox(); self.sp.setRange(0, 100000); self.sp.setValue(0); h.addWidget(self.sp); h.addStretch(); lay.addLayout(h)
        self.box = QVBoxLayout(); lay.addLayout(self.box); self._table()
        b = QHBoxLayout(); b.addStretch()
        ok = QPushButton("Create / update CO_ junctions"); ok.clicked.connect(self.apply); b.addWidget(ok)
        c = QPushButton("Close"); c.clicked.connect(self.accept); b.addWidget(c); lay.addLayout(b)

    def _table(self):
        inp = self.win.inp
        rows = []
        for r in inp.rows("SUBCATCHMENTS"):
            role = RL.node_role(inp, r[2]) if r[2] in inp.nodes() else "?"
            rows.append((r[0], r[2], RL.LABEL.get(role, role), float(r[3])))
        t = make_table(["Catchment", "Outlet node", "Outlet type", "Area (ha)"], rows)
        if getattr(self, "tbl", None): self.box.removeWidget(self.tbl); self.tbl.deleteLater()
        self.tbl = t; self.box.addWidget(t)
        n = sum(1 for x in rows if x[2] == RL.LABEL["CATCH_OUT"])
        self.lab.setText(f"{len(rows)} catchments · {n} already on a CO_ collector junction")

    def apply(self):
        res = []
        def go():
            out = RL.make_all_catchment_outlets(self.win.inp, max_snap=self.sp.value() or None)
            RL.classify_nodes(self.win.inp); res.extend(out); return out
        out = self.win._edit(go, "Catchment outlet junctions created")
        if out:
            ok = sum(1 for _, d in res if "error" not in d); sp = sum(1 for _, d in res if d.get("split"))
            self.lab.setText(f"Done: {ok} catchments connected, {sp} channels split. Errors: " + (", ".join(f"{s}: {d['error']}" for s, d in res if 'error' in d) or "none") + "  (Ctrl+Z to undo)")
        self._table()


class ReservoirReport(QDialog):
    """Neraca air tiap reservoir dari hasil simulasi terakhir."""
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Reservoir water balance"); self.resize(900, 620)
        lay = QVBoxLayout(self)
        self.bals = RV.all_balances(win.inp, win.result)
        h = QHBoxLayout(); h.addWidget(QLabel("Reservoir:")); self.cb = QComboBox(); self.cb.addItems([b.name for b in self.bals]); h.addWidget(self.cb); h.addStretch(); lay.addLayout(h)
        self.info = QLabel(""); self.info.setWordWrap(True); lay.addWidget(self.info)
        self.tabs = QTabWidget(); lay.addWidget(self.tabs, 1)
        b = QHBoxLayout(); b.addStretch(); s = QPushButton("Save data (.csv)…"); s.clicked.connect(self.save); b.addWidget(s)
        c = QPushButton("Close"); c.clicked.connect(self.accept); b.addWidget(c); lay.addLayout(b)
        self.cb.currentIndexChanged.connect(self.show_one); self.show_one()

    def cur(self): return self.bals[self.cb.currentIndex()]

    def show_one(self):
        b = self.cur(); self.info.setText(b.summary() + f"\nIn: {', '.join(b.in_links) or '-'}  |  Out: {', '.join(b.out_links) or '-'}  "
                                          "(Qin = Qout + dV/dt, includes catchment runoff draining directly into the reservoir)")
        from ..core import reservoir as RV2
        sr = RV2.surface_rain(self.win.inp, b.name); txt = ""
        try: src = RV2.sources_from_rpt(self.win.rpt_text.toPlainText(), self.win.inp, b.name)
        except Exception: src = {}
        if src.get("total_vol") is not None:
            txt = (f"\nWater into the reservoir (SWMM report): total {src['total_vol']:,.0f} m3 = from channels {src['channel_vol']:,.0f} m3 + direct runoff {src['lateral_vol']:,.0f} m3 (peak {src['lateral_peak']:.2f} of {src['total_peak']:.2f} m3/s)."
                   + "  Direct: " + ", ".join(f"{n} {v:,.0f} m3 / {q:.2f} m3/s" for n, v, q in src["direct"]))
        txt += ("\nRain on the reservoir surface: counted by subcatchment " + sr + "." if sr else "\n** No rain on the reservoir surface is counted (no surface-rain subcatchment). Use the ribbon button Reservoir rain. **")
        self.info.setText(self.info.text() + txt)
        self.tabs.clear()
        self.tabs.addTab(PlotWidget([("Q in", b.t_h, b.inflow), ("Q out", b.t_h, b.outflow)], "Inflow / outflow", "hours", "m3/s"), "Discharge")
        self.tabs.addTab(PlotWidget([("Volume", b.t_h, b.volume)], "Stored volume", "hours", "m3"), "Storage")
        self.tabs.addTab(PlotWidget([("Depth", b.t_h, b.depth)], "Water depth above bed", "hours", "m"), "Depth")

    def save(self):
        from PySide6.QtWidgets import QFileDialog
        p = QFileDialog.getSaveFileName(self, "Save data", f"{self.cur().name}_balance.csv", "CSV (*.csv)")[0]
        if p: RV.to_csv(self.cur(), p)


class CatchmentConnectDialog(QDialog):
    """Pilih node / titik saluran tempat air catchment pertama masuk jaringan; boleh dibagi ke beberapa arah dengan persen."""
    ROWS = 4

    def __init__(self, win, catch=None):
        from PySide6.QtWidgets import QCheckBox, QSpinBox, QGridLayout
        super().__init__(win); self.win = win; self.setWindowTitle("Catchment discharge points"); self.resize(720, 430)
        inp = win.inp; self.roots = [r[0] for r in inp.rows("SUBCATCHMENTS") if RL.split_root(inp, r[0]) == r[0]]
        lay = QVBoxLayout(self)
        il = QLabel("Choose where the water of this catchment first enters the network. Use several rows to split the discharge (e.g. 50% to the left node, "
                    "50% to the right node). Each share becomes its own sub-catchment (<name>, <name>_B, …); the original polygon is kept."); il.setWordWrap(True); lay.addWidget(il)
        h = QHBoxLayout(); h.addWidget(QLabel("Catchment:")); self.cc = QComboBox(); self.cc.addItems(self.roots); h.addWidget(self.cc); h.addStretch(); lay.addLayout(h)
        g = QGridLayout(); self.g = g
        for j, t in enumerate(("Use", "Enter at", "Node", "Channel", "Station (m)", "Share (%)")): g.addWidget(QLabel(f"<b>{t}</b>"), 0, j)
        self.rw = []
        for i in range(self.ROWS):
            use = QCheckBox(); typ = QComboBox(); typ.addItems(["Node", "Channel point"]); nd = QComboBox(); ch = QComboBox()
            st = QDoubleSpinBox(); st.setRange(0, 1e6); st.setDecimals(1); sh = QDoubleSpinBox(); sh.setRange(0, 100); sh.setDecimals(1); sh.setValue(0)
            for j, wd in enumerate((use, typ, nd, ch, st, sh)): g.addWidget(wd, i + 1, j)
            typ.currentIndexChanged.connect(self._enable); sh.valueChanged.connect(self._sum); use.toggled.connect(self._sum); use.toggled.connect(self._enable)
            self.rw.append((use, typ, nd, ch, st, sh))
        lay.addLayout(g); self.info = QLabel(""); lay.addWidget(self.info)
        b = QHBoxLayout(); bb = QPushButton("Split 50/50 to both ends of the nearest channel"); bb.clicked.connect(self.both_ends); b.addWidget(bb); b.addStretch()
        ok = QPushButton("Apply"); ok.clicked.connect(self.apply); b.addWidget(ok); c = QPushButton("Close"); c.clicked.connect(self.accept); b.addWidget(c); lay.addLayout(b)
        self.cc.currentIndexChanged.connect(self.load)
        if catch and RL.split_root(inp, catch) in self.roots: self.cc.setCurrentText(RL.split_root(inp, catch))
        self.load()

    def _near(self):
        win = self.win; root = self.cc.currentText(); poly = RL.catchment_polys(win.inp).get(root)
        cen = RL.centroid(poly) if poly else (0.0, 0.0)
        import math
        nodes = sorted(win.nodes.values(), key=lambda n: math.hypot(n.x - cen[0], n.y - cen[1]))
        links = []
        for c in win.conduits.values():
            a, b = win.nodes.get(c.from_node), win.nodes.get(c.to_node)
            if a and b:
                mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2; links.append((math.hypot(mx - cen[0], my - cen[1]), c))
        links.sort(key=lambda t: t[0])
        return cen, nodes, [c for _, c in links]

    def load(self):
        cen, nodes, links = self._near(); import math
        tg = RL.catch_targets(self.win.inp, self.cc.currentText())
        for i, (use, typ, nd, ch, st, sh) in enumerate(self.rw):
            for cb in (nd, ch): cb.blockSignals(True); cb.clear()
            for n in nodes[:80]: nd.addItem(f"{n.name}   ({math.hypot(n.x - cen[0], n.y - cen[1]):.0f} m)", n.name)
            for c in links[:80]: ch.addItem(f"{c.name}   ({c.length:.0f} m)", c.name)
            for cb in (nd, ch): cb.blockSignals(False)
            use.blockSignals(True); sh.blockSignals(True); typ.setCurrentIndex(0)
            if i < len(tg):
                use.setChecked(True); k = nd.findData(tg[i][1]); nd.setCurrentIndex(max(k, 0)); sh.setValue(round(tg[i][2] * 100, 1))
            else: use.setChecked(False); sh.setValue(0)
            use.blockSignals(False); sh.blockSignals(False)
        self._enable(); self._sum()

    def _enable(self, *_):
        for use, typ, nd, ch, st, sh in self.rw:
            on = use.isChecked(); pt = typ.currentIndex() == 1
            typ.setEnabled(on); nd.setEnabled(on and not pt); ch.setEnabled(on and pt); st.setEnabled(on and pt); sh.setEnabled(on)

    def _sum(self, *_):
        s = sum(r[5].value() for r in self.rw if r[0].isChecked())
        self.info.setText(f"Total share: {s:.1f}%   (shares are normalised to 100% when applied)")

    def both_ends(self):
        cen, nodes, links = self._near()
        if not links: return
        c = links[0]
        for i, (use, typ, nd, ch, st, sh) in enumerate(self.rw):
            if i < 2:
                use.setChecked(True); typ.setCurrentIndex(0); nd.setCurrentIndex(max(nd.findData(c.from_node if i == 0 else c.to_node), 0)); sh.setValue(50.0)
            else: use.setChecked(False)
        self._enable(); self._sum()

    def apply(self):
        targets = []
        for use, typ, nd, ch, st, sh in self.rw:
            if not use.isChecked() or sh.value() <= 0: continue
            targets.append((nd.currentData() if typ.currentIndex() == 0 else ("link", ch.currentData(), st.value()), sh.value()))
        if not targets: self.info.setText("Select at least one row with a share > 0"); return
        root = self.cc.currentText()
        ok = self.win._edit(lambda: RL.set_catch_targets(self.win.inp, root, targets), f"{root}: discharge points set ({len(targets)})")
        if not ok: self.info.setText("Not applied: " + self.win.statusBar().currentMessage()); return
        self.win.net_view.sel_catch = root; self.load(); self.info.setText(f"Applied: {len(targets)} discharge point(s).  Ctrl+Z to undo.")
