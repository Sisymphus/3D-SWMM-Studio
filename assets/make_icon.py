"""Menggambar logo SWMM Studio (desain asli) -> assets/swmmstudio.png + swmmstudio.ico. Jalankan: python assets/make_icon.py"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor, QLinearGradient, QPainterPath, QPen, QBrush
from PySide6.QtCore import Qt, QRectF, QPointF
HERE = os.path.dirname(os.path.abspath(__file__)); S = 1024

def draw():
    img = QImage(S, S, QImage.Format_ARGB32); img.fill(0); p = QPainter(img); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    bg = QPainterPath(); bg.addRoundedRect(QRectF(48, 48, S - 96, S - 96), 210, 210)
    g = QLinearGradient(0, 48, 0, S - 48); g.setColorAt(0, QColor("#12395f")); g.setColorAt(1, QColor("#0a2036")); p.fillPath(bg, g)
    # tetes air
    d = QPainterPath(); d.moveTo(512, 150); d.cubicTo(512, 150, 335, 360, 335, 470); d.cubicTo(335, 568, 414, 640, 512, 640); d.cubicTo(610, 640, 689, 568, 689, 470); d.cubicTo(689, 360, 512, 150, 512, 150)
    gd = QLinearGradient(0, 150, 0, 640); gd.setColorAt(0, QColor("#7fe3ff")); gd.setColorAt(1, QColor("#1aa3d9")); p.fillPath(d, gd)
    p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 90)); p.drawEllipse(QRectF(405, 380, 46, 110))
    # saluran terbuka (profil U) di bawah tetes
    ch = QPainterPath(); ch.moveTo(205, 590); ch.lineTo(205, 800); ch.lineTo(819, 800); ch.lineTo(819, 590)
    pen = QPen(QColor("#f3f7fb"), 52, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(ch)
    # muka air di dalam saluran (gelombang) + jaringan titik (node) di dasar
    w = QPainterPath(); w.moveTo(231, 700)
    w.cubicTo(311, 650, 391, 650, 471, 700); w.cubicTo(551, 750, 631, 750, 711, 700); w.cubicTo(751, 676, 781, 670, 793, 672)
    w.lineTo(793, 774); w.lineTo(231, 774); w.closeSubpath(); gw = QLinearGradient(0, 650, 0, 774); gw.setColorAt(0, QColor("#33b8ee")); gw.setColorAt(1, QColor("#1479b8")); p.fillPath(w, gw)
    p.setPen(Qt.NoPen); p.setBrush(QColor("#ffd54a"))
    for x in (350, 512, 674): p.drawEllipse(QPointF(x, 880), 24, 24)
    p.setPen(QPen(QColor("#ffd54a"), 12)); p.drawLine(374, 880, 488, 880); p.drawLine(536, 880, 650, 880)
    p.end(); return img

if __name__ == "__main__":
    app = QGuiApplication(sys.argv); img = draw(); out = os.path.join(HERE, "swmmstudio.png"); img.save(out)
    from PIL import Image
    Image.open(out).save(os.path.join(HERE, "swmmstudio.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok", out)
