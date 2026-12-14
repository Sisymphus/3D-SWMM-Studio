import sys
from PySide6.QtWidgets import QApplication
from .ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    from .ui.theme import apply_theme
    apply_theme(app)
    w = MainWindow(); w.show()
    if len(sys.argv) > 1:
        w.open_inp(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
