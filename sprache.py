"""Sprache der Oberfläche: Deutsch oder Englisch, Vorgabe nach Systemsprache.

Wahl in dieser Reihenfolge: Umgebungsvariable LOCALSTENO_SPRACHE, die Datei sprache.txt im
Datenordner (beide Programme lesen sie), die Sprache des Systems. Alles außer Deutsch ergibt
Englisch. Übersetzt wird beim Anzeigen: tr() für eigene Ausgaben, qt_einhaengen() für alles,
was in Qt-Fenster geschrieben wird. Quelltexte sind deutsch, die Tabelle steht in sprache_en.py.
"""
import functools
import os
import re
import subprocess
import sys

SPRACHEN = ("de", "en")
DATEI = "sprache.txt"
EIGENNAMEN = {"Diktat", "Transkription", "Live-Transkription"}


def _system():
    for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        wert = os.environ.get(name, "")
        if wert and wert not in ("C", "POSIX", "C.UTF-8"):
            return wert[:2].lower()
    try:
        if sys.platform == "darwin":
            aus = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True,
                                 text=True, timeout=5).stdout
            m = re.search(r'"?([a-z]{2})[-_"]', aus)
            return m.group(1) if m else ""
        if sys.platform == "win32":
            import ctypes
            return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07 else "en"
    except Exception:
        return ""
    return ""


def _gespeichert():
    try:
        import anwendung
        with open(os.path.join(anwendung.datenordner(), DATEI), encoding="utf-8") as f:
            return f.read().strip().lower()
    except (OSError, UnicodeError):
        return ""


@functools.lru_cache(maxsize=1)
def aktuelle():
    for wert in (os.environ.get("LOCALSTENO_SPRACHE", "").strip().lower(), _gespeichert()):
        if wert in SPRACHEN:
            return wert
    return "de" if _system() == "de" else "en"


def englisch():
    return aktuelle() == "en"


def speichern(sprache):
    """Merkt die Wahl für beide Programme; wirksam beim nächsten Start."""
    import anwendung
    if sprache not in SPRACHEN:
        raise ValueError(sprache)
    with open(os.path.join(anwendung.datenordner(), DATEI), "w", encoding="utf-8") as f:
        f.write(sprache + "\n")


@functools.lru_cache(maxsize=1)
def _tabelle():
    from sprache_en import TEXTE
    genau, muster = {}, []
    for de, en in TEXTE.items():
        if "{}" in de:
            teile = [re.escape(t) for t in de.split("{}")]
            muster.append((len(de), re.compile("^" + "(.*?)".join(teile) + "$", re.S), en))
        else:
            genau[de] = en
    muster.sort(key=lambda m: -m[0])
    praefixe = sorted((k for k in genau if len(k) >= 6), key=len, reverse=True)
    return genau, muster, praefixe


def _eine_zeile(text, tiefe=0):
    genau, muster, praefixe = _tabelle()
    if text in genau:
        return genau[text]
    kern = text.strip()
    if kern != text and kern in genau:
        return text.replace(kern, genau[kern])
    for _l, rx, en in muster:
        m = rx.match(text)
        if m:
            return en.format(*(_eine_zeile(g, tiefe + 1) if tiefe < 3 and g not in EIGENNAMEN else g
                               for g in m.groups()))
    if tiefe < 3:
        for k in praefixe:
            if text.startswith(k) and len(text) > len(k):
                return genau[k] + _eine_zeile(text[len(k):], tiefe + 1)
    return text


def tr(text):
    """Übersetzt einen deutschen Text, wenn Englisch gewählt ist; Unbekanntes bleibt."""
    if not isinstance(text, str) or not text or not englisch():
        return text
    ganz = _eine_zeile(text)
    if ganz != text or "\n" not in text:
        return ganz
    return "\n".join(_eine_zeile(z) if z.strip() else z for z in text.split("\n"))


def sprecher(label):
    """Sprecherbezeichnung fürs Anzeigen; im Protokoll bleiben „Ich“ und „Gegenüber“ stehen."""
    if not englisch() or not isinstance(label, str):
        return label
    if label == "Ich":
        return "Me"
    if label.startswith("Gegenüber"):
        return "Other side" + label[len("Gegenüber"):]
    return label


_EINGEHAENGT = False


def qt_einhaengen():
    """Übersetzt alle Texte, die das Programm in Qt-Elemente schreibt. Vor dem Import der
    Fensterklassen aufrufen; ohne Englisch geschieht nichts."""
    global _EINGEHAENGT
    if _EINGEHAENGT or not englisch():
        return
    _EINGEHAENGT = True
    from PySide6 import QtCore, QtGui, QtWidgets

    def methode(klasse, name, *stellen):
        alt = getattr(klasse, name, None)
        if alt is None:
            return

        def neu(self, *args, **kw):
            args = list(args)
            for i in stellen:
                if i < len(args) and isinstance(args[i], str):
                    args[i] = tr(args[i])
            return alt(self, *args, **kw)
        setattr(klasse, name, neu)

    def statisch(klasse, name, *stellen):
        alt = getattr(klasse, name)

        def neu(*args, **kw):
            args = list(args)
            for i in stellen:
                if i < len(args) and isinstance(args[i], str):
                    args[i] = tr(args[i])
            return alt(*args, **kw)
        setattr(klasse, name, staticmethod(neu))

    w = QtWidgets
    for klasse, name, stellen in (
            (w.QLabel, "setText", (0,)), (w.QAbstractButton, "setText", (0,)),
            (w.QWidget, "setToolTip", (0,)), (w.QWidget, "setWindowTitle", (0,)),
            (w.QWidget, "setStatusTip", (0,)), (w.QLineEdit, "setPlaceholderText", (0,)),
            (w.QTextEdit, "setPlaceholderText", (0,)), (w.QPlainTextEdit, "setPlaceholderText", (0,)),
            (w.QGroupBox, "setTitle", (0,)), (w.QComboBox, "setItemText", (1,)),
            (w.QMenu, "setTitle", (0,)), (w.QMenu, "addMenu", (0,)), (w.QMessageBox, "setText", (0,)),
            (w.QMessageBox, "setInformativeText", (0,)), (w.QMessageBox, "setWindowTitle", (0,)),
            (w.QSystemTrayIcon, "setToolTip", (0,)), (w.QSystemTrayIcon, "showMessage", (0, 1)),
            (w.QTabWidget, "addTab", (1,)), (w.QTabWidget, "setTabText", (1,)),
            (QtGui.QAction, "setText", (0,)), (QtGui.QAction, "setToolTip", (0,)),
            (w.QProgressBar, "setFormat", (0,))):
        methode(klasse, name, *stellen)

    alt_add = w.QComboBox.addItem

    def add_item(self, *args, **kw):
        args = [tr(a) if isinstance(a, str) and i < 2 and (i == 0 or not isinstance(args[0], str))
                else a for i, a in enumerate(args)]
        return alt_add(self, *args, **kw)
    w.QComboBox.addItem = add_item
    alt_data = w.QComboBox.setItemData

    def item_data(self, index, wert, rolle=QtCore.Qt.ItemDataRole.UserRole):
        if isinstance(wert, str) and rolle == QtCore.Qt.ItemDataRole.ToolTipRole:
            wert = tr(wert)
        return alt_data(self, index, wert, rolle)
    w.QComboBox.setItemData = item_data
    alt_action = w.QMenu.addAction

    def add_action(self, *args, **kw):
        args = [tr(a) if isinstance(a, str) else a for a in args]
        return alt_action(self, *args, **kw)
    w.QMenu.addAction = add_action
    alt_button = w.QMessageBox.addButton

    def add_button(self, *args, **kw):
        args = [tr(a) if isinstance(a, str) else a for a in args]
        return alt_button(self, *args, **kw)
    w.QMessageBox.addButton = add_button
    for name in ("information", "warning", "critical", "question", "about"):
        statisch(w.QMessageBox, name, 1, 2)
    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
        statisch(w.QFileDialog, name, 1, 3)
    for name in ("getText", "getItem", "getInt", "getMultiLineText"):
        statisch(w.QInputDialog, name, 1, 2)

    def uebersetzend(klasse):
        def init(self, *args, **kw):
            args = [tr(a) if isinstance(a, str) else a for a in args]
            klasse.__init__(self, *args, **kw)
        return type(klasse.__name__, (klasse,), {"__init__": init, "__module__": klasse.__module__})
    for name in ("QLabel", "QPushButton", "QCheckBox", "QRadioButton", "QGroupBox", "QToolButton",
                 "QMessageBox", "QMenu"):
        setattr(w, name, uebersetzend(getattr(w, name)))
    QtGui.QAction = uebersetzend(QtGui.QAction)
