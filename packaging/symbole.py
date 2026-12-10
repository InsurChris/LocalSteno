"""Zeichnet die beiden Programmsymbole. Aufruf: python packaging/symbole.py ZIELORDNER

Es entstehen Transkription.png und Diktat.png (1024 px) sowie je eine .ico für Windows.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

GROESSE = 1024


def _zeichnen(farbe, motiv):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    bild = QImage(GROESSE, GROESSE, QImage.Format.Format_ARGB32)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(farbe))
    p.drawRoundedRect(QRectF(0, 0, GROESSE, GROESSE), 200, 200)
    motiv(p)
    p.end()
    return bild


def _wellen(p):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor
    p.setBrush(QColor("#FFFFFF"))
    for i, hoehe in enumerate((0.3, 0.6, 1.0, 0.75, 0.45)):
        h = 560 * hoehe
        p.drawRoundedRect(QRectF(212 + i * 130, (GROESSE - h) / 2, 80, h), 40, 40)


def _mikrofon(p):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPen
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(QRectF(402, 180, 220, 400), 110, 110)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#FFFFFF"), 46, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(322, 300, 380, 400), 180 * 16, 180 * 16)
    p.drawLine(QPointF(512, 700), QPointF(512, 820))
    p.drawLine(QPointF(402, 840), QPointF(622, 840))


def zeichne(ordner):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication(["symbole"])
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    ziele = []
    for name, farbe, motiv in (("Transkription", "#1E2A44", _wellen), ("Diktat", "#1F6F5C", _mikrofon)):
        bild = _zeichnen(farbe, motiv)
        klein = bild.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
        for ziel, b in ((ordner / (name + ".png"), bild), (ordner / (name + ".ico"), klein)):
            if not b.save(str(ziel)):
                raise RuntimeError(f"Symbol nicht geschrieben: {ziel}")
            ziele.append(ziel)
    del app
    return ziele


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    for pfad in zeichne(sys.argv[1]):
        print(pfad)
