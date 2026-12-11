"""Kern der Live-Transkription ohne Oberfläche.

Tonquellen lesen, Sprache abschnittsweise erkennen, erfundene Sätze und Echos filtern,
Protokoll schreiben, Sprecher trennen und über ein lokales Sprachmodell zusammenfassen.
Ton bleibt im Arbeitsspeicher; Ausnahmen stehen in tests/test_datenschutz.py."""
import modelle
modelle.nur_lokal_vorbereiten()
import sprache

from plattform import _absturzschutz
from plattform._weiche import aktuelle_plattform as _aktuelle_plattform
from plattform.autostart import lade as _plattform_autostart
from plattform.rechenwerk import lade as _plattform_rechenwerk
from plattform.audio import lade as _plattform_audio
from plattform.gpu import lade as _plattform_gpu
from plattform.pfade import lade as _plattform_pfade

import difflib
import functools
import hashlib
import os
import queue
import re
import threading
import time
import unicodedata
import weakref
import anwendung
import nemotron_session
from nemotron_session import nemotron_paths as nemotron_paths, nemotron_available as nemotron_available
from collections import Counter, deque
from datetime import datetime

try:
    import aufnahmepegel
except Exception:
    aufnahmepegel = None
try:
    import wiedergabesitzungen
except Exception:
    wiedergabesitzungen = None


APP_VERSION = "0.9.0"

NEMOTRON_LAEUFT_MELDUNG = 'Sprecher werden neu zugeordnet …'

register_cuda_dlls = _plattform_gpu().binde('register_cuda_dlls', globals())


register_cuda_dlls()

import numpy as np

try:
    import soxr
except ImportError:
    soxr = None

import webrtcvad
pyaudio = _plattform_audio().pyaudio_modul()


TARGET_RATE = 16000
VAD_FRAME_MS = 30
VAD_FRAME_SAMPLES = TARGET_RATE * VAD_FRAME_MS // 1000
SILENCE_TO_FLUSH_MS = 700
MIC_SILENCE_TO_FLUSH_MS = 1200
MIN_UTTERANCE_MS = 250
MAX_UTTERANCE_MS = 25000

MAX_STREAM_NEUSTARTS = 3
STREAM_NEUSTART_PAUSEN = (0.5, 1.0, 2.0)
STREAM_NEUSTART_DAUERPAUSE = 3.0
STREAM_WIEDERANLAUF_DECKEL_SEK = 300.0
STREAM_GESUND_SEK = 5.0

LIEFER_STILLSTAND_SEK = 6.0
LIEFERWACHE_TAKT_SEK = 0.5
LESE_POLL_SEK = 0.01
LESE_TEILBLOCK_SEK = 0.25
LESE_LEERLAUF_SEK = 1.0
PREROLL_FRAMES = 6
PARTIAL_INTERVAL_MS = 900
PARTIAL_MAX_MS = 8000
MIN_DIAR_MS = 1500
NEUER_SPRECHER_MIN_MS = 2500
NEUER_SPRECHER_MIN_WOERTER = 5

MIC_LABEL = "Ich"
LOOPBACK_LABEL = "Gegenüber"
STILLE_WECKEN_SEK = 0.3

MARKE_ZEIT = "⏱"
MARKE_PAUSE = "⏸"
MARKE_MINUTEN = 15
MARKE_PAUSE_SEK = 45

PAUSE_BEGINN = "\x00pause"
PAUSE_ENDE = "\x00weiter"
PAUSE_QUITTUNG_SEK = 1.0

DEFAULT_MIN_RMS = 0.008

GATE_LO_MIC = 0.002
GATE_LO_LOOPBACK = 0.004


def gate_lo(label):
    if label == LOOPBACK_LABEL:
        name, vorgabe = "TRANSKRIPT_GATE_LO_LOOPBACK", GATE_LO_LOOPBACK
    else:
        name, vorgabe = "TRANSKRIPT_GATE_LO_MIC", GATE_LO_MIC
    roh = os.environ.get(name)
    if roh:
        try:
            wert = float(roh)
        except ValueError:
            return vorgabe
        if 0.0 < wert <= 0.025:
            return wert
    return vorgabe
DEFAULT_SUMMARY_MODEL = "gemma4:12b-it-qat"
DEFAULT_SUMMARY_PROFILE_NAME = "Standard"

FRUEHERE_STANDARDMODELLE = ("ministral-3:8b-instruct-2512-q8_0", "ministral-3:8b")
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"

SUMMARY_MODEL_MAX_BYTES = 13 * 1024 ** 3

SUMMARY_KV_OVERHEAD_BYTES = 3 * 1024 ** 3

FACHBEGRIFFE_DATEI = "fachbegriffe.txt"
DEFAULT_INITIAL_PROMPT = ""


def fachbegriffe_laden(dir_path=None):
    """Eigene Begriffe des Nutzers (eine Zeile je Begriff) als Hinweis für die Erkennung."""
    try:
        with open(os.path.join(dir_path or profiles_dir(), FACHBEGRIFFE_DATEI),
                  encoding="utf-8-sig") as f:
            zeilen = [z.strip() for z in f]
    except (OSError, UnicodeError):
        return ""
    begriffe = [z for z in zeilen if z and not z.startswith("#")]
    return (", ".join(begriffe) + ".") if begriffe else ""


HALLUCINATION_MARKERS = (
    "cdc.at",
    "amara.org",
    "untertitel",
    "dank fuers zuschauen",
    "dank fürs zuschauen",
    "danke fuers zuschauen",
    "danke fürs zuschauen",
    "dank fuers zusehen",
    "dank fürs zusehen",
    "danke fuers zusehen",
    "danke fürs zusehen",
    "dank für ihre aufmerksamkeit",
    "dank fuer ihre aufmerksamkeit",
    "abonniert den kanal",
    "abonniert unseren kanal",
    "copyright wdr",
    "im auftrag des zdf",
    "im auftrag des wdr",
    "mediagroup",
    "thanks for watching",
    "thank you for watching",
    "subscribe to",
    "subtitles by",
    "subtitled by",
    "sous-titr",
    "subtítulos",
    "subtitulos",
    "sottotitoli",
    "legenda por",
    "legendas por",
    "ondertiteling",
    "tekstning",
    "subtitrare",
    "napisy",
    "titulky",
    "altyazı",
    "altyazi",
    "redaktor subtitrov",
    "субтитр",
    "продолжение следует",
    "корректор",
    "mehr informationen auf www",
    "mehr informationen unter www",
    "for more information, visit",
    "for more information visit",
    "share and subscribe",
    "like, comment",
    "gracias por su atención",
    "gracias por ver",
    "grazie per la visione",
    "merci d'avoir regardé",
    "merci de votre attention",
    "obrigado por assistir",
    "字幕",
)

HALLUCINATION_EXACT = frozenset((
    "vielen dank",
    "herzlichen dank",
    "peace",
    "alles gute",
    "bis zum nächsten mal",
    "bis zum naechsten mal",
    "musik",
    "applaus",
    "das wars für heute",
    "das wars fuer heute",
    "thank you",
    "thank you very much",
    "thanks",
    "thanks a lot",
    "goodbye",
    "bye bye",
    "see you next time",
    "the end",
    "gracias",
    "muchas gracias",
    "grazie",
    "merci",
    "obrigado",
    "спасибо",
    "ありがとうございました",
    "you",
))

FILLER_EXACT = frozenset((
    "mm-hmm", "mmhmm", "mm hmm", "mhm", "mmm", "mm",
    "hmm", "hm", "hmm hmm", "uh-huh", "uh huh", "uhhuh", "aha", "ah",
    "yeah", "yep", "yup", "uh", "um", "erm",
    "ähm", "ehm", "äh", "eh", "öhm", "hä",
))

DROP_FILLERS = False


_EXTRA_MARKERS = []


_RAND_ZEICHEN = " \t\r\n.,;:!?…¡¿\"«»„“”‘’()[]{}<>*_~/\\|+=&%#@$"


def _normalize_phrase(text):
    return _normalisiere_gemerkt(text or "")


@functools.lru_cache(maxsize=8192)
def _normalisiere_gemerkt(text):
    t = text.strip().lower()
    for ap in ("'", "’", "´", "`", "‘"):
        t = t.replace(ap, "")
    t = re.sub(r"\s+", " ", t)
    return t.strip(_RAND_ZEICHEN).strip()


@functools.lru_cache(maxsize=64)
def _prompt_normalisiert(initial_prompt):
    begriffe = {_normalize_phrase(t) for t in re.split(r"[,.:;]", initial_prompt)}
    begriffe |= {w for t in begriffe for w in t.split()}
    begriffe.discard("")
    return _normalize_phrase(initial_prompt), frozenset(begriffe)


def _ist_fremdes_zeichen(ch):
    o = ord(ch)
    return (
        0x0400 <= o <= 0x052F or
        0x0530 <= o <= 0x058F or
        0x0590 <= o <= 0x05FF or
        0x0600 <= o <= 0x06FF or
        0x0900 <= o <= 0x097F or
        0x0980 <= o <= 0x09FF or
        0x0E00 <= o <= 0x0E7F or
        0x10A0 <= o <= 0x10FF or
        0x3040 <= o <= 0x30FF or
        0x3400 <= o <= 0x4DBF or
        0x4E00 <= o <= 0x9FFF or
        0xAC00 <= o <= 0xD7AF or
        0x1100 <= o <= 0x11FF or
        0xF900 <= o <= 0xFAFF
    )


FREMD_KURZ_ZEICHEN = 40


def has_foreign_script(text, min_anteil=0.4):
    fremd = latein = 0
    for ch in (text or ""):
        if not ch.isalpha():
            continue
        if _ist_fremdes_zeichen(ch):
            fremd += 1
        else:
            latein += 1
    gesamt = fremd + latein
    if not gesamt or not fremd:
        return False
    if len((text or "").strip()) <= FREMD_KURZ_ZEICHEN:
        return True
    return (fremd / gesamt) >= min_anteil


def is_filler_phrase(text):
    return _normalize_phrase(text) in FILLER_EXACT


_MARKERS_NORM = tuple(_normalize_phrase(m) for m in HALLUCINATION_MARKERS)


NAME_CORRECTIONS = ()

_EXTRA_CORRECTIONS = []


KORREKTUR_DATEIEN = ("namenskorrekturen.txt", "personennamen.txt")


def korrektur_dir():
    return profiles_dir()


def load_name_corrections(dir_path=None):
    global _EXTRA_CORRECTIONS, CORRECTION_LOAD_WARNINGS
    d = dir_path or korrektur_dir()
    paare = []
    load_issues = []
    ziele = [r for _, r in NAME_CORRECTIONS]
    for dateiname in KORREKTUR_DATEIEN:
        try:
            with open(os.path.join(d, dateiname), "r", encoding="utf-8-sig") as f:
                for raw in f.read().splitlines():
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    falsch, _, richtig = line.partition("=")
                    falsch = unicodedata.normalize("NFC", falsch).strip()
                    richtig = unicodedata.normalize("NFC", richtig).strip()
                    if falsch and richtig:
                        paare.append((falsch, richtig))
                        if dateiname == KORREKTUR_DATEIEN[0]:
                            ziele.append(richtig)
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError):
            load_issues.append(dateiname + ":KORREKTURLISTE_UNLESBAR")
            continue
    CORRECTION_LOAD_WARNINGS = tuple(load_issues)
    _EXTRA_CORRECTIONS = paare
    _name_muster_verwerfen()
    phonetik_ziele_setzen(ziele)
    return paare


_NAME_MUSTER_CACHE = (None, (), None)


def _name_muster_verwerfen():
    global _NAME_MUSTER_CACHE
    _NAME_MUSTER_CACHE = (None, (), None)


def _name_plan():
    global _NAME_MUSTER_CACHE
    paare = tuple(NAME_CORRECTIONS) + tuple(_EXTRA_CORRECTIONS)
    schluessel, muster, suchmuster = _NAME_MUSTER_CACHE
    if schluessel is not None and schluessel == paare:
        return muster, suchmuster
    muster = []
    for falsch, richtig in paare:
        if not falsch:
            continue
        falsch = unicodedata.normalize("NFC", falsch).strip()
        if not falsch:
            continue
        vorn = r"\b" if falsch[0].isalnum() or falsch[0] == "_" else ""
        hint = r"\b" if falsch[-1].isalnum() or falsch[-1] == "_" else ""
        kern = r"\s+".join(re.escape(teil) for teil in falsch.split())
        muster.append((re.compile(vorn + kern + hint, re.I),
                       unicodedata.normalize("NFC", richtig)))
    suchmuster = (re.compile("|".join("(?:" + p.pattern + ")"
                                    for p, _ in muster), re.I)
                   if muster else None)
    stand = (paare, tuple(muster), suchmuster)
    _NAME_MUSTER_CACHE = stand
    return stand[1], stand[2]










def apply_name_corrections(text):
    if not text:
        return ""
    out = unicodedata.normalize("NFC", text)
    muster_liste, suchmuster = _name_plan()
    if suchmuster is not None and suchmuster.search(out):
        for muster, richtig in muster_liste:
            out = muster.sub(lambda _m, r=richtig: r, out)
    if PHONETIK_AN:
        out = phonetisch_korrigieren(out)
    return out


PHONETIK_AN = os.environ.get("TRANSKRIPT_PHONETIK", "1") not in ("0", "aus", "")
PHONETIK_MIN_LAENGE = 5
PHONETIK_MAX_ABSTAND = 0.34
_PHONETIK_ZIELE = []

_KP_VOKAL = set("AEIJOUYÄÖÜ")


def koelner_phonetik(wort):
    w = [c for c in wort.upper().replace("ß", "S") if c.isalpha()]
    codes = []
    for i, c in enumerate(w):
        vor = w[i - 1] if i else ""
        nach = w[i + 1] if i + 1 < len(w) else ""
        if c in _KP_VOKAL:
            k = "0"
        elif c == "H":
            k = ""
        elif c == "B":
            k = "1"
        elif c == "P":
            k = "3" if nach == "H" else "1"
        elif c in "DT":
            k = "8" if nach in ("C", "S", "Z") else "2"
        elif c in "FVW":
            k = "3"
        elif c in "GKQ":
            k = "4"
        elif c == "C":
            if i == 0:
                k = "4" if nach in tuple("AHKLOQRUX") else "8"
            elif vor in ("S", "Z"):
                k = "8"
            else:
                k = "4" if nach in tuple("AHKOQUX") else "8"
        elif c == "X":
            k = "8" if vor in ("C", "K", "Q") else "48"
        elif c == "L":
            k = "5"
        elif c in "MN":
            k = "6"
        elif c == "R":
            k = "7"
        elif c in "SZ":
            k = "8"
        else:
            k = ""
        codes.append(k)
    roh = "".join(codes)
    zus = []
    for z in roh:
        if not zus or zus[-1] != z:
            zus.append(z)
    if not zus:
        return ""
    return zus[0] + "".join(z for z in zus[1:] if z != "0")


def _levenshtein(a, b):
    if a == b:
        return 0
    vorher = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        jetzt = [i]
        for j, cb in enumerate(b, 1):
            jetzt.append(min(vorher[j] + 1, jetzt[j - 1] + 1, vorher[j - 1] + (ca != cb)))
        vorher = jetzt
    return vorher[-1]


def phonetik_ziele_setzen(begriffe):
    global _PHONETIK_ZIELE
    ziele, gesehen = [], set()
    for b in begriffe:
        b = (b or "").strip()
        if (len(b) < PHONETIK_MIN_LAENGE or " " in b or b.lower() in gesehen
                or not any(c.isalpha() for c in b)):
            continue
        gesehen.add(b.lower())
        ziele.append((b, koelner_phonetik(b), "".join(c for c in b if c.isdigit())))
    _PHONETIK_ZIELE = ziele
    return ziele


def phonetik_ziele():
    return [z for z, _, _ in _PHONETIK_ZIELE]


WOERTERBUCH_SUCHORTE = (
    r"C:\Program Files\LibreOffice\share\extensions\dict-de\de_DE_frami.dic",
    r"C:\Program Files (x86)\LibreOffice\share\extensions\dict-de\de_DE_frami.dic",
    "/usr/share/hunspell/de_DE_frami.dic",
    "/usr/lib/libreoffice/share/extensions/dict-de/de_DE_frami.dic",
)


class Woerterbuch:

    def __init__(self, dic_pfad, zusammensetzungen=True):
        self.zusammensetzungen = zusammensetzungen
        aff_pfad = dic_pfad[:-4] + ".aff"
        kodierung = "latin-1"
        with open(aff_pfad, "rb") as f:
            aff = f.read()
        m = re.search(rb"^SET\s+(\S+)", aff, re.M)
        if m:
            kodierung = m.group(1).decode("ascii", "replace")
        self.sfx, self.pfx = [], []
        for zeile in aff.decode(kodierung, "replace").splitlines():
            teile = zeile.split()
            if len(teile) >= 5 and teile[0] in ("SFX", "PFX"):
                art, flag, weg, dazu, bed = teile[:5]
                weg = "" if weg == "0" else weg
                dazu = "" if dazu == "0" else dazu.split("/")[0]
                if bed == ".":
                    muster = None
                else:
                    muster = re.compile((bed + "$") if art == "SFX" else ("^" + bed))
                (self.sfx if art == "SFX" else self.pfx).append((flag, weg, dazu, muster))
        self.staemme = {}
        with open(dic_pfad, "rb") as f:
            roh = f.read().decode(kodierung, "replace").splitlines()
        for zeile in roh[1:]:
            wort, _, flags = zeile.strip().partition("/")
            if not wort:
                continue
            k = wort.lower()
            self.staemme[k] = self.staemme.get(k, "") + flags
        self._cache = {}

    def _stamm_mit_flag(self, stamm, flag):
        flags = self.staemme.get(stamm)
        return flags is not None and (flag is None or flag in flags)

    def _einfach(self, w):
        if w in self.staemme:
            return True
        for flag, weg, dazu, muster in self.sfx:
            if dazu and not w.endswith(dazu):
                continue
            stamm = (w[:-len(dazu)] if dazu else w) + weg
            if muster is not None and not muster.search(stamm):
                continue
            if self._stamm_mit_flag(stamm, flag):
                return True
        for flag, weg, dazu, muster in self.pfx:
            if dazu and w.startswith(dazu) and len(w) > len(dazu) + 2:
                rest = weg + w[len(dazu):]
                if rest in self.staemme or self._einfach_sfx(rest):
                    return True
        return False

    def _einfach_sfx(self, w):
        for flag, weg, dazu, muster in self.sfx:
            if dazu and not w.endswith(dazu):
                continue
            stamm = (w[:-len(dazu)] if dazu else w) + weg
            if (muster is None or muster.search(stamm)) and stamm in self.staemme:
                return True
        return False

    def bekannt(self, wort, _tiefe=0):
        w = wort.lower().strip("-")
        if not w:
            return True
        if w in self._cache:
            return self._cache[w]
        ergebnis = self._einfach(w)
        if not ergebnis and "-" in w:
            ergebnis = all(self.bekannt(t, _tiefe + 1) for t in w.split("-") if t)
        if not ergebnis and self.zusammensetzungen and _tiefe < 3 and len(w) >= 8:
            for i in range(3, len(w) - 2):
                vorn, hinten = w[:i], w[i:]
                if not (self._einfach(vorn) or (vorn[-1] in "sn" and self._einfach(vorn[:-1]))
                        or (vorn.endswith("es") and self._einfach(vorn[:-2]))):
                    continue
                if self.bekannt(hinten, _tiefe + 1):
                    ergebnis = True
                    break
        self._cache[w] = ergebnis
        return ergebnis


_WOERTERBUCH = None


def woerterbuch():
    global _WOERTERBUCH
    if _WOERTERBUCH is None:
        pfade = [os.environ.get("TRANSKRIPT_WOERTERBUCH", "")] + list(WOERTERBUCH_SUCHORTE)
        _WOERTERBUCH = False
        for p in pfade:
            if p and os.path.isfile(p) and os.path.isfile(p[:-4] + ".aff"):
                try:
                    _WOERTERBUCH = Woerterbuch(p)
                except (OSError, ValueError):
                    _WOERTERBUCH = False
                break
    return _WOERTERBUCH or None


WOERTERBUCH_EN_SUCHORTE = (
    r"C:\Program Files\LibreOffice\share\extensions\dict-en\en_US.dic",
    r"C:\Program Files (x86)\LibreOffice\share\extensions\dict-en\en_US.dic",
    "/usr/share/hunspell/en_US.dic",
    "/usr/lib/libreoffice/share/extensions/dict-en/en_US.dic",
)
_WOERTERBUCH_EN = None


def woerterbuch_en():
    global _WOERTERBUCH_EN
    if _WOERTERBUCH_EN is None:
        pfade = [os.environ.get("TRANSKRIPT_WOERTERBUCH_EN", "")] + list(WOERTERBUCH_EN_SUCHORTE)
        _WOERTERBUCH_EN = False
        for p in pfade:
            if p and os.path.isfile(p) and os.path.isfile(p[:-4] + ".aff"):
                try:
                    _WOERTERBUCH_EN = Woerterbuch(p, zusammensetzungen=False)
                except (OSError, ValueError):
                    _WOERTERBUCH_EN = False
                break
    return _WOERTERBUCH_EN or None


_PHONETIK_WORT = None


def phonetisch_korrigieren(text):
    global _PHONETIK_WORT
    if not text or not _PHONETIK_ZIELE:
        return text or ""
    wb = woerterbuch()
    if wb is None:
        return text
    wb_en = woerterbuch_en()
    if _PHONETIK_WORT is None:
        _PHONETIK_WORT = re.compile(r"[A-Za-zÄÖÜäöüß][0-9A-Za-zÄÖÜäöüß]*(?:-[0-9A-Za-zÄÖÜäöüß]+)*")
    ziel_klein = {z.lower() for z, _, _ in _PHONETIK_ZIELE}

    def ersetze(m):
        wort = m.group(0)
        klein = wort.lower()
        ziffern = "".join(c for c in wort if c.isdigit())
        if (len(wort) < PHONETIK_MIN_LAENGE or klein in ziel_klein
                or not (wort[0].isupper() or ziffern)
                or (wort.isupper() and not ziffern)):
            return wort
        if wb.bekannt(wort):
            return wort
        if wb_en is not None and wb_en.bekannt(wort):
            return wort
        umlaut = re.sub("ae", "ä", re.sub("oe", "ö", re.sub("ue", "ü", wort)))
        if umlaut != wort and wb.bekannt(umlaut):
            return wort
        code = koelner_phonetik(wort)
        if not code:
            return wort
        beste, bester_wert = [], None
        for ziel, zcode, zziffern in _PHONETIK_ZIELE:
            if zziffern != ziffern:
                continue
            zk = ziel.lower()
            kuerzer = min(len(zk), len(klein))
            if klein[:kuerzer - 2] == zk[:kuerzer - 2] and kuerzer >= PHONETIK_MIN_LAENGE:
                continue
            if _levenshtein(code, zcode) > 1 or code[:1] != zcode[:1]:
                continue
            abstand = _levenshtein(klein, zk)
            if abstand / max(len(klein), len(zk)) > PHONETIK_MAX_ABSTAND:
                continue
            wert = (_levenshtein(code, zcode), abstand)
            if bester_wert is None or wert < bester_wert:
                beste, bester_wert = [ziel], wert
            elif wert == bester_wert:
                beste.append(ziel)
        if len(beste) != 1:
            return wort
        return beste[0]

    return _PHONETIK_WORT.sub(ersetze, text)




def check_summary_support(summary, protokoll_text, names=None):
    """Namen aus der eigenen Korrekturliste, die nur in der Zusammenfassung stehen."""
    if names is None:
        names = tuple(dict.fromkeys(richtig for _falsch, richtig in _EXTRA_CORRECTIONS))
    if not summary:
        return []
    quelle = protokoll_text or ""
    fehlend = []
    for name in names:
        muster = r"(?<!\w)" + re.escape(name) + r"(?:s|n|en|es)?(?!\w)"
        if re.search(muster, summary, re.I) and not re.search(muster, quelle, re.I):
            fehlend.append(name)
    return fehlend


_ZAHL = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"

_UNIT_ALIASES = {
    "%": "%", "prozent": "%",
    "€": "€", "eur": "€", "euro": "€",
    "jahr": "Jahr", "jahre": "Jahr", "jahren": "Jahr", "j": "Jahr",
    "monat": "Monat", "monate": "Monat", "monaten": "Monat",
    "woche": "Woche", "wochen": "Woche",
    "tag": "Tag", "tage": "Tag", "tagen": "Tag",
}
_NUM_UNIT_RE = None
_SPANNE_RE = None


def _zahl_zu_float(roh):
    roh = (roh or "").replace("\xa0", "").replace(" ", "")
    if "," in roh:
        roh = roh.replace(".", "").replace(",", ".")
    else:
        roh = re.sub(r"\.(?=\d{3}(?:\D|$))", "", roh)
    try:
        return float(roh)
    except ValueError:
        return None


def _spannen_paare(text):
    global _SPANNE_RE
    if _SPANNE_RE is None:
        woerter = "|".join(sorted(
            (re.escape(u) for u in _UNIT_ALIASES if u.isalpha()),
            key=len, reverse=True))
        _SPANNE_RE = re.compile(
            "(" + _ZAHL + r")\s*(?:[-–—]|bis)\s*(?:" + _ZAHL + r")"
            r"\s*(?:([%€])|(" + woerter + r")\b)", re.I)
    paare = set()
    for m in _SPANNE_RE.finditer(text or ""):
        wert = _zahl_zu_float(m.group(1))
        einheit = _UNIT_ALIASES.get((m.group(2) or m.group(3) or "").lower())
        if wert is not None and einheit:
            paare.add((wert, einheit))
    return paare


def _num_unit_pairs(text):
    global _NUM_UNIT_RE
    if _NUM_UNIT_RE is None:
        woerter = "|".join(sorted(
            (re.escape(u) for u in _UNIT_ALIASES if u.isalpha()),
            key=len, reverse=True))
        _NUM_UNIT_RE = re.compile(
            r"(\d+\.\d{2}(?!\d)|" + _ZAHL + r")\s*(?:([%€])|(" + woerter + r")\b)", re.I)
    paare = set()
    for m in _NUM_UNIT_RE.finditer(text or ""):
        wert = _zahl_zu_float(m.group(1))
        if wert is None:
            continue
        roh_einheit = m.group(2) or m.group(3) or ""
        einheit = _UNIT_ALIASES.get(roh_einheit.lower())
        if einheit:
            paare.add((wert, einheit))
    return paare | _spannen_paare(text)


_ZAHLWOERTER = {
    "null": 0, "eins": 1, "eine": 1, "einen": 1, "einem": 1, "einer": 1,
    "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "fuenf": 5, "sechs": 6,
    "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12,
    "zwoelf": 12, "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15,
    "fuenfzehn": 15, "sechzehn": 16, "siebzehn": 17, "achtzehn": 18,
    "neunzehn": 19, "zwanzig": 20, "dreißig": 30, "dreissig": 30,
    "vierzig": 40, "fünfzig": 50, "fuenfzig": 50, "sechzig": 60, "siebzig": 70,
    "achtzig": 80, "neunzig": 90, "hundert": 100, "tausend": 1000,
    "anderthalb": 1.5, "eineinhalb": 1.5, "zweieinhalb": 2.5,
    "dreieinhalb": 3.5, "viereinhalb": 4.5, "fünfeinhalb": 5.5,
    "fuenfeinhalb": 5.5, "ein halbes": 0.5, "eine halbe": 0.5, "halbes": 0.5,
    "dutzend": 12,
}
_ZAHLWORT_RE = re.compile(
    r"\b(" + "|".join(sorted((re.escape(w) for w in _ZAHLWOERTER),
                             key=len, reverse=True)) + r")\b", re.I)


def _zahlwoerter(text):
    return {float(_ZAHLWOERTER[m.group(1).lower()])
            for m in _ZAHLWORT_RE.finditer(text or "")}


_ZEITSTEMPEL_RE = re.compile(r"\[\s*\d{1,2}:\d{2}(?::\d{2})?\s*\]")
_KOPF_RE = re.compile(r"\A#\s*Gesprächsprotokoll\b.*?\n---\n", re.S)


def _belegtext(text):
    ohne_kopf = _KOPF_RE.sub(" ", text or "", count=1)
    return _ZEITSTEMPEL_RE.sub(" ", ohne_kopf)


def _alle_zahlen(text):
    werte = set()
    for roh in re.findall(_ZAHL, text or ""):
        wert = _zahl_zu_float(roh.strip().rstrip(".,"))
        if wert is not None:
            werte.add(wert)
    return werte


_KURZFORM_BEZUG_RE = re.compile(
    r"netto|brutto|euro|€|\beur\b|absicher\w*|abgesichert|einkommen|verdien\w*|"
    r"gehalt|lohn|rente\b|renten\w*|tausend|monatlich|im monat|pro monat|"
    r"jahresgehalt|summe", re.I)
_KURZFORM_FENSTER = 120
_KURZFORM_KEINE_EINHEIT = {
    "jahren", "stunden", "stunde", "minuten", "kinder", "kind", "mal", "uhr",
    "punkte", "leute", "personen", "mitarbeiter", "stück", "stueck", "grad",
    "kilo", "kg", "meter", "km", "seiten", 
}


def _kurzform_werte(gesprochen):
    text = gesprochen or ""
    kandidaten = []
    for m in re.finditer(_ZAHL, text):
        roh = m.group(0).strip()
        if "." in roh:
            continue
        try:
            wert = float(roh.replace(",", "."))
        except ValueError:
            continue
        kandidaten.append((wert, m.start(), m.end()))
    for m in _ZAHLWORT_RE.finditer(text):
        wort = m.group(1).lower()
        if wort in ("eine", "einen", "einem", "einer"):
            continue
        kandidaten.append((float(_ZAHLWOERTER[wort]), m.start(), m.end()))
    werte = set()
    for wert, beginn, ende in kandidaten:
        if not 1 <= wert < 100:
            continue
        danach = re.match(r"\s*([a-zäöüß]+|[%€])", text[ende:], re.I)
        if danach:
            wort = danach.group(1).lower()
            if wort in _UNIT_ALIASES or wort in _KURZFORM_KEINE_EINHEIT:
                continue
        dezimal = "," in text[beginn:ende]
        umfeld = text[max(0, beginn - _KURZFORM_FENSTER):ende + _KURZFORM_FENSTER]
        if not dezimal and not _KURZFORM_BEZUG_RE.search(umfeld):
            continue
        werte.add(round(wert * 1000, 2))
        if (wert == int(wert) and 10 <= wert < 100
                and re.match(r"\W{0,3}(?:\w+\W+)?(?:netto|brutto)\b",
                             text[ende:ende + 25], re.I)):
            werte.add(wert * 100)
    return werte


_PROZENT_BRUCH = (
    (re.compile(r"\bdrei\s*viertel\b", re.I), (75.0,)),
    (re.compile(r"\b(?:ein|einem|einen|eines)\s+viertel\b", re.I), (25.0,)),
    (re.compile(r"\b(?:ein|einem|einen|eines)\s+drittel\b", re.I), (33.0, 33.3, 33.33)),
    (re.compile(r"\bzwei\s*drittel\b", re.I), (66.0, 67.0, 66.7, 66.67)),
    (re.compile(r"\bhälfte\b", re.I), (50.0,)),
)


def _prozent_aus_bruechen(gesprochen):
    werte = set()
    for muster, prozente in _PROZENT_BRUCH:
        if muster.search(gesprochen or ""):
            werte.update(prozente)
    return werte


def check_summary_numbers(summary, protokoll_text):
    gesprochen = _belegtext(protokoll_text)
    protokoll_werte = _alle_zahlen(gesprochen) | _zahlwoerter(gesprochen)
    kurzform = _kurzform_werte(gesprochen)
    prozent_brueche = _prozent_aus_bruechen(gesprochen)
    fehlend = {(w, e) for w, e in _num_unit_pairs(summary)
               if w not in protokoll_werte
               and not (w >= 1000 and round(w, 2) in kurzform)
               and not (e == "%" and round(w, 2) in prozent_brueche)}

    def fmt(wert, einheit):
        zahl = f"{wert:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{zahl} {einheit}"
    return sorted((fmt(w, e) for w, e in fehlend), key=str)


_DATUM_RE = re.compile(
    r"(?<![\d.,])(\d{1,2})\.\s?(\d{1,2})\.(?:\s?((?:19|20)?\d{2}))?(?![\d,])")
_MONATSLAENGE = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


VERLAUF_MIN_WOERTER = 3
VERLAUF_MIN_ANTEIL = 0.5
_VERLAUF_EINTRAG = re.compile(r"^\s*[-•*]\s*(?:\*\*)?\[(\d{1,2}:\d{2})\](?:\*\*)?\s*(.+)$")
_VERLAUF_FUELLWOERTER = frozenset(
    "aber alles allem andere anderen auch bitte damit danach dann darauf darueber "
    "darüber dass derzeit diese dieser dieses durch eigene einem einen einer eines "
    "etwas gegenueber gegenüber haben hatte hatten hinweis immer jetzt kann keine "
    "koennen können kunde kunden noch nicht oder ohne schon sehr seine sollen soll "
    "sowie thema ueber über unter weil weiter welche werden wieder wird wurde wurden "
    "zudem zwischen angaben berater erklaert erklärt erwaehnt erwähnt besprochen "
    "gespraech gespräch spricht sprach fragt fragte nennt nannte".split())


def _verlauf_stamm(wort):
    return wort[:5]


def check_verlauf_support(summary, protokoll_text):
    if not summary or VERLAUF_UEBERSCHRIFT not in summary:
        return []
    belegt = {_verlauf_stamm(w) for w in re.findall(r"[a-zäöüß]{5,}", (protokoll_text or "").lower())}
    teil = summary.split(VERLAUF_UEBERSCHRIFT, 1)[1]
    funde = []
    for zeile in teil.splitlines():
        m = _VERLAUF_EINTRAG.match(zeile)
        if not m:
            continue
        woerter = [w for w in re.findall(r"[a-zäöüß]{5,}", m.group(2).lower())
                   if w not in _VERLAUF_FUELLWOERTER]
        if len(woerter) < VERLAUF_MIN_WOERTER:
            continue
        anteil = sum(_verlauf_stamm(w) in belegt for w in woerter) / len(woerter)
        if anteil < VERLAUF_MIN_ANTEIL:
            anfang = " ".join(m.group(2).split()[:6])
            funde.append(f"[{m.group(1)}] {anfang} …")
    return funde


APPLE_KI_PRUEFHINWEIS = (
    "⚠ KI-ZUSAMMENFASSUNG PRÜFEN: Erstellt von der eingebauten Mac-KI (Apple "
    "Intelligence). Sie hat im Test einen Satz erfunden, der im Gespräch nicht "
    "vorkam — jede Aussage vor der Weitergabe gegen das Protokoll prüfen.")


def check_summary_dates(summary):
    fehlend = []
    for m in _DATUM_RE.finditer(summary or ""):
        tag, monat = int(m.group(1)), int(m.group(2))
        if not (1 <= tag <= 31 and 1 <= monat <= 12):
            continue
        laenge = _MONATSLAENGE[monat - 1]
        jahr_roh = m.group(3)
        if monat == 2 and jahr_roh:
            jahr = int(jahr_roh) + (2000 if len(jahr_roh) == 2 else 0)
            schalt = jahr % 4 == 0 and (jahr % 100 != 0 or jahr % 400 == 0)
            laenge = 29 if schalt else 28
        if tag > laenge:
            fehlend.append(m.group(0).strip())
    return sorted(set(fehlend))


_JAHR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_JAHR_MIT_EINHEIT_RE = re.compile(
    r"\b(?:19|20)\d{2}\s*(?:[%€]|eur|euro|prozent)\b", re.I)


def check_summary_years(summary, protokoll_text):
    gesprochen = _belegtext(protokoll_text)
    basis = _bezugsjahr(protokoll_text)
    relativ = _relative_jahre(gesprochen, basis) | {basis}
    fehlend = []
    for m in _JAHR_RE.finditer(summary or ""):
        jahr = m.group(1)
        if _JAHR_MIT_EINHEIT_RE.match(summary, m.start()):
            continue
        if re.search(r"\b" + jahr + r"\b", gesprochen):
            continue
        if re.search(r"\b" + jahr[2:] + r"\b", gesprochen):
            continue
        if int(jahr) in relativ:
            continue
        fehlend.append(jahr)
    return sorted(set(fehlend))


_RELATIV_RE = re.compile(
    r"\b(diese[sm]|letzte[sn]|vorletzte[sn]|nächste[sn]|naechste[sn]|"
    r"übernächste[sn]|uebernaechste[sn]|kommende[sn]|vergangene[sn])\s+jahr", re.I)
_VOR_N_JAHREN_RE = re.compile(r"\bvor\s+(\d{1,2}|\w+)\s+jahren\b", re.I)
_IN_N_JAHREN_RE = re.compile(r"\bin\s+(\d{1,2}|\w+)\s+jahren\b", re.I)
_RELATIV_VERSATZ = {
    "diesem": 0, "dieses": 0, "letzten": -1, "letztes": -1,
    "vergangenen": -1, "vergangenes": -1, "vorletzten": -2, "vorletztes": -2,
    "nächsten": 1, "nächstes": 1, "naechsten": 1, "naechstes": 1,
    "kommenden": 1, "kommendes": 1, "übernächsten": 2, "übernächstes": 2,
    "uebernaechsten": 2, "uebernaechstes": 2,
}


def _bezugsjahr(protokoll_text):
    kopf = re.search(r"\b(20\d{2})-\d{2}-\d{2}\b", protokoll_text or "")
    if kopf:
        return int(kopf.group(1))
    return datetime.now().year


def _relative_jahre(protokoll_text, basis=None):
    if basis is None:
        basis = _bezugsjahr(protokoll_text)
    jahre = set()
    for m in _RELATIV_RE.finditer(protokoll_text or ""):
        versatz = _RELATIV_VERSATZ.get(m.group(1).lower())
        if versatz is not None:
            jahre.add(basis + versatz)
    for regex, richtung in ((_VOR_N_JAHREN_RE, -1), (_IN_N_JAHREN_RE, 1)):
        for m in regex.finditer(protokoll_text or ""):
            roh = m.group(1).lower()
            n = _ZAHLWOERTER.get(roh)
            if n is None:
                try:
                    n = float(roh)
                except ValueError:
                    continue
            jahre.add(basis + richtung * int(n))
    return jahre


def _vergleichstext(text):
    return " ".join(re.findall(r"\w+", (text or "").casefold(), flags=re.UNICODE))


def _textaehnlichkeit(left, right):
    a, b = _vergleichstext(left), _vergleichstext(right)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _verteilte_asr_variante(left, right):
    left_tokens = _vergleichstext(left).split()
    right_tokens = _vergleichstext(right).split()
    if min(len(left_tokens), len(right_tokens)) < 20:
        return False
    opcodes = difflib.SequenceMatcher(None, left_tokens, right_tokens).get_opcodes()
    replacements = sum(1 for tag, *_ in opcodes if tag == "replace")
    insertions = sum(1 for tag, *_ in opcodes if tag == "insert")
    deletions = sum(1 for tag, *_ in opcodes if tag == "delete")
    return (
        _textaehnlichkeit(left, right) >= 0.95
        and replacements >= 4
        and deletions >= 2
        and insertions == 0
        and left_tokens[-5:] == right_tokens[-5:]
    )


def _wortfolge_enthalten(teil, ganz):
    if not teil or not ganz:
        return False
    return f" {teil} " in f" {ganz} "


def classify_prompt_context_candidate(observed_text, independent_text, dynamic_prompt):
    observed = _vergleichstext(observed_text)
    independent = _vergleichstext(independent_text)
    prompt = _vergleichstext(dynamic_prompt)
    if not observed or not prompt:
        return "KEEP"
    observed_tokens = set(observed.split())
    prompt_tokens = set(prompt.split())
    prompt_coverage = (len(observed_tokens & prompt_tokens) / len(observed_tokens)
                       if observed_tokens else 0.0)
    prompt_match = (_wortfolge_enthalten(observed, prompt)
                    or prompt_coverage >= 0.90)
    if not prompt_match:
        return "KEEP"
    if not independent:
        return "UNCLEAR"
    if _textaehnlichkeit(observed, independent) < 0.65:
        return "DROP_ECHO"
    return "KEEP"


_VERNEINUNGEN = frozenset((
    "nicht", "nichts", "kein", "keine", "keinem", "keinen", "keiner", "keines",
    "keinesfalls", "keineswegs", "nie", "niemals", "niemand", "niemanden",
    "niemandem", "nirgends", "nirgendwo", "nein", "ohne", "weder",
))
_SACHKERN_ARTIKEL = frozenset(("ein", "eine", "einen", "einem", "einer", "eines", "einmal"))
_SACHKERN_KLEIN = {
    "ein": 1, "eins": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4, "fuenf": 5,
    "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11,
    "zwoelf": 12, "dreizehn": 13, "vierzehn": 14, "fuenfzehn": 15, "sechzehn": 16,
    "siebzehn": 17, "achtzehn": 18, "neunzehn": 19}
_SACHKERN_ZEHNER = {
    "zwanzig": 20, "dreissig": 30, "vierzig": 40, "fuenfzig": 50, "sechzig": 60,
    "siebzig": 70, "achtzig": 80, "neunzig": 90}
_SACHKERN_BRUCH = {"halb": 0.5, "halbe": 0.5, "halben": 0.5, "halber": 0.5,
                   "drittel": 1 / 3, "viertel": 0.25, "dreiviertel": 0.75,
                   "fuenftel": 0.2, "sechstel": 1 / 6, "siebtel": 1 / 7, "achtel": 0.125,
                   "neuntel": 1 / 9, "zehntel": 0.1, "zwanzigstel": 0.05,
                   "hundertstel": 0.01, "tausendstel": 0.001}
_SACHKERN_ORDNUNG_RE = re.compile(r"(\w*?)(dritt|siebt|acht)(?:e|en|er|es|em|ens)")
_SACHKERN_UNREGELMAESSIG = {"dritt": 3, "siebt": 7, "acht": 8}
_SACHKERN_ENDUNG_RE = re.compile(r"(\w+)t(?:e|en|er|es|em|ens)")
_SACHKERN_ERSTE_RE = re.compile(r"(?:(\w*)und)?erst(?:e|en|er|es|em|ens)")
_SACHKERN_ERSTE_ZIFFER_RE = re.compile(r"\.\s+[^\W\d_]")
_SACHKERN_ACHTE_RE = re.compile(r"acht(?:e|en|er|es|em)")
_SACHKERN_VORWORT = frozenset((
    "der", "die", "das", "dem", "den", "des", "am", "im", "vom", "zum", "zur", "beim",
    "jede", "jeder", "jedes", "jeden", "jedem", "alle", "ihre", "seine", "meine",
    "unsere", "diese", "dieser", "dieses", "diesem", "diesen", "nächste"))
_SACHKERN_ZIFFERN_RE = re.compile(r"\d{1,3}(?: \d{3})+(?:,\d+)?|\d+(?:[.,]\d+)*")


def _ziffern_wert(z):
    z = z.replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", z):
        z = z.replace(".", "")
    try:
        return float(z.replace(",", "."))
    except ValueError:
        return z


def _bis_99(w):
    if w in _SACHKERN_KLEIN:
        return _SACHKERN_KLEIN[w]
    if w in _SACHKERN_ZEHNER:
        return _SACHKERN_ZEHNER[w]
    einer, trenner, zehner = w.partition("und")
    if trenner and zehner in _SACHKERN_ZEHNER and _SACHKERN_KLEIN.get(einer, 99) < 10:
        return _SACHKERN_KLEIN[einer] + _SACHKERN_ZEHNER[zehner]
    return None


def _zusammengesetzt(w, wort, faktor, teil):
    links, _, rechts = w.partition(wort)
    if rechts.startswith("und"):
        rechts = rechts[3:]
    links = teil(links) if links else 1
    rechts = teil(rechts) if rechts else 0
    if links is None or rechts is None:
        return None
    return links * faktor + rechts


def _bis_999(w):
    return _zusammengesetzt(w, "hundert", 100, _bis_99) if "hundert" in w else _bis_99(w)


def _grundzahl(w):
    return _zusammengesetzt(w, "tausend", 1000, _bis_999) if "tausend" in w else _bis_999(w)


def _zahlwort_wert(wort):
    w = wort.replace("ß", "ss").replace("ü", "ue").replace("ö", "oe")
    if w in _SACHKERN_BRUCH:
        return _SACHKERN_BRUCH[w]
    if w.endswith("mal") and len(w) > 3:
        w = w[:-3]
    if w.endswith("einhalb") and len(w) > 7:
        grund = _grundzahl(w[:-7])
        return None if grund is None else grund + 0.5
    grund = _grundzahl(w)
    if grund is not None:
        return grund
    if re.fullmatch(r"(?:hundert|tausend)(?:e|en|er)", w):
        return 100 if w.startswith("h") else 1000
    treffer = _SACHKERN_ORDNUNG_RE.fullmatch(w)
    if treffer:
        vorne = _grundzahl(treffer.group(1)) if treffer.group(1) else 0
        if vorne is not None and (not vorne or vorne >= 100):
            return vorne + _SACHKERN_UNREGELMAESSIG[treffer.group(2)]
    treffer = _SACHKERN_ENDUNG_RE.fullmatch(w)
    if not treffer:
        return None
    stamm = treffer.group(1)
    grund = _grundzahl(stamm)
    if grund is None and stamm.endswith("s"):
        grund = _grundzahl(stamm[:-1])
        grund = grund if grund is not None and grund >= 20 else None
    return None if grund == 1 else grund




def _sachkern_teile(text):
    text = text or ""
    kern = []
    einsen = Counter()
    for z in _SACHKERN_ZIFFERN_RE.finditer(text):
        wert = _ziffern_wert(z.group())
        if wert == 1.0:
            einsen["punkt" if _SACHKERN_ERSTE_ZIFFER_RE.match(text, z.end()) else "grund"] += 1
        kern.append(str(wert))
    vorher = ""
    for wort in re.findall(r"[^\W\d_]+", (text or "").lower()):
        vorwort, vorher = vorher, wort
        if wort in _VERNEINUNGEN:
            kern.append("kein" if wort.startswith("kein") else wort)
        elif wort in _SACHKERN_ARTIKEL:
            continue
        elif wort in ("million", "millionen", "mio"):
            kern.append("million")
        elif wort in ("milliarde", "milliarden", "mrd"):
            kern.append("milliarde")
        elif (erste := _SACHKERN_ERSTE_RE.fullmatch(wort)):
            vorne = erste.group(1)
            if vorne is None:
                kern.append(str(1.0))
                einsen["erste"] += 1
            else:
                grund = _grundzahl(vorne.replace("ß", "ss").replace("ü", "ue").replace("ö", "oe"))
                if grund is not None:
                    kern.append(str(float(grund + 1)))
        elif _SACHKERN_ACHTE_RE.fullmatch(wort) and vorwort not in _SACHKERN_VORWORT:
            continue
        else:
            wert = _ZAHLWOERTER.get(wort)
            wert = _zahlwort_wert(wort) if wert is None else wert
            if wert is not None:
                kern.append(str(float(wert)))
                if float(wert) == 1.0:
                    einsen["grund"] += 1
    return sorted(kern), einsen


def _artikel_zahl(text):
    return sum(w in _SACHKERN_ARTIKEL for w in re.findall(r"[^\W\d_]+", (text or "").lower()))


def _sachkern_weicht_ab(erster, zweiter):
    (kern_a, einsen_a), (kern_b, einsen_b) = _sachkern_teile(erster), _sachkern_teile(zweiter)
    eins = str(1.0)
    a = Counter(w for w in kern_a if w != eins)
    b = Counter(w for w in kern_b if w != eins)
    if a != b:
        return True
    artikel_a, artikel_b = _artikel_zahl(erster), _artikel_zahl(zweiter)
    ea, ga, pa = einsen_a["erste"], einsen_a["grund"], einsen_a["punkt"]
    eb, gb, pb = einsen_b["erste"], einsen_b["grund"], einsen_b["punkt"]
    gleich = min(ea, eb); ea, eb = ea - gleich, eb - gleich
    gleich = min(ga, gb); ga, gb = ga - gleich, gb - gleich
    gleich = min(ea, pb); ea, pb = ea - gleich, pb - gleich
    gleich = min(eb, pa); eb, pa = eb - gleich, pa - gleich
    if ea or eb:
        return True
    ga -= min(ga, max(0, artikel_b - artikel_a))
    gb -= min(gb, max(0, artikel_a - artikel_b))
    gleich = min(ga, pb); ga, pb = ga - gleich, pb - gleich
    gleich = min(gb, pa); gb, pa = gb - gleich, pa - gleich
    return bool(ga or gb or pa != pb)


RUECKMELDE_ZUSTIMMUNG = frozenset(("ja", "jaja", "jo", "joa", "jep", "genau", "mhm", "mmh"))
RUECKMELDE_QUITTUNG = frozenset(("okay", "ok", "okey", "aha", "achso"))
RUECKMELDE_ZOEGERN = frozenset(("äh", "ähm", "öhm", "hm", "hmm", "mm"))
RUECKMELDE_WOERTER = RUECKMELDE_ZUSTIMMUNG | RUECKMELDE_QUITTUNG | RUECKMELDE_ZOEGERN
_RUECKMELDE_NEIN_LAUT = re.compile(r"\b(?:h?m+h?-h?m+h?|hmhm|mhmh|hm+[\s,]+hm+)\b", re.I)
RUECKMELDUNG_OHNE_KONTROLLE_MAX_WOERTER = 2


def _rueckmelde_klassen(woerter):
    return frozenset(name for name, gruppe in (("zustimmung", RUECKMELDE_ZUSTIMMUNG),
                                               ("quittung", RUECKMELDE_QUITTUNG))
                     if any(w in gruppe for w in woerter))


def _nur_fuelllaut(woerter):
    return bool(woerter) and all(w in RUECKMELDE_ZOEGERN for w in woerter)


def _abweichung_nur_rueckmeldung(observed_text, independent_text):
    links = _vergleichstext(observed_text).split()
    rechts = _vergleichstext(independent_text).split()
    if not links or not rechts:
        return False
    if _rueckmelde_klassen(links) != _rueckmelde_klassen(rechts):
        return False
    if any(w in _VERNEINUNGEN for w in links + rechts):
        return False
    if (_RUECKMELDE_NEIN_LAUT.search(observed_text or "")
            or _RUECKMELDE_NEIN_LAUT.search(independent_text or "")):
        return False
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, links, rechts).get_opcodes():
        if tag == "equal":
            continue
        if not all(w in RUECKMELDE_WOERTER for w in links[i1:i2] + rechts[j1:j2]):
            return False
    return not _sachkern_weicht_ab(observed_text, independent_text)


def _hat_wortinhalt(text):
    """True, wenn `text` mindestens einen Buchstaben oder eine Ziffer enthält."""
    return bool(re.search(r"[^\W_]", text or "", flags=re.UNICODE))


def _zahlen_tokens(text):
    """Liefert (start, end, rohtext, wert_schluessel, ist_ordnungs_eins) in Lesereihenfolge."""
    text = text or ""
    tokens = []
    for m in _SACHKERN_ZIFFERN_RE.finditer(text):
        wert = _ziffern_wert(m.group())
        ist_ord_eins = (
            wert == 1.0 and bool(_SACHKERN_ERSTE_ZIFFER_RE.match(text, m.end()))
        )
        tokens.append((m.start(), m.end(), m.group(), str(wert), ist_ord_eins))
    vorher = ""
    for m in re.finditer(r"[^\W\d_]+", text):
        raw = m.group()
        wort = raw.lower()
        vorwort, vorher = vorher, wort
        if wort in _VERNEINUNGEN or wort in _SACHKERN_ARTIKEL:
            continue
        if wort in ("million", "millionen", "mio"):
            tokens.append((m.start(), m.end(), raw, "million", False))
        elif wort in ("milliarde", "milliarden", "mrd"):
            tokens.append((m.start(), m.end(), raw, "milliarde", False))
        elif (erste := _SACHKERN_ERSTE_RE.fullmatch(wort)):
            vorne = erste.group(1)
            if vorne is None:
                tokens.append((m.start(), m.end(), raw, str(1.0), True))
            else:
                grund = _grundzahl(
                    vorne.replace("ß", "ss").replace("ü", "ue").replace("ö", "oe"))
                if grund is not None:
                    tokens.append((m.start(), m.end(), raw, str(float(grund + 1)), False))
        elif _SACHKERN_ACHTE_RE.fullmatch(wort) and vorwort not in _SACHKERN_VORWORT:
            continue
        else:
            wert = _ZAHLWOERTER.get(wort)
            wert = _zahlwort_wert(wort) if wert is None else wert
            if wert is not None:
                tokens.append((m.start(), m.end(), raw, str(float(wert)), False))
    tokens.sort(key=lambda t: t[0])
    return tokens


def _zahlen_abweichung_ergaenzen(observed, independent, oder_wort="oder"):
    """Zeigt bei Zahlenabweichung beide Lesarten knapp nebeneinander an."""
    obs_toks = _zahlen_tokens(observed)
    if not obs_toks:
        return independent
    ind_toks = _zahlen_tokens(independent)
    obs_vals = [t[3] for t in obs_toks]
    ind_vals = [t[3] for t in ind_toks]
    if Counter(obs_vals) == Counter(ind_vals):
        return independent
    artikel_ueberschuss = max(0, _artikel_zahl(independent) - _artikel_zahl(observed))
    einfuegungen = {}
    anhang = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, obs_vals, ind_vals).get_opcodes():
        if tag == "equal" or tag == "insert":
            continue
        if tag == "replace":
            obs_slice = obs_toks[i1:i2]
            ind_slice = ind_toks[j1:j2]
            paar_n = min(len(obs_slice), len(ind_slice))
            for k in range(paar_n):
                ot, it = obs_slice[k], ind_slice[k]
                if ot[3] != it[3] and ot[2].casefold() != it[2].casefold():
                    einfuegungen[j1 + k] = ot[2]
            rest = obs_slice[paar_n:]
        else:
            rest = obs_toks[i1:i2]
        for ot in rest:
            if ot[3] == "1.0" and not ot[4] and artikel_ueberschuss > 0:
                artikel_ueberschuss -= 1
                continue
            if ot[3] not in ind_vals and ot[2] not in anhang:
                anhang.append(ot[2])
    if not einfuegungen and not anhang:
        return independent
    teile = []
    pos = 0
    for idx, (_start, end, _raw, _val, _ord1) in enumerate(ind_toks):
        if idx in einfuegungen:
            teile.append(independent[pos:end])
            teile.append(f" [{oder_wort} {einfuegungen[idx]}]")
            pos = end
    teile.append(independent[pos:])
    ergebnis = "".join(teile)
    if anhang:
        ergebnis = f"{ergebnis} [{oder_wort} {', '.join(anhang)}]"
    return ergebnis


def reconcile_audio_candidate(observed_text, independent_text):
    observed = (observed_text or "").strip()
    independent = (independent_text or "").strip()
    obs_norm = _vergleichstext(observed) if _hat_wortinhalt(observed) else ""
    ind_norm = _vergleichstext(independent) if _hat_wortinhalt(independent) else ""
    if not obs_norm and not ind_norm:
        return {"decision": "KEEP", "text": ""}
    if obs_norm == ind_norm:
        return {"decision": "KEEP", "text": observed}
    if not ind_norm:
        woerter = obs_norm.split()
        if (_nur_fuelllaut(woerter)
                and len(woerter) <= RUECKMELDUNG_OHNE_KONTROLLE_MAX_WOERTER
                and not _RUECKMELDE_NEIN_LAUT.search(observed)):
            return {"decision": "KEEP", "text": observed}
        marked = (observed + " (unklar)").strip()
        return {"decision": "MARK_UNCLEAR", "text": marked}
    if bool(_RUECKMELDE_NEIN_LAUT.search(observed)) != bool(
            _RUECKMELDE_NEIN_LAUT.search(independent)):
        text = _zahlen_abweichung_ergaenzen(observed, independent)
        return {"decision": "MARK_UNCLEAR", "text": text + " (unklar)"}
    if _abweichung_nur_rueckmeldung(observed, independent):
        return {"decision": "USE_CONTROL", "text": independent}
    if _textaehnlichkeit(observed, independent) >= 0.55:
        if _sachkern_weicht_ab(observed, independent):
            text = _zahlen_abweichung_ergaenzen(observed, independent)
            return {"decision": "MARK_UNCLEAR", "text": text + " (unklar)"}
        return {"decision": "USE_CONTROL", "text": independent}
    text = _zahlen_abweichung_ergaenzen(observed, independent)
    return {"decision": "MARK_UNCLEAR", "text": text + " (unklar)"}


KONTEXT_ECHO_ERSATZ_MIN_WOERTER = 3
KONTEXT_ECHO_ERSETZT_HINWEIS = "Kontext-Echo ersetzt durch Kontrolle ohne Rückblick"

RETTUNG_MIN_PEAK = 0.04
RETTUNG_MIN_DAUER_S = 1.5
RETTUNG_HINWEIS = "Floskel ersetzt durch Kontrolle ohne Rückblick"
RETTUNG_RETRY_MIN_DAUER_S = 3.0
RETTUNG_STILLE_POLSTER_S = 0.3
RETTUNG_RETRY_TEMPERATUREN = (0.2, 0.4)
RETTUNG_RETRY_HINWEIS = "Leeres Ergebnis bei lautem Audio ohne VAD gerettet"


def kontext_echo_ersatz(independent_text, min_woerter=KONTEXT_ECHO_ERSATZ_MIN_WOERTER):
    text = (independent_text or "").strip()
    if len(_vergleichstext(text).split()) < int(min_woerter):
        return ""
    return text


KONTEXT_ECHO_KURZ_MAX_WOERTER = 3
KONTEXT_ECHO_KURZ_HINWEIS = "Kurze Äußerung trotz Kontext-Echo behalten"


def kurzes_kontext_echo_behalten(observed_text, independent_text,
                                 max_woerter=KONTEXT_ECHO_KURZ_MAX_WOERTER):
    beobachtet = _vergleichstext(observed_text).split()
    kontrolle_text = (independent_text or "").strip()
    kontrolle = _vergleichstext(kontrolle_text).split()
    if not beobachtet or not kontrolle or len(beobachtet) > int(max_woerter):
        return ""
    if set(beobachtet) <= set(kontrolle):
        return kontrolle_text
    if _abweichung_nur_rueckmeldung(observed_text, kontrolle_text):
        return kontrolle_text
    return kontrolle_text + " (unklar)"


def process_transcription_candidate(observed_text, independent_text, dynamic_prompt):
    echo_decision = classify_prompt_context_candidate(
        observed_text, independent_text, dynamic_prompt)
    if echo_decision == "DROP_ECHO":
        return {"decision": echo_decision, "text": ""}
    obs_norm = _vergleichstext(observed_text) if _hat_wortinhalt(observed_text) else ""
    if (echo_decision == "KEEP" and dynamic_prompt and obs_norm
            and _textaehnlichkeit(observed_text, independent_text) >= 0.90
            and obs_norm in _vergleichstext(dynamic_prompt)):
        return {"decision": echo_decision, "text": (observed_text or "").strip()}
    if echo_decision == "KEEP" and _verteilte_asr_variante(
            observed_text, independent_text):
        return {"decision": echo_decision, "text": (observed_text or "").strip()}
    lexical_result = reconcile_audio_candidate(observed_text, independent_text)
    return lexical_result


def _enthaelt(text, pattern):
    plain = re.sub(r"[*_`~]", "", text or "")
    return re.search(pattern, plain, re.I | re.S) is not None


def _asserts_agreement(text):
    value = re.sub(r"[*_#]", "", text or "")
    patterns = (r"\bvereinbart(?:e[rmns]?|en|em)?\b", r"\bagreed\b",
                r"\bvereinbarung(?:en)?\s+(?:ist|sind|wurde|wurden)\s+(?:verbindlich\s+)?(?:getroffen|bestätigt|geschlossen)\b")
    for match in (m for pattern in patterns for m in re.finditer(pattern, value, re.I)):
        before = re.split(r"[.!;\n]", value[:match.start()])[-1][-200:]
        after = value[match.end():match.end() + 40]
        item = r"(?:(?:neu\w*|weiter\w*|zus[aä]tzlich\w*)\s+)?(?:Zahlen|Auftr[aä]ge|Zusagen|Vereinbarungen|Absprachen)"
        negative_list = r"\bkeine\s+" + item + r"(?:(?:,\s*|\s+(?:und|oder)\s+)" + item + r")*"
        ending = r"\s+(?:(?:werden|wurden|sind|waren)\s+)?(?:(?:hier|dort|heute|jetzt|an dieser Stelle)\s+)?$"
        if re.search(negative_list + ending, before, re.I):
            continue
        if re.search(r"\b(?:nicht|nichts|nie|niemals|niemand|keinerlei|kein(?:e|en|er|em|es)?"
                     r"|not|no|never|nothing|nobody|\w+n't)\s+(?:\w+\s+){0,4}$", before, re.I):
            continue
        if re.match(r"\s+(?:(?:ist|wurde|wird|war)\s+)?(?:noch\s+)?nicht\b", after, re.I):
            continue
        if re.match(r"\s+(?:upon\s+)?(?:yet\b|\?)", after, re.I):
            continue
        if '?' in re.split(r'[.!;\n]', after, maxsplit=1)[0]:
            continue
        return True
    return False


_VERNEINUNG_VOR = (r"\b(?:nicht(?!\s+nur\b)|nichts|nie|niemals|keinerlei|kein(?:e|en|er|em|es)?"
                   r"|not|no|never|nothing|nobody|neither|nor|\w+n't)\s+(?:\w+\s+){0,4}$")


def _asserts_state(text, pattern, pending=False):
    value = re.sub(r"[*_#]", "", text or "")
    for match in re.finditer(pattern, value, re.I):
        before = re.split(r"[.!;\n]", value[:match.start()])[-1][-70:]
        after = re.split(r"[.!;\n]", value[match.end():], maxsplit=1)[0][:70]
        if re.search(_VERNEINUNG_VOR, before, re.I):
            continue
        if re.match(r"\s+(?:(?:ist|sind|wurde|wurden|wird|war|liegt|liegen)\s+)?(?:(?:noch|jedoch|derzeit|aktuell|bisher)\s+){0,3}(?:nicht|kein(?:e|en|er|em|es)?)\b", after, re.I):
            continue
        if re.match(r"\s+(?:(?:is|are|was|were|has|have)\s+)?(?:(?:still|yet|currently)\s+){0,2}(?:not|no)\b", after, re.I):
            continue
        if '?' in after:
            continue
        if pending:
            if re.match(r"\s+(?:(?:steht|ist|wurde|wird|liegt)\s+)?(?:(?:noch|nur|bisher|derzeit)\s+){0,3}(?:aus|offen|ausstehend|beantragt|abzuwarten|abwarten|geprueft|geprüft|in\s+Pruefung|in\s+Prüfung)\b", after, re.I):
                continue
            if re.search(r"\b(?:beantrag\w*|abwarten|warten|wenn|falls|ob|sobald)\s+(?:\w+\s+){0,4}$", before, re.I):
                continue
            if re.match(r"\s+(?:(?:is|are|was|were)\s+)?(?:(?:still|only|currently)\s+){0,2}(?:pending|open|outstanding|requested|awaited|under\s+review)\b", after, re.I):
                continue
            if re.search(r"\b(?:request\w*|await\w*|wait\w*|if|whether|once|until|pending)\s+(?:\w+\s+){0,4}$", before, re.I):
                continue
        return True
    return False






















def audit_summary_semantics(transcript_text, summary_text):
    """Meldet Aussagen der Zusammenfassung, die das Protokoll nicht deckt."""
    transcript = transcript_text or ""
    summary = summary_text or ""
    issues = []
    approval = (r"\b(?:genehmigt|genehmigung|bewilligt|bewilligung"
                r"|approved?|approval|authori[sz]ed|authori[sz]ation|signed\s+off)\b")
    if (_asserts_state(summary, approval, pending=True)
            and not _asserts_state(transcript, approval, pending=True)):
        issues.append("APPROVAL_UNSUPPORTED")
    if (_asserts_state(summary, r"\bverpflichtend\b")
            and _enthaelt(transcript, r"\bnicht\b.{0,100}\bverpflichtend\b")
            and not _asserts_state(transcript, r"\bverpflichtend\b")):
        issues.append("DUTY_UNSUPPORTED")
    if _asserts_agreement(summary) and not _asserts_agreement(transcript):
        issues.append("DECISION_STATE_OVERCLAIMED")
    if check_summary_support(summary, transcript):
        issues.append("UNSUPPORTED_ENTITY")
    if check_summary_numbers(summary, transcript):
        issues.append("UNSUPPORTED_NUMBER")
    if check_summary_years(summary, transcript):
        issues.append("UNSUPPORTED_YEAR")
    if check_summary_dates(summary):
        issues.append("IMPLAUSIBLE_DATE")
    return tuple(dict.fromkeys(issues))


WEICHE_SUMMARY_CODES = ("UNSUPPORTED_ENTITY", "UNSUPPORTED_NUMBER",
                        "UNSUPPORTED_YEAR", "IMPLAUSIBLE_DATE")


def validate_summary_before_acceptance(transcript_text, summary_text):
    semantic_issues = audit_summary_semantics(transcript_text, summary_text)
    harte = [c for c in semantic_issues if c not in WEICHE_SUMMARY_CODES]
    weiche = [c for c in semantic_issues if c in WEICHE_SUMMARY_CODES]
    return {"accepted": not harte, "issues": harte, "warnings": weiche}


def summary_rejection_reason(validation):
    codes = list((validation or {}).get("issues") or ())
    if not codes:
        return ""
    return "Zusammenfassung verworfen — " + ", ".join(codes)


def plan_import_conflict(existing_content_sha256, incoming_content_sha256, user_choice=None):
    existing = (existing_content_sha256 or "").strip().upper()
    incoming = (incoming_content_sha256 or "").strip().upper()
    choice = (user_choice or "").strip().upper()
    if not existing:
        if choice == "CREATE" and incoming:
            return "REPLACE"
        return choice if choice in {"SKIP", "REPLACE"} else "ASK"
    if existing and incoming and existing == incoming:
        return "SKIP"
    if choice in {"SKIP", "REPLACE"}:
        return choice
    return "ASK"


_SOURCE_SHA_RE = re.compile(r"<!--\s*source-content-sha256:\s*([A-Fa-f0-9]{64})\s*-->")


def source_content_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def read_source_content_sha256(transcript_path):
    try:
        with open(transcript_path, "r", encoding="utf-8-sig") as source:
            head = source.read(2048)
    except OSError:
        return ""
    match = _SOURCE_SHA_RE.search(head)
    return match.group(1).upper() if match else ""


def load_extra_hallucinations(dir_path=None):
    global _EXTRA_MARKERS
    d = dir_path or profiles_dir()
    path = os.path.join(d, "halluzinationen.txt")
    extra = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                norm = _normalize_phrase(line)
                if norm:
                    extra.append(norm)
    except OSError:
        pass
    _EXTRA_MARKERS = extra
    return extra


def _looks_like_bare_url(norm):
    if not norm:
        return False
    return bool(re.fullmatch(
        r"(https?://\S+|www\.[a-z0-9][a-z0-9.\-]*"
        r"|[a-z0-9][a-z0-9.\-]*\.(?:at|de|com|org|net|io|eu|ch|info|gov|tv|me))",
        norm))


_DANK_AUFMERKSAMKEIT = re.compile(
    r"(vielen|herzlichen|besten|recht herzlichen|ganz herzlichen)?\s*"
    r"dank(e|en)?\s+(für|fuer)\s+(ihre|eure|deine|die|das)\s+aufmerksamkeit\s*!?$")

_GERAETE_ANSAGE = re.compile(
    r"^(mi[ck]e?|mute)[ \-]?(on|off)$"
    r"|^(un)?muted$"
    r"|^unmute$")

_EIN_ZEICHEN_WIEDERHOLT = re.compile(r"^(\w)\1{5,}$")

_ABSPANN_STARK = (
    r"das war ?s (für|fuer) heute",
    r"das war es (für|fuer) heute",
    r"(vielen |herzlichen |besten |ganz herzlichen )?dank(e|en)? (für|fuer) "
    r"(ihre|eure|deine|die|das) aufmerksamkeit",
    r"dank(e|en)? (fuers|fürs|für das|fuer das) zuschauen",
    r"wir sehen uns (beim |im |dann |beim nächsten |beim naechsten )?"
    r"(nächsten|naechsten) (mal|video)",
    r"bis (zum|zum nächsten|zum naechsten) (nächsten |naechsten )?(mal|video)",
    r"abonniert",
    r"lasst ein abo",
    r"vergesst nicht zu abonnieren",
)
_ABSPANN_SCHWACH = (
    r"tschüss?", r"tschuess", r"ciao", r"servus", r"auf wiedersehen",
    r"machts gut", r"macht s gut", r"bis bald", r"bis dann", r"alles gute",
    r"viel erfolg", r"vielen dank", r"herzlichen dank", r"danke( euch| ihnen)?",
    r"und", r"also", r"ja", r"so", r"noch", r"euch", r"ihnen",
    r"(einen )?schönen tag( noch)?", r"das war ?s",
)
_ABSPANN_STARK_RE = re.compile("|".join(f"(?:{s})" for s in _ABSPANN_STARK))
_ABSPANN_ALLE = "|".join(f"(?:{s})" for s in _ABSPANN_STARK + _ABSPANN_SCHWACH)
_ABSPANN_KETTE_RE = re.compile(
    rf"^\s*(?:{_ABSPANN_ALLE})(?:[\s,.!?…-]+(?:{_ABSPANN_ALLE}))*[\s,.!?…]*$")

WORTDOMINANZ_MIN_WOERTER = 6
WORTDOMINANZ_ANTEIL = 0.4
_INNERE_SATZZEICHEN = ".,;:!?…"


def ist_wortschleife_ohne_zeichen(text, min_woerter=WORTDOMINANZ_MIN_WOERTER,
                                  anteil=WORTDOMINANZ_ANTEIL):
    t = (text or "").strip()
    if not t:
        return False
    if any(ch in _INNERE_SATZZEICHEN for ch in t[:-1]):
        return False
    worte = [w for w in (_normalize_phrase(x) for x in t.split()) if w]
    if len(worte) < min_woerter:
        return False
    return (Counter(worte).most_common(1)[0][1] / len(worte)) >= anteil


def ist_abspann_kette(text):
    norm = _normalize_phrase(text)
    if not norm:
        return False
    return bool(_ABSPANN_STARK_RE.search(norm)) and bool(_ABSPANN_KETTE_RE.match(norm))


def is_hallucination_phrase(text):
    if has_foreign_script(text):
        return True
    norm = _normalize_phrase(text)
    if not norm:
        return False
    if norm in HALLUCINATION_EXACT:
        return True
    if _DANK_AUFMERKSAMKEIT.match(norm):
        return True
    if _GERAETE_ANSAGE.match(norm):
        return True
    if _EIN_ZEICHEN_WIEDERHOLT.match(norm):
        return True
    if _looks_like_bare_url(norm):
        return True
    if ist_abspann_kette(text):
        return True
    if ist_wortschleife_ohne_zeichen(text):
        return True
    for marker in _MARKERS_NORM:
        if marker in norm:
            return True
    for marker in _EXTRA_MARKERS:
        if marker in norm:
            return True
    return False


MAX_REPEATS = 2

ECHO_FENSTER_SEK = 60.0
ECHO_MIN_WOERTER = 5
ECHO_AEHNLICHKEIT = 0.95

ECHO_MAX_WOERTER_PRO_SEK = 4.5


class RepetitionGuard:

    def __init__(self, max_repeats=MAX_REPEATS, fenster=ECHO_FENSTER_SEK,
                 min_woerter=ECHO_MIN_WOERTER, aehnlichkeit=ECHO_AEHNLICHKEIT,
                 max_wps=ECHO_MAX_WOERTER_PRO_SEK):
        self.max_repeats = int(max_repeats)
        self.fenster = float(fenster)
        self.min_woerter = int(min_woerter)
        self.aehnlichkeit = float(aehnlichkeit)
        self.max_wps = float(max_wps)
        self._last = None
        self._count = 0
        self._verlauf = deque()

    def _ist_echo(self, norm, ts):
        while self._verlauf and ts - self._verlauf[0][0] > self.fenster:
            self._verlauf.popleft()
        zahlen = re.findall(r"\d+", norm)
        for _, alt, alt_zahlen in self._verlauf:
            if alt_zahlen != zahlen:
                continue
            if norm in alt or alt in norm:
                return True
            if difflib.SequenceMatcher(None, alt, norm).ratio() >= self.aehnlichkeit:
                return True
        self._verlauf.append((ts, norm, zahlen))
        return False

    def allow(self, text, ts=None, wps=None):
        norm = _normalize_phrase(text)
        if not norm:
            return True
        if (ts is not None and self.fenster > 0
                and len(norm.split()) >= self.min_woerter):
            echo = self._ist_echo(norm, float(ts))
            if echo and (wps is None or wps > self.max_wps):
                return False
        if norm == self._last:
            self._count += 1
            return self._count <= self.max_repeats
        self._last = norm
        self._count = 1
        return True


def collapse_repetitions(texts, max_repeats=MAX_REPEATS):
    guard = RepetitionGuard(max_repeats)
    keep, drop = [], []
    for t in texts:
        (keep if guard.allow(t) else drop).append(t)
    return keep, drop


MITHOER_MIN_WOERTER = 5
MITHOER_MIN_BLOCK = 3
MITHOER_DECKUNG = 0.6
MITHOER_TOLERANZ_SEK = 1.5
MITHOER_UEBERLAPPUNG = 0.5
MITHOER_FENSTER_SEK = 90.0
MITHOER_SCHARF_AB = 3
MITHOER_SCHARF_FENSTER_SEK = 120.0
MITHOER_ENTSCHAERFEN_SEK = 300.0
MITHOER_LANG_WOERTER = 20
MITHOER_WARTEN_SEK = 1.5
MITHOER_ERGEBNIS = "Mithören"
MITHOER_HINWEIS = (
    "Das Mikrofon hört den Lautsprecher mit: Was dein Gegenüber sagt, stand "
    "zusätzlich unter „Ich“. Ab jetzt wird das Mitgehörte unter „Ich“ "
    "weggelassen. Mit Headset oder Kopfhörern tritt das nicht auf.")


def _mithoer_woerter(text):
    text = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", text or "")
    return re.findall(r"\w+", _normalize_phrase(text))


def mithoer_ueberlappung(start, ende, spannen):
    dauer = ende - start
    if dauer <= 0:
        return 0.0
    stuecke = sorted((max(start, s[0]), min(ende, s[1])) for s in spannen)
    gedeckt, bis = 0.0, start
    for a, b in stuecke:
        a = max(a, bis)
        if b > a:
            gedeckt += b - a
            bis = b
    return min(1.0, gedeckt / dauer)


def mithoer_deckung(mikro, gegenueber, min_block=MITHOER_MIN_BLOCK):
    a = _mithoer_woerter(mikro) if isinstance(mikro, str) else list(mikro or [])
    b = _mithoer_woerter(gegenueber) if isinstance(gegenueber, str) else list(gegenueber or [])
    if not a or not b:
        return 0.0
    bloecke = difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    gedeckt = sum(blk.size for blk in bloecke if blk.size >= min_block)
    return gedeckt / len(a)


MITHOER_MAX_EIGENE = 2
MITHOER_EIGENE_ANTEIL = 0.15
MITHOER_MAX_WEGGEHOERT = 4
MITHOER_HOERFEHLER_LOCKER = True
MITHOER_VERNEINUNGEN = frozenset((
    "nicht", "nichts", "kein", "keine", "keinen", "keinem", "keiner", "keines",
    "keinerlei", "keineswegs", "keinesfalls", "nie", "niemals", "nimmer", "nein",
    "nee", "nö", "ohne", "weder", "niemand", "niemanden", "niemandem", "nirgends",
    "nirgendwo", "nirgendwohin"))
_MITHOER_EINER = {
    "ein": 1, "eins": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6,
    "sieben": 7, "acht": 8, "neun": 9}
_MITHOER_ZAHLWOERTER = {
    "null": 0, "eins": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6,
    "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12,
    "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17,
    "achtzehn": 18, "neunzehn": 19, "zwanzig": 20, "dreißig": 30, "vierzig": 40,
    "fünfzig": 50, "sechzig": 60, "siebzig": 70, "achtzig": 80, "neunzig": 90,
    "hundert": 100, "tausend": 1000}
_MITHOER_ZEHNER = {
    "zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60,
    "siebzig": 70, "achtzig": 80, "neunzig": 90}
_MITHOER_ORDNUNG_SONDER = {"erst": 1, "dritt": 3, "siebt": 7, "acht": 8}


def _mithoer_grundzahl(wort):
    if not wort:
        return None
    if wort in _MITHOER_ZAHLWOERTER:
        return _MITHOER_ZAHLWOERTER[wort]
    for stelle, faktor in (("tausend", 1000), ("hundert", 100)):
        if stelle in wort:
            links, rechts = wort.split(stelle, 1)
            l_wert = 1 if links in ("", "ein") else _mithoer_grundzahl(links)
            r_wert = 0 if not rechts else (_mithoer_grundzahl(rechts) or
                                           _MITHOER_EINER.get(rechts))
            if l_wert is None or r_wert is None:
                return None
            return l_wert * faktor + r_wert
    if "und" in wort:
        einer, zehner = wort.split("und", 1)
        if einer in _MITHOER_EINER and zehner in _MITHOER_ZEHNER:
            return _MITHOER_EINER[einer] + _MITHOER_ZEHNER[zehner]
    return None


def _mithoer_zahl(wort):
    if any(z.isdigit() for z in wort):
        ziffern = "".join(z for z in wort if z.isdigit())
        return str(int(ziffern)) if ziffern else None
    wert = _mithoer_grundzahl(wort)
    if wert is None:
        stamm = wort
        for endung in ("en", "er", "es", "em", "e"):
            if stamm.endswith(endung):
                stamm = stamm[:-len(endung)]
                break
        if stamm in _MITHOER_ORDNUNG_SONDER:
            wert = _MITHOER_ORDNUNG_SONDER[stamm]
        elif stamm.endswith("st"):
            wert = _mithoer_grundzahl(stamm[:-2])
        elif stamm.endswith("t"):
            wert = _mithoer_grundzahl(stamm[:-1])
    return None if wert is None else str(wert)


def mithoer_eigene_woerter(mikro, gegenueber, min_block=MITHOER_MIN_BLOCK):
    a = _mithoer_woerter(mikro) if isinstance(mikro, str) else list(mikro or [])
    b = _mithoer_woerter(gegenueber) if isinstance(gegenueber, str) else list(gegenueber or [])
    if not b:
        return a
    eigene = []
    for tag, i1, i2, _j1, _j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            eigene.extend(a[i1:i2])
    return eigene


_MITHOER_EIN_FORMEN = frozenset(("ein", "eine", "einen", "einem", "einer", "eines"))


def _mithoer_verneinung(wort):
    if wort in ("nichts", "nix", "garnicht", "gar_nicht") or wort.startswith("nicht"):
        return "nicht"
    if wort.startswith("kein"):
        return "kein"
    if wort in MITHOER_VERNEINUNGEN:
        return wort
    return None


def _mithoer_zaehle(woerter, art, eins_erlaubt=False):
    zaehler = Counter()
    for w in woerter:
        if art == "verneinung":
            grund = _mithoer_verneinung(w)
            if grund:
                zaehler[grund] += 1
        else:
            zahl = _mithoer_zahl(w)
            if zahl is None and eins_erlaubt and w in _MITHOER_EIN_FORMEN:
                zahl = "1"
            if zahl is not None:
                zaehler[zahl] += 1
    return zaehler


def _mithoer_abschnitt_eigen(a_teil, b_teil):
    vern_a = _mithoer_zaehle(a_teil, "verneinung")
    vern_b = _mithoer_zaehle(b_teil, "verneinung")
    if any(n > vern_b[w] for w, n in vern_a.items()):
        return True
    if any(w.startswith("un") and len(w) > 4 and w[2:] in b_teil for w in a_teil):
        return True
    za = _mithoer_zaehle(a_teil, "zahl")
    zb = _mithoer_zaehle(b_teil, "zahl")
    if "1" in zb and "1" not in za:
        za = _mithoer_zaehle(a_teil, "zahl", eins_erlaubt=True)
    if "1" in za and "1" not in zb:
        zb = _mithoer_zaehle(b_teil, "zahl", eins_erlaubt=True)
    return za != zb


def mithoer_eigener_inhalt(mikro, gegenueber, max_eigene=MITHOER_MAX_EIGENE,
                           min_block=MITHOER_MIN_BLOCK, hoerfehler_locker=None):
    a = _mithoer_woerter(mikro) if isinstance(mikro, str) else list(mikro or [])
    b = _mithoer_woerter(gegenueber) if isinstance(gegenueber, str) else list(gegenueber or [])
    if not b:
        return len(a) > max_eigene
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    def _allein(k):
        for nb in (k - 1, k + 1):
            if 0 <= nb < len(ops):
                t, x1, x2, _y1, _y2 = ops[nb]
                if t != "equal" or (x2 - x1) < min_block:
                    return False
        return True

    streng = locker = 0
    for k, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "replace" and i2 - i1 == 1 and j2 - j1 == 1 and _allein(k):
            locker += 1
        elif tag in ("replace", "delete"):
            streng += i2 - i1
    if hoerfehler_locker is None:
        hoerfehler_locker = MITHOER_HOERFEHLER_LOCKER
    grenze = (max(max_eigene, int(MITHOER_EIGENE_ANTEIL * len(a))) if hoerfehler_locker
              else max_eigene)
    if streng > max_eigene or streng + locker > grenze:
        return True
    if streng >= 1 and streng + locker > max_eigene:
        return True
    for nr, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "insert":
            vorher = ops[nr - 1] if nr else None
            if (0 < i1 < len(a) and (j2 - j1) > max_eigene and vorher is not None
                    and vorher[0] == "equal" and (vorher[2] - vorher[1]) >= min_block):
                nachher = ops[nr + 1] if nr + 1 < len(ops) else None
                fehlend = b[j1:j2]
                luecke = (
                    (j2 - j1) <= MITHOER_MAX_WEGGEHOERT
                    and nachher is not None and nachher[0] == "equal"
                    and (nachher[2] - nachher[1]) >= min_block
                    and not _mithoer_zaehle(fehlend, "verneinung")
                    and not _mithoer_zaehle(fehlend, "zahl"))
                if not luecke:
                    return True
            continue
        if tag == "equal":
            continue
        a_teil, b_teil = a[i1:i2], b[j1:j2]
        laenge = i2 - i1
        if i1 == 0 and len(b_teil) > laenge:
            b_teil = b_teil[len(b_teil) - laenge:]
        elif i2 == len(a) and len(b_teil) > laenge:
            b_teil = b_teil[:laenge]
        if _mithoer_abschnitt_eigen(a_teil, b_teil):
            return True
    return False


class MithoerWaechter:

    def __init__(self, min_woerter=MITHOER_MIN_WOERTER, deckung=MITHOER_DECKUNG,
                 toleranz=MITHOER_TOLERANZ_SEK, fenster=MITHOER_FENSTER_SEK,
                 min_block=MITHOER_MIN_BLOCK, ueberlappung=MITHOER_UEBERLAPPUNG,
                 scharf_ab=MITHOER_SCHARF_AB, scharf_fenster=MITHOER_SCHARF_FENSTER_SEK,
                 entschaerfen=MITHOER_ENTSCHAERFEN_SEK, hoerfehler_locker=None):
        self.min_woerter = int(min_woerter)
        self.hoerfehler_locker = (MITHOER_HOERFEHLER_LOCKER if hoerfehler_locker is None
                                  else bool(hoerfehler_locker))
        self.deckung = float(deckung)
        self.ueberlappung = float(ueberlappung)
        self.toleranz = float(toleranz)
        self.fenster = float(fenster)
        self.min_block = int(min_block)
        self.scharf_ab = int(scharf_ab)
        self.scharf_fenster = float(scharf_fenster)
        self.entschaerfen = float(entschaerfen)
        self._gegenueber = deque()
        self._mikro = deque()
        self._treffer_zeiten = deque()
        self._letzter_treffer = None
        self._schon_gezaehlt = None
        self.scharf = False
        self.hinweis_offen = False
        self.scharfschaltungen = 0
        self.treffer = 0
        self.verworfen = 0
        self.verpasst = 0

    def _treffer_zaehlen(self, zeit, woerter=0):
        self.treffer += 1
        self._letzter_treffer = zeit
        self._treffer_zeiten.append(zeit)
        if woerter >= MITHOER_LANG_WOERTER:
            self._treffer_zeiten.append(zeit)
        while self._treffer_zeiten and zeit - self._treffer_zeiten[0] > self.scharf_fenster:
            self._treffer_zeiten.popleft()
        if not self.scharf and len(self._treffer_zeiten) >= self.scharf_ab:
            self.scharf = True
            self.hinweis_offen = True
            self.scharfschaltungen += 1

    def _entschaerfen_pruefen(self, jetzt):
        if (self.scharf and self._letzter_treffer is not None
                and jetzt - self._letzter_treffer > self.entschaerfen):
            self.scharf = False
            self._treffer_zeiten.clear()

    def _aufraeumen(self, jetzt):
        for verlauf in (self._gegenueber, self._mikro):
            while verlauf and jetzt - verlauf[0][1] > self.fenster:
                verlauf.popleft()

    def _ueberlappt(self, s1, e1, s2, e2):
        return s1 <= e2 + self.toleranz and s2 <= e1 + self.toleranz

    def _gleichzeitige(self, start, ende):
        return sorted((g for g in self._gegenueber
                       if self._ueberlappt(start, ende, g[0], g[1])),
                      key=lambda g: g[0])

    def hat_gegenueber(self, start, ende):
        return any(self._ueberlappt(start, ende, g[0], g[1]) for g in self._gegenueber)

    def _passt(self, start, ende, woerter):
        if len(woerter) < self.min_woerter:
            return False
        gleichzeitig = self._gleichzeitige(start, ende)
        if not gleichzeitig:
            return False
        if mithoer_ueberlappung(start, ende, gleichzeitig) < self.ueberlappung:
            return False
        gegen = [w for g in gleichzeitig for w in g[2]]
        if mithoer_deckung(woerter, gegen, self.min_block) < self.deckung:
            return False
        return not mithoer_eigener_inhalt(woerter, gegen, min_block=self.min_block,
                                          hoerfehler_locker=self.hoerfehler_locker)

    def ist_mitgehoert(self, start, ende, text):
        self._aufraeumen(ende)
        self._entschaerfen_pruefen(ende)
        if not self._passt(start, ende, _mithoer_woerter(text)):
            return False
        war_scharf = self.scharf
        self._treffer_zaehlen(ende, len(_mithoer_woerter(text)))
        if not war_scharf:
            self._schon_gezaehlt = (start, ende)
            return False
        self.verworfen += 1
        return True

    def merke_mikro(self, start, ende, text):
        if (start, ende) == self._schon_gezaehlt:
            return
        woerter = _mithoer_woerter(text)
        if len(woerter) >= self.min_woerter:
            self._mikro.append((start, ende, woerter))

    def merke_gegenueber(self, start, ende, text):
        woerter = _mithoer_woerter(text)
        if not woerter:
            return 0
        self._aufraeumen(ende)
        self._entschaerfen_pruefen(ende)
        self._gegenueber.append((start, ende, woerter))
        aufgefallen = 0
        for eintrag in list(self._mikro):
            ms, me, mw = eintrag
            if not self._ueberlappt(ms, me, start, ende):
                continue
            if self._passt(ms, me, mw):
                self._mikro.remove(eintrag)
                self.verpasst += 1
                aufgefallen += 1
                self._treffer_zaehlen(max(me, ende), len(mw))
        return aufgefallen


def split_sentences(text):
    parts = re.split(r"(?<=[.!?…])\s+", (text or "").strip())
    return [p for p in parts if p.strip()]


SCHLEIFE_MIN_WOERTER = 4


def kuerze_wortschleifen(text, min_woerter=SCHLEIFE_MIN_WOERTER):
    src = (text or "").strip()
    if not src:
        return ""

    saetze = split_sentences(src)
    if len(saetze) > 1:
        gesehen, behalten = set(), []
        for s in saetze:
            n = _normalize_phrase(s)
            if n and len(n.split()) >= min_woerter and n in gesehen:
                continue
            gesehen.add(n)
            behalten.append(s)
        src = " ".join(behalten)

    w = src.split()
    i = 0
    while i < len(w):
        for k in range(min(12, (len(w) - i) // 2), min_woerter - 1, -1):
            a = _normalize_phrase(" ".join(w[i:i + k]))
            b = _normalize_phrase(" ".join(w[i + k:i + 2 * k]))
            if a and a == b:
                del w[i + k:i + 2 * k]
                break
        else:
            i += 1
    return " ".join(w).strip()


def strip_hallucinations(text, drop_fillers=None):
    if drop_fillers is None:
        drop_fillers = DROP_FILLERS
    src = (text or "").strip()
    if not src or not _hat_wortinhalt(src):
        return ""

    def weg(s):
        return is_hallucination_phrase(s) or (drop_fillers and is_filler_phrase(s))

    sents = split_sentences(src)
    if len(sents) <= 1:
        return "" if weg(src) else src
    keep = [s for s in sents if not weg(s)]
    rest = " ".join(keep).strip()
    if rest and (not _hat_wortinhalt(rest) or weg(rest)):
        return ""
    return rest


def clean_protocol(md_text, initial_prompt=None):

    zeile_re = _PROTOKOLL_ZEILE_RE
    stat = {"verworfen": 0, "gekuerzt": 0, "behalten": 0, "namen_korrigiert": 0,
            "schleifen": 0, "zuhoerlaute": 0, "gerueckt": 0}
    raus = []
    rep_guard = RepetitionGuard()
    for zeile in (md_text or "").splitlines():
        m = zeile_re.match(zeile)
        if not m:
            raus.append(zeile)
            continue
        kopf, text = m.group(1), m.group(2)
        if initial_prompt and is_prompt_echo(text, initial_prompt):
            stat["verworfen"] += 1
            continue
        rest = strip_hallucinations(text)
        if not rest:
            if strip_hallucinations(text, drop_fillers=False):
                stat["zuhoerlaute"] += 1
            else:
                stat["verworfen"] += 1
            continue
        if not rep_guard.allow(rest):
            stat["schleifen"] += 1
            continue
        korrigiert = apply_name_corrections(rest)
        if korrigiert != rest:
            stat["namen_korrigiert"] += 1
        if rest != text:
            stat["gekuerzt"] += 1
        else:
            stat["behalten"] += 1
        raus.append(kopf + korrigiert)

    neu = "\n".join(raus)
    neu = re.sub(r"\n{3,}", "\n\n", neu)
    if (md_text or "").endswith("\n") and not neu.endswith("\n"):
        neu += "\n"
    neu, stat["gerueckt"] = sortiere_protokoll_text(neu)
    return neu, stat


_ECHO_STOPPWOERTER = frozenset("""
der die das den dem des ein eine einen einem einer eines
und oder aber wenn dann weil dass ob als wie wo was wer warum
ich du er sie es wir ihr man mich mir dich dir uns euch ihm ihn ihnen
ist sind war waren bin bist hat habe haben hatte hatten
wird werden wurde wurden kann kannst koennen muss musst muessen
soll sollen will wollen darf duerfen mag moegen
nicht auch noch schon nur mal so sehr ganz sich selbst
bei mit von zu fuer auf in im am an aus nach ueber unter vor
""".split())


def strip_prompt_tail(text, initial_prompt, min_terms=2, max_words=5):
    if not initial_prompt or not text:
        return text
    m = list(re.finditer(r"[.!?]+", text))
    if not m:
        return text
    rest = text[m[-1].end():].strip()
    if not rest or re.search(r"[.,!?;:]", rest):
        return text
    woerter = rest.split()
    if not (min_terms <= len(woerter) <= max_words):
        return text
    begriffe = _prompt_normalisiert(initial_prompt)[1]
    for w in woerter:
        n = _normalize_phrase(w)
        if not n or n in _ECHO_STOPPWOERTER or n not in begriffe:
            return text
    return text[:m[-1].end()].strip()


PROMPT_FENSTER_TOKENS = 223
PROMPT_ZEICHEN_JE_TOKEN = 2.82
PROMPT_FENSTER_ZEICHEN = int(PROMPT_FENSTER_TOKENS * PROMPT_ZEICHEN_JE_TOKEN)

_PROMPT_TOKENIZER = None
_PROMPT_TOKENIZER_VERSUCHT = False


def _prompt_tokenizer():
    global _PROMPT_TOKENIZER, _PROMPT_TOKENIZER_VERSUCHT
    if _PROMPT_TOKENIZER_VERSUCHT:
        return _PROMPT_TOKENIZER
    _PROMPT_TOKENIZER_VERSUCHT = True
    try:
        import glob
        from tokenizers import Tokenizer
        muster = os.path.join(
            os.path.expanduser("~"), ".cache", "huggingface", "hub",
            "models--Systran--faster-whisper-large-v3", "snapshots", "*",
            "tokenizer.json")
        treffer = sorted(glob.glob(muster))
        if treffer:
            _PROMPT_TOKENIZER = Tokenizer.from_file(treffer[-1])
    except Exception:
        _PROMPT_TOKENIZER = None
    return _PROMPT_TOKENIZER


def _prompt_tokenzahl(text):
    tok = _prompt_tokenizer()
    if tok is None:
        return int(len(text) / PROMPT_ZEICHEN_JE_TOKEN + 0.5)
    return len(tok.encode(text, add_special_tokens=False).ids)


def kappe_prompt_auf_fenster(prompt, max_tokens=PROMPT_FENSTER_TOKENS):
    if not prompt or not prompt.strip():
        return prompt
    if _prompt_tokenzahl(prompt) <= max_tokens:
        return prompt

    grenzen = [m.end() for m in re.finditer(r"(?<=[,.;:!?])\s+", prompt)]
    if grenzen:
        links, rechts, treffer = 0, len(grenzen) - 1, None
        while links <= rechts:
            mitte = (links + rechts) // 2
            if _prompt_tokenzahl(prompt[grenzen[mitte]:]) <= max_tokens:
                treffer = grenzen[mitte]
                rechts = mitte - 1
            else:
                links = mitte + 1
        if treffer is not None:
            return prompt[treffer:]

    wortanfaenge = [m.start() for m in re.finditer(r"\S+", prompt)]
    for pos in wortanfaenge:
        if _prompt_tokenzahl(prompt[pos:]) <= max_tokens:
            return prompt[pos:]
    return ""


def is_prompt_echo(text, initial_prompt, min_terms=2, max_words_per_term=4):
    if not initial_prompt or not text:
        return False
    parts = [p.strip() for p in re.split(r"[,;]", text) if p.strip()]
    if len(parts) < min_terms:
        return False
    if any(len(p.split()) > max_words_per_term for p in parts):
        return False
    haystack = _prompt_normalisiert(initial_prompt)[0]
    norms = [n for n in (_normalize_phrase(p) for p in parts) if n]
    if len(norms) < min_terms:
        return False
    return all(re.search(r"\b" + re.escape(n) + r"\b", haystack) for n in norms)


def resample_to_16k(audio_f32, in_rate):
    if in_rate == TARGET_RATE:
        return audio_f32
    if soxr is not None:
        return soxr.resample(audio_f32, in_rate, TARGET_RATE).astype(np.float32)
    n_out = int(round(len(audio_f32) * TARGET_RATE / in_rate))
    if n_out <= 0:
        return np.zeros(0, dtype=np.float32)
    x_old = np.linspace(0, 1, num=len(audio_f32), endpoint=False)
    x_new = np.linspace(0, 1, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, audio_f32).astype(np.float32)


class KanalAuswahl:

    SCHWELLE = 1e-3

    def __init__(self, channels, schwelle=None):
        self.channels = max(1, int(channels))
        self.schwelle = float(self.SCHWELLE if schwelle is None else schwelle)
        self._aktiv = np.zeros(self.channels, dtype=bool)

    def mono(self, matrix):
        if self.channels <= 2 or matrix.ndim != 2:
            return matrix.mean(axis=1)
        spitzen = np.max(np.abs(matrix), axis=0)
        self._aktiv |= spitzen >= self.schwelle
        if not self._aktiv.any():
            return matrix.mean(axis=1)
        return matrix[:, self._aktiv].mean(axis=1)


def to_mono_f32(raw, channels, fmt, auswahl=None):
    if fmt == pyaudio.paFloat32:
        data = np.frombuffer(raw, dtype=np.float32)
    elif fmt == pyaudio.paInt16:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif fmt == pyaudio.paInt32:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        data = np.frombuffer(raw, dtype=np.float32)
    if channels > 1:
        matrix = data.reshape(-1, channels)
        data = auswahl.mono(matrix) if auswahl is not None else matrix.mean(axis=1)
    return data


def tail_frames(frames, max_ms):
    n = max(1, int(max_ms) // VAD_FRAME_MS)
    return frames if len(frames) <= n else frames[-n:]


def level_to_percent(rms):
    import math
    if rms <= 0:
        return 0
    db = 20.0 * math.log10(min(1.0, float(rms)))
    return int(round(min(100.0, max(0.0, (db + 60.0) / 60.0 * 100.0))))


def peak_rms(audio, sr=TARGET_RATE, win_ms=100):
    audio = np.asarray(audio, dtype=np.float32)
    n = len(audio)
    if n == 0:
        return 0.0
    win = max(1, int(sr * win_ms / 1000))
    if n <= win:
        return float(np.sqrt(np.mean(audio ** 2)))
    hop = max(1, win // 2)
    quadrate = np.empty(n + 1, dtype=np.float64)
    quadrate[0] = 0.0
    np.cumsum(np.square(audio, dtype=np.float64), out=quadrate[1:])
    starts = np.arange(0, n - win + 1, hop)
    summen = quadrate[starts + win] - quadrate[starts]
    return float(np.sqrt(max(0.0, float(summen.max())) / win))


def normalize_language(value):
    if value is None:
        return None
    v = str(value).strip().lower()
    if v in ("", "auto", "automatisch", "automatik", "none"):
        return None
    return v


AUTO_ALLOWED_LANGUAGES = ("de", "en")

KONTEXT_ZEICHEN = 200
RUECKBLICK_MIC = 200
RUECKBLICK_LOOPBACK = 200


def rueckblick_zeichen(kanal, bisher=KONTEXT_ZEICHEN):
    if kanal not in (MIC_LABEL, LOOPBACK_LABEL):
        return bisher
    mic = kanal == MIC_LABEL
    standard = RUECKBLICK_MIC if mic else RUECKBLICK_LOOPBACK
    fallback = standard if bisher == KONTEXT_ZEICHEN else bisher
    name = "TRANSKRIPT_RUECKBLICK_" + ("MIC" if mic else "LOOPBACK")
    try:
        return max(0, int(os.environ.get(name, fallback)))
    except (ValueError, TypeError):
        return fallback


def taugt_als_rueckblick(text):
    if not text:
        return False
    return bool(re.search(r"[.,!?;]", text)) and text[:1].isupper()

KONTEXT_PAUSE_SEK = 45.0

DEFAULT_HOTWORDS = ""

HOTWORDS_STANDARD_AN = False


def standard_hotwords():
    schalter = os.environ.get("TRANSKRIPT_HOTWORDS")
    if schalter is not None:
        return DEFAULT_HOTWORDS if schalter not in ("0", "", "aus") else None
    return DEFAULT_HOTWORDS if HOTWORDS_STANDARD_AN else None

SPRACH_MODI = {
    "de": ("de", ()),
    "en": ("en", ()),
    "de+en": (None, AUTO_ALLOWED_LANGUAGES),
    "auto": (None, ()),
}
DEFAULT_SPRACH_MODUS = "de+en"


def sprach_modus(modus):
    return SPRACH_MODI.get((modus or "").strip().lower(),
                           SPRACH_MODI[DEFAULT_SPRACH_MODUS])


def language_is_allowed(info, configured_language, allowed=AUTO_ALLOWED_LANGUAGES):
    if configured_language or not allowed:
        return True
    lang = (getattr(info, "language", None) or "").strip().lower()
    if not lang:
        return True
    return lang.split("-")[0] in allowed


def should_keep_segment(seg, min_avg_logprob=-1.0, max_compression_ratio=2.4,
                        max_no_speech=0.6, no_speech_veto=0.95, initial_prompt=None):
    text = (getattr(seg, "text", "") or "").strip()
    if not text or not _hat_wortinhalt(text):
        return False
    if not strip_hallucinations(text):
        return False
    if initial_prompt and is_prompt_echo(text, initial_prompt):
        return False
    comp = getattr(seg, "compression_ratio", 1.0)
    logp = getattr(seg, "avg_logprob", 0.0)
    nosp = getattr(seg, "no_speech_prob", 0.0)
    if comp is not None and comp > max_compression_ratio:
        return False
    if nosp is not None and nosp > no_speech_veto:
        return False
    if (logp is not None and logp < min_avg_logprob) and \
       (nosp is not None and nosp > max_no_speech):
        return False
    return True


MAX_WOERTER_PRO_SEK = 7.0
WORTRATE_MIN_WOERTER = 5


def ist_unmoegliches_tempo(text, dauer_sek, max_wps=MAX_WOERTER_PRO_SEK):
    n = len((text or "").split())
    if n < WORTRATE_MIN_WOERTER or not dauer_sek or dauer_sek <= 0:
        return False
    return n / float(dauer_sek) > max_wps


FLOSKELN_HART = (
    "tschüss", "tschüs", "tschuess", "auf wiedersehen", "wiedersehen",
    "bye", "bye bye", "byebye", "ciao", "tschau", "bis dann", "bis bald",
    "auf wiederhören", "auf wiederhoeren", "machs gut", "mach's gut",
)
FLOSKEL_LOGPROB_MAX = -0.55
FLOSKEL_SCHONFRIST_S = 90.0


def floskel_kern(text):
    t = (text or "").strip().lower()
    t = re.sub(r"\((?:unklar|unverständlich|unverstaendlich)\)", " ", t)
    t = re.sub(r"[.!?…,\s]+$", "", t)
    t = re.sub(r"^\W+", "", t)
    return " ".join(t.split())


def ist_erfundene_floskel(text, avg_logprob=None, sek_seit_beginn=None,
                          logprob_max=None, schonfrist=None):
    if logprob_max is None:
        logprob_max = FLOSKEL_LOGPROB_MAX
    if schonfrist is None:
        schonfrist = FLOSKEL_SCHONFRIST_S
    if floskel_kern(text) not in FLOSKELN_HART:
        return False
    if avg_logprob is None or avg_logprob >= logprob_max:
        return False
    if sek_seit_beginn is None or sek_seit_beginn <= schonfrist:
        return False
    return True


def strictness_to_min_rms(percent):
    p = min(100.0, max(0.0, float(percent)))
    lo, hi = 0.002, 0.025
    return round(lo * (hi / lo) ** (p / 100.0), 5)


MAX_NORMALIZE_GAIN = 4.0


def normalize_utterance(audio, target_peak=0.9, max_gain=MAX_NORMALIZE_GAIN):
    a = np.asarray(audio, dtype=np.float32)
    if len(a) == 0:
        return a
    peak = float(np.max(np.abs(a)))
    if peak <= 0.0:
        return a
    if peak > 1.0:
        return (a * (target_peak / peak)).astype(np.float32)
    gain = min(target_peak / peak, max_gain)
    if gain <= 1.0:
        return a
    return (a * gain).astype(np.float32)


ANSCHLAG_FENSTER = 25
ANSCHLAG_ANTEIL = 0.70


class AnschlagWaechter:

    def __init__(self, fenster=ANSCHLAG_FENSTER, anteil=ANSCHLAG_ANTEIL,
                 max_gain=MAX_NORMALIZE_GAIN):
        self.fenster = int(fenster)
        self.anteil = float(anteil)
        self.max_gain = float(max_gain)
        self._reihe = {}
        self._erledigt = set()

    def pruefe(self, label, verstaerkung):
        if label in self._erledigt:
            return None
        try:
            gain = float(verstaerkung)
        except (TypeError, ValueError):
            return None
        reihe = self._reihe.setdefault(label, [])
        reihe.append(gain >= self.max_gain - 1e-6)
        if len(reihe) < self.fenster:
            return None
        self._erledigt.add(label)
        quote = sum(1 for x in reihe if x) / float(len(reihe))
        if quote < self.anteil:
            return None
        return (f"zu leise — die Anhebung stand bei {quote * 100:.0f} % der "
                f"ersten {self.fenster} Äusserungen am Anschlag. Lautstärke "
                f"jetzt erhöhen, sonst verwirft das Pegel-Gate einen Teil des "
                f"Gesprächs." + self._reglerhinweis(label))

    @staticmethod
    def _reglerhinweis(label):
        if label == LOOPBACK_LABEL:
            return (" Wirksam ist nur der Regler des Konferenzprogramms im "
                    "Lautstärkemixer — Gesamtlautstärke und Headset-Rad "
                    "ändern die Aufnahme nicht.")
        return ""


LEISE_FENSTER_S = 180.0
LEISE_MIN_S = 60.0
LEISE_RESERVE = 8.0
LEISE_SIGNAL_S = 2.0
LEISE_RUHE_ABSTAND = 2.0
LEISE_LUECKE_S = 5.0


class PegelWaechter:

    def __init__(self, uhr=None, fenster_s=LEISE_FENSTER_S):
        import time as _time
        self._uhr = uhr or _time.monotonic
        self._fenster = float(fenster_s)
        self._kanaele = {}

    def zuruecksetzen(self):
        self._kanaele = {}

    def melde(self, label, rms, schwelle=None, ruhepegel=None):
        jetzt = self._uhr()
        k = self._kanaele.get(label)
        if k is not None and k["reihe"] and jetzt - k["reihe"][-1][0] > LEISE_LUECKE_S:
            k = None
        if k is None:
            k = self._kanaele[label] = {"reihe": [], "start": jetzt, "schwelle": gate_lo(label)}
        try:
            wert = float(rms)
        except (TypeError, ValueError):
            return
        try:
            if schwelle is not None and float(schwelle) > 0:
                k["schwelle"] = float(schwelle)
            else:
                k["schwelle"] = gate_lo(label)
        except (TypeError, ValueError):
            k["schwelle"] = gate_lo(label)
        try:
            ruhe = max(0.0, float(ruhepegel)) if ruhepegel is not None else 0.0
        except (TypeError, ValueError):
            ruhe = 0.0
        ton = wert >= max(STUMM_PEGEL, LEISE_RUHE_ABSTAND * ruhe)
        k["reihe"].append((jetzt, wert, ton))
        grenze = jetzt - self._fenster
        reihe = k["reihe"]
        i = 0
        while i < len(reihe) and reihe[i][0] < grenze:
            i += 1
        if i:
            del reihe[:i]

    def leise(self, label):
        k = self._kanaele.get(label)
        if not k or not k["reihe"]:
            return False
        jetzt = self._uhr()
        reihe = k["reihe"]
        if jetzt - reihe[-1][0] > LEISE_LUECKE_S:
            return False
        if reihe[-1][0] - k["start"] < LEISE_MIN_S - 1e-6:
            return False
        werte = [(t, w, ton) for t, w, ton in reihe if t >= jetzt - self._fenster]
        if len(werte) < 2:
            return False
        if max(w for _, w, _ in werte) >= LEISE_RESERVE * k["schwelle"]:
            return False
        takt = (werte[-1][0] - werte[0][0]) / (len(werte) - 1)
        ton_s = sum(1 for _, _, ton in werte if ton) * takt
        return ton_s >= LEISE_SIGNAL_S - 1e-9


class AdaptiveGate:

    WARMUP_CHUNKS = 20

    def __init__(self, factor=3.0, lo=0.002, hi=0.025):
        self.factor = factor
        self.lo = lo
        self.hi = hi
        self._floor = None
        self._warm = []

    def observe(self, rms):
        rms = max(0.0, float(rms))
        if self._warm is not None:
            self._warm.append(rms)
            self._floor = max(min(self._warm), 1e-5)
            if len(self._warm) >= self.WARMUP_CHUNKS:
                self._warm = None
            return
        if rms < self._floor:
            self._floor += (rms - self._floor) * 0.3
        elif rms < self.threshold():
            self._floor += (rms - self._floor) * 0.05

    def threshold(self):
        if self._floor is None or self._warm is not None:
            return DEFAULT_MIN_RMS
        return min(self.hi, max(self.lo, self._floor * self.factor))

    def ruhepegel(self):
        return float(self._floor) if self._floor is not None else 0.0


STUMM_WARN_SEK = 120.0
WHISPER_ZWEITVERSUCH_SEK = 0.5
FEHLER_MELDETAKT = 5
STUMM_PEGEL = 1e-4
STUMM_RUECKKEHR_SEK = 0.3

GERAETEFOLGE = os.environ.get("TRANSKRIPT_GERAETEFOLGE", "1") != "0"
GERAETEFOLGE_PROBEN = 3
GERAETEFOLGE_ABSTAND_SEK = 0.4
GERAETEFOLGE_RUECKWEG_TAKT_SEK = 2.0
TON_WIEDER_DA = "Ton ist wieder da — die Aufzeichnung läuft."


def ton_meldung_deutsch(msg):
    text = str(msg or "")
    treffer = re.search(r"Failed to start audio device(?::\s*status\s*(-?\d+))?", text, re.I)
    if treffer:
        kennung = treffer.group(1)
        zusatz = (" (macOS-Status " + kennung + ")") if kennung else ""
        return ("Die Tonquelle ließ sich nicht starten" + zusatz + ". Meist fehlt noch "
                "eine Freigabe: den Dialog bestätigen oder unter Systemeinstellungen "
                "→ Datenschutz & Sicherheit freigeben, dann die Aufnahme neu starten.")
    return text


def _ohne_loopback(name):
    n = (name or "").strip()
    if n.lower().endswith("[loopback]"):
        n = n[:-len("[loopback]")].rstrip()
    return n


class StummWache:

    def __init__(self, warn_sek=STUMM_WARN_SEK, pegel=STUMM_PEGEL,
                 rueckkehr_sek=STUMM_RUECKKEHR_SEK):
        self.warn_sek = float(warn_sek)
        self.pegel = float(pegel)
        self.rueckkehr_sek = float(rueckkehr_sek)
        self.stille_sek = 0.0
        self.ton_sek = 0.0
        self._gemeldet = False

    def beobachte(self, spitze, dauer_sek):
        try:
            spitze = float(spitze)
            dauer_sek = float(dauer_sek)
        except (TypeError, ValueError):
            return False
        if dauer_sek <= 0:
            return False
        if spitze >= self.pegel:
            self.ton_sek += dauer_sek
            if self.ton_sek + 1e-9 >= self.rueckkehr_sek or not self.stille_sek:
                self.stille_sek = 0.0
                self._gemeldet = False
            return False
        self.ton_sek = 0.0
        self.stille_sek += dauer_sek
        if self.stille_sek >= self.warn_sek and not self._gemeldet:
            self._gemeldet = True
            return True
        return False

    def zuruecksetzen(self):
        self.stille_sek = 0.0
        self.ton_sek = 0.0
        self._gemeldet = False

    @property
    def ton_bestaetigt(self):
        return self.ton_sek + 1e-9 >= self.rueckkehr_sek and not self.stille_sek

    def meldung(self):
        minuten = max(1, int(round(self.stille_sek / 60.0)))
        return (f"seit {minuten} Minute(n) kein Ton (Pegel 0). "
                f"Stummschaltung, Kabel und Gerätewahl prüfen — sonst wird "
                f"diese Hälfte des Gesprächs nicht aufgezeichnet.")


class SourceCapture(threading.Thread):
    ANKER_SEK = 10.0

    def __init__(self, pa, device_index, label, out_queue, stop_event, vad_aggr=2,
                 on_error=None, partial_queue=None, gate=None, on_level=None,
                 silence_to_flush=None, wav_path=None, pause_event=None,
                 on_lieferluecke=None, on_production_done=None,
                 on_native_cleanup_done=None):
        super().__init__(daemon=True)
        self.production_done = threading.Event()
        self.native_cleanup_done = threading.Event()
        self.on_native_cleanup_done = on_native_cleanup_done
        self.on_production_done = on_production_done
        self._production_lock = threading.Lock()
        self.pa = pa
        self.pause_event = pause_event
        self.pause_quittung = threading.Event()
        self.device_index = device_index
        self.label = label
        self.wav_path = wav_path
        self.silence_to_flush = int(
            silence_to_flush if silence_to_flush is not None
            else (MIC_SILENCE_TO_FLUSH_MS if label == MIC_LABEL
                  else SILENCE_TO_FLUSH_MS))
        self.out_queue = out_queue
        self.stop_event = stop_event
        self.on_error = on_error
        self.on_lieferluecke = on_lieferluecke
        self.partial_queue = partial_queue
        self.gate = gate
        self.on_level = on_level
        self.vad = webrtcvad.Vad(vad_aggr)
        self._stumm = StummWache()
        self._wechsel_ziel = None
        self._geraetesuche_laeuft = False
        self.geraetewechsel = 0
        self._ursprung = None
        self._rueckweg_laeuft = False
        self._warnung_steht = False
        self._letzter_block = None
        self._neustarts = 0
        self._kurzausfaelle = 0
        self._strom_seit = None
        self._stream = None
        self._strom_schliessen = threading.Event()
        self._lese_polling = False
        self._leerlauf_sek = 0.0
        self._im_wiederanlauf = False
        self._stillstand_gemeldet = False
        self.stillstaende = 0

        info = pa.get_device_info_by_index(device_index)
        self.in_rate = int(info["defaultSampleRate"])
        self.channels = int(info["maxInputChannels"]) or 1
        self.fmt = pyaudio.paFloat32
        self.name = info["name"]
        self.kanalauswahl = KanalAuswahl(self.channels)

        self._buf16 = np.zeros(0, dtype=np.float32)

    def _stream_oeffnen(self, device_index):
        info = self.pa.get_device_info_by_index(device_index)
        rate = int(info["defaultSampleRate"])
        channels = int(info["maxInputChannels"]) or 1
        auswahl = KanalAuswahl(channels)
        stream = pa_oeffnen(self.pa, format=self.fmt, channels=channels, rate=rate, input=True,
                            frames_per_buffer=int(rate * 0.05), input_device_index=device_index)
        self._offener_geraetestand = (device_index, rate, channels, info["name"], auswahl)
        return stream

    def _melde(self, text):
        if not self.on_error:
            return
        try:
            self.on_error(self.label, text)
        except Exception:
            pass

    def _ersatzgeraet(self):
        try:
            self.pa.get_device_info_by_index(self.device_index)
            return self.device_index
        except Exception:
            pass
        try:
            neu = (default_loopback_index(self.pa) if self.label == LOOPBACK_LABEL
                   else default_mic_index(self.pa))
        except Exception:
            neu = None
        return neu

    def _geraet_uebernehmen(self, index):
        try:
            stand = getattr(self, "_offener_geraetestand", None)
            if stand is not None and stand[0] == index:
                self._offener_geraetestand = None
                _, rate, channels, name, auswahl = stand
            else:
                info = self.pa.get_device_info_by_index(index)
                rate = int(info["defaultSampleRate"])
                channels = int(info["maxInputChannels"]) or 1
                name = info["name"]
                auswahl = KanalAuswahl(channels)
            self.in_rate, self.channels, self.name, self.kanalauswahl = rate, channels, name, auswahl
        except Exception:
            pass

    def _geraetesuche_starten(self):
        if (self.label != LOOPBACK_LABEL or not GERAETEFOLGE
                or aufnahmepegel is None or self._geraetesuche_laeuft):
            return
        self._geraetesuche_laeuft = True
        threading.Thread(target=self._geraetesuche, daemon=True,
                         name=f"Geraetesuche {self.label}").start()

    def _geraetesuche(self):
        try:
            proben = []
            for i in range(GERAETEFOLGE_PROBEN):
                if i and self.stop_event.wait(GERAETEFOLGE_ABSTAND_SEK):
                    return
                proben.append(aufnahmepegel.wiedergabe_spitzen())
            name = aufnahmepegel.tongeraet_neben(self.name, proben)
            if not name:
                return
            with PA_SPERRE:
                if self.stop_event.is_set() or pa_beendet(self.pa):
                    return
                index = loopback_index_fuer(self.pa, name)
            if index is not None and index != self.device_index:
                self._wechsel_ziel = (index, name)
        except Exception:
            pass
        finally:
            self._geraetesuche_laeuft = False

    def _geraetewechsel(self, stream):
        ziel, self._wechsel_ziel = self._wechsel_ziel, None
        if ziel is None:
            return stream
        index, name = ziel
        try:
            neu = self._stream_oeffnen(index)
        except Exception as e:
            self._melde(f"Ton läuft gerade über „{name}“, der Mitschnitt ließ "
                        f"sich dort nicht öffnen ({e}) — bitte die Ausgabe im "
                        f"Call-Programm auf das mitgehörte Gerät stellen.")
            return stream
        strom_schliessen(stream, self.pa)
        zurueck = self._ursprung is not None and index == self._ursprung[0]
        if self._ursprung is None:
            self._ursprung = (self.device_index, _ohne_loopback(self.name))
        self._geraet_uebernehmen(index)
        self.device_index = index
        self._stream = neu
        self._strom_seit = time.monotonic()
        self._stumm.zuruecksetzen()
        self.geraetewechsel += 1
        if zurueck:
            self._ursprung = None
            self._melde(f"Am mitgehörten Gerät „{name}“ läuft wieder Ton — "
                        f"der Mitschnitt hört wieder dort mit.")
        else:
            self._melde(f"Der Ton lief über „{name}“, nicht über das mitgehörte "
                        f"Gerät — der Mitschnitt hört jetzt dort mit.")
            self._rueckweg_starten()
        return neu

    def _rueckweg_starten(self):
        if (self._ursprung is None or aufnahmepegel is None
                or self._rueckweg_laeuft):
            return
        self._rueckweg_laeuft = True
        threading.Thread(target=self._rueckweg_wache, daemon=True,
                         name=f"Rueckweg {self.label}").start()

    def _rueckweg_wache(self):
        try:
            schwelle = getattr(aufnahmepegel, "TON_SCHWELLE", 1e-3)
            while (self._ursprung is not None
                   and not self.stop_event.wait(GERAETEFOLGE_RUECKWEG_TAKT_SEK)):
                ursprung = self._ursprung
                if ursprung is None:
                    return
                ton = 0
                for i in range(GERAETEFOLGE_PROBEN):
                    if i and self.stop_event.wait(GERAETEFOLGE_ABSTAND_SEK):
                        return
                    try:
                        runde = aufnahmepegel.wiedergabe_spitzen()
                    except Exception:
                        runde = []
                    if any(aufnahmepegel._namen_passen(n, ursprung[1])
                           and s >= schwelle for n, s in runde):
                        ton += 1
                    else:
                        break
                if ton == GERAETEFOLGE_PROBEN and self._wechsel_ziel is None:
                    self._wechsel_ziel = ursprung
                    return
        except Exception:
            pass
        finally:
            self._rueckweg_laeuft = False

    def stillstand_sek(self, jetzt=None):
        if self.label != MIC_LABEL or self._letzter_block is None \
                or self._im_wiederanlauf:
            return 0.0
        jetzt = time.monotonic() if jetzt is None else jetzt
        return max(0.0, jetzt - self._letzter_block)

    def _lieferwache(self):
        while not self.stop_event.wait(LIEFERWACHE_TAKT_SEK):
            if not self.is_alive():
                return
            sek = self.stillstand_sek()
            if sek < LIEFER_STILLSTAND_SEK or self._stillstand_gemeldet:
                continue
            self._stillstand_gemeldet = True
            self.stillstaende += 1
            self._warnung_steht = True
            self._melde(f"Mikrofon liefert seit {sek:.0f} s keine Daten mehr "
                        f"(Lesevorgang hängt) — der Strom wird neu aufgebaut.")
            self._strom_schliessen.set()

    def _lies_block(self, stream, n):
        if not self._lese_polling:
            return stream.read(n, exception_on_overflow=False)
        beginn = time.monotonic()
        while True:
            if self._strom_schliessen.is_set():
                self._strom_schliessen.clear()
                raise OSError("Lesevorgang haengt - Strom wird vom Lesefaden "
                              "geschlossen (Lieferwache)")
            try:
                bereit = int(stream.get_read_available())
            except Exception:
                return stream.read(n, exception_on_overflow=False)
            if bereit >= n or (bereit > 0
                               and time.monotonic() - beginn >= LESE_TEILBLOCK_SEK):
                return stream.read(min(n, bereit), exception_on_overflow=False)
            if self.stop_event.wait(LESE_POLL_SEK):
                return None
            if self.label != MIC_LABEL and not bereit:
                vergangen = time.monotonic() - beginn
                if vergangen >= LESE_LEERLAUF_SEK:
                    self._leerlauf_sek = vergangen
                    return b""

    def _nach_lesefehler(self, stream, fehler):
        self._im_wiederanlauf = True
        try:
            return self._nach_lesefehler_innen(stream, fehler)
        finally:
            self._im_wiederanlauf = False

    def _nach_lesefehler_innen(self, stream, fehler):
        strom_schliessen(stream, self.pa)

        jetzt = time.monotonic()
        gesund = (self._strom_seit is not None
                  and jetzt - self._strom_seit >= STREAM_GESUND_SEK)
        self._kurzausfaelle = 0 if gesund else self._kurzausfaelle
        self._kurzausfaelle += 1
        if self._kurzausfaelle > MAX_STREAM_NEUSTARTS:
            self._melde(f"Tonquelle nach {MAX_STREAM_NEUSTARTS} Versuchen nicht "
                        f"wiederhergestellt ({fehler}) — diese Hälfte des "
                        f"Gesprächs wird ab jetzt nicht mehr aufgezeichnet.")
            return None

        beginn = jetzt
        versuch = 0
        while True:
            pause = (STREAM_NEUSTART_PAUSEN[versuch]
                     if versuch < len(STREAM_NEUSTART_PAUSEN)
                     else STREAM_NEUSTART_DAUERPAUSE)
            versuch += 1
            self._neustarts += 1
            if self.stop_event.wait(pause):
                return None
            if time.monotonic() - beginn > STREAM_WIEDERANLAUF_DECKEL_SEK:
                break
            melden = versuch <= len(STREAM_NEUSTART_PAUSEN)

            index = self._ersatzgeraet()
            if index is None:
                if melden:
                    self._melde(f"Tonquelle weggefallen ({fehler}), kein "
                                f"Ersatzgerät gefunden — Versuch {versuch}, "
                                f"es wird weiter probiert.")
                continue
            try:
                neu = self._stream_oeffnen(index)
            except Exception as e:
                if melden:
                    self._melde(f"Tonquelle ließ sich nicht wieder öffnen ({e}) — "
                                f"Versuch {versuch}, es wird weiter probiert.")
                continue

            gewechselt = (index != self.device_index)
            self._geraet_uebernehmen(index)
            self.device_index = index
            self._letzter_block = time.monotonic()
            self._strom_seit = self._letzter_block
            self._stream = neu
            self._stillstand_gemeldet = False
            self._wiederanlauf_meldung = (
                f"Tonquelle war weg ({fehler}) und läuft wieder nach "
                f"{time.monotonic() - beginn:.0f} s — Versuch {versuch}"
                + (", jetzt über das Standardgerät." if gewechselt else "."))
            return neu

        self._melde(f"Tonquelle nach {STREAM_WIEDERANLAUF_DECKEL_SEK / 60:.0f} "
                    f"Minuten nicht wiederhergestellt ({fehler}) — diese Hälfte "
                    f"des Gesprächs wird ab jetzt nicht mehr aufgezeichnet.")
        return None

    def stille_einspielen(self, sek=None):
        if self.label != LOOPBACK_LABEL:
            return False
        sek = STILLE_WECKEN_SEK if sek is None else sek
        try:
            with PA_SPERRE:
                if pa_beendet(self.pa):
                    return False
                info = self.pa.get_device_info_by_index(self.device_index)
                name = (info.get("name") or "").strip()
                if not name.lower().endswith("[loopback]"):
                    return False
                ziel, host = _ohne_loopback(name), info.get("hostApi")
                index = geraet = None
                for i in range(int(self.pa.get_device_count())):
                    d = self.pa.get_device_info_by_index(i)
                    if (int(d.get("maxOutputChannels") or 0) > 0
                            and d.get("hostApi") == host
                            and (d.get("name") or "").strip() == ziel):
                        index, geraet = i, d
                        break
                if index is None:
                    return False
                rate = int(geraet["defaultSampleRate"])
                kanaele = int(geraet["maxOutputChannels"]) or 2
                strom = pa_oeffnen(self.pa, format=pyaudio.paFloat32, channels=kanaele,
                                   rate=rate, output=True, output_device_index=index)
            try:
                strom.write(bytes(4 * kanaele * max(1, int(rate * sek))))
            finally:
                strom_schliessen(strom, self.pa)
            return True
        except Exception:
            return False

    def _production_finished(self):
        with self._production_lock:
            if self.production_done.is_set():
                return
            self.production_done.set()
        callback = self.on_production_done
        if callback:
            try:
                callback(self)
            except Exception:
                pass

    def run(self):
        try:
            self._run_capture()
        except Exception:
            self._melde("Abschluss der Tonquelle fehlgeschlagen.")
        finally:
            try:
                self._production_finished()
            finally:
                with self._production_lock:
                    notify = not self.native_cleanup_done.is_set()
                    self.native_cleanup_done.set()
                if notify and self.on_native_cleanup_done:
                    try:
                        self.on_native_cleanup_done(self)
                    except Exception:
                        pass

    def _run_capture(self):
        try:
            stream = self._stream_oeffnen(self.device_index)
        except Exception as e:
            if self.on_error:
                try:
                    self.on_error(self.label,
                                  f"{e} — diese Quelle läuft nicht.")
                except Exception:
                    pass
            return

        self._stream = stream
        self._geraet_uebernehmen(self.device_index)
        self._letzter_block = time.monotonic()
        self._strom_seit = self._letzter_block
        self._lese_polling = True
        if self.label == MIC_LABEL and LIEFER_STILLSTAND_SEK > 0:
            threading.Thread(target=self._lieferwache, daemon=True,
                             name=f"Lieferwache {self.label}").start()

        wav = None
        wav_aktiv = False
        anker = None
        anker_aktiv = False
        geschrieben = 0
        naechster_anker = 0.0
        if self.wav_path:
            try:
                import wave
                wav = wave.open(self.wav_path, "wb")
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(TARGET_RATE)
                wav_aktiv = True
            except Exception:
                wav_aktiv = False
                self._melde('Messmodus-Tonmitschnitt fehlgeschlagen; die Live-Erkennung laeuft weiter.')
            if wav_aktiv:
                try:
                    anker = open(os.path.splitext(self.wav_path)[0] + "_zeit.tsv",
                                 "w", encoding="utf-8")
                    anker.write("sample\tunixzeit\tuhrzeit\n")
                    anker_aktiv = True
                except Exception:
                    anker_aktiv = False
                    self._melde('Messmodus-Zeitanker fehlgeschlagen; der Tonmitschnitt laeuft weiter ohne neue Zeitanker.')

        letzte_marke = -1

        def marke_setzen():
            nonlocal anker_aktiv, letzte_marke
            if not anker_aktiv or geschrieben == letzte_marke:
                return
            letzte_marke = geschrieben
            try:
                jetzt = time.time()
                anker.write(f"{geschrieben}\t{jetzt:.3f}\t"
                            f"{datetime.fromtimestamp(jetzt).strftime('%H:%M:%S.%f')[:-3]}\n")
                anker.flush()
            except Exception:
                anker_aktiv = False
                self._melde('Messmodus-Zeitanker fehlgeschlagen; der Tonmitschnitt laeuft weiter ohne neue Zeitanker.')

        speech_frames = []
        segment_beginn = None
        letzter_block_mono = None
        preroll = deque(maxlen=PREROLL_FRAMES)
        triggered = False
        silence_ms = 0
        spoken_ms = 0
        partial_ms = 0

        def flush():
            nonlocal speech_frames, triggered, silence_ms, spoken_ms, partial_ms, segment_beginn
            if speech_frames and spoken_ms >= MIN_UTTERANCE_MS:
                audio = np.concatenate(speech_frames).astype(np.float32)
                beginn = segment_beginn
                self.out_queue.put((beginn, self.label, audio))
            speech_frames = []
            segment_beginn = None
            triggered = False
            silence_ms = 0
            spoken_ms = 0
            partial_ms = 0

        def mitschreiben(samples):
            nonlocal wav_aktiv, geschrieben, naechster_anker
            if not wav_aktiv or not len(samples):
                return
            try:
                if geschrieben == 0:
                    marke_setzen()
                wav.writeframes(
                    (np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
                geschrieben += len(samples)
                if geschrieben / TARGET_RATE >= naechster_anker:
                    naechster_anker = (geschrieben / TARGET_RATE
                                       + float(self.ANKER_SEK))
                    marke_setzen()
            except Exception:
                wav_aktiv = False
                self._melde('Messmodus-Tonmitschnitt fehlgeschlagen; die Live-Erkennung laeuft weiter.')

        pausiert = False
        try:
            while not self.stop_event.is_set():
                if self._wechsel_ziel is not None:
                    flush()
                    stream = self._geraetewechsel(stream)
                    preroll.clear()
                    self._buf16 = np.zeros(0, dtype=np.float32)
                try:
                    raw = self._lies_block(stream, int(self.in_rate * 0.05))
                    if raw is None:
                        break
                except Exception as lesefehler:
                    flush()
                    stream = self._nach_lesefehler(stream, lesefehler)
                    if stream is None:
                        return
                    preroll.clear()
                    self._buf16 = np.zeros(0, dtype=np.float32)
                    continue
                block_zeit = time.time()
                self._letzter_block = time.monotonic()
                self._stillstand_gemeldet = False
                mono = (to_mono_f32(raw, self.channels, self.fmt,
                                    auswahl=self.kanalauswahl)
                        if raw else np.zeros(0, dtype=np.float32))
                block_dauer = len(mono) / float(self.in_rate)
                if len(mono) and letzter_block_mono is not None:
                    luecke = self._letzter_block - letzter_block_mono - block_dauer
                    if luecke > 0.5 and self.on_lieferluecke is not None:
                        try:
                            self.on_lieferluecke(self.label, block_zeit, luecke)
                        except Exception:
                            pass
                if len(mono):
                    letzter_block_mono = self._letzter_block
                    meldung = getattr(self, "_wiederanlauf_meldung", None)
                    if meldung:
                        self._wiederanlauf_meldung = None
                        self._melde(meldung)
                if self.pause_event is not None and self.pause_event.is_set():
                    if not pausiert:
                        pausiert = True
                        flush()
                        preroll.clear()
                        self._buf16 = np.zeros(0, dtype=np.float32)
                        self.pause_quittung.set()
                    mitschreiben(np.zeros(len(resample_to_16k(mono, self.in_rate)),
                                          dtype=np.float32))
                    if self.on_level is not None:
                        try:
                            self.on_level(self.label, 0.0)
                        except Exception:
                            pass
                    continue
                if pausiert:
                    pausiert = False
                    self.pause_quittung.clear()
                    self._stumm.stille_sek = 0.0
                leerlauf, self._leerlauf_sek = self._leerlauf_sek, 0.0
                if len(mono) or leerlauf:
                    spitze = float(np.max(np.abs(mono))) if len(mono) else 0.0
                    dauer = len(mono) / float(self.in_rate) if len(mono) else leerlauf
                    if self._stumm.beobachte(spitze, dauer):
                        if self.on_error:
                            try:
                                self.on_error(self.label, self._stumm.meldung())
                            except Exception:
                                pass
                        self._warnung_steht = True
                        self._geraetesuche_starten()
                    elif self._warnung_steht and self._stumm.ton_bestaetigt:
                        self._warnung_steht = False
                        self._melde(TON_WIEDER_DA)
                if not len(mono):
                    if self.on_level is not None:
                        try:
                            self.on_level(self.label, 0.0)
                        except Exception:
                            pass
                    if triggered and leerlauf:
                        silence_ms += int(leerlauf * 1000)
                        if silence_ms >= self.silence_to_flush:
                            flush()
                    if not triggered:
                        preroll.clear()
                    continue
                if len(mono) and (self.gate is not None or self.on_level is not None):
                    rms = float(np.sqrt(np.mean(mono ** 2)))
                    if self.gate is not None:
                        self.gate.observe(rms)
                    if self.on_level is not None:
                        try:
                            self.on_level(self.label, rms)
                        except Exception:
                            pass
                frisch = resample_to_16k(mono, self.in_rate)
                mitschreiben(frisch)
                self._buf16 = np.concatenate([self._buf16, frisch])

                while len(self._buf16) >= VAD_FRAME_SAMPLES:
                    frame_beginn = block_zeit - len(self._buf16) / TARGET_RATE
                    frame = self._buf16[:VAD_FRAME_SAMPLES]
                    self._buf16 = self._buf16[VAD_FRAME_SAMPLES:]

                    pcm16 = (np.clip(frame, -1, 1) * 32767).astype(np.int16).tobytes()
                    is_speech = self.vad.is_speech(pcm16, TARGET_RATE)

                    if not triggered:
                        preroll.append((frame, frame_beginn))
                        if is_speech:
                            triggered = True
                            segment_beginn = preroll[0][1]
                            speech_frames = [f for f, _ in preroll]
                            preroll.clear()
                            spoken_ms = VAD_FRAME_MS * len(speech_frames)
                            silence_ms = 0
                    else:
                        speech_frames.append(frame)
                        spoken_ms += VAD_FRAME_MS
                        partial_ms += VAD_FRAME_MS
                        if self.partial_queue is not None and partial_ms >= PARTIAL_INTERVAL_MS:
                            partial_ms = 0
                            try:
                                snap = tail_frames(speech_frames, PARTIAL_MAX_MS)
                                self.partial_queue.put_nowait(
                                    (self.label,
                                     np.concatenate(snap).astype(np.float32)))
                            except Exception:
                                pass
                        if is_speech:
                            silence_ms = 0
                        else:
                            silence_ms += VAD_FRAME_MS
                            if silence_ms >= self.silence_to_flush:
                                flush()
                        if spoken_ms >= MAX_UTTERANCE_MS:
                            flush()
        except Exception as e:
            self._melde(f"{e} — diese Quelle läuft nicht mehr.")
        finally:
            try:
                flush()
            finally:
                self._production_finished()
            if wav is not None:
                if wav_aktiv:
                    marke_setzen()
                try:
                    wav.close()
                except Exception:
                    pass
            if anker is not None:
                try:
                    anker.close()
                except Exception:
                    pass
            if stream is not None:
                strom_schliessen(stream, self.pa)


DIAGNOSE_SPALTEN = (
    "zeit", "unixzeit", "kanal", "dauer_s", "peak_rms", "verstaerkung", "schwelle",
    "sprache", "avg_logprob", "no_speech", "compression", "woerter",
    "woerter_pro_sek", "prompt_zeichen",
    "diar_sim", "diar_label", "diar_neu", "diar_darf_neu", "diar_sprecher",
    "ergebnis", "text",
    "diar_label_online", "ergebnis_online", "lieferluecke_s",
)

STIMMVEKTOR_SPALTEN = (
    "unixzeit", "dauer_s", "label", "sim", "neu", "darf_neu", "sprecher", "vektor",
)


class Transcriber(threading.Thread):
    def __init__(self, model, in_queue, stop_event, language, lock,
                 min_rms=DEFAULT_MIN_RMS, out_path=None, on_utterance=None,
                 diarize=None, initial_prompt=None, min_rms_for=None,
                 normalize=False, allowed_languages=AUTO_ALLOWED_LANGUAGES,
                 kontext_zeichen=KONTEXT_ZEICHEN, hotwords="standard",
                 kontext_pause=KONTEXT_PAUSE_SEK, diagnose_path=None,
                 marke_minuten=MARKE_MINUTEN, marke_pause_sek=MARKE_PAUSE_SEK,
                 stimmvektor_path=None, on_hinweis=None, mixer_lesen=None,
                 on_accepted_audio=None, mithoer_locker=None):
        super().__init__(daemon=True)
        self.on_hinweis = on_hinweis
        self.on_accepted_audio = on_accepted_audio
        self.mixer_lesen = mixer_lesen
        self._anschlag = (AnschlagWaechter()
                          if os.environ.get("TRANSKRIPT_ANSCHLAGWARNUNG", "1") != "0"
                          else None)
        self.marke_minuten = marke_minuten
        self.marke_pause_sek = marke_pause_sek
        self._marke_start = None
        self._marke_naechste = None
        self._marken_offen = []
        self._pause_seit = None
        self.model = model
        self.in_queue = in_queue
        self.stop_event = stop_event
        self.language = language
        self.allowed_languages = allowed_languages
        self.lock = lock
        self.min_rms = min_rms
        self.min_rms_for = min_rms_for
        self.normalize = normalize
        self.out_path = out_path
        self.on_utterance = on_utterance
        self.diarize = diarize
        self.initial_prompt = initial_prompt
        self.kontext_zeichen = int(kontext_zeichen or 0)
        self.kontext_pause = float(kontext_pause or 0)
        if hotwords == "standard":
            hotwords = standard_hotwords()
        self.hotwords = hotwords or None
        self._hotwords_moeglich = True
        self.lines = []
        self._rueckblick_ab = 0
        self._rb_cache = {}
        self._letztes_ende = None
        self._last_spk = None
        self._diar_allow_new = True
        self._rep_guard = RepetitionGuard()
        self._mithoer = (MithoerWaechter(hoerfehler_locker=mithoer_locker)
                         if os.environ.get("TRANSKRIPT_MITHOEREN", "1") != "0" else None)
        self._wartend = deque()
        self.diagnose_path = diagnose_path
        self._diagnose = None
        self._diagnose_sperre = threading.Lock()
        self.stimmvektor_path = stimmvektor_path
        self._stimmvektoren = None
        self._diar_spur = None
        self._fehlerarten = set()
        self._gescheiterte = 0

    HINWEIS_ERGEBNIS = "Hinweis"
    _diagnose_sperre = threading.Lock()
    _mithoer = None
    _wartend = ()

    def _notiere_hinweis(self, label, hinweis, ts=None):
        if not self._diagnose:
            return
        self._notiere(self.HINWEIS_ERGEBNIS, ts if ts is not None else time.time(),
                      label, np.zeros(0, dtype=np.float32), 0.0,
                      text=hinweis, roh_peak=0.0)

    def _notiere(self, ergebnis, ts, label, audio, thr, text="", segs=None,
                 prompt="", sprache="", roh_peak=None, verstaerkung=1.0, diar=None,
                 lieferluecke_s=""):
        if not self._diagnose:
            return
        dauer = len(audio) / TARGET_RATE if len(audio) else 0.0
        segs = segs or []
        logp = min((getattr(s, "avg_logprob", 0.0) or 0.0 for s in segs), default="")
        nosp = max((getattr(s, "no_speech_prob", 0.0) or 0.0 for s in segs), default="")
        comp = max((getattr(s, "compression_ratio", 0.0) or 0.0 for s in segs), default="")
        woerter = len(text.split())
        if roh_peak is None:
            roh_peak = float(peak_rms(audio)) if len(audio) else 0.0

        def z(v, n=3):
            return f"{v:.{n}f}" if isinstance(v, float) else ("" if v == "" else str(v))
        felder = [
            datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3], f"{ts:.3f}",
            label, z(dauer, 2),
            z(float(roh_peak), 5), z(float(verstaerkung), 2), z(float(thr), 5),
            sprache, z(logp), z(nosp), z(comp), str(woerter),
            z(woerter / dauer if dauer > 0 else 0.0, 2),
            str(len(prompt or "")),
        ] + self._diar_felder(diar) + [
            ergebnis,
            (text or "").replace("\t", " ").replace("\n", " "),
        ]
        felder += [felder[15], ergebnis, z(lieferluecke_s)]
        try:
            with self._diagnose_sperre:
                self._diagnose.write("\t".join(felder) + "\n")
                self._diagnose.flush()
        except Exception:
            pass

    @staticmethod
    def _diar_felder(diar):
        if not diar:
            return ["", "", "", "", ""]
        sim = diar.get("sim")
        return [
            "" if sim is None else f"{float(sim):.4f}",
            str(diar.get("label") or ""),
            "1" if diar.get("neu") else "0",
            "1" if diar.get("darf_neu") else "0",
            str(int(diar.get("sprecher") or 0)),
        ]

    def _notiere_stimmvektor(self, ts, audio, diar):
        if not self._stimmvektoren or not diar:
            return
        vektor = diar.get("vektor")
        if vektor is None:
            return
        sim = diar.get("sim")
        felder = [
            f"{ts:.3f}",
            f"{len(audio) / TARGET_RATE:.2f}" if len(audio) else "0.00",
            str(diar.get("label") or ""),
            "" if sim is None else f"{float(sim):.4f}",
            "1" if diar.get("neu") else "0",
            "1" if diar.get("darf_neu") else "0",
            str(int(diar.get("sprecher") or 0)),
            ",".join(f"{float(v):.6f}" for v in np.asarray(vektor).ravel()),
        ]
        try:
            self._stimmvektoren.write("\t".join(felder) + "\n")
            self._stimmvektoren.flush()
        except Exception:
            pass

    def _sprecher(self, audio, text):
        darf_neu = (
            len(audio) >= TARGET_RATE * NEUER_SPRECHER_MIN_MS // 1000
            and len(text.split()) >= NEUER_SPRECHER_MIN_WOERTER
            and not is_filler_phrase(text)
        )
        if self._diar_allow_new:
            try:
                spk = self.diarize(audio, allow_new=darf_neu)
            except TypeError:
                self._diar_allow_new = False
            else:
                self._diar_spur = self._spur_der_galerie()
                return spk
        spk = self.diarize(audio)
        self._diar_spur = self._spur_der_galerie()
        return spk

    def _spur_der_galerie(self):
        gallery = getattr(self.diarize, "gallery", None)
        return getattr(gallery, "letzte_zuordnung", None) if gallery is not None else None

    def _marken_pruefen(self, ts):
        if self._marke_start is None:
            self._marke_start = ts
            if self.marke_minuten > 0:
                self._marke_naechste = ts + self.marke_minuten * 60
            return

        marken = []
        if (self.marke_minuten > 0 and self._marke_naechste is not None
                and ts >= self._marke_naechste):
            while ts >= self._marke_naechste:
                faellig = self._marke_naechste
                self._marke_naechste += self.marke_minuten * 60
            minuten = int(round((faellig - self._marke_start) / 60))
            marken.append((faellig, sprache.tr(f"{MARKE_ZEIT} {minuten} Minuten")))

        if (self.marke_pause_sek > 0 and self._letztes_ende is not None
                and ts - self._letztes_ende > self.marke_pause_sek):
            pause = ts - self._letztes_ende
            wie_lang = (f"{pause/60:.0f} Minuten" if pause >= 90
                        else f"{pause:.0f} Sekunden")
            marken.append((self._letztes_ende, sprache.tr(f"{MARKE_PAUSE} {wie_lang} Pause")))

        self._marken_offen.extend(marken)

    def _pausenmarke(self, f, ts, steuer):
        if steuer == PAUSE_BEGINN:
            self._pause_seit = ts
            self._marken_offen.append((ts, sprache.tr(f"{MARKE_PAUSE} Aufnahme pausiert")))
        else:
            dauer = ts - self._pause_seit if self._pause_seit is not None else 0.0
            self._pause_seit = None
            wie_lang = (f"{dauer/60:.0f} Minuten" if dauer >= 90
                        else f"{dauer:.0f} Sekunden")
            self._marken_offen.append(
                (ts, sprache.tr(f"{MARKE_PAUSE} Aufnahme fortgesetzt nach {wie_lang}")))
            self._letztes_ende = None
        self._marken_ausgeben(f)
        if steuer == PAUSE_ENDE:
            self._rueckblick_ab = len(self.lines)

    def _protokoll_schreiben(self, f, text):
        if f is None:
            return
        try:
            f.write(text)
            f.flush()
        except (OSError, ValueError) as exc:
            self.schreibfehler = True
            self._melde_hinweis_einmal(
                "Protokoll", "Die Protokolldatei konnte nicht geschrieben werden "
                f"({type(exc).__name__}). Erkannter Text bleibt in der Sitzung; "
                "die Datei ist möglicherweise unvollständig.", art="Protokoll-Schreiben")

    def _marken_ausgeben(self, f):
        while self._marken_offen:
            zeitpunkt, label = self._marken_offen.pop(0)
            clock = datetime.fromtimestamp(zeitpunkt).strftime("%H:%M:%S")
            self._protokoll_schreiben(f, f"[{clock}] **{label}**\n\n")
            self.lines.append((clock, label, ""))
            if self.on_utterance:
                try:
                    self.on_utterance(clock, label, "", zeitpunkt)
                except Exception:
                    pass

    def _faden_pruefen(self, ts):
        if (self.kontext_pause > 0 and self._letztes_ende is not None
                and ts - self._letztes_ende > self.kontext_pause):
            self._rueckblick_ab = len(self.lines)

    @staticmethod
    def _kanal(label):
        lbl = (label or "").strip()
        return LOOPBACK_LABEL if lbl.startswith(LOOPBACK_LABEL) else lbl

    def _prompt_mit_rueckblick(self, kanal=None):
        basis = self.initial_prompt or ""
        kontext_zeichen = rueckblick_zeichen(kanal, self.kontext_zeichen)
        if not kontext_zeichen or not self.lines:
            return basis
        vorlagen = self._rueckblick_vorlagen(kanal)
        gebraucht, summe = 0, 0
        for t in reversed(vorlagen):
            gebraucht += 1
            summe += len(t) + 1
            if summe - 1 >= kontext_zeichen:
                break
        rueckblick = " ".join(vorlagen[len(vorlagen) - gebraucht:])[-kontext_zeichen:]
        if not rueckblick:
            return basis
        return (basis + " " + rueckblick).strip() if basis else rueckblick

    def _rueckblick_vorlagen(self, kanal):
        lines = self.lines
        ab = self._rueckblick_ab
        zs = self._rb_cache.get(kanal)
        if (zs is None or zs["ab"] != ab or zs["liste"] is not lines
                or (zs["pos"] > ab and (len(lines) < zs["pos"]
                                        or lines[zs["pos"] - 1] is not zs["letzte"]))):
            zs = {"ab": ab, "liste": lines, "pos": ab, "letzte": None,
                  "gesehen": set(), "vorlagen": []}
            self._rb_cache[kanal] = zs
        for i in range(zs["pos"], len(lines)):
            zeile = lines[i]
            zs["pos"], zs["letzte"] = i + 1, zeile
            _, lbl, t = zeile
            if kanal is not None and self._kanal(lbl) != kanal:
                continue
            sauber = re.sub(
                r"\s*\[(?:oder|or)\s+[^\]]+\]", "", t or "", flags=re.I)
            sauber = " ".join(re.sub(
                r"\s*\((?:unklar|unverständlich|unverstaendlich)\)", " ",
                sauber, flags=re.I).split())
            if not taugt_als_rueckblick(sauber):
                continue
            n = _normalize_phrase(sauber)
            if n in zs["gesehen"]:
                continue
            zs["gesehen"].add(n)
            zs["vorlagen"].append(sauber)
        return zs["vorlagen"]

    def _transcribe(self, audio, prompt):
        prompt = kappe_prompt_auf_fenster(prompt)
        kw = dict(language=self.language, beam_size=5, vad_filter=True,
                  condition_on_previous_text=False,
                  initial_prompt=prompt or None)
        if self.hotwords and self._hotwords_moeglich:
            try:
                return self.model.transcribe(audio, hotwords=self.hotwords, **kw)
            except TypeError:
                self._hotwords_moeglich = False
        return self.model.transcribe(audio, **kw)

    def _transcribe_independent(self, audio):
        return self.model.transcribe(
            audio, language=self.language, beam_size=5, vad_filter=True,
            condition_on_previous_text=False, initial_prompt=None)

    def _rettung_ohne_rueckblick(self, audio, roh, roh_peak):
        if not roh or roh_peak is None or float(roh_peak) < RETTUNG_MIN_PEAK:
            return ""
        if len(audio) / TARGET_RATE < RETTUNG_MIN_DAUER_S:
            return ""
        try:
            with self.lock:
                segs, _info = self._transcribe_independent(audio)
                prompt = getattr(self, "initial_prompt", "") or ""
                text = " ".join(s.text.strip() for s in segs
                                if should_keep_segment(s, initial_prompt=prompt)).strip()
        except Exception:
            return ""
        text = strip_hallucinations(text)
        text = strip_prompt_tail(text, prompt)
        text = kuerze_wortschleifen(text)
        return apply_name_corrections(text)

    def _transcribe_rettung(self, audio):
        """Rettungs-Dekodierung ohne Rückblick-Prompt und ohne Silero-VAD bei
        leicht erhöhter Temperatur (defensiv gegen Backends ohne Tupel- oder
        Temperatur-Parameter)."""
        kw = dict(language=getattr(self, "language", None), beam_size=5,
                  vad_filter=False, condition_on_previous_text=False,
                  initial_prompt=None)
        temps = RETTUNG_RETRY_TEMPERATUREN
        if isinstance(temps, (tuple, list)) and temps:
            versuche = (temps, temps[0], None)
        elif temps is not None:
            versuche = (temps, None)
        else:
            versuche = (None,)
        for temp in versuche:
            try:
                if temp is None:
                    return self.model.transcribe(audio, **kw)
                return self.model.transcribe(audio, temperature=temp, **kw)
            except (TypeError, ValueError):
                if temp is None:
                    raise

    def _rettung_ohne_vad(self, audio, roh_peak):
        """Rettungs-Zweitlauf bei langem, lautem Audio mit leerem Ergebnis.

        Hängt ein kurzes Stille-Polster im RAM an, schaltet Silero-VAD aus und
        dekodiert ohne Prompt mit leicht erhöhter Temperatur. Geretteter Text
        läuft durch alle Filter und trägt sichtbar '(unklar)'."""
        if roh_peak is None or float(roh_peak) < RETTUNG_MIN_PEAK:
            return ""
        dauer = len(audio) / TARGET_RATE
        if dauer < RETTUNG_RETRY_MIN_DAUER_S:
            return ""
        polster_n = int(round(TARGET_RATE * RETTUNG_STILLE_POLSTER_S))
        basis = np.asarray(audio, dtype=np.float32)
        gepolstert = (np.concatenate([basis, np.zeros(polster_n, dtype=np.float32)])
                      if polster_n > 0 else basis)
        prompt = getattr(self, "initial_prompt", "") or ""
        try:
            with self.lock:
                segs, info = self._transcribe_rettung(gepolstert)
                segs = list(segs)
        except Exception:
            return ""
        if not language_is_allowed(info, getattr(self, "language", None),
                                   getattr(self, "allowed_languages", None)):
            return ""
        text = " ".join(s.text.strip() for s in segs
                        if should_keep_segment(s, initial_prompt=prompt)).strip()
        text = strip_hallucinations(text)
        text = strip_prompt_tail(text, prompt)
        text = kuerze_wortschleifen(text)
        text = apply_name_corrections(text)
        if not text or ist_unmoegliches_tempo(text, dauer):
            return ""
        return text if "(unklar)" in text else f"{text} (unklar)"

    def _melde_hinweis_einmal(self, label, hinweis, art, ts=None):
        try:
            self._notiere_hinweis(label, hinweis, ts=ts)
        except Exception:
            pass
        if art in self._fehlerarten:
            return
        self._fehlerarten.add(art)
        if self.on_hinweis:
            try:
                self.on_hinweis(label, hinweis)
            except Exception:
                pass

    def _verarbeitung_gescheitert(self, item, exc, f=None):
        art = type(exc).__name__
        label, ts = "", None
        if isinstance(item, tuple) and len(item) >= 2:
            ts, label = item[0], item[1]
        if not isinstance(ts, (int, float)):
            ts = None
        text = str(exc).replace("\n", " ")[:160]
        hinweis = (f"Eine Äusserung konnte nicht verarbeitet werden ({art}"
                   f"{': ' + text if text else ''}) — die Aufnahme läuft weiter.")
        self._gescheiterte += 1
        stufe = self._gescheiterte // FEHLER_MELDETAKT
        if stufe:
            hinweis = (f"Bisher {self._gescheiterte} Äusserungen nicht verschriftet "
                       f"({art}) — die Aufnahme läuft weiter, dieser Ton fehlt im "
                       f"Protokoll.")
        self._melde_hinweis_einmal(label if isinstance(label, str) else "", hinweis,
                                   art=f"{art}#{stufe}", ts=ts)
        self._luecke_protokollieren(f, item, ts, label)

    def _luecke_protokollieren(self, f, item, ts, label):
        if ts is None or not isinstance(label, str) or not label:
            return
        try:
            audio = item[2]
            sek = len(audio) / TARGET_RATE if audio is not None else 0.0
            clock = datetime.fromtimestamp(ts).strftime("%H:%M:%S")
            text = f"(nicht verschriftet, {sek:.0f} s Ton fehlen) (unklar)"
            self._marken_ausgeben(f)
            self._protokoll_schreiben(f, f"[{clock}] **{label}:** {text}\n\n")
            self.lines.append((clock, label, text))
            if self.on_utterance:
                self.on_utterance(clock, label, text, ts)
        except Exception:
            pass

    def _dekodiere(self, audio, prompt):
        for versuch in (1, 2):
            try:
                segments, info = self._transcribe(audio, prompt)
                return list(segments), info
            except Exception:
                if versuch == 2:
                    raise
                time.sleep(WHISPER_ZWEITVERSUCH_SEK)

    def _verarbeite(self, f, item):
        ts, label, audio = item
        if audio is None:
            self._pausenmarke(f, ts, label)
            return

        thr = self.min_rms_for(label) if self.min_rms_for else self.min_rms
        roh_peak = float(peak_rms(audio)) if len(audio) else 0.0
        if thr > 0 and (len(audio) == 0 or roh_peak < thr):
            self._notiere("Pegel-Gate", ts, label, audio, thr,
                          roh_peak=roh_peak)
            return

        verstaerkung = 1.0
        nemotron_audio = None
        if self.on_accepted_audio is not None and label == LOOPBACK_LABEL:
            nemotron_audio = np.clip(audio * 32768., -32768, 32767).astype('<i2')
        if self.normalize:
            vorher = float(np.max(np.abs(audio))) if len(audio) else 0.0
            audio = normalize_utterance(audio)
            nachher = float(np.max(np.abs(audio))) if len(audio) else 0.0
            if vorher > 0:
                verstaerkung = nachher / vorher

        if self._anschlag is not None:
            hinweis = self._anschlag.pruefe(label, verstaerkung)
            if hinweis and label == LOOPBACK_LABEL and self.mixer_lesen:
                try:
                    hinweis += self.mixer_lesen() or ""
                except Exception:
                    pass
            if hinweis:
                self._notiere_hinweis(label, hinweis, ts=ts)
                if self.on_hinweis:
                    try:
                        self.on_hinweis(label, hinweis)
                    except Exception:
                        pass

        self._marken_pruefen(ts)
        self._faden_pruefen(ts)
        self._letztes_ende = ts + len(audio) / TARGET_RATE
        prompt = self._prompt_mit_rueckblick(self._kanal(label))
        with self.lock:
            segs, info = self._dekodiere(audio, prompt)
        sprache = (getattr(info, "language", "") or "")
        if not language_is_allowed(info, self.language,
                                   self.allowed_languages):
            self._notiere("Sprach-Gate", ts, label, audio, thr,
                          " ".join(s.text.strip() for s in segs),
                          segs, prompt, sprache,
                          roh_peak=roh_peak, verstaerkung=verstaerkung)
            return
        text = " ".join(
            s.text.strip() for s in segs
            if should_keep_segment(s, initial_prompt=self.initial_prompt)
        ).strip()
        text = strip_hallucinations(text)
        text = strip_prompt_tail(text, self.initial_prompt)
        text = kuerze_wortschleifen(text)
        text = apply_name_corrections(text)

        independent_text = ""
        gegenprobe_gescheitert = False
        if text:
            try:
                with self.lock:
                    independent_segments, _independent_info = \
                        self._transcribe_independent(audio)
                    independent_segments = list(independent_segments)
                independent_text = " ".join(
                    segment.text.strip() for segment in independent_segments
                    if should_keep_segment(segment, initial_prompt="")
                ).strip()
            except Exception as exc:
                independent_text = ""
                gegenprobe_gescheitert = True
                self._melde_hinweis_einmal(
                    label, f"Gegenprobe gescheitert ({type(exc).__name__}) — "
                    "die Stelle steht als unklar im Protokoll.",
                    art="Gegenprobe", ts=ts)
            independent_text = strip_hallucinations(independent_text)
            independent_text = kuerze_wortschleifen(independent_text)
            independent_text = apply_name_corrections(independent_text)

        candidate_result = process_transcription_candidate(
            text, independent_text, prompt)
        if candidate_result.get("decision") == "DROP_ECHO":
            ersatz = kontext_echo_ersatz(independent_text)
            kurz = "" if ersatz else kurzes_kontext_echo_behalten(
                text, independent_text)
            if not ersatz and not kurz:
                self._notiere("Kontext-Echo", ts, label, audio, thr, text,
                              segs, prompt, sprache,
                              roh_peak=roh_peak, verstaerkung=verstaerkung)
                return
            if ersatz:
                text = ersatz
                self._notiere_hinweis(label, KONTEXT_ECHO_ERSETZT_HINWEIS, ts)
            else:
                text = kurz
                self._notiere_hinweis(label, KONTEXT_ECHO_KURZ_HINWEIS, ts)
        else:
            text = str(candidate_result.get("text", "")).strip()
        if gegenprobe_gescheitert and text and "(unklar)" not in text:
            text = text + " (unklar)"

        if not text and not independent_text:
            roh = " ".join(s.text.strip() for s in segs).strip()
            if _hat_wortinhalt(roh):
                text = self._rettung_ohne_rueckblick(audio, roh, roh_peak)
                if text:
                    self._notiere_hinweis(label, RETTUNG_HINWEIS, ts)
            if not text:
                text = self._rettung_ohne_vad(audio, roh_peak)
                if text:
                    self._notiere_hinweis(label, RETTUNG_RETRY_HINWEIS, ts)
        if not text:
            roh = " ".join(s.text.strip() for s in segs).strip()
            self._notiere("Halluzinationsfilter" if roh else "kein Text",
                          ts, label, audio, thr, roh, segs, prompt, sprache,
                          roh_peak=roh_peak, verstaerkung=verstaerkung)
            return
        dauer = len(audio) / TARGET_RATE
        if ist_unmoegliches_tempo(text, dauer):
            self._notiere("Wortrate", ts, label, audio, thr, text,
                          segs, prompt, sprache,
                          roh_peak=roh_peak, verstaerkung=verstaerkung)
            return
        floskel_logp = min(
            (getattr(s, "avg_logprob", None) for s in (segs or [])
             if getattr(s, "avg_logprob", None) is not None),
            default=None)
        seit_beginn = (ts - self._marke_start
                       if self._marke_start is not None else None)
        if ist_erfundene_floskel(text, floskel_logp, seit_beginn):
            self._notiere("Floskel", ts, label, audio, thr, text,
                          segs, prompt, sprache,
                          roh_peak=roh_peak, verstaerkung=verstaerkung)
            return
        if (self._mithoer is not None and label == MIC_LABEL
                and self._mithoer.scharf
                and len(_mithoer_woerter(text)) >= self._mithoer.min_woerter):
            self._gegenueber_vorziehen(f, ts, ts + dauer)
        wps = len(text.split()) / dauer if dauer > 0 else None
        if not self._rep_guard.allow(text, ts, wps):
            self._notiere("Echo/Wiederholung", ts, label, audio, thr,
                          text, segs, prompt, sprache,
                          roh_peak=roh_peak, verstaerkung=verstaerkung)
            return

        if self._mithoer is not None and label == MIC_LABEL:
            ende = ts + dauer
            if self._mithoer.ist_mitgehoert(ts, ende, text):
                self._notiere(MITHOER_ERGEBNIS, ts, label, audio, thr, text,
                              segs, prompt, sprache,
                              roh_peak=roh_peak, verstaerkung=verstaerkung)
                return
            self._mithoer_hinweis(ts)

        out_label = label
        self._diar_spur = None
        if self.diarize is not None and label == LOOPBACK_LABEL:
            try:
                if len(audio) >= TARGET_RATE * MIN_DIAR_MS // 1000:
                    spk = self._sprecher(audio, text)
                    if spk:
                        self._last_spk = spk
                gal = getattr(self.diarize, "gallery", None)
                mehrere = int(getattr(gal, "max_speakers", 2) or 2) > 1
                if self._last_spk and mehrere:
                    out_label = f"{LOOPBACK_LABEL} {self._last_spk}"
            except Exception:
                pass
            self._notiere_stimmvektor(ts, audio, self._diar_spur)

        self._notiere(out_label, ts, label, audio, thr, text, segs,
                      prompt, sprache,
                      roh_peak=roh_peak, verstaerkung=verstaerkung,
                      diar=self._diar_spur)
        clock = datetime.fromtimestamp(ts).strftime("%H:%M:%S")
        self._marken_ausgeben(f)
        self._protokoll_schreiben(f, f"[{clock}] **{out_label}:** {text}\n\n")
        self.lines.append((clock, out_label, text))
        if self._mithoer is not None:
            if label == LOOPBACK_LABEL:
                self._mithoer.merke_gegenueber(ts, ts + dauer, text)
                self._mithoer_hinweis(ts)
            elif label == MIC_LABEL:
                self._mithoer.merke_mikro(ts, ts + dauer, text)
        if nemotron_audio is not None:
            self.on_accepted_audio(len(self.lines) - 1, ts, nemotron_audio)
            nemotron_audio = None
        if self.on_utterance:
            try:
                self.on_utterance(clock, out_label, text, ts)
            except Exception:
                pass

    def _mithoer_hinweis(self, ts):
        waechter = self._mithoer
        if waechter is None or not waechter.hinweis_offen:
            return
        waechter.hinweis_offen = False
        self._melde_hinweis_einmal(MIC_LABEL, MITHOER_HINWEIS, art="Mithören", ts=ts)

    def _gegenueber_vorziehen(self, f, start, ende):
        frist = time.monotonic() + MITHOER_WARTEN_SEK
        toleranz = self._mithoer.toleranz
        while True:
            ende_gemeldet = bool(self._wartend) and self._wartend[-1] is None
            while not ende_gemeldet:
                try:
                    eintrag = self.in_queue.get_nowait()
                except queue.Empty:
                    break
                self._wartend.append(eintrag)
                ende_gemeldet = eintrag is None
            passend = None
            for eintrag in self._wartend:
                if eintrag is None:
                    break
                if (isinstance(eintrag, tuple) and len(eintrag) == 3
                        and eintrag[1] == LOOPBACK_LABEL and eintrag[2] is not None):
                    g_start = eintrag[0]
                    g_ende = g_start + len(eintrag[2]) / TARGET_RATE
                    if g_start <= ende + toleranz and start <= g_ende + toleranz:
                        passend = eintrag
                        break
            if passend is not None:
                self._wartend.remove(passend)
                bisher = self._letztes_ende
                try:
                    self._verarbeite(f, passend)
                except Exception as exc:
                    self._verarbeitung_gescheitert(passend, exc, f)
                if bisher is not None and (self._letztes_ende is None
                                           or self._letztes_ende < bisher):
                    self._letztes_ende = bisher
                continue
            rest = frist - time.monotonic()
            if (ende_gemeldet or rest <= 0
                    or self._mithoer.hat_gegenueber(start, ende)):
                return
            try:
                eintrag = self.in_queue.get(timeout=min(0.1, rest))
            except queue.Empty:
                continue
            self._wartend.append(eintrag)

    def run(self):
        f = None
        protokoll_fehler = None
        if self.out_path:
            try:
                f = open(self.out_path, "a", encoding="utf-8")
            except OSError as exc:
                protokoll_fehler = exc
        if self.diagnose_path:
            try:
                neu = (not os.path.exists(self.diagnose_path)
                       or os.path.getsize(self.diagnose_path) == 0)
                if not neu:
                    from nemotron_session import expand_diagnosis, write_text_transaction
                    with open(self.diagnose_path, encoding="utf-8", newline="") as stream:
                        alt = stream.read()
                    erweitert = expand_diagnosis(alt)
                    if erweitert != alt:
                        write_text_transaction([(self.diagnose_path, erweitert)])
                self._diagnose = open(self.diagnose_path, "a", encoding="utf-8")
                if neu:
                    self._diagnose.write("\t".join(DIAGNOSE_SPALTEN) + "\n")
            except Exception as exc:
                if self._diagnose is not None:
                    try:
                        self._diagnose.close()
                    except Exception:
                        pass
                self._diagnose = None
                self._melde_hinweis_einmal("Diagnose",
                    "Die Zusatzdiagnose konnte nicht vorbereitet werden "
                    f"({type(exc).__name__}); die Verschriftung läuft weiter.", art="Diagnose-Vorbereitung")
        if self.stimmvektor_path:
            try:
                neu = not os.path.exists(self.stimmvektor_path)
                self._stimmvektoren = open(self.stimmvektor_path, "a", encoding="utf-8")
                if neu:
                    self._stimmvektoren.write("\t".join(STIMMVEKTOR_SPALTEN) + "\n")
            except OSError:
                if self._stimmvektoren is not None:
                    try:
                        self._stimmvektoren.close()
                    except Exception:
                        pass
                self._stimmvektoren = None
        if protokoll_fehler is not None:
            self._melde_hinweis_einmal(
                "Protokoll", "Die Protokolldatei konnte nicht geöffnet werden "
                f"({type(protokoll_fehler).__name__}) — die Aufnahme läuft weiter, "
                "geschrieben wird nur in die Sitzung (nicht in die Datei).",
                art="Protokoll-Datei")
        try:
            while True:
                item = self._wartend.popleft() if self._wartend else self.in_queue.get()
                if item is None:
                    break
                try:
                    self._verarbeite(f, item)
                except Exception as exc:
                    self._verarbeitung_gescheitert(item, exc, f)
        finally:
            fehler = []
            for label, stream in (("Protokoll", f), ("Diagnose", self._diagnose),
                                  ("Stimmvektoren", self._stimmvektoren)):
                if stream is None:
                    continue
                try:
                    stream.close()
                except Exception as exc:
                    fehler.append(label + ": " + type(exc).__name__)
            if fehler and self.on_hinweis:
                try:
                    self.on_hinweis("Dateiabschluss",
                        "Mindestens eine Datei konnte nicht sauber geschlossen werden ("
                        + ", ".join(fehler) + "). Der erkannte Text bleibt in der Sitzung.")
                except Exception:
                    pass


class PartialWorker(threading.Thread):

    def __init__(self, model, in_queue, lock, language, on_partial=None,
                 initial_prompt=None, on_error=None,
                 allowed_languages=AUTO_ALLOWED_LANGUAGES, on_messung=None):
        super().__init__(daemon=True)
        self.model = model
        self.allowed_languages = allowed_languages
        self.in_queue = in_queue
        self.lock = lock
        self.language = language
        self.on_partial = on_partial
        self.initial_prompt = initial_prompt
        self.on_error = on_error
        self.on_messung = on_messung
        self._error_reported = False

    def _aufruf_optionen(self):
        kw = dict(language=self.language, beam_size=1, vad_filter=False,
                  condition_on_previous_text=False,
                  initial_prompt=self.initial_prompt or None)
        if getattr(self.model, "kennt_vorschau", False):
            kw["vorschau"] = True
            schnell = getattr(self.model, "vorschau_schnell", None)
            modus = "schnell" if (schnell is None or schnell()) else "voll"
        else:
            modus = "standard"
        return kw, modus

    def _drain_latest(self):
        item = self.in_queue.get()
        if item is None:
            return None
        try:
            while True:
                nxt = self.in_queue.get_nowait()
                if nxt is None:
                    return None
                item = nxt
        except queue.Empty:
            pass
        return item

    def run(self):
        while True:
            item = self._drain_latest()
            if item is None:
                break
            label, audio = item
            kw, modus = self._aufruf_optionen()
            messung = None
            try:
                t_an = time.perf_counter()
                with self.lock:
                    t_frei = time.perf_counter()
                    segs, info = self.model.transcribe(audio, **kw)
                    if not language_is_allowed(info, self.language,
                                               self.allowed_languages):
                        text = ""
                    else:
                        text = strip_hallucinations(
                            " ".join(s.text.strip() for s in segs).strip())
                    t_fertig = time.perf_counter()
                messung = (label, int(round((t_frei - t_an) * 1000)),
                           int(round((t_fertig - t_frei) * 1000)), modus)
            except Exception as e:
                text = ""
                if not self._error_reported and self.on_error:
                    self._error_reported = True
                    try:
                        self.on_error(str(e))
                    except Exception:
                        pass
            if messung is not None and self.on_messung:
                try:
                    self.on_messung(*messung)
                except Exception:
                    pass
            if text and self.on_partial:
                try:
                    self.on_partial(label, text)
                except Exception:
                    pass


class TranscriptSession:

    def __init__(self, model, mic_index, loopback_index=None, language="de",
                 min_rms=DEFAULT_MIN_RMS, vad_aggr=2, out_path=None,
                 on_utterance=None, on_error=None, diarize=None, on_partial=None,
                 initial_prompt=DEFAULT_INITIAL_PROMPT, auto_gate=False,
                 on_level=None, allowed_languages=AUTO_ALLOWED_LANGUAGES,
                 kontext_zeichen=KONTEXT_ZEICHEN, hotwords="standard",
                 kontext_pause=KONTEXT_PAUSE_SEK, diagnose=False,
                 mitschnitt=False, marke_minuten=MARKE_MINUTEN,
                 marke_pause_sek=MARKE_PAUSE_SEK, messmodus=False,
                 nemotron=False, mithoer_locker=None, on_vorschau_messung=None):
        self.mithoer_locker = mithoer_locker
        self.on_vorschau_messung = on_vorschau_messung
        self.marke_minuten = marke_minuten
        self.marke_pause_sek = marke_pause_sek
        self.model = model
        self.mic_index = mic_index
        self.loopback_index = loopback_index
        self.language = language
        self.allowed_languages = allowed_languages
        self.min_rms = min_rms
        self.vad_aggr = vad_aggr
        self.out_path = out_path
        self.on_utterance = on_utterance
        self.on_error = on_error
        self.diarize = diarize
        self._nemotron_buffer = nemotron_session.AudioBuffer() if nemotron else None
        self._nemotron_cancel = threading.Event() if nemotron else None
        self.nemotron_result = None
        self._nemotron_capture_error = False
        self.on_partial = on_partial
        self.initial_prompt = initial_prompt
        self.kontext_zeichen = kontext_zeichen
        self.kontext_pause = kontext_pause
        self.hotwords = hotwords
        self.auto_gate = auto_gate
        self.on_level = on_level
        self.diagnose_path = (
            os.path.splitext(out_path)[0] + "_diagnose.tsv"
            if (diagnose and out_path) else None)
        self.mitschnitt_path = (
            os.path.splitext(out_path)[0] + "_mikro.wav"
            if (mitschnitt and out_path) else None)
        self.messmodus = bool(messmodus)
        self.mitschnitt_system_path = (
            os.path.splitext(out_path)[0] + "_system.wav"
            if (messmodus and out_path) else None)
        self.stimmvektor_path = (
            os.path.splitext(out_path)[0] + "_stimmvektoren.tsv"
            if (messmodus and out_path) else None)
        self._gates = {}

        self._pa = None
        self._stop = threading.Event()
        self._pause = threading.Event()
        self.pausen = []
        self._pause_beginn = None
        self._queue = queue.Queue()
        self._partial_queue = queue.Queue() if on_partial else None
        self._lock = threading.Lock()
        self._captures = []
        self._transcriber = None
        self._partial_worker = None
        self._stopped = False
        self._ensure_stop_state()
        self.capture_errors = []
        self.mic_name = None
        self.loopback_name = None
        self.pegel_status = None
        self.pegel_hinweis = None
        self.pegel_vorher = None
        self.pegel_nachher = None
        self.merged_speakers = {}
        self.sortiert = 0
        self.kurzzeilen_gespart = 0
        self.merge_ausgelassen = False

    def _on_capture_error(self, label, msg):
        self.capture_errors.append((label, msg))
        tr = self._transcriber
        if tr is not None:
            try:
                tr._notiere_hinweis(label, f"Quelle: {msg}")
            except Exception:
                pass
        if self.on_error:
            try:
                self.on_error(label, msg)
            except Exception:
                pass

    def _on_capture_lieferluecke(self, label, ts, dauer):
        tr = self._transcriber
        if tr is not None:
            tr._notiere("Hinweis", ts, label, np.zeros(0, dtype=np.float32),
                        0.0, lieferluecke_s=dauer)

    def _pegel_pruefen(self):
        if aufnahmepegel is None or self.mic_index is None:
            return
        try:
            name = self._pa.get_device_info_by_index(self.mic_index)["name"]
        except Exception:
            return
        korrigieren = os.environ.get(
            "TRANSKRIPT_PEGEL_AUTOKORREKTUR", "0") == "1"
        try:
            status, hinweis, vorher, nachher = aufnahmepegel.pegel_pruefen(
                name, korrigieren=korrigieren)
        except Exception:
            return
        self.pegel_status = status
        self.pegel_hinweis = hinweis
        self.pegel_vorher = vorher
        self.pegel_nachher = nachher
        if status == "zu_leise" and self.on_error:
            try:
                self.on_error(MIC_LABEL, hinweis)
            except Exception:
                pass

    def _baue_gates(self):
        return {MIC_LABEL: AdaptiveGate(lo=gate_lo(MIC_LABEL)),
                LOOPBACK_LABEL: AdaptiveGate(lo=gate_lo(LOOPBACK_LABEL))}

    def pegel_lage(self, label):
        gate = getattr(self, "_gates", {}).get(label)
        if gate is not None:
            return gate.threshold(), gate.ruhepegel()
        if not getattr(self, "auto_gate", False) and getattr(self, "min_rms", 0):
            return float(self.min_rms), 0.0
        return None, None

    def _partial_worker_bauen(self):
        return PartialWorker(
            self.model, self._partial_queue, self._lock, self.language,
            on_partial=self.on_partial, initial_prompt=self.initial_prompt,
            on_error=lambda msg: self._on_capture_error("Vorschau", msg),
            allowed_languages=self.allowed_languages,
            on_messung=getattr(self, "on_vorschau_messung", None))

    def start(self):
        self._ensure_stop_state()
        if getattr(self, "_stopped", False) or self.native_cleanup_pending:
            raise RuntimeError("Sitzung beendet oder Abschluss noch offen")
        _absturzschutz.einschalten()
        if _absturzschutz.aktiv() is False:
            callback = getattr(self, "on_error", None)
            if callback:
                try:
                    callback("Abbildschutz", "Absturzschutz aus: Bei einem Absturz "
                             "könnte das System ein Speicherabbild schreiben.")
                except Exception:
                    pass
        with PA_SPERRE:
            self._pa = pyaudio.PyAudio()
        with self._native_cleanup_lock:
            self._pa_released = False
            self._native_cleanup_requested = False
            self._native_retry_requested = False
            self.native_cleanup_failed = False
            self.native_cleanup_error = None
        self._pegel_pruefen()
        if self.out_path:
            try:
                write_header(self.out_path)
            except Exception:
                self._request_native_cleanup()
                raise

        min_rms_for = None
        if self.auto_gate:
            self._gates = self._baue_gates()
            min_rms_for = lambda label: (
                self._gates[label].threshold() if label in self._gates else self.min_rms)

        self._transcriber = Transcriber(
            self.model, self._queue, self._stop, self.language, self._lock,
            min_rms=self.min_rms, out_path=self.out_path, on_utterance=self.on_utterance,
            diarize=self.diarize, initial_prompt=self.initial_prompt,
            min_rms_for=min_rms_for, normalize=self.auto_gate,
            allowed_languages=self.allowed_languages,
            kontext_zeichen=self.kontext_zeichen, hotwords=self.hotwords,
            kontext_pause=self.kontext_pause, diagnose_path=self.diagnose_path,
            marke_minuten=self.marke_minuten, marke_pause_sek=self.marke_pause_sek,
            stimmvektor_path=self.stimmvektor_path,
            mithoer_locker=getattr(self, "mithoer_locker", None),
            on_hinweis=self.on_error,
            mixer_lesen=((lambda: wiedergabesitzungen.mixer_text(self.loopback_name))
                         if wiedergabesitzungen is not None else None),
            on_accepted_audio=(self._retain_nemotron_audio
                               if self._nemotron_buffer is not None else None),
        )
        self._transcriber.start()

        if self.on_partial:
            self._partial_worker = self._partial_worker_bauen()
            self._partial_worker.start()

        try:
            mic = SourceCapture(self._pa, self.mic_index, MIC_LABEL, self._queue,
                                self._stop, vad_aggr=self.vad_aggr,
                                on_error=self._on_capture_error,
                                partial_queue=self._partial_queue,
                                gate=self._gates.get(MIC_LABEL),
                                on_level=self.on_level,
                                wav_path=self.mitschnitt_path,
                                pause_event=self._pause,
                                on_lieferluecke=self._on_capture_lieferluecke)
            self.mic_name = mic.name
            self._captures = [mic]
            if self.loopback_index is not None:
                lb = SourceCapture(self._pa, self.loopback_index, LOOPBACK_LABEL,
                                   self._queue, self._stop, vad_aggr=self.vad_aggr,
                                   on_error=self._on_capture_error,
                                   partial_queue=self._partial_queue,
                                   gate=self._gates.get(LOOPBACK_LABEL),
                                   on_level=self.on_level,
                                   wav_path=self.mitschnitt_system_path,
                                   pause_event=self._pause,
                                   on_lieferluecke=self._on_capture_lieferluecke)
                self.loopback_name = lb.name
                self._captures.append(lb)
            for c in self._captures:
                c.on_production_done = self._capture_production_finished
                c.on_native_cleanup_done = self._capture_native_cleanup_finished
            for c in self._captures:
                c.start()
        except Exception:
            self.cancel_nemotron()
            self.start_failed = True
            self.stop()
            raise

    @property
    def pausiert(self):
        return self._pause.is_set()

    def pause(self):
        if self._stopped or self._pause.is_set() or not self._captures:
            return False
        for c in self._captures:
            c.pause_quittung.clear()
        self._pause_beginn = time.time()
        self._pause.set()
        for c in self._captures:
            if c.is_alive():
                c.pause_quittung.wait(PAUSE_QUITTUNG_SEK)
        self._queue.put((self._pause_beginn, PAUSE_BEGINN, None))
        return True

    def fortsetzen(self):
        if self._stopped or not self._pause.is_set():
            return False
        jetzt = time.time()
        self.pausen.append((self._pause_beginn, jetzt))
        self._pause_beginn = None
        self._queue.put((jetzt, PAUSE_ENDE, None))
        self._pause.clear()
        return True

    def _ensure_stop_state(self):
        if hasattr(self, "_stop_completion_lock"):
            return
        self._stop_completion_lock = threading.Lock()
        self._stop_complete_event = threading.Event()
        self._stop_finalizing = False
        self._stop_deferred = False
        self._consumer_sentinel_sent = False
        self._partial_sentinel_sent = False
        self.stop_completed = False
        self.stop_failed = False
        self.capture_stop_incomplete = False
        self.capture_stop_timeout = 5.0
        self.on_stop_complete = None
        self.stop_error_code = None
        self._native_cleanup_lock = threading.Lock()
        self._native_cleanup_owner = False
        self._native_cleanup_requested = False
        self._native_retry_requested = False
        self._pa_released = False
        self.native_cleanup_pending = False
        self.native_cleanup_failed = False
        self.native_cleanup_error = None
        self.native_cleanup_timeout = 1.0

    def _capture_native_cleanup_finished(self, _capture):
        if self._native_cleanup_requested:
            self._request_native_cleanup(from_callback=True)

    def _native_cleanup_notice(self, code):
        callback = getattr(self, "on_error", None)
        if callback:
            try:
                callback("Ressourcen", code)
            except Exception:
                pass

    def _request_native_cleanup(self, from_callback=False):
        self._ensure_stop_state()
        with self._native_cleanup_lock:
            self._native_cleanup_requested = True
            if self._pa_released:
                return True
            if not self._pa:
                self._pa_released = True
                self.native_cleanup_pending = False
                return True
            self.native_cleanup_pending = True
            if self._native_cleanup_owner:
                self._native_retry_requested |= from_callback
                return False
            captures = getattr(self, "_captures", [])
            dead = not any(c.is_alive() for c in captures)
            ready = all(not c.is_alive() or
                        getattr(c, "native_cleanup_done", None) is None or
                        c.native_cleanup_done.is_set() for c in captures)
            if not dead and not ready:
                return False
            self._native_cleanup_owner = True
        if dead and not from_callback:
            return self._native_cleanup_worker()
        try:
            threading.Thread(target=self._native_cleanup_worker, daemon=True).start()
        except Exception:
            self._native_cleanup_finished("NATIVE_CLEANUP_START_FAILED")
        return False

    def _native_cleanup_finished(self, error=None):
        with self._native_cleanup_lock:
            self._native_cleanup_owner = False
            self.native_cleanup_pending = not self._pa_released
            self.native_cleanup_failed = bool(error)
            self.native_cleanup_error = error
            retry = bool(error and self._native_retry_requested and not self._pa_released)
            self._native_retry_requested = False
        if error:
            self._native_cleanup_notice(error)
        if retry:
            self._request_native_cleanup(from_callback=True)

    def _native_cleanup_worker(self):
        error = None
        try:
            deadline = time.monotonic() + self.native_cleanup_timeout
            for c in getattr(self, "_captures", []):
                if c.is_alive():
                    c.join(timeout=max(0.0, deadline - time.monotonic()))
            if any(c.is_alive() for c in getattr(self, "_captures", [])):
                error = "NATIVE_CLEANUP_TIMEOUT"
            elif not pa_beenden(self._pa,
                                timeout=max(0.2, deadline - time.monotonic())):
                if pa_beenden_wenn_frei(self._pa) or pa_beendet(self._pa):
                    with self._native_cleanup_lock:
                        self._pa_released = True
                else:
                    error = "NATIVE_CLEANUP_TIMEOUT"
            else:
                with self._native_cleanup_lock:
                    self._pa_released = True
        except Exception:
            error = "NATIVE_CLEANUP_FAILED"
        self._native_cleanup_finished(error)
        return error is None

    def _schlafende_kanaele_wecken(self):
        weckbar = [c for c in getattr(self, "_captures", [])
                   if not self._producer_done(c)
                   and callable(getattr(c, "stille_einspielen", None))]
        if not weckbar:
            return None

        def wecken():
            try:
                for c in weckbar:
                    try:
                        c.stille_einspielen()
                    except Exception:
                        pass
            finally:
                try:
                    if (getattr(self, "_native_cleanup_requested", False)
                            and not getattr(self, "_pa_released", True)):
                        self._request_native_cleanup(from_callback=True)
                except Exception:
                    pass
        try:
            faden = threading.Thread(target=wecken, daemon=True,
                                     name="Kanaele wecken")
            faden.start()
            return faden
        except Exception:
            return None

    @staticmethod
    def _producer_done(capture):
        done = getattr(capture, "production_done", None)
        return bool((done is not None and done.is_set()) or not capture.is_alive())

    def _capture_production_finished(self, _capture):
        self._ensure_stop_state()
        with self._stop_completion_lock:
            if (not self._stop_deferred or self._stop_finalizing
                    or self.stop_completed or self.stop_failed
                    or not all(self._producer_done(c) for c in self._captures)):
                return
            self._stop_finalizing = True
        try:
            threading.Thread(target=self._finalize_stop, daemon=True).start()
        except Exception:
            self._request_native_cleanup(from_callback=True)
            try:
                self._send_consumer_sentinels()
            except Exception:
                pass
            with self._stop_completion_lock:
                self.stop_failed = True
                self.capture_stop_incomplete = False
                self._stop_complete_event.set()
                callback = self.on_stop_complete
            error = getattr(self, "on_error", None)
            if error:
                try:
                    error("Abschluss", "Abschluss fehlgeschlagen; Protokollstand unvollstaendig")
                except Exception:
                    pass
            if callback:
                try:
                    callback(False)
                except Exception:
                    pass

    def stop(self):
        self._ensure_stop_state()
        with self._stop_completion_lock:
            if self._stopped:
                self._request_native_cleanup()
                return self.stop_completed and not self.stop_failed
            self.stop_completed = False
            self.stop_failed = False
            self.stop_error_code = None
            self._stop_complete_event.clear()
            self._stop_finalizing = False
            self._stop_deferred = False
            self._consumer_sentinel_sent = False
            self._partial_sentinel_sent = False
            self._stopped = True
        if self._pause.is_set() and self._pause_beginn is not None:
            self.pausen.append((self._pause_beginn, time.time()))
        self._stop.set()
        deadline = time.monotonic() + self.capture_stop_timeout
        self._schlafende_kanaele_wecken()
        for c in self._captures:
            if self._producer_done(c):
                continue
            remaining = max(0.0, deadline - time.monotonic())
            done = getattr(c, "production_done", None)
            if done is not None:
                done.wait(remaining)
            else:
                c.join(timeout=remaining)
        with self._stop_completion_lock:
            complete = all(self._producer_done(c) for c in self._captures)
            if complete:
                self._stop_finalizing = True
            else:
                self.capture_stop_incomplete = True
                self._stop_deferred = False
        if not complete:
            callback = getattr(self, "on_error", None)
            if callback:
                try:
                    callback("Abschluss", "Abschluss unvollstaendig; letzter Audiorest noch offen")
                except Exception:
                    pass
            with self._stop_completion_lock:
                self._stop_deferred = True
            self._capture_production_finished(None)
            return False
        return self._finalize_stop()

    def _send_consumer_sentinels(self):
        with self._stop_completion_lock:
            if not self._consumer_sentinel_sent:
                self._queue.put(None)
                self._consumer_sentinel_sent = True
            if self._partial_queue is not None and not self._partial_sentinel_sent:
                self._partial_queue.put(None)
                self._partial_sentinel_sent = True

    def _finalize_stop(self):
        success = False
        try:
            self._send_consumer_sentinels()
            fertig = self._warte_auf_transcriber()
            partial_finished = True
            if self._partial_worker:
                self._partial_worker.join(timeout=10)
                partial_finished = not self._partial_worker.is_alive()
            self._request_native_cleanup()
            self.merge_ausgelassen = not (fertig and partial_finished)
            if not fertig or not partial_finished:
                self.stop_error_code = ("TRANSCRIBER_INCOMPLETE" if not fertig
                                        else "PARTIAL_WORKER_INCOMPLETE")
                self.merged_speakers = {}
                self.sortiert = 0
                if getattr(self, "_nemotron_cancel", None) is not None:
                    self.cancel_nemotron()
                raise RuntimeError(self.stop_error_code)
            self.merged_speakers = self._merge_speakers()
            self._finish_nemotron(True)
            self._nachtragen_aus_sitzung()
            self.sortiert = self._sortieren()
            self.kurzzeilen_gespart = self._kurzzeilen_zusammenfuehren()
            success = True
        except Exception:
            callback = getattr(self, "on_error", None)
            if callback:
                try:
                    callback("Abschluss", "Abschluss fehlgeschlagen; Protokollstand unvollstaendig; "
                             + (self.stop_error_code or "STOP_FINALIZATION_FAILED"))
                except Exception:
                    pass
        finally:
            with self._stop_completion_lock:
                self.capture_stop_incomplete = False
                self.stop_completed = success
                self.stop_failed = not success
                self._stop_complete_event.set()
                callback = self.on_stop_complete if self._stop_deferred else None
            if callback:
                try:
                    callback(success)
                except Exception:
                    pass
        return success

    def _retain_nemotron_audio(self, index, timestamp, pcm):
        try:
            self._nemotron_buffer.append(index, timestamp, pcm)
        except Exception:
            self._nemotron_capture_error = True
            self._nemotron_buffer.clear()

    def cancel_nemotron(self):
        if self._nemotron_cancel is not None:
            self._nemotron_cancel.set()
        if self._nemotron_buffer is not None:
            self._nemotron_buffer.clear()

    def _finish_nemotron(self, transcriber_finished):
        buffer = getattr(self, '_nemotron_buffer', None)
        if buffer is None:
            return
        pcm, entries = bytearray(), []
        result = {'ok': False, 'reason': 'unveraendert'}
        try:
            if self._nemotron_cancel.is_set():
                raise InterruptedError()
            if not transcriber_finished:
                result['reason'] = 'Verschriftung noch nicht beendet'
                return
            if buffer.overflow:
                result['reason'] = 'Arbeitsspeichergrenze von vier Stunden Ton erreicht'
                return
            if self._nemotron_capture_error:
                result['reason'] = 'Tonpuffer konnte nicht aufgebaut werden'
                return
            pcm, entries = buffer.take()
            if not entries:
                result['reason'] = 'keine Gegenueber-Aeusserungen'
                return
            if self.on_error:
                try:
                    self.on_error('Nemotron', NEMOTRON_LAEUFT_MELDUNG)
                except Exception:
                    pass
            answer = nemotron_session.run_helper(pcm, self._nemotron_cancel)
            if self._nemotron_cancel.is_set():
                raise InterruptedError()
            labels = nemotron_session.assign_labels(entries, answer['segments'], LOOPBACK_LABEL)
            unassigned = sum(label.endswith(nemotron_session.UNASSIGNED_SUFFIX) for label in labels.values())
            notice = (('Sprecher nach dem Termin mit FluidAudio neu zugeordnet.'
                       if _sys.platform == 'darwin' else
                       'Sprecher nach dem Termin mit NeMo neu zugeordnet (CPU).')
                      + nemotron_session.unassigned_note(unassigned))
            nemotron_session.apply_labels(self, entries, labels, notice)
            result = {'ok': True, 'reason': 'neu zugeordnet',
                      'audit': answer['audit'], 'utterances': len(labels),
                      'unassigned': unassigned}
        except Exception as exc:
            result['reason'] = {
                FileNotFoundError: ('diar_stdin oder Modell fehlt'
                                    if _sys.platform == 'darwin' else 'NeMo-Umgebung fehlt'),
                TimeoutError: 'Zeitdeckel von zehn Minuten erreicht',
                InterruptedError: 'abgebrochen',
            }.get(type(exc), 'Neuzuordnung fehlgeschlagen ('+type(exc).__name__+')')
        finally:
            pcm.clear()
            entries.clear()
            buffer.clear()
            self.nemotron_result = result
            notice = (('Sprecher mit FluidAudio neu zugeordnet.'
                       if _sys.platform == 'darwin' else
                       'Sprecher mit NeMo neu zugeordnet.') if result['ok'] else
                      'Sprecher unveraendert: '+result['reason']+'.')
            if result['ok']:
                notice += nemotron_session.unassigned_note(result.get('unassigned', 0))
            if not result['ok'] and self.out_path:
                try:
                    with open(self.out_path, 'a', encoding='utf-8') as f:
                        f.write('\n_'+notice+'_\n')
                except OSError:
                    pass
            if self.on_error:
                try:
                    self.on_error('Nemotron', notice)
                except Exception:
                    pass

    def _warte_auf_transcriber(self, ruhe_s=30.0, hoechstens_s=900.0):
        if not self._transcriber:
            return True
        ende = time.monotonic() + hoechstens_s
        stand = len(self._transcriber.lines)
        rest = self._queue.qsize()
        letzte_bewegung = time.monotonic()
        while self._transcriber.is_alive() and time.monotonic() < ende:
            self._transcriber.join(timeout=1.0)
            jetzt = len(self._transcriber.lines)
            rest_jetzt = self._queue.qsize()
            if jetzt != stand or rest_jetzt < rest:
                stand, rest, letzte_bewegung = jetzt, rest_jetzt, time.monotonic()
            elif time.monotonic() - letzte_bewegung >= ruhe_s:
                break
        return not self._transcriber.is_alive()

    def _nachtragen_aus_sitzung(self):
        t = self._transcriber
        if t is None or not self.out_path or not getattr(t, "schreibfehler", False):
            return 0
        try:
            with open(self.out_path, "r", encoding="utf-8") as f:
                vorhanden = f.read()
        except OSError:
            vorhanden = ""
        fehlend = []
        for clock, label, text in list(t.lines):
            if text:
                if text not in vorhanden:
                    fehlend.append(f"[{clock}] **{label}:** {text}\n\n")
            elif f"[{clock}] **{label}**" not in vorhanden:
                fehlend.append(f"[{clock}] **{label}**\n\n")
        if not fehlend:
            return 0
        try:
            with open(self.out_path, "a", encoding="utf-8") as f:
                f.write("".join(fehlend))
        except OSError:
            return 0
        t.schreibfehler = False
        return len(fehlend)

    def _sortieren(self):
        verschoben = 0
        try:
            if self.out_path:
                vereinheitliche_einzelsprecher_in_datei(self.out_path)
                verschoben = sortiere_protokoll_datei(self.out_path)
            if self._transcriber is not None:
                self._transcriber.lines = vereinheitliche_einzelsprecher(
                    self._transcriber.lines)[0]
            if self._transcriber is not None:
                vorher = list(self._transcriber.lines)
                nachher = sortiere_zeilen(vorher)
                if nachher != vorher:
                    self._transcriber.lines = nachher
                    verschoben = verschoben or sum(
                        1 for a, b in zip(vorher, nachher) if a != b)
        except Exception:
            return 0
        return verschoben

    def _kurzzeilen_zusammenfuehren(self):
        if not KURZZEILEN_AN or self._transcriber is None:
            return 0
        gesperrt = ((MIC_LABEL,) if getattr(self, "loopback_index", None) is None
                    else ())
        try:
            alt = list(self._transcriber.lines)
            if not self.out_path:
                neu, gespart = kurzzeilen_zusammenfuehren(alt, gesperrt)
                if gespart:
                    self._transcriber.lines = neu
                return gespart
            if not os.path.exists(self.out_path):
                return 0
            with open(self.out_path, "r", encoding="utf-8") as fh:
                text, gespart, neu = kurzzeilen_zusammenfuehren_text(fh.read(), alt, gesperrt)
            if not gespart or neu is None:
                return 0
            _atomar_schreiben(self.out_path, text)
            self._transcriber.lines = neu
            return gespart
        except Exception:
            return 0

    def _sprecher_gewichte(self):
        g = {}
        vorsatz = LOOPBACK_LABEL + " "
        for _, lbl, text in (self._transcriber.lines if self._transcriber else []):
            if not (lbl or "").startswith(vorsatz):
                continue
            key = lbl[len(vorsatz):].strip()
            z, wo, la = g.get(key, (0, 0, 0))
            g[key] = (z + 1, wo + len(text.split()),
                      la + (1 if is_filler_phrase(text) else 0))
        return g

    def _merge_speakers(self):
        gallery = getattr(self.diarize, "gallery", None) if self.diarize else None
        if gallery is None:
            return {}
        try:
            mapping = gallery.merge_similar(gewichte=self._sprecher_gewichte())
        except Exception:
            return {}
        if not any(alt != neu for alt, neu in mapping.items()):
            return {}
        if self._transcriber is not None:
            self._transcriber.lines = [
                (c, remap_speaker_label(lbl, mapping), t)
                for c, lbl, t in self._transcriber.lines]
        if self.out_path:
            remap_speakers_in_file(self.out_path, mapping)
        return mapping

    @property
    def lines(self):
        return self._transcriber.lines if self._transcriber else []


load_model = _plattform_rechenwerk().binde('load_model', globals())


import sys as _sys
GERAET_SCHNELL_NAME = "Apple-Chip (Metal)" if _sys.platform == "darwin" else "Grafikkarte"
RECHENGERAETE = ((GERAET_SCHNELL_NAME, "cuda"), ("Prozessor", "cpu"))
DEFAULT_RECHENGERAET = "cuda"
ZU_LANGSAM_AUF_PROZESSOR = frozenset({"large-v3"})


def rechengeraet_hinweis(model_name, geraet):
    if geraet == "cpu" and model_name in ZU_LANGSAM_AUF_PROZESSOR:
        return (f"{model_name} ist auf dem Prozessor für die Live-Transkription zu "
                f"langsam — der Text hinkt dem Gespräch hinterher. Für den "
                f"Prozessor „turbo“ wählen oder auf der Grafikkarte rechnen.")
    return ""


load_model_auto = _plattform_rechenwerk().binde('load_model_auto', globals())


def _fmt_ts(seconds):
    seconds = max(0, int(seconds or 0))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def _remap_label_prefix(text, mapping):
    m = re.match(r"^([A-Z]|S\d+):\s(.*)$", text or "", re.S)
    if not m:
        return text
    return f"{mapping.get(m.group(1), m.group(1))}: {m.group(2)}"


def remap_speaker_label(label, mapping):
    m = re.match(r"^(" + re.escape(LOOPBACK_LABEL) + r")\s+([A-Z]|S\d+)$", (label or "").strip())
    if not m:
        return label
    return f"{m.group(1)} {mapping.get(m.group(2), m.group(2))}"


def _atomar_schreiben(path, text):
    path = os.fspath(path)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.{time.monotonic_ns()}.tmp"
    try:
        binary = isinstance(text, (bytes, bytearray))
        options = {} if binary else {"encoding": "utf-8"}
        with open(tmp, "wb" if binary else "w", **options) as fh:
            fh.write(text)
        for versuch in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if versuch == 4:
                    raise
                time.sleep(0.2)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _atomar_anhaengen(path, text):
    with open(path, "r", encoding="utf-8") as stream:
        original = stream.read()
    _atomar_schreiben(path, original + text)


def remap_speakers_in_file(path, mapping):
    if not mapping or not path or not os.path.exists(path):
        return 0
    zeile_re = _GEGENUEBER_ZEILE_RE
    try:
        with open(path, "r", encoding="utf-8") as fh:
            zeilen = fh.read().splitlines(keepends=True)
    except OSError:
        return 0
    geaendert = 0
    for i, z in enumerate(zeilen):
        m = zeile_re.match(z.rstrip("\n"))
        if not m:
            continue
        neu = mapping.get(m.group(4), m.group(4))
        if neu == m.group(4):
            continue
        nl = z[len(z.rstrip("\r\n")):]
        zeilen[i] = f"{m.group(1)}{m.group(2)}{m.group(3)}{neu}{m.group(5)}{nl}"
        geaendert += 1
    if geaendert:
        try:
            _atomar_schreiben(path, "".join(zeilen))
        except OSError:
            return 0
    return geaendert


SORTIER_TAGWECHSEL_SEK = 3600

_PROTOKOLL_ZEIT = r"\[\d{2}:\d{2}:\d{2}\]"
_PROTOKOLL_UHR_RE = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})\]")
_PROTOKOLL_ANKER = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})\]\s+\*\*")
_PROTOKOLL_ZEILE_RE = re.compile(r"^(" + _PROTOKOLL_ZEIT + r"\s+\*\*[^*]+:\*\*\s+)(.*)$")
_GEGENUEBER_ZEILE_RE = re.compile(
    r"^(" + _PROTOKOLL_ZEIT + r"\s+\*\*)(" + re.escape(LOOPBACK_LABEL) + r")(\s+)"
    r"([A-Z]|S\d+)(:\*\*.*)$")


def _uhrzeit_sek(clock):
    try:
        h, m, s = str(clock).split(":")
        return int(h) * 3600 + int(m) * 60 + int(s)
    except (ValueError, AttributeError):
        return None


def _tagesschluessel(sekunden):
    tag, letzte, out = 0, None, []
    for sek in sekunden:
        if sek is None:
            out.append((tag, letzte if letzte is not None else 0))
            continue
        if letzte is not None and sek < letzte - SORTIER_TAGWECHSEL_SEK:
            tag += 1
        letzte = sek
        out.append((tag, sek))
    return out


def sortiere_zeilen(lines):
    zeilen = list(lines or [])
    schluessel = _tagesschluessel([_uhrzeit_sek(z[0]) for z in zeilen])
    return [z for _, z in sorted(zip(schluessel, zeilen), key=lambda p: p[0])]


_LABEL_MIT_BUCHSTABE = re.compile(
    r"^" + re.escape(LOOPBACK_LABEL) + r"\s+([A-Z]|S\d+)$")


def vereinheitliche_einzelsprecher(lines):
    zeilen = list(lines or [])
    labels = {str(l).strip() for _, l, _ in zeilen}
    mit = {l for l in labels if _LABEL_MIT_BUCHSTABE.match(l)}
    if len(mit) != 1:
        return zeilen, 0
    alt = mit.pop()
    neu = [(c, LOOPBACK_LABEL if str(l).strip() == alt else l, t)
           for c, l, t in zeilen]
    return neu, sum(1 for a, b in zip(zeilen, neu) if a != b)


def vereinheitliche_einzelsprecher_in_datei(path):
    if not path or not os.path.exists(path):
        return 0
    muster = _GEGENUEBER_ZEILE_RE
    try:
        with open(path, "r", encoding="utf-8") as fh:
            zeilen = fh.read().splitlines(keepends=True)
    except OSError:
        return 0
    gefunden = {m.group(4) for m in
                (muster.match(z.rstrip("\n")) for z in zeilen) if m}
    if len(gefunden) != 1:
        return 0
    geaendert = 0
    for i, z in enumerate(zeilen):
        m = muster.match(z.rstrip("\n"))
        if not m:
            continue
        nl = z[len(z.rstrip("\r\n")):]
        zeilen[i] = f"{m.group(1)}{LOOPBACK_LABEL}{m.group(5)}{nl}"
        geaendert += 1
    if geaendert:
        try:
            _atomar_schreiben(path, "".join(zeilen))
        except OSError:
            return 0
    return geaendert


def sortiere_protokoll_text(md_text):
    quelle = md_text or ""
    zeilen = quelle.splitlines()

    kopf, bloecke, schwanz = [], [], []
    zustand = "kopf"
    for z in zeilen:
        if zustand == "schwanz":
            schwanz.append(z)
            continue
        if _PROTOKOLL_ANKER.match(z):
            zustand = "block"
            bloecke.append([z])
            continue
        if zustand == "kopf":
            kopf.append(z)
            continue
        gestrippt = z.strip()
        if gestrippt.startswith("#") or gestrippt in ("---", "***", "___"):
            zustand = "schwanz"
            schwanz.append(z)
            continue
        bloecke[-1].append(z)

    if len(bloecke) < 2:
        return quelle, 0
    sauber = [list(b) for b in bloecke]
    for b in sauber:
        while len(b) > 1 and not b[-1].strip():
            b.pop()

    schluessel = _tagesschluessel([_uhrzeit_sek(b[0][1:9]) for b in sauber])
    reihenfolge = sorted(range(len(sauber)), key=lambda i: (schluessel[i], i))
    verschoben = sum(1 for neu, alt in enumerate(reihenfolge) if neu != alt)
    if not verschoben:
        return quelle, 0

    teile = list(kopf)
    if teile and teile[-1].strip():
        teile.append("")
    for i in reihenfolge:
        teile.extend(sauber[i])
        teile.append("")
    teile.extend(schwanz)
    return "\n".join(teile).rstrip("\n") + "\n", verschoben


KURZZEILEN_AN = os.environ.get("TRANSKRIPT_KURZZEILEN", "1") != "0"
KURZZEILE_MAX_WOERTER = 2
KURZZEILEN_PAUSE_S = 2.0
KURZZEILEN_WOERTER_JE_S = 3.0
KURZZEILEN_MAX_WOERTER = 60
KURZZEILEN_MAX_SPANNE_S = 30
_KURZZEILEN_SPERRE = "(nicht verschriftet"
_PROTOKOLL_AEUSSERUNG = re.compile(
    r"^\[(\d{2}:\d{2}:\d{2})\]\s+\*\*(.+?):\*\*\s?(.*)$")


def _kurzzeilen_gruppen(eintraege, gesperrte_labels=()):
    gruppen = []
    offen = None
    for i, e in enumerate(eintraege):
        if (e is None or not e[2] or _KURZZEILEN_SPERRE in e[2]
                or e[1] in gesperrte_labels or "?" in e[2]):
            if offen:
                gruppen.append(offen[0])
                offen = None
            gruppen.append([i])
            continue
        clock, label, text = e
        sek = _uhrzeit_sek(clock)
        woerter = len(text.split())
        if offen is not None and sek is not None:
            vorher = eintraege[offen[0][-1]]
            abstand = sek - offen[3]
            ende_geschaetzt = max(0.5, offen[4] / KURZZEILEN_WOERTER_JE_S)
            if (vorher[1] == label
                    and (woerter <= KURZZEILE_MAX_WOERTER
                         or offen[4] <= KURZZEILE_MAX_WOERTER)
                    and 0 <= abstand <= ende_geschaetzt + KURZZEILEN_PAUSE_S
                    and offen[2] + woerter <= KURZZEILEN_MAX_WOERTER
                    and 0 <= sek - offen[1] <= KURZZEILEN_MAX_SPANNE_S):
                offen[0].append(i)
                offen[2] += woerter
                offen[3], offen[4] = sek, woerter
                continue
        if offen:
            gruppen.append(offen[0])
        if sek is None:
            offen = None
            gruppen.append([i])
        else:
            offen = [[i], sek, woerter, sek, woerter]
    if offen:
        gruppen.append(offen[0])
    return gruppen


def kurzzeilen_zusammenfuehren(lines, gesperrte_labels=()):
    zeilen = list(lines or [])
    gruppen = _kurzzeilen_gruppen(zeilen, gesperrte_labels)
    neu = []
    for g in gruppen:
        c, l, _ = zeilen[g[0]]
        neu.append((c, l, " ".join(zeilen[i][2].strip() for i in g)) if len(g) > 1
                   else zeilen[g[0]])
    return neu, len(zeilen) - len(neu)


def kurzzeilen_zusammenfuehren_text(md_text, lines=None, gesperrte_labels=()):
    ergebnis = _kurzzeilen_text_plan(md_text, lines, gesperrte_labels)
    return ergebnis if lines is not None else ergebnis[:2]


def _kurzzeilen_text_plan(md_text, lines, gesperrte_labels=()):
    quelle = md_text or ""
    zeilen = quelle.splitlines()
    kopf, bloecke, schwanz = [], [], []
    zustand = "kopf"
    for z in zeilen:
        if zustand == "schwanz":
            schwanz.append(z)
            continue
        if _PROTOKOLL_ANKER.match(z):
            zustand = "block"
            bloecke.append([z])
            continue
        if zustand == "kopf":
            kopf.append(z)
            continue
        gestrippt = z.strip()
        if gestrippt.startswith("#") or gestrippt in ("---", "***", "___"):
            zustand = "schwanz"
            schwanz.append(z)
            continue
        bloecke[-1].append(z)
    if len(bloecke) < 2:
        return quelle, 0, None
    sauber = [list(b) for b in bloecke]
    for b in sauber:
        while len(b) > 1 and not b[-1].strip():
            b.pop()
    eintraege = []
    for b in sauber:
        m = _PROTOKOLL_AEUSSERUNG.match(b[0]) if len(b) == 1 else None
        eintraege.append((m.group(1), m.group(2), m.group(3)) if m else None)
    if lines is not None:
        zeilen = list(lines)
        passt = (len(zeilen) == len(sauber)
                 and all(b[0][1:9] == str(z[0]) for b, z in zip(sauber, zeilen))
                 and all(e is None or (e[1] == z[1] and e[2].strip() == (z[2] or "").strip())
                         for e, z in zip(eintraege, zeilen)))
        if not passt:
            return quelle, 0, None
    gruppen = _kurzzeilen_gruppen(eintraege, gesperrte_labels)
    if len(gruppen) == len(sauber):
        return quelle, 0, None
    teile = list(kopf)
    if teile and teile[-1].strip():
        teile.append("")
    for g in gruppen:
        if len(g) == 1:
            teile.extend(sauber[g[0]])
        else:
            c, l, _ = eintraege[g[0]]
            teile.append(f"[{c}] **{l}:** " + " ".join(eintraege[i][2].strip() for i in g))
        teile.append("")
    teile.extend(schwanz)
    neue_lines = None
    if lines is not None:
        neue_lines = [zeilen[g[0]] if len(g) == 1 else
                      (zeilen[g[0]][0], zeilen[g[0]][1],
                       " ".join((zeilen[i][2] or "").strip() for i in g))
                      for g in gruppen]
    return ("\n".join(teile).rstrip("\n") + "\n", len(sauber) - len(gruppen),
            neue_lines)


def kurzzeilen_zusammenfuehren_datei(path):
    if not path or not os.path.exists(path):
        return 0
    try:
        with open(path, "r", encoding="utf-8") as fh:
            neu, gespart = kurzzeilen_zusammenfuehren_text(fh.read())
    except (OSError, UnicodeDecodeError):
        return 0
    if not gespart:
        return 0
    try:
        _atomar_schreiben(path, neu)
    except OSError:
        return 0
    return gespart


def sortiere_protokoll_datei(path):
    if not path or not os.path.exists(path):
        return 0
    try:
        with open(path, "r", encoding="utf-8") as fh:
            neu, verschoben = sortiere_protokoll_text(fh.read())
    except OSError:
        return 0
    if not verschoben:
        return 0
    try:
        _atomar_schreiben(path, neu)
    except OSError:
        return 0
    return verschoben


def finde_unsortierte_protokolle(ordner, max_dateien=20):
    if not ordner or not os.path.isdir(ordner):
        return []
    try:
        kandidaten = [os.path.join(ordner, n) for n in os.listdir(ordner)
                      if n.startswith("Transkript_") and n.endswith(".md")]
    except OSError:
        return []
    kandidaten.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    treffer = []
    for p in kandidaten[:max_dateien]:
        try:
            with open(p, "r", encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        if _ruecksprunge(text):
            treffer.append(p)
    return treffer


def _ruecksprunge(md_text):
    muster = _PROTOKOLL_UHR_RE
    letzte, n = None, 0
    for zeile in md_text.splitlines():
        m = muster.match(zeile.strip())
        if not m:
            continue
        sek = _uhrzeit_sek(":".join(m.groups()))
        if letzte is not None and sek < letzte:
            n += 1
        letzte = sek
    return n


def repariere_liegengebliebene_protokolle(ordner, max_dateien=20):
    repariert = []
    for p in finde_unsortierte_protokolle(ordner, max_dateien):
        try:
            verschoben = sortiere_protokoll_datei(p)
        except Exception:
            continue
        if verschoben:
            repariert.append((os.path.basename(p), verschoben))
    return repariert


VERDICHTUNG_LUECKE_SEK = 3


def verdichte_zeilen(lines, max_luecke_sek=VERDICHTUNG_LUECKE_SEK):
    out = []
    for clock, label, text in (lines or []):
        sek = _uhrzeit_sek(clock)
        if out:
            v_clock, v_label, v_text = out[-1]
            v_sek = _uhrzeit_sek(v_clock)
            passt = (label == v_label and sek is not None and v_sek is not None
                     and 0 <= sek - v_sek <= max_luecke_sek)
            if passt:
                out[-1] = (v_clock, v_label, (v_text + " " + str(text)).strip())
                continue
        out.append((clock, label, str(text)))
    return out


def transcribe_file(model, path, language=None, on_segment=None, out_path=None,
                    decode=None, initial_prompt=None, diarize=None):
    if decode is None:
        from plattform.rechenwerk import lade as _backend_rechenwerk
        decode_audio = _backend_rechenwerk().audio_decoder()
        decode = lambda p: decode_audio(p, sampling_rate=TARGET_RATE)
    audio = decode(path)
    segments, _ = model.transcribe(
        audio, language=language, beam_size=5, vad_filter=True,
        condition_on_previous_text=True, initial_prompt=initial_prompt or None,
    )
    f = None
    start_pos = 0
    if out_path:
        d = os.path.dirname(os.path.abspath(out_path))
        if d:
            os.makedirs(d, exist_ok=True)
        start_pos = os.path.getsize(out_path) if os.path.exists(out_path) else 0
        f = open(out_path, "a", encoding="utf-8")
    lines = []
    last_spk = None
    gew = {}
    min_diar_samples = TARGET_RATE * MIN_DIAR_MS // 1000
    rep_guard = RepetitionGuard()
    try:
        for s in segments:
            if not should_keep_segment(s, initial_prompt=initial_prompt):
                continue
            text = strip_hallucinations(s.text.strip())
            if text and initial_prompt:
                text = strip_prompt_tail(text, initial_prompt)
            if not text:
                continue
            text = kuerze_wortschleifen(text)
            text = apply_name_corrections(text)
            s_dauer = max(0.0, (getattr(s, "end", 0.0) or 0.0)
                          - (getattr(s, "start", 0.0) or 0.0))
            if ist_unmoegliches_tempo(text, s_dauer):
                continue
            s_wps = len(text.split()) / s_dauer if s_dauer > 0 else None
            if not rep_guard.allow(text, getattr(s, "start", None), s_wps):
                continue
            if diarize is not None:
                try:
                    st = int(max(0.0, getattr(s, "start", 0.0)) * TARGET_RATE)
                    en = int(max(0.0, getattr(s, "end", 0.0)) * TARGET_RATE)
                    if en - st >= min_diar_samples:
                        darf_neu = (
                            en - st >= TARGET_RATE * NEUER_SPRECHER_MIN_MS // 1000
                            and len(text.split()) >= NEUER_SPRECHER_MIN_WOERTER
                            and not is_filler_phrase(text))
                        try:
                            spk = diarize(audio[st:en], allow_new=darf_neu)
                        except TypeError:
                            spk = diarize(audio[st:en])
                        if spk:
                            last_spk = spk
                    if last_spk:
                        z, wo, la = gew.get(last_spk, (0, 0, 0))
                        gew[last_spk] = (z + 1, wo + len(text.split()),
                                         la + (1 if is_filler_phrase(text) else 0))
                        text = f"{last_spk}: {text}"
                except Exception:
                    pass
            clock = _fmt_ts(getattr(s, "start", 0.0))
            lines.append((clock, text))
            if f:
                f.write(f"[{clock}] {text}\n\n")
                f.flush()
            if on_segment:
                try:
                    on_segment(clock, text)
                except Exception:
                    pass
    finally:
        if f:
            f.close()

    gallery = getattr(diarize, "gallery", None) if diarize is not None else None
    if gallery is not None:
        mapping = gallery.merge_similar(gewichte=gew or None)
        if any(alt != neu for alt, neu in mapping.items()):
            lines = [(c, _remap_label_prefix(t, mapping)) for c, t in lines]
            if out_path:
                try:
                    with open(out_path, "rb") as fh:
                        davor = fh.read(start_pos).decode("utf-8").replace("\r\n", "\n")
                    _atomar_schreiben(out_path, davor + "".join(
                        f"[{c}] {t}\n\n" for c, t in lines))
                except (OSError, UnicodeDecodeError):
                    pass
    return lines


DEFAULT_SPEAKER_THRESHOLD = 0.4
DEFAULT_MERGE_THRESHOLD = 0.62
DEFAULT_SPLITTER_SIM = 0.45
DEFAULT_MIN_SPEAKER_SHARE = 0.02
MIN_WOERTER_JE_ZEILE = 5.0
MAX_LAUT_ANTEIL = 0.4
DEFAULT_MAX_SPEAKERS = 6


def transcribe_file_atomic(model, path, out_path, source_sha256=None, **kwargs):
    import tempfile
    target = os.path.abspath(out_path)
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".transkript-import-", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        write_header(temporary, source_sha256=source_sha256)
        lines = transcribe_file(model, path, out_path=temporary, **kwargs)
        os.replace(temporary, target)
        return lines
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def diarisierung_noetig(trennen_an, max_speakers, messmodus=False):
    if not trennen_an:
        return False
    try:
        mehrere = int(max_speakers) > 1
    except (TypeError, ValueError):
        mehrere = False
    return mehrere or bool(messmodus)
_SPEAKER_MODEL_NAME = "3dspeaker_speech_eres2net_base_200k_sv_zh-cn_16k-common.onnx"
# Offizielle Datei des Releases „speaker-recongition-models“ von sherpa-onnx, neu hochgeladen im
# November 2026 (39.593.766 Byte). Ältere Kopien desselben Namens haben eine andere Prüfsumme.
_SPEAKER_MODEL_SHA256 = "78d4730ad5a6dc1ed86914e2d76c796c6bfc6852f558dd1cbb9b16abd3c3f672"
_SPEAKER_MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
                      "speaker-recongition-models/"
                      "3dspeaker_speech_eres2net_base_200k_sv_zh-cn_16k-common.onnx")


def _speaker_label(i):
    return chr(ord("A") + i) if 0 <= i < 26 else f"S{i + 1}"


class SpeakerGallery:

    def __init__(self, threshold=DEFAULT_SPEAKER_THRESHOLD, max_speakers=DEFAULT_MAX_SPEAKERS):
        self.threshold = float(threshold)
        self.max_speakers = int(max_speakers)
        self._centroids = []
        self._counts = []
        self.letzte_zuordnung = None

    @staticmethod
    def _norm(v):
        v = np.asarray(v, dtype=np.float32).ravel()
        n = float(np.linalg.norm(v))
        return v / n if n > 0 else v

    def assign(self, embedding, allow_new=True):
        roh = np.asarray(embedding, dtype=np.float32).ravel()
        if roh.size == 0 or not np.all(np.isfinite(roh)):
            self.letzte_zuordnung = None
            return None
        e = self._norm(roh)
        best_i, best_sim = -1, -1.0
        sims = {}
        for i, c in enumerate(self._centroids):
            sim = float(np.dot(e, c))
            sims[_speaker_label(i)] = sim
            if sim > best_sim:
                best_sim, best_i = sim, i

        def spur(label, neu):
            self.letzte_zuordnung = {
                "label": label,
                "sim": best_sim if best_i >= 0 else None,
                "sims": sims,
                "neu": bool(neu),
                "darf_neu": bool(allow_new),
                "sprecher": len(self._centroids),
                "vektor": e,
            }
            return label

        if best_i >= 0 and best_sim >= self.threshold:
            k = self._counts[best_i]
            self._centroids[best_i] = self._norm(self._centroids[best_i] * k + e)
            self._counts[best_i] += 1
            return spur(_speaker_label(best_i), False)
        if not allow_new and best_i >= 0:
            self._counts[best_i] += 1
            return spur(_speaker_label(best_i), False)
        if len(self._centroids) >= self.max_speakers:
            i = best_i if best_i >= 0 else 0
            if self._counts:
                self._counts[i] += 1
            return spur(_speaker_label(i), False)
        self._centroids.append(e)
        self._counts.append(1)
        return spur(_speaker_label(len(self._centroids) - 1), True)

    def merge_similar(self, merge_threshold=DEFAULT_MERGE_THRESHOLD,
                      min_share=DEFAULT_MIN_SPEAKER_SHARE,
                      splitter_sim=DEFAULT_SPLITTER_SIM, gewichte=None):
        n = len(self._centroids)
        eltern = list(range(n))

        def wurzel(i):
            while eltern[i] != i:
                eltern[i] = eltern[eltern[i]]
                i = eltern[i]
            return i

        for i in range(n):
            for j in range(i + 1, n):
                if float(np.dot(self._centroids[i], self._centroids[j])) >= merge_threshold:
                    a, b = wurzel(i), wurzel(j)
                    if a != b:
                        eltern[max(a, b)] = min(a, b)

        for _ in range(max(n, 1)):
            zeilen, woerter, laute = {}, {}, {}
            for i in range(n):
                w = wurzel(i)
                z, wo, la = (gewichte or {}).get(_speaker_label(i), (0, 0, 0))
                zeilen[w] = zeilen.get(w, 0) + (z if gewichte else self._counts[i])
                woerter[w] = woerter.get(w, 0) + wo
                laute[w] = laute.get(w, 0) + la

            def wirkt_wie_person(w, zeilen=zeilen, woerter=woerter, laute=laute):
                if not gewichte:
                    return True
                if not zeilen.get(w):
                    return False
                return (woerter[w] / zeilen[w] >= MIN_WOERTER_JE_ZEILE
                        and laute[w] / zeilen[w] <= MAX_LAUT_ANTEIL)

            basis = woerter if gewichte else zeilen
            gesamt = float(sum(basis.values())) or 1.0
            anteil = {w: basis[w] / gesamt for w in basis}
            gross = [w for w, a in anteil.items()
                     if a >= min_share and wirkt_wie_person(w)]
            if not gross:
                break
            veraendert = False
            for w in list(anteil):
                if w in gross:
                    continue
                ziel = max(gross, key=lambda g: float(np.dot(self._centroids[w],
                                                             self._centroids[g])))
                if (wirkt_wie_person(w)
                        and float(np.dot(self._centroids[w],
                                         self._centroids[ziel])) < splitter_sim):
                    continue
                eltern[w] = ziel
                veraendert = True
            if not veraendert:
                break

        neu_index, mapping = {}, {}
        for i in range(n):
            w = wurzel(i)
            if w not in neu_index:
                neu_index[w] = len(neu_index)
            mapping[_speaker_label(i)] = _speaker_label(neu_index[w])
        return mapping


def diar_model_dir():
    return os.path.join(anwendung.datenordner(), "modelle")


def _datei_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_speaker_model(on_status=None):
    d = diar_model_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, _SPEAKER_MODEL_NAME)
    if os.path.exists(path) and _datei_sha256(path) == _SPEAKER_MODEL_SHA256:
        return path
    import urllib.request
    if on_status:
        on_status("Lade Sprecher-Modell (einmalig ~40 MB) …")
    tmp = path + ".part"
    req = urllib.request.Request(_SPEAKER_MODEL_URL, headers={"User-Agent": anwendung.NAME})
    with urllib.request.urlopen(req, timeout=300) as r:
        daten = r.read()
    if hashlib.sha256(daten).hexdigest() != _SPEAKER_MODEL_SHA256:
        raise RuntimeError("Das Sprecher-Modell hat eine andere Prüfsumme als erwartet und "
                           "wurde nicht gespeichert.")
    with open(tmp, "wb") as fo:
        fo.write(daten)
    os.replace(tmp, path)
    return path


class SherpaSpeakerEmbedder:

    def __init__(self, model_path=None, num_threads=1, on_status=None):
        import sherpa_onnx
        model_path = model_path or ensure_speaker_model(on_status=on_status)
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=model_path, num_threads=num_threads, debug=False)
        self._ext = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)

    def embed(self, audio, sr=TARGET_RATE):
        stream = self._ext.create_stream()
        stream.accept_waveform(sample_rate=sr, waveform=np.asarray(audio, dtype=np.float32))
        stream.input_finished()
        return np.asarray(self._ext.compute(stream), dtype=np.float32)


def make_diarizer(threshold=DEFAULT_SPEAKER_THRESHOLD, on_status=None, embedder=None,
                  max_speakers=DEFAULT_MAX_SPEAKERS):
    if embedder is None:
        embedder = SherpaSpeakerEmbedder(on_status=on_status)
    gallery = SpeakerGallery(threshold=threshold, max_speakers=max_speakers)

    def diarize(audio, allow_new=True):
        try:
            return gallery.assign(embedder.embed(audio), allow_new=allow_new)
        except Exception:
            return None
    diarize.gallery = gallery
    return diarize


class LevelMonitor(threading.Thread):

    def __init__(self, pa, device_index, on_level, stop_event, chunk_s=0.1):
        super().__init__(daemon=True)
        self.pa = pa
        self.device_index = device_index
        self.on_level = on_level
        self.stop_event = stop_event
        self.chunk_s = chunk_s

    def run(self):
        try:
            with PA_SPERRE:
                if pa_beendet(self.pa):
                    return
                info = self.pa.get_device_info_by_index(self.device_index)
            rate = int(info["defaultSampleRate"])
            channels = int(info["maxInputChannels"]) or 1
            stream = pa_oeffnen(
                self.pa, format=pyaudio.paFloat32, channels=channels, rate=rate, input=True,
                frames_per_buffer=int(rate * self.chunk_s),
                input_device_index=self.device_index)
        except Exception:
            return
        auswahl = KanalAuswahl(channels)
        try:
            while not self.stop_event.is_set():
                raw = stream.read(int(rate * self.chunk_s), exception_on_overflow=False)
                mono = to_mono_f32(raw, channels, pyaudio.paFloat32, auswahl=auswahl)
                if len(mono):
                    try:
                        self.on_level(float(np.sqrt(np.mean(mono ** 2))))
                    except Exception:
                        pass
        finally:
            strom_schliessen(stream, self.pa)


def export_docx(md_path, docx_path):

    from docx import Document

    def _docx_runs(p, text):
        for teil in re.split(r"(\*\*[^*]+\*\*)", text or ""):
            if not teil:
                continue
            if teil.startswith("**") and teil.endswith("**") and len(teil) > 4:
                p.add_run(teil[2:-2]).bold = True
            else:
                p.add_run(teil)

    doc = Document()
    try:
        import datetime as _dt
        _jetzt = _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
        _eig = doc.core_properties
        _eig.author = "Live-Transkription"
        _eig.last_modified_by = "Live-Transkription"
        _eig.created = _jetzt
        _eig.modified = _jetzt
        _eig.revision = 1
    except Exception:
        pass
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    line_re = re.compile(r"^\[([0-9:]+)\]\s*(?:\*\*(.+?):\*\*)?\s*(.*)$")
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line == "---":
            continue
        if line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("_") and line.endswith("_"):
            p = doc.add_paragraph()
            p.add_run(line.strip("_")).italic = True
        else:
            m = line_re.match(line)
            if m:
                clock, label, text = m.groups()
                p = doc.add_paragraph()
                head = f"[{clock}] " + (f"{label}: " if label else "")
                p.add_run(head).bold = True
                _docx_runs(p, text)
            else:
                _docx_runs(doc.add_paragraph(), line)
    from io import BytesIO
    document_bytes = BytesIO()
    doc.save(document_bytes)
    _atomar_schreiben(docx_path, document_bytes.getvalue())
    return docx_path


_make_pa_plattform = _plattform_audio().binde('make_pa', globals())


PA_SPERRE = threading.RLock()
_PA_FREI = threading.Condition(PA_SPERRE)
_PA_BEENDET = weakref.WeakSet()
_PA_SPAETER = weakref.WeakSet()
_PA_NUTZER = weakref.WeakKeyDictionary()
_PA_GESCHLOSSEN = weakref.WeakSet()
PA_BEENDEN_HOECHSTENS_SEK = 5.0


def make_pa():
    with PA_SPERRE:
        return _make_pa_plattform()


def pa_beendet(pa):
    try:
        return pa in _PA_BEENDET
    except TypeError:
        return False


def pa_nutzer(pa):
    try:
        return len(_PA_NUTZER.get(pa, ()))
    except TypeError:
        return 0


def _pa_terminieren(pa):
    pa.terminate()
    try:
        _PA_BEENDET.add(pa)
        _PA_SPAETER.discard(pa)
    except TypeError:
        pass
    _PA_FREI.notify_all()


def pa_beenden(pa, timeout=None):
    if pa is None:
        return True
    timeout = PA_BEENDEN_HOECHSTENS_SEK if timeout is None else timeout
    ende = time.monotonic() + max(0.0, float(timeout))
    frei = PA_SPERRE.acquire(timeout=max(0.0, ende - time.monotonic()))
    if not frei:
        return False
    try:
        while not pa_beendet(pa) and pa_nutzer(pa) > 0:
            rest = ende - time.monotonic()
            if rest <= 0:
                return False
            _PA_FREI.wait(rest)
        if pa_beendet(pa):
            return True
        _pa_terminieren(pa)
        return True
    finally:
        PA_SPERRE.release()


def pa_beenden_wenn_frei(pa):
    if pa is None:
        return True
    with PA_SPERRE:
        if pa_beendet(pa):
            return True
        if pa_nutzer(pa) == 0:
            _pa_terminieren(pa)
            return True
        try:
            _PA_SPAETER.add(pa)
        except TypeError:
            pass
        return False


def pa_oeffnen(pa, **kwargs):
    with PA_SPERRE:
        if pa_beendet(pa) or pa in _PA_SPAETER:
            raise OSError("PortAudio ist bereits beendet")
        stream = pa.open(**kwargs)
        try:
            _PA_NUTZER.setdefault(pa, weakref.WeakSet()).add(stream)
        except TypeError:
            for schritt in (stream.stop_stream, stream.close):
                try:
                    schritt()
                except Exception:
                    pass
            raise OSError("PortAudio-Instanz nicht zaehlbar")
        return stream


def strom_schliessen(stream, pa=None):
    if stream is None:
        return
    with PA_SPERRE:
        if pa is not None and pa_beendet(pa):
            return
        offen = None
        if pa is not None:
            try:
                offen = _PA_NUTZER.get(pa)
            except TypeError:
                offen = None
        try:
            if stream in _PA_GESCHLOSSEN:
                return
        except TypeError:
            pass
        try:
            stream.stop_stream()
        except Exception:
            pass
        try:
            stream.close()
            geschlossen = True
        except Exception:
            geschlossen = False
        if geschlossen:
            try:
                _PA_GESCHLOSSEN.add(stream)
            except TypeError:
                pass
        if offen is None or not geschlossen or stream not in offen:
            _PA_FREI.notify_all()
            return
        offen.discard(stream)
        if pa_nutzer(pa) == 0 and pa in _PA_SPAETER:
            try:
                _pa_terminieren(pa)
            except Exception:
                pass
        _PA_FREI.notify_all()


list_input_devices = _plattform_audio().binde('list_input_devices', globals())


list_loopback_devices = _plattform_audio().binde('list_loopback_devices', globals())


def loopback_index_fuer(pa, wiedergabe_name):
    if aufnahmepegel is None or not wiedergabe_name:
        return None
    for index, name in list_loopback_devices(pa):
        if aufnahmepegel._namen_passen(
                aufnahmepegel._ohne_loopback_zusatz(name), wiedergabe_name):
            return index
    return None


default_mic_index = _plattform_audio().binde('default_mic_index', globals())


BEVORZUGTES_MIKROFON = os.environ.get("TRANSKRIPT_MIKROFON", "").strip().lower()
FILTER_MIKROFONE = ("broadcast", "krisp", "voicemod", "voicemeeter", "virtual")


def bevorzugtes_mikrofon_index(pa, eingaenge=None):
    if not BEVORZUGTES_MIKROFON:
        return None
    if eingaenge is None:
        eingaenge = list_input_devices(pa)
    treffer = [i for i, name, _rate, _ch in eingaenge
               if BEVORZUGTES_MIKROFON in name.lower()
               and not any(f in name.lower() for f in FILTER_MIKROFONE)]
    if not treffer:
        return None
    try:
        std_api = pa.get_default_input_device_info()["hostApi"]
    except Exception:
        std_api = None

    def rang(i):
        try:
            api = pa.get_device_info_by_index(i).get("hostApi")
        except Exception:
            api = None
        return (api != std_api, i)
    return min(treffer, key=rang)


def geraet_ohne_index(text):
    return re.sub(r"^\[\d+\]\s*", "", text or "")


default_loopback_index = _plattform_audio().binde('default_loopback_index', globals())


def _xdg_dokumente(heim):
    """Dokumentenordner aus user-dirs.dirs (Linux), sonst None."""
    basis = os.environ.get("XDG_CONFIG_HOME") or os.path.join(heim, ".config")
    try:
        with open(os.path.join(basis, "user-dirs.dirs"), encoding="utf-8") as f:
            m = re.search(r'^XDG_DOCUMENTS_DIR="(.+)"$', f.read(), re.M)
    except (OSError, UnicodeError):
        return None
    pfad = os.path.normpath(m.group(1).replace("$HOME", heim)) if m else ""
    return pfad if os.path.isabs(pfad) and os.path.isdir(pfad) else None


def default_transcript_dir():
    heim = os.path.expanduser("~")
    for ordner in (_xdg_dokumente(heim), os.path.join(heim, "Documents"),
                   os.path.join(heim, "Dokumente")):
        if ordner and os.path.isdir(ordner):
            return os.path.join(ordner, "Transkripte")
    return os.path.join(heim, "Transkripte")


def auto_out_path(folder=None):
    folder = folder or default_transcript_dir()
    return os.path.join(folder, datetime.now().strftime("Transkript_%Y-%m-%d_%H-%M-%S.md"))


def write_header(out_path, source_sha256=None):
    d = os.path.dirname(os.path.abspath(out_path))
    if d:
        os.makedirs(d, exist_ok=True)
    text = f"# Gesprächsprotokoll {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
    if source_sha256:
        text += f"<!-- source-content-sha256: {source_sha256} -->\n\n"
    erkennung = "Whisper" if _sys.platform == "darwin" else "faster-whisper"
    text += (sprache.tr(f"_Lokale Live-Transkription ({erkennung}), Fassung {APP_VERSION}.")
             + ("" if source_sha256 else sprache.tr(" Einwilligung der Beteiligten vom Nutzer bestätigt."))
             + "_\n\n---\n\n")
    _atomar_schreiben(out_path, text)


class SummaryError(RuntimeError):
    pass


class SummaryAborted(SummaryError):
    pass


class KontextUnterschaetzt(SummaryError):
    pass


SUMMARY_NUM_CTX = 131072
SUMMARY_MIN_NUM_CTX = 32768
SUMMARY_PROMPT_RESERVE = 512
SUMMARY_NUM_PREDICT = 4000
SUMMARY_CHUNK_CHARS = 40000
SUMMARY_TIMEOUT = 900

NAMENSREGEL = (
    "Firmen-, Produkt- und Personennamen NUR so wiedergeben, wie sie wörtlich im "
    "Protokoll stehen. Korrigiere sie nicht, auch wenn sie falsch geschrieben "
    "oder verhört wirken. Erfinde keinen Namen, der nicht im Protokoll steht. "
    "Setze Vor- und Nachnamen NUR dann zu einem vollen Namen zusammen, wenn beide "
    "im Protokoll zusammen als DIESELBE Person genannt werden — ist nur der "
    "Nachname bestätigt, nenne nur den Nachnamen. Übernimm Zeit- und Mengenangaben "
    "wörtlich („ein halbes Jahr“ ist nicht „ein Jahr“); bei widersprüchlichen "
    "Angaben im Protokoll nenne beide, statt dich für eine zu entscheiden. "
    "Reine Zuhör-Laute („Mhm“, „Hmm“, „Ähm“) sind KEINE Aussage und keine "
    "Zustimmung — werte sie nicht als Bestätigung einer Frage oder Behauptung."
    + " " + "Rechne nichts selbst aus und wende keine Faustregel an: Beträge, "
    "Prozentsätze, Spannen und Ergebnisse nur so, wie sie im Protokoll gesagt "
    "wurden. Nennt jemand eine Faustregel, gib die Regel wieder — kein selbst "
    "errechnetes Ergebnis."
)

BEISPIELREGEL = (
    "Ein Beispiel, mit dem jemand im Gespräch etwas erklärt, ist keine Angabe über die "
    "andere Person."
)
RECHENREGEL_KENNSATZ = "Rechne nichts selbst aus und wende keine Faustregel an"

AUSGABEREGEL = (
    "Beginne unmittelbar mit der Zusammenfassung. Keine Einleitung, keine "
    "Ankündigung dessen, was du gleich tust, kein Kommentar über deine "
    "Vorgehensweise und keine Rückfrage.\n"
)

SUMMARY_CONTENT_RULES = (
    "FAKTENTREUE UND VOLLSTÄNDIGKEIT:\n"
    "- Unterscheide ausdrücklich: Ausgangslage, besprochene Möglichkeit, Empfehlung, "
    "tatsächlich getroffene Entscheidung, konkrete Zusage und noch offene Frage. "
    "Aus einer Frage, einem Beispiel, einer Vermutung oder einem Vorschlag wird keine Tatsache.\n"
    "Ein erwähnter Betrag oder eine erwähnte Möglichkeit ist nicht automatisch ein Wunsch "
    "oder eine Empfehlung; kennzeichne Erwähnung, Wunsch und Empfehlung getrennt.\n"
    "- Erhalte alle wesentlichen Zusagen und nächsten Schritte. Nenne jeweils Handlung, "
    "Zuständigkeit und Frist nur soweit ausdrücklich genannt; ergänze fehlende Angaben nicht.\n"
    "Die Frist gehört in denselben Punkt wie die zugesagte Handlung. Relative Angaben wie "
    "'bis dahin' bleiben mit ihrem im Original eindeutig genannten Zeitbezug verbunden: "
    "Verknüpfe die Handlung direkt mit dem betreffenden Zeitpunkt, Termin oder Ereignis. "
    "Eine getrennte Terminliste ersetzt die Frist bei der Aufgabe nicht. Ist der "
    "Zeitbezug unklar, kennzeichne ihn als unklar statt ihn zu ergänzen.\n"
    "- Bewahre Verneinungen, Bedingungen und Unsicherheiten. Eine noch ausstehende Prüfung "
    "ist kein Ergebnis; eine angebotene Option ist kein Abschluss. Bei einer ausdrücklich "
    "korrigierten Angabe gilt die Korrektur, sonst bleibt der Widerspruch sichtbar.\n"
    "- Ordne Zahlen dem richtigen Produkt, Zeitraum und Sachverhalt zu. Verwechsle "
    "Angebot, Ergebnis und Beispielrechnung nicht. Erhalte wichtige Beträge, "
    "Einheiten und Fristen zusammen mit ihrer Bedeutung. Keine neuen Berechnungen.\n"
    "- Sprecher-Labels sind maschinelle Zuordnungen. Leite daraus keine sichere Personenzahl "
    "und keine unbelegte Identität ab. Nenne Personen nur so, wie sie im Protokoll stehen.\n"
    "- Gliedere nach dem gewählten Profil. Fasse Wiederholungen zusammen, streiche Smalltalk "
    "und leere Überschriften. Prüfe vor der Ausgabe, ob wesentliche Entscheidungen, Zusagen "
    "und offene Fragen aus dem gesamten Gespräch enthalten sind.\n"
    "- Eine Zusage ohne Termin erhält keine implizite Frist wie 'unverzüglich' oder "
    "'zeitnah'. Behalte die sprechende Rolle bei jeder Aufgabe bei; erfinde keine "
    "Berufsrolle wie Sachbearbeiter. Wenn die Rolle unklar ist, kennzeichne sie als unklar.\n"
    "- Eine ausdrückliche Korrektur ersetzt nur die korrigierte Angabe desselben "
    "Sachverhalts. Sie ändert keine anderen Zahlen oder Wünsche. Offene Punkte "
    "dürfen nur tatsächlich gestellte, unbeantwortete Fragen sein, keine ausgedachten "
    "Nachfragen oder fachlich denkbaren Informationslücken.\n"
)

DEFAULT_SUMMARY_PROMPT = (
    "Du bist Protokollassistent. Fasse das folgende Gesprächsprotokoll präzise "
    "auf Deutsch zusammen: Kernthemen, Ergebnisse und offene To-dos als "
    "Stichpunkte. Antworte auch dann auf Deutsch, wenn Teile des Gesprächs "
    "englisch sind. Erfinde nichts.\n\n"
    "Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Ignoriere "
    "sinnlose Einwürfe und Floskeln ohne Inhalt.\n\n"
    "PROTOKOLL:\n{transkript}\n\n"
    + NAMENSREGEL + "\n\n" + BEISPIELREGEL + "\n\n{zusatz}\nZUSAMMENFASSUNG:"
)

DEFAULT_REDUCE_PROMPT = (
    "Du bist Protokollassistent. Unten stehen Zusammenfassungen aufeinander "
    "folgender Abschnitte EINES Gesprächs. Führe sie auf Deutsch zu einer "
    "einzigen Zusammenfassung zusammen: Kernthemen, Ergebnisse, offene To-dos. "
    "Fasse Doppeltes zusammen, erfinde nichts, ergänze nichts.\n\n"
    "ABSCHNITTE:\n{teile}\n\n{zusatz}\nGESAMTZUSAMMENFASSUNG:"
)

VERLAUF_UEBERSCHRIFT = "**Gesprächsverlauf (chronologisch)**"
SPRACHREGEL = ""
PROFIL_ENDUNG = ""
VERLAUF_ABSCHNITT_MINUTEN = 30
VERLAUF_NUM_PREDICT = 4000
SPRECHERREGEL = (
    "Wer etwas gesagt hat, steht vor dem Doppelpunkt: „Ich\" ist die Person am Mikrofon, "
    "„Gegenüber\" (auch mit Buchstaben, z. B. „Gegenüber B\") die andere Seite. Schreibe eine "
    "persönliche Angabe NUR dann jemandem zu, wenn diese Person sie selbst sagt oder mit eigenen "
    "Worten bestätigt; „Mhm\", „Ja\" oder „Okay\" darauf ist keine Bestätigung."
    + " " + BEISPIELREGEL
)
VERLAUF_PROMPT = (
    "Du bist Protokollassistent. Unten steht der Abschnitt {von}–{bis} Uhr eines "
    "Gesprächsprotokolls. Erstelle daraus den GESPRÄCHSVERLAUF dieses Abschnitts: eine "
    "chronologische Liste der Themen von seiner ersten bis zu seiner letzten Zeile. Ein Eintrag "
    "je Thema, nicht je Äußerung — fasse alles, was zu einem Thema gesagt wurde, in einem Eintrag "
    "zusammen, mit den konkreten Angaben (Zahlen, Namen, "
    "Hinweise, Zusagen). Format je Eintrag: „- [hh:mm] Thema: Angaben“. Höchstens {anzahl} "
    "Einträge; nur Uhrzeiten aus diesem Abschnitt. Keine Bewertung, keine Einleitung. Erfinde nichts.\n\n"
    "Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere "
    "unsichere Stellen mit „(unklar)\" statt zu raten.\n\n"
    "PROTOKOLL:\n{transkript}\n\n" + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n"
    + "GESPRÄCHSVERLAUF:\n"
)


def _uhr_sekunden(c):
    sek = _uhrzeit_sek(c)
    if sek is None:
        raise ValueError(f"keine Uhrzeit hh:mm:ss: {c!r}")
    return sek


def _verlauf_uhr(c):
    m = re.fullmatch(r"\s*(\d{1,4}):(\d{2})\s*", str(c or ""))
    if m:
        gesamt = int(m.group(1)) * 60 + int(m.group(2))
        c = f"{gesamt // 3600:02d}:{gesamt // 60 % 60:02d}:{gesamt % 60:02d}"
    return _uhr_sekunden(c)


def verlauf_abschnitte(lines, minuten=VERLAUF_ABSCHNITT_MINUTEN):
    teile, cur, start = [], [], None
    try:
        for z in lines:
            s = _verlauf_uhr(z[0])
            if cur and (s - start) % 86400 >= minuten * 60:
                teile.append(cur)
                cur = []
            if not cur:
                start = s
            cur.append(z)
    except (ValueError, TypeError):
        return [list(lines)] if lines else []
    if cur:
        teile.append(cur)
    return teile


def verlauf_hoechstens(lines):
    try:
        dauer = (_verlauf_uhr(lines[-1][0]) - _verlauf_uhr(lines[0][0])) % 86400
    except (ValueError, IndexError, TypeError):
        return 12
    return max(12, -(-dauer // 120))


SUMMARY_MODEL_RANKING = (
    "gemma4:12b-it-qat",
    "ministral-3:8b-instruct-2512-q8_0",
    "gemma4:12b-it-q8_0",
    "qwen3.5:9b-q8_0",
    "ministral-3:8b",
    "gemma4:12b",
)

AUTO_MODEL_LABEL = "Automatisch"


def pick_model(available, ranking=SUMMARY_MODEL_RANKING, budget=None, backends=None):
    passend = [(n, s) for n, s in (available or []) if model_fits(s, budget)]
    if not passend:
        if available:
            grenze = SUMMARY_MODEL_MAX_BYTES if budget is None else budget
            return None, ("Kein installiertes Modell passt in den Grafikspeicher "
                          f"(Budget {grenze / 1024 ** 3:.0f} GB).")
        return None, keine_quelle_grund(backends)

    namen = {n for n, _ in passend}
    if APPLE_KI_MODELL in namen:
        return APPLE_KI_MODELL, f"{APPLE_KI_MODELL} — eingebaute KI des Macs, ohne Ollama"
    for kandidat in ranking:
        if kandidat in namen:
            return kandidat, f"{kandidat} — erste verfügbare Empfehlung"

    ollama = [(n, s) for n, s in passend if ist_ollama_modell(n)]
    if not ollama:
        name = passend[0][0]
        return name, f"{name} — lokaler OpenAI-kompatibler Server (eigene Wahl)"
    passend = ollama
    name, size = max(passend, key=lambda t: t[1] or 0)
    return name, (f"{name} — größtes Modell, das in den Grafikspeicher passt "
                  f"(Schätzung)")


def summary_model_family(name, ranking=SUMMARY_MODEL_RANKING):
    full = (name or "").lower()
    if any(x in full for x in ("ocr", "embed", "whisper", "asr", "rerank")):
        return None
    identity = full.split(":", 1)[0]
    if re.search(r"(?:^|[/_.-])(?:gemma-?4|g4)(?=$|[/_.-])", identity):
        return "gemma4"
    base = identity.rsplit("/", 1)[-1]
    explicitly_ranked = full in {n.lower() for n in ranking}
    for family in ("ministral", "mistral", "qwen", "llama", "gemma", "phi"):
        pattern = re.escape(family) + r"-?\d*(?:\.\d+)?"
        if re.fullmatch(pattern, base) or (explicitly_ranked and
                re.match(pattern + r"(?:$|-)", base)):
            return family
    return None


def pick_retry_model(aktuell, available, ranking=SUMMARY_MODEL_RANKING,
                     attempts=None):
    history = list(attempts) if attempts is not None else [aktuell]
    if not history or len(history) >= 6:
        return None, "Zusammenfassung beendet: Versuchslimit erreicht"
    family_of = lambda name: summary_model_family(name, ranking)
    current = history[-1]
    family = family_of(current)
    used = {family_of(n) or n.lower().split(":", 1)[0]
            for n in history}
    key = family or current.lower().split(":", 1)[0]
    count = sum((family_of(n) or n.lower().split(":", 1)[0]) == key
                for n in history)
    if count < 2:
        return current, f"Zweitversuch / Versuch {len(history)+1} mit {current}"
    if len(used) >= 3:
        return None, "Zusammenfassung beendet: Familienlimit erreicht"
    candidates = {n: s for n, s in (available or [])
                  if family_of(n) and model_fits(s)
                  and family_of(n) not in used}
    ordered = [n for n in ranking if n in candidates]
    ordered += [n for n in candidates if n not in ordered]
    if not ordered:
        return None, "Zusammenfassung beendet: kein anderes passendes Textmodell installiert"
    model = ordered[0]
    return model, f"Versuch {len(history)+1} mit {model} (andere Modellfamilie)"


RETRY_INSTRUCTION_HINT = (
    "WICHTIG — der vorige Versuch wurde verworfen ({codes}). Schreibe nur, was "
    "im Protokoll wörtlich steht. Keine Genehmigung, Pflicht, Zuständigkeit, "
    "Frist oder Entscheidung behaupten, die "
    "dort nicht ausgesprochen wurde. Im Zweifel die Aussage weglassen.")


def retry_instruction(codes, extra=""):
    if isinstance(codes, str):
        codes = [codes]
    codes = list(codes or ())
    hinweis = RETRY_INSTRUCTION_HINT.format(
        codes=", ".join(codes) if codes else "nicht belegte Aussage")
    vorher = (extra or "").strip()
    return (vorher + "\n\n" + hinweis) if vorher else hinweis


def model_fits(size_bytes, budget=None):
    if size_bytes is None:
        return True
    try:
        return int(size_bytes) <= (SUMMARY_MODEL_MAX_BYTES if budget is None else budget)
    except (TypeError, ValueError):
        return True


def format_model_label(name, size_bytes=None, budget=None):
    if size_bytes is None:
        return name
    gb = float(size_bytes) / 1024 ** 3
    mark = "" if model_fits(size_bytes, budget) else "! "
    zahl = f"{gb:.1f}" if sprache.englisch() else f"{gb:.1f}".replace(".", ",")
    return f"{mark}{name}  ({zahl} GB)"


def model_name_from_label(label):
    s = (label or "").strip()
    if s.startswith("!"):
        s = s[1:].strip()
    return s.split("  (")[0].strip()


def _ollama_tags(url, timeout):
    import json
    import urllib.request

    with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def list_ollama_models(url=DEFAULT_OLLAMA_URL, timeout=5):
    try:
        data = _ollama_tags(url, timeout) or {}
    except Exception:
        return []
    out = []
    for m in data.get("models", []):
        name = m.get("name") or m.get("model")
        if not name:
            continue
        caps = m.get("capabilities")
        if caps is not None and "completion" not in caps:
            continue
        out.append((name, m.get("size")))
    out.sort(key=lambda t: (not model_fits(t[1]), t[1] or 0))
    return out


FREMD_LLM_ROUTER_STANDARD = "http://127.0.0.1:8081"


def _llm_router_urls():
    roh = os.environ.get("TRANSKRIPT_LLM_ROUTER", FREMD_LLM_ROUTER_STANDARD)
    return [u.strip().rstrip("/") for u in roh.split(",") if u.strip()]


def _json_http(url, body=None, timeout=10):
    import json
    import urllib.request

    daten = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=daten, headers={"Content-Type": "application/json"},
        method="GET" if body is None else "POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        roh = r.read().decode("utf-8") or "{}"
    try:
        return json.loads(roh)
    except ValueError:
        return {}


def fremde_llms_entladen(ollama_url=DEFAULT_OLLAMA_URL, router_urls=None,
                         timeout=10, _http=None):
    if os.environ.get("TRANSKRIPT_LLM_ENTLADEN", "0").strip() != "1":
        return []
    http = _http or _json_http
    ergebnis = []
    basis = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/")
    try:
        geladen = (http(basis + "/api/ps", None, timeout) or {}).get("models", [])
    except Exception:
        geladen = []
    for m in geladen:
        name = m.get("name") or m.get("model")
        if not name:
            continue
        try:
            http(basis + "/api/generate", {"model": name, "keep_alive": 0}, timeout)
            ergebnis.append(f"ollama:{name}")
        except Exception:
            ergebnis.append(f"ollama:{name} (Fehler)")
    for url in (_llm_router_urls() if router_urls is None else router_urls):
        url = url.rstrip("/")
        try:
            daten = (http(url + "/v1/models", None, timeout) or {}).get("data", [])
        except Exception:
            continue
        for m in daten:
            status = m.get("status")
            wert = status.get("value") if isinstance(status, dict) else status
            if wert != "loaded" or not m.get("id"):
                continue
            try:
                http(url + "/models/unload", {"model": m["id"]}, timeout)
                ergebnis.append(f"router:{m['id']}")
            except Exception:
                ergebnis.append(f"router:{m['id']} (Fehler)")
    return ergebnis


GPU_PRIORITAET_TRANSKRIPT = 1


def gpu_prioritaet_senken(klasse=GPU_PRIORITAET_TRANSKRIPT):
    if _aktuelle_plattform() != "windows":
        return None
    if os.environ.get("TRANSKRIPT_GPU_PRIORITAET", "").strip().lower() == "aus":
        return None
    try:
        import ctypes
        gdi = ctypes.WinDLL("gdi32")
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        setzen = gdi.D3DKMTSetProcessSchedulingPriorityClass
        setzen.argtypes = [ctypes.c_void_p, ctypes.c_int]
        setzen.restype = ctypes.c_long
        lesen = gdi.D3DKMTGetProcessSchedulingPriorityClass
        lesen.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        lesen.restype = ctypes.c_long
        prozess = k32.GetCurrentProcess()
        if setzen(prozess, int(klasse)) != 0:
            return None
        wert = ctypes.c_int(-1)
        if lesen(prozess, ctypes.byref(wert)) != 0:
            return None
        return wert.value
    except Exception:
        return None


APPLE_KI_MODELL = "Apple Intelligence (Mac)"
APPLE_KI_NUM_PREDICT = 1500
APPLE_KI_POLISH_NUM_PREDICT = 2500
APPLE_KI_KONTEXT_ANTEIL = 0.75


def _apple_ki():
    import sys
    if sys.platform != "darwin":
        return None
    try:
        from plattform.rechenwerk import _macos_apple_ki
    except Exception:
        return None
    return _macos_apple_ki


def apple_ki_status():
    modul = _apple_ki()
    if modul is None:
        return {"verfuegbar": False, "kontext": 0, "grund": "nur auf dem Mac"}
    try:
        return modul.status()
    except Exception as e:
        return {"verfuegbar": False, "kontext": 0, "grund": str(e)}


def summary_models(backends=None):
    if backends is None:
        backends = llm_backends_erkennen()
    return backends_modelle(backends)


def _apple_ki_raw(prompt, options, timeout):
    modul = _apple_ki()
    if modul is None:
        raise SummaryError("Apple Intelligence gibt es nur auf dem Mac.")
    schema = options.get("_response_schema")
    if schema is not None:
        import json
        prompt = (prompt + "\n\nAntworte ausschließlich mit gültigem JSON nach diesem "
                  "JSON-Schema, ohne Erklärung und ohne Codeblock:\n"
                  + json.dumps(schema, ensure_ascii=False))
    try:
        data = modul.erzeugen(prompt, options.get("num_predict", APPLE_KI_NUM_PREDICT), timeout)
    except Exception as e:
        raise SummaryError(f"Apple Intelligence antwortet nicht ({type(e).__name__}: {e}).") from e
    if data.get("fehler") == "kontext":
        raise KontextUnterschaetzt(data.get("meldung") or "Kontextfenster überschritten.")
    if data.get("fehler"):
        raise SummaryError(data.get("meldung") or "Apple Intelligence meldet einen Fehler.")
    text = data.get("response") or ""
    if schema is not None:
        text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
    return {"response": text, "done_reason": data.get("done_reason", "stop")}

LM_STUDIO_URL = "http://127.0.0.1:1234"
OPENAI_URLS_ENV = "TRANSKRIPT_OPENAI_URLS"
_OPENAI_NAME = re.compile(r"^(LM Studio|Lokaler Server \(([^()\s]+)\)) · (.+)$")
OPENAI_KONTEXT_STANDARD = 4096
_OPENAI_NICHT_TEXT = ("embed", "whisper", "rerank", "ocr", "tts", "asr")


def _openai_urls():
    urls = [LM_STUDIO_URL]
    for teil in os.environ.get(OPENAI_URLS_ENV, "").split(","):
        u = teil.strip().rstrip("/")
        if u.endswith("/v1"):
            u = u[:-3]
        if not u or u in urls:
            continue
        if re.match(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$", u):
            urls.append(u)
    return urls


def openai_modellname(url, modell_id):
    basis = (url or "").rstrip("/")
    if basis == LM_STUDIO_URL:
        return f"LM Studio · {modell_id}"
    host = re.sub(r"^https?://", "", basis)
    return f"Lokaler Server ({host}) · {modell_id}"


def openai_modell_aufloesen(name):
    m = _OPENAI_NAME.match(name or "")
    if not m:
        return None
    url = LM_STUDIO_URL if m.group(2) is None else "http://" + m.group(2)
    return url, m.group(3).strip()


def ist_openai_modell(name):
    return openai_modell_aufloesen(name) is not None


def ist_ollama_modell(name):
    return bool(name) and name != APPLE_KI_MODELL and not ist_openai_modell(name)


def _http_json(url, timeout, daten=None):
    import json
    import urllib.request

    body = None if daten is None else json.dumps(daten).encode("utf-8")
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


_openai_kontext_cache = {}


def list_openai_models(url=LM_STUDIO_URL, timeout=2):
    basis = url.rstrip("/")
    eintraege = []
    try:
        roh = _http_json(basis + "/api/v0/models", timeout) or {}
        for m in roh.get("data", []):
            if m.get("type") not in (None, "llm", "vlm"):
                continue
            mid = m.get("id")
            if not mid:
                continue
            geladen = m.get("loaded_context_length") if m.get("state") == "loaded" else None
            eintraege.append((mid, geladen))
    except Exception:
        eintraege = None
    if eintraege is None:
        try:
            roh = _http_json(basis + "/v1/models", timeout) or {}
        except Exception:
            return []
        eintraege = [(m.get("id"), None) for m in roh.get("data", []) if m.get("id")]
    out = []
    for mid, kontext in eintraege:
        if any(x in mid.lower() for x in _OPENAI_NICHT_TEXT):
            continue
        name = openai_modellname(basis, mid)
        if type(kontext) is int and kontext > 0:
            _openai_kontext_cache[name] = kontext
        out.append((name, None))
    return out


def summary_model_budget():
    if _sys.platform != "darwin":
        return SUMMARY_MODEL_MAX_BYTES
    import subprocess
    try:
        ram = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                 text=True, timeout=5).stdout.strip())
    except Exception:
        return SUMMARY_MODEL_MAX_BYTES
    return min(SUMMARY_MODEL_MAX_BYTES, ram // 2) if ram > 0 else SUMMARY_MODEL_MAX_BYTES


def _ollama_installiert():
    try:
        if ollama_programm():
            return True
    except Exception:
        pass
    return _sys.platform == "darwin" and os.path.isdir("/Applications/Ollama.app")


def llm_backends_erkennen(ollama_url=None, timeout=2):
    ergebnis = []
    if _sys.platform == "darwin":
        st = apple_ki_status()
        ok = bool(st.get("verfuegbar"))
        grund = (f"bereit, Kontext {st.get('kontext') or '?'} Token" if ok
                 else (st.get("grund") or "nicht verfügbar"))
        ergebnis.append({"id": "apple", "name": "Apple Intelligence", "verfuegbar": ok,
                         "grund": grund,
                         "modelle": [(APPLE_KI_MODELL, None)] if ok else []})
    url = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/")
    try:
        roh = _ollama_tags(url, timeout)
        laeuft = True
    except Exception:
        roh, laeuft = None, False
    if laeuft:
        modelle = list_ollama_models(url, timeout)
        budget = summary_model_budget()
        passend = sum(1 for _, s in modelle if model_fits(s, budget))
        if modelle:
            grund = f"läuft, {len(modelle)} Textmodell(e), {passend} passen in den Speicher"
        else:
            grund = "läuft, aber kein Textmodell installiert („ollama pull …“)"
        ergebnis.append({"id": "ollama", "name": "Ollama", "verfuegbar": bool(modelle),
                         "grund": grund, "modelle": modelle})
    else:
        if not _ollama_installiert():
            grund = "nicht installiert"
        elif _sys.platform == "darwin":
            grund = "installiert, läuft nicht (Ollama-App starten)"
        else:
            grund = "installiert, läuft nicht (wird bei Bedarf gestartet)"
        ergebnis.append({"id": "ollama", "name": "Ollama", "verfuegbar": False,
                         "grund": grund, "modelle": []})
    for ourl in _openai_urls():
        modelle = list_openai_models(ourl, timeout)
        name = "LM Studio" if ourl == LM_STUDIO_URL else \
            "Lokaler Server (" + re.sub(r"^https?://", "", ourl) + ")"
        if modelle:
            grund = f"läuft, {len(modelle)} Textmodell(e)"
        elif ourl == LM_STUDIO_URL:
            grund = "kein Server auf Port 1234 (LM Studio → Developer → Start Server)"
        else:
            grund = "antwortet nicht"
        ergebnis.append({"id": "openai:" + ourl, "name": name, "verfuegbar": bool(modelle),
                         "grund": grund, "modelle": modelle})
    return ergebnis


def backends_modelle(backends):
    out = []
    for b in backends or []:
        out.extend(b.get("modelle") or [])
    return out


def llm_status_kurz(backends):
    teile = []
    for b in backends or []:
        if b.get("id", "").startswith("openai:") and not b.get("verfuegbar") \
                and b.get("name") != "LM Studio":
            continue
        teile.append(f"{sprache.tr(b['name'])} {'✓' if b.get('verfuegbar') else '–'}")
    return " · ".join(teile) if teile else sprache.tr("keine KI-Quelle geprüft")


def llm_status_lang(backends):
    zeilen = [f"{'✓' if b.get('verfuegbar') else '–'} {sprache.tr(b['name'])}: {sprache.tr(b.get('grund', ''))}"
              for b in backends or []]
    return "\n".join(zeilen) if zeilen else sprache.tr("Keine KI-Quelle geprüft.")


def keine_quelle_grund(backends):
    if not backends:
        return "Ollama meldet keine Modelle."
    return (sprache.tr("Keine KI für die Zusammenfassung verfügbar — ")
            + "; ".join(f"{sprache.tr(b['name'])}: {sprache.tr(b.get('grund', ''))}" for b in backends) + ".")


OPENAI_DENKEN_AUS_STUFEN = (
    {"chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "none"},
    {"chat_template_kwargs": {"enable_thinking": False}},
    {},
)


def _http_abgelehnt(e):
    import urllib.error
    return isinstance(e, urllib.error.HTTPError) and getattr(e, "code", 0) in (400, 422)


def _openai_raw(prompt, url, modell_id, options, timeout):
    options = dict(options)
    schema = options.pop("_response_schema", None)
    payload = {"model": modell_id, "stream": False,
               "messages": [{"role": "user", "content": prompt}],
               "max_tokens": int(options.get("num_predict", SUMMARY_NUM_PREDICT)),
               "temperature": options.get("temperature", 0),
               "seed": options.get("seed", 42)}
    for k in ("presence_penalty", "frequency_penalty"):
        if k in options:
            payload[k] = options[k]
    if schema is not None:
        payload["response_format"] = {"type": "json_schema",
                                      "json_schema": {"name": "antwort", "schema": schema}}
    ziel = url.rstrip("/") + "/v1/chat/completions"
    for i, stufe in enumerate(OPENAI_DENKEN_AUS_STUFEN):
        try:
            data = _http_json(ziel, timeout, dict(payload, **stufe)) or {}
            break
        except Exception as e:
            if not _http_abgelehnt(e) or i == len(OPENAI_DENKEN_AUS_STUFEN) - 1:
                raise
    wahl = (data.get("choices") or [{}])[0]
    nachricht = wahl.get("message") or {}
    text = nachricht.get("content") or ""
    text, denk = _denkblock_abtrennen(text)
    if schema is not None:
        text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
    antwort = {"response": text,
               "done_reason": "length" if wahl.get("finish_reason") == "length" else "stop"}
    gedacht = nachricht.get("reasoning_content") or nachricht.get("reasoning")
    if not (isinstance(gedacht, str) and gedacht.strip()):
        gedacht = denk
    if gedacht.strip():
        antwort["thinking"] = gedacht
    eingelesen = (data.get("usage") or {}).get("prompt_tokens")
    if type(eingelesen) is int:
        antwort["prompt_eval_count"] = eingelesen
    return antwort


def openai_kontextlaenge(name):
    return _openai_kontext_cache.get(name) or OPENAI_KONTEXT_STANDARD


LLM_TEST_PROMPT = ("Antworte nur mit dem einen Wort OK. Keine Erklärung, kein Satzzeichen.")


def llm_testen(model, url=DEFAULT_OLLAMA_URL, timeout=120):
    beginn = time.monotonic()
    try:
        text = _generate(LLM_TEST_PROMPT, url, model, 2048, 16, timeout)
    except Exception as e:
        return False, time.monotonic() - beginn, str(e)
    dauer = time.monotonic() - beginn
    sauber = re.sub(r"\W", "", text or "").upper()
    if sauber.startswith("OK"):
        return True, dauer, f"{model} antwortet ({dauer:.1f} s)."
    return True, dauer, (f"{model} antwortet ({dauer:.1f} s), hält sich aber nicht "
                         f"genau an die Testanweisung — Ergebnis bitte prüfen.")


OLLAMA_STARTWARTEN_SEK = 30
_ollama_startversuch_gelaufen = False


ollama_programm = _plattform_autostart().binde('ollama_programm', globals())


ollama_startumgebung = _plattform_autostart().binde('ollama_startumgebung', globals())


def ollama_laeuft(url=None, timeout=2):
    import urllib.request
    ziel = (url or DEFAULT_OLLAMA_URL).rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(ziel, timeout=timeout):
            return True
    except Exception:
        return False


ollama_bereitmachen = _plattform_autostart().binde('ollama_bereitmachen', globals())


BYTES_JE_TOKEN = 3.0


def token_schaetzung(text):
    n = len(text.encode("utf-8"))
    return int(-(-n // BYTES_JE_TOKEN))


def prompt_passt(prompt, num_predict, num_ctx):
    return (token_schaetzung(prompt) + num_predict + SUMMARY_PROMPT_RESERVE
            <= num_ctx)


def kontext_fuer_bedarf(bedarf, obergrenze, minimum=SUMMARY_MIN_NUM_CTX):
    ctx = minimum
    while ctx < bedarf:
        ctx *= 2
    return min(ctx, obergrenze)


_modell_kontext_cache = {}


def _ollama_show(url, model, timeout):
    import json
    import urllib.request

    body = json.dumps({"model": model}).encode("utf-8")
    req = urllib.request.Request(url.rstrip("/") + "/api/show", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def modell_kontextlaenge(model, url=DEFAULT_OLLAMA_URL, timeout=5):
    if model == APPLE_KI_MODELL:
        kontext = apple_ki_status().get("kontext") or 4096
        return int(kontext * APPLE_KI_KONTEXT_ANTEIL)
    if ist_openai_modell(model):
        return openai_kontextlaenge(model)
    schluessel = (url, model)
    if schluessel in _modell_kontext_cache:
        return _modell_kontext_cache[schluessel]
    try:
        info = (_ollama_show(url, model, timeout) or {}).get("model_info") or {}
        werte = [v for k, v in info.items()
                 if str(k).endswith(".context_length") and type(v) is int and v > 0]
    except Exception:
        return None
    laenge = min(werte) if werte else None
    if laenge is not None:
        _modell_kontext_cache[schluessel] = laenge
    return laenge


def _ollama_raw(prompt, url, model, options, think, timeout):
    import json
    import urllib.request

    options = dict(options)
    schema = options.pop("_response_schema", None)
    payload = {"model": model, "prompt": prompt, "stream": False,
               "think": think, "options": options, "keep_alive": "5m"}
    if schema is not None:
        payload["format"] = schema
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url.rstrip("/") + "/api/generate", data=body,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


_TRUNCATION_MARK = "Token abgeschnitten (Ausgabe-Budget erreicht)"


def _truncation_note(num_predict, schleife=False):
    if schleife:
        return ("\n\n> ⚠ **Hinweis:** Die Zusammenfassung wurde nach "
                f"{num_predict} Token abgeschnitten (Ausgabe-Budget erreicht) — das "
                "Modell hatte sich in einer Wiederholungsschleife festgefahren, auch "
                "im zweiten Versuch. Die Wiederholungen sind entfernt, der Inhalt ist "
                "unvollständig. Zusammenfassung bitte neu erzeugen.")
    return ("\n\n> ⚠ **Hinweis:** Die Zusammenfassung wurde nach "
            f"{num_predict} Token abgeschnitten (Ausgabe-Budget erreicht) — der "
            "Inhalt ist unvollständig. Bitte die Zusammenfassung neu erzeugen; hilft das nicht, "
            "ein kürzeres Protokoll zusammenfassen.")


SCHLEIFE_MIN_WIEDERHOLUNGEN = 3
SCHLEIFE_MAX_BLOCKZEILEN = 40
SCHLEIFE_MIN_BLOCKZEICHEN = 20
SCHLEIFE_GEGENMITTEL = {"presence_penalty": 0.5, "frequency_penalty": 0.5}


def wiederholungsschleife(text):
    roh = (text or "").split("\n")
    zeilen, anfang, pos = [], [], 0
    for z in roh:
        if z.strip():
            zeilen.append(z.strip())
            anfang.append(pos)
        pos += len(z) + 1
    n = len(zeilen)
    for s in range(n):
        for k in range(1, SCHLEIFE_MAX_BLOCKZEILEN + 1):
            if s + k * SCHLEIFE_MIN_WIEDERHOLUNGEN > n:
                break
            block = zeilen[s:s + k]
            if sum(len(z) for z in block) < SCHLEIFE_MIN_BLOCKZEICHEN:
                continue
            if all(zeilen[s + w * k:s + (w + 1) * k] == block
                   for w in range(1, SCHLEIFE_MIN_WIEDERHOLUNGEN)):
                return anfang[s + k]
    return None


def _strip_truncation_note(text):
    i = (text or "").find("\n\n> ⚠ **Hinweis:** Die Zusammenfassung wurde nach")
    return text[:i].rstrip() if i >= 0 else text


def _verbindungsfehler(e):
    import socket
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return False
    return isinstance(e, (urllib.error.URLError, ConnectionError,
                          socket.timeout, OSError))


SERVERFEHLER_PAUSE_S = 5


def _serverfehler(e):
    import urllib.error
    return isinstance(e, urllib.error.HTTPError) and 500 <= getattr(e, "code", 0) <= 599


class DenkBudgetErschoepft(SummaryError):
    pass


_DENKBLOCK = re.compile(r"<(think|thinking)>(.*?)</\1>[ \t]*\n?", re.S | re.I)
_DENKBLOCK_OFFEN = re.compile(r"<(think|thinking)>", re.I)
_DENKBLOCK_ZU = re.compile(r"</(think|thinking)>", re.I)


def _denkblock_abtrennen(text):
    text = text if isinstance(text, str) else ""
    denk = []
    zu, auf = _DENKBLOCK_ZU.search(text), _DENKBLOCK_OFFEN.search(text)
    if zu and (auf is None or auf.start() > zu.start()):
        denk.append(text[:zu.start()])
        text = text[zu.end():]

    def sammeln(m):
        denk.append(m.group(2))
        return ""
    text = _DENKBLOCK.sub(sammeln, text)
    auf = _DENKBLOCK_OFFEN.search(text)
    if auf:
        denk.append(text[auf.end():])
        text = text[:auf.start()]
    if not denk:
        return text, ""
    return text.lstrip(), "\n".join(d.strip() for d in denk if d.strip())


def _generate(prompt, url, model, num_ctx, num_predict, timeout,
              on_status=None, response_schema=None, kontext_pruefen=False):
    global _ollama_startversuch_gelaufen

    def hole(zusatz=None):
        options = {"num_ctx": num_ctx, "num_predict": num_predict,
                   "temperature": 0, "seed": 42}
        options.update(zusatz or {})
        if response_schema is not None:
            options["_response_schema"] = response_schema
        if model == APPLE_KI_MODELL:
            return _apple_ki_raw(prompt, options, timeout)
        ziel = openai_modell_aufloesen(model)
        if ziel is not None:
            return _openai_raw(prompt, ziel[0], ziel[1], options, timeout) or {}
        return _ollama_raw(prompt, url, model,
                           options,
                           False,
                           timeout) or {}

    try:
        try:
            data = hole()
        except Exception as e:
            if not _serverfehler(e):
                raise
            if on_status:
                try:
                    on_status("Ollama-Fehler — versuche es noch einmal …")
                except Exception:
                    pass
            time.sleep(SERVERFEHLER_PAUSE_S)
            try:
                data = hole()
            except Exception as e2:
                raise SummaryError(
                    f"Ollama meldet einen Serverfehler, auch beim zweiten Versuch "
                    f"({type(e2).__name__}: {e2}).") from e2
    except SummaryError:
        raise
    except Exception as e:
        ziel = openai_modell_aufloesen(model)
        if ziel is not None:
            raise SummaryError(
                f"{model.split(' · ')[0]} unter {ziel[0]} nicht erreichbar oder Modell "
                f"'{ziel[1]}' nicht geladen ({type(e).__name__}: {e}). In LM Studio: "
                "Developer → Start Server, Modell laden.") from e
        gestartet = False
        if _verbindungsfehler(e) and not _ollama_startversuch_gelaufen:
            _ollama_startversuch_gelaufen = True
            gestartet = ollama_bereitmachen(url, on_status=on_status)
        if not gestartet:
            raise SummaryError(
                f"Ollama unter {url} nicht erreichbar oder Modell '{model}' nicht "
                f"vorhanden ({type(e).__name__}: {e}).") from e
        try:
            data = hole()
        except Exception as e2:
            raise SummaryError(
                f"Ollama wurde gestartet, antwortet unter {url} aber weiterhin "
                f"nicht ({type(e2).__name__}: {e2}).") from e2
    if not isinstance(data, dict) or not isinstance(data.get("response", ""), str):
        raise SummaryError("Ollama hat eine ungültige Antwortstruktur geliefert.")
    eingelesen = data.get("prompt_eval_count")
    if kontext_pruefen and type(eingelesen) is int and eingelesen > num_ctx - num_predict:
        raise KontextUnterschaetzt(
            f"Der Prompt hatte {eingelesen} Token; im Fenster von {num_ctx} blieb "
            f"kein Platz für {num_predict} Token Antwort.")
    text, denk = _denkblock_abtrennen(data.get("response") or "")
    text = text.strip()
    if text and data.get("done_reason") == "length" and wiederholungsschleife(text) is not None:
        if on_status:
            try:
                on_status("Modell hat sich wiederholt — erzeuge neu …")
            except Exception:
                pass
        try:
            zweit = hole(SCHLEIFE_GEGENMITTEL)
        except Exception:
            zweit = None
        if zweit is not None:
            if not isinstance(zweit, dict) or not isinstance(zweit.get("response", ""), str):
                raise SummaryError("Ollama hat beim zweiten Versuch eine ungültige Antwortstruktur geliefert.")
            eingelesen = zweit.get("prompt_eval_count")
            if kontext_pruefen and type(eingelesen) is int and eingelesen > num_ctx - num_predict:
                raise KontextUnterschaetzt(
                    f"Der zweite Prompt hatte {eingelesen} Token; im Fenster von {num_ctx} "
                    f"blieb kein Platz für {num_predict} Token Antwort.")
        ztext = (_denkblock_abtrennen(zweit.get("response") or "")[0].strip()
                 if zweit is not None else "")
        if ztext:
            data, text = zweit, ztext
        if data.get("done_reason") == "length":
            schnitt = wiederholungsschleife(text)
            if schnitt is not None:
                return text[:schnitt].rstrip() + _truncation_note(num_predict, schleife=True)
    if text:
        if data.get("done_reason") == "length":
            text += _truncation_note(num_predict)
        return text
    used = data.get("prompt_eval_count")
    gedacht = data.get("thinking")
    gedacht = (gedacht if isinstance(gedacht, str) else "").strip() or denk.strip()
    if data.get("done_reason") == "length":
        if type(used) is int and used > num_ctx - num_predict:
            raise SummaryError(
                f"Der Prompt füllt das Kontextfenster komplett aus "
                f"({used} von {num_ctx} Token) — für die Antwort blieb kein Platz. "
                f"Modell '{model}' mit größerem Kontext laden oder ein kürzeres "
                f"Protokoll zusammenfassen.")
        openai_weg = model != APPLE_KI_MODELL and openai_modell_aufloesen(model) is not None
        if gedacht:
            raise DenkBudgetErschoepft(
                f"Modell '{model}' hat sein ganzes Antwortbudget von {num_predict} Token "
                f"für internes Nachdenken (Thinking) verbraucht und keinen Antworttext "
                f"geschrieben"
                + (f"; das Kontextfenster war nicht voll (Prompt {used} von {num_ctx} Token)"
                   if type(used) is int else "")
                + ". Das Abschalten des Denkmodus hat "
                + ("der Server" if openai_weg else "Ollama")
                + " für dieses Modell nicht übernommen. "
                + ("Denkmodus am Server ausschalten (llama-server: --reasoning-budget 0, "
                   "LM Studio: Thinking/Reasoning aus) oder ein Modell wählen, dessen "
                   "Denkmodus sich abschalten lässt." if openai_weg else
                   "Ein Modell wählen, dessen Denkmodus sich abschalten lässt."))
        if type(used) is int:
            raise SummaryError(
                f"Modell '{model}' hat das Antwortbudget von {num_predict} Token "
                f"aufgebraucht, ohne Text zu liefern; das Kontextfenster war nicht voll "
                f"(Prompt {used} von {num_ctx} Token)."
                + (" Möglich ist ein verdeckter Denkmodus am Server: dort Thinking/"
                   "Reasoning ausschalten oder ein anderes Modell wählen." if openai_weg
                   else " Zusammenfassung neu erzeugen oder ein anderes Modell wählen."))
        raise SummaryError(
            f"Modell '{model}' hat das Antwortbudget von {num_predict} Token aufgebraucht, "
            f"ohne Text zu liefern. Mögliche Ursache: Der Prompt hat das Kontextfenster "
            f"({num_ctx} Token) gefüllt — dann ein kürzeres Protokoll zusammenfassen oder "
            f"ein Modell mit größerem Kontext laden"
            + ("; oder ein verdeckter Denkmodus am Server — dort Thinking/Reasoning "
               "ausschalten." if openai_weg else "."))
    if data.get("done") is False:
        raise SummaryError(
            f"Ollama hat die Berechnung mit '{model}' ohne Ergebnis abgebrochen "
            "(Antwort „nicht fertig“). Häufigste Ursache: zu wenig Grafikspeicher, weil "
            "ein anderes KI-Programm ein Modell geladen hat. Andere KI-Programme "
            "schließen und die Zusammenfassung neu erzeugen.")
    raise SummaryError(
        f"Modell '{model}' hat eine leere Antwort geliefert "
        f"(Prompt {used} Token, Abbruchgrund {data.get('done_reason')!r}).")


def format_lines(lines):
    return "\n".join(f"[{c}] {lbl}: {txt}" for c, lbl, txt in lines)


def teilnehmer_hinweis(lines):
    gesehen = []
    for _, label, _ in (lines or []):
        lbl = str(label).strip()
        if lbl.startswith((MARKE_ZEIT, MARKE_PAUSE)):
            continue
        if lbl and lbl not in gesehen:
            gesehen.append(lbl)
    if not gesehen:
        return ""
    n = len(gesehen)
    return (f"SPRECHER-LABELS: Das Protokoll enthält {n} "
            f"{'Label' if n == 1 else 'Labels'}: "
            + ", ".join(gesehen)
            + ". Die Labels sind maschinell vergeben; mehrere Labels können dieselbe "
              "Person bezeichnen. Leite daraus keine sichere Personenzahl oder Identität ab. "
              "Erfinde keine Beteiligten und ordne Aufgaben nur bei ausdrücklichem Beleg zu.")


def _protokoll_block(lines):
    hinweis = teilnehmer_hinweis(lines)
    return (hinweis + "\n\n" if hinweis else "") + format_lines(lines)


def ohne_marken(lines):
    return [(c, l, t) for c, l, t in (lines or [])
            if not str(l).startswith((MARKE_ZEIT, MARKE_PAUSE))]


def chunk_lines(lines, max_chars=SUMMARY_CHUNK_CHARS, max_bytes=None):
    if max_bytes is not None and max_bytes <= 0:
        raise SummaryError("Das Eingabebudget muss positiv sein.")
    chunks, cur, size, byte_size = [], [], 0, 0
    for ln in lines:
        n = len(str(ln[2])) + len(str(ln[1])) + 15
        encoded = len(format_lines([ln]).encode("utf-8")) if max_bytes is not None else 0
        if max_bytes is not None and encoded > max_bytes:
            raise SummaryError("Eine einzelne Äußerung überschreitet das Eingabebudget.")
        if cur and ((max_chars and size + n > max_chars)
                    or (max_bytes is not None and byte_size + 1 + encoded > max_bytes)):
            chunks.append(cur)
            cur, size, byte_size = [], 0, 0
        byte_size += encoded + (1 if cur else 0)
        cur.append(ln)
        size += n
    if cur:
        chunks.append(cur)
    return chunks or [[]]


def _fill(template, key, value):
    if key in template:
        return template.replace(key, value)
    return template.rstrip() + "\n\n" + value


def _zusatz_block(text):
    t = (text or "").strip()
    if not t:
        return ""
    return ("ZUSÄTZLICHE ANWEISUNG FÜR DIESE ZUSAMMENFASSUNG "
            "(geht den obigen Vorgaben vor):\n" + t + "\n")


def _fill_zusatz(template, block):
    if "{zusatz}" in template:
        return template.replace("{zusatz}", block)
    if not block:
        return template
    return template.rstrip() + "\n\n" + block


def summary_money_hint(lines):
    values = sorted({value for value, unit in _num_unit_pairs(format_lines(lines))
                     if unit == "€"})
    if not values:
        return ""
    amounts = "; ".join(format(value, ".15g").replace(".", ",") + " Euro"
                        for value in values)
    return ("GELDWERTE AUS DEM ORIGINALPROTOKOLL: " + amounts + ".\n"
            "Verwende Geldwerte nur mit ihrer im Protokoll belegten Bedeutung. "
            "Diese Liste ist eine erlaubte Wertemenge, keine Inhaltsliste. "
            "Ergänze KEINEN weiteren Betrag: auch keine rechnerisch richtige Summe, "
            "Differenz, Umrechnung oder einen aus einer Ersparnis abgeleiteten Beitrag. "
            "Eine Angabe wie 'ohne Baustein weniger' bleibt genau diese Angabe.\n")


_LEERER_PLATZHALTER = re.compile(
    r"^\s*(?:[-•*]|\d+[.)])\s*(?:\*\*)?\s*[\[(]?\s*(?:unklar|keine\s+angabe|k\.\s*a\.)\s*[\])]?"
    r"\s*(?:\*\*)?\s*(?:[–—:-]\s*)?(?:\(\s*kein[^()]*\)|kein[^()]*)?\s*\.?\s*$",
    re.IGNORECASE)
_ABSCHNITTSKOPF = re.compile(r"^\s*(?:#{1,6}\s+\S.*|\*\*[^*].*\*\*:?\s*|\S.*:\s*)$")
_LISTENPUNKT = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+")


def leere_platzhalter_entfernen(text):
    if not text:
        return text
    zeilen = text.splitlines()
    raus = [bool(_LEERER_PLATZHALTER.match(z)) for z in zeilen]
    if not any(raus):
        return text
    ergebnis = []
    i = 0
    while i < len(zeilen):
        z = zeilen[i]
        if raus[i]:
            i += 1
            continue
        ergebnis.append(z)
        if _ABSCHNITTSKOPF.match(z) and not _LISTENPUNKT.match(z):
            j = i + 1
            while j < len(zeilen) and not (_ABSCHNITTSKOPF.match(zeilen[j])
                                           and not _LISTENPUNKT.match(zeilen[j])):
                j += 1
            teil = range(i + 1, j)
            entfiel = any(raus[k] for k in teil)
            bleibt = any(zeilen[k].strip() and not raus[k] for k in teil)
            if entfiel and not bleibt:
                ergebnis.append("- keine")
        i += 1
    return "\n".join(ergebnis) + ("\n" if text.endswith("\n") else "")


_VERLAUF_FORMAT = "Format je Eintrag: „- [hh:mm] Thema: Angaben“."
_VERLAUF_FORMAT_APPLE = (
    "Format je Eintrag: „- [hh:mm] Rolle – Thema: Angaben“. Rolle ist, wer zu dem Thema "
    "spricht, so wie vor dem Doppelpunkt im Protokoll: „Ich“, „Gegenüber“ (mit Buchstaben, "
    "z. B. „Gegenüber B“) oder „beide“.")


def verlauf_format_apple(teil):
    labels = []
    for _, l, _ in teil or []:
        l = str(l).strip()
        if l and l not in labels and not l.startswith((MARKE_ZEIT, MARKE_PAUSE)):
            labels.append(l)
    if not labels:
        return _VERLAUF_FORMAT_APPLE
    return ("Format je Eintrag: „- [hh:mm] Rolle – Thema: Angaben“. Rolle ist, wer zu dem "
            "Thema spricht, genau so wie vor dem Doppelpunkt im Protokoll: "
            + ", ".join(f"„{l}“" for l in labels) + " oder „beide“.")


def summarize(lines, url=DEFAULT_OLLAMA_URL, model=DEFAULT_SUMMARY_MODEL,
              profile=None, num_ctx=SUMMARY_NUM_CTX,
              num_predict=SUMMARY_NUM_PREDICT, timeout=SUMMARY_TIMEOUT,
              on_progress=None, should_cancel=None, extra_instruction=None,
              response_schema=None):
    text = _summarize_roh(lines, url=url, model=model, profile=profile,
                          num_ctx=num_ctx, num_predict=num_predict, timeout=timeout,
                          on_progress=on_progress, should_cancel=should_cancel,
                          extra_instruction=extra_instruction,
                          response_schema=response_schema)
    if response_schema is None:
        text = teilnehmer_echo_entfernen(text)
        text = ueberschriften_angleichen(
            text, profil_ueberschriften(profile or default_profile()))
    if model == APPLE_KI_MODELL and response_schema is None:
        roh = ohne_marken(lines)
        text = verlauf_zeit_klammern(leere_platzhalter_entfernen(text))
        text = verlauf_rollen_angleichen(text, roh)
        text = apple_belege_markieren(text, roh)
        text = apple_offene_punkte_pruefen(text, roh)
        text = apple_zusagen_pruefen(text, roh)
    return text


_BEISPIEL_LISTE = re.compile(r"\s*[—–-]\s*auch beiläufige wie[^)\n]*")


def apple_vorlage(text):
    return _BEISPIEL_LISTE.sub("", text or "")


APPLE_UNBELEGT = "⚠ im Protokoll nicht belegt"
APPLE_ZAHL_UNBELEGT = "⚠ Zahl nicht im Protokoll: "
_BELEG_ABSCHNITTE = ("vereinbarung", "offene punkte", "offene fragen", "nächste schritte")
_BELEG_WORT = re.compile(r"[A-Za-zÄÖÜäöüß]{4,}")
_BELEG_ZAHL = re.compile(r"\d[\d.,]*\d|\d")
_BELEG_FUELL = frozenset((
    "gegenüber", "nicht", "genannt", "keine", "kunde", "kundin", "berater", "beraterin",
    "zuständigkeit", "frist", "sich", "eine", "einen", "einem", "einer", "dass", "wird",
    "werden", "wurde", "soll", "sollen", "möchte", "noch", "auch", "oder", "über", "beim",
    "dann", "diese", "dieser", "dieses", "unklar", "bitte", "kann", "können", "haben", "sind",
    "will", "seine", "ihre", "ihren", "seinen", "mit", "beide"))


_FETT_KOPF = re.compile(r"^\s*\*\*[^*]+\*\*")


def _ist_beleg_kopf(zeile):
    if _LISTENPUNKT.match(zeile):
        return False
    return bool(_ABSCHNITTSKOPF.match(zeile) or _FETT_KOPF.match(zeile))


def _beleg_woerter(text):
    return {w.lower() for w in _BELEG_WORT.findall(text or "")} - _BELEG_FUELL


def _beleg_zahlen(text):
    zahlen = set()
    for z in _BELEG_ZAHL.findall(text or ""):
        roh = z.replace(".", "").replace(",", "")
        if roh.strip("0"):
            zahlen.add(roh.lstrip("0") or "0")
    return zahlen


def apple_belege_markieren(text, lines, schwelle=0.5):
    if not text or not lines:
        return text
    texte = [str(t) for _, _, t in lines]
    stellen = [_beleg_woerter(" ".join(texte[i:i + 2])) for i in range(len(texte))]
    protokoll_zahlen = _beleg_zahlen(" ".join(texte))
    zeilen = text.split("\n")
    im_abschnitt = False
    for i, z in enumerate(zeilen):
        if VERLAUF_UEBERSCHRIFT in z:
            im_abschnitt = False
            continue
        if _ist_beleg_kopf(z):
            kopf = z.lower()
            im_abschnitt = any(k in kopf for k in _BELEG_ABSCHNITTE)
            continue
        if not im_abschnitt or not _LISTENPUNKT.match(z):
            continue
        inhalt = re.sub(r"\[[^\]]*\]|\([^)]*zuständig[^)]*\)", " ", _LISTENPUNKT.sub("", z))
        if re.fullmatch(r"\W*keine\W*", inhalt.strip(), re.IGNORECASE):
            continue
        zusatz = []
        woerter = _beleg_woerter(inhalt)
        if woerter:
            bester = max(len(woerter & s) for s in stellen) / len(woerter)
            if bester < schwelle:
                zusatz.append(APPLE_UNBELEGT)
        fremd = sorted(_beleg_zahlen(inhalt) - protokoll_zahlen)
        if fremd:
            zusatz.append(APPLE_ZAHL_UNBELEGT + ", ".join(fremd))
        if zusatz:
            zeilen[i] = z.rstrip() + " (" + "; ".join(zusatz) + ")"
    return "\n".join(zeilen)


_VERLAUF_ZEIT_OHNE_KLAMMER = re.compile(r"^(\s*[-•*]\s*)(\d{1,2}:\d{2})(?::\d{2})?(?=[\s–—-])")


def verlauf_zeit_klammern(text):
    if not text or VERLAUF_UEBERSCHRIFT not in text:
        return text
    kopf, rest = text.split(VERLAUF_UEBERSCHRIFT, 1)
    zeilen = [_VERLAUF_ZEIT_OHNE_KLAMMER.sub(r"\1[\2]", z) for z in rest.split("\n")]
    return kopf + VERLAUF_UEBERSCHRIFT + "\n".join(zeilen)


_TEILNEHMER_ECHO = re.compile(
    r"^\s*(?:[-•*]\s*)?(?:SPRECHER-LABELS:\s*)?Das Protokoll enthält \d+ Labels?:.*$")


def teilnehmer_echo_entfernen(text):
    if not text or "Labels" not in text:
        return text
    zeilen = text.split("\n")
    raus = [bool(_TEILNEHMER_ECHO.match(z)) for z in zeilen]
    if not any(raus):
        return text
    ergebnis = []
    for i, z in enumerate(zeilen):
        if not raus[i]:
            ergebnis.append(z)
            continue
        vorher = next((zeilen[k] for k in range(i - 1, -1, -1)
                       if zeilen[k].strip() and not raus[k]), "")
        nachher = next((zeilen[k] for k in range(i + 1, len(zeilen))
                        if zeilen[k].strip() and not raus[k]), "")
        if (vorher and _ist_beleg_kopf(vorher) and VERLAUF_UEBERSCHRIFT not in vorher
                and (not nachher or _ist_beleg_kopf(nachher))):
            ergebnis.append("- keine")
    return "\n".join(ergebnis).lstrip("\n")


def verlauf_rollen_angleichen(text, lines):
    if not text or VERLAUF_UEBERSCHRIFT not in text:
        return text
    labels = {str(l).strip() for _, l, _ in (lines or [])}
    if any(re.fullmatch(r"Gegenüber [A-Z]", l) for l in labels) or "Gegenüber" not in labels:
        return text
    kopf, rest = text.split(VERLAUF_UEBERSCHRIFT, 1)
    rest = re.sub(r"(?<=[\]\s])Gegenüber [A-Z](?=\s*[–—-])", "Gegenüber", rest)
    return kopf + VERLAUF_UEBERSCHRIFT + rest


APPLE_BEANTWORTET = "⚠ im Gespräch beantwortet — prüfen"
_NOCH_OFFEN = re.compile(r"nachfrag|klär|prüf|weiß ich nicht|melde mich|schau(?:e)? ich|kläre", re.I)
_OFFEN_ABSCHNITT = ("offene punkte", "offene fragen")


def _abschnitts_zeilen(text, schluessel):
    zeilen = text.split("\n")
    drin, treffer = False, []
    for i, z in enumerate(zeilen):
        if VERLAUF_UEBERSCHRIFT in z:
            drin = False
            continue
        if _ist_beleg_kopf(z):
            drin = any(k in z.lower() for k in schluessel)
            continue
        if drin and _LISTENPUNKT.match(z):
            treffer.append(i)
    return zeilen, treffer


def apple_offene_punkte_pruefen(text, lines, schwelle=0.5):
    if not text or not lines:
        return text
    texte = [str(t) for _, _, t in lines]
    labels = [str(l) for _, l, _ in lines]
    woerter = [_beleg_woerter(t) for t in texte]
    zeilen, idx = _abschnitts_zeilen(text, _OFFEN_ABSCHNITT)
    for i in idx:
        z = zeilen[i]
        if APPLE_BEANTWORTET in z or "⚠" in z:
            continue
        inhalt = _beleg_woerter(_LISTENPUNKT.sub("", z))
        if not inhalt:
            continue
        guete = [len(inhalt & w) / len(inhalt) for w in woerter]
        bester = max(range(len(texte)), key=lambda k: guete[k])
        if guete[bester] < schwelle or "?" not in texte[bester]:
            continue
        for k in range(bester + 1, min(bester + 3, len(texte))):
            if labels[k] != labels[bester] and len(texte[k].split()) >= 6:
                if not _NOCH_OFFEN.search(texte[k]):
                    zeilen[i] = z.rstrip() + f" ({APPLE_BEANTWORTET})"
                break
    return "\n".join(zeilen)


_MONATE = ("januar|februar|märz|april|mai|juni|juli|august|september|oktober|"
           "november|dezember")
_FRIST = re.compile(
    r"\b(?:bis|spätestens|am|ab)\s+(?:zum\s+|ende\s+der\s+)?(?:\d{1,2}\.\s*(?:" + _MONATE +
    r"|\d{1,2}\.)|montag|dienstag|mittwoch|donnerstag|freitag|woche|monatsende)", re.I)
_FRIST_TEIL = re.compile(
    r"\d{1,2}\.\s*(?:" + _MONATE + r")|\d{1,2}\.\d{1,2}\.|montag|dienstag|mittwoch|"
    r"donnerstag|freitag|ende\s+der\s+woche|monatsende", re.I)
_ZUSAGE = re.compile(r"\bich\s+(?:melde|schicke|sende|stelle|kläre|rufe|frage|prüfe|kümmere)\b"
                     r"|\b(?:schicken|senden)\s+sie\s+mir\b|\bmache ich\b", re.I)
APPLE_ZUSAGE_FEHLT = "⚠ Zusage mit Frist im Protokoll, hier nicht aufgeführt — prüfen: "


def apple_zusagen_pruefen(text, lines):
    if not text or not lines:
        return text
    zeilen, idx = _abschnitts_zeilen(text, ("vereinbarung", "nächste schritte"))
    if not idx:
        return text
    abschnitt = " ".join(zeilen[i] for i in idx).lower()
    neu = []
    for uhr, label, t in lines:
        t = str(t)
        f = _FRIST.search(t)
        if not f or not _ZUSAGE.search(t):
            continue
        kandidaten = {m.group(0).lower().replace(" ", "") for m in _FRIST_TEIL.finditer(t)}
        if any(k in abschnitt.replace(" ", "") for k in kandidaten):
            continue
        zitat = t if len(t) <= 160 else t[:157] + "…"
        if any(zitat in n for n in neu):
            continue
        neu.append(f"- {APPLE_ZUSAGE_FEHLT}[{str(uhr)[:5]}] {label}: „{zitat}“")
    if not neu:
        return text
    letzter = idx[-1]
    return "\n".join(zeilen[:letzter + 1] + neu + zeilen[letzter + 1:])


APPLE_KI_VEREINBARUNGSREGEL = (
    "Unter „Vereinbarungen und nächste Schritte“ stehen nur Handlungen, die im "
    "Gespräch ausdrücklich zugesagt oder vereinbart wurden. Eine Tatsache oder ein "
    "Zustand („die Unterlagen liegen zu Hause“) ist keine Vereinbarung. Gibt es keine "
    "Zusage, steht dort nur „keine“.\n"
    "Ein Angebot an das Gegenüber („Sie können sich jederzeit melden“) ist keine "
    "Zusage. Als Zuständigkeit steht die Bezeichnung aus dem Protokoll („Ich“, "
    "„Gegenüber“, „Gegenüber B“), nie „der Sprecher“; ist sie nicht erkennbar, "
    "„nicht genannt“. Unter „Offene Punkte“ stehen nur Fragen, die so im Protokoll "
    "gestellt wurden und unbeantwortet blieben — nichts Ergänztes.\n")

APPLE_KI_VERLAUF_NUM_PREDICT = 1200


def _verlauf_teilen(teil, passt_teil):
    if passt_teil(teil) or len(teil) <= 1:
        return [teil]
    mitte = len(teil) // 2
    return _verlauf_teilen(teil[:mitte], passt_teil) + _verlauf_teilen(teil[mitte:], passt_teil)


KLEINES_FENSTER = 8192
KLEIN_MAP_NUM_PREDICT = 700
KLEIN_MAP_HINWEIS = (
    "Dies ist nur EIN Abschnitt eines längeren Gesprächs. Schreibe knappe Stichpunkte "
    "unter den Überschriften, höchstens 200 Wörter insgesamt. Überschriften ohne "
    "Inhalt in diesem Abschnitt lässt du weg. Zahlen, Fristen, Namen und "
    "Zusagen übernimmst du wörtlich, mit dem, der sie gesagt hat.\n")
_PROFIL_KOPF = re.compile(r"^\*\*([^*\n]{3,80})\*\*", re.M)


def profil_ueberschriften(prof):
    gesehen = []
    for k in _PROFIL_KOPF.findall(getattr(prof, "prompt", "") or ""):
        k = k.strip()
        if k not in gesehen:
            gesehen.append(k)
    return gesehen


_KOPF_FUELLWORT = frozenset(("und", "oder", "des", "der", "die", "das", "dem", "den",
                             "zum", "zur", "mit", "für", "von", "vom", "zu", "im", "in"))
_KOPF_WORT = re.compile(r"[^\W\d_]+")
_KOPFZEILE = re.compile(
    r"^(?P<vor>[ \t]*(?:#{1,4}[ \t]+)?)\*\*(?P<kopf>[^*\n]{3,80}?)(?P<innen>[ \t]*:?)[ \t]*\*\*"
    r"(?P<rest>[ \t]*:?[ \t]*)$"
    r"|^(?P<vor2>[ \t]*#{1,4}[ \t]+)(?P<kopf2>[^*\n]{3,80}?)(?P<rest2>[ \t]*:?[ \t]*)$")
_KOPF_KUNDENROLLE = frozenset(("kunde", "kunden", "kundin"))
_KOPF_GEGENUEBER = frozenset(("gegenüber", "gegenübers"))


def _kopf_woerter(kopf):
    return [w.lower() for w in _KOPF_WORT.findall(kopf or "")
            if w.lower() not in _KOPF_FUELLWORT]


def _kopf_passt(kandidat, soll):
    k, z = _kopf_woerter(kandidat), _kopf_woerter(soll)
    if not k or not z or k[0] != z[0]:
        return 0
    if len(z) == 1:
        return 1 if k == z else 0
    zusatz = set(k) - set(z)
    if zusatz and not (zusatz <= _KOPF_GEGENUEBER
                       and (set(z) - set(k)) & _KOPF_KUNDENROLLE):
        return 0
    gemeinsam = len(set(k) & set(z))
    if gemeinsam < 2 or gemeinsam * 2 < len(set(z)):
        return 0
    return gemeinsam


def ueberschriften_angleichen(text, koepfe):
    if not text or not koepfe:
        return text
    zeilen = text.split("\n")
    ende = next((i for i, z in enumerate(zeilen) if z.strip() == VERLAUF_UEBERSCHRIFT),
                len(zeilen))
    gefunden = []
    for i in range(ende):
        m = _KOPFZEILE.match(zeilen[i])
        if m:
            gefunden.append((i, m))
    vorhanden = {(m.group("kopf") or m.group("kopf2") or "").strip() for _, m in gefunden}
    offen = [k for k in koepfe if k not in vorhanden]
    for i, m in gefunden:
        if not offen:
            break
        kopf = (m.group("kopf") or m.group("kopf2") or "").strip()
        if kopf in koepfe:
            continue
        staerke = sorted(((_kopf_passt(kopf, k), k) for k in offen), reverse=True)
        if not staerke or staerke[0][0] == 0 or (len(staerke) > 1 and staerke[1][0] == staerke[0][0]):
            continue
        soll = staerke[0][1]
        if m.group("kopf") is not None:
            zeilen[i] = f"{m.group('vor')}**{soll}{m.group('innen')}**{m.group('rest')}"
        else:
            zeilen[i] = f"{m.group('vor2')}{soll}{m.group('rest2')}"
        offen.remove(soll)
    return "\n".join(zeilen)


def kompakte_reduce_vorlage(prof):
    koepfe = profil_ueberschriften(prof)
    gliederung = ("\n".join(f"**{k}**" for k in koepfe) if koepfe
                  else "dieselben Überschriften wie in den Abschnitten")
    return (
        "Unten stehen Stichpunkte zu aufeinanderfolgenden Abschnitten EINES Gesprächs. "
        "Führe sie zu EINER Zusammenfassung zusammen. Übernimm nur, was in den "
        "Stichpunkten steht; erfinde nichts, ergänze nichts und rechne nichts aus. Jeder "
        "Sachverhalt steht nur einmal. Jeder Stichpunkt mit einer Zahl, einer Frist, einem "
        "Tarif oder einer Zusage bleibt erhalten. Zahlen, Fristen, Anbieter- und Tarifnamen "
        "übernimmst du wörtlich. Korrigiert ein späterer Abschnitt einen früheren, gilt "
        "der spätere. Bezeichnungen der Personen („Ich“, „Gegenüber“) "
        "bleiben wie in den Stichpunkten.\n\nSTICHPUNKTE:\n{teile}\n\n"
        "Gliedere genau mit diesen Überschriften, wörtlich und in dieser Reihenfolge. "
        "Steht zu einer Überschrift nichts in den Stichpunkten, schreibe darunter „keine“:\n"
        + gliederung + "\n\n{zusatz}\nZUSAMMENFASSUNG:")


def _summarize_roh(lines, url=DEFAULT_OLLAMA_URL, model=DEFAULT_SUMMARY_MODEL,
                   profile=None, num_ctx=SUMMARY_NUM_CTX,
                   num_predict=SUMMARY_NUM_PREDICT, timeout=SUMMARY_TIMEOUT,
                   on_progress=None, should_cancel=None, extra_instruction=None,
                   response_schema=None):
    prof = profile or default_profile()
    lines = ohne_marken(lines)
    if not lines:
        raise SummaryError("Das Protokoll enthaelt keine zusammenfassbaren Zeilen.")
    if (type(num_ctx) is not int or type(num_predict) is not int
            or num_predict <= 0 or num_ctx <= num_predict + SUMMARY_PROMPT_RESERVE):
        raise SummaryError("Kontext und Antwortbudget müssen positive, passende Tokenzahlen sein.")

    def say(msg):
        if on_progress:
            try:
                on_progress(msg)
            except Exception:
                pass

    def abbruch_pruefen():
        if should_cancel is not None and should_cancel():
            raise SummaryAborted("Zusammenfassung abgebrochen.")

    if model == APPLE_KI_MODELL:
        num_predict = min(num_predict, APPLE_KI_NUM_PREDICT)
    elif ist_openai_modell(model):
        num_predict = min(num_predict, APPLE_KI_NUM_PREDICT,
                          max(256, openai_kontextlaenge(model) // 3))
    else:
        ollama_bereitmachen(url, on_status=say)
    obergrenze = num_ctx
    modell_max = modell_kontextlaenge(model, url)
    if modell_max is not None and modell_max < obergrenze:
        obergrenze = modell_max
        if obergrenze <= num_predict + SUMMARY_PROMPT_RESERVE:
            raise SummaryError(
                f"Modell '{model}' hat nur ein Kontextfenster von {modell_max} Token — "
                "zu klein für Protokoll und Antwort.")

    block = _zusatz_block(extra_instruction) + AUSGABEREGEL + SPRACHREGEL
    if model == APPLE_KI_MODELL and response_schema is None:
        block = APPLE_KI_VEREINBARUNGSREGEL + block
    if response_schema is None:
        block = SUMMARY_CONTENT_RULES + "\n" + summary_money_hint(lines) + block

    def bau(template, key, wert):
        if model == APPLE_KI_MODELL and response_schema is None:
            template = apple_vorlage(template)
        return _fill_zusatz(_fill(template, key, wert), block)

    ctx = obergrenze

    def passt(prompt, antwort=None):
        return prompt_passt(prompt, antwort or num_predict, ctx)

    def generate(prompt, antwort=None):
        antwort = antwort or num_predict
        if not passt(prompt, antwort):
            raise SummaryError("Der Prompt überschreitet das Kontextbudget mit Antwortreserve.")
        if response_schema is None:
            return _generate(prompt, url, model, ctx, antwort, timeout,
                             kontext_pruefen=True)
        return _generate(prompt, url, model, ctx, antwort, timeout,
                         response_schema=response_schema, kontext_pruefen=True)

    ein_block = bau(prof.prompt, "{transkript}", _protokoll_block(lines))
    bedarf = token_schaetzung(ein_block) + num_predict + SUMMARY_PROMPT_RESERVE

    def im_block(prompt, antwort=None):
        nonlocal ctx
        while True:
            try:
                return generate(prompt, antwort)
            except KontextUnterschaetzt:
                if ctx >= obergrenze:
                    raise
                ctx = min(ctx * 2, obergrenze)
                abbruch_pruefen()

    verlauf_prompts = []
    verlauf_hinweis = None
    v_predict = APPLE_KI_VERLAUF_NUM_PREDICT if model == APPLE_KI_MODELL else VERLAUF_NUM_PREDICT
    if getattr(prof, "verlauf", False) and response_schema is None:
        kopf_v = teilnehmer_hinweis(lines)

        def verlauf_prompt(teil):
            vorlage = (VERLAUF_PROMPT.replace("{von}", str(teil[0][0])[:5])
                       .replace("{bis}", str(teil[-1][0])[:5])
                       .replace("{anzahl}", str(verlauf_hoechstens(teil))))
            if model == APPLE_KI_MODELL:
                vorlage = vorlage.replace(_VERLAUF_FORMAT, verlauf_format_apple(teil))
            return _fill(vorlage, "{transkript}",
                         (kopf_v + "\n\n" if kopf_v else "") + format_lines(teil))

        def v_bedarf(p):
            return token_schaetzung(p) + v_predict + SUMMARY_PROMPT_RESERVE

        teile_v = verlauf_abschnitte(lines)
        if model == APPLE_KI_MODELL:
            teile_v = [s for t in teile_v
                       for s in _verlauf_teilen(t, lambda z: v_bedarf(verlauf_prompt(z)) <= obergrenze)]
        verlauf_prompts = [(str(t[0][0])[:5], str(t[-1][0])[:5], verlauf_prompt(t)) for t in teile_v]
        verlauf_bedarf = max(v_bedarf(p) for _, _, p in verlauf_prompts) if verlauf_prompts else 0
        if verlauf_bedarf > obergrenze:
            verlauf_prompts = []
            verlauf_hinweis = ("(Gesprächsverlauf nicht erzeugt: Ein Abschnitt passt nicht "
                               "in das Kontextfenster des Modells.)")
        else:
            bedarf = max(bedarf, verlauf_bedarf)

    def mit_verlauf(text):
        if verlauf_hinweis:
            return text.rstrip() + "\n\n" + VERLAUF_UEBERSCHRIFT + "\n" + verlauf_hinweis
        if not verlauf_prompts:
            return text
        stuecke = []
        for i, (von, bis, p) in enumerate(verlauf_prompts, 1):
            abbruch_pruefen()
            say(f"Erstelle Gesprächsverlauf {i} von {len(verlauf_prompts)} …")
            try:
                stuecke.append(im_block(p, v_predict).strip())
            except SummaryAborted:
                raise
            except SummaryError as e:
                stuecke.append(f"(Gesprächsverlauf {von}–{bis} nicht erzeugt: {e})")
        return text.rstrip() + "\n\n" + VERLAUF_UEBERSCHRIFT + "\n" + "\n".join(stuecke)

    if bedarf <= obergrenze:
        ctx = kontext_fuer_bedarf(bedarf, obergrenze)
        abbruch_pruefen()
        say("Erzeuge Zusammenfassung …")
        return mit_verlauf(im_block(ein_block))

    kopf = teilnehmer_hinweis(lines)
    vorspann = kopf + "\n\n" if kopf else ""
    klein = obergrenze <= KLEINES_FENSTER and response_schema is None
    map_predict = min(num_predict, KLEIN_MAP_NUM_PREDICT) if klein else num_predict

    def bau_map(wert):
        if not klein:
            return bau(prof.prompt, "{transkript}", wert)
        vorlage = apple_vorlage(prof.prompt) if model == APPLE_KI_MODELL else prof.prompt
        return _fill_zusatz(_fill(vorlage, "{transkript}", wert), block + KLEIN_MAP_HINWEIS)

    overhead = token_schaetzung(bau_map(vorspann))
    copies = max(1, prof.prompt.count("{transkript}"))
    input_bytes = int((ctx - map_predict - overhead - SUMMARY_PROMPT_RESERVE - 1)
                      * BYTES_JE_TOKEN) // copies
    if input_bytes <= 0:
        raise SummaryError("Prompt und Antwortreserve überschreiten das Kontextbudget.")
    chunks = chunk_lines(lines, max_chars=None, max_bytes=input_bytes)
    if klein and len(chunks) == 1 and len(lines) > 1:
        gesamt = len(format_lines(lines).encode("utf-8"))
        chunks = chunk_lines(lines, max_chars=None, max_bytes=gesamt // 2 + 1)
    if len(chunks) <= 1:
        abbruch_pruefen()
        say("Erzeuge Zusammenfassung …")
        return mit_verlauf(generate(ein_block))

    teile = []
    truncated = False
    for i, chunk in enumerate(chunks, 1):
        abbruch_pruefen()
        say(f"Fasse Abschnitt {i} von {len(chunks)} zusammen …")
        t = generate(bau_map(vorspann + format_lines(chunk)), map_predict)
        if _TRUNCATION_MARK in t:
            truncated = True
            t = _strip_truncation_note(t)
        teile.append(t)
    reduce_vorlage = kompakte_reduce_vorlage(prof) if klein else None
    reduce_block = ((APPLE_KI_VEREINBARUNGSREGEL if model == APPLE_KI_MODELL else "")
                    + summary_money_hint(lines) + _zusatz_block(extra_instruction)
                    + AUSGABEREGEL + SPRACHREGEL)

    def reduce_prompt(parts):
        joined = "\n\n".join(f"--- Abschnitt {i} ---\n{t}"
                             for i, t in enumerate(parts, 1))
        if klein:
            return _fill_zusatz(_fill(reduce_vorlage, "{teile}", joined), reduce_block)
        return bau(prof.reduce_prompt, "{teile}", vorspann + joined)

    for _ in range(16):
        abbruch_pruefen()
        say("Führe die Abschnitte zusammen …")
        final_prompt = reduce_prompt(teile)
        if passt(final_prompt):
            ergebnis = generate(final_prompt)
            break
        groups, group = [], []
        for text in teile:
            trial = reduce_prompt(group + [text])
            if not passt(trial):
                if not group:
                    raise SummaryError("Ein Teilergebnis überschreitet das Zusammenführungsbudget.")
                groups.append(group)
                group = []
                if not passt(reduce_prompt([text])):
                    raise SummaryError("Ein Teilergebnis überschreitet das Zusammenführungsbudget.")
            group.append(text)
        if group:
            groups.append(group)
        if len(groups) >= len(teile):
            raise SummaryError("Teilergebnisse lassen sich innerhalb des Kontextbudgets nicht zusammenführen.")
        reduced = []
        for group in groups:
            abbruch_pruefen()
            if len(group) == 1:
                reduced.append(group[0])
                continue
            text = generate(reduce_prompt(group))
            if _TRUNCATION_MARK in text:
                truncated = True
                text = _strip_truncation_note(text)
            reduced.append(text)
        teile = reduced
    else:
        raise SummaryError("Zu viele Stufen zum Zusammenführen; das Protokoll braucht ein größeres Kontextbudget.")
    if truncated and _TRUNCATION_MARK not in ergebnis:
        ergebnis += _truncation_note(num_predict)
    return mit_verlauf(ergebnis)


POLISH_CHUNK_CHARS = 12000
POLISH_NUM_PREDICT = 5000
POLISH_NUM_CTX = 32768

POLISH_PROMPT = (
    "Du redigierst ein maschinell erzeugtes Gespraechsprotokoll zu einer gut "
    "lesbaren Fassung.\n"
    "STRIKTE REGELN:\n"
    "- Aendere KEINE Woerter, Namen, Zahlen oder Fachbegriffe; uebernimm sie exakt.\n"
    "- Erfinde nichts und lasse keinen inhaltlichen Punkt weg.\n"
    "- Erlaubt ist NUR: Satzzeichen setzen, Gross-/Kleinschreibung korrigieren, "
    "Absaetze bilden und reine Fuelllaute („aeh“, „aehm“, "
    "durch Stottern entstandene Wortwiederholungen) entfernen.\n"
    "- Behalte die Sprecher-Struktur: jede Aeusserung beginnt mit ihrem "
    "Sprecher-Label wie im Original.\n"
    "- Gib NUR die redigierte Fassung zurueck, ohne Einleitung oder Kommentar.\n\n"
    "PROTOKOLL:\n{transkript}\n\n"
    + NAMENSREGEL + "\n\nREDIGIERTE FASSUNG:"
)


def polish_transcript(lines, url=DEFAULT_OLLAMA_URL, model=DEFAULT_SUMMARY_MODEL,
                      num_ctx=POLISH_NUM_CTX, timeout=SUMMARY_TIMEOUT,
                      on_progress=None, should_cancel=None):
    lines = ohne_marken(lines)
    if not lines:
        raise SummaryError("Das Protokoll enthaelt keine redigierbaren Zeilen.")
    if should_cancel is not None and should_cancel():
        raise SummaryAborted("Lesefassung abgebrochen.")
    if type(num_ctx) is not int or num_ctx <= POLISH_NUM_PREDICT + SUMMARY_PROMPT_RESERVE:
        raise SummaryError("Kontext und Antwortbudget muessen positive, passende Tokenzahlen sein.")
    antwort = APPLE_KI_POLISH_NUM_PREDICT if model == APPLE_KI_MODELL else POLISH_NUM_PREDICT
    if ist_openai_modell(model):
        antwort = min(POLISH_NUM_PREDICT, openai_kontextlaenge(model) // 2)
    elif model != APPLE_KI_MODELL:
        ollama_bereitmachen(url, on_status=on_progress)
    modell_max = modell_kontextlaenge(model, url)
    if modell_max is not None and modell_max < num_ctx:
        num_ctx = modell_max
    overhead = token_schaetzung(POLISH_PROMPT.replace("{transkript}", ""))
    input_bytes = int((num_ctx - antwort - overhead
                       - SUMMARY_PROMPT_RESERVE - 1) * BYTES_JE_TOKEN)
    if input_bytes <= 0:
        raise SummaryError("Das Modellfenster ist zu klein fuer Lesefassung und Antwortreserve.")
    chunks = chunk_lines(lines, max_chars=POLISH_CHUNK_CHARS, max_bytes=input_bytes)
    teile = []
    for i, chunk in enumerate(chunks, 1):
        if should_cancel is not None and should_cancel():
            raise SummaryAborted("Lesefassung abgebrochen.")
        if on_progress:
            try:
                on_progress(f"Redigiere Abschnitt {i} von {len(chunks)} …")
            except Exception:
                pass
        prompt = POLISH_PROMPT.replace("{transkript}", format_lines(chunk))
        if not prompt_passt(prompt, antwort, num_ctx):
            raise SummaryError("Die Lesefassung ueberschreitet das Kontextbudget mit Antwortreserve.")
        txt = _generate(prompt, url, model, num_ctx, antwort, timeout,
                        kontext_pruefen=True)
        if _TRUNCATION_MARK in txt:
            raise SummaryError("Die Lesefassung ist unvollstaendig und wurde nicht uebernommen. "
                               "Das Original-Protokoll bleibt erhalten.")
        teile.append(txt)
    return "\n\n".join(teile).strip()


PROFILE_DIRNAME = "prompts"
_REDUCE_HEADING = "## ZUSAMMENF"


class Profile(object):

    def __init__(self, name, description, prompt, reduce_prompt, path=None,
                 verlauf=False):
        self.name = name
        self.description = description
        self.prompt = prompt
        self.reduce_prompt = reduce_prompt
        self.path = path
        self.verlauf = verlauf

    def __repr__(self):
        return f"Profile({self.name!r})"


def default_profile():
    name = next(iter(DEFAULT_PROFILE_FILES))
    return parse_profile(DEFAULT_PROFILE_FILES[name], name)


def profiles_dir():
    """Vorlagen und Wortlisten liegen im Benutzerordner, nie im Programmordner."""
    return os.path.join(anwendung.datenordner(), PROFILE_DIRNAME)


def parse_profile(text, filename="profil.md"):
    body = (text or "").lstrip("﻿")
    meta = {}
    m = re.match(r"^\s*---\s*\n(.*?)\n---\s*\n?(.*)$", body, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                meta[k.strip().lower()] = v.strip()
        body = m.group(2)

    prompt, reduce_prompt = body, None
    for line in body.splitlines():
        if line.strip().upper().startswith(_REDUCE_HEADING):
            head, _, tail = body.partition(line)
            prompt, reduce_prompt = head, tail
            break

    name = meta.get("name") or os.path.splitext(os.path.basename(filename))[0]
    if not (reduce_prompt or "").strip() and (prompt or "").strip():
        reduce_prompt = (
            "Die folgenden Daten sind Zusammenfassungen aufeinander folgender "
            "Abschnitte EINES Gesprächs. Führe sie unter Beibehaltung der folgenden "
            "Profilvorgaben und Gliederung zusammen. Erhalte Entscheidungen, Zusagen, "
            "Zahlenzuordnungen und offene Fragen; fasse Wiederholungen zusammen.\n\n"
            + prompt.replace("{transkript}", "{teile}")
        )
        if "{teile}" not in reduce_prompt:
            reduce_prompt += "\n\nABSCHNITTE:\n{teile}"
    return Profile(
        name=name,
        description=meta.get("description", ""),
        prompt=(prompt or "").strip() or DEFAULT_SUMMARY_PROMPT,
        reduce_prompt=(reduce_prompt or "").strip() or DEFAULT_REDUCE_PROMPT,
        path=filename,
        verlauf=meta.get("verlauf", "").strip().lower() in ("ja", "true", "1"),
    )


def list_profiles(dir_path=None):
    d = dir_path or profiles_dir()
    out = []
    try:
        namen = sorted(n for n in os.listdir(d)
                       if n.lower().endswith(".md")
                       and n.lower().endswith(".en.md") == (PROFIL_ENDUNG == ".en.md")
                       and n.lower() not in ("anweisungen.md", "anweisungen.en.md",
                                             INSTRUCTIONS_FILENAME.lower()))
    except OSError:
        return [default_profile()]
    for n in namen:
        p = os.path.join(d, n)
        try:
            with open(p, "r", encoding="utf-8") as f:
                out.append(parse_profile(f.read(), p))
        except OSError:
            continue
    return sorted(out, key=lambda p: (p.name != DEFAULT_SUMMARY_PROFILE_NAME,
                                     p.name.casefold())) or [default_profile()]


DEFAULT_PROFILE_FILES = {
    "01-standard.md": (
        "---\nname: Standard\ndescription: Kernthemen, Ergebnisse, Aufgaben\n---\n"
        + DEFAULT_SUMMARY_PROMPT + "\n\n## ZUSAMMENFÜHREN\n" + DEFAULT_REDUCE_PROMPT + "\n"
    ),
    "02-besprechung.md": (
        '---\n'
        'name: Besprechung\n'
        'description: Themen, Entscheidungen, Aufgaben, offene Punkte\n'
        'verlauf: ja\n'
        '---\n'
        'Du bist Protokollassistent für eine Besprechung. Fasse auf Deutsch zusammen. '
        'Gliedere so:\n'
        '\n'
        '**Themen** (je Thema der Sachstand und wer was dazu gesagt hat)\n'
        '**Entscheidungen** (nur, was ausdrücklich entschieden wurde)\n'
        '**Vereinbarungen und nächste Schritte** (Aufgabe, Zuständigkeit, Frist; nur '
        'soweit genannt)\n'
        '**Offene Punkte** (gestellte, unbeantwortete Fragen; gibt es keine, schreibe '
        '„keine")\n'
        '\n'
        'Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere unsichere'
        ' Stellen mit „(unklar)" statt zu raten. Erfinde nichts.\n'
        '\n'
        'PROTOKOLL:\n'
        '{transkript}\n'
        '\n'
        + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n{zusatz}\nZUSAMMENFASSUNG:\n"
    ),
    "03-beratung.md": (
        '---\n'
        'name: Beratungsgespräch\n'
        'description: Anlass, Wünsche, Empfehlung, Vereinbarungen\n'
        'verlauf: ja\n'
        '---\n'
        'Du bist Protokollassistent für ein Beratungsgespräch. Fasse auf Deutsch '
        'zusammen. Gliedere so:\n'
        '\n'
        '**Anlass und Ausgangslage**\n'
        '**Wünsche des Gegenübers** (nur, was das Gegenüber selbst sagt)\n'
        '**Besprochene Möglichkeiten** (je Möglichkeit, was dazu gesagt wurde)\n'
        '**Empfehlung und Begründung** (nur, was ausgesprochen wurde)\n'
        '**Vereinbarungen und nächste Schritte** (wer, was, bis wann; nur soweit '
        'genannt)\n'
        '**Offene Punkte** (gibt es keine, schreibe „keine")\n'
        '\n'
        'Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere unsichere'
        ' Stellen mit „(unklar)" statt zu raten. Erfinde nichts.\n'
        '\n'
        'PROTOKOLL:\n'
        '{transkript}\n'
        '\n'
        + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n{zusatz}\nZUSAMMENFASSUNG:\n"
    ),
    "04-schulung.md": (
        '---\n'
        'name: Schulung\n'
        'description: Lernnotizen: Inhalte, Merksätze, Beispiele, Aufgaben\n'
        '---\n'
        'Du bist Protokollassistent für eine Schulung. Fasse den Inhalt auf Deutsch als'
        ' Lernnotiz zusammen. Gliedere so:\n'
        '\n'
        '**Thema**\n'
        '**Inhalte** (nach Themenblöcken, mit den genannten Fakten und Zahlen)\n'
        '**Merksätze**\n'
        '**Beispiele und Fallstricke**\n'
        '**Aufgaben, Termine, Materialien**\n'
        '\n'
        'Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere unsichere'
        ' Stellen mit „(unklar)" statt zu raten. Erfinde nichts.\n'
        '\n'
        'PROTOKOLL:\n'
        '{transkript}\n'
        '\n'
        + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n{zusatz}\nLERNNOTIZ:\n"
    ),
    "05-todos.md": (
        '---\n'
        'name: Nur Aufgaben\n'
        'description: Kurzliste: Aufgabe, Zuständigkeit, Frist\n'
        '---\n'
        'Gib AUSSCHLIESSLICH die konkreten Aufgaben zurück, die vereinbart wurden, je '
        'Zeile:\n'
        '- [ ] Aufgabe — wer — bis wann\n'
        '\n'
        'Ist Zuständigkeit oder Frist nicht genannt, schreibe „offen". Gibt es keine '
        'Aufgaben, antworte genau: „Keine konkreten Aufgaben vereinbart."\n'
        '\n'
        'Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere unsichere'
        ' Stellen mit „(unklar)" statt zu raten. Erfinde nichts.\n'
        '\n'
        'PROTOKOLL:\n'
        '{transkript}\n'
        '\n'
        + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n{zusatz}\nAUFGABEN:\n"
    ),
    "06-email.md": (
        '---\n'
        'name: E-Mail-Entwurf\n'
        'description: Aus dem Gespräch eine E-Mail formulieren\n'
        '---\n'
        'Formuliere aus dem Gespräch eine E-Mail der Person „Ich" an das Gegenüber. '
        'Übernimm die Anrede (Du oder Sie) aus dem Gespräch. Aufbau: kurzer Bezug, was '
        'besprochen wurde, was ich tue, was das Gegenüber tut (mit Frist, falls '
        'genannt), freundlicher Schluss. Nichts versprechen, was nicht zugesagt wurde; '
        'fehlende Angaben als „[bitte ergänzen]" kennzeichnen.\n'
        '\n'
        'Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere unsichere'
        ' Stellen mit „(unklar)" statt zu raten. Erfinde nichts.\n'
        '\n'
        'PROTOKOLL:\n'
        '{transkript}\n'
        '\n'
        + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n{zusatz}\nE-MAIL-ENTWURF:\n"
    ),
    "07-telefonnotiz.md": (
        '---\n'
        'name: Telefonnotiz\n'
        'description: Höchstens fünf Zeilen\n'
        '---\n'
        'Schreibe eine knappe Telefonnotiz mit HÖCHSTENS fünf Zeilen, ohne '
        'Überschriften und Aufzählungszeichen: worum es ging, der Kern, Ergebnis und '
        'nächster Schritt.\n'
        '\n'
        'Das Protokoll ist maschinell erzeugt und enthält Hörfehler. Markiere unsichere'
        ' Stellen mit „(unklar)" statt zu raten. Erfinde nichts.\n'
        '\n'
        'PROTOKOLL:\n'
        '{transkript}\n'
        '\n'
        + NAMENSREGEL + "\n\n" + SPRECHERREGEL + "\n\n{zusatz}\nTELEFONNOTIZ:\n"
    ),
}

INSTRUCTIONS_FILENAME = "anweisungen.md"
INSTRUCTIONS_HEADER = (
    "# Gespeicherte Anweisungen\n\n"
    "Je Eintrag eine Überschrift `## Name`, darunter der Anweisungstext.\n"
    "Wird aus dem Programm heraus gepflegt, kann aber auch von Hand bearbeitet\n"
    "werden. Überschriften INNERHALB eines Textes bitte nicht mit `##` beginnen.\n\n"
)


DEFAULT_INSTRUCTIONS = [
    ("Nur ein Thema",
     "Beschränke dich AUSSCHLIESSLICH auf dieses Thema:\n<Thema eintragen>.\n"
     "Alles andere weglassen. Höchstens 10 Stichpunkte."),
    ("Zahlen und Fristen",
     "Gib nur die genannten Zahlen, Beträge und Fristen als Tabelle aus: "
     "Wert | wofür | wer hat es gesagt. Rechne nichts um."),
    ("Nur meine Zusagen",
     "Gib nur wieder, was die Person „Ich“ zugesagt hat. Je Zeile: Aufgabe — bis wann."),
    ("Kritisch gegenlesen",
     "Nenne Widersprüche und unbelegte Behauptungen im Gespräch. "
     "Je Punkt: Aussage — was daran fraglich ist."),
]


def instructions_path(dir_path=None):
    return os.path.join(dir_path or profiles_dir(), INSTRUCTIONS_FILENAME)


def parse_instructions(md_text):
    if not md_text:
        return []
    out = []
    name, puffer = None, []
    for zeile in md_text.splitlines():
        m = re.match(r"^##\s+(.*\S)\s*$", zeile)
        if m:
            if name is not None:
                out.append((name, "\n".join(puffer).strip()))
            name, puffer = m.group(1).strip(), []
        elif name is not None:
            puffer.append(zeile)
    if name is not None:
        out.append((name, "\n".join(puffer).strip()))
    return [(n, t) for n, t in out if t]


def list_instructions(dir_path=None):
    try:
        with open(instructions_path(dir_path), "r", encoding="utf-8") as f:
            return parse_instructions(f.read())
    except OSError:
        return []


def _write_instructions(eintraege, dir_path=None):
    d = dir_path or profiles_dir()
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    teile = [INSTRUCTIONS_HEADER]
    for name, text in eintraege:
        teile.append(f"## {name}\n{text}\n\n")
    _atomar_schreiben(instructions_path(d), "".join(teile))


def save_instruction(name, text, dir_path=None):
    sauber = re.sub(r"[#\r\n]+", " ", str(name or "")).strip()
    inhalt = str(text or "").strip()
    if not sauber:
        raise ValueError("Die Anweisung braucht einen Namen.")
    if not inhalt:
        raise ValueError("Die Anweisung ist leer.")
    inhalt = re.sub(r"(?m)^\s*#{2,}\s+", "# ", inhalt)

    alt = list_instructions(dir_path)
    if any(n == sauber for n, _ in alt):
        neu = [(sauber, inhalt) if n == sauber else (n, t) for n, t in alt]
    else:
        neu = alt + [(sauber, inhalt)]
    _write_instructions(neu, dir_path)
    return sauber


def delete_instruction(name, dir_path=None):
    alt = list_instructions(dir_path)
    neu = [(n, t) for n, t in alt if n != name]
    if len(neu) == len(alt):
        return False
    _write_instructions(neu, dir_path)
    return True


DEFAULT_CORRECTIONS_FILE = (
    "# Verhörte Wörter und Namen richtigstellen, eine Zeile je Paar:\n"
    "#     Falsch = Richtig\n"
    "# Nur eindeutige Wortgruppen eintragen, keine Alltagswörter und keine bloßen Zahlen.\n"
    "#\n"
    "# Künstliche Beispiele (zum Nutzen die Raute entfernen):\n"
    "#     Muster Werk Gehem Beha = Musterwerk GmbH\n"
    "#     Projekt Nort Stern = Projekt Nordstern\n"
    "\n"
)

DEFAULT_TERMS_FILE = (
    "# Eigene Fachbegriffe und Namen als Hinweis für die Erkennung, einer je Zeile.\n"
    "# Wenige, häufige Begriffe wirken besser als lange Listen.\n"
    "# Künstliche Beispiele (zum Nutzen die Raute entfernen):\n"
    "# Projekt Nordstern\n"
    "# Lastenheft\n"
)

DEFAULT_HALLUCINATION_FILE = (
    "# Zusätzliche Untertitel-Halluzinationen, die Whisper bei Stille erfindet.\n"
    "# Eine Phrase pro Zeile; Gross-/Kleinschreibung und Satzzeichen egal.\n"
    "# Eine Zeile greift, sobald sie IRGENDWO in der Äusserung vorkommt —\n"
    "# also lieber lang und eindeutig als kurz und alltäglich.\n"
    "# Die eingebaute Liste (cdc.at, Untertitel…, „Dank fürs Zuschauen\" …)\n"
    "# steht bereits im Programm und muss hier nicht wiederholt werden.\n"
    "\n"
    "# Beispiele — bei Bedarf Raute entfernen:\n"
    "# untertitelung aufgrund der amara.org-community\n"
    "# bis zum nächsten video\n"
    "# schönen tag noch und bis bald\n"
)


def ensure_default_profiles(dir_path=None):
    d = dir_path or profiles_dir()
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        return d
    for name, text in DEFAULT_PROFILE_FILES.items():
        p = os.path.join(d, name)
        if not os.path.exists(p):
            try:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
            except OSError:
                pass
    hp = os.path.join(d, "halluzinationen.txt")
    if not os.path.exists(hp):
        try:
            with open(hp, "w", encoding="utf-8") as f:
                f.write(DEFAULT_HALLUCINATION_FILE)
        except OSError:
            pass
    if not os.path.exists(instructions_path(d)):
        try:
            _write_instructions(DEFAULT_INSTRUCTIONS, d)
        except OSError:
            pass
    fp = os.path.join(d, FACHBEGRIFFE_DATEI)
    if not os.path.exists(fp):
        try:
            with open(fp, "w", encoding="utf-8") as f:
                f.write(DEFAULT_TERMS_FILE)
        except OSError:
            pass
    kp = os.path.join(d, "namenskorrekturen.txt")
    if not os.path.exists(kp):
        try:
            with open(kp, "w", encoding="utf-8") as f:
                f.write(DEFAULT_CORRECTIONS_FILE)
        except OSError:
            pass
    return d


if sprache.englisch():
    import vorlagen_en
    vorlagen_en.anwenden(globals())
