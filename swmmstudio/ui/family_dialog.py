"""Family Manager: type Road / Channel / Raise dengan parameter yang bisa diedit; perubahan type merambat ke semua instance."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QListWidget, QTableWidget, QTableWidgetItem, QInputDialog, QComboBox, QMessageBox)
from ..core import families as FM, quantities as Q


class FamilyDialog(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Family Manager"); self.resize(860, 520)
        FM.seed(win.road)
        self.cat = QComboBox(); self.cat.addItems(FM.CATS); self.lst = QListWidget(); self.tb = QTableWidget(0, 2); self.tb.setHorizontalHeaderLabels(["Parameter", "Value"])
        self.tb.horizontalHeader().setStretchLastSection(True); self.info = QLabel(""); self._rows = []
        b = lambda t, f: (lambda x: (x.clicked.connect(f), x)[1])(QPushButton(t))
        left = QVBoxLayout(); left.addWidget(self.cat); left.addWidget(self.lst, 1)
        for t, f in (("New (duplicate)", self.dup), ("Delete", self.rm)): left.addWidget(b(t, f))
        right = QVBoxLayout(); right.addWidget(self.tb, 1); right.addWidget(self.info)
        r2 = QHBoxLayout()
        for t, f in (("Save type (updates all instances)", self.save), ("Apply to selection", self.apply), ("Road designer…", win.road_designer)): r2.addWidget(b(t, f))
        right.addLayout(r2); row = QHBoxLayout(); row.addLayout(left, 1); row.addLayout(right, 3); self.setLayout(row)
        self.cat.currentIndexChanged.connect(self.fill); self.lst.currentRowChanged.connect(self.show_type); self.fill()

    def name(self): it = self.lst.currentItem(); return it.text().split("  [")[0] if it else ""

    def fill(self):
        c = self.cat.currentText(); self.lst.clear()
        for n in FM.names(self.win.road, c): self.lst.addItem(f"{n}  [{len(FM.users(self.win.road, c, n))}]")
        if self.lst.count(): self.lst.setCurrentRow(0)

    def show_type(self, *_):
        n = self.name(); c = self.cat.currentText(); self.tb.setRowCount(0); self._rows = []
        if not n: return
        p = FM.get(self.win.road, c, n)
        if c == "Road":
            for side in ("right", "left"):
                for i, s in enumerate(p.get(side) or []): self._rows.append((side, i, f"{'R' if side == 'right' else 'L'}  {s[0]}", s[1]))
            if not p.get("left"): self.info.setText("Left side = mirror of right (copy strips to make it different).")
        else:
            for k, v in p.items():
                if isinstance(v, (int, float, str)): self._rows.append((k, None, k, v))
        self.tb.setRowCount(len(self._rows))
        for r, (_a, _b, lab, v) in enumerate(self._rows):
            it = QTableWidgetItem(lab); it.setFlags(Qt.ItemIsEnabled); self.tb.setItem(r, 0, it); self.tb.setItem(r, 1, QTableWidgetItem(str(v)))
        self.info.setText(f"Used by: {', '.join(FM.users(self.win.road, c, n)[:12]) or '-'}   (width 0 = strip absent)" if c == "Road" else f"Used by: {', '.join(FM.users(self.win.road, c, n)[:12]) or '-'}")

    def dup(self):
        c, n = self.cat.currentText(), self.name()
        new, ok = QInputDialog.getText(self, "New type", "Name:", text=n + " copy")
        if ok and new and new not in FM.names(self.win.road, c):
            p = FM.get(self.win.road, c, n); p["name"] = new if c == "Road" else p.get("name", new); FM.put(self.win.road, c, new, p); self.win.dirty = True; self.fill()

    def rm(self):
        try: FM.delete(self.win.road, self.cat.currentText(), self.name()); self.win.dirty = True; self.fill()
        except ValueError as e: QMessageBox.information(self, "Cannot delete", str(e))

    def _edited(self):
        c, n = self.cat.currentText(), self.name(); p = FM.get(self.win.road, c, n)
        for r, (a, b, _l, old) in enumerate(self._rows):
            t = self.tb.item(r, 1).text().strip()
            try: v = float(t) if not isinstance(old, str) else t
            except ValueError: raise ValueError(f"Not a number: {t}")
            if c == "Road": p[a][b][1] = v
            else: p[a] = v
        return c, n, p

    def save(self):
        try: c, n, p = self._edited()
        except ValueError as e: QMessageBox.warning(self, "Value", str(e)); return
        w = self.win; FM.put(w.road, c, n, p); us = FM.users(w.road, c, n); w.dirty = True
        if c == "Channel": FM.assign(w.road, c, n, us)
        elif c == "Raise": self._raise(us, n)
        w.net_view.set_model(w.inp, w.road, w.site if hasattr(w, "site") else None, keep_view=True); self.fill()
        w.statusBar().showMessage(f"Type '{n}' saved; {len(us)} instance(s) updated")

    def _raise(self, links, n):
        """Pasang aturan tinggi per saluran; yang gagal (mis. invert di atas top yang diminta) dilewati dan penunjuk type-nya dicabut."""
        w = self.win; p = FM.get(w.road, "Raise", n); bad = []
        def fn():
            for l in links:
                try: Q.fit_top(w.inp, w.road, l, p["mode"], p["extra"], p["value"])
                except (ValueError, KeyError) as e: bad.append(f"{l}: {e}"); w.road.fam_of.get(l, {}).pop("Raise", None)
        w._edit(fn, "family raise"); w.statusBar().showMessage(f"Raise type '{n}': {len(links) - len(bad)} applied, {len(bad)} skipped")
        if bad: QMessageBox.information(self, "Raise", "Skipped:\n" + "\n".join(bad[:15]))

    def apply(self):
        w = self.win; c, n = self.cat.currentText(), self.name()
        if not n: return
        if c == "Road":
            r, ok = QInputDialog.getItem(self, "Apply to road", "Road:", list(w.road.roads), 0, False)
            if ok: FM.assign(w.road, c, n, [r])
        else:
            sel = sorted(set(getattr(w.net_view, "sel_links", ()) or ([w.net_view.sel] if w.net_view.sel in w.conduits else [])))
            if not sel: QMessageBox.information(self, "Selection", "Select one or more channels in the 2D view first."); return
            FM.assign(w.road, c, n, sel)
            if c == "Raise": self._raise(sel, n)
        w.dirty = True; w.net_view.set_model(w.inp, w.road, w.site if hasattr(w, "site") else None, keep_view=True); self.fill()
