"""Dialog komponen desain manual (bak kontrol, terjunan, tangga, gorong-gorong, inlet) + manager + auto-design."""
from __future__ import annotations
import os
import tempfile
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QDoubleSpinBox, QSpinBox, QComboBox, QLineEdit, QCheckBox, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog, QGroupBox, QMenu, QDialogButtonBox)
from PySide6.QtCore import Qt
from ..core import components as CP


def _spin(v, lo=0.0, hi=1000.0, dec=3, step=0.05):
    s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(step); s.setValue(float(v)); return s


class ComponentDialog(QDialog):
    """Tambah / ubah satu komponen."""
    def __init__(self, win, kind, comp=None, host=None, name=None):
        super().__init__(win); self.win = win; self.kind = kind; self.comp = comp; self.setWindowTitle(("Edit " if comp else "Add ") + CP.KINDS[kind]); self.setMinimumWidth(400)
        v = QVBoxLayout(self); f = QFormLayout(); v.addLayout(f)
        hosts = CP.HOSTS[kind]; self.cb_host = QComboBox(); self.cb_host.addItems(list(hosts)); self.cb_name = QComboBox(); self.cb_name.setEditable(True)
        self.sp_sta = _spin(0, 0, 1e6, 2, 1.0); self.lbl_len = QLabel("")
        f.addRow("Placed on", self.cb_host); f.addRow("Element", self.cb_name); f.addRow("Station from upstream (m)", self.sp_sta); f.addRow("", self.lbl_len)
        self.cb_host.currentTextChanged.connect(self._fill_names); self.cb_name.currentTextChanged.connect(self._len)
        self.w = {}; d = dict(CP.DEFAULTS[kind]); cur = dict(d); cur.update(comp.params if comp else {})
        for k, dv in d.items():
            if k == "shape":
                e = QComboBox(); e.addItems(["CIRCULAR", "RECT_CLOSED"]); e.setCurrentText(str(cur[k]))
            elif isinstance(dv, bool): e = QCheckBox(); e.setChecked(bool(cur[k]))
            elif k == "n": e = QSpinBox(); e.setRange(1, 200); e.setValue(int(cur[k]))
            else: e = _spin(cur[k], 0, 1000)
            self.w[k] = e; f.addRow(CP.PARAM_LABEL.get(k, k), e)
        self.note = QLineEdit(comp.note if comp else ""); f.addRow("Note", self.note)
        hint = {"bak": "Station only matters for a box placed on a channel (intermediate box). Inner depth 0 = automatic (node max depth, or ground-to-invert at the station). If set on a junction it also changes the node's max depth.",
                "drop": "Writes the drop height as the downstream offset of the channel (real hydraulic effect in the SWMM run).",
                "steps": "Writes n x riser as the downstream offset of the channel (total drop). Treads are spaced evenly along the channel.",
                "culvert": "Converts the whole channel to a closed section; headwalls are added at both ends. Removing the component restores the previous section.",
                "inlet": "Design data (3D, schedule and volume). No hydraulic change in the model."}[kind]
        h = QLabel(hint); h.setWordWrap(True); h.setStyleSheet("color:#666;"); v.addWidget(h)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
        if comp: self.cb_host.setCurrentText(comp.host)
        elif host in hosts: self.cb_host.setCurrentText(host)
        self._fill_names()
        if comp: self.cb_name.setCurrentText(comp.name); self.sp_sta.setValue(comp.station)
        elif name: self.cb_name.setCurrentText(name)
        self._len()

    def _fill_names(self, *_):
        cur = self.cb_name.currentText(); self.cb_name.clear(); isl = self.cb_host.currentText() == "link"
        self.cb_name.addItems(sorted(self.win.conduits) if isl else sorted(self.win.nodes)); self.sp_sta.setEnabled(isl and self.kind == "bak")
        if cur: self.cb_name.setCurrentText(cur)

    def _len(self, *_):
        k = self.win.conduits.get(self.cb_name.currentText()) if self.cb_host.currentText() == "link" else None
        self.lbl_len.setText(f"channel length {k.length:.2f} m" if k else ""); self.sp_sta.setMaximum(k.length if k else 1e6)

    def values(self):
        p = {}
        for k, e in self.w.items(): p[k] = e.currentText() if isinstance(e, QComboBox) else (e.isChecked() if isinstance(e, QCheckBox) else (e.value() if isinstance(e, QSpinBox) else float(e.value())))
        return dict(host=self.cb_host.currentText(), name=self.cb_name.currentText().strip(), station=self.sp_sta.value() if self.sp_sta.isEnabled() else 0.0, params=p, note=self.note.text())


COLS = [("ID", "id"), ("Type", "kind"), ("On", "host"), ("Element", "name"), ("Station (m)", "station"), ("Description", "desc"), ("Concrete (m³)", "concrete"), ("Lean (m³)", "lean"),
        ("Excavation (m³)", "excavation"), ("Backfill (m³)", "backfill"), ("Formwork (m²)", "formwork"), ("Note", "note")]


class ComponentManager(QDialog):
    def __init__(self, win, focus=None):
        super().__init__(win); self.win = win; self.setWindowTitle("Design components — control boxes, drops, steps, culverts, inlets"); self.resize(1180, 560)
        v = QVBoxLayout(self); top = QHBoxLayout(); v.addLayout(top)
        self.b_add = QPushButton("Add ▾"); m = QMenu(self.b_add)
        for k, t in CP.KINDS.items(): m.addAction(t, lambda k=k: self.add(k))
        self.b_add.setMenu(m); top.addWidget(self.b_add)
        for text, fn in (("Edit…", self.edit), ("Delete", self.delete), ("Auto-design…", self.auto), ("Export CSV…", self.export)):
            b = QPushButton(text); b.clicked.connect(fn); top.addWidget(b)
        top.addStretch()
        self.tb = QTableWidget(0, len(COLS)); self.tb.setHorizontalHeaderLabels([c[0] for c in COLS]); self.tb.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tb.setEditTriggers(QTableWidget.NoEditTriggers); self.tb.setSelectionBehavior(QTableWidget.SelectRows); self.tb.doubleClicked.connect(lambda *_: self.edit()); v.addWidget(self.tb, 1)
        self.lab = QLabel(""); self.lab.setStyleSheet("font-weight:bold; padding:4px;"); v.addWidget(self.lab)
        n = QLabel("Auto-design results become normal components that you can edit or delete. Drops, steps and culverts change the SWMM model; control boxes and inlets are design data. "
                   "Quantities are preliminary (see Analyze → Volumes for the channels).")
        n.setWordWrap(True); n.setStyleSheet("color:#666;"); v.addWidget(n)
        cl = QPushButton("Close"); cl.clicked.connect(self.accept); r = QHBoxLayout(); r.addStretch(); r.addWidget(cl); v.addLayout(r); self.focus = focus; self.refresh()

    def refresh(self):
        w = self.win; self.rows = CP.component_quantities(w.inp, w.road); self.tb.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for j, (_, k) in enumerate(COLS):
                val = r[k]; txt = "" if val is None else (f"{val:.3f}" if isinstance(val, float) else str(val)); it = QTableWidgetItem(txt)
                if isinstance(val, float): it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tb.setItem(i, j, it)
            if self.focus and r["name"] == self.focus: self.tb.selectRow(i)
        t = CP.totals(self.rows); cnt = {}
        for r in self.rows: cnt[r["kind"]] = cnt.get(r["kind"], 0) + 1
        self.lab.setText(f"{len(self.rows)} components   |   concrete {t['concrete']:.2f} m³   |   lean {t['lean']:.2f} m³   |   excavation {t['excavation']:.2f} m³   |   backfill {t['backfill']:.2f} m³   |   formwork {t['formwork']:.1f} m²")

    def _sel(self):
        i = self.tb.currentRow()
        return self.rows[i]["id"] if 0 <= i < len(self.rows) else None

    def add(self, kind):
        self.win.component_add(kind, parent=self); self.refresh()

    def edit(self):
        cid = self._sel()
        if cid: self.win.component_edit(cid, parent=self); self.refresh()

    def delete(self):
        cid = self._sel()
        if cid and QMessageBox.question(self, "Delete", f"Delete component {cid}? (the model effect, such as a drop offset, is removed too)") == QMessageBox.Yes:
            self.win.component_delete(cid); self.refresh()

    def auto(self):
        self.win.auto_design_dialog(); self.refresh()

    def export(self):
        p = QFileDialog.getSaveFileName(self, "Export component schedule", "components.csv", "CSV (*.csv)")[0]
        if p: CP.to_csv(self.rows, p); self.win.statusBar().showMessage(f"Exported {p}")


class AutoDesignDialog(QDialog):
    """Auto-design jaringan (fungsi otomatis tetap ada) + opsi: hasilnya dijadikan komponen yang bisa diedit manual."""
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Auto-design network"); self.setMinimumWidth(460)
        from ..core.network_design import DesignOpts
        o = DesignOpts(); v = QVBoxLayout(self); g = QGroupBox("Parameters"); f = QFormLayout(g); self.sp = {}
        for key, lab, val, dec in (("smin", "Minimum slope (m/m)", o.smin, 4), ("smax", "Maximum channel slope (m/m); steeper → drop / steps", o.smax, 4), ("drop_single_max", "Single drop up to (m)", o.drop_single_max, 2),
                                   ("step_height", "Max riser per step (m)", o.step_height, 2), ("bak_spacing", "Max spacing of control boxes (m)", o.bak_spacing, 1), ("dead_end_radius", "Dead-end connection radius (m)", o.dead_end_radius, 0),
                                   ("max_fill", "Max fill ratio (d/D)", o.max_fill, 2), ("vmax", "Max velocity (m/s)", o.vmax, 2)):
            s = _spin(val, 0, 100000, dec, 0.1 if dec < 4 else 0.001); self.sp[key] = s; f.addRow(lab, s)
        v.addWidget(g)
        self.ck = QCheckBox("Turn the result into editable components (control boxes, drops, steps)"); self.ck.setChecked(True); v.addWidget(self.ck)
        self.ck2 = QCheckBox("Replace the components made by an earlier auto-design (my manual ones are kept)"); self.ck2.setChecked(True); v.addWidget(self.ck2)
        n = QLabel("Auto-design connects dead ends, fixes flat slopes, sizes the sections and adds drops/steps and control boxes. It rewrites channel sizes and offsets; use Undo to go back. "
                   "Manual drops/steps on a channel that auto-design also changes will be overwritten by the automatic result.")
        n.setWordWrap(True); n.setStyleSheet("color:#666;"); v.addWidget(n)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText("Run auto-design"); bb.accepted.connect(self.run); bb.rejected.connect(self.reject); v.addWidget(bb)

    def run(self):
        from ..core import network_design as ND
        w = self.win; o = ND.DesignOpts(**{k: s.value() for k, s in self.sp.items()}); out = {}
        def go():
            wd = tempfile.mkdtemp(prefix="swmmstudio_design_"); R = ND.design_network(w.inp, wd, o); out["R"] = R
            out["dropped"] = CP.reconcile(w.inp, w.road.components, R)
            if self.ck.isChecked(): out["cnt"] = CP.from_design(w.inp, w.road.components, R, replace_auto=self.ck2.isChecked())
        w.statusBar().showMessage("Running auto-design (this runs SWMM several times)…"); w.repaint()
        res = w._edit(go, "Auto-design finished")
        if res and "R" in out:
            R = out["R"]; bad = [x for x in R["log"] if x.get("jenis") == "slope_tak_terpenuhi"]
            msg = f"Auto-design done.\nDrops: {sum(s['tipe'] == 'terjun' for s in R['steps'])}   Steps: {sum(s['tipe'] == 'tangga' for s in R['steps'])}   Control boxes: {len(R['bak'])} (+{sum(n for _, n in R['bak_antara'])} intermediate)"
            if bad: msg += f"\nSlope not satisfiable on: {', '.join(x['link'] for x in bad[:10])}"
            if out.get("dropped"): msg += f"\nManual drops/steps replaced by the automatic result: {', '.join(out['dropped'])}"
            msg += "\nManual culverts and other manual components were re-applied."
            if "cnt" in out: msg += f"\nComponents created: {out['cnt']}"
            QMessageBox.information(self, "Auto-design", msg)
        self.accept()
