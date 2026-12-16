"""Panel 'Problems': node banjir dan saluran yang tidak sanggup menampung debit (hasil simulasi terakhir)."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView, QLabel, QAbstractItemView, QHBoxLayout, QPushButton
from ..core import problems as PR


class ProblemsPanel(QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; v = QVBoxLayout(self); v.setContentsMargins(2, 2, 2, 2)
        self.lab = QLabel("Run a simulation to see flooded nodes and channels that cannot carry the discharge."); self.lab.setWordWrap(True); v.addWidget(self.lab)
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        self.tn = self._tbl(["Node", "Type", "Peak flooding (m³/s)", "Max depth (m)", "Rim depth (m)"]); self.tl = self._tbl(["Channel", "Status", "Q max (m³/s)", "Q full (m³/s)", "Q/Qfull", "V max (m/s)", "B × H (m)", "Flooded end node"])
        self.tc = self._tbl(["Channel", "Clashes with", "Overlap area (m²)"]); self.tc.cellDoubleClicked.connect(lambda r, c: self._go("link", self.tc.item(r, 0).text()))
        self.tabs.addTab(self.tn, "Flooded nodes"); self.tabs.addTab(self.tl, "Channels over / near capacity"); self.tabs.addTab(self.tc, "ROW clashes")
        self.tn.cellDoubleClicked.connect(lambda r, c: self._go("node", self.tn.item(r, 0).text())); self.tl.cellDoubleClicked.connect(lambda r, c: self._go("link", self.tl.item(r, 0).text()))
        b = QHBoxLayout(); bt = QPushButton("Show on map"); bt.clicked.connect(lambda: win.problems_map()); b.addWidget(bt)
        bc = QPushButton("Save list (.csv)…"); bc.clicked.connect(self.save); b.addWidget(bc); b.addStretch(); v.addLayout(b)
        self.nprob, self.lprob = [], []

    def _tbl(self, heads):
        t = QTableWidget(0, len(heads)); t.setHorizontalHeaderLabels(heads); t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); t.horizontalHeader().setStretchLastSection(True); t.setAlternatingRowColors(True); return t

    def set_data(self, nprob, lprob):
        self.nprob, self.lprob = nprob, lprob
        bad = [p for p in lprob if p.cls >= 1]
        self.lab.setText(PR.summary(nprob, lprob) + "   (double-click a row to zoom to it)")
        self.tn.setRowCount(len(nprob))
        for i, p in enumerate(nprob):
            for j, val in enumerate((p.name, {"JUNCTION": "Junction", "STORAGE": "Reservoir", "OUTFALL": "Outfall"}.get(p.kind, p.kind), f"{p.overflow:.3f}", f"{p.depth_max:.2f}", f"{p.rim_depth:.2f}")):
                it = QTableWidgetItem(val); it.setBackground(QBrush(QColor(255, 215, 215))); self.tn.setItem(i, j, it)
        self.tl.setRowCount(len(bad))
        for i, p in enumerate(bad):
            col = QColor(*PR.CLASS_RGB[p.cls]); col.setAlpha(70)
            for j, val in enumerate((p.name, ["OK", "Near capacity", "OVER capacity", "FLOODING"][p.cls], f"{p.qmax:.3f}", f"{p.qfull:.3f}", f"{p.ratio:.2f}", f"{p.vmax:.2f}", f"{p.width:.2f} × {p.depth:.2f}", ", ".join(p.flood_nodes))):
                it = QTableWidgetItem(val); it.setBackground(QBrush(col)); self.tl.setItem(i, j, it)
        self._bad = bad

    def set_clash(self, rows):
        self.tc.setRowCount(len(rows)); self.tabs.setTabText(2, f"ROW clashes [{len(rows)}]")
        for i, (l, k, a) in enumerate(rows):
            for j, v in enumerate((l, "Sidewalk" if k == "TROTOAR" else "Utility strip", f"{a:.2f}")): it = QTableWidgetItem(v); it.setBackground(QBrush(QColor(255, 220, 220))); self.tc.setItem(i, j, it)

    def _go(self, kind, name):
        w = self.win; nv = w.net_view
        if kind == "node" and name in nv.nodes:
            x, y = nv.nodes[name][:2]; nv.sel_nodes, nv.sel_links, nv.sel_node = {name}, set(), name
            nv.center_on(x, y)
        elif kind == "link" and name in nv.links:
            pts = nv.links[name]; xs, ys = [p[0] for p in pts], [p[1] for p in pts]; m = max(max(xs) - min(xs), max(ys) - min(ys), 20) * 0.6
            nv.fit_rect(min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m); nv.sel_links, nv.sel_nodes = {name}, set(); nv.set_selected(name)
        w.tabs.setCurrentWidget(w.net_panel); nv.update()
        try: w.props.refresh()
        except Exception: pass

    def save(self):
        from PySide6.QtWidgets import QFileDialog
        p = QFileDialog.getSaveFileName(self, "Save list", "problems.csv", "CSV (*.csv)")[0]
        if not p: return
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write("type,name,status,Qmax,Qfull,ratio,Vmax,B,H,flooded_node_peak_or_ends\n")
            for q in self.nprob: f.write(f"node,{q.name},FLOODING,{q.overflow:.4f},,,,,,{q.depth_max:.3f}\n")
            for q in self.lprob:
                if q.cls >= 1: f.write(f"channel,{q.name},{['OK', 'NEAR', 'OVER', 'FLOODING'][q.cls]},{q.qmax:.4f},{q.qfull:.4f},{q.ratio:.3f},{q.vmax:.3f},{q.width},{q.depth},{'|'.join(q.flood_nodes)}\n")
