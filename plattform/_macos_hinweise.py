"""Hinweise an den Nutzer am Mac."""
import sys
import time

_name = 'Live-Transkription'
_bruecke = None
_zuletzt = {}
_offen = []


def _nach_vorn():
    try:
        from AppKit import NSApplication
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:
        pass


def _dialog_zeigen(eltern, titel, text):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox
    box = QMessageBox(QMessageBox.Icon.Warning, titel, text,
                      QMessageBox.StandardButton.Ok, eltern)
    box.setWindowModality(Qt.WindowModality.NonModal)
    box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    _offen.append(box)
    box.finished.connect(lambda _=None, b=box: _offen.remove(b) if b in _offen else None)
    _nach_vorn()
    box.show()
    box.raise_()
    box.activateWindow()
    return box


def app_name():
    if _bruecke is not None:
        return _name
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication
    name = QCoreApplication.applicationName()
    if name.lower() == 'diktat':
        return 'Diktat'
    if name == 'Live-Transkription':
        return name
    return 'Diktat' if Path(sys.argv[0]).stem.casefold() == 'diktat' else 'Live-Transkription'


def registrieren(name):
    from PySide6.QtCore import QObject, Signal, Slot

    class Bruecke(QObject):
        hinweis = Signal(str)

        @Slot(str)
        def zeigen(self, text):
            _dialog_zeigen(None, app_name() + ' – Hinweis', text)

    global _name, _bruecke, _zuletzt
    _name = name
    _bruecke = Bruecke()
    _zuletzt = {}
    _bruecke.hinweis.connect(_bruecke.zeigen)


def melden(text):
    from PySide6.QtCore import QThread, QTimer
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        print(text, file=sys.stderr)
    elif QThread.currentThread() == app.thread():
        _zustellen(str(text))
    else:
        QTimer.singleShot(0, app, lambda: _zustellen(str(text)))


def _zustellen(text):
    if _bruecke is None:
        registrieren(app_name())
    jetzt = time.monotonic()
    schluessel = (app_name(), text)
    if jetzt - _zuletzt.get(schluessel, float('-inf')) < 60:
        return
    for alt in list(_zuletzt):
        if jetzt - _zuletzt[alt] >= 60:
            del _zuletzt[alt]
    _zuletzt[schluessel] = jetzt
    if _bruecke is not None:
        _bruecke.hinweis.emit(text)
