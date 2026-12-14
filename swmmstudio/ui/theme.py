"""Tema terang tetap (Fusion + palet eksplisit) supaya teks tidak ikut mode gelap Windows, plus helper ukuran window."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication, QWidget

TEXT = "#1f2328"


def light_palette() -> QPalette:
    p = QPalette(); C = QColor
    roles = {QPalette.Window: "#f3f4f6", QPalette.WindowText: TEXT, QPalette.Base: "#ffffff", QPalette.AlternateBase: "#f3f5f8",
             QPalette.Text: TEXT, QPalette.Button: "#eceef1", QPalette.ButtonText: TEXT, QPalette.BrightText: "#000000",
             QPalette.ToolTipBase: "#ffffe1", QPalette.ToolTipText: "#000000", QPalette.Highlight: "#1f6fb4", QPalette.HighlightedText: "#ffffff",
             QPalette.Link: "#1f6fb4", QPalette.PlaceholderText: "#8a9099", QPalette.Light: "#ffffff", QPalette.Midlight: "#e4e6ea",
             QPalette.Mid: "#c4c8ce", QPalette.Dark: "#9aa0a8", QPalette.Shadow: "#6b7078"}
    for r, c in roles.items(): p.setColor(r, C(c))
    for r in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText): p.setColor(QPalette.Disabled, r, C("#9aa0a8"))
    return p


def apply_theme(app: QApplication | None = None):
    app = app or QApplication.instance()
    try: app.styleHints().setColorScheme(Qt.ColorScheme.Light)      # Qt >= 6.8
    except Exception: pass
    app.setStyle("Fusion"); app.setPalette(light_palette())


def fit_dialog(w: QWidget, width: int, height: int):
    """resize dialog tapi tidak melebihi layar (laptop 768 px)."""
    scr = w.screen() or QApplication.primaryScreen()
    if scr is None: w.resize(width, height); return
    g = scr.availableGeometry(); w.resize(min(width, int(g.width() * 0.92)), min(height, int(g.height() * 0.90)))
