"""Shortcut keyboard untuk seluruh tombol ribbon + Esc + command palette.

Masalah lama: menu klasik disembunyikan (tampilan Revit) dan Qt tidak mengaktifkan shortcut QAction di menubar yang
tersembunyi -> Ctrl+Z / Ctrl+Y dll. mati.  Di sini semua shortcut menu dipindah ke QShortcut tingkat jendela.

Aturan:
  * Huruf tunggal (S, M, J, L, ...) dan Shift+huruf hanya aktif di tab '2D Network' dan bila fokus bukan kotak teks.
  * Ctrl+Shift+huruf / Ctrl+Alt+huruf aktif di semua tab kecuali tab Drawing (CAD) dan kotak teks.
  * Esc  : batalkan alat yang sedang jalan -> kembali ke Select; tekan lagi = batal pilih semua.
  * Ctrl+Shift+P atau Ctrl+/ : daftar semua perintah + shortcut (ketik untuk mencari, Enter = jalankan).
"""
from __future__ import annotations
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut, QAction
from PySide6.QtWidgets import (QApplication, QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit, QComboBox, QDialog, QVBoxLayout,
                               QTableWidget, QTableWidgetItem, QHeaderView, QLabel, QAbstractItemView)

# (tab, awal teks tombol) -> key
EXPLICIT = {
    ("Modify", "Select"): "S", ("Modify", "Region"): "G", ("Modify", "Pan"): "H", ("Modify", "Properties"): "P", ("Modify", "Move"): "M",
    ("Modify", "Delete"): "X", ("Modify", "Reverse"): "V", ("Modify", "Group edit"): "Shift+E", ("Modify", "Group delete"): "Shift+X",
    ("Drainage", "Junction"): "J", ("Drainage", "Outfall"): "O", ("Drainage", "Reservoir"): "R", ("Drainage", "Channel"): "L",
    ("Drainage", "Catchment") : "C", ("Drainage", "Link catchment"): "K", ("Drainage", "Split flow…"): "Shift+K", ("Drainage", "Split catchment"): "Shift+S", ("Drainage", "Divide into N…"): "Shift+D", ("Drainage", "Reservoir rain"): "Shift+R",
    ("Analyze", "Top elevation flat / sloped"): "Shift+T", ("Analyze", "Precast fit add / cut"): "Shift+U", ("Drainage", "Design inverts"): "Shift+I", ("Drainage", "Precast auto-size"): "Shift+P", ("Drainage", "Renumber junctions"): "Shift+N", ("Drainage", "Control box"): "B", ("Drainage", "Drop"): "D",
    ("Drainage", "Stepped channel"): "T", ("Drainage", "Culvert"): "U", ("Drainage", "Inlet / grating"): "I",
    ("Drainage", "Auto- design"): "Shift+A", ("Drainage", "Catchment outlets"): "Shift+O", ("Drainage", "Reservoir report"): "Shift+V",
    ("Analyze", "Run"): "F9", ("Analyze", "Problems"): "W", ("Analyze", "Links Q/Qfull"): "Q", ("Analyze", "Nodes depth"): "N",
    ("Analyze", "Clear colors"): "Shift+C",
}
EXPLICIT.update({("Drainage", "Road centreline"): "Ctrl+Alt+Shift+R", ("Drainage", "Edit road widths"): "Ctrl+Alt+Shift+E", ("Drainage", "Delete road"): "Ctrl+Alt+Shift+D"})   # eksplisit supaya shortcut otomatis tombol lain tidak bergeser
CAD_TABS = {"Draw"}
FIXED_STATIC = [("Undo", "Ctrl+Z"), ("Redo", "Ctrl+Y"), ("Redo (alt)", "Ctrl+Shift+Z"), ("Save", "Ctrl+S"), ("Run simulation", "F5"),
                ("Edit selected object", "F2"), ("Delete selected", "Del"), ("Back to Select / clear selection", "Esc"), ("Animation play/pause", "F6"),
                ("Commands & shortcuts", "Ctrl+Shift+P / Ctrl+/")]


def _norm(seq: str) -> str:
    return QKeySequence(seq).toString(QKeySequence.PortableText)


class KeyManager(QObject):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.map = {}; self.entries = []
        self._move_menu_shortcuts(); self._assign(); self._tooltips()
        QApplication.instance().installEventFilter(self)
        for s in ("Ctrl+Shift+P", "Ctrl+/"): QShortcut(QKeySequence(s), win, activated=self.palette)

    # ---------------------------------------------------------------- pindahkan shortcut menu -> QShortcut
    def _move_menu_shortcuts(self):
        self.used = set(); self.sc = []
        for a in self.win.findChildren(QAction):
            ks = a.shortcut()
            if ks.isEmpty(): continue
            seq = ks.toString(QKeySequence.PortableText); self.used.add(seq)
            a.setShortcut(QKeySequence())
            self.sc.append(QShortcut(ks, self.win, activated=lambda a=a: a.trigger() if a.isEnabled() else None))
        for k in ("Ctrl+Z", "Ctrl+Y", "Ctrl+Shift+Z", "F9", "Esc", "Del", "Ctrl+Shift+P", "Ctrl+/", "F6", "F5", "F2"): self.used.add(_norm(k))

    # ---------------------------------------------------------------- penugasan key ke tombol ribbon
    def _assign(self):
        from .revit_ui import REG
        self.entries = [e for e in REG if e["tab"] and e["tab"] not in CAD_TABS]
        taken = set(self.used)
        for e in self.entries:
            k = EXPLICIT.get((e["tab"], e["text"])) or next((v for (t, p), v in EXPLICIT.items() if t == e["tab"] and e["text"].startswith(p) and p == e["text"]), None)
            if k and _norm(k) not in taken: e["key"] = _norm(k); taken.add(e["key"])
        pools = ("Shift+{}", "Ctrl+Shift+{}", "Ctrl+Alt+{}", "Alt+Shift+{}", "Ctrl+Alt+Shift+{}")
        for e in self.entries:
            if e["key"]: continue
            letters = [c.upper() for c in e["text"] if c.isalpha()] + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
            for pool in pools:
                hit = next((pool.format(c) for c in letters if c != "Z" and _norm(pool.format(c)) not in taken), None)
                if hit:
                    e["key"] = _norm(hit); taken.add(e["key"]); break
        self.map = {}
        for e in self.entries:
            if e["key"]: self.map.setdefault(e["key"], e)

    def _tooltips(self):
        for e in self.entries:
            if e["key"] and "[" not in e["btn"].toolTip(): e["btn"].setToolTip(f"{e['tip']}   [{e['key']}]")

    # ---------------------------------------------------------------- event filter
    def _text_focus(self):
        fw = QApplication.focusWidget()
        return isinstance(fw, (QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit)) or (isinstance(fw, QComboBox) and fw.isEditable())

    def eventFilter(self, obj, ev):
        if ev.type() != QEvent.KeyPress or QApplication.activeModalWidget() is not None or not self.win.isActiveWindow(): return False
        if self._text_focus(): return False
        w = self.win; cur = w.tabs.currentWidget(); on_net = cur is w.net_panel
        if getattr(w, "cad", None) is not None and cur is w.cad: return False
        key = QKeySequence(ev.keyCombination()).toString(QKeySequence.PortableText)
        if key == "Esc":
            if on_net: self.escape(); return True
            return False
        e = self.map.get(key)
        if e is None: return False
        mods = ev.modifiers()
        simple = not (mods & (Qt.ControlModifier | Qt.AltModifier))
        if simple and not on_net: return False
        if not e["btn"].isEnabled(): return False
        e["btn"].click(); return True

    def escape(self):
        w = self.win; nv = w.net_view
        busy = (nv.tool not in (None, "select")) or nv.pending is not None or bool(nv.poly) or nv.measure or bool(nv.mpts)
        nv.mpts = []
        if nv.measure and hasattr(w, "net_panel") and hasattr(w.net_panel, "bm"): w.net_panel.bm.setChecked(False)
        w._tool_cancel()
        if busy:
            self.select_tool(); w.statusBar().showMessage("Select tool"); return
        if nv.sel_nodes or nv.sel_links or nv.sel_node or nv.sel:
            nv.sel_nodes, nv.sel_links, nv.sel_node = set(), set(), None; nv.set_selected(None); nv.update()
            try: w.props.refresh()
            except Exception: pass
            w.statusBar().showMessage("Selection cleared")

    def select_tool(self):
        btn = self.win.net_panel.tool_btn.get("select")
        if btn is not None: btn.setChecked(True)
        self.win.net_view.tool = "select"; self.win.net_view.setFocus(); self.win.net_view.update()

    # ---------------------------------------------------------------- palette / daftar
    def rows(self):
        out = [(f"{e['tab']} › {e['panel']} › {e['text']}", e["key"] or "", e) for e in self.entries]
        out += [(t, k, None) for t, k in FIXED_STATIC]
        return out

    def palette(self):
        d = PaletteDialog(self.win, self); d.exec()


class PaletteDialog(QDialog):
    def __init__(self, win, km):
        super().__init__(win); self.km = km; self.setWindowTitle("Commands & shortcuts"); self.resize(620, 560)
        lay = QVBoxLayout(self); self.ed = QLineEdit(); self.ed.setPlaceholderText("Type to search… Enter = run   (Esc = close)"); lay.addWidget(self.ed)
        self.t = QTableWidget(0, 2); self.t.setHorizontalHeaderLabels(["Command", "Shortcut"]); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.setSelectionMode(QAbstractItemView.SingleSelection)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents); lay.addWidget(self.t, 1)
        lay.addWidget(QLabel("Single letters / Shift+letter work on the 2D Network tab; Ctrl+Shift / Ctrl+Alt combos work on every tab except Drawing."))
        self.rows = km.rows(); self.ed.textChanged.connect(self.fill); self.ed.returnPressed.connect(self.run); self.t.cellDoubleClicked.connect(lambda *_: self.run()); self.fill()

    def fill(self):
        q = self.ed.text().lower().split(); self.vis = [r for r in self.rows if all(w in (r[0] + " " + r[1]).lower() for w in q)]
        self.t.setRowCount(len(self.vis))
        for i, (n, k, _e) in enumerate(self.vis): self.t.setItem(i, 0, QTableWidgetItem(n)); self.t.setItem(i, 1, QTableWidgetItem(k))
        if self.vis: self.t.selectRow(0)

    def run(self):
        r = self.t.currentRow()
        if r < 0 or r >= len(self.vis): return
        e = self.vis[r][2]
        if e is None: return
        self.accept(); e["btn"].click()
