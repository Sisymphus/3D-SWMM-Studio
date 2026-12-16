import sys
from PySide6.QtWidgets import QApplication
from .ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    from .ui.theme import apply_theme
    apply_theme(app)
    import os
    from PySide6.QtGui import QIcon
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # exe (PyInstaller) atau dari source
    ico = os.path.join(base, "assets", "swmmstudio.png")
    if os.path.exists(ico): app.setWindowIcon(QIcon(ico))
    w = MainWindow(); w.show()
    if len(sys.argv) > 1:
        w.open_inp(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
