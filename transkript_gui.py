"""Fenster der Live-Transkription (PySide6)."""
import gc
import html
import os
import sys
import threading
import time
from datetime import datetime

def fehler_logpfad():
    try:
        import anwendung
        ordner = anwendung.protokollordner()
    except OSError:
        import tempfile
        ordner = tempfile.gettempdir()
    return os.path.join(ordner, "transkript_fehler.log")

def _install_error_log():
    logpath = fehler_logpfad()
    if (getattr(sys.excepthook, "_transkript_logpfad", None) == logpath
            and getattr(threading.excepthook, "_transkript_logpfad", None) == logpath):
        return

    def schreiben(exc_type, exc, tb, quelle=""):
        import traceback
        try:
            with open(logpath, "a", encoding="utf-8") as f:
                f.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S}{quelle} ===\n")
                traceback.print_exception(exc_type, exc, tb, file=f)
        except Exception:
            pass

    def hook(exc_type, exc, tb):
        schreiben(exc_type, exc, tb)
        sys.__excepthook__(exc_type, exc, tb)

    def thread_hook(args):
        name = getattr(args.thread, "name", "") if args.thread else ""
        schreiben(args.exc_type, args.exc_value, args.exc_traceback,
                  f" · Thread {name}" if name else " · Thread")
        threading.__excepthook__(args)

    hook._transkript_logpfad = logpath
    thread_hook._transkript_logpfad = logpath
    sys.excepthook = hook
    threading.excepthook = thread_hook


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    _install_error_log()


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _startweiche import in_venv_neustarten
in_venv_neustarten(gui=True)

if __name__ == "__main__" and "--selbsttest-erkennung" in sys.argv:
    from plattform.rechenwerk import _selbsttest_erkennung
    sys.exit(_selbsttest_erkennung.main(sys.argv))

import sprache
sprache.qt_einhaengen()
import modelle
import transkript_core as core
import taskleiste

from PySide6.QtCore import Qt, QObject, Signal, QSettings, QTimer, QEvent, QUrl
from PySide6.QtGui import (QTextCursor, QTextBlockFormat, QIcon, QPixmap,
                           QPainter, QColor, QGuiApplication, QPalette,
                           QDesktopServices)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QComboBox, QPushButton, QLabel, QTextEdit, QCheckBox, QFileDialog,
    QMessageBox, QFrame, QSlider, QScrollArea, QSplitter, QToolButton,
    QLineEdit, QProgressBar, QInputDialog, QSizePolicy,
)

NAVY = "#1A305B"
TERRA = "#AE5832"
TERRA_TEXT = "#9D4F2D"
LNAVY = "#6f9bd8"
LTERRA = "#d98a6a"
MUTED = "#9aa4b2"
LLM_BEREIT = "#3a9d6e"

SPEAKER_SHADES_LIGHT = ["#1A305B", "#2e7d6b", "#7a4fa3", "#a03a5e", "#5d7d1e",
                        "#356fa8", "#27568a", "#0f766e", "#5b6470", "#8a5a2b"]
SPEAKER_SHADES_DARK = ["#6f9bd8", "#7fc7b5", "#b79ae0", "#e08aa8", "#b3cf6e",
                       "#84c1ef", "#8ab0e8", "#5eead4", "#aab4c0", "#d9a86b"]


MUTED_LIGHT = "#5b6470"
INFO_LIGHT = "#27568a"
WARN_LIGHT = "#9c3d1c"
GELB = "#d8b545"
GELB_LIGHT = "#7a5800"


def pick_colors(dark):
    if dark:
        return dict(bg="#1f2430", border="#3a4152", me=LTERRA, other=LNAVY,
                    muted=MUTED, info=LNAVY, warn=LTERRA,
                    sep="#3a4152", shades=SPEAKER_SHADES_DARK)
    return dict(bg="#FFFFFF", border="#e5e7eb", me=TERRA_TEXT, other=NAVY,
                muted=MUTED_LIGHT, info=INFO_LIGHT, warn=WARN_LIGHT,
                sep="#e5e7eb", shades=SPEAKER_SHADES_LIGHT)


def speaker_color(label, colors):
    prefix = core.LOOPBACK_LABEL + " "
    if label.startswith(prefix):
        suffix = label[len(prefix):]
        if len(suffix) == 1 and "A" <= suffix <= "Z":
            return colors["shades"][(ord(suffix) - 65) % len(colors["shades"])]
    return colors["other"]


def _kopie_startpfad(out_path, plattform=None):
    plattform = plattform or sys.platform
    base = os.path.splitext(os.path.basename(out_path))[0]
    if plattform == "win32":
        return base
    return os.path.join(os.path.dirname(os.path.abspath(out_path)), base)


def _nachlauf_haken_stand(gespeichert, verfuegbar, plattform=None):
    plattform = plattform or sys.platform
    if plattform == "win32":
        return bool(gespeichert), bool(verfuegbar)
    return bool(gespeichert and verfuegbar), bool(verfuegbar)


def knopfleiste(knoepfe, spalten=4, abstand=6):
    raster = QGridLayout()
    raster.setContentsMargins(0, 0, 0, 0)
    raster.setHorizontalSpacing(abstand)
    raster.setVerticalSpacing(abstand)
    for i, b in enumerate(knoepfe):
        raster.addWidget(b, i // spalten, i % spalten)
    return raster


_PFAD_TRENNER = "\\/_-. "
_PFAD_HOECHSTENS_OHNE_UMBRUCH = 24
_UMBRUCH = chr(0x200B)


def pfad_umbruchfaehig(pfad):
    teile, lauf = [], 0
    for z in str(pfad):
        teile.append(z)
        lauf += 1
        if z in _PFAD_TRENNER or lauf >= _PFAD_HOECHSTENS_OHNE_UMBRUCH:
            teile.append(_UMBRUCH)
            lauf = 0
    return "".join(teile)


class EinstellungsViewportRaster(QObject):
    def __init__(self, scroll, grid):
        super().__init__(scroll)
        self.scroll, self.grid = scroll, grid
        self.original = [(grid.itemAt(i), grid.getItemPosition(i),
                          grid.itemAt(i).alignment()) for i in range(grid.count())]
        self.stretches = [grid.columnStretch(i) for i in range(grid.columnCount())]
        self.wide_minimum = 0
        self.narrow = False
        self.pending = False
        scroll.viewport().installEventFilter(self)
        self.schedule()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Resize, QEvent.PolishRequest, QEvent.Show):
            self.schedule()
        return super().eventFilter(watched, event)

    def schedule(self):
        if not self.pending:
            self.pending = True
            QTimer.singleShot(0, self.adapt)

    def adapt(self):
        self.pending = False
        if not self.narrow:
            self.grid.invalidate()
            self.wide_minimum = self.grid.minimumSize().width()
        narrow = self.scroll.viewport().width() < self.wide_minimum
        if narrow == self.narrow:
            return
        self.narrow = narrow
        while self.grid.count():
            self.grid.takeAt(0)
        for column in range(len(self.stretches)):
            self.grid.setColumnStretch(column, 0)
            self.grid.setColumnMinimumWidth(column, 0)
        if not narrow:
            for item, position, alignment in self.original:
                self.grid.addItem(item, *position, alignment)
            for column, stretch in enumerate(self.stretches):
                self.grid.setColumnStretch(column, stretch)
        else:
            rows = sorted({position[0] for _, position, _ in self.original})
            next_row = 0
            for row in rows:
                entries = [(item, pos, align) for item, pos, align in self.original if pos[0] == row]
                labels = [(item, pos, align) for item, pos, align in entries if pos[1] == 0]
                if labels:
                    for item, _pos, align in labels:
                        self.grid.addItem(item, next_row, 0, 1, 3, align)
                    next_row += 1
                for item, pos, align in entries:
                    if pos[1] != 0:
                        self.grid.addItem(item, next_row, pos[1]-1, pos[2], pos[3], align)
                next_row += 1
            self.grid.setColumnStretch(0, 1)
        self.grid.invalidate()
        self.scroll.widget().updateGeometry()
        if narrow:
            self._mindestbreite_setzen()
        fenster = self.scroll.window()
        nachziehen = getattr(fenster, "_einstellungen_nachziehen", None)
        if nachziehen is not None:
            QTimer.singleShot(0, nachziehen)

    def _mindestbreite_setzen(self):
        fenster = self.scroll.window()
        if fenster is None or fenster is self.scroll:
            return
        self.grid.activate()
        bedarf = max(self.grid.minimumSize().width(),
                     self.scroll.widget().minimumSizeHint().width())
        rand = max(0, fenster.width() - self.scroll.viewport().width())
        soll = bedarf + rand
        scr = fenster.screen()
        if scr is not None:
            rahmen = max(0, fenster.frameGeometry().width() - fenster.width())
            soll = min(soll, scr.availableGeometry().width() - rahmen)
        if soll != fenster.minimumWidth():
            fenster.setMinimumWidth(soll)


class AdaptivesKnopfraster(QWidget):

    def __init__(self, knoepfe, abstand=6, max_spalten=4, parent=None):
        super().__init__(parent)
        self._knoepfe = list(knoepfe)
        self._abstand = abstand
        self._max_spalten = max(1, max_spalten)
        self._spalten = 0
        for b in self._knoepfe:
            b.setMinimumWidth(1)
        self._raster = QGridLayout(self)
        self._raster.setContentsMargins(0, 0, 0, 0)
        self._raster.setHorizontalSpacing(abstand)
        self._raster.setVerticalSpacing(abstand)
        self._ordnen(self._max_spalten)

    def knopfbreite(self):
        breiten = [b.sizeHint().width() for b in self._knoepfe]
        return max(breiten) if breiten else 0

    def passende_spalten(self, breite):
        bedarf = self.knopfbreite()
        if bedarf <= 0 or breite <= 0:
            return self._max_spalten
        passen = (breite + self._abstand) // (bedarf + self._abstand)
        return max(1, min(self._max_spalten, int(passen)))

    def spalten(self):
        return self._spalten

    def _ordnen(self, spalten):
        if spalten == self._spalten:
            return
        self._spalten = spalten
        for b in self._knoepfe:
            self._raster.removeWidget(b)
        for i, b in enumerate(self._knoepfe):
            self._raster.addWidget(b, i // spalten, i % spalten)

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self._ordnen(self.passende_spalten(self.width()))

    def showEvent(self, ereignis):
        super().showEvent(ereignis)
        self._ordnen(self.passende_spalten(self.width()))


def _icon_datei():
    import anwendung
    return os.path.join(anwendung.datenordner("symbole"), "Transkription.ico")


def make_app_icon():
    if os.path.exists(_icon_datei()):
        sym = QIcon(_icon_datei())
        if not sym.isNull():
            return sym
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(NAVY))
    p.drawEllipse(2, 2, 60, 60)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(12, 12, 40, 40)
    p.setBrush(QColor(TERRA))
    p.drawEllipse(20, 20, 24, 24)
    p.end()
    return QIcon(pm)


def einstellungen_oeffnen():
    """Einstellungen als lesbare Datei im Benutzerordner, auf allen Systemen gleich."""
    import anwendung
    return QSettings(os.path.join(anwendung.datenordner(), "transkription.ini"),
                     QSettings.IniFormat)


class PegelDrossel:

    def __init__(self, ausgabe, hz=10.0, uhr=time.monotonic):
        self._ausgabe = ausgabe
        self._abstand = 1.0 / float(hz)
        self._uhr = uhr
        self._zuletzt = {}
        self._spitze = {}

    def __call__(self, label, rms):
        spitze = max(self._spitze.get(label, 0.0), float(rms))
        jetzt = self._uhr()
        letzte = self._zuletzt.get(label)
        if letzte is not None and jetzt - letzte < self._abstand:
            self._spitze[label] = spitze
            return
        self._zuletzt[label] = jetzt
        self._spitze[label] = 0.0
        self._ausgabe(label, spitze)


class Bridge(QObject):
    status = Signal(str, str)
    utterance = Signal(str, str, str)
    started = Signal(bool, str)
    stopped = Signal(str)
    stop_failed = Signal()
    summary_ready = Signal(bool, str)
    polish_ready = Signal(bool, str)
    file_segment = Signal(str, str)
    file_done = Signal(bool, str)
    file_skipped = Signal(str)
    models_ready = Signal(int, str, list)
    llm_test_ready = Signal(bool, str)
    partial = Signal(str, str)
    level = Signal(str, float)
    stop_phase = Signal(str)
    datei_vorpruefung = Signal(str, str)


KNOPF_SPRECHER_ZUORDNEN = "… Sprecher werden zugeordnet"
HINWEIS_START_FEHLT = "Zum Starten fehlt noch:"
OLLAMA_NICHT_ERREICHBAR = "OLLAMA_NICHT_ERREICHBAR"
SUMMARY_DENKBUDGET = "SUMMARY_DENKBUDGET"
KNOPF_PAUSE = "⏸  Pause"
KNOPF_WEITER = "▶  Weiter"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(
            f"Live-Transkription {core.APP_VERSION} — Mikrofon & System-Ton")
        self.setWindowIcon(make_app_icon())

        self._dark = QApplication.palette().color(QPalette.Window).lightness() < 128
        self.C = pick_colors(self._dark)

        self.settings = einstellungen_oeffnen()
        self.out_dir = self.settings.value("out_dir", core.default_transcript_dir())
        self._restore_geometry()

        self.session = None
        self.model = None
        self._model_key = None
        self.out_path = None
        self._export_path = None
        self._datei_warteschlange = []
        self._datei_gesamt = 0
        self._datei_nummer = 0
        self._datei_fertig = []
        self._datei_aktuell = None
        self._datei_optionen = None
        self._recording = False
        self._stopping = False
        self._starting = False
        self._schliessen_nach_start = False
        self._stop_thread = None
        self._summary_started_for_stop = False
        self._nemotron_on = False
        self._closing = False
        self._file_busy = False
        self._loading_devices = False
        self._summary_lines = []
        self._summary_cancel = False
        self._summary_aktiv = False
        self._schliessen_nach_summary = False
        self._schliess_grund = None
        self._beenden_rueckruf = None
        self._summary_retry_done = False
        self._summary_ctx = None
        self._polish_cancel = False
        self._busy_art = None
        self._autosummary_on = False
        self._letztes_summary_modell = ""
        self._rechengeraet_wahl = core.DEFAULT_RECHENGERAET
        self._device = None
        self._allowed_langs = core.AUTO_ALLOWED_LANGUAGES
        self._auto_eingeklappt = False
        self._stopp_quelle = None
        self._neuer_out_path = None
        self._datei_uebersprungen = []
        self._models_anfrage = 0
        self._embedder = None
        self._monitor_pa = None
        self._monitor_stop = None
        self._monitors = []
        self._split_sizes = None

        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(1000)
        self._rec_timer.timeout.connect(self._tick_recording)
        self._rec_started = None

        self.bridge = Bridge()
        self.bridge.status.connect(self._on_status)
        self.bridge.utterance.connect(self._append_utterance)
        self.bridge.started.connect(self._on_started)
        self.bridge.stopped.connect(self._on_stopped)
        self.bridge.stop_failed.connect(self._on_stop_failed)
        self.bridge.summary_ready.connect(self._on_summary_ready)
        self.bridge.polish_ready.connect(self._on_polish_ready)
        self.bridge.file_segment.connect(self._append_file_segment)
        self.bridge.file_done.connect(self._on_file_done)
        self.bridge.file_skipped.connect(self._on_file_skipped)
        self.bridge.models_ready.connect(self._on_models_ready)
        self.bridge.llm_test_ready.connect(self._on_llm_test_ready)
        self.bridge.partial.connect(self._on_partial)
        self.bridge.level.connect(self._on_level)
        self.bridge.stop_phase.connect(self._on_stop_phase)
        self.bridge.datei_vorpruefung.connect(self._on_datei_vorpruefung)
        self._pegel_drossel = PegelDrossel(self.bridge.level.emit)
        self._pegel_waechter = core.PegelWaechter()
        self._leise_text = ""

        self._build_ui()
        QTimer.singleShot(0, self._first_load)

    def _restore_geometry(self):
        def _num(name, default):
            try:
                n = int(self.settings.value(name, default))
            except (TypeError, ValueError):
                return default
            if n >= (1 << 31):
                n -= (1 << 32)
            return n
        std_w, std_h = self._standardgroesse()
        w = max(self.MIN_FENSTERBREITE, _num("win_w", std_w))
        h = max(self.MIN_FENSTERHOEHE, _num("win_h", std_h))
        scr = QGuiApplication.primaryScreen()
        if scr:
            g = scr.availableGeometry()
            w = min(w, g.width())
            h = min(h, g.height())
        self.resize(w, h)
        if self.settings.value("win_x") is None or self.settings.value("win_y") is None:
            self._center_on_primary(w, h)
            return
        x, y = _num("win_x", 0), _num("win_y", 0)
        px, py = x + min(80, w // 2), y + 20
        if any(s.availableGeometry().contains(px, py)
               for s in QGuiApplication.screens()):
            self.move(x, y)
        else:
            self._center_on_primary(w, h)

    MIN_FENSTERBREITE = 640
    MIN_FENSTERHOEHE = 420

    def showEvent(self, ev):
        super().showEvent(ev)
        if getattr(self, "_rahmen_geprueft", False):
            return
        self._rahmen_geprueft = True
        f0 = self.frameGeometry()
        scr = (QGuiApplication.screenAt(f0.topLeft())
               or QGuiApplication.screenAt(f0.center())
               or QGuiApplication.primaryScreen())
        if not scr:
            return
        frei = scr.availableGeometry()
        rahmen_h = max(0, self.frameGeometry().height() - self.height())
        rahmen_w = max(0, self.frameGeometry().width() - self.width())
        neu_h = min(self.height(), frei.height() - rahmen_h)
        neu_w = min(self.width(), frei.width() - rahmen_w)
        if neu_h < self.height() or neu_w < self.width():
            self.resize(min(max(neu_w, self.MIN_FENSTERBREITE),
                            frei.width() - rahmen_w),
                        min(max(neu_h, self.MIN_FENSTERHOEHE),
                            frei.height() - rahmen_h))
        f = self.frameGeometry()
        x = min(f.x(), frei.right() - f.width() + 1)
        y = min(f.y(), frei.bottom() - f.height() + 1)
        if (x, y) != (f.x(), f.y()):
            self.move(max(x, frei.left()), max(y, frei.top()))
        if self.transcript.document().isEmpty():
            self._protokollfeld_zeigen(False)
        if not self.toggle_settings_btn.isChecked():
            self._einstellungen_sichtbar_machen()
            QTimer.singleShot(0, self._einstellungen_sichtbar_machen)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._einstellungen_einrastbar():
            self._einstellungen_sichtbar_machen()
            QTimer.singleShot(0, self._einstellungen_nachziehen)
        elif self._einstellungen_einrastbar(mit_protokoll=True):
            self._einstellungen_einrasten_mit_protokoll()
            QTimer.singleShot(0, self._einstellungen_einrasten_mit_protokoll)

    def _einstellungen_einrastbar(self, mit_protokoll=False):
        return (getattr(self, "_rahmen_geprueft", False)
                and not self.toggle_settings_btn.isChecked()
                and self.transcript.isVisible() == mit_protokoll)

    def _einstellungen_einrasten_mit_protokoll(self):
        if not self._einstellungen_einrastbar(mit_protokoll=True):
            return
        if self.splitter.count() < 2 or not self.settings_scroll.isVisible():
            return
        zentral = self.centralWidget()
        if zentral is not None and zentral.layout() is not None:
            zentral.layout().activate()
        gesamt = max(self.splitter.height(), 1)
        for _ in range(3):
            oben = (self.splitter.sizes() + [0])[0]
            if oben <= 0:
                return
            soll = self._einstellungen_zeilengrenze(oben, untergrenze=0)
            mindest = max(self.settings_scroll.minimumSizeHint().height(),
                          self.settings_scroll.minimumHeight())
            if soll < mindest:
                for hoehe in range(mindest, oben + 80):
                    if gesamt - hoehe < 140:
                        break
                    if self._einstellungen_zeilengrenze(hoehe, untergrenze=0) == hoehe:
                        soll = hoehe
                        break
                else:
                    return
                if soll < mindest:
                    return
            if soll == oben:
                return
            self.splitter.setSizes([soll, max(gesamt - soll, 0)])

    def _einstellungen_nachziehen(self):
        if not self._einstellungen_einrastbar():
            self._einstellungen_einrasten_mit_protokoll()
            return
        zentral = self.centralWidget()
        if zentral is not None and zentral.layout() is not None:
            zentral.layout().activate()
        self._einstellungen_sichtbar_machen()

    def _standardgroesse(self):
        mind_b = max(self.minimumSizeHint().width(), self.MIN_FENSTERBREITE)
        mind_h = max(self.minimumSizeHint().height(), self.MIN_FENSTERHOEHE)
        scr = QGuiApplication.primaryScreen()
        if not scr:
            return max(1000, mind_b), max(680, mind_h)
        g = scr.availableGeometry()
        breite = max(mind_b, min(int(g.width() * 0.72), 1400))
        hoehe = max(mind_h, int(g.height() * 0.80))
        return min(breite, g.width()), min(hoehe, g.height())

    def _center_on_primary(self, w, h):
        scr = QGuiApplication.primaryScreen()
        if scr:
            g = scr.availableGeometry()
            self.move(g.x() + max(0, (g.width() - w) // 2),
                      g.y() + max(0, (g.height() - h) // 2))

    def _first_load(self):
        self._load_devices()
        self._update_start_enabled()
        threading.Thread(target=self._liegengebliebene_protokolle_pruefen,
                         daemon=True, name="liegengebliebene-protokolle").start()

    def _liegengebliebene_protokolle_pruefen(self):
        try:
            offen = core.finde_unsortierte_protokolle(self.out_dir)
        except Exception:
            return
        if not offen:
            return
        namen = ", ".join(os.path.basename(p) for p in offen)
        self.bridge.status.emit(
            f"⚠ {len(offen)} Protokoll(e) wurden nicht regulär beendet und stehen "
            f"nicht in zeitlicher Reihenfolge: {namen}. Dort fehlt in der Regel "
            f"auch die Zusammenfassung.", LTERRA)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        lbl_mic = QLabel("Mikrofon (= Ich):")
        lbl_mic.setToolTip("Dein eigenes Mikrofon. Alles von hier steht im Protokoll "
                           "als „Ich“ (rechts, Terrakotta).")
        lbl_lb = QLabel("System-Ton (= Gegenüber):")
        lbl_lb.setToolTip("Der Ton, den dein Rechner AUSGIBT — also die Stimme aus "
                          "Videocall oder Telefon. Steht im Protokoll als "
                          "„Gegenüber“ (links, Blau).")
        lbl_model = QLabel("Modell:")
        lbl_model.setToolTip("large-v3 ist am genauesten. turbo ist deutlich schneller "
                             "und für schwache Grafikkarten oder die mitlaufende "
                             "Vorschau gedacht.")
        lbl_lang = QLabel("Sprache:")
        lbl_lang.setToolTip("„Deutsch“ ist die sicherste Wahl — englische Einzelwörter "
                            "wie „Tool“ oder „Meeting“ gehen dabei in der Regel NICHT "
                            "verloren. „Deutsch + Englisch“ erst, wenn ganze "
                            "Passagen englisch gesprochen werden.")
        lbl_sens = QLabel("Lautstärke-Schwelle:")
        lbl_sens.setToolTip("Ab welcher Lautstärke eine Äußerung transkribiert wird")
        lbl_out = QLabel("Speicherort:")
        lbl_sum = QLabel("KI-Zusammenfassung:")
        lbl_prof = QLabel("Art des Gesprächs:")
        lbl_prof.setToolTip("Bestimmt, WIE zusammengefasst wird — die Vorlagen liegen "
                            "als bearbeitbare Textdateien im Ordner „prompts“")
        lbl_extra = QLabel("Zusätzliche Anweisung:")
        lbl_extra.setToolTip("Freitext, der nur diese Zusammenfassung steuert — "
                             "zusätzlich zur gewählten Vorlage")
        for w in (lbl_mic, lbl_lb, lbl_model, lbl_lang, lbl_sens, lbl_out, lbl_sum,
                  lbl_prof, lbl_extra):
            w.setStyleSheet(f"color:{self.C['muted']};")

        def _level_bar(color):
            b = QProgressBar()
            b.setRange(0, 100)
            b.setValue(0)
            b.setTextVisible(False)
            b.setFixedSize(66, 10)
            b.setToolTip("Eingangspegel — bewegt sich, sobald die Quelle Ton liefert")
            b.setStyleSheet(
                f"QProgressBar{{border:1px solid {self.C['border']}; border-radius:4px; "
                f"background:transparent;}} "
                f"QProgressBar::chunk{{background:{color}; border-radius:3px;}}")
            return b
        self.mic_level = _level_bar(self.C["me"])
        self.lb_level = _level_bar(self.C["other"])

        self.mic_combo = QComboBox()
        self.lb_combo = QComboBox()
        self.model_combo = QComboBox()
        for label, val in [("large-v3 — beste Qualität", "large-v3"),
                           ("turbo — schneller", "turbo"),
                           ("medium", "medium"),
                           ("small — am schnellsten", "small")]:
            self.model_combo.addItem(label, val)
        self._select_data(self.model_combo, self.settings.value("model", modelle.empfohlenes_modell()))

        lbl_geraet = QLabel("Rechnen auf:")
        self._lbl_geraet = lbl_geraet
        lbl_geraet.setStyleSheet(f"color:{self.C['muted']};")
        lbl_geraet.setToolTip(
            "Wo die Spracherkennung rechnet. „Apple-Chip (Metal)“ ist schneller; der "
            "Prozessor ist die Ausweichwahl." if sys.platform == "darwin" else
            "Wo die Spracherkennung rechnet. Grafikkarte ist schneller; der "
            "Prozessor ist die Ausweichwahl, wenn die Karte belegt ist.\n"
            "Ohne Grafikkarte sind „small“ oder „turbo“ zu empfehlen; large-v3 ist dann für "
            "die Live-Mitschrift meist zu langsam.")
        self.geraet_combo = QComboBox()
        for label, val in core.RECHENGERAETE:
            self.geraet_combo.addItem(label, val)
        self._select_data(self.geraet_combo,
                          self.settings.value("rechengeraet",
                                              "cuda" if modelle.grafik_vorhanden() else "cpu"))
        self.geraet_combo.setToolTip(lbl_geraet.toolTip())
        self.geraet_hinweis = QLabel("")
        self.geraet_hinweis.setWordWrap(True)
        self.geraet_hinweis.setMinimumWidth(1)
        self.geraet_hinweis.setStyleSheet(f"color:{self.C['warn']};")
        self.geraet_hinweis.setVisible(False)
        self.model_combo.currentIndexChanged.connect(self._rechengeraet_pruefen)
        self.geraet_combo.currentIndexChanged.connect(self._rechengeraet_pruefen)
        self._rechengeraet_pruefen()

        self.lang_combo = QComboBox()
        for label, val, tip in [
                ("Deutsch", "de",
                 "Nur Deutsch. Robusteste Wahl, wenn kein Englisch vorkommt."),
                ("English", "en", "Nur Englisch."),
                ("Deutsch + Englisch", "de+en",
                 "Erkennt je Äußerung selbst, lässt aber nur Deutsch und "
                 "Englisch ins Protokoll. Äußerungen in anderen "
                 "Sprachen fallen weg."),
                ("Automatisch — alle Sprachen", "auto",
                 "Ohne Sprachfilter. Nur nötig, wenn wirklich eine dritte "
                 "Sprache gesprochen wird: Dann können erfundene Sätze "
                 "durchrutschen, die sonst gefangen werden.")]:
            self.lang_combo.addItem(label, val)
            self.lang_combo.setItemData(self.lang_combo.count() - 1, tip,
                                        Qt.ToolTipRole)
        default_lang = "en" if sprache.englisch() else "de"
        saved_lang = str(self.settings.value("language", "") or "").strip()
        if saved_lang not in ("de", "en", "de+en", "auto"):
            saved_lang = default_lang
        self._select_data(self.lang_combo, saved_lang)

        self.refresh_btn = QPushButton("↻ Geräte")
        self.refresh_btn.setToolTip(
            "Geräteliste neu einlesen — nötig, wenn du ein Headset erst nach dem Start angesteckt hast.")
        self.refresh_btn.clicked.connect(self._load_devices)

        self._label_tooltips = [(lbl_mic, "mic_combo"), (lbl_lb, "lb_combo"),
                                (lbl_model, "model_combo"), (lbl_lang, "lang_combo"),
                                (lbl_sum, "summary_combo"), (lbl_prof, "profile_combo")]

        self.out_label = QLabel(pfad_umbruchfaehig(self.out_dir))
        self.out_label.setWordWrap(True)
        self.out_label.setMinimumWidth(1)
        self.out_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.out_label.setStyleSheet(f"color:{self.C['muted']};")
        self.out_label.setToolTip(self.out_dir)
        self.out_btn = QPushButton("Ordner wählen …")
        self.out_btn.clicked.connect(self._choose_out_dir)
        out_row = QHBoxLayout()
        out_row.addWidget(self.out_label, 1)
        out_row.addWidget(self.out_btn)

        self.sens_slider = QSlider(Qt.Horizontal)
        self.sens_slider.setRange(0, 100)
        self.sens_slider.setValue(int(self.settings.value("strictness", 50)))
        self.sens_slider.setToolTip(
            "Ab welcher Lautstärke transkribiert wird — links: locker (nimmt auch "
            "sehr Leises mit), rechts: streng (nur klare Sprache, weniger Fehltext)")
        self.sens_slider.sliderReleased.connect(self._on_sens_changed)
        _l_locker = QLabel("locker")
        _l_streng = QLabel("streng")
        for w in (_l_locker, _l_streng):
            w.setStyleSheet(f"color:{self.C['muted']};")
        self.autogate_check = QCheckBox("Automatisch")
        self.autogate_check.setToolTip(
            "Misst den Ruhepegel von Mikrofon und System-Ton getrennt und stellt "
            "die Schwelle je Kanal dynamisch ein; leise Stimmen werden zusätzlich "
            "vor der Erkennung angehoben. Der Schieber ist dann ohne Funktion.")
        self.autogate_check.setChecked(
            str(self.settings.value("auto_gate", "true")).lower() == "true")
        self.autogate_check.toggled.connect(self._sync_gate_ui)
        sens_row = QHBoxLayout()
        sens_row.addWidget(_l_locker)
        sens_row.addWidget(self.sens_slider, 1)
        sens_row.addWidget(_l_streng)
        sens_row.addWidget(self.autogate_check)
        self._sync_gate_ui()

        self.summary_combo = QComboBox()
        self.summary_combo.setEditable(True)
        self._models_seen = []
        self.summary_combo.setToolTip(
            ("Modell für die Zusammenfassung: die eingebaute Apple Intelligence\n"
             "oder ein Ollama-Modell.\n" if sys.platform == "darwin" else
             "Ollama-Modell für die Zusammenfassung.\n")
            + "„!“ heißt: passt nicht komplett in den Grafikspeicher — das Modell\n"
            "rechnet dann teilweise auf dem Prozessor und ist praktisch unbrauchbar.")
        gespeichert = str(self.settings.value("summary_model", core.DEFAULT_SUMMARY_MODEL))
        if gespeichert in core.FRUEHERE_STANDARDMODELLE:
            gespeichert = core.DEFAULT_SUMMARY_MODEL
        self._modelle_anzeigen([], gespeichert)
        self._reload_models(gespeichert)

        self.refresh_models_btn = QPushButton("↻")
        self.refresh_models_btn.setFixedWidth(34)
        self.refresh_models_btn.setToolTip(
            ("Modell-Liste neu holen (Apple Intelligence, Ollama) " if sys.platform == "darwin"
             else "Modell-Liste neu von Ollama holen ")
            + "(nach einem „ollama pull“)")
        self.refresh_models_btn.clicked.connect(lambda: self._reload_models(melden=True))
        self.llm_status_lbl = QLabel("●")
        self.llm_status_lbl.setFixedWidth(16)
        self.llm_status_lbl.setStyleSheet(f"color: {MUTED};")
        self.llm_status_lbl.setToolTip("KI-Quellen werden geprüft …")
        self.test_llm_btn = QPushButton("Test")
        self.test_llm_btn.setFixedWidth(52)
        self.test_llm_btn.setToolTip(
            "Gewähltes Modell kurz prüfen: ein fester Testsatz ohne Gesprächsinhalt.\n"
            "Zeigt Antwortzeit und den Zustand aller KI-Quellen.")
        self.test_llm_btn.clicked.connect(self._llm_testen)
        sum_row = QHBoxLayout()
        sum_row.setContentsMargins(0, 0, 0, 0)
        sum_row.addWidget(self.llm_status_lbl)
        sum_row.addWidget(self.summary_combo, 1)
        sum_row.addWidget(self.refresh_models_btn)
        sum_row.addWidget(self.test_llm_btn)

        core.ensure_default_profiles()
        core.load_extra_hallucinations()
        core.load_name_corrections()
        if getattr(core, "CORRECTION_LOAD_WARNINGS", ()):
            QTimer.singleShot(0, lambda warnings=tuple(core.CORRECTION_LOAD_WARNINGS):
                              self.bridge.status.emit(
                                  "Korrekturliste unlesbar: " + ", ".join(warnings), LTERRA))
        self._profiles = core.list_profiles()
        self.profile_combo = QComboBox()
        for p in self._profiles:
            self.profile_combo.addItem(p.name)
            if p.description:
                self.profile_combo.setItemData(self.profile_combo.count() - 1,
                                               p.description, Qt.ToolTipRole)
        _saved_prof = str(self.settings.value("summary_profile", ""))
        if _saved_prof and self.profile_combo.findText(_saved_prof) >= 0:
            self.profile_combo.setCurrentText(_saved_prof)
        self.profile_combo.setToolTip(
            "Vorlage für die Zusammenfassung — bearbeitbar unter\n"
            + core.profiles_dir())

        self.profile_edit_btn = QPushButton("Vorlagen …")
        self.profile_edit_btn.setToolTip("Ordner mit den Vorlagen öffnen")
        self.profile_edit_btn.clicked.connect(self._open_profiles_dir)

        prof_row = QHBoxLayout()
        prof_row.setContentsMargins(0, 0, 0, 0)
        prof_row.addWidget(self.profile_combo, 1)
        prof_row.addWidget(self.profile_edit_btn)

        self.extra_edit = QTextEdit()
        self.extra_edit.setAcceptRichText(False)
        self.extra_edit.setFixedHeight(58)
        self.extra_edit.setPlaceholderText(
            "z. B.: Nur was den Zeitplan betrifft. — oder: Als E-Mail an das Team "
            "formulieren. — oder: Alle genannten Zahlen und Fristen als Tabelle.")
        self.extra_edit.setPlainText(str(self.settings.value("summary_extra", "")))
        self.extra_edit.setToolTip(
            "Freie Anweisung für diese Zusammenfassung — wird zusätzlich zur\n"
            "gewählten Vorlage berücksichtigt und geht ihr im Zweifel vor.\n"
            "Leer lassen = nur die Vorlage.")
        self.extra_clear_btn = QPushButton("✕")
        self.extra_clear_btn.setFixedWidth(34)
        self.extra_clear_btn.setToolTip("Anweisung leeren")
        self.extra_clear_btn.clicked.connect(self.extra_edit.clear)

        extra_row = QHBoxLayout()
        extra_row.setContentsMargins(0, 0, 0, 0)
        extra_row.addWidget(self.extra_edit, 1)
        extra_row.addWidget(self.extra_clear_btn, 0, Qt.AlignTop)

        self.instr_combo = QComboBox()
        self.instr_combo.setToolTip("Gespeicherte Anweisung laden")
        self.instr_combo.activated.connect(self._on_instruction_chosen)
        self.instr_save_btn = QPushButton("Merken …")
        self.instr_save_btn.setToolTip("Den Text oben unter einem Namen speichern")
        self.instr_save_btn.clicked.connect(self._save_instruction)
        self.instr_del_btn = QPushButton("Löschen")
        self.instr_del_btn.setToolTip("Die gewählte gespeicherte Anweisung entfernen")
        self.instr_del_btn.clicked.connect(self._delete_instruction)

        instr_row = QHBoxLayout()
        instr_row.setContentsMargins(0, 0, 0, 0)
        instr_row.addWidget(QLabel("gespeichert:"))
        instr_row.addWidget(self.instr_combo, 1)
        instr_row.addWidget(self.instr_save_btn)
        instr_row.addWidget(self.instr_del_btn)
        self._reload_instructions()

        grid.addWidget(lbl_mic, 0, 0)
        grid.addWidget(self.mic_combo, 0, 1)
        grid.addWidget(self.refresh_btn, 0, 2)
        grid.addWidget(self.mic_level, 0, 3)
        grid.addWidget(lbl_lb, 1, 0)
        grid.addWidget(self.lb_combo, 1, 1)
        grid.addWidget(self.lb_level, 1, 3)
        modell_row = QHBoxLayout()
        modell_row.setContentsMargins(0, 0, 0, 0)
        modell_row.setSpacing(8)
        self.model_combo.setMaximumWidth(330 if sys.platform == "darwin" else 260)
        self.lang_combo.setMaximumWidth(220)
        modell_row.addWidget(self.model_combo, 1)
        modell_row.addSpacing(12)
        modell_row.addWidget(lbl_lang)
        modell_row.addWidget(self.lang_combo)
        modell_row.addStretch(0)

        grid.addWidget(lbl_model, 2, 0)
        grid.addLayout(modell_row, 2, 1, 1, 3)
        geraet_row = QHBoxLayout()
        geraet_row.setContentsMargins(0, 0, 0, 0)
        self.geraet_combo.setMaximumWidth(220)
        geraet_row.addWidget(self.geraet_combo)
        geraet_row.addSpacing(12)
        lbl_oberflaeche = QLabel("Oberfläche:")
        lbl_oberflaeche.setToolTip("Sprache der Oberfläche für Live-Transkription und Diktat — "
                                   "gilt ab dem nächsten Start")
        self.oberflaeche_combo = QComboBox()
        self.oberflaeche_combo.addItem("Deutsch", "de")
        self.oberflaeche_combo.addItem("English", "en")
        self.oberflaeche_combo.setCurrentIndex(0 if sprache.aktuelle() == "de" else 1)
        self.oberflaeche_combo.currentIndexChanged.connect(self._oberflaeche_waehlen)
        geraet_row.addWidget(lbl_oberflaeche)
        geraet_row.addWidget(self.oberflaeche_combo)
        geraet_row.addStretch(1)
        grid.addWidget(lbl_geraet, 3, 0)
        grid.addLayout(geraet_row, 3, 1, 1, 3)
        grid.addWidget(self.geraet_hinweis, 4, 1, 1, 3)
        grid.addWidget(lbl_sens, 5, 0)
        grid.addLayout(sens_row, 5, 1, 1, 3)
        grid.addWidget(lbl_out, 6, 0)
        grid.addLayout(out_row, 6, 1, 1, 3)
        grid.addWidget(lbl_sum, 7, 0)
        grid.addLayout(sum_row, 7, 1, 1, 3)
        grid.addWidget(lbl_prof, 8, 0)
        grid.addLayout(prof_row, 8, 1, 1, 3)
        grid.addWidget(lbl_extra, 9, 0, Qt.AlignTop)
        grid.addLayout(extra_row, 9, 1, 1, 3)
        grid.addLayout(instr_row, 10, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        for combo in (self.mic_combo, self.lb_combo):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
            combo.view().setTextElideMode(Qt.ElideMiddle)
            combo.view().setMinimumWidth(560)

        for combo, zeichen in ((self.model_combo, 17 if sys.platform == "darwin" else 13),
                               (self.summary_combo, 18),
                               (self.lang_combo, 10), (self.instr_combo, 12),
                               (self.profile_combo, 10)):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(zeichen)
            combo.view().setTextElideMode(Qt.ElideMiddle)
            combo.view().setMinimumWidth(560)

        self.mic_combo.currentIndexChanged.connect(self._on_device_changed)
        self.lb_combo.currentIndexChanged.connect(self._on_device_changed)

        panel = QWidget()
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(8)
        pv.addLayout(grid)

        self.diar_check = QCheckBox("Mehrere Sprecher trennen (Gegenüber A, B, C …)")
        self.diar_check.setToolTip(
            "Unterscheidet mehrere Personen im System-Ton. Bei einem "
            "1:1-Telefonat nicht nötig — dort ist ohnehin nur eine Stimme zu hören.")
        self.diar_check.setChecked(
            str(self.settings.value("diarize", "false")).lower() == "true")
        pv.addWidget(self.diar_check)

        _mac = sys.platform == "darwin"
        self.nemotron_check = QCheckBox(
            "Sprecher nach dem Termin\nneu zuordnen (FluidAudio)" if _mac else
            "Sprecher nach dem Termin\nneu zuordnen (NeMo)")
        _haken, _bedienbar = _nachlauf_haken_stand(
            str(self.settings.value("nemotron_nachlauf", "false")).lower() == "true",
            core.nemotron_available())
        self.nemotron_check.setChecked(_haken)
        self.nemotron_check.setToolTip(
            "Optionaler Nachlauf nach dem Termin auf dem Apple-Chip (FluidAudio, VBx-Offline), "
            "höchstens 10 Minuten. Der Ton geht nur über den Arbeitsspeicher an den Helfer "
            "„diar_stdin“ und wird nicht als Datei gespeichert. Fehlt der Helfer oder sein Modell, "
            "ist der Haken ausgegraut (Einrichtung: packaging/macos/diar_einrichten.sh). Bei "
            "Fehlern bleibt die bisherige Sprecherzuordnung erhalten." if _mac else
            "Optionaler Nachlauf mit NVIDIA NeMo (rechnet speicherschonend auf dem Prozessor, "
            "höchstens 10 Minuten). Die Freischaltung setzt aktuell eine lokal eingerichtete "
            "NeMo-Umgebung (unter Linux mit CUDA) voraus; fehlt sie, ist der Haken ausgegraut. "
            "Bei Fehlern bleibt die bisherige Sprecherzuordnung erhalten.")
        self.nemotron_check.setEnabled(_bedienbar)
        pv.addWidget(self.nemotron_check)

        spk_row = QHBoxLayout()
        spk_row.setContentsMargins(24, 0, 0, 0)
        lbl_spk = QLabel("Wie viele Gegenüber?")
        lbl_spk.setToolTip("Bekannt = weniger Fehlzuordnungen. „automatisch“ schätzt "
                           "die Zahl und führt Ausreißer am Ende zusammen.\n"
                           "„1“ heißt: gar keine Sprecher-Trennung im System-Ton — "
                           "richtig für jedes 1:1-Telefonat.")
        self.spk_combo = QComboBox()
        self.spk_combo.addItem("automatisch", 0)
        for n in (1, 2, 3, 4, 5, 6):
            self.spk_combo.addItem(str(n), n)
        self.spk_combo.setToolTip(lbl_spk.toolTip())
        self._select_data(self.spk_combo, int(self.settings.value("max_speakers", 0) or 0))
        self.spk_combo.setEnabled(self.diar_check.isChecked())
        self.diar_check.toggled.connect(self.spk_combo.setEnabled)
        spk_row.addWidget(lbl_spk)
        spk_row.addWidget(self.spk_combo)
        spk_row.addStretch(1)
        pv.addLayout(spk_row)

        self.partial_check = QCheckBox("Mitlaufende Vorschau")
        self.partial_check.setToolTip(
            "Zeigt den Text schon WÄHREND des Sprechens unter dem Protokoll "
            "(kursiv, vorläufig). Der endgültige Satz wandert danach ins "
            "Protokoll. Braucht etwas mehr Rechenleistung.")
        self.partial_check.setChecked(
            str(self.settings.value("partial", "false")).lower() == "true")
        pv.addWidget(self.partial_check)

        self.fach_check = QCheckBox("Fachbegriffe bevorzugen")
        self.fach_check.setToolTip(
            "Gibt der Erkennung deine eigenen Begriffe aus der Datei fachbegriffe.txt mit "
            "(Knopf „Vorlagen …“). Ohne eigene Einträge ohne Wirkung.")
        self.fach_check.setChecked(
            str(self.settings.value("fachbegriffe", "true")).lower() == "true")
        pv.addWidget(self.fach_check)

        self.filler_check = QCheckBox(
            "Zuhör-Laute mitschreiben („Mhm“, „Hmm“, „Ähm“ …)")
        self.filler_check.setToolTip(
            "An (Standard): Zuhör-Laute stehen mit im Protokoll — sie wurden ja "
            "wirklich gesagt. Aus: knapperes Protokoll. Echte Antworten wie "
            "„Ja“, „Nein“ oder „Genau“ bleiben in jedem Fall erhalten.")
        self.filler_check.setChecked(
            str(self.settings.value("keep_fillers", "true")).lower() == "true")
        self.filler_check.toggled.connect(self._sync_filler_mode)
        pv.addWidget(self.filler_check)

        self.diagnose_check = QCheckBox("Diagnosedaten mitschreiben (.tsv)")
        self.diagnose_check.setToolTip(
            "Schreibt neben das Protokoll eine Tabelle mit einer Zeile je "
            "Äußerung: Dauer, Pegel, Modell-Kennzahlen, Wörter pro Sekunde "
            "und welcher Filter sie ggf. verworfen hat.\nNur für die Fehlersuche; "
            "die Datei kann auch Text enthalten, der aus dem eigentlichen "
            "Protokoll herausgefiltert wurde.")
        self.diagnose_check.setChecked(
            str(self.settings.value("diagnose", "false")).lower() == "true")
        pv.addWidget(self.diagnose_check)

        self.mitschnitt_check = QCheckBox("Eigenen Mikrofon-Ton mitschneiden (.wav)")
        self.mitschnitt_check.setToolTip(
            "Legt neben das Protokoll eine Tonspur vom Mikrofon, nie vom "
            "System-Ton. Am Headset ist das deine Stimme; im Präsenztermin oder "
            "über Lautsprecher nimmt das Mikrofon auch andere Personen im Raum "
            "auf.\nWozu: Mit dem Ton lassen sich Änderungen an den "
            "Filtern nachträglich an einer echten Aufnahme durchrechnen, statt "
            "sie zu schätzen.\nGröße: rund 115 MB je Stunde. Nach der Messung "
            "löschen.")
        self.mitschnitt_check.setChecked(False)
        self.settings.remove("mitschnitt")
        pv.addWidget(self.mitschnitt_check)

        self.messmodus_check = QCheckBox(
            "Messmodus für eigene Testaufnahmen (System-Ton + Stimmvektoren)")
        self.messmodus_check.setToolTip(
            "NUR für eine eigene Testaufnahme mit bekannter Wahrheit — nicht "
            "für Gespräche mit anderen.\nSchreibt zusätzlich zum Protokoll: den "
            "System-Ton als …_system.wav (also die Stimme des Gegenübers) und "
            "je erkannter Äußerung den Stimmvektor als …_stimmvektoren.tsv."
            "\nWozu: Nur damit lässt sich die Schwelle der Sprecher-Trennung "
            "nachrechnen, statt sie zu schätzen. Nach der Messung löschen.")
        self.messmodus_check.setChecked(False)
        self.settings.setValue("messmodus", "false")
        self.messmodus_check.toggled.connect(self._messmodus_gewechselt)
        pv.addWidget(self.messmodus_check)

        self.marken_check = QCheckBox("Marken setzen (alle 15 Minuten und nach Pausen)")
        self.marken_check.setToolTip(
            "Schreibt ⏱-Marken im Viertelstundentakt und ⏸-Marken nach einer "
            "Gesprächspause ins Protokoll.\nWozu: In einem 90-Minuten-Protokoll "
            "mit 600 Zeilen findet man die richtige Stelle sonst nur durch "
            "Lesen.\nDie Marken gehen NICHT in die Zusammenfassung ein.")
        self.marken_check.setChecked(
            str(self.settings.value("marken", "true")).lower() == "true")
        pv.addWidget(self.marken_check)

        self.mithoer_check = QCheckBox("Mithören: Hörfehler in langen Zeilen dulden")
        self.mithoer_check.setToolTip(
            "Nur ohne Headset wichtig: Hört das Mikrofon den Lautsprecher mit, lässt das "
            "Programm das Mitgehörte unter „Ich“ weg.\nMit Haken: Auch Kopien mit einzelnen "
            "Hörfehlern fallen weg (am Mac mit langen Zeilen nötig). Ein einzelnes eigenes "
            "Wort, das genau ein Wort des Gegenübers überdeckt, kann dabei verloren gehen; "
            "Verneinungen und Zahlen nie.\nOhne Haken: Mehr Kopien "
            "bleiben doppelt stehen.")
        self.mithoer_check.setChecked(
            str(self.settings.value("mithoer_locker", "true")).lower() == "true")
        pv.addWidget(self.mithoer_check)

        self.autosummary_check = QCheckBox("Nach dem Stoppen automatisch zusammenfassen")
        self.autosummary_check.setToolTip(
            "Startet die Zusammenfassung von selbst, sobald die Aufnahme endet — "
            "mit dem Profil und Modell, die oben eingestellt sind.\nDer "
            "Abbrechen-Knopf bleibt; wer sie nicht will, klickt ihn.")
        self.autosummary_check.setChecked(
            str(self.settings.value("autosummary", "false")).lower() == "true")
        pv.addWidget(self.autosummary_check)
        self._sync_filler_mode()

        for _lbl, _name in getattr(self, "_label_tooltips", []):
            _feld = getattr(self, _name, None)
            if _feld is not None and _lbl.toolTip() and not _feld.toolTip():
                _feld.setToolTip(_lbl.toolTip())

        self.consent = QCheckBox("Einwilligung aller Beteiligten liegt vor")
        self.consent.setToolTip(
            "Ohne diesen Haken lässt sich die Aufnahme nicht starten.")
        # Der Haken wird nur über den Knopf „Einstellungen speichern“ gemerkt (Schlüssel
        # einwilligung), nie automatisch; nach dem Stopp geht er wie bisher aus.
        self.settings.remove("consent")
        self.consent.setChecked(
            str(self.settings.value("einwilligung", "false")).lower() == "true")
        self.consent.stateChanged.connect(self._update_start_enabled)

        self.settings_scroll = QScrollArea()
        self.settings_scroll.setWidget(panel)
        self.settings_scroll.setWidgetResizable(True)
        self.settings_scroll.setFrameShape(QFrame.NoFrame)
        self.settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._settings_raster_adapter = EinstellungsViewportRaster(self.settings_scroll, grid)

        bottom = QWidget()
        bv = QVBoxLayout(bottom)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(8)

        bv.addWidget(self.consent)

        row = QHBoxLayout()
        self.start_btn = QPushButton("▶  Aufnahme starten")
        self.start_btn.setMinimumHeight(44)
        _btn_font = self.start_btn.font()
        _btn_font.setPointSize(11)
        _btn_font.setBold(True)
        self.start_btn.setFont(_btn_font)
        self.start_btn.clicked.connect(self._on_start_stop_clicked)
        self.start_btn.setFocusPolicy(Qt.NoFocus)
        row.addWidget(self.start_btn, 1)
        self.pause_btn = QPushButton(KNOPF_PAUSE)
        self.pause_btn.setMinimumHeight(44)
        self.pause_btn.setFont(_btn_font)
        self.pause_btn.setFocusPolicy(Qt.NoFocus)
        self.pause_btn.setToolTip(
            "Hält die Aufnahme an — in der Pause wird nichts aufgenommen und "
            "nichts verschriftet. „Weiter“ setzt dasselbe Protokoll fort.")
        self.pause_btn.clicked.connect(self._on_pause_clicked)
        self.pause_btn.hide()
        row.addWidget(self.pause_btn)
        bv.addLayout(row)

        self.status_lbl = QLabel("Bereit.")
        self.status_lbl.setStyleSheet(f"color:{self.C['muted']};")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setMinimumWidth(1)
        bv.addWidget(self.status_lbl)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(f"color:{self.C['sep']};")
        bv.addWidget(sep)

        tools = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Im Protokoll suchen …  (Enter = weiter)")
        self.search_edit.returnPressed.connect(self._find_next)
        self.search_edit.setClearButtonEnabled(True)
        zoom_out = QToolButton(text="A−")
        zoom_out.setToolTip("Schrift kleiner")
        zoom_out.clicked.connect(lambda: self.transcript.zoomOut(1))
        zoom_in = QToolButton(text="A+")
        zoom_in.setToolTip("Schrift größer")
        zoom_in.clicked.connect(lambda: self.transcript.zoomIn(1))
        tools.addWidget(self.search_edit, 1)
        tools.addWidget(zoom_out)
        tools.addWidget(zoom_in)
        self.search_row_widget = QWidget()
        self.search_row_widget.setLayout(tools)
        bv.addWidget(self.search_row_widget)

        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self._protokoll_folgt = True
        _sb = self.transcript.verticalScrollBar()
        _sb.valueChanged.connect(self._protokoll_rollstand)
        _sb.rangeChanged.connect(self._protokoll_bereich_neu)
        self.transcript.setStyleSheet(
            f"QTextEdit{{background:{self.C['bg']}; border:1px solid {self.C['border']}; "
            f"border-radius:8px; padding:8px; font-size:11pt;}}")
        self.transcript.document().setMaximumBlockCount(4000)
        bv.addWidget(self.transcript, 1)

        self.preview_lbl = QLabel("")
        self.preview_lbl.setWordWrap(True)
        self.preview_lbl.setStyleSheet(f"color:{self.C['muted']}; font-style:italic;")
        bv.addWidget(self.preview_lbl)

        self.legend = QWidget()
        legend_v = QVBoxLayout(self.legend)
        legend_v.setContentsMargins(0, 0, 0, 0)
        legend_v.setSpacing(2)
        legend_h = QHBoxLayout()
        legend_h.setContentsMargins(0, 0, 0, 0)
        legend_h.setSpacing(4)
        legend_geg = QLabel(
            f'<span style="color:{self.C["other"]};">■ ' + sprache.tr('Gegenüber (System-Ton)') + '</span>')
        legend_ich = QLabel(
            f'<span style="color:{self.C["me"]};">■ ' + sprache.tr('Ich (Mikrofon)') + '</span>')
        self.mini_geg = self._mini_pegel(self.C["other"])
        self.mini_ich = self._mini_pegel(self.C["me"])
        self._mini_farbe = {id(self.mini_geg): self.C["other"],
                            id(self.mini_ich): self.C["me"]}
        legend_h.addWidget(legend_geg)
        legend_h.addWidget(self.mini_geg)
        legend_h.addSpacing(12)
        legend_h.addWidget(legend_ich)
        legend_h.addWidget(self.mini_ich)
        legend_h.addStretch(1)
        legend_v.addLayout(legend_h)
        self.leise_hinweis = QLabel("")
        self.leise_hinweis.setWordWrap(True)
        self.leise_hinweis.setStyleSheet(
            f"color:{GELB if self._dark else GELB_LIGHT};")
        self.leise_hinweis.hide()
        legend_v.addWidget(self.leise_hinweis)
        bv.addWidget(self.legend)

        self.toggle_settings_btn = QToolButton()
        self.toggle_settings_btn.setText("Einstellungen")
        self.toggle_settings_btn.setCheckable(True)
        self.toggle_settings_btn.setChecked(
            str(self.settings.value("settings_collapsed", "false")).lower() == "true")
        self.toggle_settings_btn.setToolTipDuration(-1)
        self.toggle_settings_btn.setToolTip("Einstellungen ein-/ausklappen")
        self.toggle_settings_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle_settings_btn.toggled.connect(self._on_toggle_settings)
        root.addWidget(self.toggle_settings_btn)

        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.addWidget(self.settings_scroll)
        self.splitter.addWidget(bottom)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(1, False)
        self.splitter.setHandleWidth(10)
        self.splitter.setStyleSheet(
            "QSplitter::handle:vertical{"
            f"background:{self.C['sep']}; border-radius:4px; margin:2px 120px;}}")
        _griff = self.splitter.handle(1)
        _griff.setToolTip("Ziehen: Einstellungen größer oder kleiner, Protokoll entsprechend")
        _griff.setCursor(Qt.SplitVCursor)
        root.addWidget(self.splitter, 1)
        _split_state = self.settings.value("splitter")
        if _split_state is not None:
            self.splitter.restoreState(_split_state)
        self._on_toggle_settings(self.toggle_settings_btn.isChecked())

        self.save_btn = QPushButton("Kopie speichern unter …")
        self.save_btn.setToolTip(
            "Legt eine KOPIE an einem Ort deiner Wahl ab — auch als Word-Dokument.\n"
            "Das Protokoll selbst ist längst gespeichert: Es wird während der "
            "Aufnahme fortlaufend geschrieben, auch wenn du hier nie drückst.")
        self.save_btn.clicked.connect(self._save_as)
        self.summary_btn = QPushButton("Zusammenfassung erstellen")
        self.summary_btn.setToolTip(
            "Fasst das Protokoll über ein lokales KI-Modell zusammen und hängt das Ergebnis unten an die Protokolldatei an. Nichts verlässt den Rechner.")
        self.summary_btn.clicked.connect(self._make_summary)
        self.summary_btn.setFocusPolicy(Qt.NoFocus)
        self.polish_btn = QPushButton("Lesefassung erstellen")
        self.polish_btn.setToolTip("Geglättete, gut lesbare Fassung als separate "
                                   "Datei — das Original-Protokoll bleibt unverändert.")
        self.polish_btn.clicked.connect(self._make_polish)
        self.polish_btn.setFocusPolicy(Qt.NoFocus)
        self.open_btn = QPushButton("Protokoll-Ordner öffnen")
        self.open_btn.setToolTip(
            "Öffnet den Ordner, in dem die Protokolle liegen.")
        self.open_btn.clicked.connect(self._open_folder)
        self.open_file_btn = QPushButton("Protokoll öffnen")
        self.open_file_btn.setToolTip(
            "Öffnet die Protokolldatei dieses Gesprächs mit dem Standardprogramm.")
        self.open_file_btn.clicked.connect(self._protokoll_oeffnen)
        for b in (self.save_btn, self.summary_btn, self.polish_btn, self.open_btn,
                  self.open_file_btn):
            b.setEnabled(False)
        self.cancel_summary_btn = QPushButton("Abbrechen")
        self.cancel_summary_btn.setToolTip("Laufende Zusammenfassung oder Lesefassung "
                                           "nach dem aktuellen Abschnitt beenden")
        self.cancel_summary_btn.clicked.connect(self._cancel_summary)
        self.cancel_summary_btn.setFocusPolicy(Qt.NoFocus)
        self.cancel_summary_btn.hide()
        self.file_btn = QPushButton("Audiodatei transkribieren …")
        self.file_btn.setToolTip(
            "Eine vorhandene Aufnahme (WAV/MP3/M4A/MP4 …) nachträglich verschriften — ohne Live-Mitschnitt.")
        self.file_btn.clicked.connect(self._transcribe_file_dialog)

        self.new_btn = QPushButton("Neues Gespräch")
        self.new_btn.setToolTip(
            "Räumt die Anzeige für das nächste Gespräch auf: Protokollfenster, "
            "Suchfeld und Zusatzanweisung werden geleert. Die gespeicherte "
            "Protokolldatei bleibt selbstverständlich erhalten — sie liegt im "
            "Protokoll-Ordner. Geräte und Einstellungen bleiben unverändert.")
        self.new_btn.clicked.connect(self._neues_gespraech)

        self.settings_btn = QPushButton("⚙  Einstellungen speichern")
        self.settings_btn.setToolTip(
            "Aktuelle Auswahl, Haken und Fenstergröße merken — beim nächsten Start "
            "wieder da (Mikrofon-Mitschnitt und Messmodus bleiben aus "
            "Sicherheitsgründen aus)")
        self.settings_btn.clicked.connect(lambda: self._save_settings())

        self.knopfraster = AdaptivesKnopfraster(
            [self.save_btn, self.summary_btn, self.polish_btn, self.open_btn,
             self.open_file_btn, self.file_btn, self.new_btn, self.settings_btn,
             self.cancel_summary_btn], max_spalten=4)
        root.addWidget(self.knopfraster)

    def _mini_pegel(self, farbe):
        b = QProgressBar()
        b.setRange(0, 100)
        b.setValue(0)
        b.setTextVisible(False)
        b.setFixedSize(40, 8)
        b.setToolTip("Eingangspegel dieses Kanals — gelb, wenn der Kanal leise ist")
        self._mini_stil(b, farbe)
        return b

    def _mini_stil(self, b, farbe):
        b.setStyleSheet(
            f"QProgressBar{{border:1px solid {self.C['border']}; border-radius:3px; "
            f"background:transparent;}} "
            f"QProgressBar::chunk{{background:{farbe}; border-radius:2px;}}")

    def _pegel_hinweis_aktualisieren(self):
        teile = []
        leise = {}
        for label, text in ((core.LOOPBACK_LABEL,
                             "⚠ Gegenüber leise — Lautstärke im Call prüfen"),
                            (core.MIC_LABEL,
                             "⚠ Ich leise — Mikrofonpegel prüfen")):
            ist = bool(self._recording and not self._pegel_pausiert()
                       and self._pegel_waechter.leise(label))
            leise[label] = ist
            if ist:
                teile.append(text)
        neu = "   ".join(teile)
        gelb = GELB if self._dark else GELB_LIGHT
        for label, mini in ((core.LOOPBACK_LABEL, self.mini_geg),
                            (core.MIC_LABEL, self.mini_ich)):
            soll = gelb if leise[label] else self._mini_farbe[id(mini)]
            if getattr(mini, "_aktuelle_farbe", None) != soll:
                mini._aktuelle_farbe = soll
                self._mini_stil(mini, soll)
        if neu != self._leise_text:
            self._leise_text = neu
            self.leise_hinweis.setText(neu)
            self.leise_hinweis.setVisible(bool(neu))

    def _neues_gespraech(self):
        if self._recording:
            QMessageBox.information(self, "Aufnahme läuft",
                                    "Bitte zuerst die Aufnahme stoppen.")
            return
        if self._summary_aktiv:
            self.bridge.status.emit(
                "Zusammenfassung oder Lesefassung läuft noch — erst abwarten oder "
                "„Abbrechen“.", LTERRA)
            return
        hat_inhalt = bool(self.transcript.toPlainText().strip())
        if hat_inhalt:
            hinweis = "Die Anzeige wird geleert."
            if self.out_path and os.path.exists(self.out_path):
                hinweis += (f"\n\nDas bisherige Protokoll bleibt gespeichert:\n"
                            f"{self.out_path}")
            if QMessageBox.question(
                    self, "Neues Gespräch", hinweis + "\n\nFortfahren?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes) != QMessageBox.Yes:
                return
        self.transcript.clear()
        self.search_edit.clear()
        self.preview_lbl.setText("")
        self.extra_edit.clear()
        self._summary_lines = []
        self.out_path = None
        self._export_path = None
        self._protokollfeld_zeigen(False)
        self.setWindowTitle(
            f"Live-Transkription {core.APP_VERSION} — Mikrofon & System-Ton")
        if not self.toggle_settings_btn.isChecked():
            self._einstellungen_sichtbar_machen()
        for b in (self.save_btn, self.summary_btn, self.polish_btn, self.open_btn,
                  self.open_file_btn):
            b.setEnabled(False)
        self.bridge.status.emit("Bereit für das nächste Gespräch.", MUTED)

    def _load_devices(self):
        self._loading_devices = True
        self._stop_level_monitors()
        pa = core.make_pa()
        try:
            inputs = core.list_input_devices(pa)
            loopbacks = core.list_loopback_devices(pa)
            def_mic = core.default_mic_index(pa)
            def_lb = core.default_loopback_index(pa)
            vorzug_mic = core.bevorzugtes_mikrofon_index(pa, inputs)
        finally:
            core.pa_beenden(pa)

        self.mic_combo.clear()
        for idx, name, rate, ch in inputs:
            self.mic_combo.addItem(f"[{idx}] {name}", idx)
        if def_mic is not None:
            i = self.mic_combo.findData(def_mic)
            if i >= 0:
                self.mic_combo.setCurrentIndex(i)

        self.lb_combo.clear()
        self.lb_combo.addItem("(kein System-Ton / nur Mikrofon)", None)
        for idx, name in loopbacks:
            self.lb_combo.addItem(f"[{idx}] {name}", idx)
        if def_lb is not None:
            i = self.lb_combo.findData(def_lb)
            if i >= 0:
                self.lb_combo.setCurrentIndex(i)
        elif self.lb_combo.count() > 1:
            self.lb_combo.setCurrentIndex(1)

        def _gespeichert_waehlen(combo, schluessel):
            gespeichert = core.geraet_ohne_index(self.settings.value(schluessel))
            if not gespeichert:
                return
            for i in range(combo.count()):
                if core.geraet_ohne_index(combo.itemText(i)) == gespeichert:
                    combo.setCurrentIndex(i)
                    return
        _gespeichert_waehlen(self.mic_combo, "mic_text")
        _gespeichert_waehlen(self.lb_combo, "lb_text")
        if vorzug_mic is not None:
            self._select_data(self.mic_combo, vorzug_mic)

        if not self._recording:
            if loopbacks:
                self.bridge.status.emit("Bereit.", MUTED)
            else:
                self.bridge.status.emit(
                    "Kein aktives System-Ton-Gerät gefunden — für Gegenüber ein aktives "
                    "Wiedergabegerät (Headset/Boxen) als Standard setzen. "
                    "Nur das Mikrofon (Ich) ist bereit.",
                    MUTED)

        self._loading_devices = False
        self._start_level_monitors()
        self._update_start_enabled()

    def _select_data(self, combo, data):
        i = combo.findData(data)
        if i >= 0:
            combo.setCurrentIndex(i)

    def _choose_out_dir(self):
        d = QFileDialog.getExistingDirectory(
            self, "Speicherort für Protokolle wählen", self.out_dir)
        if d:
            self.out_dir = d
            self.out_label.setText(pfad_umbruchfaehig(d))
            self.out_label.setToolTip(d)
            self.settings.setValue("out_dir", d)

    def _on_toggle_settings(self, collapsed):
        self.toggle_settings_btn.setArrowType(Qt.RightArrow if collapsed else Qt.DownArrow)
        if collapsed:
            self._split_sizes = self.splitter.sizes()
            self.settings_scroll.setVisible(False)
        else:
            self.settings_scroll.setVisible(True)
            if self._split_sizes and all(self._split_sizes):
                self.splitter.setSizes(self._split_sizes)
            self._einstellungen_sichtbar_machen()
        self.settings.setValue("settings_collapsed", "true" if collapsed else "false")

    def _einstellungen_sichtbar_machen(self):
        gebraucht = self.settings_scroll.widget().sizeHint().height()
        gesamt = max(self.splitter.height(), 1)
        leer = not (self.transcript.toPlainText().strip() or self._summary_lines)
        MIN_PROTOKOLL = 48 if leer else 140
        soll = min(gebraucht + 8, max(gesamt - MIN_PROTOKOLL, 100))
        oben = (self.splitter.sizes() + [0, 0])[0]
        unten = self.splitter.widget(1) if self.splitter.count() > 1 else None
        unten_min = max(MIN_PROTOKOLL, unten.minimumSizeHint().height() if unten else 0)
        machbar = max(100, gesamt - self.splitter.handleWidth() - unten_min)
        if soll > machbar:
            soll = machbar
        if soll < gebraucht + 8:
            soll = self._einstellungen_zeilengrenze(soll)
            if leer and oben != soll:
                self.splitter.setSizes([soll, max(gesamt - soll, MIN_PROTOKOLL)])
                for _ in range(3):
                    erhalten = (self.splitter.sizes() + [0])[0]
                    if erhalten <= 0 or erhalten == soll:
                        break
                    soll = self._einstellungen_zeilengrenze(erhalten)
                    if soll == erhalten:
                        break
                    self.splitter.setSizes([soll, max(gesamt - soll, MIN_PROTOKOLL)])
                return
        if oben < soll:
            self.splitter.setSizes([soll, max(gesamt - soll, MIN_PROTOKOLL)])
        if not leer:
            self._einstellungen_einrasten_mit_protokoll()
            QTimer.singleShot(0, self._einstellungen_einrasten_mit_protokoll)

    @classmethod
    def _raster_widgets(cls, item):
        w = item.widget()
        if w is not None:
            return [w]
        lay = item.layout()
        res = []
        if lay is not None:
            for i in range(lay.count()):
                res += cls._raster_widgets(lay.itemAt(i))
        return res

    def _einstellungen_zeilengrenze(self, hoechstens, untergrenze=100):
        flaeche = self.settings_scroll.widget()
        if flaeche is None:
            return hoechstens
        from PySide6.QtCore import QPoint
        rahmen = 2 * self.settings_scroll.frameWidth()
        if flaeche.layout() is not None:
            flaeche.layout().activate()
        kanten = []
        adapter = getattr(self, "_settings_raster_adapter", None)
        schmal = bool(adapter is not None and adapter.narrow)
        beschriftungen = set()
        if schmal:
            for item, pos, _a in adapter.original:
                if pos[1] == 0 and item.widget() is not None:
                    beschriftungen.add(item.widget())
        verboten = set()
        for w in flaeche.findChildren(QWidget):
            if not w.isVisibleTo(flaeche) or w.height() <= 0:
                continue
            if any(k.isVisibleTo(flaeche) for k in w.findChildren(
                    QWidget, options=Qt.FindDirectChildrenOnly)):
                continue
            oben_w = w.mapTo(flaeche, QPoint(0, 0)).y()
            kanten.append((oben_w, oben_w + w.height()))
            if w in beschriftungen:
                verboten.add(oben_w + w.height())
        if schmal:
            zeilen = {}
            for item, pos, _a in adapter.original:
                z = zeilen.setdefault(pos[0], [False, []])
                z[0] = z[0] or pos[1] == 0
                z[1] += [x for x in self._raster_widgets(item)
                         if x.isVisibleTo(flaeche) and x.height() > 0]
            for hat_beschriftung, ws in zeilen.values():
                if hat_beschriftung and len(ws) > 1:
                    ys = [x.mapTo(flaeche, QPoint(0, 0)).y() for x in ws]
                    kanten.append((min(ys), max(y + x.height() for y, x in zip(ys, ws))))
        if not kanten:
            return hoechstens
        if not any(o < hoechstens - rahmen < u for o, u in kanten):
            return hoechstens
        bester = None
        for _, unten in kanten:
            if unten in verboten:
                continue
            for luft in (5, 4, 3, 2, 1):
                linie = unten + luft
                if linie + rahmen > hoechstens:
                    continue
                if any(oben_k < linie < unten_k for oben_k, unten_k in kanten):
                    continue
                if bester is None or linie > bester:
                    bester = linie
                break
        if bester is None:
            return hoechstens
        return max(untergrenze, min(hoechstens, bester + rahmen))

    def _protokollfeld_zeigen(self, sichtbar):
        for w in (self.transcript, self.search_row_widget, self.legend):
            if w is not None:
                w.setVisible(sichtbar)

    def _protokoll_bekommt_platz(self):
        self._protokollfeld_zeigen(True)
        if not self.settings_scroll.isVisible():
            return
        gesamt = max(self.splitter.height(), 1)
        unten = (self.splitter.sizes() + [0, 0])[1]
        if unten >= 140:
            self._einstellungen_einrasten_mit_protokoll()
            QTimer.singleShot(0, self._einstellungen_einrasten_mit_protokoll)
            return
        neu_unten = min(max(gesamt // 2, 140), max(gesamt - 100, 0))
        self.splitter.setSizes([max(gesamt - neu_unten, 100), neu_unten])
        self._einstellungen_einrasten_mit_protokoll()

    def _einstellungen_fuer_aufnahme(self, laeuft):
        if laeuft:
            self._auto_eingeklappt = not self.toggle_settings_btn.isChecked()
            if self._auto_eingeklappt:
                self.toggle_settings_btn.setChecked(True)
            self._protokollfeld_zeigen(True)
        elif self._auto_eingeklappt:
            self._auto_eingeklappt = False
            self.toggle_settings_btn.setChecked(False)

    def _find_next(self):
        text = self.search_edit.text().strip()
        if not text:
            return
        if not self.transcript.find(text):
            self.transcript.moveCursor(QTextCursor.Start)
            if not self.transcript.find(text):
                self.bridge.status.emit(f"„{text}“ nicht gefunden.", MUTED)

    def _on_device_changed(self, *_):
        if not self._loading_devices:
            self._restart_level_monitors()

    def _start_level_monitors(self):
        if self._recording or self._monitor_stop is not None:
            return
        mic_idx = self.mic_combo.currentData()
        lb_idx = self.lb_combo.currentData()
        if mic_idx is None and lb_idx is None:
            return
        try:
            self._monitor_pa = core.make_pa()
        except Exception:
            self._monitor_pa = None
            return
        self._monitor_stop = threading.Event()
        self._monitors = []
        if mic_idx is not None:
            self._monitors.append(core.LevelMonitor(
                self._monitor_pa, mic_idx,
                lambda r: self.bridge.level.emit(core.MIC_LABEL, r),
                self._monitor_stop))
        if lb_idx is not None:
            self._monitors.append(core.LevelMonitor(
                self._monitor_pa, lb_idx,
                lambda r: self.bridge.level.emit(core.LOOPBACK_LABEL, r),
                self._monitor_stop))
        for m in self._monitors:
            m.start()

    def _stop_level_monitors(self):
        if self._monitor_stop is None:
            return
        self._monitor_stop.set()
        monitore, pa = list(self._monitors), self._monitor_pa
        if monitore or pa:
            threading.Thread(target=self._monitore_abraeumen, args=(monitore, pa),
                             daemon=True, name="Pegel-Monitore beenden").start()
        self._monitor_pa = None
        self._monitor_stop = None
        self._monitors = []
        self.mic_level.setValue(0)
        self.lb_level.setValue(0)
        self.mini_ich.setValue(0)
        self.mini_geg.setValue(0)

    @staticmethod
    def _monitore_abraeumen(monitore, pa):
        for m in monitore:
            m.join(timeout=1.5)
        if pa and not any(m.is_alive() for m in monitore):
            try:
                core.pa_beenden(pa)
            except Exception:
                pass

    def _restart_level_monitors(self):
        self._stop_level_monitors()
        self._start_level_monitors()

    def _on_level(self, label, rms):
        bar = self.mic_level if label == core.MIC_LABEL else self.lb_level
        prozent = core.level_to_percent(rms)
        bar.setValue(prozent)
        (self.mini_ich if label == core.MIC_LABEL else self.mini_geg).setValue(prozent)
        if self._recording:
            if not self._pegel_pausiert():
                schwelle, ruhe = self._pegel_lage(label)
                self._pegel_waechter.melde(label, rms, schwelle=schwelle, ruhepegel=ruhe)
            self._pegel_hinweis_aktualisieren()

    def _pegel_pausiert(self):
        return bool(getattr(self.session, "pausiert", False)) if self.session is not None else False

    def _pegel_lage(self, label):
        lage = getattr(self.session, "pegel_lage", None) if self.session is not None else None
        if lage is None:
            return None, None
        try:
            return lage(label)
        except Exception:
            return None, None

    def _tick_recording(self):
        if self._rec_started is None:
            return
        secs = int(time.time() - self._rec_started)
        if self.session is not None and getattr(self.session, "pausiert", False):
            self.setWindowTitle(f"⏸ {secs // 60:02d}:{secs % 60:02d} — pausiert — "
                                "Live-Transkription")
        else:
            self.setWindowTitle(f"● {secs // 60:02d}:{secs % 60:02d} — Live-Transkription")

    def _on_sens_changed(self):
        self.settings.setValue("strictness", self.sens_slider.value())

    def _rechengeraet_pruefen(self, *_):
        text = core.rechengeraet_hinweis(self.model_combo.currentData(),
                                         self.geraet_combo.currentData())
        self.geraet_hinweis.setText(text)
        self.geraet_hinweis.setVisible(bool(text))
        return text

    def _sync_gate_ui(self, *_):
        self.sens_slider.setEnabled(not self.autogate_check.isChecked())

    def _sync_filler_mode(self, *_):
        core.DROP_FILLERS = not self.filler_check.isChecked()

    def _save_settings(self, announce=True):
        s = self.settings
        s.setValue("model", self.model_combo.currentData())
        s.setValue("rechengeraet", self.geraet_combo.currentData()
                   or core.DEFAULT_RECHENGERAET)
        s.setValue("language", self.lang_combo.currentData()
                   or ("en" if sprache.englisch() else "de"))
        s.setValue("out_dir", self.out_dir)
        s.setValue("strictness", self.sens_slider.value())
        s.setValue("auto_gate", "true" if self.autogate_check.isChecked() else "false")
        s.setValue("diarize", "true" if self.diar_check.isChecked() else "false")
        s.setValue("nemotron_nachlauf", "true" if self.nemotron_check.isChecked() else "false")
        s.setValue("max_speakers", str(int(self.spk_combo.currentData() or 0)))
        s.setValue("partial", "true" if self.partial_check.isChecked() else "false")
        s.setValue("fachbegriffe", "true" if self.fach_check.isChecked() else "false")
        s.setValue("keep_fillers", "true" if self.filler_check.isChecked() else "false")
        s.setValue("diagnose", "true" if self.diagnose_check.isChecked() else "false")
        s.setValue("messmodus", "false")
        s.setValue("marken", "true" if self.marken_check.isChecked() else "false")
        s.setValue("mithoer_locker", "true" if self.mithoer_check.isChecked() else "false")
        s.setValue("autosummary",
                   "true" if self.autosummary_check.isChecked() else "false")
        s.setValue("summary_model",
                   core.model_name_from_label(self.summary_combo.currentText()))
        s.setValue("summary_profile", self.profile_combo.currentText())
        s.setValue("summary_extra", self.extra_edit.toPlainText().strip())
        s.setValue("mic_text", self.mic_combo.currentText())
        s.setValue("lb_text", self.lb_combo.currentText())
        s.setValue("win_w", self.width())
        s.setValue("win_h", self.height())
        s.setValue("win_x", self.x())
        s.setValue("win_y", self.y())
        s.setValue("splitter", self.splitter.saveState())
        s.remove("sensitivity")
        if announce:
            s.setValue("einwilligung", "true" if self.consent.isChecked() else "false")
        s.sync()
        if announce:
            self.bridge.status.emit(
                "Einstellungen gespeichert — Auswahl, Haken, Geräte und Fensterlage "
                "(Mitschnitt und Messmodus bleiben beim Neustart aus).",
                LNAVY)

    def _update_start_enabled(self):
        if self._stopping or (self.session and getattr(self.session, "stop_failed", False)):
            self.start_btn.setEnabled(False)
            return
        if self._recording:
            return
        fehlt = []
        if not self.consent.isChecked():
            fehlt.append(sprache.tr("Haken „Einwilligung aller Beteiligten liegt vor“ setzen"))
        if self.mic_combo.count() == 0:
            fehlt.append(sprache.tr("ein Mikrofon wählen (↻ Geräte)"))
        self.start_btn.setEnabled(not fehlt)
        aktuell = self.status_lbl.text()
        hinweis, bereit = sprache.tr(HINWEIS_START_FEHLT), sprache.tr("Bereit.")
        if fehlt:
            if aktuell == bereit or aktuell.startswith(hinweis):
                self.bridge.status.emit(hinweis + " " + " · ".join(fehlt), MUTED)
        elif aktuell.startswith(hinweis):
            self.bridge.status.emit(bereit, MUTED)
        self.start_btn.setToolTip(
            "" if not fehlt else hinweis + " " + " · ".join(fehlt))

    def _messmodus_gewechselt(self, an):
        if an:
            self.bridge.status.emit(
                "Messmodus AN — System-Ton und Stimmvektoren werden "
                "mitgeschrieben. Nur für eigene Testaufnahmen.", LTERRA)
        else:
            self.bridge.status.emit("Messmodus aus.", MUTED)

    def _set_controls_enabled(self, enabled):
        for w in (self.mic_combo, self.lb_combo, self.model_combo, self.geraet_combo,
                  self.refresh_btn, self.consent, self.lang_combo,
                  self.sens_slider, self.out_btn, self.file_btn, self.diar_check,
                  self.partial_check, self.fach_check, self.filler_check,
                  self.diagnose_check, self.mitschnitt_check,
                  self.messmodus_check, self.mithoer_check,
                  self.autogate_check,
                  self.summary_combo, self.profile_combo, self.profile_edit_btn,
                  self.refresh_models_btn, self.test_llm_btn,
                  self.extra_edit, self.extra_clear_btn,
                  self.instr_combo, self.instr_save_btn, self.instr_del_btn):
            w.setEnabled(enabled)
        self.new_btn.setEnabled(enabled and not self._summary_aktiv)
        if enabled:
            self._sync_gate_ui()
        self.nemotron_check.setEnabled(enabled and core.nemotron_available())

    def _on_start_stop_clicked(self):
        if self._recording:
            self._stopp_quelle = "Knopf"
            self._stop_recording()
        else:
            self._start_recording()

    def _on_pause_clicked(self):
        s = self.session
        if not self._recording or self._stopping or s is None:
            return
        if s.pausiert:
            if s.fortsetzen():
                lauf_notieren("WEITER")
                self.pause_btn.setText(KNOPF_PAUSE)
                self.bridge.status.emit("Aufnahme läuft weiter.", LNAVY)
        elif s.pause():
            lauf_notieren("PAUSE")
            self.pause_btn.setText(KNOPF_WEITER)
            self.bridge.status.emit(
                "Pausiert — es wird nichts aufgenommen. „Weiter“ setzt dasselbe "
                "Protokoll fort.", LTERRA)
        self._tick_recording()

    def _start_recording(self):
        if self._stopping or (self.session and getattr(self.session, "stop_failed", False)):
            self.bridge.status.emit("Abschluss der bisherigen Sitzung noch offen.", LTERRA)
            return
        if self._summary_aktiv:
            self.bridge.status.emit(
                "Zusammenfassung oder Lesefassung läuft noch — erst abwarten oder "
                "„Abbrechen“, dann die neue Aufnahme starten.", LTERRA)
            return
        mic_idx = self.mic_combo.currentData()
        lb_idx = self.lb_combo.currentData()
        model_name = self.model_combo.currentData()
        self._rechengeraet_wahl = (self.geraet_combo.currentData()
                                   or core.DEFAULT_RECHENGERAET)
        language, self._allowed_langs = core.sprach_modus(
            self.lang_combo.currentData())
        if mic_idx is None:
            QMessageBox.warning(self, "Kein Mikrofon", "Es wurde kein Mikrofon gewählt.")
            return
        if not self._modell_download_bestaetigt(model_name):
            return

        min_rms = core.strictness_to_min_rms(self.sens_slider.value())
        auto_gate = self.autogate_check.isChecked()
        self._max_spk = int(self.spk_combo.currentData() or 0) or core.DEFAULT_MAX_SPEAKERS
        diarize_on = core.diarisierung_noetig(
            self.diar_check.isChecked(), self._max_spk,
            messmodus=self.messmodus_check.isChecked())
        self._diagnose_on = self.diagnose_check.isChecked()
        self._mitschnitt_on = self.mitschnitt_check.isChecked()
        self._messmodus_on = self.messmodus_check.isChecked()
        self._marken_on = self.marken_check.isChecked()
        self._mithoer_locker = self.mithoer_check.isChecked()
        self._autosummary_on = self.autosummary_check.isChecked()
        partial_on = self.partial_check.isChecked()
        fach_on = self.fach_check.isChecked()
        nemotron_on = (self.nemotron_check.isChecked()
                       and self.nemotron_check.isEnabled())
        self._nemotron_on = nemotron_on
        self._summary_started_for_stop = False

        self._save_settings(announce=False)

        self.start_btn.setEnabled(False)
        self.start_btn.setText("… bitte warten")
        self._starting = True
        self._set_controls_enabled(False)
        self.summary_btn.setEnabled(False)
        self.polish_btn.setEnabled(False)
        self.preview_lbl.setText("")
        self._stop_level_monitors()
        self.bridge.status.emit("Modell wird geladen …", MUTED)

        threading.Thread(
            target=self._worker_start,
            args=(mic_idx, lb_idx, model_name, language, min_rms, auto_gate,
                  diarize_on, partial_on, fach_on, nemotron_on),
            daemon=True).start()

    def _modell_download_bestaetigt(self, model_name):
        """Fragt vor dem ersten Laden eines Modells mit Größenangabe nach."""
        mlx = sys.platform == "darwin" and self.geraet_combo.currentData() != "cpu"
        frage = modelle.download_frage(model_name, mlx=mlx and modelle.grafik_vorhanden())
        return not frage or QMessageBox.question(
            self, "Modell laden", frage) == QMessageBox.Yes

    def _worker_start(self, mic_idx, lb_idx, model_name, language, min_rms,
                      auto_gate, diarize_on, partial_on, fach_on, nemotron_on=False):
        previous_session = self.session
        session = None
        try:
            geraet = self._rechengeraet_wahl
            schluessel = (model_name, geraet)
            if geraet != "cpu":
                entladen = core.fremde_llms_entladen()
                if entladen:
                    self.bridge.status.emit(
                        f"Grafikkarte frei gemacht: {len(entladen)} Sprachmodell(e) entladen.",
                        MUTED)
                core.gpu_prioritaet_senken()
            model = self.model
            if model is None or self._model_key != schluessel:
                if model is not None:
                    model = None
                    self.model = None
                    self._model_key = None
                    gc.collect()
                model, dev = core.load_model_auto(
                    model_name, prefer_cuda=(geraet != "cpu"),
                    on_status=lambda m: self.bridge.status.emit(m, MUTED))
                self.model = model
                self._model_key = schluessel
                self._device = dev
            diarize = None
            if diarize_on and lb_idx is not None:
                self.bridge.status.emit("Sprecher-Trennung wird vorbereitet …", MUTED)
                diarize = core.make_diarizer(
                    on_status=lambda m: self.bridge.status.emit(m, MUTED),
                    embedder=self._get_embedder(),
                    max_speakers=getattr(self, "_max_spk", core.DEFAULT_MAX_SPEAKERS))
            on_partial = None
            if partial_on:
                on_partial = lambda label, text: self.bridge.partial.emit(label, text)
            out_path = core.auto_out_path(self.out_dir)
            initial_prompt = core.fachbegriffe_laden() if fach_on else ""
            session = core.TranscriptSession(
                model, mic_idx, lb_idx, language=language, min_rms=min_rms,
                auto_gate=auto_gate,
                allowed_languages=self._allowed_langs,
                out_path=out_path, diarize=diarize, on_partial=on_partial,
                initial_prompt=initial_prompt,
                nemotron=nemotron_on,
                diagnose=getattr(self, "_diagnose_on", False),
                mitschnitt=getattr(self, "_mitschnitt_on", False),
                messmodus=getattr(self, "_messmodus_on", False),
                marke_minuten=(core.MARKE_MINUTEN
                               if getattr(self, "_marken_on", True) else 0),
                marke_pause_sek=(core.MARKE_PAUSE_SEK
                                 if getattr(self, "_marken_on", True) else 0),
                mithoer_locker=getattr(self, "_mithoer_locker", None),
                on_vorschau_messung=vorschau_messung_notieren,
                on_utterance=lambda c, l, t, ts: self.bridge.utterance.emit(c, l, t),
                on_level=self._pegel_drossel,
                on_error=self._session_meldung)
            self.session = session
            self._neuer_out_path = out_path
            self._bind_stop_completion(session, out_path)
            session.start()
            erlaubt = self._allowed_langs
            if language:
                lang_txt = {"de": "Deutsch", "en": "English"}.get(language, str(language))
            elif erlaubt:
                lang_txt = "Deutsch + Englisch"
            else:
                lang_txt = "alle Sprachen"
            gate_txt = "Schwelle: automatisch" if auto_gate else "Schwelle: manuell"
            geraet_txt = ("Prozessor" if str(self._device).lower() == "cpu"
                          else getattr(core, "GERAET_SCHNELL_NAME", "Grafikkarte"))
            info = (f"Aufnahme läuft — {geraet_txt} · {lang_txt} · {gate_txt} · "
                    f"Mikro: {session.mic_name}"
                    + (f" · System-Ton: {session.loopback_name}"
                       if session.loopback_name else " · System-Ton: aus"))
            self._neuer_out_path = out_path
            self.bridge.started.emit(True, info)
        except Exception as e:
            if session is not None and getattr(session, "start_failed", False):
                if getattr(session, "stop_completed", False):
                    self._notify_stop_completion(session, session.out_path, True)
            else:
                self.session = previous_session
                self._neuer_out_path = None
            self.bridge.started.emit(False, self._startfehler_text(e))

    def _startfehler_text(self, e):
        try:
            import traceback
            with open(fehler_logpfad(), "a", encoding="utf-8") as f:
                f.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} · Start fehlgeschlagen ===\n")
                traceback.print_exception(type(e), e, e.__traceback__, file=f)
        except Exception:
            pass
        pfad = getattr(e, "filename", None) if isinstance(e, OSError) else None
        if pfad:
            return (f"Im Speicherort kann nicht geschrieben werden:\n{pfad}\n\n"
                    "Unter „Speicherort“ („Ordner wählen …“) einen anderen Ordner wählen "
                    "und den Start wiederholen.")
        return (f"Start fehlgeschlagen: {e}\n\nEinzelheiten stehen im Fehlerprotokoll "
                "(transkript_fehler.log).")

    def _get_embedder(self):
        if self._embedder is None:
            self._embedder = core.SherpaSpeakerEmbedder(
                on_status=lambda m: self.bridge.status.emit(m, MUTED))
        return self._embedder

    def _on_started(self, ok, info):
        self._starting = False
        if (not ok and self.session is not None
                and getattr(self.session, "start_failed", False)
                and not getattr(self.session, "stop_completed", False)):
            if getattr(self.session, "stop_failed", False):
                self._on_stop_failed()
                return
            self._stopping = True
            if self._schliessen_nach_start:
                self._closing = True
                self._schliessen_nach_start = False
            if self._neuer_out_path:
                self.out_path = self._neuer_out_path
            self.start_btn.setEnabled(False)
            self.start_btn.setText("Abschluss unvollstaendig")
            self.summary_btn.setEnabled(False)
            self.polish_btn.setEnabled(False)
            self.bridge.status.emit(
                "Abschluss unvollstaendig; letzter Audiorest noch offen", LTERRA)
            return
        if self._schliessen_nach_start:
            self._schliessen_nach_start = False
            if not ok:
                lauf_notieren("START fehlgeschlagen, Fenster schliesst wie verlangt")
                self._closing = True
                self._programm_schliessen("nach fehlgeschlagenem Start (Schließen war verlangt)")
                return
            self._closing = True
            self._stopp_quelle = "Fenster schließen"
            self._on_started_ok(info)
            self.bridge.status.emit(
                "Beende — schreibe die letzten Sätze, Fenster schließt gleich …", MUTED)
            self._stop_recording()
            return
        if ok:
            self._on_started_ok(info)
        else:
            self.messmodus_check.setChecked(False)
            self.mitschnitt_check.setChecked(False)
            self.consent.setChecked(False)
            self._set_controls_enabled(True)
            self._auswertung_freigeben()
            self.start_btn.setText("▶  Aufnahme starten")
            self.start_btn.setStyleSheet("")
            self._update_start_enabled()
            self._start_level_monitors()
            self.bridge.status.emit("Start fehlgeschlagen.", LTERRA)
            QMessageBox.critical(self, "Start fehlgeschlagen", info)

    def _on_started_ok(self, info):
        if self._neuer_out_path:
            self.out_path = self._neuer_out_path
            self._neuer_out_path = None
        self._pegel_waechter.zuruecksetzen()
        if self._schliessen_nach_summary:
            lauf_notieren("SCHLIESSEN vorgemerkt verworfen (neue Aufnahme)")
            self._schliessen_nach_summary = False
        self._recording = True
        self.start_btn.setText("■  Aufnahme stoppen")
        self.start_btn.setEnabled(True)
        self.start_btn.setStyleSheet(
            f"QPushButton{{background:{TERRA}; color:white; border-radius:8px;}}")
        ausgefallen = (self._rechengeraet_wahl != "cpu"
                       and self._device == "cpu")
        if ausgefallen:
            warnung = (f"⚠ {core.GERAET_SCHNELL_NAME} nicht verfügbar, gerechnet wird auf dem Prozessor. "
                       + (core.rechengeraet_hinweis(self.model_combo.currentData(), "cpu")
                          or ""))
            self.bridge.status.emit(warnung.strip() + " — " + info, LTERRA)
            lauf_notieren("RECHENGERAET Grafikkarte gewaehlt, Prozessor aktiv")
        else:
            self.bridge.status.emit(info, LNAVY)
        lauf_notieren(f"START sprache={self.lang_combo.currentData() or '?'}")
        self.pause_btn.setText(KNOPF_PAUSE)
        self.pause_btn.setEnabled(True)
        self.pause_btn.show()
        self.summary_btn.setEnabled(False)
        self.polish_btn.setEnabled(False)
        self._einstellungen_fuer_aufnahme(True)
        self._rec_started = time.time()
        self._rec_timer.start()
        self._tick_recording()

    def _stop_recording(self):
        if self._stopping:
            return
        self._stopping = True
        lauf_notieren("STOPP " + (self._stopp_quelle or "unbekannt"))
        self._stopp_quelle = None
        self.pause_btn.setEnabled(False)
        self.pause_btn.hide()
        self.summary_btn.setEnabled(False)
        self.polish_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.start_btn.setText("… beende")
        self.bridge.status.emit("Beende — schreibe die letzten Sätze …", MUTED)
        self._stop_thread = threading.Thread(target=self._worker_stop, daemon=True)
        self._stop_thread.start()

    def _session_meldung(self, label, msg):
        if label == "Nemotron":
            self.bridge.status.emit(
                msg + " Das kann einige Minuten dauern."
                if msg == core.NEMOTRON_LAEUFT_MELDUNG else msg, MUTED)
            if msg == core.NEMOTRON_LAEUFT_MELDUNG:
                self.bridge.stop_phase.emit(KNOPF_SPRECHER_ZUORDNEN)
        elif msg == core.TON_WIEDER_DA:
            self.bridge.status.emit(f"{label}: {msg}", MUTED)
        else:
            self.bridge.status.emit(f"⚠ {label}: {core.ton_meldung_deutsch(msg)}", LTERRA)

    def _on_stop_phase(self, text):
        if self._stopping:
            self.start_btn.setText(text)

    def _bind_stop_completion(self, session, path):
        if not hasattr(session, "_gui_stop_notify_lock"):
            session._gui_stop_notify_lock = threading.Lock()
            session._gui_stop_notified = False
        session.on_stop_complete = lambda success: self._notify_stop_completion(
            session, path, success)

    def _notify_stop_completion(self, session, path, success):
        with session._gui_stop_notify_lock:
            if session._gui_stop_notified or self.session is not session:
                return
            session._gui_stop_notified = True
        if success:
            self.bridge.stopped.emit(path or "")
        else:
            session.stop_failed = True
            self.bridge.stop_failed.emit()

    def _on_stop_failed(self):
        self._stopping = False
        self._recording = False
        self._pegel_hinweis_aktualisieren()
        self._rec_timer.stop()
        self.pause_btn.hide()
        self._set_controls_enabled(True)
        self.start_btn.setText("Abschluss fehlgeschlagen")
        self.start_btn.setEnabled(False)
        self.summary_btn.setEnabled(False)
        self.polish_btn.setEnabled(False)
        code = getattr(self.session, "stop_error_code", None) if self.session else None
        self.bridge.status.emit(
            "Abschluss fehlgeschlagen; Protokollstand unvollstaendig"
            + (f" ({code})" if code else ""), LTERRA)
        if self._closing:
            self._programm_schliessen("nach fehlgeschlagenem Abschluss (Schließen war verlangt)")

    def _worker_stop(self):
        path, session = self.out_path, self.session
        if session is None:
            self.bridge.stopped.emit(path or "")
            return
        self._bind_stop_completion(session, path)
        try:
            result = session.stop()
        except Exception:
            self._notify_stop_completion(session, path, False)
            return
        if result is False:
            if getattr(session, "stop_failed", False):
                self._notify_stop_completion(session, path, False)
                return
            with session._gui_stop_notify_lock:
                if not session._gui_stop_notified:
                    self.bridge.status.emit(
                        "Abschluss unvollstaendig; letzter Audiorest noch offen", LTERRA)
            return
        self._notify_stop_completion(session, path, True)

    def _on_stopped(self, path):
        self.messmodus_check.setChecked(False)
        self.mitschnitt_check.setChecked(False)
        self.consent.setChecked(False)
        if self.session and getattr(self.session, "start_failed", False):
            self.out_path = path or None
            self._neuer_out_path = None
        self._stopping = False
        self._recording = False
        self._pegel_hinweis_aktualisieren()
        self.preview_lbl.setText("")
        self._rec_timer.stop()
        self._rec_started = None
        self.pause_btn.hide()
        self.setWindowTitle(
            f"Live-Transkription {core.APP_VERSION} — {os.path.basename(path)}" if path
            else f"Live-Transkription {core.APP_VERSION} — Mikrofon & System-Ton")
        self.start_btn.setText("▶  Aufnahme starten")
        self.start_btn.setStyleSheet("")
        self._set_controls_enabled(True)
        self._einstellungen_fuer_aufnahme(False)
        self._update_start_enabled()
        self._summary_lines = list(self.session.lines) if self.session else []
        merged = getattr(self.session, "merged_speakers", None) if self.session else None
        sortiert = getattr(self.session, "sortiert", 0) if self.session else 0
        gespart = getattr(self.session, "kurzzeilen_gespart", 0) if self.session else 0
        nemotron_result = (getattr(self.session, "nemotron_result", None)
                           if self.session else None)
        if merged or sortiert or gespart or (nemotron_result and nemotron_result.get("ok")):
            self._rebuild_transcript_view(self._summary_lines)
        if merged:
            zusammen = ", ".join(f"{a}→{b}" for a, b in sorted(merged.items()) if a != b)
            self.bridge.status.emit(
                f"Sprecher zusammengeführt ({zusammen}) — es waren doch weniger Personen.",
                LNAVY)
        if self.session and getattr(self.session, "merge_ausgelassen", False):
            self.bridge.status.emit(
                "Sprecher NICHT zusammengeführt: die Verschriftung lag beim Stoppen "
                "noch zurück. Es stehen deshalb womöglich mehr Sprecher "
                "(Gegenüber A/B/C…) im Protokoll, als Menschen da waren.", LTERRA)
        if sortiert:
            self.bridge.status.emit(
                f"Protokoll chronologisch geordnet ({sortiert} Zeilen gerückt).", LNAVY)
        have_lines = bool(self._summary_lines)
        for b in (self.save_btn, self.open_btn, self.open_file_btn):
            b.setEnabled(True)
        self._auswertung_freigeben()
        self.bridge.status.emit(
            f"Gestoppt. Protokoll: {path}" if path else "Gestoppt.", LNAVY)
        if self._closing and self._nemotron_on:
            self._programm_schliessen("nach Stopp (Schließen war verlangt)")
            return
        if self._closing:
            if self._autosummary_on and have_lines:
                self._schliessen_nach_summary = True
                self.bridge.status.emit(
                    "Zusammenfassung läuft — das Fenster schließt von selbst, "
                    "sobald sie im Protokoll steht.", MUTED)
                self._schedule_auto_summary()
                return
            self._programm_schliessen("nach Stopp (Schließen war verlangt)")
            return
        self._start_level_monitors()
        if self._autosummary_on and have_lines:
            self._schedule_auto_summary()

    def _schedule_auto_summary(self):
        if self._nemotron_on:
            self._auto_summary()
        else:
            QTimer.singleShot(1200, self._auto_summary)

    def _auto_summary(self):
        if (self._recording or self._stopping or self._starting
                or not self._summary_lines or self._summary_started_for_stop):
            return
        if not self.summary_btn.isEnabled():
            return
        self.bridge.status.emit(
            "Zusammenfassung startet automatisch — Abbrechen ist möglich.", MUTED)
        self._make_summary()
        self._schliessen_wenn_faellig()

    def _schliessen_wenn_faellig(self):
        if self._schliessen_nach_summary and not self._summary_aktiv:
            self._programm_schliessen("nach Zusammenfassung (Schließen war vorgemerkt)")

    def _programm_schliessen(self, grund):
        self._schliess_grund = grund
        try:
            self.close()
        finally:
            self._schliess_grund = None

    def _on_partial(self, label, text):
        if self._recording:
            self.preview_lbl.setText(f"…  {label}:  {text}")

    def _append_utterance(self, clock, label, text, scrollen=True):
        if self.transcript.document().isEmpty():
            self._protokoll_bekommt_platz()
        self.preview_lbl.setText("")
        sb = self.transcript.verticalScrollBar()
        text = html.escape(text)
        cur = self.transcript.textCursor()
        cur.movePosition(QTextCursor.End)
        if not self.transcript.document().isEmpty():
            cur.insertBlock()
        bf = QTextBlockFormat()
        bf.setAlignment(Qt.AlignRight if label == core.MIC_LABEL else Qt.AlignLeft)
        bf.setTopMargin(8)
        cur.setBlockFormat(bf)
        if label == core.MIC_LABEL:
            farbe = self.C["me"]
            kopf = f"{sprache.sprecher(core.MIC_LABEL)}&nbsp;·&nbsp;{clock}"
        else:
            farbe = speaker_color(label, self.C)
            kopf = f"{clock}&nbsp;·&nbsp;{html.escape(sprache.sprecher(label))}"
        frag = (f'<span style="color:{farbe};"><b>{kopf}</b></span><br>'
                f'<span style="color:{farbe};">{text}</span>')
        cur.insertHtml(frag)
        if scrollen and self._protokoll_folgt:
            sb.setValue(sb.maximum())

    def _oberflaeche_waehlen(self, _index=None):
        wert = self.oberflaeche_combo.currentData()
        try:
            sprache.speichern(wert)
        except OSError as fehler:
            self.status_lbl.setText(f"Speichern fehlgeschlagen: {fehler}")
            return
        self.status_lbl.setText("Gilt ab dem nächsten Start von Diktat und Live-Transkription.")

    def _protokoll_rollstand(self, wert):
        sb = self.transcript.verticalScrollBar()
        self._protokoll_folgt = wert >= sb.maximum() - 4

    def _protokoll_bereich_neu(self, _minimum, maximum):
        if self._protokoll_folgt:
            self.transcript.verticalScrollBar().setValue(maximum)

    def _rebuild_transcript_view(self, lines):
        self.transcript.setUpdatesEnabled(False)
        try:
            self.transcript.clear()
            for clock, label, text in lines:
                self._append_utterance(clock, label, text, scrollen=False)
        finally:
            self.transcript.setUpdatesEnabled(True)
        sb = self.transcript.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _save_as(self):
        if not self.out_path or not os.path.exists(self.out_path):
            QMessageBox.information(self, "Noch nichts da", "Es gibt noch kein Protokoll.")
            return
        base = _kopie_startpfad(self.out_path)
        target, _ = QFileDialog.getSaveFileName(
            self, "Kopie speichern unter", base,
            "Word-Dokument (*.docx);;Markdown (*.md);;Textdatei (*.txt);;Alle Dateien (*.*)")
        if not target:
            return
        try:
            self._export_nach(target)
            self._export_path = target
            self.bridge.status.emit(
                f"{'Word-Dokument' if target.lower().endswith('.docx') else 'Kopie'}"
                f" gespeichert: {target}", LNAVY)
        except Exception as e:
            QMessageBox.warning(self, "Speichern fehlgeschlagen", str(e))

    def _export_nach(self, target, quelle=None):
        quelle = quelle or self.out_path
        if target.lower().endswith(".docx"):
            core.export_docx(quelle, target)
        else:
            with open(quelle, "r", encoding="utf-8") as src:
                data = src.read()
            core._atomar_schreiben(target, data)

    def _export_nachziehen(self, ctx=None):
        ziel = ctx["export_path"] if ctx else self._export_path
        quelle = ctx["out_path"] if ctx else self.out_path
        if not (ziel and quelle and os.path.exists(quelle)):
            return None
        try:
            self._export_nach(ziel, quelle)
            self._export_update_failed = False
            return ziel
        except Exception:
            self._export_update_failed = True
            try:
                self.bridge.status.emit(
                    "Export nicht aktualisiert; vorhandene Datei bleibt erhalten.", LTERRA)
            except Exception:
                pass
            try:
                self._protokoll_hinweis(
                    "Export nicht aktualisiert (EXPORT_UPDATE_FAILED).", quelle)
            except Exception:
                pass
            return None

    def _open_folder(self):
        folder = os.path.dirname(self.out_path) if self.out_path else self.out_dir
        self._ordner_oeffnen(folder)

    def _ordner_oeffnen(self, pfad):
        try:
            geoeffnet = QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))
        except Exception:
            geoeffnet = False
        if not geoeffnet:
            QMessageBox.warning(
                self, "Ordner öffnen",
                f"Der Ordner konnte nicht geöffnet werden:\n{pfad}\n\n"
                "Bitte im Dateimanager von Hand dorthin wechseln.")

    def _protokoll_oeffnen(self):
        pfad = self.out_path
        if not pfad or not os.path.isfile(pfad):
            QMessageBox.warning(
                self, "Protokoll öffnen",
                "Die Protokolldatei wurde nicht gefunden"
                + (f":\n{pfad}" if pfad else ".")
                + "\n\nÜber „Protokoll-Ordner öffnen“ lässt sich der Ordner ansehen.")
            return
        try:
            geoeffnet = QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))
        except Exception:
            geoeffnet = False
        if not geoeffnet:
            QMessageBox.warning(
                self, "Protokoll öffnen",
                f"Die Datei konnte nicht geöffnet werden:\n{pfad}\n\n"
                "Bitte über „Protokoll-Ordner öffnen“ von Hand öffnen.")

    def _reload_models(self, ziel=None, melden=False):
        if ziel is None:
            ziel = core.model_name_from_label(self.summary_combo.currentText())
        ziel = ziel or core.DEFAULT_SUMMARY_MODEL
        self._models_anfrage += 1
        self._models_melden = melden
        threading.Thread(target=self._worker_models,
                         args=(self._models_anfrage, ziel), daemon=True).start()

    def _worker_models(self, nummer, ziel):
        try:
            backends = core.llm_backends_erkennen()
            modelle = core.backends_modelle(backends)
        except Exception:
            backends, modelle = None, []
        self._llm_backends_neu = (nummer, backends)
        try:
            self.bridge.models_ready.emit(nummer, ziel, modelle)
        except RuntimeError:
            pass

    def _on_models_ready(self, nummer, ziel, modelle):
        if nummer == self._models_anfrage:
            neu = getattr(self, "_llm_backends_neu", None)
            if neu and neu[0] == nummer:
                self._llm_backends = neu[1]
            self._modelle_anzeigen(modelle, ziel)
            self._llm_status_anzeigen()

    def _llm_status_anzeigen(self):
        lbl = getattr(self, "llm_status_lbl", None)
        if lbl is None:
            return
        backends = getattr(self, "_llm_backends", None)
        if backends is None:
            lbl.setStyleSheet(f"color: {MUTED};")
            lbl.setToolTip("KI-Quellen noch nicht geprüft.")
            return
        bereit = any(b.get("verfuegbar") for b in backends)
        lbl.setStyleSheet(f"color: {LLM_BEREIT if bereit else LTERRA};")
        budget = core.summary_model_budget()
        lbl.setToolTip("KI-Quellen für Zusammenfassung und Lesefassung:\n"
                       + core.llm_status_lang(backends)
                       + "\n\n" + sprache.tr(f"Speicherbudget für Modelle: {budget / 1024 ** 3:.0f} GB"))
        if getattr(self, "_models_melden", False):
            self._models_melden = False
            self.bridge.status.emit("KI-Quellen: " + core.llm_status_kurz(backends),
                                    MUTED if bereit else LTERRA)

    def _llm_testen(self):
        if self._recording or self._starting or self._file_busy:
            self.bridge.status.emit("Modelltest erst nach Aufnahme oder Datei-Transkription.",
                                    LTERRA)
            return
        model, grund = self._summary_modell_waehlen()
        if not model:
            QMessageBox.information(
                self, "KI-Modell testen",
                (grund or "Kein Modell verfügbar.") + "\n\n"
                + core.llm_status_lang(getattr(self, "_llm_backends", None)))
            return
        self.test_llm_btn.setEnabled(False)
        self.bridge.status.emit(f"Teste {model} …", MUTED)

        def lauf():
            ok, _dauer, meldung = core.llm_testen(model)
            try:
                self.bridge.llm_test_ready.emit(ok, meldung)
            except RuntimeError:
                pass

        threading.Thread(target=lauf, daemon=True).start()

    def _on_llm_test_ready(self, ok, meldung):
        self.test_llm_btn.setEnabled(not (self._recording or self._starting))
        self.bridge.status.emit(("✓ " if ok else "✗ ") + meldung.splitlines()[0][:160],
                                LNAVY if ok else LTERRA)
        QMessageBox.information(
            self, "KI-Modell testen",
            meldung + "\n\nErkannte KI-Quellen:\n"
            + core.llm_status_lang(getattr(self, "_llm_backends", None)))

    def _modelle_anzeigen(self, modelle, ziel):
        self._models_seen = modelle
        self.summary_combo.blockSignals(True)
        self.summary_combo.clear()
        self.summary_combo.addItem(core.AUTO_MODEL_LABEL)
        budget = core.summary_model_budget()
        for name, size in self._models_seen:
            self.summary_combo.addItem(core.format_model_label(name, size, budget))
        if not self._models_seen:
            self.summary_combo.addItem(core.DEFAULT_SUMMARY_MODEL)
        idx = next((i for i in range(self.summary_combo.count())
                    if core.model_name_from_label(
                        self.summary_combo.itemText(i)) == ziel), -1)
        if idx >= 0:
            self.summary_combo.setCurrentIndex(idx)
        elif self._models_seen:
            self.summary_combo.setCurrentIndex(0)
        else:
            self.summary_combo.setCurrentText(ziel)
        self.summary_combo.blockSignals(False)

    def _summary_modell_waehlen(self):
        gewaehlt = self.summary_combo.currentText().strip()
        if gewaehlt != core.AUTO_MODEL_LABEL:
            model = core.model_name_from_label(gewaehlt) or core.DEFAULT_SUMMARY_MODEL
            namen = {n for n, _ in (self._models_seen or [])}
            if not namen or model in namen:
                return model, None
        model, grund = core.pick_model(self._models_seen,
                                       budget=core.summary_model_budget(),
                                       backends=getattr(self, "_llm_backends", None))
        if model and gewaehlt != core.AUTO_MODEL_LABEL:
            grund = f"„{gewaehlt}“ ist nicht installiert — stattdessen {grund}"
        return model, grund

    def _free_whisper(self, meldung=None):
        if (self._recording or self._file_busy or self._starting
                or self.model is None):
            return False
        self.model = None
        self._model_key = None
        gc.collect()
        if meldung:
            self.bridge.status.emit(meldung, MUTED)
        return True

    def _reload_instructions(self, auswahl=None):
        self._instructions = core.list_instructions()
        self.instr_combo.blockSignals(True)
        self.instr_combo.clear()
        self.instr_combo.addItem("— keine —")
        for name, _ in self._instructions:
            self.instr_combo.addItem(name)
        if auswahl:
            i = self.instr_combo.findText(auswahl)
            if i >= 0:
                self.instr_combo.setCurrentIndex(i)
        self.instr_combo.blockSignals(False)
        self.instr_del_btn.setEnabled(bool(self._instructions))

    def _on_instruction_chosen(self, index):
        if index <= 0:
            return
        name = self.instr_combo.itemText(index)
        text = dict(self._instructions).get(name, "")
        vorhanden = self.extra_edit.toPlainText().strip()
        if vorhanden and vorhanden != text:
            if QMessageBox.question(
                    self, "Anweisung ersetzen?",
                    f"Im Feld steht bereits ein Text. Durch „{name}“ ersetzen?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes) != QMessageBox.Yes:
                return
        self.extra_edit.setPlainText(text)

    def _save_instruction(self):
        text = self.extra_edit.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Nichts zu merken",
                                    "Schreib erst eine Anweisung in das Feld darüber.")
            return
        vorschlag = self.instr_combo.currentText() if self.instr_combo.currentIndex() > 0 \
            else " ".join(text.split()[:4])
        name, ok = QInputDialog.getText(self, "Anweisung merken",
                                        "Unter welchem Namen?", text=vorschlag)
        if not ok:
            return
        try:
            gespeichert = core.save_instruction(name, text)
        except ValueError as e:
            QMessageBox.warning(self, "Geht nicht", str(e))
            return
        self._reload_instructions(gespeichert)
        self.bridge.status.emit(f"Anweisung „{gespeichert}“ gemerkt.", LNAVY)

    def _delete_instruction(self):
        if self.instr_combo.currentIndex() <= 0:
            QMessageBox.information(self, "Nichts gewählt",
                                    "Wähle links die Anweisung, die weg soll.")
            return
        name = self.instr_combo.currentText()
        if QMessageBox.question(
                self, "Anweisung löschen?", f"„{name}“ dauerhaft entfernen?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        core.delete_instruction(name)
        self._reload_instructions()
        self.bridge.status.emit(f"Anweisung „{name}“ gelöscht.", MUTED)

    def _open_profiles_dir(self):
        d = core.ensure_default_profiles()
        self._ordner_oeffnen(d)

    def _current_profile(self):
        name = self.profile_combo.currentText()
        try:
            self._profiles = core.list_profiles()
        except Exception:
            pass
        for p in self._profiles:
            if p.name == name:
                return p
        return self._profiles[0] if self._profiles else None

    def _make_summary(self):
        if self._stopping or self._summary_aktiv or self._starting or self._recording:
            return
        if not self._summary_lines:
            QMessageBox.information(self, "Nichts zu tun", "Es liegt kein Protokoll vor.")
            return
        model, auto_grund = self._summary_modell_waehlen()
        if not model:
            QMessageBox.warning(self, "Kein passendes Modell", auto_grund)
            return
        groesse = next((s for n, s in self._models_seen if n == model), None)
        if auto_grund is None and not core.model_fits(groesse, core.summary_model_budget()):
            gb = (groesse or 0) / 1024 ** 3
            speicher = "den Arbeitsspeicher" if sys.platform == "darwin" else "den Grafikspeicher"
            antwort = QMessageBox.question(
                self, "Modell passt nicht in die Grafikkarte" if sys.platform != "darwin"
                else "Modell zu groß für den Arbeitsspeicher",
                f"„{model}“ braucht rund {gb:.1f} GB und passt damit nicht "
                f"vollständig in {speicher}.\n\n"
                f"Es rechnet dann teilweise auf dem Prozessor und ist um ein "
                f"Vielfaches langsamer.\n\nTrotzdem starten?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if antwort != QMessageBox.Yes:
                return
        self._free_whisper("Grafikspeicher für die Zusammenfassung freigemacht.")

        profile = self._current_profile()
        extra = self.extra_edit.toPlainText().strip()
        self.settings.setValue("summary_extra", extra)
        self._summary_retry_done = False
        self._summary_ctx = {"art": "summary", "model": model, "profile": profile,
                             "extra": extra, "versuche": [model],
                             "out_path": self.out_path,
                             "export_path": self._export_path,
                             "lines": list(self._summary_lines)}
        self._summary_started_for_stop = True
        self._lauf_beginnt("summary")
        self.settings.setValue("summary_profile", self.profile_combo.currentText())
        if auto_grund:
            self.bridge.status.emit("Automatisch gewählt: " + auto_grund, MUTED)
        self.bridge.status.emit(
            f"Erzeuge Zusammenfassung über {model} "
            f"({profile.name if profile else 'Standard'}"
            f"{' + eigene Anweisung' if extra else ''}) …", MUTED)
        threading.Thread(target=self._worker_summary,
                         args=(core.verdichte_zeilen(self._summary_ctx["lines"]),
                               model, profile, extra),
                         daemon=True).start()

    def _starte_summary_zweitversuch(self, validation):
        if not self._summary_ctx:
            return False
        ctx = self._summary_ctx
        if (self._summary_cancel
                or not ctx.get("lines", self._summary_lines)):
            return False
        codes = list(validation.get("issues") or ())
        ctx["fehlercodes"] = list(dict.fromkeys(ctx.get("fehlercodes", []) + codes))
        attempts = ctx.setdefault("versuche", [ctx["model"]])
        ctx.setdefault("verworfen", []).append((attempts[-1], codes))
        lauf_notieren(f"ZUSAMMENFASSUNG verworfen Versuch {len(attempts)} "
                      f"Modell {attempts[-1]} Codes {','.join(codes) or '-'}")
        verlauf = (attempts + [attempts[-1]] if SUMMARY_DENKBUDGET in codes
                   else attempts)
        modell, begruendung = core.pick_retry_model(
            attempts[-1], self._models_seen, attempts=verlauf)
        if verlauf is not attempts:
            begruendung = begruendung.replace(f"Versuch {len(verlauf) + 1}",
                                              f"Versuch {len(attempts) + 1}")
        if not modell:
            self.bridge.status.emit(
                begruendung + f"; {len(attempts)} Versuche; Modell {attempts[-1]}; "
                + ", ".join(ctx["fehlercodes"]), LTERRA)
            return False
        attempts.append(modell)
        extra = core.retry_instruction(codes, ctx.get("extra"))
        self._lauf_beginnt("summary")
        self.bridge.status.emit(begruendung + " …", MUTED)
        threading.Thread(target=self._worker_summary,
                         args=(core.verdichte_zeilen(
                                   ctx.get("lines", self._summary_lines)),
                               modell, ctx.get("profile"), extra),
                         daemon=True).start()
        return True

    def _lauf_beginnt(self, art):
        self._summary_aktiv = True
        self._busy_art = art
        if art == "polish":
            self._polish_cancel = False
        else:
            self._summary_cancel = False
        self.summary_btn.setEnabled(False)
        self.polish_btn.setEnabled(False)
        self.new_btn.setEnabled(False)
        self.cancel_summary_btn.setEnabled(True)
        self.cancel_summary_btn.show()

    def _lauf_beendet(self):
        self._summary_aktiv = False
        self._busy_art = None
        self.cancel_summary_btn.hide()
        self._auswertung_freigeben()
        self.new_btn.setEnabled(
            not (self._recording or self._file_busy or self._stopping))

    def _auswertung_freigeben(self):
        frei = bool(self._summary_lines) and not self._summary_aktiv
        self.summary_btn.setEnabled(frei)
        self.polish_btn.setEnabled(frei)

    def _lauf_ziele(self):
        ctx = self._summary_ctx or {}
        return (ctx.get("out_path", self.out_path),
                ctx.get("export_path", self._export_path),
                ctx.get("lines", self._summary_lines))

    def _abbruch_anfordern(self):
        if self._busy_art == "polish":
            self._polish_cancel = True
        else:
            self._summary_cancel = True

    def _cancel_summary(self):
        self._abbruch_anfordern()
        self.cancel_summary_btn.setEnabled(False)
        if self._busy_art == "polish":
            lauf_notieren("LESEFASSUNG abgebrochen (Knopf)")
        else:
            lauf_notieren("ZUSAMMENFASSUNG abgebrochen (Knopf)")
            self._protokoll_hinweis("Zusammenfassung über „Abbrechen“ beendet.",
                                    self._lauf_ziele()[0])
        self.bridge.status.emit(
            "Abbruch angefordert — der laufende Abschnitt wird noch zu Ende geführt.",
            MUTED)

    def _worker_summary(self, lines, model, profile=None, extra=None):
        self._letztes_summary_modell = model
        try:
            text = core.summarize(
                lines, model=model, profile=profile, extra_instruction=extra,
                on_progress=lambda msg: self.bridge.status.emit(msg, MUTED),
                should_cancel=lambda: self._summary_cancel)
            self.bridge.summary_ready.emit(True, text)
        except core.SummaryAborted:
            self._summary_cancel = True
            self.bridge.summary_ready.emit(False, "")
        except core.DenkBudgetErschoepft:
            self.bridge.summary_ready.emit(False, SUMMARY_DENKBUDGET)
        except core.SummaryError as e:
            self.bridge.summary_ready.emit(
                False, OLLAMA_NICHT_ERREICHBAR if "nicht erreichbar" in str(e)
                else "SUMMARY_REQUEST_FAILED")
        except Exception:
            self.bridge.summary_ready.emit(False, "SUMMARY_REQUEST_FAILED")

    def _on_summary_ready(self, ok, text):
        self._summary_aktiv = False
        try:
            self._summary_ergebnis(ok, text)
        finally:
            self._schliessen_wenn_faellig()

    def _protokoll_hinweis(self, satz, pfad):
        if not pfad:
            return
        try:
            with open(pfad, "a", encoding="utf-8") as f:
                f.write(f"\n\n---\n\n_Hinweis: {satz}_\n")
        except Exception:
            pass

    def _summary_ergebnis(self, ok, text):
        out_path, _export, zeilen = self._lauf_ziele()
        self._lauf_beendet()
        if self._summary_cancel:
            self._summary_cancel = False
            self.bridge.status.emit("Zusammenfassung abgebrochen.", MUTED)
            return
        if not ok or not (text or "").strip():
            code = "SUMMARY_EMPTY_RESPONSE" if ok else (
                text if text in (OLLAMA_NICHT_ERREICHBAR, SUMMARY_DENKBUDGET)
                else "SUMMARY_REQUEST_FAILED")
            validation = {"issues": [code]}
            if self._starte_summary_zweitversuch(validation):
                return
            attempts = (self._summary_ctx or {}).get("versuche") or [
                self._letztes_summary_modell or "unbekannt"]
            codes = (self._summary_ctx or {}).get("fehlercodes") or [code]
            if OLLAMA_NICHT_ERREICHBAR in codes and core.ist_openai_modell(attempts[-1]):
                grund = (f"Zusammenfassung fehlgeschlagen: {attempts[-1].split(' · ')[0]} "
                         "antwortet nicht — dort den lokalen Server starten und das Modell "
                         "laden, dann „Zusammenfassung erstellen“ klicken.")
            elif OLLAMA_NICHT_ERREICHBAR in codes:
                grund = ("Zusammenfassung fehlgeschlagen: Ollama läuft nicht — "
                         "Ollama starten, dann „Zusammenfassung erstellen“ klicken.")
            elif code == SUMMARY_DENKBUDGET:
                abhilfe = ("Den Denkmodus am Server ausschalten (llama-server: "
                           "--reasoning-budget 0, LM Studio: Thinking/Reasoning aus) oder "
                           "ein anderes Modell wählen."
                           if core.ist_openai_modell(attempts[-1]) else
                           "Ollama konnte den Denkmodus dieses Modells nicht abschalten — "
                           "ein anderes Modell wählen.")
                grund = (f"Zusammenfassung fehlgeschlagen: Modell {attempts[-1]} hat das "
                         "Antwortbudget für internes Nachdenken (Thinking) verbraucht und "
                         f"keinen Text geschrieben. {abhilfe} {len(attempts)} Versuche; "
                         "Codes: " + ", ".join(codes))
            else:
                grund = (f"Zusammenfassung fehlgeschlagen. {len(attempts)} Versuche; "
                         f"Modell {attempts[-1]}; Codes: " + ", ".join(codes))
            self.bridge.status.emit(grund, LTERRA)
            self._protokoll_hinweis(grund, out_path)
            if self._schliessen_nach_summary:
                return
            QMessageBox.warning(self, "Zusammenfassung fehlgeschlagen", grund)
            return

        protokoll = "\n".join(str(t) for _, _, t in zeilen)
        summary_validation = core.validate_summary_before_acceptance(protokoll, text)
        if not summary_validation.get("accepted"):
            grund = core.summary_rejection_reason(summary_validation)
            self.bridge.status.emit(grund, LTERRA)
            if self._starte_summary_zweitversuch(summary_validation):
                return
            if out_path:
                try:
                    with open(out_path, "a", encoding="utf-8") as f:
                        versuche = ((self._summary_ctx or {}).get("versuche")
                                    or [self._letztes_summary_modell])
                        f.write("\n\n---\n\n_Hinweis: Eine Zusammenfassung wurde "
                                "erstellt, aber nicht übernommen. Grund: "
                                + ", ".join(summary_validation.get("issues") or [])
                                + ". Versuche: "
                                + ", ".join(m for m in versuche if m)
                                + "._\n")
                except Exception:
                    pass
            versuche = [m for m in ((self._summary_ctx or {}).get("versuche") or [])
                        if m]
            gelaufen = (f"\n\n{len(versuche)} Versuche gelaufen: " + ", ".join(versuche) + "."
                        if len(versuche) > 1 else "")
            if self._schliessen_nach_summary:
                return
            QMessageBox.warning(
                self, "Zusammenfassung nicht übernommen",
                f"{grund}\n\nDie Zusammenfassung enthielt eine Aussage, die das "
                "Protokoll nicht deckt (etwa eine Genehmigung, eine Pflicht oder "
                "einen Ausschluss, von dem im Gespräch nicht die Rede war)."
                + gelaufen +
                "\n\nDas Protokoll selbst ist davon unberührt und vollständig "
                "gespeichert.")
            return
        unbelegt = core.check_summary_support(text, protokoll)
        if unbelegt:
            text = text.rstrip() + "\n\n⚠ NICHT IM PROTOKOLL BELEGT: " \
                + ", ".join(unbelegt) + " — bitte gegen das Originalprotokoll prüfen."
            self.bridge.status.emit(
                "Zusammenfassung erstellt — ACHTUNG: " + ", ".join(unbelegt)
                + " steht nicht im Protokoll.", LTERRA)
        zahlen = core.check_summary_numbers(text, protokoll)
        if zahlen:
            text = text.rstrip() + "\n\n⚠ ZAHLEN OHNE BELEG IM PROTOKOLL: " \
                + ", ".join(zahlen) + " — bitte gegen das Originalprotokoll prüfen."
            self.bridge.status.emit(
                "Zusammenfassung erstellt — ACHTUNG: Zahlen ohne Beleg ("
                + ", ".join(zahlen) + ").", LTERRA)
        jahre = core.check_summary_years(text, protokoll)
        if jahre:
            text = text.rstrip() + "\n\n⚠ JAHRESANGABEN OHNE BELEG IM PROTOKOLL: " \
                + ", ".join(jahre) + " — bitte gegen das Originalprotokoll prüfen."
            self.bridge.status.emit(
                "Zusammenfassung erstellt — ACHTUNG: Jahresangaben ohne Beleg ("
                + ", ".join(jahre) + ").", LTERRA)
        daten = core.check_summary_dates(text)
        if daten:
            text = text.rstrip() + "\n\n⚠ DATUM GIBT ES NICHT: " \
                + ", ".join(daten) + " — bitte gegen das Originalprotokoll prüfen."
            self.bridge.status.emit(
                "Zusammenfassung erstellt — ACHTUNG: unmögliches Datum ("
                + ", ".join(daten) + ").", LTERRA)
        mac_ki_status = None
        if self._letztes_summary_modell == core.APPLE_KI_MODELL:
            verlauf = core.check_verlauf_support(text, protokoll)
            if verlauf:
                text = text.rstrip() + "\n\n⚠ VERLAUF OHNE BELEG IM PROTOKOLL: " \
                    + "; ".join(verlauf) + " — bitte gegen das Originalprotokoll prüfen."
            text = core.APPLE_KI_PRUEFHINWEIS + "\n\n" + text.lstrip()
            mac_ki_status = ("Zusammenfassung der Mac-KI erstellt — bitte prüfen"
                             + (f" ({len(verlauf)} Verlaufseinträge ohne Beleg)."
                                if verlauf else "."))
            self.bridge.status.emit(mac_ki_status, LTERRA)
        verworfen_text = verworfene_versuche_text(
            (self._summary_ctx or {}).get("verworfen"))
        if verworfen_text:
            text = text.rstrip() + "\n\n" + verworfen_text
            lauf_notieren(f"ZUSAMMENFASSUNG uebernommen Modell "
                          f"{self._letztes_summary_modell or 'unbekannt'} nach "
                          f"{len((self._summary_ctx or {}).get('verworfen') or [])} "
                          "verworfenen Versuchen")

        modell_anz = self._letztes_summary_modell or ""
        marke_anz = f" — {html.escape(modell_anz)}" if modell_anz else ""
        self.transcript.moveCursor(QTextCursor.End)
        self.transcript.insertHtml(
            f'<hr><p style="margin:6px 2px;"><b>{sprache.tr(f"Zusammenfassung (lokales LLM{marke_anz})")}</b></p>'
            f'<p style="margin:4px 2px; white-space:pre-wrap;">{html.escape(text)}</p>')
        self.transcript.moveCursor(QTextCursor.End)
        if out_path:
            try:
                modell = self._letztes_summary_modell or ""
                marke = f" — {modell}" if modell else ""
                core._atomar_anhaengen(out_path,
                    sprache.tr(f"\n\n---\n\n## Zusammenfassung (lokales LLM{marke})\n\n") + text + "\n")
            except (OSError, ValueError):
                self.bridge.status.emit(
                    "Zusammenfassung erstellt, aber nicht gespeichert. Der Text steht in der Sitzung; "
                    "die Protokolldatei und der Export wurden nicht ergänzt.", LTERRA)
                return
        nachgezogen = self._export_nachziehen(
            {"out_path": out_path, "export_path": _export})
        if nachgezogen:
            self.bridge.status.emit(
                "Zusammenfassung erstellt — auch in "
                f"{os.path.basename(nachgezogen)} nachgetragen.", LNAVY)
        else:
            self.bridge.status.emit(
                "Zusammenfassung erstellt und angehängt an: "
                + (out_path or "—"), LNAVY)
        if mac_ki_status:
            self.bridge.status.emit(mac_ki_status, LTERRA)

    def _make_polish(self):
        if self._stopping or self._summary_aktiv or self._starting or self._recording:
            return
        if not self._summary_lines:
            QMessageBox.information(self, "Nichts zu tun", "Es liegt kein Protokoll vor.")
            return
        model, grund = self._summary_modell_waehlen()
        if not model:
            QMessageBox.warning(self, "Kein passendes Modell", grund)
            return
        self._free_whisper("Grafikspeicher für die Lesefassung freigemacht.")
        self._summary_ctx = {"art": "polish", "out_path": self.out_path,
                             "export_path": self._export_path,
                             "lines": list(self._summary_lines)}
        self._lauf_beginnt("polish")
        self.bridge.status.emit(f"Erzeuge Lesefassung über {model} …", MUTED)
        threading.Thread(target=self._worker_polish,
                         args=(core.verdichte_zeilen(self._summary_ctx["lines"]),
                               model),
                         daemon=True).start()

    def _worker_polish(self, lines, model):
        try:
            text = core.polish_transcript(
                lines, model=model,
                on_progress=lambda msg: self.bridge.status.emit(msg, MUTED),
                should_cancel=lambda: self._polish_cancel)
            self.bridge.polish_ready.emit(True, text)
        except core.SummaryAborted:
            self.bridge.polish_ready.emit(False, "")
        except Exception as e:
            self.bridge.polish_ready.emit(False, str(e))

    def _on_polish_ready(self, ok, text):
        try:
            self._polish_ergebnis(ok, text)
        finally:
            self._schliessen_wenn_faellig()

    def _polish_ergebnis(self, ok, text):
        out_path = self._lauf_ziele()[0]
        self._lauf_beendet()
        if self._polish_cancel:
            self._polish_cancel = False
            self.bridge.status.emit("Lesefassung abgebrochen.", MUTED)
            return
        if not ok or not (text or "").strip():
            grund = text.strip() if (text or "").strip() else \
                "Das Modell hat nichts zurückgegeben."
            self.bridge.status.emit("Lesefassung fehlgeschlagen.", LTERRA)
            QMessageBox.warning(
                self, "Lesefassung fehlgeschlagen",
                grund if not core.ist_ollama_modell(self._summary_modell_waehlen()[0])
                else f"{grund}\n\nLäuft Ollama unter {core.DEFAULT_OLLAMA_URL}?")
            return
        ziel = None
        if out_path:
            base, _ = os.path.splitext(out_path)
            ziel = base + "_lesefassung.md"
            try:
                core._atomar_schreiben(ziel,
                    "# Lesefassung (redigiert, lokales LLM)\n\n"
                    "_Geglättete Fassung zum Lesen — das Original-Protokoll "
                    "bleibt die maßgebliche Quelle._\n\n---\n\n" + text + "\n")
            except Exception:
                ziel = None
        self.transcript.moveCursor(QTextCursor.End)
        self.transcript.insertHtml(
            '<hr><p style="margin:6px 2px;"><b>Lesefassung (redigiert)</b>'
            + (f' — gespeichert: {html.escape(os.path.basename(ziel))}' if ziel else '')
            + f'</p><p style="margin:4px 2px; white-space:pre-wrap;">{html.escape(text)}</p>')
        self.transcript.moveCursor(QTextCursor.End)
        self.bridge.status.emit(
            "Lesefassung erstellt"
            + (f" und als {os.path.basename(ziel)} gespeichert." if ziel else
               ", aber nicht gespeichert. Der Text steht in der Sitzung."),
            LNAVY if ziel else LTERRA)

    def _transcribe_file_dialog(self):
        if self._recording or self._file_busy:
            QMessageBox.information(self, "Bitte warten",
                                    "Erst die laufende Verarbeitung beenden.")
            return
        pfade, _ = QFileDialog.getOpenFileNames(
            self, "Audio-/Videodateien transkribieren (Mehrfachauswahl möglich)",
            self.out_dir,
            "Audio/Video (*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.mp4 *.mkv *.mov *.webm);;"
            "Alle Dateien (*.*)")
        if not pfade:
            return
        if not self._modell_download_bestaetigt(self.model_combo.currentData()):
            return
        pfade = sorted(pfade)
        path = pfade[0]
        self._datei_warteschlange = list(pfade[1:])
        self._datei_gesamt = len(pfade)
        self._datei_nummer = 1
        self._datei_fertig = []
        self._datei_uebersprungen = []
        self._summary_lines = []
        self.transcript.clear()
        self.summary_btn.setEnabled(False)
        self.polish_btn.setEnabled(False)
        self._max_spk = int(self.spk_combo.currentData() or 0) or core.DEFAULT_MAX_SPEAKERS
        self._rechengeraet_wahl = (self.geraet_combo.currentData()
                                   or core.DEFAULT_RECHENGERAET)
        self._datei_optionen = (self.model_combo.currentData(),
                                self.lang_combo.currentData(),
                                self.fach_check.isChecked(),
                                core.diarisierung_noetig(
                                    self.diar_check.isChecked(), self._max_spk))
        self._file_busy = True
        self._set_controls_enabled(False)
        self.start_btn.setEnabled(False)
        self._stop_level_monitors()
        if self._datei_gesamt > 1:
            self.bridge.status.emit(
                f"{self._datei_gesamt} Dateien — Datei 1 von {self._datei_gesamt}: "
                f"{os.path.basename(path)} …", MUTED)
        else:
            self.bridge.status.emit(
                "Datei wird transkribiert — Modell wird geladen …", MUTED)
        self._starte_datei(path)

    def _starte_datei(self, path):
        self._datei_aktuell = path
        base = os.path.splitext(os.path.basename(path))[0]
        target = os.path.join(self.out_dir, f"Transkript_Datei_{base}.md")
        if os.path.exists(target):
            threading.Thread(target=self._worker_vorpruefung,
                             args=(path, target), daemon=True).start()
            return
        self._starte_datei_worker(path, None)

    def _worker_vorpruefung(self, path, target):
        try:
            incoming_sha = core.source_content_sha256(path)
            existing_sha = core.read_source_content_sha256(target)
            entscheidung = core.plan_import_conflict(existing_sha, incoming_sha, None)
        except Exception:
            entscheidung = "FEHLER"
        self.bridge.datei_vorpruefung.emit(path, entscheidung)

    def _on_datei_vorpruefung(self, path, entscheidung):
        if path != self._datei_aktuell:
            return
        user_choice = None
        if entscheidung == "ASK":
            answer = QMessageBox.question(
                self, "Importdatei bereits vorhanden",
                "Für dieses Ziel existiert bereits ein anderes oder älteres "
                "Protokoll. Soll es ausdrücklich ersetzt werden?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            user_choice = "REPLACE" if answer == QMessageBox.Yes else "SKIP"
        self._starte_datei_worker(path, user_choice)

    def _starte_datei_worker(self, path, user_choice):
        model_name, language, fach_on, diarize_on = self._datei_optionen
        threading.Thread(target=self._worker_file,
                         args=(path, model_name, language, fach_on, diarize_on,
                               user_choice),
                         daemon=True).start()

    def _worker_file(self, path, model_name, language, fach_on, diarize_on,
                     user_choice=None):
        try:
            base = os.path.splitext(os.path.basename(path))[0]
            out = os.path.join(self.out_dir, f"Transkript_Datei_{base}.md")
            target_exists = os.path.exists(out)
            incoming_sha = core.source_content_sha256(path)
            existing_sha = (core.read_source_content_sha256(out)
                            if target_exists else "")
            resolver_choice = user_choice if target_exists else "CREATE"
            import_decision = core.plan_import_conflict(
                existing_sha, incoming_sha, resolver_choice)
            if import_decision == "SKIP":
                self.bridge.file_skipped.emit(out)
                return
            if import_decision == "ASK":
                self.bridge.file_done.emit(
                    False, "Importkonflikt benötigt eine ausdrückliche Entscheidung.")
                return
            geraet = self._rechengeraet_wahl
            schluessel = (model_name, geraet)
            if self.model is None or self._model_key != schluessel:
                if self.model is not None:
                    self.model = None
                    self._model_key = None
                    gc.collect()
                model, dev = core.load_model_auto(
                    model_name, prefer_cuda=(geraet != "cpu"),
                    on_status=lambda m: self.bridge.status.emit(m, MUTED))
                self.model = model
                self._model_key = schluessel
                self._device = dev
            diarize = None
            if diarize_on:
                self.bridge.status.emit("Sprecher-Trennung wird vorbereitet …", MUTED)
                diarize = core.make_diarizer(
                    on_status=lambda m: self.bridge.status.emit(m, MUTED),
                    embedder=self._get_embedder(),
                    max_speakers=getattr(self, "_max_spk", core.DEFAULT_MAX_SPEAKERS))
            if self._datei_gesamt > 1:
                self.bridge.file_segment.emit(
                    "", f"── {os.path.basename(path)} "
                        f"({self._datei_nummer}/"
                        f"{self._datei_gesamt}) ──")
            self.bridge.status.emit(
                f"Transkribiere {os.path.basename(path)} …"
                + (f"  (Datei {self._datei_nummer} von "
                   f"{self._datei_gesamt})" if self._datei_gesamt > 1
                   else ""), MUTED)
            lines = core.transcribe_file_atomic(
                self.model, path, source_sha256=incoming_sha, language=core.sprach_modus(language)[0],
                out_path=out, diarize=diarize,
                initial_prompt=(core.fachbegriffe_laden() if fach_on else ""),
                on_segment=lambda c, t: self.bridge.file_segment.emit(c, t))
            neue = [(c, base, t) for c, t in lines]
            if self._datei_gesamt > 1 and self._summary_lines:
                self._summary_lines = list(self._summary_lines) + neue
            else:
                self._summary_lines = neue
            self.out_path = out
            self.bridge.file_done.emit(True, out)
        except Exception as e:
            self.bridge.file_done.emit(False, str(e))

    def _append_file_segment(self, clock, text):
        if self.transcript.document().isEmpty():
            self._protokoll_bekommt_platz()
        text = html.escape(text)
        cur = self.transcript.textCursor()
        cur.movePosition(QTextCursor.End)
        if not self.transcript.document().isEmpty():
            cur.insertBlock()
        bf = QTextBlockFormat()
        bf.setAlignment(Qt.AlignLeft)
        bf.setTopMargin(6)
        cur.setBlockFormat(bf)
        cur.insertHtml(f'<span style="color:{self.C["muted"]};">{clock}</span>&nbsp;&nbsp;'
                       f'<span style="color:{self.C["other"]};">{text}</span>')
        sb = self.transcript.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_file_skipped(self, pfad):
        self._on_file_done(True, pfad, uebersprungen=True)

    def _on_file_done(self, ok, info, uebersprungen=False):
        offen = self._datei_warteschlange
        if ok and uebersprungen:
            self._datei_uebersprungen.append(info)
            self.bridge.status.emit(
                f"Übersprungen ({os.path.basename(self._datei_aktuell or '?')}): "
                "dieselbe Aufnahme ist schon transkribiert, nichts geändert.", MUTED)
        elif ok:
            self._datei_fertig.append(info)
        else:
            self.bridge.status.emit(
                f"Übersprungen ({os.path.basename(self._datei_aktuell or '?')}): "
                f"{info}", LTERRA)

        if offen:
            self._datei_nummer = self._datei_nummer + 1
            naechste = offen.pop(0)
            self.bridge.status.emit(
                f"Datei {self._datei_nummer} von {self._datei_gesamt}: "
                f"{os.path.basename(naechste)} …", MUTED)
            self._starte_datei(naechste)
            return

        self._file_busy = False
        self._set_controls_enabled(True)
        self._update_start_enabled()
        self._start_level_monitors()
        fertig = self._datei_fertig
        if fertig:
            for b in (self.save_btn, self.open_btn, self.open_file_btn):
                b.setEnabled(True)
            self._auswertung_freigeben()
            if len(fertig) == 1:
                self.bridge.status.emit(
                    f"Datei transkribiert. Protokoll: {fertig[0]}", LNAVY)
            else:
                self.bridge.status.emit(
                    f"{len(fertig)} von {self._datei_gesamt} "
                    f"Dateien transkribiert — Protokolle in "
                    f"{os.path.dirname(fertig[0])}", LNAVY)
        elif self._datei_uebersprungen and ok:
            self.bridge.status.emit(
                f"{len(self._datei_uebersprungen)} Datei(en) übersprungen — "
                "schon transkribiert, nichts geändert.", MUTED)
        else:
            self.bridge.status.emit("Datei-Transkription fehlgeschlagen.", LTERRA)
            QMessageBox.warning(self, "Fehlgeschlagen", info)

    def _on_status(self, text, color):
        self.status_lbl.setText(text)
        self.status_lbl.setStyleSheet(f"color:{self._farbe(color)};")

    _FARB_ROLLEN = {MUTED: "muted", LNAVY: "info", LTERRA: "warn",
                    NAVY: "other", TERRA: "me"}

    def _farbe(self, wert):
        rolle = self._FARB_ROLLEN.get(wert)
        return self.C[rolle] if rolle else wert

    def _aufnahme_beenden_bestaetigen(self):
        app = QApplication.instance()
        if app is not None and app.isSavingSession():
            return True
        r = QMessageBox.question(
            self, "Aufnahme läuft",
            "Die Aufnahme läuft noch.\n\nAufnahme beenden und das Fenster schließen?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def _schliess_zustand(self):
        teile = [name for name, an in (
            ("Start", self._starting), ("Aufnahme", self._recording),
            ("Stopp", self._stopping), ("Zusammenfassung", self._summary_aktiv),
            ("Datei", self._file_busy)) if an]
        return "+".join(teile) or "ruhig"

    def _schliess_quelle(self, event):
        if self._schliess_grund:
            return f"Programm: {self._schliess_grund}"
        try:
            spontan = bool(event.spontaneous())
        except Exception:
            spontan = False
        if spontan:
            app = QApplication.instance()
            sitzung = bool(app is not None and app.isSavingSession())
            return "Benutzer oder System" + (" (Sitzungsende)" if sitzung else "")
        return "Programm"

    def closeEvent(self, event):
        quelle = self._schliess_quelle(event)
        lauf_notieren(f"SCHLIESSEN angefragt Quelle={quelle} Zustand={self._schliess_zustand()}")
        if self._stopping:
            cancel = getattr(self.session, "cancel_nemotron", None) if self.session else None
            if cancel:
                cancel()
            if not self._closing:
                lauf_notieren("SCHLIESSEN vorgemerkt bis Abschluss"
                              + (" und Zusammenfassung" if self._autosummary_on else ""))
                self.bridge.status.emit(
                    "Beende gerade — das Fenster schließt von selbst, sobald der "
                    "Abschluss" + (" und die Zusammenfassung" if self._autosummary_on else "")
                    + " fertig " + ("sind." if self._autosummary_on else "ist."), MUTED)
            self._closing = True
            event.ignore()
            return
        if self._starting:
            self._schliessen_nach_start = True
            lauf_notieren("SCHLIESSEN vorgemerkt bis Start fertig")
            event.ignore()
            self.bridge.status.emit(
                "Die Aufnahme startet gerade — das Fenster schließt von selbst, "
                "sobald der Start durch ist.", MUTED)
            return
        if (self._recording and self.session and not self._closing
                and not self._aufnahme_beenden_bestaetigen()):
            lauf_notieren("SCHLIESSEN abgelehnt, Aufnahme läuft weiter")
            event.ignore()
            return
        cancel = getattr(self.session, "cancel_nemotron", None) if self.session else None
        if cancel:
            cancel()
        self.settings.setValue("win_w", str(self.width()))
        self.settings.setValue("win_h", str(self.height()))
        self.settings.setValue("win_x", str(self.x()))
        self.settings.setValue("win_y", str(self.y()))
        self.settings.setValue("splitter", self.splitter.saveState())
        if self._file_busy and not self._closing:
            r = QMessageBox.question(
                self, "Datei-Transkription läuft",
                "Die Datei-Transkription ist noch nicht fertig. Trotzdem schließen?\n"
                "(Das Ergebnis dieses Imports wird erst nach erfolgreichem Abschluss gespeichert. Vorhandene Protokolle bleiben erhalten.)",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                self._schliessen_nach_summary = False
                lauf_notieren("SCHLIESSEN abgelehnt, Datei-Transkription läuft weiter")
                event.ignore()
                return
        if self._summary_aktiv:
            if not self._schliessen_nach_summary:
                self._schliessen_nach_summary = True
                lauf_notieren("SCHLIESSEN vorgemerkt bis "
                              + ("Lesefassung" if self._busy_art == "polish"
                                 else "Zusammenfassung") + " fertig")
                event.ignore()
                self.bridge.status.emit(
                    ("Lesefassung läuft noch — das Fenster schließt von selbst, "
                     "sobald sie fertig ist. Nochmal schließen bricht sie ab.")
                    if self._busy_art == "polish" else
                    "Zusammenfassung läuft noch — das Fenster schließt von selbst, "
                    "sobald sie im Protokoll steht. Nochmal schließen bricht sie ab.",
                    LTERRA)
                return
            self._abbruch_anfordern()
            lauf_notieren("SCHLIESSEN zweites Mal, "
                          + ("Lesefassung" if self._busy_art == "polish"
                             else "Zusammenfassung") + " abgebrochen")
            if self._busy_art != "polish":
                self._protokoll_hinweis(
                    "Zusammenfassung abgebrochen, weil das Fenster ein zweites Mal "
                    "geschlossen wurde.", self._lauf_ziele()[0])
        if self._recording and self.session and not self._closing:
            self._closing = True
            event.ignore()
            self.bridge.status.emit(
                "Beende — schreibe die letzten Sätze, Fenster schließt gleich …", MUTED)
            self._stopp_quelle = "Fenster schließen"
            lauf_notieren("SCHLIESSEN vorgemerkt bis Abschluss")
            self._stop_recording()
            return
        self._stop_level_monitors()
        lauf_notieren(f"SCHLIESSEN angenommen Quelle={quelle}")
        event.accept()
        if self._beenden_rueckruf is not None:
            try:
                self._beenden_rueckruf("Fenster geschlossen", quelle)
            except Exception:
                pass


def lauf_logpfad():
    return os.path.join(os.path.dirname(fehler_logpfad()), "transkript_lauf.log")


def lauf_notieren(ereignis):
    try:
        with open(lauf_logpfad(), "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{core.APP_VERSION}\t{ereignis}\n")
    except OSError:
        pass


def vorschau_messung_notieren(kanal, warte_ms, rechen_ms, modus):
    lauf_notieren(f"VORSCHAU kanal={kanal} warte_ms={warte_ms} "
                  f"rechen_ms={rechen_ms} modus={modus}")


def absturz_logpfad():
    return os.path.join(os.path.dirname(fehler_logpfad()), "transkript_absturz.log")


_absturz_datei = []


def absturz_spuren_legen():
    if _absturz_datei:
        return _absturz_datei[0]
    try:
        import faulthandler
        datei = open(absturz_logpfad(), "a", encoding="utf-8")
        datei.write(f"\n=== Start {datetime.now():%Y-%m-%d %H:%M:%S} "
                    f"Fassung {core.APP_VERSION} ===\n")
        datei.flush()
        faulthandler.enable(file=datei, all_threads=True)
        _absturz_datei.append(datei)
        return datei
    except Exception:
        return None


def abbildschutz_text():
    from plattform import _absturzschutz
    stand = _absturzschutz.aktiv()
    return "-" if stand is None else ("an" if stand else "AUS")


def verworfene_versuche_text(verworfen):
    teile = []
    for modell, codes in verworfen or ():
        teile.append(f"{modell or 'unbekannt'} ({', '.join(codes) or 'ohne Code'})")
    if not teile:
        return ""
    return (f"_Hinweis: übernommen im {len(teile) + 1}. Versuch. Verworfen: "
            + "; ".join(teile) + "._")


INSTANZ_NAME = "Local\\LocalSteno.LiveTranskription.EinzigeInstanz"
_ERROR_ALREADY_EXISTS = 183
_instanz_sperre = []


def _vorhandenes_fenster_nach_vorn():
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.IsWindowVisible.argtypes = [wintypes.HWND]
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.IsIconic.argtypes = [wintypes.HWND]
        u32.SetForegroundWindow.argtypes = [wintypes.HWND]
        gefunden = []
        eigen = os.getpid()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def je_fenster(hwnd, _):
            if not u32.IsWindowVisible(hwnd):
                return True
            laenge = u32.GetWindowTextLengthW(hwnd)
            if laenge <= 0:
                return True
            puffer = ctypes.create_unicode_buffer(laenge + 1)
            u32.GetWindowTextW(hwnd, puffer, laenge + 1)
            if not puffer.value.startswith("Live-Transkription "):
                return True
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value != eigen:
                gefunden.append(hwnd)
                return False
            return True

        u32.EnumWindows(je_fenster, 0)
        if not gefunden:
            return False
        if u32.IsIconic(gefunden[0]):
            u32.ShowWindow(gefunden[0], 9)
        u32.SetForegroundWindow(gefunden[0])
        return True
    except Exception:
        return False


def sitzungsende_meldung(plattform):
    if plattform == "darwin":
        return ("SITZUNGSENDE macOS beendet das Programm (Beenden, Abmelden oder Ausschalten)",
                "Beenden (⌘Q/Dock/Abmelden)")
    return ("SITZUNGSENDE Betriebssystem meldet Abmelden oder Herunterfahren",
            "Betriebssystem")


def main():
    _install_error_log()
    absturz_spuren_legen()
    from plattform.autostart import lade as _plattform_autostart
    try:
        sperre = _plattform_autostart().binde('einzige_instanz', globals())(
            os.environ.get("TRANSKRIPT_INSTANZ_NAME") or INSTANZ_NAME)
    except Exception:
        sperre = True
    if sperre is None or sperre is False:
        lauf_notieren("ZWEITE INSTANZ: Live-Transkription laeuft schon, dieser Start endet")
        _vorhandenes_fenster_nach_vorn()
        return 0
    _instanz_sperre.append(sperre)
    lauf_notieren("PROGRAMMSTART abbildschutz=" + abbildschutz_text())
    _plattform_autostart().binde('dpi_vorbereiten', globals())()
    _plattform_autostart().binde('app_id_setzen', globals())()
    if sys.platform == "darwin":
        QApplication.setAttribute(Qt.AA_DontUseNativeDialogs, True)
    app = QApplication(sys.argv)
    app.setApplicationName("Live-Transkription")
    try:
        from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
        _qt_de = QTranslator(app)
        if _qt_de.load(QLocale("de"), "qtbase", "_",
                       QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(_qt_de)
    except Exception:
        pass
    ende = {"grund": None, "quelle": None}

    def ende_setzen(grund, quelle):
        if ende["grund"] is None:
            ende["grund"], ende["quelle"] = grund, quelle

    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(lambda: lauf_notieren(
        f"BEENDET (Grund={ende['grund'] or 'Qt beendet die Anwendung'}, "
        f"Quelle={ende['quelle'] or 'Qt oder Betriebssystem'})"))

    def sitzungsende(_manager=None):
        zeile, quelle = sitzungsende_meldung(sys.platform)
        lauf_notieren(zeile)
        ende_setzen("Sitzungsende", quelle)

    app.commitDataRequest.connect(sitzungsende)
    if sys.platform != "win32":
        import signal

        def bei_signal(nummer, _rahmen):
            try:
                name = signal.Signals(nummer).name
            except ValueError:
                name = str(nummer)
            lauf_notieren(f"SIGNAL {name} empfangen")
            ende_setzen(f"Signal {name}", "Fremdprozess oder Terminal")
            app.quit()

        for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            try:
                signal.signal(s, bei_signal)
            except (ValueError, OSError):
                pass
        _signal_wecker = QTimer()
        _signal_wecker.timeout.connect(lambda: None)
        _signal_wecker.start(500)
    win = MainWindow()
    if "--selbsttest-diar" in sys.argv:
        programm, modelle = core.nemotron_paths()
        verfuegbar = core.nemotron_available()
        bedienbar = win.nemotron_check.isEnabled()
        print("DIAR_SELBSTTEST nemotron_available=%s haken_bedienbar=%s programm=%s modelle=%s"
              % (verfuegbar, bedienbar, programm, modelle), flush=True)
        sys.exit(0 if (verfuegbar and bedienbar) else 1)

    def fenster_beendet(grund, quelle):
        ende_setzen(grund, quelle)
        QTimer.singleShot(0, app.quit)

    win._beenden_rueckruf = fenster_beendet
    win.show()
    _plattform_autostart().binde('fenster_startidentitaet', globals())(win)
    rueckgabe = app.exec()
    lauf_notieren(f"ENDE Ereignisschleife code={rueckgabe}")
    if sys.platform == "darwin":
        from plattform._macos_beenden import ohne_abbau_beenden
        ohne_abbau_beenden(rueckgabe)
    sys.exit(rueckgabe)


if __name__ == "__main__":
    main()
