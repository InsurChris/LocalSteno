"""Symbol im Infobereich, Menü und Dialoge des Diktats."""
import sys

import sprache
sprache.qt_einhaengen()

from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QMessageBox,
                               QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

FARBE = {
    "grund": "#F7F5F3",
    "karte": "#FBFAF8",
    "text": "#222A39",
    "navy": "#1A305B",
    "akzent": "#AE5832",
    "rand": "#E0DCD6",
    "leise": "#6B6F76",
}

ZIEL_FACHBEGRIFF = "fachbegriff"
ZIEL_PERSONENNAME = "personenname"
_ZIELE = (("Fachbegriff", ZIEL_FACHBEGRIFF), ("Personenname", ZIEL_PERSONENNAME))

_STIL = f"""
QDialog {{ background: {FARBE['grund']}; }}
QLabel {{ color: {FARBE['text']}; font-family: 'Source Sans 3', 'Segoe UI'; font-size: 10.5pt; }}
QLabel#kopf {{ background: {FARBE['navy']}; color: #F7F5F3; padding: 12px 16px;
              font-family: Merriweather, Georgia, serif; font-size: 13pt; font-weight: bold; }}
QLabel#paar {{ font-size: 11pt; }}
QLabel#warnung {{ color: {FARBE['akzent']}; font-size: 9.5pt; }}
QLabel#leise {{ color: {FARBE['leise']}; font-size: 9.5pt; }}
QWidget#karte {{ background: {FARBE['karte']}; border: 1px solid {FARBE['rand']};
                 border-radius: 8px; }}
QCheckBox {{ color: {FARBE['text']}; font-family: 'Source Sans 3', 'Segoe UI';
             font-size: 11pt; }}
QComboBox {{ font-family: 'Source Sans 3', 'Segoe UI'; padding: 2px 6px;
             border: 1px solid {FARBE['rand']}; border-radius: 6px;
             color: {FARBE['text']}; background: {FARBE['karte']};
             selection-color: {FARBE['grund']}; selection-background-color: {FARBE['navy']}; }}
QComboBox:disabled {{ color: {FARBE['leise']}; background: {FARBE['karte']}; }}
QComboBox QAbstractItemView {{ color: {FARBE['text']}; background: {FARBE['karte']};
             selection-color: {FARBE['grund']}; selection-background-color: {FARBE['navy']}; }}
QComboBox QAbstractItemView:disabled {{ color: {FARBE['leise']}; }}
QPushButton {{ font-family: 'Source Sans 3', 'Segoe UI'; font-size: 10.5pt; padding: 6px 16px;
               border-radius: 8px; border: 1px solid {FARBE['rand']}; background: {FARBE['karte']};
               color: {FARBE['text']}; }}
QPushButton#haupt {{ background: {FARBE['navy']}; color: #F7F5F3; border-color: {FARBE['navy']}; }}
QScrollArea {{ border: none; background: {FARBE['grund']}; }}
QWidget#liste {{ background: {FARBE['grund']}; }}
"""


def _html(text):
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Bruecke(QObject):
    download = Signal(str, str, str)
    fenster = Signal(object)
    vorschau = Signal(str, str)
    vorschau_weg = Signal()


class TrayAnzeige(QObject):
    zeigen = Signal(str, str)

    def __init__(self, tray, symbol):
        super().__init__()
        self._tray = tray
        self._symbol = symbol
        self.zeigen.connect(self._setzen, Qt.QueuedConnection)

    @Slot(str, str)
    def _setzen(self, tooltip, farbe):
        try:
            self._tray.setToolTip(tooltip)
            self._tray.setIcon(self._symbol(farbe))
        except Exception:
            pass


class KorrekturFenster(QDialog):

    def __init__(self, paare, on_uebernehmen=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Diktat – Korrekturen lernen")
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(_STIL)
        self.setMinimumWidth(520)
        self._on_uebernehmen = on_uebernehmen
        self.zeilen = []

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 12)
        aussen.setSpacing(10)
        kopf = QLabel("Korrekturen lernen")
        kopf.setObjectName("kopf")
        aussen.addWidget(kopf)

        erklaerung = QLabel(
            "Gefunden im Abgleich deiner Markierung mit dem letzten Diktat. "
            "Hak an, was künftig automatisch ersetzt werden soll.")
        erklaerung.setWordWrap(True)
        erklaerung.setContentsMargins(16, 0, 16, 0)
        aussen.addWidget(erklaerung)

        liste = QWidget()
        liste.setObjectName("liste")
        liste.setAttribute(Qt.WA_StyledBackground, True)
        spalte = QVBoxLayout(liste)
        spalte.setContentsMargins(16, 0, 16, 0)
        spalte.setSpacing(8)
        for paar in paare:
            spalte.addWidget(self._karte(paar))
        spalte.addStretch(1)
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rollen.setWidget(liste)
        rollen.setMinimumHeight(min(420, 20 + 78 * len(paare)))
        rollen.setMaximumHeight(460)
        aussen.addWidget(rollen)

        self.hinweis = QLabel("")
        self.hinweis.setObjectName("warnung")
        self.hinweis.setWordWrap(True)
        self.hinweis.setContentsMargins(16, 0, 16, 0)
        self.hinweis.hide()
        aussen.addWidget(self.hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.setContentsMargins(16, 0, 16, 0)
        knoepfe.addStretch(1)
        self.abbrechen = QPushButton("Abbrechen")
        self.abbrechen.clicked.connect(self.reject)
        self.uebernehmen = QPushButton("Übernehmen")
        self.uebernehmen.setObjectName("haupt")
        self.uebernehmen.setDefault(True)
        self.uebernehmen.clicked.connect(self._uebernehmen)
        knoepfe.addWidget(self.abbrechen)
        knoepfe.addWidget(self.uebernehmen)
        aussen.addLayout(knoepfe)

    def _karte(self, paar):
        karte = QWidget()
        karte.setObjectName("karte")
        karte.setAttribute(Qt.WA_StyledBackground, True)
        innen = QVBoxLayout(karte)
        innen.setContentsMargins(12, 8, 12, 8)
        innen.setSpacing(4)

        oben = QHBoxLayout()
        haken = QCheckBox()
        haken.setChecked(False)
        haken.toggled.connect(self._hinweis_leeren)
        etikett = QLabel(f"<b>{_html(paar.falsch)}</b>&nbsp;&nbsp;→&nbsp;&nbsp;"
                         f"<b>{_html(paar.richtig)}</b>")
        etikett.setWordWrap(True)
        etikett.setObjectName("paar")
        etikett.setAccessibleName(f"{paar.falsch} wird zu {paar.richtig}")
        haken.setAccessibleName(f"{paar.falsch} → {paar.richtig} übernehmen")
        etikett.mousePressEvent = lambda _e, h=haken: (h.toggle() if h.isEnabled() else None)
        ziel = QComboBox()
        for anzeige, wert in _ZIELE:
            ziel.addItem(anzeige, wert)
        ziel.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        ziel.setMinimumWidth(130)
        ziel.setAccessibleName("Ziel der Korrektur")
        oben.addWidget(haken, 0, Qt.AlignTop)
        oben.addWidget(etikett, 1)
        oben.addWidget(ziel, 0, Qt.AlignTop)
        innen.addLayout(oben)

        if paar.vorhanden:
            haken.setEnabled(False)
            ziel.setEnabled(False)
            hinweis = QLabel("schon eingetragen")
            hinweis.setObjectName("leise")
            innen.addWidget(hinweis)
        for text in paar.warnungen:
            warnung = QLabel("⚠ " + sprache.tr(text))
            warnung.setObjectName("warnung")
            warnung.setWordWrap(True)
            innen.addWidget(warnung)
        self.zeilen.append((paar, haken, ziel))
        return karte

    def auswahl(self):
        return [(paar, ziel.currentData()) for paar, haken, ziel in self.zeilen
                if haken.isEnabled() and haken.isChecked()]

    def _hinweis_leeren(self, _aktiv=False):
        if not self.hinweis.isHidden() and self.auswahl():
            self.hinweis.clear()
            self.hinweis.hide()

    def _uebernehmen(self):
        auswahl = self.auswahl()
        if not auswahl:
            waehlbar = any(h.isEnabled() for _, h, _ in self.zeilen)
            text = ("Bitte zuerst mindestens einen Eintrag anhaken."
                    if waehlbar else "Alle Einträge sind schon eingetragen.")
            self.hinweis.setText(sprache.tr(text))
            self.hinweis.show()
            return
        if self._on_uebernehmen is not None:
            self._on_uebernehmen(auswahl)
        self.accept()

    def zeigen(self):
        self.show()
        self.raise_()
        self.activateWindow()
        try:
            import diktat_einfuegen
            diktat_einfuegen.hole_fenster_nach_vorn(int(self.winId()))
        except Exception:
            pass


def datei_oeffnen(pfad):
    return QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))


AUSWAHLEN = (
    ("Modell", "modell", (("turbo – schnell", "turbo"),
                          ("large-v3 – genau, langsamer", "large-v3"))),
    ("Rechnen auf", "geraet", (("Prozessor (Arbeitsspeicher)", "cpu"),
                               ("Apple-Chip (Metal)" if sys.platform == "darwin"
                                else "Grafikkarte", "cuda"))),
    ("Suchbreite", "beam_size", (("1 – schnell", "1"), ("5 – genau", "5"))),
    ("Letztes Diktat aufbewahren", "letztes_diktat_min",
     (("5 min", "5"), ("10 min", "10"), ("30 min", "30"))),
    ("Speicher freigeben nach Leerlauf", "speicher_freigeben_min",
     (("nie", "0"), ("5 min", "5"), ("15 min", "15"), ("30 min", "30"), ("60 min", "60"))),
    ("Ton und Text aufheben (nur dieser Mac)" if sys.platform == "darwin"
     else "Ton und Text aufheben (nur dieser PC)", "nutzung_aufheben_tage",
     (("aus – sofort löschen", "0"), ("3 Tage", "3"), ("7 Tage", "7"), ("30 Tage", "30"))),
    ("Erkennungssprache", "sprache",
     (("Deutsch", "de"), ("English", "en"), ("Automatisch", "auto"))),
)
_OBEN, _UNTEN = AUSWAHLEN[:3], AUSWAHLEN[3:]
AUTOSTART_OPTIONEN = (("Aus", "aus"),
                      ("Nur Tastenerkennung (Modell beim ersten Diktat)", "taste"),
                      ("Voll (Modell sofort laden)", "voll"))
SCHALTER = (
    ("Live-Vorschau beim Diktieren", "vorschau"),
    ("Lange Diktate schon beim Sprechen erkennen", "abschnitte_vorab"),
    ("Signalton", "signalton"),
    ("Lernen per Strg + Diktattaste", "korrektur_lernen"),
    ("Modell erst beim ersten Diktat laden (ab nächstem Start)", "modell_erst_bei_bedarf"),
)
if sys.platform == "darwin":
    # Mac: kein Ziffernblock noetig - Control + Diktattaste (jede gewaehlte Taste) oder Menuepunkt
    SCHALTER = tuple(("Lernen per Control + Diktattaste", s) if s == "korrektur_lernen" else (t, s)
                     for t, s in SCHALTER)


def lernen_schalter_text(diktat, hk=None, plattform=None):
    """Ehrliche Beschriftung des Lern-Schalters passend zur aktuellen Diktattaste."""
    plat = plattform or sys.platform
    if plat == "darwin":
        return "Lernen per Control + Diktattaste"
    taste = getattr(diktat, "taste", None)
    if plat.startswith("linux") and getattr(taste, "backend", None) in ("portal", "portal-wartet"):
        return "Lernen per Portal-Kürzel (Standard: Strg + F9)"
    hk = hk if hk is not None else _hotkey_modul()
    if hk is None:
        return "Lernen per Strg + Diktattaste"
    aktuell = str(diktat.cfg.get("diktattaste", "")).strip().lower()
    zeichen = str(diktat.cfg.get("diktattaste_zeichen", ""))
    if plat == "win32":
        tasten_map = getattr(hk, "DIKTATTASTEN", {}) or {}
        eintrag = tasten_map.get(aktuell)
        frei = getattr(hk, "freie_nummer", lambda _w: None)(aktuell)
        ist_sonder = (bool(eintrag[2]) if eintrag and len(eintrag) > 2
                      else (frei in getattr(hk, "SONDERTASTEN_NUMMERN", ())))
        if ist_sonder:
            return "Lernen (mit dieser Steuertaste kein Kürzel)"
    elif plat.startswith("linux"):
        frei = getattr(hk, "freie_nummer", lambda _w: None)(aktuell)
        if aktuell == "rechte_strg" or frei in getattr(hk, "STRG_CODES", ()):
            return "Lernen (mit dieser Steuertaste kein Kürzel)"
    name_fn = getattr(hk, "diktattaste_name", None)
    if name_fn is None:
        return "Lernen per Strg + Diktattaste"
    name = name_fn(aktuell, zeichen) if getattr(hk, "FREIE_TASTE", False) else name_fn(aktuell)
    return f"Lernen per Strg + {name}"


def diktattasten():
    try:
        import diktat_hotkey
    except Exception:
        return ()
    tasten = getattr(diktat_hotkey, "DIKTATTASTEN", None) or {}
    return tuple((werte[0], wert) for wert, werte in tasten.items())


def _hotkey_modul():
    try:
        import diktat_hotkey
        return diktat_hotkey
    except Exception:
        return None


class TasteFestlegenDialog(QDialog):

    def __init__(self, hk, parent=None):
        super().__init__(parent)
        self.hk = hk
        self.nummer = None
        self.zeichen = ""
        self.setWindowTitle("Diktat — eigene Taste festlegen")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self)
        geeignet = getattr(hk, "FESTLEGEN_GEEIGNET",
                           "F-Tasten (am MacBook mit fn), rechte ⌥ oder ⌘,\n"
                           "Tasten einer externen Tastatur")
        self.hinweis = QLabel(
            "Drücke jetzt die Taste, die das Diktat starten soll.\n\n"
            f"Gut geeignet: {geeignet}. Die Taste gilt sofort.")
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        self.gewaehlt = QLabel("")
        self.gewaehlt.setWordWrap(True)
        lay.addWidget(self.gewaehlt)
        knoepfe = QHBoxLayout()
        self.ok = QPushButton("Übernehmen")
        self.ok.setEnabled(False)
        self.ok.setFocusPolicy(Qt.NoFocus)
        self.ok.clicked.connect(self.accept)
        ab = QPushButton("Abbrechen")
        ab.setFocusPolicy(Qt.NoFocus)
        ab.clicked.connect(self.reject)
        knoepfe.addStretch(1)
        knoepfe.addWidget(ab)
        knoepfe.addWidget(self.ok)
        lay.addLayout(knoepfe)
        self.setMinimumWidth(460)

    def taste_merken(self, nummer, zeichen=""):
        self.nummer, self.zeichen = int(nummer), zeichen or ""
        name = self.hk.tastenname(self.nummer, self.zeichen)
        tippt = (self.nummer in self.hk.TIPPTASTEN_NUMMERN
                 or (self.zeichen.strip() and self.nummer not in self.hk.TASTEN_NAMEN))
        text = f"Gewählt: <b>{name}</b>"
        if tippt:
            text += ("<br><br>⚠ Diese Taste tippt danach in <b>keinem</b> Programm mehr, "
                     "weil Diktat sie abfängt. Wirklich diese Taste?")
        self.gewaehlt.setText(text)
        self.ok.setEnabled(True)
        self.ok.setText("Trotzdem übernehmen" if tippt else "Übernehmen")

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            return
        zeichen = event.text() or ""
        nummer = tastennummer_aus_qt(self.hk, event.nativeVirtualKey(),
                                     event.nativeScanCode(), event.key(), zeichen)
        if nummer is None:
            return
        self.taste_merken(nummer, zeichen)
        event.accept()


def tastennummer_aus_qt(hk, native_vk, native_scan, qt_taste, zeichen=""):
    umrechnen = getattr(hk, "qt_tastennummer", None)
    if umrechnen is not None:
        return umrechnen(native_vk, native_scan)
    if native_vk == 0 and not zeichen and qt_taste != Qt.Key_A:
        return None
    return int(native_vk)


def tasten_menue_bauen(unter, diktat, tasten, aktionen=None):
    aktionen = {} if aktionen is None else aktionen
    hk = _hotkey_modul()

    def fuellen():
        unter.clear()
        gruppe = QActionGroup(unter)
        gruppe.setExclusive(True)
        aktuell = str(diktat.cfg.get("diktattaste", "")).strip().lower()
        for anzeige, wert in tasten:
            a = QAction(anzeige, unter, checkable=True)
            a.setChecked(aktuell == wert)
            a.triggered.connect(lambda _=False, w=wert:
                                diktat.einstellung_setzen("diktattaste", w))
            gruppe.addAction(a)
            unter.addAction(a)
            aktionen[("diktattaste", wert)] = a
        if hk is not None and getattr(hk, "FREIE_TASTE", False):
            unter.addSeparator()
            if hk.freie_nummer(aktuell) is not None:
                name = hk.diktattaste_name(aktuell, str(diktat.cfg.get("diktattaste_zeichen", "")))
                a = QAction(f"Eigene Taste: {name}", unter, checkable=True)
                a.setChecked(True)
                gruppe.addAction(a)
                unter.addAction(a)
                aktionen[("diktattaste", "frei")] = a
            f = QAction("Eigene Taste festlegen …", unter)
            f.triggered.connect(lambda: eigene_taste_festlegen(diktat))
            unter.addAction(f)
            aktionen[("diktattaste", "festlegen")] = f

    def _frei_stand():
        aktuell = str(diktat.cfg.get("diktattaste", "")).strip().lower()
        return hk is not None and getattr(hk, "FREIE_TASTE", False) and hk.freie_nummer(aktuell) is not None

    stand = {"frei": None}

    def auffrischen():
        # Nicht bei jedem Öffnen neu bauen: Unter Linux zeigt GNOME das Menü über D-Bus
        # (dbusmenu) und klickt auf die Kennungen, die es vorher gelesen hat. Ein Neubau in
        # aboutToShow vergibt neue Kennungen, der Klick ging dann ins Leere. Nur wenn sich die
        # Einträge selbst ändern (eigene Taste hinzu/weg), wird neu gebaut, sonst nur der Haken.
        frei = _frei_stand()
        if frei != stand["frei"]:
            stand["frei"] = frei
            fuellen()
            return
        aktuell = str(diktat.cfg.get("diktattaste", "")).strip().lower()
        for anzeige, wert in tasten:
            a = aktionen.get(("diktattaste", wert))
            if a is not None:
                a.setChecked(aktuell == wert)

    stand["frei"] = _frei_stand()
    fuellen()
    unter.aboutToShow.connect(auffrischen)
    return aktionen


def eigene_taste_festlegen(diktat, parent=None, dialog=None):
    hk = _hotkey_modul()
    if hk is None or not getattr(hk, "FREIE_TASTE", False):
        return None
    taste = getattr(diktat, "taste", None)
    if taste is not None:
        taste.pausiert = True
    try:
        d = dialog or TasteFestlegenDialog(hk, parent)
        d.show()
        d.raise_()
        d.activateWindow()
        if d.exec() != QDialog.Accepted or d.nummer is None:
            return None
        wert = hk.freier_wert(d.nummer)
        diktat.einstellung_setzen("diktattaste", wert)
        if d.zeichen.strip():
            diktat.einstellung_setzen("diktattaste_zeichen", d.zeichen.strip())
        return wert
    finally:
        if taste is not None:
            taste.pausiert = False


def sprach_menue_bauen(unter, aktionen):
    """Deutsch oder Englisch für beide Programme; wirksam beim nächsten Start."""
    gruppe = QActionGroup(unter)
    gruppe.setExclusive(True)
    for anzeige, wert in (("Deutsch", "de"), ("English", "en")):
        a = QAction(anzeige, unter, checkable=True)
        a.setChecked(sprache.aktuelle() == wert)
        a.triggered.connect(lambda _=False, w=wert: sprache_waehlen(w))
        gruppe.addAction(a)
        unter.addAction(a)
        aktionen[("sprache_oberflaeche", wert)] = a


def sprache_waehlen(wert):
    try:
        sprache.speichern(wert)
    except OSError as fehler:
        QMessageBox.warning(None, "Sprache der Oberfläche", f"Speichern fehlgeschlagen: {fehler}")
        return
    QMessageBox.information(None, "Sprache der Oberfläche",
                            "Gilt ab dem nächsten Start von Diktat und Live-Transkription.")


def menue_bauen(menue, diktat, beenden=None, fassung=""):
    aktionen = {}
    einstellungen = menue.addMenu("Einstellungen")

    def wahl_menue(titel, schluessel, optionen):
        unter = einstellungen.addMenu(titel)
        gruppe = QActionGroup(unter)
        gruppe.setExclusive(True)
        aktuell = str(diktat.cfg.get(schluessel, "")).strip()
        for anzeige, wert in optionen:
            a = QAction(anzeige, unter, checkable=True)
            a.setChecked(aktuell == wert)
            a.triggered.connect(lambda _=False, s=schluessel, w=wert:
                                diktat.einstellung_setzen(s, w))
            gruppe.addAction(a)
            unter.addAction(a)
            aktionen[(schluessel, wert)] = a

    for titel, schluessel, optionen in _OBEN:
        wahl_menue(titel, schluessel, optionen)
    einstellungen.addSeparator()
    for anzeige, schluessel in SCHALTER:
        text = lernen_schalter_text(diktat) if schluessel == "korrektur_lernen" else anzeige
        a = QAction(text, einstellungen, checkable=True)
        a.setChecked(diktat._ja(schluessel))
        a.toggled.connect(lambda an, s=schluessel:
                          diktat.einstellung_setzen(s, "ja" if an else "nein"))
        einstellungen.addAction(a)
        aktionen[(schluessel, None)] = a

    def _lernen_text_auffrischen():
        a = aktionen.get(("korrektur_lernen", None))
        if a is not None:
            a.setText(lernen_schalter_text(diktat))

    einstellungen.aboutToShow.connect(_lernen_text_auffrischen)
    auto_menue = einstellungen.addMenu(
        "Mit Windows starten" if sys.platform == "win32" else "Automatisch starten")
    auto_gruppe = QActionGroup(auto_menue)
    auto_gruppe.setExclusive(True)
    auto_aktionen = {}

    def autostart_waehlen(stufe):
        ist = diktat.autostart_waehlen(stufe)
        for s, a in auto_aktionen.items():
            a.setChecked(s == ist)

    ist = diktat.autostart_stufe()
    for anzeige, stufe in AUTOSTART_OPTIONEN:
        a = QAction(anzeige, auto_menue, checkable=True)
        a.setChecked(stufe == ist)
        a.triggered.connect(lambda _=False, s=stufe: autostart_waehlen(s))
        auto_gruppe.addAction(a)
        auto_menue.addAction(a)
        auto_aktionen[stufe] = a
        aktionen[("autostart", stufe)] = a
    einstellungen.addSeparator()
    tasten = diktattasten()
    if tasten:
        tasten_menue_bauen(einstellungen.addMenu("Diktattaste"), diktat, tasten, aktionen)
    for titel, schluessel, optionen in _UNTEN:
        wahl_menue(titel, schluessel, optionen)
    sprach_menue_bauen(einstellungen.addMenu("Sprache der Oberfläche"), aktionen)

    if sys.platform == "darwin":
        # Mac: Lernen auch direkt aus dem Menue (ein Klick in die Menueleiste laesst das Zielprogramm vorn)
        lernen_aktion = QAction("Korrektur aus Markierung lernen", menue)
        lernen_aktion.triggered.connect(lambda: diktat.auf_lernen(aus_menue=True))
        lernen_aktion.setEnabled(diktat._ja("korrektur_lernen"))
        schalter = aktionen.get(("korrektur_lernen", None))
        if schalter is not None:
            schalter.toggled.connect(lernen_aktion.setEnabled)
        menue.addAction(lernen_aktion)
        aktionen[("lernen", None)] = lernen_aktion

    oeffnen = QAction("Gelernte Korrekturen öffnen", menue)
    oeffnen.triggered.connect(lambda: datei_oeffnen(diktat.korrekturdatei_fachbegriffe()))
    menue.addAction(oeffnen)
    aktionen[("oeffnen", None)] = oeffnen

    def nutzung_oeffnen():
        datei_oeffnen(diktat.nutzung_ordner())
    nutzung = QAction("Ton und Text der letzten Diktate öffnen", menue)
    nutzung.triggered.connect(nutzung_oeffnen)
    menue.addAction(nutzung)
    aktionen[("nutzung", None)] = nutzung

    menue.addSeparator()
    fassung_aktion = QAction(f"Fassung {fassung}", menue)
    fassung_aktion.setEnabled(False)
    menue.addAction(fassung_aktion)
    aktionen[("fassung", None)] = fassung_aktion
    if beenden is not None:
        menue.addAction("Beenden", beenden)
    return aktionen
