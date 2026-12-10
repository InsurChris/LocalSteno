"""Einblendung mit dem vorläufigen Text."""
import numpy as np

RATE = 16000

FESTSCHREIBEN_AB_S = 8.0
MINDESTTON_S = 0.8
STILLE_REST_S = 1.0


class Vorschaulauf:

    def __init__(self, ton_holen, erkennen, laenge=None, ausschnitt=None):
        if (laenge is None) != (ausschnitt is None):
            raise ValueError("laenge und ausschnitt nur zusammen angeben")
        self._ton_holen = ton_holen
        self._erkennen = erkennen
        self._laenge = laenge
        self._ausschnitt = ausschnitt
        self.versatz = 0
        self.fest = []
        self.offen = ""
        self.runden = 0
        self._zuletzt_laenge = 0

    def text(self):
        return " ".join(t for t in self.fest + [self.offen] if t).strip()

    def schritt(self):
        if self._ausschnitt is not None:
            gesamt = self._laenge()
        else:
            ton = self._ton_holen()
            gesamt = None if ton is None else len(ton)
        if gesamt is None or gesamt - self.versatz < MINDESTTON_S * RATE:
            return False
        if self.runden and gesamt - self._zuletzt_laenge < MINDESTTON_S * RATE:
            return False
        self._zuletzt_laenge = gesamt
        if self._ausschnitt is not None:
            rest = np.asarray(self._ausschnitt(self.versatz, None), dtype=np.float32)
        else:
            rest = np.asarray(ton[self.versatz:], dtype=np.float32)
        segmente = [(float(a), float(e), (t or "").strip())
                    for a, e, t in (self._erkennen(rest) or [])]
        self.runden += 1
        rest_s = len(rest) / RATE
        if not segmente:
            if rest_s > FESTSCHREIBEN_AB_S:
                self.versatz = max(self.versatz, gesamt - int(STILLE_REST_S * RATE))
            self.offen = ""
            return True
        if rest_s > FESTSCHREIBEN_AB_S and len(segmente) >= 2:
            fertig = segmente[:-1]
            self.fest.extend(t for _, _, t in fertig if t)
            ende = min(int(fertig[-1][1] * RATE), len(rest))
            self.versatz += max(ende, 0)
            self.offen = segmente[-1][2]
        else:
            self.offen = " ".join(t for _, _, t in segmente if t)
        return True


def kuerzen(text, hoechstens=420):
    text = (text or "").strip()
    if len(text) <= hoechstens:
        return text
    schnitt = text[-hoechstens:]
    leer = schnitt.find(" ")
    if 0 <= leer < 40:
        schnitt = schnitt[leer + 1:]
    return "… " + schnitt


def fenster_klasse():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QCursor, QGuiApplication
    from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

    class VorschauFenster(QWidget):
        def __init__(self):
            super().__init__(None, Qt.Tool | Qt.FramelessWindowHint
                             | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
                             | Qt.WindowTransparentForInput)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setFocusPolicy(Qt.NoFocus)
            aussen = QVBoxLayout(self)
            aussen.setContentsMargins(0, 0, 0, 0)
            self.karte = QFrame()
            self.karte.setObjectName("karte")
            self.karte.setStyleSheet(
                "QFrame#karte { background: rgba(26, 48, 91, 235); border-radius: 10px; }"
                "QLabel { color: #F7F5F3; font-family: 'Source Sans 3', 'Segoe UI'; }"
                "QLabel#zustand { color: #E8B89C; font-size: 9pt; }"
                "QLabel#text { font-size: 12pt; }")
            innen = QVBoxLayout(self.karte)
            innen.setContentsMargins(16, 10, 16, 12)
            innen.setSpacing(4)
            self.zustand = QLabel()
            self.zustand.setObjectName("zustand")
            self.text = QLabel()
            self.text.setObjectName("text")
            self.text.setWordWrap(True)
            self.text.setTextFormat(Qt.PlainText)
            innen.addWidget(self.zustand)
            innen.addWidget(self.text)
            aussen.addWidget(self.karte)

        def zeigen(self, text, zustand):
            import os, sys
            if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY"):
                return
            self.zustand.setText(zustand or "")
            self.text.setText(kuerzen(text) or "…")
            bildschirm = (QGuiApplication.screenAt(QCursor.pos())
                          or QGuiApplication.primaryScreen())
            flaeche = bildschirm.availableGeometry()
            breite = max(260, min(720, flaeche.width() - 32))
            self.setFixedWidth(breite)
            self.adjustSize()
            x = flaeche.x() + (flaeche.width() - breite) // 2
            y = flaeche.y() + flaeche.height() - self.height() - 48
            self.move(x, y)
            if not self.isVisible():
                self.show()

    return VorschauFenster
