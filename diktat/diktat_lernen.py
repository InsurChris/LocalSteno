"""Findet Korrekturen des Nutzers und trägt bestätigte Paare in die Wortliste ein."""
import anwendung
from plattform.pfade import lade as _plattform_pfade

import difflib
import hashlib
import os
import re
import unicodedata
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

ABSCHNITT_FACHBEGRIFFE = "# Gelernt aus Diktat-Korrekturen"
ABSCHNITT_ERLAEUTERUNG = ("# Vom Diktatwerkzeug eingetragen, jede Zeile im "
                          "Bestaetigungsfenster abgehakt (Strg + Ziffernblock-Komma).")

MAX_WOERTER_JE_SEITE = 5

_RAND = "\"'„“”‚‘’«»()[]{}.,;:!?…–—"


def woerter(text):
    aus = []
    for roh in (text or "").split():
        wort = roh.strip(_RAND)
        if wort:
            aus.append(wort)
    return aus


def _muster(falsch):
    falsch = unicodedata.normalize("NFC", falsch).strip()
    vorn = r"\b" if falsch[0].isalnum() or falsch[0] == "_" else ""
    hint = r"\b" if falsch[-1].isalnum() or falsch[-1] == "_" else ""
    kern = r"\s+".join(re.escape(teil) for teil in falsch.split())
    return re.compile(vorn + kern + hint, re.I)


def trifft(falsch, text):
    if not falsch or not falsch.strip() or not text:
        return False
    return bool(_muster(falsch).search(unicodedata.normalize("NFC", text)))


@dataclass
class Paar:
    falsch: str
    richtig: str
    warnungen: list = field(default_factory=list)
    vorhanden: bool = False


def warnungen(falsch, richtig, korrigiert):
    hinweise = []
    einzelwort = len(falsch.split()) == 1
    if len(falsch) < 4:
        hinweise.append("kürzer als 4 Zeichen – kann ein gewöhnliches Wort treffen")
    if einzelwort and falsch.isdigit():
        hinweise.append("reine Zahl – kann z. B. eine Jahreszahl sein")
    elif einzelwort and falsch == falsch.lower() and any(z.isalpha() for z in falsch):
        hinweise.append("einzelnes kleingeschriebenes Wort – vermutlich ein gewöhnliches Wort")
    if any(len(t) == 1 and t.isalpha() for t in falsch.split()):
        hinweise.append("Einzelbuchstabe im Muster – trifft jedes Buchstabieren")
    if trifft(falsch, korrigiert):
        hinweise.append("steht auch in deiner korrigierten Fassung – würde dort ebenfalls ersetzt")
    return hinweise


def korrekturpaare(diktat, markierung, max_woerter=MAX_WOERTER_JE_SEITE):
    a, b = woerter(diktat), woerter(markierung)
    if not a:
        return [], "KEIN_DIKTAT"
    if not b:
        return [], "KEINE_MARKIERUNG"
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    gleich = sum(blk.size for blk in sm.get_matching_blocks())
    if len(a) > 3 and len(b) > 3 and gleich / len(b) < 0.5:
        return [], "PASST_NICHT"

    paare, gesehen = [], set()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "replace":
            continue
        if i2 - i1 > max_woerter or j2 - j1 > max_woerter:
            continue
        falsch = " ".join(a[i1:i2])
        richtig = " ".join(b[j1:j2])
        if falsch == richtig or falsch.casefold() in gesehen:
            continue
        if not trifft(falsch, diktat):
            continue
        gesehen.add(falsch.casefold())
        paare.append(Paar(falsch, richtig, warnungen(falsch, richtig, markierung)))
    return paare, ("OK" if paare else "KEINE_AENDERUNG")


def vorhandene_muster(pfade, eingebaut=()):
    muster = {f.casefold() for f, _ in eingebaut}
    for pfad in pfade:
        try:
            with open(pfad, encoding="utf-8-sig") as f:
                for zeile in f:
                    zeile = zeile.strip()
                    if not zeile or zeile.startswith("#") or "=" not in zeile:
                        continue
                    falsch = zeile.partition("=")[0].strip()
                    if falsch:
                        muster.add(falsch.casefold())
        except (OSError, UnicodeError):
            continue
    return muster


def atomar_schreiben(pfad, daten):
    ordner = os.path.dirname(os.path.abspath(pfad))
    tmp = os.path.join(ordner, f"~{os.path.basename(pfad)}.{os.getpid()}."
                               f"{threading.get_ident()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(daten)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, pfad)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


_FADENSPERREN = {}
_FADENSPERREN_SCHUTZ = threading.Lock()


@contextmanager
def _paare_sperre(pfad, timeout=5.0):
    """Sperrt eine Regeldatei gegen andere Programme und gegen andere Fäden.

    Die Dateisperre von macOS und Linux gilt je Prozess, deshalb zusätzlich eine
    Fadensperre.
    """
    schluessel = os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(pfad))))
    with _FADENSPERREN_SCHUTZ:
        fadensperre = _FADENSPERREN.setdefault(schluessel, threading.Lock())
    if not fadensperre.acquire(timeout=timeout):
        raise TimeoutError("KORREKTURLISTE_GESPERRT")
    try:
        with _dateisperre(pfad, timeout):
            yield
    finally:
        fadensperre.release()


@contextmanager
def _dateisperre(pfad, timeout):
    ordner = anwendung.datenordner("sperren")
    normal = os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(pfad))))
    key = hashlib.sha256(normal.encode("utf-8", errors="surrogatepass")).hexdigest()
    with open(os.path.join(ordner, key + ".lock"), "a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if lock.tell() == 0:
            lock.write(b"\0")
            lock.flush()
        deadline = time.monotonic() + timeout
        def acquire():
            lock.seek(0)
            _plattform_pfade().sperren(lock.fileno(), 1)
        def release():
            lock.seek(0)
            _plattform_pfade().entsperren(lock.fileno(), 1)
        while True:
            try:
                acquire()
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("KORREKTURLISTE_GESPERRT") from None
                time.sleep(min(0.02, max(0.0, deadline - time.monotonic())))
        try:
            yield
        finally:
            try:
                release()
            except OSError:
                pass


def paare_eintragen(pfad, paare, abschnitt=None, erlaeuterung=None, schon_da=None):
    with _paare_sperre(pfad):
        return _paare_eintragen_gesperrt(pfad, paare, abschnitt, erlaeuterung, schon_da)


def _paare_eintragen_gesperrt(pfad, paare, abschnitt=None, erlaeuterung=None, schon_da=None):
    try:
        with open(pfad, "rb") as f:
            roh = f.read()
    except FileNotFoundError:
        roh = b""
    bom = roh.startswith(b"\xef\xbb\xbf")
    text = roh.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else ("\n" if text else "\r\n")

    vorhanden = set(schon_da or ()) | vorhandene_muster([pfad])
    neu, doppelt = [], []
    for falsch, richtig in paare:
        falsch, richtig = falsch.strip(), richtig.strip()
        if not falsch or not richtig or "=" in falsch:
            doppelt.append((falsch, richtig))
            continue
        if falsch.casefold() in vorhanden:
            doppelt.append((falsch, richtig))
            continue
        vorhanden.add(falsch.casefold())
        neu.append((falsch, richtig))
    if not neu:
        return [], doppelt

    zeilen = text.split(nl) if text else []
    if zeilen and zeilen[-1] == "":
        zeilen.pop()
    eintraege = [f"{f} = {r}" for f, r in neu]

    if abschnitt:
        if abschnitt in (z.strip() for z in zeilen):
            kopf = [z.strip() for z in zeilen].index(abschnitt)
            ende = kopf + 1
            while ende < len(zeilen) and zeilen[ende].strip():
                ende += 1
            zeilen[ende:ende] = eintraege
        else:
            if zeilen and zeilen[-1].strip():
                zeilen.append("")
            zeilen.append(abschnitt)
            if erlaeuterung:
                zeilen.append(erlaeuterung)
            zeilen.extend(eintraege)
    else:
        zeilen.extend(eintraege)

    neu_text = nl.join(zeilen) + nl
    daten = neu_text.encode("utf-8")
    if bom:
        daten = b"\xef\xbb\xbf" + daten
    atomar_schreiben(pfad, daten)
    return neu, doppelt


class LetztesDiktat:

    def __init__(self, aufbewahrung_s=600, uhr=time.monotonic):
        self.aufbewahrung_s = aufbewahrung_s
        self._uhr = uhr
        self._text = None
        self._zeit = None
        self._lock = threading.Lock()

    def merken(self, text):
        with self._lock:
            self._text = text or None
            self._zeit = self._uhr() if text else None

    def _abgelaufen(self):
        return (self._text is not None
                and self._uhr() - self._zeit >= self.aufbewahrung_s)

    def aufraeumen(self):
        with self._lock:
            if self._abgelaufen():
                self._text, self._zeit = None, None
                return True
            return False

    def holen(self):
        self.aufraeumen()
        with self._lock:
            return self._text

    def vergessen(self):
        with self._lock:
            self._text, self._zeit = None, None
