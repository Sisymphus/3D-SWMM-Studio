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
        lay.addWidget(QLabel("Each catchment discharges into its own junction (CO_<catchment>) inserted ON the nearest channel — "
                             "the channel is split in two, no extra pipe is created. The junction collects the whole catchment discharge.\n"
                             "Catchments that drain straight into a reservoir keep the reservoir as outlet (marked 'to reservoir')."))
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
        self.tabs.clear()
        self.tabs.addTab(PlotWidget([("Q in", b.t_h, b.inflow), ("Q out", b.t_h, b.outflow)], "Inflow / outflow", "hours", "m3/s"), "Discharge")
        self.tabs.addTab(PlotWidget([("Volume", b.t_h, b.volume)], "Stored volume", "hours", "m3"), "Storage")
        self.tabs.addTab(PlotWidget([("Depth", b.t_h, b.depth)], "Water depth above bed", "hours", "m"), "Depth")

    def save(self):
        from PySide6.QtWidgets import QFileDialog
        p = QFileDialog.getSaveFileName(self, "Save data", f"{self.cur().name}_balance.csv", "CSV (*.csv)")[0]
        if p: RV.to_csv(self.cur(), p)
