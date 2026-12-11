"""Diktat per Taste: halten, sprechen, loslassen, der Text erscheint im aktiven Fenster."""
import configparser
import gc
import json
import os
import sys
import threading
import time

if __name__ == "__main__" and "--freigabe-pruefen" in sys.argv:
    _ergebnis = None
    if "--ergebnis" in sys.argv:
        _i = sys.argv.index("--ergebnis")
        _ergebnis = sys.argv[_i + 1] if _i + 1 < len(sys.argv) else None
    try:
        from Quartz import CGPreflightListenEventAccess
        _rc = 0 if CGPreflightListenEventAccess() else 1
    except Exception:
        _rc = 2
    if _ergebnis:
        try:
            with open(_ergebnis, "w", encoding="utf-8") as _h:
                _h.write("%d\n" % _rc)
        except OSError:
            pass
    sys.exit(_rc)

ORDNER = os.path.dirname(os.path.abspath(__file__))
PROJEKT = os.path.dirname(ORDNER)
sys.path.insert(0, ORDNER)
sys.path.insert(0, PROJEKT)

import sprache
sprache.qt_einhaengen()

from plattform.autostart import lade as _plattform_autostart
from plattform.pfade import lade as _plattform_pfade

import numpy as np
from plattform.audio import lade as _plattform_audio
pyaudio = _plattform_audio().pyaudio_modul()

import anwendung
import diktat_abschnitte as abschnitte
import diktat_einfuegen as einfuegen
import diktat_geraet as mikrofone
import diktat_hotkey as hotkey
import diktat_lernen as lernen
import diktat_nutzung as nutzung
import diktat_vorschau as vorschau
import transkript_core as core
import modelle

DIKTAT_VERSION = core.APP_VERSION
TON_DA_SCHWELLE = 1e-4
STARTTON_WARTEN_S = 2.5

ZWEITVERSUCH_AB_S = 20

def _schreibordner(art):
    return anwendung.protokollordner() if art == "logs" else anwendung.datenordner()


EINSTELLUNGEN = os.path.join(_schreibordner("daten"), "diktat.ini")
PROTOKOLL = os.path.join(_schreibordner("logs"), "diktat_lauf.log")
_MAC = sys.platform == "darwin"
NUTZUNG_ORDNER = nutzung.ORDNER

KORREKTUR_ORDNER = core.korrektur_dir()

_GRAFIK = modelle.grafik_vorhanden()
VORGABEN = {
    "geraet": "cuda" if _GRAFIK else "cpu",
    "modell": modelle.empfohlenes_modell(_GRAFIK),
    "sprache": "de",
    "mindestdauer_ms": "1000",
    "hoechstdauer_s": "1200",
    "beam_size": "5",
    "vad_filter": "ja",
    "signalton": "ja",
    "begriffe_lernen": "nein",
    "prompt_aus_begriffen": "nein",
    "satzzeichen_hilfe": "ja" if sys.platform == "darwin" else "nein",
    "korrektur_lernen": "ja",
    "letztes_diktat_min": "10",
    "modell_erst_bei_bedarf": "ja",
    "speicher_freigeben_min": "15",
    "autostart": "taste",
    "vorschau": "ja",
    "vorschau_takt_s": "2",
    "nutzung_aufheben_tage": "0",
    "aufnahmepegel_pruefen": "nein",
    "abschnitte_vorab": "ja",
    "mikrofon": "",
    "diktattaste": "standard",
    "diktattaste_zeichen": "",
}
AUTOSTART_STUFEN = ("aus", "taste", "voll")


def diktattaste_name(wert):
    namen = getattr(hotkey, "diktattaste_name", None)
    return namen(wert) if namen else str(wert)


def startart(argv, cfg):
    if "--autostart" in argv:
        stufe = str(cfg.get("autostart", "taste")).strip().lower()
        return "sofort" if stufe == "voll" else "bedarf"
    return "bedarf" if ist_ja(cfg.get("modell_erst_bei_bedarf", "")) else "sofort"


def ist_ja(wert):
    return str(wert).strip().lower() in ("ja", "true", "1", "an")

GERAETE = {"cpu": "Prozessor", "cuda": "Grafikkarte"}
if sys.platform == "darwin":
    GERAETE = {"cpu": "Prozessor", "cuda": "Apple-Chip (Metal)",
               "mlx": "Apple-Chip (Metal)"}


DIKTAT_SKRIPT = os.path.join(ORDNER, "diktat.py")


autostart_ordner = _plattform_autostart().binde('autostart_ordner', globals())


autostart_aktiv = _plattform_autostart().binde('autostart_aktiv', globals())


autostart_setzen = _plattform_autostart().binde('autostart_setzen', globals())

BEGRIFFSZAEHLER = os.path.join(_schreibordner("daten"), "begriffe_haeufigkeit.json")


def standard_sprache():
    return "en" if sprache.englisch() else "de"


def einstellungen_lesen():
    cfg = configparser.ConfigParser(interpolation=None)
    vorgaben = dict(VORGABEN)
    vorgaben["sprache"] = standard_sprache()
    cfg["diktat"] = vorgaben
    if os.path.exists(EINSTELLUNGEN):
        try:
            cfg.read(EINSTELLUNGEN, encoding="utf-8-sig")
        except (configparser.Error, UnicodeDecodeError) as fehler:
            cfg = configparser.ConfigParser(interpolation=None)
            vorgaben = dict(VORGABEN)
            vorgaben["sprache"] = standard_sprache()
            cfg["diktat"] = vorgaben
            notiere_spaeter(f"EINSTELLUNGEN unlesbar ({type(fehler).__name__}), "
                            "Diktat startet mit den Vorgaben")
    return cfg["diktat"]


def ini_wert_schreiben(schluessel, wert, pfad=None):
    pfad = pfad or EINSTELLUNGEN
    try:
        with open(pfad, "rb") as f:
            text = f.read().decode("utf-8-sig")
    except FileNotFoundError:
        text = "[diktat]\n"
    nl = "\r\n" if "\r\n" in text else "\n"
    zeilen = text.split(nl)
    abschnitt = None
    for i, zeile in enumerate(zeilen):
        kern = zeile.strip()
        if kern.startswith("[") and kern.endswith("]"):
            abschnitt = kern[1:-1].strip().lower()
            continue
        if (abschnitt == "diktat" and not kern.startswith((";", "#"))
                and "=" in kern and kern.partition("=")[0].strip().lower() == schluessel):
            zeilen[i] = f"{schluessel} = {wert}"
            break
    else:
        while zeilen and zeilen[-1] == "":
            zeilen.pop()
        zeilen += [f"{schluessel} = {wert}", ""]
    lernen.atomar_schreiben(pfad, nl.join(zeilen).encode("utf-8"))


def erlaubte_begriffe():
    import re
    woerter = set()
    for stueck in re.split(r"[,.:;]", core.fachbegriffe_laden()):
        stueck = stueck.strip()
        if 3 <= len(stueck) <= 40 and not stueck.endswith(":"):
            woerter.add(stueck.lower())
    return woerter


def begriffe_zaehlen(text, erlaubt, pfad=BEGRIFFSZAEHLER):
    import json
    import re
    klein = " " + re.sub(r"[^\wäöüßÄÖÜ ]+", " ", text.lower()) + " "
    treffer = [b for b in erlaubt if f" {b} " in klein]
    if not treffer:
        return 0
    try:
        with open(pfad, encoding="utf-8") as f:
            stand = json.load(f)
        if not isinstance(stand, dict):
            raise ValueError("Zaehlerstand ist kein Woerterbuch")
        stand = {str(b): int(n) for b, n in stand.items()}
    except FileNotFoundError:
        stand = {}
    except Exception as e:
        notiere(f"BEGRIFFE_LESEFEHLER {type(e).__name__}")
        return 0
    for b in treffer:
        stand[b] = stand.get(b, 0) + 1
    try:
        daten = json.dumps(dict(sorted(stand.items(), key=lambda p: -p[1])),
                           ensure_ascii=False, indent=1).encode("utf-8")
        lernen.atomar_schreiben(pfad, daten)
    except OSError:
        pass
    return len(treffer)


def gelernter_prompt(pfad=BEGRIFFSZAEHLER, hoechstens=40):
    import json
    try:
        with open(pfad, encoding="utf-8") as f:
            stand = json.load(f)
    except (OSError, ValueError, TypeError):
        return ""
    if not isinstance(stand, dict) or type(hoechstens) is not int or hoechstens <= 0:
        return ""
    erlaubt = erlaubte_begriffe()
    gueltig = [(begriff, anzahl) for begriff, anzahl in stand.items()
               if isinstance(begriff, str) and begriff in erlaubt
               and type(anzahl) is int and anzahl > 0]
    beste = sorted(gueltig, key=lambda paar: -paar[1])[:hoechstens]
    return ", ".join(begriff for begriff, _ in beste) + "." if beste else ""


signal = _plattform_audio().binde('signal', globals())


_PROTOKOLL_SCHREIBSPERRE = threading.Lock()


def notiere_spaeter(text):
    try:
        threading.Thread(target=notiere, args=(text, PROTOKOLL, time.time()),
                         daemon=True, name="Diktatnotiz").start()
    except Exception:
        pass


def notiere(text, pfad=None, zeitpunkt=None):
    zeile = f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(zeitpunkt))}  {text}\n"
    with _PROTOKOLL_SCHREIBSPERRE:
        for _ in range(3):
            try:
                with open(pfad or PROTOKOLL, "a", encoding="utf-8") as f:
                    f.write(zeile)
                return True
            except OSError:
                time.sleep(0.2)
    return False


AUFNAHME_MIKROFON = "MIKROFON_NICHT_GEOEFFNET"
AUFNAHME_LESEFEHLER = "MIKROFON_LESEFEHLER"
AUFNAHME_HOECHSTDAUER = "HOECHSTDAUER"
AUFNAHME_FEHLERTEXTE = {
    AUFNAHME_MIKROFON: "Mikrofon ließ sich nicht öffnen",
    AUFNAHME_LESEFEHLER: "Mikrofon ließ sich nicht öffnen",
    AUFNAHME_HOECHSTDAUER: "Höchstdauer erreicht",
}


EINREIHEN_WARTE_S = 180.0
NACHZUG_ABSTAND_S = 60.0

_AKTUELL = object()


class _DiktatKontext:
    __slots__ = ("nr", "zielfenster", "vorschau_lauf", "ticket")

    def __init__(self, nr=0, zielfenster=None, vorschau_lauf=None, ticket=None):
        self.nr = nr
        self.zielfenster = zielfenster
        self.vorschau_lauf = vorschau_lauf
        self.ticket = ticket


class _Bloecke(list):
    ergebnis = None

    def __init__(self, *args):
        super().__init__(*args)
        self.ton_da = threading.Event()


def _lauf_ergebnis_setzen(bloecke, code):
    try:
        bloecke.ergebnis = code
    except AttributeError:
        pass


class Aufnahme:

    def __init__(self, hoechstdauer_s=120, mikrofon="", pa_fabrik=None,
                 standard_name=None, namen_lesen=None):
        self.hoechstdauer_s = hoechstdauer_s
        self._pa_fabrik = pa_fabrik if pa_fabrik is not None else (lambda: core.make_pa())
        self._standard_name = (standard_name if standard_name is not None
                               else mikrofone.standard_aufnahmegeraet_name)
        self._namen_lesen = (namen_lesen if namen_lesen is not None or pa_fabrik is not None
                             else getattr(mikrofone, "aufnahmegeraete_namen", None))
        self._auf_vorzug = False
        self._oeffnen_scheiterte = False
        self._nachzug_zuletzt = None
        self._pa = self._pa_fabrik()
        self._geraet = None
        self._geraet_fest = False
        wunsch = str(mikrofon or "").strip()
        self._vorzug_aktiv = not wunsch and bool(core.BEVORZUGTES_MIKROFON)
        if wunsch and wunsch.casefold() not in ("standard", "windows"):
            fest = mikrofone.fest_finden(self._pa, wunsch)
            if fest is None:
                notiere("MIKROFON_FEST nicht gefunden, das Windows-Standardgeraet gilt")
            else:
                self._geraet, self._geraet_fest = fest, True
        if self._geraet is None:
            self._geraet = self._vorwahl(self._pa)
        info = self._pa.get_device_info_by_index(self._geraet)
        self._rate = int(info["defaultSampleRate"])
        self._kanaele = int(info["maxInputChannels"]) or 1
        self._auswahl = core.KanalAuswahl(self._kanaele)
        self._laeuft = threading.Event()
        self._bloecke = []
        self._thread = None
        self._standard_zuletzt = self._standard_lesen()

    def _vorwahl(self, pa):
        if getattr(self, "_vorzug_aktiv", False):
            try:
                index = core.bevorzugtes_mikrofon_index(pa)
            except Exception:
                index = None
            self._auf_vorzug = index is not None
            if index is not None:
                return index
        return core.default_mic_index(pa)

    def _standard_lesen(self):
        lesen = getattr(self, "_standard_name", None)
        if lesen is None:
            return None
        try:
            return lesen() or None
        except Exception:
            return None

    def _vorzug_nachziehen(self):
        if not getattr(self, "_vorzug_aktiv", False):
            return False
        lesen = getattr(self, "_namen_lesen", None)
        scheiterte = getattr(self, "_oeffnen_scheiterte", False)
        if getattr(self, "_auf_vorzug", False) and not scheiterte:
            return False
        if lesen is None and not scheiterte:
            return False
        if not scheiterte:
            try:
                namen = lesen() or []
            except Exception:
                return False
            if not any(core.BEVORZUGTES_MIKROFON in str(n).lower()
                       and not any(f in str(n).lower() for f in core.FILTER_MIKROFONE)
                       for n in namen):
                return False
        jetzt = time.monotonic()
        zuletzt = getattr(self, "_nachzug_zuletzt", None)
        if zuletzt is not None and jetzt - zuletzt < NACHZUG_ABSTAND_S:
            return False
        self._nachzug_zuletzt = jetzt
        return True

    def standardgeraet_pruefen(self):
        if getattr(self, "_geraet_fest", False):
            return False
        name = self._standard_lesen()
        nachzug = self._vorzug_nachziehen()
        if not name and not nachzug:
            return False
        bisher = getattr(self, "_standard_zuletzt", None)
        if not nachzug:
            if bisher is None:
                self._standard_zuletzt = name
                return False
            if name == bisher:
                return False
        fabrik = getattr(self, "_pa_fabrik", None) or core.make_pa
        pa = None
        try:
            pa = fabrik()
            index = self._vorwahl(pa)
            if index is None:
                raise RuntimeError("kein Standardeingang")
            info = pa.get_device_info_by_index(index)
            rate = int(info["defaultSampleRate"])
            kanaele = int(info["maxInputChannels"]) or 1
        except Exception as e:
            self._auf_vorzug = False
            notiere_spaeter(f"MIKROFON_WECHSEL_FEHLER {type(e).__name__}")
            try:
                if pa is not None:
                    core.pa_beenden(pa)
            except Exception:
                pass
            return False
        alt = self._pa
        self._pa, self._geraet, self._rate, self._kanaele = pa, index, rate, kanaele
        self._auswahl = core.KanalAuswahl(kanaele)
        self._standard_zuletzt = name or bisher
        self._oeffnen_scheiterte = False
        if alt is not None:
            try:
                core.pa_beenden_wenn_frei(alt)
            except Exception:
                pass
        notiere_spaeter(f"MIKROFON gewechselt index={index} "
                        f"kennung={mikrofone.kennung(name)}")
        return True

    def geraetename(self):
        try:
            return str(self._pa.get_device_info_by_index(self._geraet)["name"])
        except Exception:
            return "?"

    def start(self):
        self._laeuft.clear()
        laeuft, bloecke = threading.Event(), _Bloecke()
        laeuft.set()
        self._laeuft, self._bloecke = laeuft, bloecke
        self._thread = threading.Thread(target=self._lesen, args=(laeuft, bloecke),
                                        daemon=True, name="Diktataufnahme")
        self._thread.start()

    def _lesen(self, laeuft, bloecke):
        pa, geraet, rate = self._pa, self._geraet, self._rate
        kanaele, auswahl = self._kanaele, self._auswahl
        try:
            strom = core.pa_oeffnen(pa, format=pyaudio.paFloat32, channels=kanaele,
                                    rate=rate, input=True,
                                    frames_per_buffer=int(rate * 0.05),
                                    input_device_index=geraet)
        except Exception as e:
            notiere(f"AUFNAHME_START_FEHLER {e}")
            _lauf_ergebnis_setzen(bloecke, AUFNAHME_MIKROFON)
            self._oeffnen_scheiterte = True
            laeuft.clear()
            return
        beginn = time.monotonic()
        try:
            while laeuft.is_set():
                if time.monotonic() - beginn > self.hoechstdauer_s:
                    notiere("HOECHSTDAUER erreicht, Aufnahme beendet")
                    _lauf_ergebnis_setzen(bloecke, AUFNAHME_HOECHSTDAUER)
                    laeuft.clear()
                    rueckruf = getattr(self, "bei_hoechstdauer", None)
                    if rueckruf is not None:
                        threading.Thread(target=rueckruf, daemon=True,
                                         name="Diktat-Hoechstdauer").start()
                    break
                try:
                    roh = strom.read(int(rate * 0.05),
                                     exception_on_overflow=False)
                except Exception as e:
                    notiere(f"AUFNAHME_LESEFEHLER {e}")
                    _lauf_ergebnis_setzen(bloecke, AUFNAHME_LESEFEHLER)
                    laeuft.clear()
                    break
                mono = core.to_mono_f32(roh, kanaele, pyaudio.paFloat32,
                                        auswahl=auswahl)
                if len(mono):
                    bloecke.append(core.resample_to_16k(mono, rate))
                    ton_da = getattr(bloecke, "ton_da", None)
                    if ton_da is not None and not ton_da.is_set() and \
                            float(np.max(np.abs(mono))) > TON_DA_SCHWELLE:
                        ton_da.set()
        finally:
            core.strom_schliessen(strom, pa)

    def stoppen_signal(self):
        self._laeuft.clear()
        return (self._thread, self._bloecke)

    def warte_auf_ton(self, sekunden):
        ton_da = getattr(getattr(self, "_bloecke", None), "ton_da", None)
        return bool(ton_da is not None and ton_da.wait(sekunden))

    def aktueller_lauf(self):
        return (self._laeuft, self._bloecke)

    def abholen(self, schein):
        thread, bloecke = schein
        if thread:
            thread.join(timeout=2)
        if not bloecke:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(bloecke).astype(np.float32, copy=False)

    def lauf_ergebnis(self, schein):
        return getattr(schein[1], "ergebnis", None)

    def verwerfen(self):
        schein = self.stoppen_signal()
        thread, _ = schein
        if thread:
            thread.join(timeout=2)
        self._bloecke = []


def ton_laenge(bloecke):
    return sum(len(b) for b in list(bloecke))


def ton_ausschnitt(bloecke, von=0, bis=None):
    stuecke, pos = [], 0
    for block in list(bloecke):
        ende = pos + len(block)
        if bis is not None and pos >= bis:
            break
        if ende > von:
            a = max(von - pos, 0)
            e = len(block) if bis is None else min(bis - pos, len(block))
            stuecke.append(block[a:e])
        pos = ende
    if not stuecke:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(stuecke).astype(np.float32, copy=False)


_LERNTEXTE = {
    "KEIN_DIKTAT": "kein letztes Diktat zum Vergleichen",
    "KEINE_MARKIERUNG": "keine Markierung gefunden",
    "FOKUS_VERWEIGERT": "Lernen abgebrochen: Zielfenster ist nicht mehr aktiv",
    "ZIEL_WEG": "Lernen abgebrochen: Zielfenster wurde geschlossen",
    "TASTENDRUCK_FEHLGESCHLAGEN": "Markierung konnte nicht kopiert werden",
    "KEIN_TEXT": "Markierung enthaelt keinen Text",
    "PASST_NICHT": "Markierung passt nicht zum letzten Diktat",
    "KEINE_AENDERUNG": "keine Korrektur gefunden",
    "ALLES_DA": "diese Korrekturen sind schon eingetragen",
    "KEIN_ZIEL": "Lernen abgebrochen: zuerst das Programm mit der Markierung nach vorn holen",
}
LERNEN_MENUE_WARTEN_S = 0.3


class Diktat:
    def __init__(self, tray=None, aufnahme=None, uhr=time.monotonic):
        self.cfg = einstellungen_lesen()
        self.tray = tray
        self._uhr = uhr
        self.modell = None
        self._modellname = None
        self._geraet_ist = None
        self.aufnahme = aufnahme if aufnahme is not None else Aufnahme(
            hoechstdauer_s=self._zahl("hoechstdauer_s", int(VORGABEN["hoechstdauer_s"])),
            mikrofon=self.cfg.get("mikrofon", ""))
        try:
            self.aufnahme.bei_hoechstdauer = self._taste_nach_hoechstdauer
        except Exception:
            pass
        self.zielfenster = None
        self._diktat_nr = 0
        self._reihe = threading.Condition()
        self._reihe_naechste = 0
        self._reihe_dran = 0
        self._reihe_erledigt = set()
        self.tray_zustellen = None
        self._arbeit = None
        self._modell_bereit = threading.Event()
        self._modell_fehler = None
        self._modell_lock = threading.RLock()
        self._lade_lock = threading.Lock()
        self._laedt = False
        self._beschaeftigt = False
        self._zuletzt_benutzt = uhr()
        self._erlaubte_begriffe = erlaubte_begriffe()
        self.korrekturen_neu_laden()
        self.letztes = lernen.LetztesDiktat(
            self._zahl("letztes_diktat_min", 10) * 60, uhr=uhr)
        self.taste = None
        self.zeige_fenster = None
        self.zeige_vorschau = None
        self.verberge_vorschau = None
        self._vorschau_nr = 0
        self._vorschau_lauf = None
        self._abschnitt_lauf = None
        self._waechter_stopp = threading.Event()

    def _ja(self, schluessel):
        return ist_ja(self.cfg.get(schluessel, ""))

    def _zahl(self, schluessel, vorgabe=0):
        try:
            return int(str(self.cfg.get(schluessel, vorgabe)).strip())
        except (TypeError, ValueError):
            return vorgabe

    def _erkennungssprache(self):
        wahl = str(self.cfg.get("sprache", "")).strip().lower()
        if not wahl:
            return standard_sprache()
        return None if wahl == "auto" else wahl

    def _erkennungshilfe(self):
        if not self._ja("prompt_aus_begriffen"):
            return (SATZZEICHEN_HILFE
                    if (self._ja("satzzeichen_hilfe") and self._erkennungssprache() == "de")
                    else None)
        return core.kappe_prompt_auf_fenster(gelernter_prompt()) or None

    def korrekturdatei_fachbegriffe(self):
        return os.path.join(KORREKTUR_ORDNER, core.KORREKTUR_DATEIEN[0])

    def korrekturdatei_personennamen(self):
        return os.path.join(KORREKTUR_ORDNER, core.KORREKTUR_DATEIEN[1])

    def korrekturen_neu_laden(self):
        pairs = core.load_name_corrections(KORREKTUR_ORDNER)
        warnings = getattr(core, "CORRECTION_LOAD_WARNINGS", ())
        if warnings:
            notiere("KORREKTURLISTE_UNLESBAR anzahl=" + str(len(warnings)))
            self._melde_kurz("Korrekturliste unlesbar; andere Regeln bleiben aktiv")
        try:
            extra = core.load_extra_hallucinations()
            notiere(f"HALLUZINATIONSLISTE phrasen={len(extra)}")
        except Exception as e:
            notiere(f"HALLUZINATIONSLISTE_FEHLER {type(e).__name__}")
        return pairs

    def autostart_stufe(self):
        if not autostart_aktiv():
            return "aus"
        stufe = str(self.cfg.get("autostart", "taste")).strip().lower()
        return stufe if stufe in ("taste", "voll") else "taste"

    def autostart_waehlen(self, stufe):
        if stufe not in AUTOSTART_STUFEN:
            return self.autostart_stufe()
        try:
            autostart_setzen(stufe != "aus")
        except OSError as e:
            notiere(f"AUTOSTART_FEHLER {type(e).__name__}")
            return self.autostart_stufe()
        self.einstellung_setzen("autostart", stufe)
        notiere(f"AUTOSTART {stufe}")
        return self.autostart_stufe()

    def einstellung_setzen(self, schluessel, wert):
        alt = str(self.cfg.get(schluessel, ""))
        self.cfg[schluessel] = str(wert)
        try:
            ini_wert_schreiben(schluessel, wert)
        except OSError as e:
            notiere(f"EINSTELLUNG_NICHT_GESPEICHERT {schluessel} {type(e).__name__}")
        notiere(f"EINSTELLUNG {schluessel} = {wert}")
        if schluessel in ("modell", "geraet") and alt != str(wert):
            threading.Thread(target=self.modell_neu_laden, daemon=True,
                             name="Diktatmodellwechsel").start()
        elif schluessel == "korrektur_lernen":
            if self.taste is not None:
                self.taste.lernen_aktiv = self._ja("korrektur_lernen")
            if not self._ja("korrektur_lernen"):
                self.letztes.vergessen()
        elif schluessel == "letztes_diktat_min":
            self.letztes.aufbewahrung_s = self._zahl("letztes_diktat_min", 10) * 60
            self.letztes.aufraeumen()
        elif schluessel == "nutzung_aufheben_tage":
            self.nutzung_aufraeumen()
        elif schluessel == "vorschau" and not self._ja("vorschau"):
            self._vorschau_verbergen()
        elif schluessel == "diktattaste":
            if self.taste is not None and hasattr(self.taste, "taste_setzen"):
                if hasattr(self.taste, "taste_im_system_aendern"):
                    if self.taste.taste_im_system_aendern():
                        notiere("DIKTATTASTE Systemdialog des Portals geöffnet")
                ist = self.taste.taste_setzen(wert)
                if hasattr(self.taste, "_dialog_offen"):
                    self.taste._dialog_offen = False
                if str(ist) != str(wert):
                    self.cfg[schluessel] = str(ist)
                    try:
                        ini_wert_schreiben(schluessel, ist)
                    except OSError as e:
                        notiere(f"EINSTELLUNG_NICHT_GESPEICHERT {schluessel} {type(e).__name__}")
                notiere(f"DIKTATTASTE {ist}: {diktattaste_name(ist)}")

    def modell_laden_anstossen(self):
        if not self._laden_reservieren():
            return False
        threading.Thread(target=self._modell_laden_lauf, daemon=True,
                         name="Diktatmodell").start()
        return True

    def modell_waermen(self):
        if self._laden_reservieren():
            self._modell_laden_lauf()

    def _laden_reservieren(self):
        with self._lade_lock:
            if self.modell is not None or self._laedt:
                return False
            self._laedt = True
            self._modell_bereit.clear()
            return True

    def _geraet_wahl(self):
        g = str(self.cfg.get("geraet", "cpu")).strip().lower()
        return g if g in GERAETE else "cpu"

    def _gewuenscht(self):
        return (self.cfg["modell"], self._geraet_wahl())

    def _download_geklaert(self, name, wahl):
        """Lädt nie ungefragt: Fehlt das Modell, fragt die Oberfläche mit Größenangabe."""
        mlx = _MAC and wahl != "cpu" and _GRAFIK
        frage = modelle.download_frage(name, mlx=mlx)
        if not frage or (name, wahl) in getattr(self, "download_erlaubt", ()):
            return True
        fragen = getattr(self, "frage_download", None)
        if fragen is None:
            return True
        fragen(name, wahl, frage)
        return False

    def download_erlauben(self, name, wahl):
        self.download_erlaubt = set(getattr(self, "download_erlaubt", ())) | {(name, wahl)}
        self.modell_laden_anstossen()

    def _modell_laden_lauf(self):
        name, wahl = self._gewuenscht()
        if not self._download_geklaert(name, wahl):
            self._modell_fehler = "Modell noch nicht geladen"
            self._melde("Modell fehlt noch — Download bitte bestätigen")
            with self._lade_lock:
                self._laedt = False
            self._modell_bereit.set()
            return
        self._melde("Modell wird geladen …")
        try:
            t = time.monotonic()
            if wahl == "cpu":
                modell, geraet = core.load_model(name, device="cpu"), "cpu"
            else:
                core.register_cuda_dlls()
                modell, geraet = core.load_model_auto(name)
            with self._modell_lock:
                self.modell, self._modellname = modell, (name, wahl)
                self._geraet_ist = geraet
            self._modell_fehler = None
            self._zuletzt_benutzt = self._uhr()
            notiere(f"MODELL geladen {name} auf {geraet} "
                    f"in {time.monotonic() - t:.1f}s")
            self._modell_aufwaermen()
            if not self._beschaeftigt:
                self._melde("bereit")
        except Exception as e:
            self._modell_fehler = f"{type(e).__name__}: {e}"
            notiere(f"MODELL_LADEFEHLER {self._modell_fehler}")
            self._melde("Modell konnte nicht geladen werden")
        finally:
            with self._lade_lock:
                self._laedt = False
            self._modell_bereit.set()
        if self.modell is not None and self._modellname != self._gewuenscht():
            self.modell_neu_laden()

    def _modell_aufwaermen(self):
        t = time.monotonic()
        try:
            with self._modell_lock:
                modell = self.modell
                if modell is None:
                    return False
                segmente, _ = modell.transcribe(
                    np.zeros(16000, dtype=np.float32), language=self.cfg["sprache"],
                    beam_size=1, vad_filter=False,
                    condition_on_previous_text=False)
                for _ in segmente:
                    pass
            notiere(f"MODELL aufgewaermt {time.monotonic() - t:.2f}s")
            return True
        except Exception as e:
            notiere(f"MODELL_AUFWAERMEN_FEHLER {type(e).__name__}")
            return False

    def modell_entladen(self, grund="Leerlauf"):
        with self._modell_lock:
            modell = self.modell
            if modell is None:
                return False
            self.modell = None
            self._modellname = None
            self._modell_bereit.clear()
        try:
            innen = getattr(modell, "model", None)
            if innen is not None and hasattr(innen, "unload_model"):
                innen.unload_model()
        except Exception as e:
            notiere(f"MODELL_ENTLADEN_FEHLER {type(e).__name__}")
        del modell
        gc.collect()
        notiere(f"MODELL entladen ({grund})")
        if not self._beschaeftigt:
            self._melde(RUHEZUSTAND)
        return True

    def modell_neu_laden(self):
        war_geladen = self.modell is not None
        self.modell_entladen("Modellwechsel")
        if war_geladen:
            self.modell_laden_anstossen()

    def leerlauf_pruefen(self):
        minuten = self._zahl("speicher_freigeben_min", 0)
        if minuten <= 0 or self.modell is None or self._beschaeftigt or self._laedt:
            return False
        if self._uhr() - self._zuletzt_benutzt < minuten * 60:
            return False
        return self.modell_entladen(f"Leerlauf {minuten} min")

    def waechter_starten(self, takt_s=15):
        def lauf():
            while not self._waechter_stopp.wait(takt_s):
                try:
                    self.letztes.aufraeumen()
                    self.leerlauf_pruefen()
                except Exception as e:
                    notiere(f"WAECHTER_FEHLER {type(e).__name__}")
        threading.Thread(target=lauf, daemon=True, name="Diktatwaechter").start()

    def _warte_auf_modell(self, sekunden=180):
        if self.modell is not None:
            return True
        if getattr(self, "_lade_lock", None) is not None:
            self.modell_laden_anstossen()
        self._melde("aufgenommen — Modell lädt noch …")
        self._modell_bereit.wait(timeout=sekunden)
        return self.modell is not None

    def auf_taste_runter(self):
        self.aufnahme_still_beginnen()
        self.auf_taste_bestaetigt()

    def aufnahme_still_beginnen(self):
        self.zielfenster = einfuegen.vordergrundfenster()
        self._diktat_nr = getattr(self, "_diktat_nr", 0) + 1
        self._beschaeftigt = True
        self._zuletzt_benutzt = self._uhr()

    def auf_taste_bestaetigt(self):
        self._mikrofon_pruefen()
        self._pegel_anstossen()
        self._lauf_stoppen()
        self._lauf_stopp = threading.Event()
        self.aufnahme.start()
        self._melde("hört zu …")
        notiere_spaeter("TASTE bestaetigt, Aufnahme offen")
        if self._ja("signalton"):
            threading.Thread(target=self._startton, args=(self._lauf_stopp,),
                             daemon=True).start()
        if self.modell is None:
            self.modell_laden_anstossen()
        self._vorschau_starten()
        self._abschnitte_starten()

    def _startton(self, lauf_stopp=None):
        if sys.platform != "win32":
            warten = getattr(getattr(self, "aufnahme", None), "warte_auf_ton", None)
            if warten is not None:
                t0 = time.monotonic()
                try:
                    da = warten(STARTTON_WARTEN_S)
                except Exception:
                    da = False
                notiere_spaeter("TON_DA %s nach %.2f s" % ("ja" if da else "nein",
                                                          time.monotonic() - t0))
                if lauf_stopp is not None and lauf_stopp.is_set():
                    notiere_spaeter("TON_DA ohne Startton (Lauf schon beendet)")
                    return
        signal(880, 70)

    def _mikrofon_pruefen(self):
        pruefen = getattr(getattr(self, "aufnahme", None), "standardgeraet_pruefen", None)
        if pruefen is None:
            return
        try:
            pruefen()
        except Exception as e:
            notiere_spaeter(f"MIKROFON_PRUEFEN_FEHLER {type(e).__name__}")

    def _lauf_stoppen(self):
        stopp = getattr(self, "_lauf_stopp", None)
        if stopp is not None:
            stopp.set()

    def _pegel_anstossen(self):
        try:
            if not self._ja("aufnahmepegel_pruefen"):
                return
            threading.Thread(target=self._pegel_pruefen_lauf, daemon=True,
                             name="Diktatpegel").start()
        except Exception:
            pass

    def _pegel_pruefen_lauf(self):
        modul = getattr(core, "aufnahmepegel", None)
        if modul is None:
            return
        try:
            name = self.aufnahme.geraetename()
            korrigieren = os.environ.get("TRANSKRIPT_PEGEL_AUTOKORREKTUR", "1") != "0"
            status, hinweis, _vorher, _nachher = modul.pegel_pruefen(
                name, korrigieren=korrigieren)
        except Exception as e:
            notiere(f"PEGEL_FEHLER {type(e).__name__}")
            return
        if status == "ok":
            if getattr(self, "_pegel_ok_notiert", False):
                return
            self._pegel_ok_notiert = True
        if status == "unbekannt":
            if getattr(self, "_pegel_unbekannt_notiert", False):
                return
            self._pegel_unbekannt_notiert = True
        notiere(f"PEGEL {status}: {hinweis}")

    def _taste_nach_hoechstdauer(self):
        taste = getattr(self, "taste", None)
        rueckruf = getattr(taste, "nach_hoechstdauer", None)
        if rueckruf is None:
            return False
        try:
            return bool(rueckruf())
        except Exception as e:
            notiere(f"HOECHSTDAUER_TASTE_FEHLER {type(e).__name__}")
            return False

    def auf_taste_hoch(self):
        schein = self.aufnahme.stoppen_signal()
        self._lauf_stoppen()
        self._melde("erkennt …")
        if self._ja("signalton"):
            threading.Thread(target=signal, args=(660, 70), daemon=True).start()
        nr = getattr(self, "_vorschau_nr", None)
        lauf = getattr(self, "_vorschau_lauf", None)
        abschnitt = getattr(self, "_abschnitt_lauf", None)
        kontext = self._kontext_bilden()
        self._vorschau_zeigen(lauf.text() if lauf else "", "erkennt …")
        self._arbeit = threading.Thread(target=self._abholen_und_verwerten,
                                        args=(schein, nr, abschnitt, kontext),
                                        daemon=True, name="Diktaterkennung")
        self._arbeit.start()

    def _kontext_bilden(self):
        return _DiktatKontext(nr=getattr(self, "_diktat_nr", 0),
                              zielfenster=getattr(self, "zielfenster", None),
                              vorschau_lauf=getattr(self, "_vorschau_lauf", None),
                              ticket=self._reihe_ticket())

    def _reihe_ticket(self):
        reihe = getattr(self, "_reihe", None)
        if reihe is None:
            return None
        with reihe:
            ticket = self._reihe_naechste
            self._reihe_naechste += 1
            return ticket

    def _reihe_warten(self, kontext, sekunden=None):
        reihe = getattr(self, "_reihe", None)
        if reihe is None or kontext is None or kontext.ticket is None:
            return True
        sekunden = EINREIHEN_WARTE_S if sekunden is None else sekunden
        with reihe:
            dran = reihe.wait_for(lambda: self._reihe_dran >= kontext.ticket,
                                  timeout=sekunden)
        if not dran:
            notiere(f"EINREIHEN_ZEITUEBERSCHREITUNG ticket={kontext.ticket} "
                    f"dran={self._reihe_dran}")
        return dran

    def _reihe_fertig(self, kontext):
        reihe = getattr(self, "_reihe", None)
        if reihe is None or kontext is None or kontext.ticket is None:
            return
        with reihe:
            if kontext.ticket < self._reihe_dran:
                return
            self._reihe_erledigt.add(kontext.ticket)
            while self._reihe_dran in self._reihe_erledigt:
                self._reihe_erledigt.discard(self._reihe_dran)
                self._reihe_dran += 1
            reihe.notify_all()

    def _ist_neuestes(self, kontext):
        return kontext is None or kontext.nr == getattr(self, "_diktat_nr", kontext.nr)

    def _melde_zurueck(self, kontext, text):
        if self._ist_neuestes(kontext):
            self._melde(text)

    def _abholen_und_verwerten(self, schein, nr=None, abschnitt=None, kontext=None):
        try:
            ton = self.aufnahme.abholen(schein)
            lauf_ergebnis = getattr(self.aufnahme, "lauf_ergebnis", None)
            fehler = lauf_ergebnis(schein) if lauf_ergebnis is not None else None
            kw = {} if kontext is None else {"kontext": kontext}
            if fehler:
                self._verwerten(ton, abschnitt, aufnahmefehler=fehler, **kw)
            else:
                self._verwerten(ton, abschnitt, **kw)
        finally:
            self._reihe_fertig(kontext)
            if nr is None or nr == getattr(self, "_vorschau_nr", None):
                self._vorschau_verbergen()

    def auf_abbruch(self):
        self.aufnahme.stoppen_signal()
        self._lauf_stoppen()
        self._beschaeftigt = False
        geladen = (getattr(self, "modell", None) is not None
                   or getattr(self, "_laedt", False))
        self._melde("bereit" if geladen else RUHEZUSTAND)
        self._vorschau_verbergen()
        threading.Thread(target=self.aufnahme.verwerfen, daemon=True,
                         name="Diktatverwurf").start()

    def _vorschau_zeigen(self, text, zustand):
        zeige = getattr(self, "zeige_vorschau", None)
        if zeige is not None and self._ja("vorschau"):
            try:
                zeige(text, zustand)
            except Exception:
                pass

    def _vorschau_verbergen(self):
        verberge = getattr(self, "verberge_vorschau", None)
        if verberge is not None:
            try:
                verberge()
            except Exception:
                pass

    def _vorschau_starten(self):
        self._vorschau_nr += 1
        self._vorschau_lauf = None
        if (self.zeige_vorschau is None or not self._ja("vorschau")
                or not hasattr(self.aufnahme, "aktueller_lauf")):
            return
        laeuft, bloecke = self.aufnahme.aktueller_lauf()
        stopp = getattr(self, "_lauf_stopp", None) or threading.Event()

        lauf = vorschau.Vorschaulauf(
            None, lambda ton: self._vorschau_erkennen(ton, laeuft),
            laenge=lambda: ton_laenge(bloecke),
            ausschnitt=lambda von, bis=None: ton_ausschnitt(bloecke, von, bis))
        self._vorschau_lauf = lauf
        self._vorschau_zeigen("", "hört zu …")
        threading.Thread(target=self._vorschau_schleife, args=(lauf, laeuft, stopp),
                         daemon=True, name="Diktatvorschau").start()

    def _vorschau_schleife(self, lauf, laeuft, stopp=None):
        try:
            takt = max(0.5, float(str(self.cfg.get("vorschau_takt_s", 2)).replace(",", ".")))
        except ValueError:
            takt = 2.0
        stopp = stopp if stopp is not None else threading.Event()
        while laeuft.is_set() and not stopp.is_set():
            stopp.wait(takt)
            if not laeuft.is_set() or stopp.is_set():
                break
            if self.modell is None:
                self._vorschau_zeigen(lauf.text(), "hört zu … (Modell lädt)")
                continue
            try:
                if lauf.schritt() and laeuft.is_set():
                    self._vorschau_zeigen(self._vorschau_aufbereiten(lauf.text()), "hört zu …")
            except Exception as e:
                notiere(f"VORSCHAU_FEHLER {type(e).__name__}")
                break

    def _endgueltig_erkennen(self, ton, erster=True):
        hilfe = self._erkennungshilfe() if erster else None
        segmente, _ = self.modell.transcribe(
            ton, language=self._erkennungssprache(),
            beam_size=self._zahl("beam_size", int(VORGABEN["beam_size"])),
            vad_filter=self._ja("vad_filter"),
            condition_on_previous_text=False,
            initial_prompt=hilfe)
        return diktat_filterkette(segmente, hilfe, len(ton) / 16000.0)

    def _zweitversuch(self, ton):
        schritt = ZWEITVERSUCH_AB_S * 16000
        stuecke = [ton[i:i + schritt] for i in range(0, len(ton), schritt)]
        stuecke = [s for s in stuecke if len(s) >= 16000 * 0.3]
        teile = []
        try:
            with self._modell_lock:
                if self.modell is None:
                    raise RuntimeError("Modell entladen")
                for nr, stueck in enumerate(stuecke):
                    teil = self._endgueltig_erkennen(stueck, erster=(nr == 0))
                    if teil:
                        teile.append(teil)
        except Exception as e:
            notiere(f"ZWEITVERSUCH_FEHLER {type(e).__name__}")
        notiere(f"ZWEITVERSUCH stuecke={len(stuecke)} treffer={len(teile)}")
        return " ".join(teile).strip()

    def _abschnitt_erkennen(self, ton, erster):
        with self._modell_lock:
            if self.modell is None:
                raise RuntimeError("Modell entladen")
            return self._endgueltig_erkennen(ton, erster)

    def _abschnitte_starten(self):
        self._abschnitt_lauf = None
        if not self._ja("abschnitte_vorab") or not hasattr(self.aufnahme, "aktueller_lauf"):
            return
        laeuft, bloecke = self.aufnahme.aktueller_lauf()
        stopp = getattr(self, "_lauf_stopp", None) or threading.Event()

        lauf = abschnitte.Abschnittslauf(
            None, self._abschnitt_erkennen,
            laenge=lambda: ton_laenge(bloecke),
            ausschnitt=lambda von, bis=None: ton_ausschnitt(bloecke, von, bis))
        self._abschnitt_lauf = lauf
        lauf.starten(laeuft, lambda: self.modell is not None, melden=notiere,
                     stopp=stopp)

    def _vorschau_aufbereiten(self, text):
        try:
            return core.apply_name_corrections(core.strip_hallucinations(text))
        except Exception:
            return text

    def _vorschau_erkennen(self, ton, laeuft):
        if not laeuft.is_set():
            return []
        with self._modell_lock:
            modell = self.modell
            if modell is None or not laeuft.is_set():
                return []
            segmente, _ = modell.transcribe(
                ton, language=self._erkennungssprache(), beam_size=1,
                vad_filter=self._ja("vad_filter"),
                condition_on_previous_text=False)
            return [(s.start, s.end, s.text) for s in segmente]

    def nutzung_ordner(self):
        os.makedirs(NUTZUNG_ORDNER, exist_ok=True)
        return NUTZUNG_ORDNER

    def nutzung_aufraeumen(self):
        try:
            weg = nutzung.aufraeumen(NUTZUNG_ORDNER, self._zahl("nutzung_aufheben_tage", 7))
            if weg:
                notiere(f"NUTZUNG aufgeraeumt dateien={weg}")
            return weg
        except Exception as e:
            notiere(f"NUTZUNG_AUFRAEUMEN_FEHLER {type(e).__name__}")
            return 0

    def _nutzung_ablegen(self, ton, _vorschau_lauf=_AKTUELL, **felder):
        if self._zahl("nutzung_aufheben_tage", 7) <= 0:
            return None
        eintrag = {
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
            "fassung": DIKTAT_VERSION,
            "modell": self.cfg.get("modell"),
            "geraet": getattr(self, "_geraet_ist", None) or self.cfg.get("geraet"),
            "beam_size": self.cfg.get("beam_size"), "vad_filter": self.cfg.get("vad_filter"),
            "ton_s": round(len(ton) / 16000, 2) if ton is not None else 0,
        }
        lauf = getattr(self, "_vorschau_lauf", None) if _vorschau_lauf is _AKTUELL else _vorschau_lauf
        if lauf is not None:
            eintrag["vorschau_text"] = lauf.text()
            eintrag["vorschau_runden"] = lauf.runden
        eintrag.update(felder)
        try:
            basis = nutzung.ablegen(NUTZUNG_ORDNER, ton, eintrag)
            self.nutzung_aufraeumen()
            return basis
        except Exception as e:
            notiere(f"NUTZUNG_FEHLER {type(e).__name__}")
            return None

    def _verwerten(self, ton, abschnitt=None, aufnahmefehler=None, kontext=None):
        try:
            self._verwerten_kern(ton, abschnitt, aufnahmefehler, kontext)
        finally:
            if self._ist_neuestes(kontext):
                self._beschaeftigt = False
            self._zuletzt_benutzt = self._uhr()

    def _zielprogramm(self, fenster=_AKTUELL):
        if fenster is _AKTUELL:
            fenster = self.zielfenster
        try:
            if not einfuegen.fenster_lebt(fenster):
                return "", ""
            return (einfuegen.prozessname(fenster) or "",
                    einfuegen.fensterklasse(fenster) or "")
        except Exception:
            return "", ""

    def _verwerten_kern(self, ton, abschnitt=None, aufnahmefehler=None, kontext=None):
        if kontext is None:
            kontext = _DiktatKontext(nr=getattr(self, "_diktat_nr", 0),
                                     zielfenster=self.zielfenster,
                                     vorschau_lauf=getattr(self, "_vorschau_lauf", None))

        def ablegen(**felder):
            return self._nutzung_ablegen(ton, _vorschau_lauf=kontext.vorschau_lauf, **felder)

        t0 = time.monotonic()
        exe, klasse = self._zielprogramm(kontext.zielfenster)
        ziel = exe.replace(" ", "_") or "-"
        fehlertext = AUFNAHME_FEHLERTEXTE.get(aufnahmefehler) if aufnahmefehler else None
        if aufnahmefehler:
            notiere(f"AUFNAHME_ENDE {aufnahmefehler} ziel={ziel}")
            if self._ja("signalton"):
                threading.Thread(target=signal, args=(330, 250), daemon=True).start()
        if len(ton) < 16000 * 0.3:
            if fehlertext:
                self._melde(fehlertext)
                ablegen(ergebnis=aufnahmefehler, ziel_programm=exe, ziel_klasse=klasse)
                return
            notiere(f"ZU_KURZ verworfen ziel={ziel}")
            self._melde("bereit")
            return
        spitze = float(np.abs(ton).max()) if len(ton) else 0.0
        if spitze < core.STUMM_PEGEL:
            notiere(f"KEIN_TON spitze={spitze:.1e} ziel={ziel}")
            self._melde(KEIN_TON_TEXT)
            if self._ja("signalton"):
                threading.Thread(target=signal, args=(330, 250), daemon=True).start()
            ablegen(ergebnis="KEIN_TON", spitze=spitze,
                    ziel_programm=exe, ziel_klasse=klasse)
            return
        if not self._warte_auf_modell():
            notiere(f"MODELL_NICHT_BEREIT, Diktat verworfen ziel={ziel}")
            self._melde(self._modell_fehler or "Modell nicht bereit")
            ablegen(ergebnis="MODELL_NICHT_BEREIT", ziel_programm=exe, ziel_klasse=klasse)
            return
        t_vor_abschnitt = time.monotonic()
        fest, versatz = (abschnitt.ergebnis(len(ton)) if abschnitt is not None
                         else ([], 0))
        t_bereit = time.monotonic()
        roh = ""
        modell_weg = False
        try:
            with self._modell_lock:
                modell = self.modell
                if modell is None:
                    modell_weg = True
                else:
                    rest = ton[versatz:]
                    rest_text = (self._endgueltig_erkennen(rest, erster=not fest)
                                 if len(rest) >= 16000 * 0.3 else "")
                    roh = abschnitte.zusammensetzen(fest, rest_text)
        except Exception as e:
            notiere(f"ERKENNUNG_FEHLER {type(e).__name__} ziel={ziel}")
            self._melde("Fehler bei der Erkennung")
            ablegen(ergebnis=f"ERKENNUNG_FEHLER {type(e).__name__}",
                    ziel_programm=exe, ziel_klasse=klasse)
            return
        if modell_weg:
            notiere(f"MODELL_NICHT_BEREIT, Diktat verworfen ziel={ziel}")
            self._melde("Modell nicht bereit")
            ablegen(ergebnis="MODELL_NICHT_BEREIT", ziel_programm=exe, ziel_klasse=klasse)
            return

        t_erkannt = time.monotonic()
        try:
            text = core.strip_hallucinations(roh)
            text = core.apply_name_corrections(text)
            if not text and len(ton) > ZWEITVERSUCH_AB_S * 16000 and spitze >= core.STUMM_PEGEL:
                t_zweit = time.monotonic()
                roh2 = self._zweitversuch(ton)
                t_erkannt += time.monotonic() - t_zweit
                if roh2:
                    roh = roh2
                    text = core.apply_name_corrections(core.strip_hallucinations(roh2))
        except Exception as e:
            notiere(f"NACHBEARBEITUNG_FEHLER {type(e).__name__} ziel={ziel}")
            text = (roh or "").strip()
        if not text:
            notiere(f"KEIN_TEXT nach {time.monotonic() - t0:.2f}s ziel={ziel}")
            self._melde("nichts verstanden")
            ablegen(ergebnis="KEIN_TEXT", roh=roh, ziel_programm=exe, ziel_klasse=klasse)
            return

        if self._ja("korrektur_lernen"):
            self.letztes.merken(text)

        t_gefiltert = time.monotonic()
        self._reihe_warten(kontext)
        t_dran = time.monotonic()
        try:
            ergebnis = einfuegen.einfuegen(text, kontext.zielfenster)
        except Exception as e:
            notiere(f"EINFUEGEN_FEHLER {type(e).__name__} ziel={ziel}")
            ergebnis = f"FEHLER {type(e).__name__}"
        t_fertig = time.monotonic()

        if ergebnis.startswith("OK"):
            if self._ist_neuestes(kontext):
                self._melde("eingefügt")
                threading.Timer(EINGEFUEGT_ANZEIGE_S,
                                lambda: self._melde_zurueck(kontext, fehlertext or "bereit")
                                ).start()
        else:
            self._einfuegefehler_melden(ergebnis)
        self._reihe_fertig(kontext)

        gezaehlt = 0
        if self._ja("begriffe_lernen"):
            gezaehlt = begriffe_zaehlen(text, self._erlaubte_begriffe)

        lauf = kontext.vorschau_lauf
        ab_info = (f"abschnitte={len(fest)} rest={(len(ton) - versatz) / 16000:.1f}s "
                   f"abschnitt_warten={t_bereit - t_vor_abschnitt:.2f}s "
                   f"notschnitte={abschnitt.notschnitte if abschnitt else 0} "
                   + (f"abschnitt_fehler={abschnitt.fehler} " if abschnitt and abschnitt.fehler else ""))
        notiere(f"DIKTAT ergebnis={ergebnis} ziel={ziel} "
                f"vorschau={lauf.runden if lauf else 0} {ab_info}zeichen={len(text)} "
                f"begriffe={gezaehlt} ton={len(ton) / 16000:.1f}s "
                f"gesamt={t_fertig - t0:.2f}s "
                f"warten={t_bereit - t0:.2f}s erkennung={t_erkannt - t_bereit:.2f}s "
                f"filter={t_gefiltert - t_erkannt:.2f}s einfuegen={t_fertig - t_dran:.2f}s "
                f"reihe={t_dran - t_gefiltert:.2f}s "
                f"modell={self.cfg['modell']}/"
                f"{getattr(self, '_geraet_ist', None) or self.cfg['geraet']}"
                + (f" abstand={getattr(einfuegen, 'abstand_grund', None)}"
                   if isinstance(getattr(einfuegen, "abstand_grund", None), str) else ""))
        ablegen(
            ergebnis=ergebnis, roh=roh, text=text,
            ziel_programm=exe, ziel_klasse=klasse,
            abschnitte=len(fest), abschnitt_versatz_s=round(versatz / 16000, 2),
            zeiten_s={"warten": round(t_bereit - t0, 2),
                      "erkennung": round(t_erkannt - t_bereit, 2),
                      "filter": round(t_gefiltert - t_erkannt, 2),
                      "reihe": round(t_dran - t_gefiltert, 2),
                      "einfuegen": round(t_fertig - t_dran, 2)})

    def _einfuegefehler_melden(self, ergebnis):
        if (ergebnis == "ZWISCHENABLAGE_BLOCKIERT"
                and self._zahl("nutzung_aufheben_tage", 7) <= 0):
            self._melde("Zwischenablage belegt, Text nicht eingefügt und nicht gesichert")
        else:
            self._melde(_fehlertext(ergebnis))
        if ergebnis == "ZWISCHENABLAGE_BLOCKIERT" and self._ja("signalton"):
            threading.Thread(target=signal, args=(330, 250), daemon=True).start()

    def auf_lernen(self, aus_menue=False):
        if aus_menue:
            # Menuepunkt (macOS): erst nach dem Schliessen des Menues das Zielprogramm bestimmen
            threading.Thread(target=self._lernen_aus_menue, daemon=True, name="Diktatlernen").start()
            return
        ziel = einfuegen.vordergrundfenster()
        threading.Thread(target=self._lernen_ablauf, args=(ziel,), daemon=True,
                         name="Diktatlernen").start()

    def _lernen_aus_menue(self):
        time.sleep(LERNEN_MENUE_WARTEN_S)
        ziel = einfuegen.vordergrundfenster()
        eigenes = getattr(einfuegen, "ist_eigenes_programm", None)
        if ziel is None or (eigenes is not None and eigenes(ziel)):
            notiere("LERNEN markierung=KEIN_ZIEL")
            self._melde_kurz(_LERNTEXTE["KEIN_ZIEL"])
            return
        self._lernen_ablauf(ziel)

    def _lernen_ablauf(self, ziel):
        try:
            alt = self.letztes.holen()
            if not alt:
                notiere("LERNEN kein_letztes_diktat")
                self._melde_kurz(_LERNTEXTE["KEIN_DIKTAT"])
                return
            markiert, code = einfuegen.markierung_kopieren(ziel)
            if not markiert:
                notiere(f"LERNEN markierung={code}")
                self._melde_kurz(_LERNTEXTE.get(code, _LERNTEXTE["KEINE_MARKIERUNG"]))
                return
            self.lernen_auswerten(alt, markiert)
        except Exception as e:
            notiere(f"LERNEN_FEHLER {type(e).__name__}")
            self._melde_kurz("Lernen fehlgeschlagen")

    def lernen_auswerten(self, alt, markiert):
        paare, grund = lernen.korrekturpaare(alt, markiert)
        schon_da = lernen.vorhandene_muster(
            [self.korrekturdatei_fachbegriffe(), self.korrekturdatei_personennamen()],
            eingebaut=core.NAME_CORRECTIONS)
        for paar in paare:
            paar.vorhanden = paar.falsch.casefold() in schon_da
        neu = [p for p in paare if not p.vorhanden]
        notiere(f"LERNEN paare={len(paare)} neu={len(neu)} grund={grund}")
        if not neu:
            self._melde_kurz(_LERNTEXTE["ALLES_DA" if paare else grund])
            return None
        if self.zeige_fenster is not None:
            self.zeige_fenster(paare)
        return paare

    def korrekturen_uebernehmen(self, auswahl):
        from diktat_oberflaeche import ZIEL_PERSONENNAME
        fach = [(p.falsch, p.richtig) for p, ziel in auswahl if ziel != ZIEL_PERSONENNAME]
        person = [(p.falsch, p.richtig) for p, ziel in auswahl if ziel == ZIEL_PERSONENNAME]
        schon_da = lernen.vorhandene_muster(
            [self.korrekturdatei_fachbegriffe(), self.korrekturdatei_personennamen()],
            eingebaut=core.NAME_CORRECTIONS)
        eingetragen = 0
        try:
            if fach:
                neu, _ = lernen.paare_eintragen(
                    self.korrekturdatei_fachbegriffe(), fach,
                    abschnitt=lernen.ABSCHNITT_FACHBEGRIFFE,
                    erlaeuterung=lernen.ABSCHNITT_ERLAEUTERUNG, schon_da=schon_da)
                eingetragen += len(neu)
                schon_da |= {f.casefold() for f, _ in neu}
            if person:
                neu, _ = lernen.paare_eintragen(
                    self.korrekturdatei_personennamen(), person, schon_da=schon_da)
                eingetragen += len(neu)
        except (OSError, UnicodeError) as e:
            notiere(f"LERNEN_SCHREIBFEHLER {type(e).__name__}")
            self._melde_kurz("Korrekturliste konnte nicht geschrieben werden")
            return 0
        self.korrekturen_neu_laden()
        notiere(f"LERNEN eingetragen={eingetragen} fach={len(fach)} person={len(person)}")
        self._melde_kurz(f"gelernt: {eingetragen} Korrektur" + ("en" if eingetragen != 1 else ""))
        return eingetragen

    def _ruhezustand(self):
        return "bereit" if self.modell is not None or self._laedt else RUHEZUSTAND

    def _bereit_zusatz(self):
        geladen = getattr(self, "_modellname", None)
        if self.modell is not None and geladen:
            name = geladen[0]
            geraet = getattr(self, "_geraet_ist", None) or geladen[1]
        else:
            name, geraet = self._gewuenscht()
        return f" · {name} · {GERAETE.get(geraet, geraet)}"

    def _melde_kurz(self, text, sekunden=2.5):
        self._melde(text, farbe=HINWEISFARBE)

        def zurueck():
            if not getattr(self, "_beschaeftigt", False):
                self._melde(self._ruhezustand())
        threading.Timer(sekunden, zurueck).start()

    def _melde(self, text, farbe=None):
        if self.tray is None:
            return
        if getattr(self, "haken_fehlt", False) and (
                text in ("bereit", RUHEZUSTAND) or text.startswith("Modell")):
            text, farbe = HAKEN_FEHLT_TEXT, "#c92a2a"
        try:
            zusatz = self._bereit_zusatz() if text in (
                "bereit", RUHEZUSTAND) and hasattr(self, "cfg") else ""
            tipp = f"Diktat — {text}{zusatz}"
            if farbe is None:
                farbe = ZUSTANDSFARBEN.get(text)
            if farbe is None:
                farbe = "#868e96" if text.endswith("…") else "#c92a2a"
            zustellen = getattr(self, "tray_zustellen", None)
            if zustellen is not None:
                zustellen(tipp, farbe)
                return
            self.tray.setToolTip(tipp)
            self.tray.setIcon(punkt_symbol(farbe))
        except Exception:
            pass


def punkt_symbol(farbe):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
    bild = QPixmap(32, 32)
    bild.fill(Qt.transparent)
    maler = QPainter(bild)
    maler.setRenderHint(QPainter.Antialiasing)
    maler.setBrush(QBrush(QColor(farbe)))
    maler.setPen(QColor("#1b2a41"))
    maler.drawEllipse(3, 3, 26, 26)
    maler.end()
    return QIcon(bild)


RUHEZUSTAND = "bereit – Modell entladen"
HAKEN_FEHLT_TEXT = "Taste nicht belegt — bitte Diktat beenden und neu starten"
KEIN_TON_TEXT = "kein Ton vom Mikrofon — Headset aus oder stumm?"

ZUSTANDSFARBEN = {
    "bereit": "#2f9e44",
    RUHEZUSTAND: "#8ce99a",
    "hört zu …": "#e03131",
    "erkennt …": "#f59f00",
    "eingefügt": "#1a305b",
}
HINWEISFARBE = "#ae5832"

EINGEFUEGT_ANZEIGE_S = 0.8

_FEHLERTEXTE = {
    "LEER": "nichts zu übernehmen",
    "ZIEL_WEG": "Zielfenster weg — Text liegt in der Zwischenablage",
    "ZWISCHENABLAGE_BLOCKIERT": ("Zwischenablage belegt, Text nicht eingefügt — er steht "
                                 "im Menü unter „Ton und Text der letzten Diktate öffnen“"),
    "FOKUS_VERWEIGERT": "Zielfenster ließ sich nicht aktivieren",
    "TASTENDRUCK_FEHLGESCHLAGEN": "Einfügen fehlgeschlagen — bitte mit Strg+V einfügen",
}


def _fehlertext(ergebnis):
    text = _FEHLERTEXTE.get(ergebnis)
    if text is None:
        return f"Fehler: {ergebnis}"
    return text


INSTANZ_NAME = "Local\\LocalSteno.Diktat.EinzigeInstanz"
_ERROR_ALREADY_EXISTS = 183


einzige_instanz = _plattform_autostart().binde('einzige_instanz', globals())


FREIGABE_WACHE_MS = 3000
FRISCH_PRUEFEN_ALLE_S = 5.0

SATZZEICHEN_HILFE = "Gut. Dann machen wir das so, und am Ende schauen wir noch einmal drauf."


def ohne_prompt_echo(text, hilfe):
    if not text or hilfe != SATZZEICHEN_HILFE:
        return text
    return " ".join(text.replace(SATZZEICHEN_HILFE, " ").split())


def diktat_filterkette(segmente, hilfe, dauer_s):
    begriffe = hilfe if hilfe and hilfe != SATZZEICHEN_HILFE else None
    segmente = list(segmente)
    behalten = [s for s in segmente
                if core.should_keep_segment(s, initial_prompt=begriffe)]
    if len(behalten) != len(segmente):
        notiere(f"FILTER segmente_verworfen={len(segmente) - len(behalten)}")
    text = " ".join((s.text or "").strip() for s in behalten).strip()
    text = ohne_prompt_echo(text, hilfe)
    text = core.strip_hallucinations(text)
    if begriffe:
        text = core.strip_prompt_tail(text, begriffe)
    if core.ist_unmoegliches_tempo(text, dauer_s):
        notiere(f"FILTER tempo woerter={len(text.split())} dauer={dauer_s:.2f}s")
        return ""
    return core.kuerze_wortschleifen(text)


def freigabe_pruef_befehl(ausfuehrbar, skript=None, ergebnis=None):
    zusatz = ["--ergebnis", ergebnis] if ergebnis else []
    if ".app/Contents/MacOS/" in ausfuehrbar:
        buendel = ausfuehrbar.split(".app/Contents/MacOS/")[0] + ".app"
        return (["/usr/bin/open", "-n", "-W", "-g", "-j", "-a", buendel, "--args",
                 "--freigabe-pruefen"] + zusatz)
    return [ausfuehrbar, skript or os.path.abspath(__file__), "--freigabe-pruefen"] + zusatz


def freigabe_frisch_pruefen(timeout=15):
    import subprocess
    import tempfile
    fd, ergebnis = tempfile.mkstemp(prefix="diktat-freigabe-", suffix=".txt")
    os.close(fd)
    try:
        if getattr(sys, "frozen", False):
            befehl = freigabe_pruef_befehl(sys.executable, ergebnis=ergebnis)
        else:
            befehl = freigabe_pruef_befehl(sys.executable, os.path.abspath(__file__), ergebnis)
        try:
            lauf = subprocess.run(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=timeout)
        except Exception:
            return False
        try:
            with open(ergebnis, "r", encoding="utf-8") as h:
                inhalt = h.read().strip()
        except OSError:
            inhalt = ""
        if inhalt:
            return inhalt == "0"
        return befehl[0] != "/usr/bin/open" and lauf.returncode == 0
    finally:
        try:
            os.remove(ergebnis)
        except OSError:
            pass


NEUSTART_MARKER = os.path.join(_schreibordner("daten"), "neustarts.json")
NEUSTART_HOECHSTENS = 3
NEUSTART_FENSTER_S = 120.0


def neustart_erlaubt(pfad=NEUSTART_MARKER, jetzt=None, hoechstens=NEUSTART_HOECHSTENS,
                     fenster_s=NEUSTART_FENSTER_S):
    jetzt = time.time() if jetzt is None else jetzt
    zeiten = []
    try:
        with open(pfad, "r", encoding="utf-8") as h:
            roh = json.load(h)
        zeiten = [float(z) for z in roh if isinstance(z, (int, float))]
    except (OSError, ValueError, TypeError):
        zeiten = []
    zeiten = [z for z in zeiten if 0 <= jetzt - z < fenster_s]
    if len(zeiten) >= hoechstens:
        return False
    zeiten.append(jetzt)
    try:
        with open(pfad, "w", encoding="utf-8") as h:
            json.dump(zeiten, h)
    except OSError:
        pass
    return True


def selbst_neu_starten_befehl(pid=None, ausfuehrbar=None, skript=None):
    import shlex
    pid = pid or os.getpid()
    ausfuehrbar = ausfuehrbar or sys.executable
    warten = f"while kill -0 {int(pid)} 2>/dev/null; do sleep 0.2; done; "
    if ".app/Contents/MacOS/" in ausfuehrbar:
        buendel = ausfuehrbar.split(".app/Contents/MacOS/")[0] + ".app"
        return warten + "open -n " + shlex.quote(buendel)
    skript = skript or os.path.abspath(__file__)
    return warten + shlex.quote(ausfuehrbar) + " " + shlex.quote(skript) + " >/dev/null 2>&1 &"


def selbst_neu_starten(app, ende_grund=None):
    import subprocess
    if not neustart_erlaubt():
        notiere(f"NEUSTART_SCHLEIFE gestoppt: schon {NEUSTART_HOECHSTENS} Neustarts in "
                f"{int(NEUSTART_FENSTER_S)} s, Diktat bleibt stehen - bitte Diktat beenden und "
                "von Hand neu starten")
        return False
    try:
        subprocess.Popen(["/bin/sh", "-c", selbst_neu_starten_befehl()],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as fehler:
        notiere(f"NEUSTART gescheitert ({type(fehler).__name__}), bitte Diktat von Hand neu starten")
        return False
    if ende_grund is not None:
        ende_grund[0] = "Neustart nach Freigabe"
    app.quit()
    return True


ENDE_OFFEN = "ohne Menue und ohne Sitzungsende"


def sitzungsende_grund(aktuell, mac, offen=ENDE_OFFEN):
    if aktuell != offen:
        return aktuell
    if mac:
        return "macOS-Sitzungsende"
    return "Linux-Sitzungsende" if sys.platform.startswith("linux") else "Windows-Sitzungsende"


def freigabe_wache_starten(app, taste, tray, tastenname, bei_neustart=None, uhr=None):
    if not _MAC or not hasattr(taste, "freigaben_nachziehen"):
        return None
    from PySide6.QtCore import QTimer
    uhr = uhr or time.monotonic
    zeitgeber = QTimer(app)
    zeitgeber.setInterval(FREIGABE_WACHE_MS)
    zuletzt = [float("-inf")]
    gemeldet = [None]

    def frisch():
        jetzt = uhr()
        if jetzt - zuletzt[0] < FRISCH_PRUEFEN_ALLE_S:
            return False
        zuletzt[0] = jetzt
        beginn = time.monotonic()
        ergebnis = bool(freigabe_frisch_pruefen())
        if ergebnis != gemeldet[0]:
            gemeldet[0] = ergebnis
            notiere("FREIGABE_WACHE Hilfsprozess: Eingabeueberwachung "
                    + ("erteilt" if ergebnis else "fehlt")
                    + f" ({time.monotonic() - beginn:.1f} s)")
        return ergebnis

    def takt():
        try:
            stand = taste.freigaben_nachziehen(frisch_pruefen=frisch)
        except Exception as fehler:
            notiere(f"FREIGABE_WACHE Fehler {type(fehler).__name__}")
            return
        if stand == "NEUSTART":
            zeitgeber.stop()
            notiere(f"NEUSTART nach Freigabe, Diktat oeffnet sich neu (Fassung {DIKTAT_VERSION})")
            tray.setToolTip("Diktat — startet nach der Freigabe neu …")
            if bei_neustart is not None and bei_neustart() is False:
                tray.setToolTip("Diktat — Freigabe erteilt, bitte Diktat beenden und von Hand neu starten")

    zeitgeber.timeout.connect(takt)
    zeitgeber.start()
    return zeitgeber


def main():
    instanz = einzige_instanz(os.environ.get("DIKTAT_INSTANZ_NAME") or None)
    if instanz is None or instanz is False:
        notiere(f"ZWEITE INSTANZ: Diktat laeuft schon, dieser Start endet "
                f"(Fassung {DIKTAT_VERSION})")
        return 0

    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    import diktat_oberflaeche as oberflaeche

    if sys.platform.startswith('linux'):
        try:
            from plattform.autostart.linux import app_id_setzen, DIKTAT_APP_ID
            app_id_setzen(DIKTAT_APP_ID)
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    tray = QSystemTrayIcon(punkt_symbol("#868e96"))
    tray.setToolTip("Diktat — startet …")

    diktat = Diktat(tray=tray)
    anzeige = oberflaeche.TrayAnzeige(tray, punkt_symbol)
    diktat.tray_zustellen = anzeige.zeigen.emit
    menue = QMenu()
    ende_grund = [ENDE_OFFEN]

    def ueber_menue_beenden():
        ende_grund[0] = "Menue Beenden"
        app.quit()

    def sitzungsende(_manager=None):
        vorher = ende_grund[0]
        ende_grund[0] = sitzungsende_grund(ende_grund[0], _MAC, ENDE_OFFEN)
        if vorher != ENDE_OFFEN:
            return
        if _MAC:
            notiere("SITZUNGSENDE macOS beendet das Programm (Beenden, Abmelden oder Ausschalten)")
        else:
            notiere("SITZUNGSENDE " + ("Linux" if sys.platform.startswith("linux") else "Windows")
                    + " meldet Abmelden oder Herunterfahren")

    app.commitDataRequest.connect(sitzungsende)
    oberflaeche.menue_bauen(menue, diktat, beenden=ueber_menue_beenden,
                            fassung=DIKTAT_VERSION)
    tray.setContextMenu(menue)
    tray.show()
    if _MAC:
        from plattform.audio.macos import mikrofon_freigabe_sichern
        mikrofon_freigabe_sichern()

    bruecke = oberflaeche.Bruecke()
    offen = []

    def fenster_zeigen(paare):
        for alt in offen:
            alt.close()
        offen.clear()
        f = oberflaeche.KorrekturFenster(paare, on_uebernehmen=diktat.korrekturen_uebernehmen)
        f.finished.connect(lambda _: offen.remove(f) if f in offen else None)
        offen.append(f)
        f.zeigen()
    bruecke.fenster.connect(fenster_zeigen)
    diktat.zeige_fenster = bruecke.fenster.emit

    gefragt = []

    def download_fragen(name, wahl, frage):
        from PySide6.QtWidgets import QMessageBox
        if gefragt:
            return
        gefragt.append(name)
        try:
            if QMessageBox.question(None, "Diktat — Modell laden", frage) == QMessageBox.Yes:
                diktat.download_erlauben(name, wahl)
        finally:
            gefragt.clear()
    bruecke.download.connect(download_fragen)
    diktat.frage_download = bruecke.download.emit

    einblendung = vorschau.fenster_klasse()()
    bruecke.vorschau.connect(einblendung.zeigen)
    bruecke.vorschau_weg.connect(einblendung.hide)
    diktat.zeige_vorschau = bruecke.vorschau.emit
    diktat.verberge_vorschau = bruecke.vorschau_weg.emit
    diktat.nutzung_aufraeumen()

    taste = hotkey.Diktattaste(on_start=diktat.aufnahme_still_beginnen,
                               on_bestaetigt=diktat.auf_taste_bestaetigt,
                               on_stop=diktat.auf_taste_hoch,
                               on_abbruch=diktat.auf_abbruch,
                               on_lernen=diktat.auf_lernen,
                               mindestdauer_ms=diktat._zahl("mindestdauer_ms", int(VORGABEN["mindestdauer_ms"])))
    taste.on_hinweis = notiere
    taste.lernen_aktiv = diktat._ja("korrektur_lernen")
    if hasattr(taste, "hoechstdauer_s"):
        taste.hoechstdauer_s = getattr(diktat.aufnahme, "hoechstdauer_s", None)
    diktat.taste = taste
    if hasattr(taste, "taste_setzen"):
        taste.taste_setzen(diktat.cfg.get("diktattaste", "standard"))
    tastenname = diktattaste_name(getattr(taste, "wahl", "standard"))
    if not taste.start():
        notiere(f"HAKEN_FEHLGESCHLAGEN Fassung {DIKTAT_VERSION}")
        tray.setToolTip("Diktat — Taste konnte nicht belegt werden")
        diktat.haken_fehlt = True
    else:
        notiere(f"HAKEN aktiv auf der {tastenname}, Fassung {DIKTAT_VERSION}, "
                f"Modell {diktat.cfg['modell']}")

    freigabe_wache = freigabe_wache_starten(
        app, taste, tray, tastenname,
        bei_neustart=lambda: selbst_neu_starten(app, ende_grund))
    if hasattr(diktat.aufnahme, "geraetename"):
        notiere(f"MIKROFON {diktat.aufnahme.geraetename()}")
    if not core.PHONETIK_AN:
        notiere("KLANGKORREKTUR aus (TRANSKRIPT_PHONETIK=0)")
    elif core.woerterbuch() is None:
        notiere("KLANGKORREKTUR aus: kein deutsches Woerterbuch gefunden "
                + ("(Hunspell de_DE_frami, z. B. mit Homebrew hunspell)" if _MAC
                   else "(Hunspell de_DE_frami, Paket hunspell-de-de-frami)"
                   if sys.platform.startswith("linux") else "(LibreOffice de_DE_frami)"))
    else:
        notiere(f"KLANGKORREKTUR an, {len(core.phonetik_ziele())} Zielbegriffe")

    if startart(sys.argv, diktat.cfg) == "bedarf":
        notiere("MODELL laedt erst beim ersten Diktat"
                + ((" (automatischer Start)" if (_MAC or sys.platform.startswith("linux")) else " (Start mit Windows)")
                   if "--autostart" in sys.argv else ""))
        diktat._melde(RUHEZUSTAND)
    else:
        threading.Thread(target=diktat.modell_waermen, daemon=True).start()
    diktat.waechter_starten()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0, lambda: diktat._download_geklaert(*diktat._gewuenscht()))
    app.aboutToQuit.connect(lambda: notiere(f"BEENDET ({ende_grund[0]})"))
    try:
        code = app.exec()
        notiere(f"ENDE Ereignisschleife code={code}")
        return code
    finally:
        diktat._waechter_stopp.set()
        taste.stop()


ABSTURZ_PROTOKOLL = os.path.join(_schreibordner("logs"), "diktat_absturz.log")


def absturz_spuren_legen(pfad=None):
    import faulthandler
    import traceback
    pfad = pfad or ABSTURZ_PROTOKOLL
    try:
        datei = open(pfad, "a", encoding="utf-8")
        datei.write(f"\n=== Start {time.strftime('%Y-%m-%d %H:%M:%S')} Fassung {DIKTAT_VERSION} ===\n")
        datei.flush()
        faulthandler.enable(file=datei, all_threads=True)
    except Exception:
        datei = None

    def stelle(tb):
        rahmen = traceback.extract_tb(tb)[-1:] if tb else []
        return (f"{os.path.basename(rahmen[0].filename)}:{rahmen[0].lineno}"
                if rahmen else "?")

    def haupt(art, fehler, tb):
        notiere(f"ABSTURZ {art.__name__} bei {stelle(tb)}")
        sys.__excepthook__(art, fehler, tb)

    def faden(args):
        notiere(f"FADENFEHLER {args.exc_type.__name__} bei {stelle(args.exc_traceback)} "
                f"faden={getattr(args.thread, 'name', '?')}")

    sys.excepthook = haupt
    threading.excepthook = faden
    return datei


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    absturz_spuren_legen()
    sys.exit(main())
