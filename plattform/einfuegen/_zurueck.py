"""Gibt nach dem Einfügen die vorherige Zwischenablage zurück (macOS und Windows).

Das Diktat fügt über die Zwischenablage ein. Danach soll dort wieder stehen, was vorher darin
lag. Zurückgegeben wird mit kurzer Verzögerung, weil das Zielprogramm die Zwischenablage erst
nach dem Tastendruck selbst liest, und nur, wenn seither niemand anderes etwas hineinkopiert hat.
Folgt ein zweites Diktat, bevor die Rückgabe gelaufen ist, gilt weiter die ursprüngliche Sicherung;
sonst bliebe am Ende der Text des ersten Diktats in der Zwischenablage.
"""
import threading

ZURUECK_NACH_S = 0.5


class Rueckgabe:
    def __init__(self, sichern, stand, zuruecksetzen, leeren, nach_s=ZURUECK_NACH_S, timer=threading.Timer):
        self._sichern = sichern
        self._stand = stand
        self._zuruecksetzen = zuruecksetzen
        self._leeren = leeren
        self._nach_s = nach_s
        self._timer = timer
        self._sperre = threading.Lock()
        self._offen = None              # (timer, sicherung, stand nach unserem Schreiben)

    def vorher(self):
        """Vor dem Schreiben aufrufen: liefert die Sicherung, None wenn sie nicht lesbar ist."""
        with self._sperre:
            offen, self._offen = self._offen, None
        if offen is not None:
            timer, sicherung, stand = offen
            timer.cancel()
            try:
                if self._stand() == stand:
                    return sicherung
            except Exception:
                pass
        try:
            return self._sichern()
        except Exception:
            return None

    def spaeter(self, sicherung):
        """Nach erfolgreichem Einfügen aufrufen: gibt die Sicherung verzögert zurück."""
        if sicherung is None:
            return None
        try:
            stand = self._stand()
        except Exception:
            return None

        def zurueck():
            with self._sperre:
                if self._offen is None or self._offen[0] is not t:
                    return
                self._offen = None
            try:
                if sicherung:
                    self._zuruecksetzen(sicherung, nur_wenn_stand=stand)
                else:
                    self._leeren(nur_wenn_stand=stand)
            except Exception:
                pass

        t = self._timer(self._nach_s, zurueck)
        t.daemon = True
        with self._sperre:
            self._offen = (t, sicherung, stand)
        t.start()
        return t
